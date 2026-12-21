"""Workflow state machine models: workflows, states, transitions, permissions, and object state tracking."""

__all__ = (
    "InitialState",
    "ObjectState",
    "ObjectStateProxy",
    "State",
    "StatePermission",
    "Transition",
    "TransitionPermission",
    "TransitionSource",
    "Workflow",
    "WorkflowModelMethods",
    "WorkflowPermission",
    "ensure_object_state",
    "get_workflow_for_model",
    "object_state_events",
    "objects_without_object_state",
)

from collections import defaultdict
from collections.abc import Iterable
from collections.abc import Iterator
from contextlib import contextmanager

import django
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.db.models import Exists
from django.db.models import QuerySet
from pghistory.models import Events
from rest_framework.exceptions import PermissionDenied

from vueda.core.audit import action_is_open
from vueda.core.audit import audited_action
from vueda.core.audit import current_action_metadata
from vueda.core.installed_apps import workflow_enabled
from vueda.core.models import BaseModelMeta
from vueda.core.models import Lookup
from vueda.core.utils import get_system_user
from vueda.core.utils import serialized_pk
from vueda.history.apps import track_model
from vueda.history.revision import object_revision
from vueda.history.snapshots import last_recorded
from vueda.workflow.exceptions import AlreadyInTargetStateError
from vueda.workflow.exceptions import InvalidTransitionError
from vueda.workflow.exceptions import WorkflowNotConfiguredError
from vueda.workflow.relations import ObjectKeyField
from vueda.workflow.relations import key_text_expression
from vueda.workflow.relations import object_key_text


User = get_user_model()


class Workflow(Lookup):
    """
    A workflow is a collection of states and transitions.
    """

    content_type = models.OneToOneField(ContentType, on_delete=models.CASCADE, related_name="workflow")
    # If a workflow or content type is deleted locally, then we need to know what the app label
    # was for the deleted workflow, so we can add that workflow to the migration to delete.
    historical_app_label = models.CharField(max_length=255, blank=True)
    historical_model = models.CharField(max_length=255, blank=True)
    formatted_name = None
    formatted_name_select_related = ("content_type",)

    class Meta(BaseModelMeta):
        default_related_name = "workflows"
        constraints = [models.UniqueConstraint(fields=["code"], name="unique_workflow_code")]
        ordering = ["code"]

    def __str__(self):
        return f"name: {self.name}, code: {self.code}"

    def get_formatted_name(self):
        """Return the workflow's name and the model that it applies to, such as ``Orders for store.order``."""
        return f"{self.name} for {self.content_type.app_label}.{self.content_type.model}"

    if django.VERSION >= (6, 0):

        def save(self, **kwargs) -> None:
            """Snapshot ``historical_app_label`` and ``historical_model`` before saving."""
            self.historical_app_label = self.content_type.app_label
            self.historical_model = self.content_type.model

            super().save(**kwargs)

    else:

        def save(self, *args, **kwargs) -> None:
            """Snapshot ``historical_app_label`` and ``historical_model`` before saving."""
            self.historical_app_label = self.content_type.app_label
            self.historical_model = self.content_type.model

            super().save(*args, **kwargs)


class WorkflowPermission(models.Model):
    """
    One permission that a user must hold to use a workflow's transitions.

    ``check_workflow_permission`` passes only when the workflow has at least one row and the user
    holds every permission that the rows name. Given ``obj``, it hands the object to ``has_perms``,
    so state rules and row-level hooks decide for that object. A workflow with no rows denies every user,
    superusers included; only programmatic use (``user=None``) skips the check.
    """

    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE)
    permission = models.ForeignKey("auth.Permission", on_delete=models.CASCADE)
    historical_permission_codename = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_app_label = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_model_name = models.CharField(max_length=100, blank=True)

    class Meta(BaseModelMeta):
        default_related_name = "workflow_permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["workflow", "permission"],
                name="unique_workflow_permission",
            )
        ]
        ordering = ["historical_permission_codename"]

    def __str__(self):
        # When debugging where an object has been deleted, name it from its last recorded values
        # rather than blow up.
        deleted_workflow = False
        try:
            workflow = self.workflow
        except ObjectDoesNotExist:
            deleted_workflow = True
            if self.workflow_id is not None:
                workflow = last_recorded(Workflow, self.workflow_id)
            else:
                workflow = None

        deleted_permission = False
        try:
            permission = self.permission
        except ObjectDoesNotExist:
            deleted_permission = True
            permission = self.historical_permission_codename

        return (
            f"{'deleted ' if deleted_workflow else ''}workflow: {workflow}, "
            f"{'deleted ' if deleted_permission else ''}permission: {permission}"
        )

    if django.VERSION >= (6, 0):

        def save(self, **kwargs):
            # Set the historical permission codename, so if the permission is deleted,
            # we don't just have an id that may not be the same on the server.
            self.historical_permission_codename = self.permission.codename
            self.historical_permission_content_type_app_label = self.permission.content_type.app_label
            self.historical_permission_content_type_model_name = self.permission.content_type.model

            super().save(**kwargs)
    else:

        def save(self, *args, **kwargs):
            # Set the historical permission codename, so if the permission is deleted,
            # we don't just have an id that may not be the same on the server.
            self.historical_permission_codename = self.permission.codename
            self.historical_permission_content_type_app_label = self.permission.content_type.app_label
            self.historical_permission_content_type_model_name = self.permission.content_type.model

            super().save(*args, **kwargs)


