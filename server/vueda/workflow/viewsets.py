"""DRF ViewSet for listing and executing workflow transitions."""

__all__ = ("WorkflowViewSet",)

import pghistory
from django.contrib.contenttypes.models import ContentType
from django.db import OperationalError
from django.db import transaction
from django.http import Http404
from psycopg import errors as psycopg_errors
from rest_framework import mixins
from rest_framework import status as drf_status
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from vueda.core.decorators import action
from vueda.core.exceptions import VuedaValidationError
from vueda.core.exceptions import _capture_unhandled_exception
from vueda.core.exceptions import gate_warnings
from vueda.core.installed_apps import workflow_enabled
from vueda.core.open_api import conditional_extend_schema_decorator
from vueda.core.open_api import conditional_extend_schema_func
from vueda.core.open_api import conditional_extend_schema_view_decorator
from vueda.core.open_api import conditional_open_api_response
from vueda.core.utils import serialized_pk
from vueda.history.revision import object_revision
from vueda.workflow import schema as workflow_schema
from vueda.workflow.exceptions import AlreadyInTargetStateError
from vueda.workflow.exceptions import InvalidTransitionError
from vueda.workflow.exceptions import _BulkTransitionRefusedError
from vueda.workflow.filtersets import WorkflowFilterSet
from vueda.workflow.models import Transition
from vueda.workflow.models import Workflow
from vueda.workflow.models import get_workflow_for_model
from vueda.workflow.permissions import WorkflowObjectPermissions
from vueda.workflow.schema import ObjectStateSerializer
from vueda.workflow.schema import WorkflowErrorSerializer
from vueda.workflow.serializers import TransitionSerializer
from vueda.workflow.serializers import WorkflowSerializer


_OBJECT_GONE_MESSAGE = "This object no longer exists."
_DATABASE_ERROR_MESSAGE = "This object could not be updated. Please try again."
# The database errors that another attempt can avoid, because they come from other transactions rather than from
# the write itself. Any other database error answers 500.
_RETRYABLE_DATABASE_ERRORS = (
    psycopg_errors.SerializationFailure,
    psycopg_errors.LockNotAvailable,
    psycopg_errors.DeadlockDetected,
)


class _AlreadyInTargetStateRefusalError(VuedaValidationError):
    """A refusal of an object that is already in the transition's target state.

    A class of its own, not an error code, so an error that a project raises with any code cannot carry the marker.
    """


class _RowLockedRefusalError(VuedaValidationError):
    """A refusal because another request held the object's row lock. The same request can succeed later.

    A class of its own, not an error code, so an error that a project raises with any code cannot carry the marker.
    """


def _record_refusal(entry, error):
    """
    Add a refused object's ``errors`` to its ``objects`` entry in a bulk response.

    An object that is already in the transition's target state also gets ``already_in_target_state: true``. A
    confirmation page skips such an object instead of reporting it as blocked. An object whose row lock another
    request held gets ``locked: true``, because the same request can succeed once that lock is released.
    """
    entry["errors"] = error.detail
    if isinstance(error, _AlreadyInTargetStateRefusalError):
        entry["already_in_target_state"] = True
    elif isinstance(error, _RowLockedRefusalError):
        entry["locked"] = True


def _state_data(state):
    """Return the ``code`` and ``name`` of ``state``. ``None`` stays ``None``."""
    return state and {"code": state.code, "name": state.name}