class State(models.Model):
    """
    A particular condition an object of the workflow can have.
    """

    workflow = models.ForeignKey(
        "Workflow",
        on_delete=models.CASCADE,
    )
    code = models.CharField(max_length=255, db_index=True)
    name = models.CharField(max_length=255)
    formatted_name_lookup_expression = "name"

    class Meta(BaseModelMeta):
        default_related_name = "states"
        constraints = [models.UniqueConstraint(fields=["workflow", "code"], name="unique_state_code")]
        ordering = ["code"]

    def __str__(self):
        return f"name: {self.name}, code: {self.code}"


class StatePermission(models.Model):
    """
    The state of an object can grant additional or deny existing permissions at a row level.
    """

    state = models.ForeignKey(
        "State",
        on_delete=models.CASCADE,
    )
    permission = models.ForeignKey(
        "auth.Permission",
        on_delete=models.CASCADE,
    )
    historical_permission_codename = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_app_label = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_model_name = models.CharField(max_length=100, blank=True)
    group = models.ForeignKey(
        "auth.Group",
        on_delete=models.CASCADE,
    )
    historical_group_name = models.CharField(max_length=150, blank=True)
    grant_or_deny = models.BooleanField()  # True = grant, False = deny

    class Meta(BaseModelMeta):
        default_related_name = "state_permissions"
        constraints = [models.UniqueConstraint(fields=["state", "permission", "group"], name="unique_state_permission")]
        ordering = ["historical_permission_codename"]

    def __str__(self):
        # When debugging where an object has been deleted, name it from its last recorded values
        # rather than blow up.
        deleted_state = False
        try:
            state = self.state
        except ObjectDoesNotExist:
            deleted_state = True
            if self.state_id is not None:
                state = last_recorded(State, self.state_id)
            else:
                state = None

        deleted_permission = False
        try:
            permission = self.permission
        except ObjectDoesNotExist:
            deleted_permission = True
            permission = self.historical_permission_codename

        return (
            f"{'deleted ' if deleted_state else ''}state: {state}, "
            f"{'deleted ' if deleted_permission else ''}permission: {permission}, "
            f"grant_or_deny: {'grant' if self.grant_or_deny else 'deny'}"
        )

    if django.VERSION >= (6, 0):

        def save(self, **kwargs):
            # Set the historical permission codename, so if the permission is deleted,
            # we don't just have an id that may not be the same on the server.
            self.historical_permission_codename = self.permission.codename
            self.historical_permission_content_type_app_label = self.permission.content_type.app_label
            self.historical_permission_content_type_model_name = self.permission.content_type.model
            self.historical_group_name = self.group.name
            super().save(**kwargs)
    else:

        def save(self, *args, **kwargs):
            # Set the historical permission codename, so if the permission is deleted,
            # we don't just have an id that may not be the same on the server.
            self.historical_permission_codename = self.permission.codename
            self.historical_permission_content_type_app_label = self.permission.content_type.app_label
            self.historical_permission_content_type_model_name = self.permission.content_type.model
            self.historical_group_name = self.group.name
            super().save(*args, **kwargs)


class InitialState(models.Model):
    """
    The initial state of an object of the workflow.
    """

    workflow = models.OneToOneField(
        "Workflow",
        on_delete=models.CASCADE,
        related_name="initial_state",
    )
    state = models.ForeignKey(
        "State",
        on_delete=models.CASCADE,
    )

    class Meta(BaseModelMeta):
        default_related_name = "initial_states"
        constraints = [models.UniqueConstraint(fields=["workflow", "state"], name="unique_workflow_initial_state")]
        ordering = ["workflow__code", "state__code"]

    def __str__(self):
        # When debugging where an object has been deleted, name it from its last recorded values
        # rather than blow up.
        deleted_workflow = False
        try:
            workflow = self.workflow
        except ObjectDoesNotExist:
            deleted_workflow = True
            if self.workflow_id is not None:
                workflow = last_recorded(Workflow, self.workflow_id)
            else:
                workflow = None

        deleted_state = False
        try:
            state = self.state
        except ObjectDoesNotExist:
            deleted_state = True
            if self.state_id is not None:
                state = last_recorded(State, self.state_id)
            else:
                state = None

        return (
            f"{'deleted ' if deleted_workflow else ''}workflow: {workflow}, "
            f"{'deleted ' if deleted_state else ''}state: {state} "
        )


class Transition(models.Model):
    """
    A transition is a change to a target state. Transitions can have multiple sources.
     Transitions can be executed by users.
    """

    workflow = models.ForeignKey(
        "Workflow",
        on_delete=models.PROTECT,
    )
    code = models.CharField(max_length=255, db_index=True)
    name = models.CharField(max_length=255)
    target = models.ForeignKey(
        "State",
        on_delete=models.PROTECT,
    )

    class Meta(BaseModelMeta):
        default_related_name = "transitions"
        constraints = [
            models.UniqueConstraint(fields=["workflow", "code"], name="unique_transition_code"),
        ]
        ordering = ["code"]

    def __str__(self):
        # When debugging where an object has been deleted, name it from its last recorded values
        # rather than blow up.
        deleted_state = False
        try:
            state = self.target
        except ObjectDoesNotExist:
            deleted_state = True
            if self.target_id is not None:
                state = last_recorded(State, self.target_id)
            else:
                state = None

        return f"name: {self.name}, code: {self.code}, {'deleted ' if deleted_state else ''}target: {state}"


class TransitionPermission(models.Model):
    """
    One permission that a user must hold to execute a transition.

    ``check_transition_permission`` allows the transition only when it has at least one row and
    the user holds every permission that the rows name. It checks those permissions against the
    object so that state rules and row-level hooks apply. It denies a transition with no rows to
    every user, superusers included. Only programmatic use (``user=None``) passes the check for
    such a transition, which keeps it for system use.
    """

    transition = models.ForeignKey(
        "Transition",
        on_delete=models.CASCADE,
    )
    permission = models.ForeignKey(
        "auth.Permission",
        on_delete=models.CASCADE,
    )
    historical_permission_codename = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_app_label = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_model_name = models.CharField(max_length=100, blank=True)

    class Meta(BaseModelMeta):
        default_related_name = "transition_permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["transition", "permission"],
                name="unique_transition_permission",
            )
        ]
        ordering = ["historical_permission_codename"]

    def __str__(self):
        # When debugging where an object has been deleted, name it from its last recorded values
        # rather than blow up.
        deleted_transition = False
        try:
            transition = self.transition
        except ObjectDoesNotExist:
            deleted_transition = True
            if self.transition_id is not None:
                transition = last_recorded(Transition, self.transition_id)
            else:
                transition = None

        deleted_permission = False
        try:
            permission = self.permission
        except ObjectDoesNotExist:
            deleted_permission = True
            permission = self.historical_permission_codename

        return (
            f"{'deleted ' if deleted_transition else ''}transition: {transition}, "
            f"{'deleted ' if deleted_permission else ''}permission: {permission}"
        )

    if django.VERSION >= (6, 0):

        def save(self, **kwargs):
            # Set the historical permission codename, so if the permission is deleted,
            # we don't just have an id that may not be the same on the server.
            self.historical_permission_codename = self.permission.codename
            self.historical_permission_content_type_app_label = self.permission.content_type.app_label
            self.historical_permission_content_type_model_name = self.permission.content_type.model
            super().save(**kwargs)
    else:

        def save(self, *args, **kwargs):
            # Set the historical permission codename, so if the permission is deleted,
            # we don't just have an id that may not be the same on the server.
            self.historical_permission_codename = self.permission.codename
            self.historical_permission_content_type_app_label = self.permission.content_type.app_label
            self.historical_permission_content_type_model_name = self.permission.content_type.model
            super().save(*args, **kwargs)


class TransitionSource(models.Model):
    """
    A transition can have multiple sources.
    """

    transition = models.ForeignKey(
        "Transition",
        on_delete=models.PROTECT,
    )
    source = models.ForeignKey(
        "State",
        on_delete=models.PROTECT,
    )
    # This transition is intentionally ignored (no-op) when applied from this source state.
    ignored = models.BooleanField(default=False)

    class Meta(BaseModelMeta):
        default_related_name = "transition_sources"
        constraints = [
            models.UniqueConstraint(
                fields=["transition", "source"],
                name="unique_transition_source",
            )
        ]
        ordering = ["source__code", "transition__code"]

    def __str__(self):
        # When debugging where an object has been deleted, name it from its last recorded values
        # rather than blow up.
        deleted_transition = False
        try:
            transition = self.transition
        except ObjectDoesNotExist:
            deleted_transition = True
            if self.transition_id is not None:
                transition = last_recorded(Transition, self.transition_id)
            else:
                transition = None

        deleted_state = False
        try:
            state = self.source
        except ObjectDoesNotExist:
            deleted_state = True
            if self.source_id is not None:
                state = last_recorded(State, self.source_id)
            else:
                state = None

        return (
            f"{'deleted ' if deleted_transition else ''}transition: {transition}, "
            f"{'deleted ' if deleted_state else ''}source: {state}"
        )