@conditional_extend_schema_view_decorator(
    list=conditional_extend_schema_func(
        responses={
            200: conditional_open_api_response(WorkflowSerializer(many=True), examples=workflow_schema.LIST_EXAMPLES),
            403: conditional_open_api_response(WorkflowErrorSerializer, examples=workflow_schema.LIST_403_EXAMPLES),
        },
    ),
    retrieve=conditional_extend_schema_func(
        responses={
            200: conditional_open_api_response(WorkflowSerializer, examples=workflow_schema.RETRIEVE_EXAMPLES),
            403: conditional_open_api_response(WorkflowErrorSerializer, examples=workflow_schema.RETRIEVE_403_EXAMPLES),
            404: conditional_open_api_response(WorkflowErrorSerializer, examples=workflow_schema.RETRIEVE_404_EXAMPLES),
        },
    ),
)
class WorkflowViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = WorkflowSerializer
    filterset_class = WorkflowFilterSet
    permit_list_expands = ["states", "transitions"]
    permission_classes = [WorkflowObjectPermissions]

    # Actions that address a target model's data, and so carry that model's own permission gate.
    # The remaining actions describe workflow definitions and carry only the read_workflow gate.
    target_model_permission_actions = frozenset(
        ("execute_transition", "object_state", "object_transitions", "permitted_transitions")
    )
    # Actions that reach a per-object decision, which is what lets a matching state grant settle a
    # model-level denial. permitted_transitions is absent because model-scope discovery has no
    # object whose state could be read.
    object_permission_actions = frozenset(("execute_transition", "object_state", "object_transitions"))
    # Actions that do not require vueda_workflow.read_workflow.
    workflow_gate_exempt_actions = frozenset(("object_state", "permitted_transitions"))

    # Moved 'Workflow.objects.all()' to the function, so we can specify a model for workflow actions during open api
    # docs generation.
    def get_queryset(self):
        if hasattr(self, "queryset_model"):
            return self.queryset_model.objects.all()

        return Workflow.objects.all()

    def get_workflow(self):
        """Return the workflow of the model the request names.

        A model that does not enable ``class Vueda.Workflow`` has no workflow here, whatever rows
        exist, and raises ``Http404``. An enabled model without a definition raises
        ``WorkflowNotConfiguredError``.
        """
        content_type = get_object_or_404(
            ContentType,
            app_label=self.kwargs["app_label"],
            model=self.kwargs["model"].replace("_", ""),
        )
        model = content_type.model_class()
        if model is None or not workflow_enabled(model):
            raise Http404("No workflow matches the given query.")
        return get_workflow_for_model(model)

    def get_object(self):
        """Return the target object, checking its permissions, or the workflow the request names."""
        if "object_id" in self.request_kwargs:
            instance = get_object_or_404(self.get_workflow().content_type.model_class(), pk=self.kwargs["object_id"])
            self.check_object_permissions(self.request, instance)
            return instance
        elif "app_label" in self.request_kwargs:
            return self.get_workflow()

    def resolves_object(self) -> bool:
        """Whether this action decides authorization against each concrete object it touches."""
        return self.action in self.object_permission_actions

    def check_object_permissions(self, request, obj):
        """Check all object permissions, hiding unreadable objects in bulk transition requests."""
        try:
            super().check_object_permissions(request, obj)
        except (PermissionDenied, Http404):
            if self.action != "execute_transition" or self.kwargs.get("object_id") is not None:
                raise
            # Use the same response as a missing id, including when rechecking under the lock.
            get_object_or_404(obj.__class__.objects.none(), pk=obj.pk)

    def dispatch(self, request, *args, **kwargs):
        self.request_kwargs = kwargs
        return super().dispatch(request, *args, **kwargs)

    def check_permissions(self, request):
        # permitted_transitions decides its own read_workflow requirement, once it has resolved
        # whether a workflow exists for the target model (see permitted_transitions below).
        # object_state reports the target object's own current state, so the target model's read
        # permission is the whole gate. Every other action requires read_workflow before the
        # target model's own permission is checked below.
        if self.action not in self.workflow_gate_exempt_actions and not request.user.has_perm(
            "vueda_workflow.read_workflow"
        ):
            raise PermissionDenied("You do not have permission to perform this action.")
        return super().check_permissions(request)

    @conditional_extend_schema_decorator(
        summary="Get object state",
        responses={
            200: conditional_open_api_response(ObjectStateSerializer, examples=workflow_schema.OBJECT_STATE_EXAMPLES),
            403: conditional_open_api_response(
                WorkflowErrorSerializer, examples=workflow_schema.OBJECT_STATE_403_EXAMPLES
            ),
            404: conditional_open_api_response(
                WorkflowErrorSerializer, examples=workflow_schema.OBJECT_STATE_404_EXAMPLES
            ),
        },
    )
    @action(detail=True, methods=["get"], url_path=r"object-state/(?P<object_id>[^/.]+)")
    def object_state(self, request, app_label, model, object_id):
        # get_object has already checked this object's read permission, so reaching here means the
        # caller may read the object whose state this reports.
        instance = self.get_object()
        if not workflow_enabled(instance):
            return Response(
                data={"detail": "Object does not have a workflow."},
                exception=Exception("Object does not have a workflow."),
                status=drf_status.HTTP_404_NOT_FOUND,
            )

        state = instance.workflow_state
        response_data = {
            "state": {"code": state.code, "name": state.name},
        }
        revision = object_revision(instance.object_state)
        if revision is not None:
            response_data["object_state_revision"] = revision
        return Response(response_data)

    @conditional_extend_schema_decorator(
        summary="Get permitted transitions",
        responses={
            200: TransitionSerializer(many=True),
            403: WorkflowErrorSerializer,
        },
    )
    # These transition lists are never paginated; pagination_class=None keeps the schema from saying so.
    @action(detail=True, methods=["get"], pagination_class=None)
    def permitted_transitions(self, request, app_label, model):
        try:
            workflow = self.get_workflow()
        except Http404:
            return Response([])

        if not request.user.has_perm("vueda_workflow.read_workflow"):
            raise PermissionDenied("You do not have permission to perform this action.")

        user = request.user
        if user is not None:
            workflow_permissions = [
                ".".join(permission_parts)
                for permission_parts in workflow.workflow_permissions.values_list(
                    "permission__content_type__app_label",
                    "permission__codename",
                )
            ]
            if not workflow_permissions or not user.has_perms(workflow_permissions):
                raise PermissionDenied(
                    f"User {user.get_username()!r} does not have workflow permissions for {workflow.content_type!r}"
                )

        transitions = workflow.transitions.exclude(transition_permissions__isnull=True).select_related("target").all()
        permitted_ids = []
        for transition in transitions:
            perms = [
                ".".join(p)
                for p in transition.transition_permissions.values_list(
                    "permission__content_type__app_label",
                    "permission__codename",
                )
            ]
            if user is None:
                if perms:
                    permitted_ids.append(transition.id)
            elif user.has_perms(perms):
                permitted_ids.append(transition.id)

        result = transitions.filter(pk__in=permitted_ids).order_by("name").values("code", "name")
        return Response(list(result))

    @conditional_extend_schema_decorator(
        summary="Get object transitions",
        responses={
            200: conditional_open_api_response(
                TransitionSerializer(many=True), examples=workflow_schema.OBJECT_TRANSITIONS_EXAMPLES
            ),
            403: conditional_open_api_response(
                WorkflowErrorSerializer, examples=workflow_schema.OBJECT_TRANSITIONS_403_EXAMPLES
            ),
            404: conditional_open_api_response(
                WorkflowErrorSerializer, examples=workflow_schema.OBJECT_TRANSITIONS_404_EXAMPLES
            ),
        },
    )
    @action(detail=True, methods=["get"], url_path=r"object-transitions/(?P<object_id>[^/.]+)", pagination_class=None)
    def object_transitions(self, request, app_label, model, object_id):
        # get_object has checked this object's read permission. The workflow's configured
        # permissions are then checked against that object, so a permission backend that scopes a
        # workflow permission to particular objects decides here rather than at model scope.
        instance = self.get_object()
        instance.check_workflow_permission(request.user, obj=instance)
        return Response(list(instance.available_transitions(request.user).order_by("name").values("code", "name")))

    @action(
        detail=True,
        bulk=True,
        methods=["patch"],
        url_path=r"execute-transition(?:/(?P<object_id>[^/.]+))?",
        **workflow_schema.EXECUTE_TRANSITION_ACTION_KWARGS,
    )
    def execute_transition(self, request, app_label, model, object_id=None):
        transition_code = request.data.get("transition_code")
        if not isinstance(transition_code, str) or not transition_code:
            raise VuedaValidationError({"transition_code": ["This field is required."]})
        if object_id:
            instance = self.get_object()
            transition, resolved_user = self._check_transition_for_instance(instance, transition_code, request)
            gate_warnings(request, instance.get_transition_warnings(transition, resolved_user))
            with transaction.atomic():
                response_data = self._apply_transition_to_instance(instance, transition_code, request)
            return Response(response_data)
        else:
            object_ids = request.data.get("object_ids", [])
            if not isinstance(object_ids, list):
                raise VuedaValidationError({"object_ids": ["Must be a list of primary keys."]})

            workflow = self.get_workflow()
            transition = (
                Transition.objects.filter(workflow=workflow, code=transition_code).select_related("target").first()
            )
            if transition is None:
                raise VuedaValidationError(
                    {
                        "transition_code": [
                            f"Transition {transition_code!r} does not exist for workflow {workflow.code!r}."
                        ]
                    }
                )
            model_class = workflow.content_type.model_class()
            # Key every dict below by the resolved instance's serialized_pk, not the raw request
            # value. object_ids is client-supplied JSON, which may mix numeric and string types (or
            # the same ids typed differently across a gate/retry round trip); either of those would
            # corrupt gate_warnings' digest -- mixed key types make json.dumps(sort_keys=True) raise
            # TypeError, and same-value-different-type keys sort differently (numeric vs
            # lexicographic), changing the digest for identical warnings. serialized_pk is always a
            # string, so the key is stable regardless of what the request sent, and it is the key
            # that bulk errors and warnings use everywhere else.
            id_instances = [
                (serialized_pk(instance), instance)
                for instance in (self._get_readable_object(model_class, object_id) for object_id in object_ids)
            ]

            # Every response of a bulk run, and its 400 and 409, carries the transition's target state
            # and each object's state when the request arrived. The objects sit under "objects" rather
            # than at the root, so no primary key can collide with another key of the body.
            objects = {oid: {"state": _state_data(instance.workflow_state)} for oid, instance in id_instances}
            target_state = _state_data(transition.target)

            # Warnings are collected across every instance before any write, so a bulk transition
            # gates once with one aggregate digest instead of once per instance. Authorization
            # errors are aggregated the same way the write loop below aggregates them, so a bad
            # object_id in the batch is reported the same way whether it fails here or later.
            refused = False
            warnings_by_object_id = {}
            for oid, instance in id_instances:
                try:
                    checked_transition, resolved_user = self._check_transition_for_instance(
                        instance, transition_code, request
                    )
                except VuedaValidationError as e:
                    _record_refusal(objects[oid], e)
                    refused = True
                else:
                    warnings = instance.get_transition_warnings(checked_transition, resolved_user)
                    if warnings:
                        warnings_by_object_id[oid] = warnings
            if refused:
                raise _BulkTransitionRefusedError({"target_state": target_state, "objects": objects})
            gate_warnings(request, warnings_by_object_id, extra={"target_state": target_state, "objects": objects})

            # Each object's write runs in its own savepoint, so a failure rolls back only that object.
            # The exception has to leave the atomic block before the except clause catches it, because
            # Django rolls back to the savepoint only when the exception propagates out of the block.
            moved = 0
            for oid, instance in id_instances:
                try:
                    with transaction.atomic():
                        result = self._apply_transition_to_instance(instance, transition_code, request)
                except VuedaValidationError as e:
                    _record_refusal(objects[oid], e)
                except OperationalError as e:
                    if not isinstance(e.__cause__, _RETRYABLE_DATABASE_ERRORS):
                        raise
                    # Sentry hears of it the way the exception handler reports a 5xx, and the other objects still
                    # commit.
                    _capture_unhandled_exception(e)
                    _record_refusal(objects[oid], VuedaValidationError(_DATABASE_ERROR_MESSAGE))
                else:
                    objects[oid].update(result)
                    moved += 1
            body = {"target_state": target_state, "objects": objects}
            if moved == 0 and id_instances:
                # Nothing was written, so the batch keeps the raised 400 that means "nothing changed".
                raise _BulkTransitionRefusedError(body)
            if moved < len(id_instances):
                # A raised error would roll back the objects that moved, so a mixed result is returned.
                return Response(body, status=drf_status.HTTP_207_MULTI_STATUS)
            return Response(body)

    def _get_readable_object(self, model_class, object_id):
        """
        Resolve one object of a bulk request, or raise ``Http404``.

        An object the caller cannot read raises the 404 a missing id raises, so a bulk request
        never reports which of its ids exist. Every configured permission class decides, so a
        permission the viewset adds beyond the workflow gates stays authoritative here too.
        """
        instance = get_object_or_404(model_class, pk=object_id)
        self.check_object_permissions(self.request, instance)
        return instance

    @staticmethod
    def _check_transition_for_instance(instance, transition_code, request):
        """
        Validate (permission and availability) that ``transition_code`` can be applied to
        ``instance`` by the requesting user, without writing anything. Raises the same
        ``VuedaValidationError`` shape ``_apply_transition_to_instance`` raises for these failures,
        since this only moves that check earlier (before the warnings gate), it does not change it.
        """
        try:
            return instance.check_transition(transition_code, request.user)
        except AlreadyInTargetStateError as e:
            raise _AlreadyInTargetStateRefusalError(str(e)) from e
        except (PermissionDenied, InvalidTransitionError, Transition.DoesNotExist) as e:
            raise VuedaValidationError(str(e))

    def _apply_transition_to_instance(self, instance, transition_code, request):
        if not request.dry_run:
            # Lock only the model's own row. The default manager can join related tables for
            # formatted_name, and Postgres refuses to lock the nullable side of an outer join.
            locked_instance = (
                instance.__class__.objects.select_for_update(skip_locked=True, of=("self",))
                .filter(pk=instance.pk)
                .first()
            )
            if not locked_instance:
                # The locked query skips a row that another request holds and finds no row that was deleted. Only
                # the held row can succeed later, so only that refusal carries the marker.
                if not instance.__class__.objects.filter(pk=instance.pk).exists():
                    raise VuedaValidationError(_OBJECT_GONE_MESSAGE)
                raise _RowLockedRefusalError("This object cannot be updated right now. Please try again.")
            instance = locked_instance

        # The object's state may have changed since preflight. Recheck read and any additional
        # permission classes against the instance we will write, while holding its row lock.
        try:
            self.check_object_permissions(request, instance)
        except Http404:
            if self.kwargs.get("object_id") is not None:
                raise
            # A bulk request answers a lost permission with the 404 of a missing id. Preflight already read this
            # object, so its refusal reads as a deleted row's does, and the other objects of the batch still move.
            raise VuedaValidationError(_OBJECT_GONE_MESSAGE) from None
        transition, resolved_user = self._check_transition_for_instance(instance, transition_code, request)
        # Name the request's action after the transition, so its state changes and their side effects
        # read as one "approve" in history. Called as a function rather than entered, this adds to the
        # action the history middleware opened and does nothing outside one.
        pghistory.context(action=transition.code)
        state, object_state_revision = instance.apply_checked_transition(transition, resolved_user, request.dry_run)

        data = {
            "new_state": {
                "code": state.code,
                "name": state.name,
            },
            "new_transitions": list(
                instance.available_transitions(request.user).order_by("name").values("code", "name")
            ),
        }
        if object_state_revision:
            data["new_state"]["object_state_revision"] = object_state_revision
        return data