class ObjectStateProxy(models.Model):
    """
    A view that adds workflow's content type as a calculated field on object state.
    Used for the object_states_proxy relation (``ObjectStatesRelation``) that workflow adds to each workflow
    model.
    """

    workflow = models.ForeignKey(
        "Workflow",
        on_delete=models.DO_NOTHING,
    )
    object_id = ObjectKeyField()
    state = models.ForeignKey(
        "State",
        on_delete=models.DO_NOTHING,
    )

    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.DO_NOTHING,
    )
    object_state = models.ForeignKey(
        "ObjectState",
        on_delete=models.DO_NOTHING,
    )

    class Meta(BaseModelMeta):
        managed = False
        db_table = "vueda_workflow_objectstateproxy"
        default_related_name = "object_states_proxy"

    def __str__(self):
        return f"workflow: {self.workflow}, object:{self.object}, state:{self.state}"

    @property
    def object(self):
        """Return the workflow object that this row belongs to.

        The value is ``None`` when the object no longer exists. ``object_id`` holds the key as text, so the
        key's own field turns it back into a key value first. A ``GenericForeignKey`` would skip that step,
        and it does not support composite primary keys.
        """
        model = self.content_type.model_class()
        key = model._meta.pk.to_python(self.object_id)
        return model._base_manager.using(self._state.db).filter(pk=key).first()


class ObjectState(models.Model):
    """
    A workflow object is a row in the database that represents an object that has a workflow and a state.
    """

    workflow = models.ForeignKey(
        "Workflow",
        on_delete=models.PROTECT,
    )
    object_id = models.TextField()
    state = models.ForeignKey(
        "State",
        on_delete=models.PROTECT,
    )
    formatted_name_lookup_expression = "state__name"

    class Meta(BaseModelMeta):
        default_related_name = "object_states"
        constraints = [
            models.UniqueConstraint(
                fields=["workflow", "object_id"],
                name="unique_object_state",
            )
        ]

    def __str__(self):
        return f"workflow: {self.workflow}, object:{self.object_id}, state:{self.state}"


# ``Workflow`` subclasses ``Lookup``, so the ``class Vueda.History`` contributor already registered
# it. The models below are plain ``models.Model`` subclasses, which that contributor never sees, so
# they register directly. Every workflow record then lands in an event model carrying the same
# context field, append-only behaviour, and mandatory exclusions as a policy-driven model.
track_model(WorkflowPermission)
track_model(State)
track_model(StatePermission)
track_model(InitialState)
track_model(Transition)
track_model(TransitionPermission)
track_model(TransitionSource)
track_model(ObjectState)


def get_workflow_for_model(model) -> Workflow:
    """Return the ``Workflow`` of ``model``, which enables ``class Vueda.Workflow``.

    Every read of a workflow model's definition goes through here, so a missing one raises
    ``WorkflowNotConfiguredError`` wherever it is first needed instead of reading as "no workflow".
    A proxy resolves to its concrete model's definition.
    """
    workflow = Workflow.objects.filter(content_type=ContentType.objects.get_for_model(model)).first()
    if workflow is None:
        raise WorkflowNotConfiguredError(model._meta.concrete_model)
    return workflow


def object_state_events(instance):
    """Name the workflow state changes of ``instance`` for its history.

    These are the ``update`` events of the object's ``ObjectState`` row. The row's ``insert`` records
    the object's initial state rather than a transition, so history leaves it out. Returns ``None``
    when the model does not enable workflow or the object has no ``ObjectState`` row.
    """
    if not workflow_enabled(instance):
        return None
    object_state = instance.object_state
    if object_state is None:
        return None
    return Events.objects.tracks(object_state).filter(pgh_label="update")


@contextmanager
def _transition_action(transition, user=None):
    """Run a transition's writes inside one action, so its state change and side effects group together.

    Inside an open action, such as a request or a task, the transition joins it and the action keeps
    its own name. Otherwise the transition opens an action labelled with its code, acting as ``user`` or,
    without one, the system user.
    """
    if action_is_open():
        yield
        return
    acting_user = user if user is not None else get_system_user()
    with audited_action(transition.code, user=acting_user.pk):
        yield


def objects_without_object_state(model, workflow):
    """Return the objects of ``model`` that have no ``ObjectState`` row in ``workflow``.

    Read through the base manager, so a default manager that hides rows does not hide them here. An
    object in this queryset has no current state, which leaves it out of state filters and state
    grants and makes its transitions fail. ``backfillworkflowstates`` gives each one the initial state.
    """
    # manage_state_objects in vueda.workflow.migration_generation.operations runs the same query with a
    # migration's models. Change both together.
    with_state = ObjectState.objects.filter(workflow=workflow, object_id=key_text_expression(model, outer=True))
    return model._base_manager.exclude(Exists(with_state))


def _permitted_transition_ids(
    model: type["WorkflowModelMethods"],
    transitions: list[Transition],
    state_by_object: dict[str, int],
    user: User,
) -> list[int]:
    """
    Return the ids of ``transitions`` that ``user`` may take on at least one of the objects in
    ``state_by_object``, which maps an object's key, as its object state holds it, to the id of that
    object's current state.

    The loop runs object by object rather than transition by transition, so each object's workflow,
    state, and state rules resolve once inside its own ``cached_workflow_state()`` block. A
    transition already permitted on an earlier object is not asked about again.
    """
    sources_by_transition: dict[int, set[int]] = {}
    for transition_id, source_id in TransitionSource.objects.filter(
        transition__in=[transition.id for transition in transitions],
    ).values_list("transition_id", "source_id"):
        sources_by_transition.setdefault(transition_id, set()).add(source_id)
    permitted_ids = set()
    # ``state_by_object`` names these objects explicitly, so read them past any default manager
    # filtering, the same way the object state lookup that produced it does.
    keys = [model._meta.pk.to_python(object_id) for object_id in state_by_object]
    for instance in model._base_manager.filter(pk__in=keys):
        state_id = state_by_object[serialized_pk(instance)]
        candidates = [
            transition
            for transition in transitions
            if transition.id not in permitted_ids and state_id in sources_by_transition.get(transition.id, ())
        ]
        if not candidates:
            continue
        with instance.cached_workflow_state():
            for transition in candidates:
                if instance.check_transition_permission(transition, user):
                    permitted_ids.add(transition.id)
    return [transition.id for transition in transitions if transition.id in permitted_ids]


class WorkflowModelMethods:
    """
    Model-level utility methods for objects with workflow.

    A model does not subclass this directly. ``class Vueda.Workflow`` with ``enabled = True`` makes
    the workflow app append it to the model's bases once Django prepares the model, so it sits last
    in the method resolution order. A method the model or any of its bases defines takes precedence,
    and an override can still call ``super()`` to reach the default here.
    """

    # Populated only inside ``cached_workflow_state``; ``None`` means "read through to the database".
    _workflow_state_cache: dict | None = None

    def create_object_state(self):
        """
        Create a workflow object for this object.
        """
        workflow = self.workflow
        ObjectState.objects.create(
            workflow=workflow,
            object_id=object_key_text(type(self), self),
            state=workflow.initial_state.state,
        )

    @classmethod
    def get_content_type(cls) -> ContentType:
        """Return the ``ContentType`` for this model class. Result is cached by Django."""
        # get_for_model() is cached
        return ContentType.objects.get_for_model(cls)

    @contextmanager
    def cached_workflow_state(self) -> Iterator[None]:
        """
        Hold this object's ``workflow`` and ``object_state`` for the duration of the block.

        One authorization pass reads both repeatedly: ``check_state_permission`` resolves the
        current state for every permission it is asked about, and ``VuedaUserMixin.has_perm``
        reads the workflow to decide whether state rules apply at all. Without this, each read
        is a fresh query.

        The cache is scoped to a block rather than to the instance on purpose. ``execute_transition``
        checks a transition, takes a row lock, and checks again against the locked row, and that
        second check has to observe any state written in between. Nested blocks reuse the
        outermost cache and leave it to the outermost block to clear.
        """
        if self._workflow_state_cache is not None:
            yield
            return
        self._workflow_state_cache = {}
        try:
            yield
        finally:
            self._workflow_state_cache = None

    @property
    def workflow(self) -> Workflow:
        """Return the ``Workflow`` configured for this model. Raises ``WorkflowNotConfiguredError`` if none exists."""
        cache = self._workflow_state_cache
        if cache is not None and "workflow" in cache:
            return cache["workflow"]
        workflow = get_workflow_for_model(type(self))
        if cache is not None:
            cache["workflow"] = workflow
        return workflow

    @property
    def object_state(self) -> ObjectState | None:
        """Return the ``ObjectState`` record for this instance, or ``None`` if not yet created."""
        cache = self._workflow_state_cache
        if cache is not None and "object_state" in cache:
            return cache["object_state"]
        # Read directly rather than through object_states_proxy, whose manager matches the key in Python form.
        object_state = (
            ObjectState.objects.select_related("state")
            .filter(workflow__content_type=self.get_content_type(), object_id=object_key_text(type(self), self))
            .first()
        )
        if cache is not None:
            cache["object_state"] = object_state
        return object_state

    @property
    def workflow_state(self) -> State | None:
        """Return the current ``State`` for this instance, or ``None`` if no state exists."""
        object_state = self.object_state
        return object_state and object_state.state

    def available_transitions(self, user: User | None = None) -> QuerySet[Transition]:
        """
        Returns available transitions for this object.

        Empty when ``user`` does not hold the workflow's configured permissions for this object
        (see ``has_workflow_permission``), including when the workflow configures none.

        The whole pass runs inside one ``cached_workflow_state()`` block, so the object's workflow,
        current state, and state rules are read once rather than once per candidate transition.
        """
        with self.cached_workflow_state():
            # has_workflow_permission resolves the workflow first, so a missing definition is still
            # reported as one rather than as a denial. A user without the workflow permissions for this
            # object has nothing to take, which object-transitions reports as a denial. Here it is an
            # empty result, so a list or detail response that includes valid_transitions still succeeds
            # for a reader.
            if not self.has_workflow_permission(user, obj=self):
                return Transition.objects.none()
            transitions = self.fast_available_transitions()
            return transitions.filter(pk__in=[t.id for t in transitions if self.check_transition_permission(t, user)])

    def fast_available_transitions(self) -> QuerySet[Transition]:
        """
        Returns available transitions for this object without permission checks.
        """
        transitions = (
            Transition.objects.filter(
                workflow=self.workflow,
                transition_sources__source=self.workflow_state,
                transition_sources__ignored=False,
            )
            .select_related("target")
            .all()
        )
        return transitions

    @classmethod
    def available_transitions_for(
        cls,
        objs: list["WorkflowModelMethods"] | list | QuerySet["WorkflowModelMethods"],
        user: User | None = None,
    ) -> QuerySet[Transition]:
        """
        Returns available transitions for a list of objects.

        ``objs`` holds instances or primary key values. A transition is available when at least one of
        ``objs`` sits in one of its source states and ``user`` may take it on that object. This matches
        the source-state filter, which admits a transition leaving any of the objects' states rather
        than all of them.

        ``check_transition_permission`` resolves ``user.has_perms(perms, obj=...)``, so the answer
        depends on the object it receives. This classmethod therefore loads the concrete instances
        and asks each candidate object rather than asking the model class.
        """
        workflow = get_workflow_for_model(cls)
        if not cls.has_workflow_permission(user):
            raise PermissionDenied(
                f"User {user.get_username()!r} does not have workflow permissions for {cls.get_content_type()!r}"
            )
        state_by_object = dict(
            ObjectState.objects.filter(
                workflow__content_type=cls.get_content_type(),
                object_id__in=[object_key_text(cls, obj) for obj in objs],
            ).values_list("object_id", "state")
        )
        transitions = (
            Transition.objects.filter(
                workflow=workflow,
                transition_sources__source__in=set(state_by_object.values()),
            )
            .exclude(transition_permissions__isnull=True)
            .select_related("target")
            .all()
        )
        candidates = list(transitions)
        if user is None:
            # Programmatic use sees every candidate, matching ``check_transition_permission``.
            permitted_ids = [transition.id for transition in candidates]
        else:
            permitted_ids = _permitted_transition_ids(cls, candidates, state_by_object, user)
        return transitions.filter(pk__in=permitted_ids)

    @classmethod
    def has_workflow_permission(cls, user: User | None = None, obj: models.Model | None = None) -> bool:
        """
        Whether ``user`` holds the workflow's configured permissions.

        The one decision behind ``check_workflow_permission``, ``available_transitions``, and
        ``available_transitions_for``, so the endpoints and the ``valid_transitions`` field agree.

        ``user`` as None means programmatic use; pass Django's AnonymousUser to check an anonymous
        request. ``obj`` scopes the check to one object, so an object permission backend decides
        the configured workflow permissions the way it decides the target model's own. A workflow
        with no configured permissions denies every user, superusers included.

        A state rule is not a substitute for a configured workflow permission. State rules apply
        where a concrete object supplies the state, which is the object permission decision this
        check passes ``obj`` to, not a reason to skip the check.
        """
        if user is None:
            return True
        # An instance reads its workflow through the cached_workflow_state() block it may be in.
        workflow = obj.workflow if isinstance(obj, cls) else get_workflow_for_model(cls)
        workflow_permissions = [
            ".".join(permission_parts)
            for permission_parts in WorkflowPermission.objects.filter(
                workflow=workflow,
            ).values_list("permission__content_type__app_label", "permission__codename")
        ]
        return bool(workflow_permissions) and user.has_perms(workflow_permissions, obj=obj)

    @classmethod
    def check_workflow_permission(cls, user: User | None = None, obj: models.Model | None = None) -> bool:
        """
        Return True when ``user`` holds the workflow's configured permissions, else raise ``PermissionDenied``.

        See ``has_workflow_permission`` for the decision.
        """
        if cls.has_workflow_permission(user, obj=obj):
            return True
        workflow = get_workflow_for_model(cls)
        raise PermissionDenied(f"User {user.get_username()!r} does not have permission for workflow {workflow.code!r}.")

    def check_state_permission(
        self,
        perm: str,
        groups: Iterable[str] | Iterable[int] | QuerySet["Group"],
        caller: models.Model | None = None,
    ) -> bool | None:
        """
        Check whether the object's current state grants or denies ``perm`` for any of ``groups``.
        Returns ``True`` (grant), ``False`` (deny), or ``None`` (no state rule applies).
        When multiple rules match, deny takes precedence over grant.

        ``caller`` is the user ``groups`` belongs to. Passing it lets one ``cached_workflow_state()``
        block resolve that caller's rules once instead of once per permission. Without it every call
        resolves, which is what an uncached caller gets.
        """
        return self._state_permission_rules(groups, caller).get(perm.rsplit(".", maxsplit=1)[-1])

    def _state_permission_rules(
        self,
        groups: Iterable[str] | Iterable[int] | QuerySet["Group"],
        caller: models.Model | None = None,
    ) -> dict[str, bool]:
        """
        Every state rule that applies to this object for ``groups``, keyed by permission codename.

        One query resolves every codename the current state grants or denies. ``has_perm`` asks
        about one permission at a time, so a pass evaluating several against one object would
        otherwise pay a round trip for each.

        A codename absent from the mapping has no matching rule, which is the ``None`` that
        ``check_state_permission`` returns.

        The cache is keyed by ``caller`` rather than by the group set, so ``groups`` stays a
        subquery on the rule lookup and never becomes a query of its own. Each new block resolves
        again, so a caller whose group membership changed is read afresh on its next authorization
        pass even when the same user instance is reused.
        """
        cache = self._workflow_state_cache
        caller_key = (caller._meta.label, caller.pk) if caller is not None and caller.pk is not None else None
        if cache is not None and caller_key is not None:
            by_caller = cache.setdefault("state_permission_rules", {})
            if caller_key in by_caller:
                return by_caller[caller_key]

        matched = defaultdict(list)
        for codename, grant_or_deny in StatePermission.objects.filter(
            state=self.workflow_state,
            permission__content_type=self.get_content_type(),
            group__in=groups,
        ).values_list("permission__codename", "grant_or_deny"):
            matched[codename].append(grant_or_deny)
        rules = {}
        for codename, values in matched.items():
            # If multiple group rules match, deny takes precedence over grant.
            if any(value is False for value in values):
                rules[codename] = False
            elif any(value is True for value in values):
                rules[codename] = True
        if cache is not None and caller_key is not None:
            cache["state_permission_rules"][caller_key] = rules
        return rules

    def check_transition_permission(self, transition: Transition, user: User | None = None) -> bool:
        """
        user as None means superuser, pass django's AnonymousUser if you want to check for anonymous user.
        """
        # code should see all transitions
        if user is None:
            return True
        transition_permissions = [
            ".".join(x)
            for x in transition.transition_permissions.values_list(
                "permission__content_type__app_label", "permission__codename"
            )
        ]
        # check if user has all permissions, fail if there are no permissions
        # to guard auto transitions even from superusers
        if not transition_permissions:
            return False
        return user.has_perms(transition_permissions, obj=self)

    def allow_transition(self, transition: Transition, user: User | None = None) -> bool | str:
        """
        Check if transition is allowed for this object.
        return falsy or a string will raise a InvalidTransitionError exception in apply_transition

        Resolves only ``transition``. The cost does not grow with the number of other transitions
        leaving the current state. Use ``available_transitions`` when the permitted set itself is
        what is wanted.
        """
        with self.cached_workflow_state():
            # Resolved first, so a missing definition is reported as one rather than as a denial.
            workflow = self.workflow
            if user is not None and not WorkflowPermission.objects.filter(workflow=workflow).exists():
                raise PermissionDenied(f"No workflow permission(s) defined for {self.get_content_type()!r}")
            # The single-transition form of the source-state filter in fast_available_transitions.
            if not TransitionSource.objects.filter(
                transition=transition,
                transition__workflow=workflow,
                source=self.workflow_state,
                ignored=False,
            ).exists():
                return False
            return self.check_transition_permission(transition, user)

    def get_transition_warnings(self, transition: Transition, user: User | None = None) -> dict:
        """
        Hook returning advisory warnings for a transition, consulted before it is written.

        Override to report warnings that should gate the transition behind confirmation (HTTP 409)
        without denying it outright the way ``allow_transition`` does. Return the aggregate
        ``{field: [messages]}`` warnings dict (use ``"non_field_errors"`` for warnings not tied to a
        field). The default returns ``{}``, meaning no confirmation is required. See
        ``vueda.core.exceptions.gate_warnings`` for how the caller turns this into a 409.
        """
        return {}

    def get_transition(self, transition_code: str) -> Transition:
        """Return the ``Transition`` with the given code in this object's workflow. Raises ``Transition.DoesNotExist``
        if not found."""
        try:
            return Transition.objects.get(
                workflow=self.workflow,
                code=transition_code,
            )
        except Transition.DoesNotExist as e:
            raise Transition.DoesNotExist(
                f"Transition {transition_code!r} does not exist for workflow {self.workflow.code!r}."
            ) from e

    @staticmethod
    def _is_active_source(transition: Transition, state: State) -> bool:
        """Return True when ``state`` is a source of ``transition`` that is not marked ``ignored``."""
        return TransitionSource.objects.filter(transition=transition, source=state, ignored=False).exists()

    def should_ignore_transition_from_state(self, transition: Transition) -> bool:
        """
        Return True if the transition should be treated as a no-op from the current state.
        """
        return TransitionSource.objects.filter(
            transition=transition,
            source=self.workflow_state,
            ignored=True,
        ).exists()

    def check_transition(self, transition_code: str, user: User | None = None) -> tuple[Transition, User]:
        """
        Validate that ``transition_code`` can be applied by ``user``, without writing anything.

        Performs the same permission and ``allow_transition`` checks as ``apply_transition``
        (raising the same exceptions), and resolves the effective ``user`` (falling back to the
        acting user the history middleware records on the action, then the system user, exactly as
        ``apply_transition`` does). Callers that need to gate a transition on warnings (see ``get_transition_warnings``)
        before writing should call this first, then ``apply_checked_transition``.

        A refusal raises ``InvalidTransitionError``. The refusal raises its subclass ``AlreadyInTargetStateError`` when
        the object is already in the transition's target state and ``allow_transition`` returned no message. The state
        must also not be an active source of the transition. An active source is one that is not marked ``ignored``.
        """
        # One cache per call, so the second check under the row lock re-reads the state the lock protects.
        with self.cached_workflow_state():
            self.check_workflow_permission(user, obj=self)
            transition: Transition = self.get_transition(transition_code)
            if user is None:
                # History middleware records the acting user on the request's action, which is where
                # a caller that was given no user of its own finds one.
                acting_user_id = current_action_metadata().get("user")
                user = User.objects.filter(pk=acting_user_id).first() if acting_user_id else None
                if user is None:
                    user = get_system_user()
            if not self.check_transition_permission(transition, user):
                raise PermissionDenied(
                    f"User {user.get_username()!r} does not have permission for transition"
                    f" {transition.name}({transition.code!r})"
                )
            allowed_or_denied_or_denied_with_message = self.allow_transition(transition, user)
            if not allowed_or_denied_or_denied_with_message or isinstance(
                allowed_or_denied_or_denied_with_message, str
            ):
                denial_message = allowed_or_denied_or_denied_with_message or None
                if denial_message:
                    # A hook's own reason is a refusal, even for an object that sits in the target state.
                    raise InvalidTransitionError(denial_message)
                current_state = self.workflow_state
                if current_state is None:
                    raise InvalidTransitionError(f"{transition.name} is not available for an object with no state.")
                # An object that sits in the target state needs no change, so it raises the subclass that lets a
                # caller skip it instead of reporting it as blocked. When that state is also an active source of the
                # transition, the refusal came from the hook and not from the state, so it stays a refusal.
                if current_state.pk == transition.target_id and not self._is_active_source(transition, current_state):
                    raise AlreadyInTargetStateError(f"Already in the {current_state.name} state.")
                raise InvalidTransitionError(f"{transition.name} is not available from the {current_state.name} state.")
            return transition, user

    def apply_checked_transition(
        self, transition: Transition, user: User | None = None, dry_run: bool = False
    ) -> tuple[State, str | None]:
        """
        Write an already-authorized transition (as returned by ``check_transition``) without
        re-checking permissions or availability.

        Returns the target state and the object state's new revision, which is ``None`` when the
        object has no state row to record.
        """
        with _transition_action(transition, user):
            self.update_object_state(transition.target)
            self.on_transition(transition, user, dry_run)
        return transition.target, object_revision(self.object_state)

    def apply_transition(
        self, transition_code: str, user: User | None = None, dry_run: bool = False
    ) -> tuple[State, str | None]:
        """
        Apply a transition to the object.
        """
        transition, user = self.check_transition(transition_code, user)
        return self.apply_checked_transition(transition, user, dry_run)

    def fast_transition(self, transition_code: str) -> None:
        """
        Apply a transition without permission checks. Raises ``InvalidTransitionError``
        if the transition is not available from the current state, unless the
        ``TransitionSource`` is marked ``ignored``, in which case ``on_transition_ignored`` is called.
        """
        transition: Transition = self.get_transition(transition_code)
        transitions = self.fast_available_transitions()
        if transition not in transitions:
            if self.should_ignore_transition_from_state(transition):
                self.on_transition_ignored(transition)
                return
            raise InvalidTransitionError(
                f"Transition {transition_code!r} not available from state {self.workflow_state.code!r}"
            )
        with _transition_action(transition):
            self.update_object_state(transition.target)
            self.on_transition(transition)

    def update_object_state(self, state):
        """
        Write ``state`` as this object's current state.

        The write joins the open action. ``apply_checked_transition`` and ``fast_transition`` open one
        named after the transition when no action is open.
        """
        object_state = self.object_state
        object_state.state = state
        object_state.save()

    def on_transition(self, transition: Transition, user: User | None = None, dry_run: bool = False):
        """
        Override this method to add custom logic on transition.
        """

    def on_transition_ignored(self, transition: Transition, user: User | None = None):
        """
        Override this method to add custom logic when a transition is intentionally ignored.
        """


def ensure_object_state(sender, instance, raw=False, **kwargs):
    """``post_save`` receiver that gives a saved workflow object its ``ObjectState`` if it has none.

    It receives every model's saves, including a proxy's, whose sender is the proxy class. A raw save
    loads a fixture, which carries its own object state rows, so it creates nothing.
    """
    if raw or not isinstance(instance, WorkflowModelMethods):
        return
    if not instance.object_state:
        instance.create_object_state()
