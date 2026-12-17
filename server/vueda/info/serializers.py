"""Serializers for model metadata, field choices, and filterset choices in the info API."""

__all__ = (
    "FIELD_TYPE_MAPPING",
    "METHOD_MAPPING",
    "ModelInfoChoicesSerializer",
    "ModelInfoFilterSetChoicesSerializer",
    "ModelInfoSerializer",
    "UnnameableOrderingTermError",
)

import datetime
import re
from collections.abc import Iterable

import django_filters
from django.conf import settings
from django.contrib.admin.utils import NotRelationField
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.fields import RangeField
from django.core import validators
from django.core.exceptions import FieldDoesNotExist
from django.core.validators import EMPTY_VALUES
from django.core.validators import StepValueValidator
from django.db import connection
from django.db.models import Field as ModelField
from django.db.models import Model
from django.db.models import QuerySet
from django.db.models.constants import LOOKUP_SEP
from django.db.models.options import Options
from django.forms.widgets import Widget
from django.http import Http404
from django.utils.functional import cached_property
from django.utils.text import capfirst
from django.utils.translation import gettext
from django_filters.fields import ChoiceIterator
from django_filters.filters import AllValuesFilter
from django_filters.filters import AllValuesMultipleFilter
from django_filters.filters import Filter
from rest_flex_fields2.serializers import FlexFieldsSerializerMixin
from rest_framework import serializers
from rest_framework import viewsets  # noqa F401
from rest_framework.exceptions import PermissionDenied
from rest_framework.fields import _UnvalidatedField

from vueda.core.formatted_name import FORMATTED_NAME
from vueda.core.installed_apps import workflow_enabled
from vueda.core.open_api import conditional_extend_schema_field_decorator
from vueda.core.open_api import error_example_description
from vueda.core.open_api import error_example_value
from vueda.core.open_api import route_path
from vueda.core.ordering import expand_ordering_pk
from vueda.core.ordering import ordering_fields_entry_name
from vueda.core.ordering import ordering_path_field
from vueda.core.ordering import ordering_term_field_names
from vueda.core.ordering import ordering_term_is_ascending
from vueda.core.patch_django import get_permission_codename
from vueda.core.paths import PUBLIC_PATH_SEP
from vueda.core.paths import annotation_path_output_field
from vueda.core.paths import has_public_ordering_name
from vueda.core.paths import orm_ordering_path_to_public
from vueda.core.paths import query_path_field
from vueda.core.permissions import check_action_permission
from vueda.core.permissions import has_matching_state_grant
from vueda.core.permissions import permitted_extra_action_methods
from vueda.core.serializers import WRITE_ACTIONS
from vueda.core.serializers import CompositePrimaryKeyField
from vueda.core.serializers import VuedaExpandableFieldsSerializerMixin
from vueda.core.serializers import VuedaReadonlySerializer
from vueda.core.serializers.fields import FormattedNameField
from vueda.core.serializers.fields import relation_search_fields
from vueda.core.utils import implemented_builtin_actions
from vueda.info.field_resolution import resolve_serializer_field_model_field
from vueda.info.field_resolution import serializer_primary_key_field_name
from vueda.info.registration import get_lookup_field
from vueda.info.registration import get_registration
from vueda.info.registration import get_serializer_for_model
from vueda.info.registration import get_viewset_for_model
from vueda.info.registration import viewset_lookup_field
from vueda.info.registration import viewset_lookup_url_kwarg
from vueda.info.schema import MODEL_INFO_DETAIL_EXAMPLES
from vueda.info.schema import ModelInfoActionSerializer
from vueda.info.schema import ModelInfoColumnTotalsSerializer
from vueda.info.schema import ModelInfoExpandSerializer
from vueda.info.schema import ModelInfoFieldSerializer
from vueda.info.schema import ModelInfoFilterSerializer
from vueda.info.schema import ModelInfoOrderingSerializer
from vueda.info.schema import ModelInfoPermissionSerializer


def generated_label(text) -> str:
    """
    Put a label that model info generates in sentence case.

    The first letter becomes a capital, and the rest of the text keeps its casing. Words built from code names are
    lower case already, and a verbose name that a project wrote keeps its own capitals, so "ID is in" and "SKU code"
    stay as they are. Field labels and filter labels both go through this function, so the two follow one rule.

    Args:
        text: The label text.

    Returns:
        The label in sentence case.
    """
    return capfirst(str(text))


def routed_viewset_instance(viewset_class, request):
    """
    Return an instance of ``viewset_class`` that carries the attributes that the router gives every routed view.

    The instance gets ``request``, empty ``args`` and ``kwargs``, and no ``format_kwarg``. A permission class
    that reads ``view.request`` or ``view.kwargs`` then runs on it as it runs on a route that has no URL kwargs.
    """
    return viewset_class(request=request, args=(), kwargs={}, format_kwarg=None)


def iter_model_actions(called_viewset, request):
    """
    Yield the ``model_actions`` entries of the model that ``called_viewset`` serves, for the user of ``request``.

    ``called_viewset`` is an instance of the model's canonical viewset, which runs the permission checks. Its
    permission cache keeps each answer for the rest of the request. A caller that passes the same instance twice
    therefore pays for each check once.

    Each item is a pair. Its first value is ``True`` for an extra action and ``False`` for a built-in action.
    Its second value is the entry. Built-in actions come first, in the order that ``implemented_builtin_actions``
    returns. The entries are not sorted.

    A built-in action is yielded when ``check_action_permission`` passes it at model scope. An extra action is
    yielded when the viewset's ``get_allowed_extra_actions`` allows it. A viewset without that hook does not
    filter its extra actions, so an extra action of such a viewset is yielded only when the user passes at least
    one of its HTTP methods. With no request, every action is yielded.
    The generator checks each built-in action only when the caller asks for the next entry, so a caller that stops
    at the first entry skips the later built-in checks. ``get_allowed_extra_actions`` decides every extra action
    in one call, so a caller that reaches the extra actions pays for all of their checks.
    """
    viewset = type(called_viewset)
    user = request.user if request is not None else None
    lookup_url_kwarg = viewset_lookup_url_kwarg(viewset)

    # The class's queryset names the model without building a queryset, which can be costly.
    queryset = viewset.queryset if getattr(viewset, "queryset", None) is not None else called_viewset.get_queryset()
    meta = queryset.model._meta
    app_label = meta.app_label
    model_name = meta.model_name

    for action in implemented_builtin_actions(viewset):
        if user is not None and not check_action_permission(called_viewset, request, None, action):
            continue

        action_item_data = {
            "name": action,
            "description": f"{action} {app_label}.{model_name}",
            "detail": False,
            "bulk": False,
            "method_names": [METHOD_MAPPING[action]],
        }
        if action in ("destroy",):
            action_item_data["bulk"] = True

        if action not in ("list", "create"):
            action_item_data["detail"] = True
            action_item_data["parameters"] = [lookup_url_kwarg]
        yield False, action_item_data

    if hasattr(called_viewset, "get_allowed_extra_actions"):
        allowed_extra_actions = called_viewset.get_allowed_extra_actions(request)
    else:
        allowed_extra_actions = None
    for extra_action in called_viewset.get_extra_actions():
        # Remove actions you are not allowed to do.
        if allowed_extra_actions is not None and extra_action.url_name not in allowed_extra_actions:
            continue

        method_names = permitted_extra_action_methods(called_viewset, request, None, extra_action)
        # A viewset with get_allowed_extra_actions has decided which extra actions to offer. One without it
        # offers every extra action, so drop one that the user passes no method of here.
        if allowed_extra_actions is None and not method_names:
            continue

        extra_action_data = {
            "name": extra_action.url_name,
            "description": f"{extra_action.url_name} {app_label}.{model_name}",
            "detail": extra_action.detail,
            "bulk": extra_action.bulk,
            "method_names": method_names,
            "url_path": extra_action.url_path,
        }
        if extra_action.detail:
            # The URL keyword names the object. The router passes the action every other argument
            # that a named group of its `url_path` pattern captures.
            extra_action_data["parameters"] = [lookup_url_kwarg] + [
                name for name in re.compile(extra_action.url_path).groupindex if name != lookup_url_kwarg
            ]
        yield True, extra_action_data


# The CRUD actions, as Django names them. get_permission_codename renames each through PERMISSION_NAMES_MAPPING.
MODEL_INFO_CODENAME_ACTIONS = ("add", "view", "change", "delete", "list")
# The actions that a VuedaReadonlySerializer offers.
MODEL_INFO_READONLY_CODENAME_ACTIONS = ("view", "list")


def model_info_codenames(model, serializer):
    """
    Return the codenames of the CRUD permissions that ``serializer`` offers on ``model``, without the app label.

    A ``VuedaReadonlySerializer`` offers only the ``read`` and ``list`` codenames. Every other serializer offers all
    five. ``PERMISSION_NAMES_MAPPING`` renames each codename, as for every other permission check.
    """
    if serializer is not None and issubclass(serializer, VuedaReadonlySerializer):
        actions = MODEL_INFO_READONLY_CODENAME_ACTIONS
    else:
        actions = MODEL_INFO_CODENAME_ACTIONS
    return tuple(get_permission_codename(action, model._meta) for action in actions)


def model_info_is_permitted(content_type, request, view=None):
    """
    Return whether the user of ``request`` may read the model info of the model that ``content_type`` names.

    A model registered with a viewset passes when ``iter_model_actions`` yields at least one action, which is
    when its ``model_actions`` list is not empty. A model registered with ``register_serializer`` has no
    actions. It passes when the user holds one of the model's CRUD codenames, or a workflow state grants one
    of them. ``model_info_codenames`` names those codenames, which ``model_permissions`` also lists.

    With no request, every model passes, as ``iter_model_actions`` yields every action then.

    ``view`` is the ``ModelInfoViewSet`` that serves the request. Its ``called_viewset`` gives the instance of the
    model's viewset that the response's ``model_actions`` also checks, so neither repeats the other's checks.

    A workflow state that denies a codename does not count here. A deny depends on the state of one object, and
    model info describes the model rather than any one object.

    ``content_type`` must name a registered model.
    """
    if request is None:
        return True

    registration = get_registration(content_type)
    viewset = registration["viewset"]
    if viewset is not None:
        if hasattr(view, "called_viewset"):
            called_viewset = view.called_viewset(viewset)
        else:
            called_viewset = routed_viewset_instance(viewset, request)
        return next(iter_model_actions(called_viewset, request), None) is not None

    model = content_type.model_class()
    permissions = tuple(
        f"{model._meta.app_label}.{codename}" for codename in model_info_codenames(model, registration["serializer"])
    )
    user = request.user
    return any(user.has_perm(permission) for permission in permissions) or has_matching_state_grant(
        model, user, permissions
    )


class UnnameableOrderingTermError(Exception):
    """
    An ordering term ``model_ordering`` can't report under a single field name.

    Every name in ``model_ordering`` is a name a client sends back in ``?o=``, so a term has to
    reference exactly one field to be reported. An expression built on no column (``Now()``,
    ``Random()``) has no name to report, and one built on several (``Concat("first_name",
    "last_name")``) has no single name that stands for the sort it performs — listing both would say
    the rows arrive sorted by the first and then the second, which is not what such an expression
    does.

    A path that contains ``.`` or ``,`` has no name to send back either. A key transform on a
    ``JSONField`` can name any key, such as ``specs__v1.2``, but the dotted ``?o=`` name ``specs.v1.2``
    reads back as ``specs__v1__2``, a different path. See ``vueda.core.paths.has_public_ordering_name``.

    Raised by ``ModelInfoSerializer.get_ordering_data`` and handled where ordering metadata is
    assembled, alongside the paths that resolve to no field at all.
    """


METHOD_MAPPING = {
    "create": "post",
    "destroy": "delete",
    "list": "get",
    "partial_update": "patch",
    "retrieve": "get",
    "update": "put",
}


#: What ``django_filters.utils.verbose_field_name`` returns for a path it can't follow to model fields.
INVALID_FILTER_FIELD_NAME = "[invalid name]"

FIELD_TYPE_MAPPING = {
    "AutoField": "numeric",
    "BigAutoField": "numeric",
    "BigIntegerField": "numeric",
    "BinaryField": "alpha",
    "BooleanField": "boolean",
    "CharField": "alpha",
    "DateField": "date",
    "DateTimeField": "datetime",
    "DecimalField": "numeric",
    "DurationField": "numeric",
    "FileField": "alpha",
    "FilePathField": "alpha",
    "FloatField": "numeric",
    "GenericIPAddressField": "alpha",
    "IntegerField": "numeric",
    "IPAddressField": "alpha",
    "JSONField": "alpha",
    "ManyToManyField": "alpha",
    "PositiveBigIntegerField": "numeric",
    "PositiveIntegerField": "numeric",
    "PositiveSmallIntegerField": "numeric",
    "SlugField": "alpha",
    "SmallAutoField": "numeric",
    "SmallIntegerField": "numeric",
    "TextField": "alpha",
    "TimeField": "time",
    "UUIDField": "alpha",
}


def _get_queryset_only_relation(
    field: serializers.Field, model_field: ModelField | None
) -> serializers.RelatedField | None:
    """
    Return the relation whose related model only its ``get_queryset()`` can give.

    That is a DRF relation that passes no ``queryset`` and has no model relation behind it, such as a write-only
    relation that ``create()`` handles. For a ``ManyRelatedField``, the relation is its ``child_relation``.

    Returns ``None`` for any other field. ``queryset`` or ``model_field.related_model`` gives its related model.

    Args:
        field: A serializer field.
        model_field: The model field behind ``field``. It is ``None`` when no model field is behind ``field``.
    """
    relation = field.child_relation if isinstance(field, serializers.ManyRelatedField) else field
    if (
        isinstance(relation, serializers.RelatedField)
        and relation.queryset is None
        and getattr(model_field, "related_model", None) is None
    ):
        return relation
    return None


def _opens_related_row(relation: serializers.RelatedField, related_model: type[Model]) -> bool:
    """
    Return whether the related model's routes can open a row by a value of ``relation``.

    That is true when all three conditions hold:

    - The relation's values are primary keys. A ``SlugRelatedField`` holds another field's values. A
      ``PrimaryKeyRelatedField`` with a ``pk_field`` holds the form that the ``pk_field`` gives each key, which the
      route may not accept.
    - The related model has a registered viewset that implements ``retrieve``.
    - That viewset addresses rows by primary key. A primary key cannot supply the value for any other
      ``lookup_field``.

    The result does not depend on the requesting user. The ``retrieve`` route still checks the user's permission.

    Args:
        relation: A relation field. For a ``ManyRelatedField``, pass its ``child_relation``.
        related_model: The model whose rows the relation's values name.
    """
    if not isinstance(relation, serializers.PrimaryKeyRelatedField) or relation.pk_field is not None:
        return False
    viewset = get_viewset_for_model(related_model)
    return (
        viewset is not None
        and "retrieve" in implemented_builtin_actions(viewset)
        and viewset_lookup_field(viewset, related_model) == related_model._meta.pk.name
    )


class ModelInfoSerializer(VuedaExpandableFieldsSerializerMixin, FlexFieldsSerializerMixin, serializers.ModelSerializer):
    """
    A serializer for providing metadata about models, including fields, actions, and permissions.

    This is a read-only serializer.

    Effectively, this is a custom model serializer for content types.
    """

    verbose_name = serializers.SerializerMethodField()
    verbose_name_plural = serializers.SerializerMethodField()
    workflow_enabled = serializers.SerializerMethodField()
    lookup_field = serializers.SerializerMethodField(
        help_text=(
            "Name of the field whose value addresses an object in the model's detail URLs and client routes: "
            "the `lookup_field` of the registered viewset. It is null when that field is the primary key, so the "
            "client addresses objects by the field that carries the primary key marker."
        )
    )

    class Meta:
        model = ContentType
        fields = ["id", "app_label", "model", "verbose_name", "verbose_name_plural", "workflow_enabled", "lookup_field"]
        expandable_fields = {
            "model_permissions": serializers.SerializerMethodField,
            "model_fields": serializers.SerializerMethodField,
            "model_actions": serializers.SerializerMethodField,
            "model_expands": serializers.SerializerMethodField,
            "model_ordering": serializers.SerializerMethodField,
            "model_filtering": serializers.SerializerMethodField,
            "model_column_totals": serializers.SerializerMethodField,
        }

    @cached_property
    def canonical(self):
        return get_registration(self.instance)

    def get_verbose_name(self, instance: object) -> str:
        return instance.model_class()._meta.verbose_name

    def get_verbose_name_plural(self, instance: object) -> str:
        return instance.model_class()._meta.verbose_name_plural

    def get_workflow_enabled(self, instance: object) -> bool:
        """Whether the model enables ``class Vueda.Workflow``, so a client may offer workflow controls.

        This describes the interface, not what the viewer may do. The workflow endpoints still decide
        which transitions a user may see and take.
        """
        return workflow_enabled(instance.model_class())

    def get_lookup_field(self, instance: object) -> str | None:
        """
        Name the field whose value addresses an object in the model's detail URLs and client routes.

        The name is the ``lookup_field`` of the model's registered viewset. It is ``None`` when that field is the
        primary key, which is DRF's default. The client then addresses objects by the field that carries the
        primary key marker in ``model_fields``.
        """
        model = instance.model_class()
        lookup_field = get_lookup_field(model)
        return None if lookup_field == model._meta.pk.name else lookup_field

    @property
    def data(self):
        model = self.canonical["serializer"].Meta.model

        if workflow_enabled(model):
            # Local import, because the workflow app is optional. Raises WorkflowNotConfiguredError,
            # which the exception handler reports, when the model has no workflow definition.
            from vueda.workflow.models import get_workflow_for_model

            get_workflow_for_model(model)

        return super().data

    @conditional_extend_schema_field_decorator(ModelInfoPermissionSerializer(many=True))
    def get_model_permissions(self, instance):
        """
        Get the permissions for a model. Read-only serializers only ever expose list/retrieve
        actions, so their create/update/delete permissions (which may still exist in the
        database, since the model itself keeps the standard CRUD permission set) are filtered
        out here rather than restricted on the model.
        """
        permissions = Permission.objects.filter(content_type=instance)

        model = instance.model_class()
        serializer = get_serializer_for_model(model) if model is not None else None

        if serializer is not None and issubclass(serializer, VuedaReadonlySerializer):
            # The same codenames that let a user read a serializer-only model's info.
            permissions = permissions.filter(codename__in=model_info_codenames(model, serializer))

        return list(permissions.values("codename", "name"))

    def get_model_fields_min_data(self, field, model_field):
        if hasattr(model_field, "field"):
            model_field = model_field.field

        if hasattr(field, "min_value") and field.min_value is not None:
            return field.min_value

        elif model_field:
            # If the field has validators, are any of them MinValueValidator?
            if hasattr(model_field, "validators") and model_field.validators:
                for validator in model_field.validators:
                    if isinstance(validator, validators.MinValueValidator):
                        return validator.limit_value

            # Is the field a range field?
            range_field = model_field
            if getattr(field, "child", None) is not None and hasattr(field.child, "model_field"):
                # Or an array of range fields?
                range_field = field.child.model_field

            if isinstance(range_field, RangeField):
                try:
                    min_value, _ = connection.ops.integer_field_range(range_field.base_field.get_internal_type())
                except KeyError:
                    # The field is not an integer range field.
                    pass
                else:
                    return min_value

    def get_model_fields_max_data(self, field, model_field):
        if hasattr(model_field, "field"):
            model_field = model_field.field

        if hasattr(field, "max_value") and field.max_value:
            return field.max_value

        elif model_field and model_field:
            # If the field has validators, are any of them MaxValueValidator?
            if hasattr(model_field, "validators") and model_field.validators:
                for validator in model_field.validators:
                    if isinstance(validator, validators.MaxValueValidator):
                        return validator.limit_value

            # Is the field a range field?
            range_field = model_field
            if getattr(field, "child", None) is not None and hasattr(field.child, "model_field"):
                # Or an array of range fields?
                range_field = field.child.model_field

            if isinstance(range_field, RangeField):
                try:
                    _, max_value = connection.ops.integer_field_range(range_field.base_field.get_internal_type())
                except KeyError:
                    # The field is not an integer range field.
                    pass
                else:
                    return max_value

    @staticmethod
    def get_model_fields_db_field_type(field_name, model_field, many):
        if model_field is None:
            return

        if hasattr(model_field, "field"):
            model_field = model_field.field

        child_field = model_field.base_field if many and hasattr(model_field, "base_field") else None

        # Get the field type.
        if hasattr(model_field, "related"):
            field_type = model_field.related.get_internal_type()
        elif child_field is None:
            field_type = model_field.get_internal_type()
        else:
            field_type = child_field.get_internal_type()

        return field_type

    @staticmethod
    def get_model_fields_model_field_type(field_name, model_field, many):
        if model_field is None:
            return

        if hasattr(model_field, "field"):
            model_field = model_field.field

        child_field = model_field.base_field if many and hasattr(model_field, "base_field") else None

        # Get the field type.
        if child_field is None:
            field_type = model_field.__class__.__name__
        else:
            field_type = child_field.__class__.__name__

        return field_type

    @staticmethod
    def _get_serializer_type_field(model_field, many):
        """
        Return the serializer field whose class names a field's ``type_serializer``.

        That is the field itself, or the child of a list field. The result is ``None`` when ``model_field`` is.
        """
        if model_field is None:
            return None

        if hasattr(model_field, "field"):
            model_field = model_field.field

        child_field = model_field.child if many and hasattr(model_field, "child") else None

        if child_field is None or isinstance(child_field, _UnvalidatedField):
            return model_field
        return child_field

    @staticmethod
    def get_model_fields_serializer_field_type(field_name, model_field, many):
        type_field = ModelInfoSerializer._get_serializer_type_field(model_field, many)
        if type_field is None:
            return

        field_type = type_field.__class__.__name__

        # A ReadOnlyField carries no type of its own, so assume it is a CharField. A
        # FormattedNameField, or a subclass of it, serves a string under any field name.
        if field_type == "ReadOnlyField" or isinstance(type_field, FormattedNameField):
            field_type = "CharField"

        # formatted_name is always a string, whatever field class serves it: the built
        # FormattedNameField, or a serializer's own declaration such as a SerializerMethodField.
        if field_name == FORMATTED_NAME:
            field_type = "CharField"

        return field_type

    @staticmethod
    def get_model_fields_serializer_field_ancestors(field_name, model_field, many, field_type):
        """
        Return the serializer field classes that the field's ``type_serializer`` class inherits from.

        The names are in method resolution order, nearest first. They include only Django REST framework
        ``Field`` subclasses, and stop before ``Field`` itself. A client that has no mapping for
        ``type_serializer`` tries each ancestor in turn, so a project's subclass of a stock field gets the stock
        field's mapping.

        The list is empty when ``field_type`` is not the class name of the field, such as a ``ReadOnlyField``
        that is reported as a ``CharField``. The reported type then already names the mapping to use.

        The list is also empty for a nested serializer, including the ``ListSerializer`` that ``many=True``
        builds. The client renders a nested serializer as an inline and never looks it up in the type mappings.

        Args:
            field_name: The field's name on the serializer.
            model_field: The serializer field.
            many: Whether the field holds a list.
            field_type: The ``type_serializer`` that model info reports for the field.
        """
        type_field = ModelInfoSerializer._get_serializer_type_field(model_field, many)
        if type_field is None or field_type != type_field.__class__.__name__:
            return []
        if isinstance(type_field, serializers.BaseSerializer):
            return []
        return [
            klass.__name__
            for klass in type_field.__class__.__mro__[1:]
            if issubclass(klass, serializers.Field) and klass is not serializers.Field
        ]

    def get_model_fields_data(self, serializer, *, excluded_fields=frozenset(), context=None):
        fields = {}

        serializer_instance = serializer(context=context) if context else serializer()
        serializer_fields = serializer_instance.get_fields()
        pk_field = serializer_primary_key_field_name(serializer.Meta.model, serializer_fields)
        for field_name, field in serializer_fields.items():
            if field_name in excluded_fields:
                continue

            # A MultipleChoiceField holds a list of choices without being a ListField.
            many = isinstance(
                field, (serializers.ListField, serializers.ManyRelatedField, serializers.MultipleChoiceField)
            )
            if many:
                child_field = field.child if many and hasattr(field, "child") else None
                if isinstance(child_field, _UnvalidatedField):
                    many = False

            effective_label = field.label or generated_label(field_name.replace("_", " "))

            if isinstance(field, CompositePrimaryKeyField):
                model_field = serializer.Meta.model._meta.get_field(field_name)

            else:
                model_field, _unresolved_path = resolve_serializer_field_model_field(
                    serializer.Meta.model, field_name, field
                )

            field_type_db = self.get_model_fields_db_field_type(field_name, model_field, many)
            field_type_model = self.get_model_fields_model_field_type(field_name, model_field, many)
            field_type_serializer = self.get_model_fields_serializer_field_type(field_name, field, many)
            field_type_serializer_ancestors = self.get_model_fields_serializer_field_ancestors(
                field_name, field, many, field_type_serializer
            )

            field_data = {
                "choices": False,
                "hidden": field.style.get("hidden", False),
                "label": effective_label,
                "many": many,
                "read_only": field.read_only,
                "required": field.required,
                "type_db": field_type_db,
                "type_model": field_type_model,
                "type_serializer": field_type_serializer,
                "type_serializer_ancestors": field_type_serializer_ancestors,
            }
            # Sent only when a serializer field sets it, like the optional constraint keys below.
            if "list_default" in field.style:
                field_data["list_default"] = bool(field.style["list_default"])
            widget = getattr(field, "widget", None)
            if field.read_only and isinstance(field, (serializers.RelatedField, serializers.ManyRelatedField)):
                # A read-only relation field has no queryset to list, so it reports the related model
                # without choices.
                ro_meta = self._get_readonly_relation_meta(model_field)
                if ro_meta is not None:
                    field_data["app_label"] = ro_meta.app_label
                    field_data["model"] = ro_meta.model_name
            else:
                # Static choices need no queryset, so a field reports them whether it is read-only or writable.
                if _get_queryset_only_relation(field, model_field) is not None:
                    # get_choices_meta calls this relation's get_queryset(), which may read
                    # self.context["request"]. A field from get_fields() is not bound, so its context is empty
                    # until it is bound to the serializer that holds the context. Binding also sets
                    # field.label, so effective_label above must be read first.
                    field.bind(field_name, serializer_instance)
                choices, extra_data = self.get_model_field_choices(field, widget, serializer, model_field=model_field)
                field_data["choices"] = choices
                if extra_data:
                    field_data.update(extra_data)
            self._apply_field_constraints(field_data, field, model_field, field_name, pk_field)
            fields[field_name] = field_data
        return fields

    def _apply_field_constraints(self, field_data, field, model_field, field_name, pk_field):
        """Apply optional constraint metadata (help text, numeric limits, length, pk flag) to a field data dict."""
        if field.help_text is not None:
            field_data["help_text"] = field.help_text
        max_value = self.get_model_fields_max_data(field, model_field)
        if max_value is not None:
            field_data["max_value"] = max_value
        min_value = self.get_model_fields_min_data(field, model_field)
        if min_value is not None:
            field_data["min_value"] = min_value
        if hasattr(field, "max_length") and field.max_length:
            field_data["max_length"] = field.max_length
        if hasattr(field, "min_length") and field.min_length:
            field_data["min_length"] = field.min_length
        if hasattr(field, "max_digits") and field.max_digits:
            field_data["max_digits"] = field.max_digits
        if hasattr(field, "decimal_places") and field.decimal_places is not None:
            field_data["decimal_places"] = field.decimal_places
        if field_name == pk_field:
            field_data["pk"] = True

    @cached_property
    def write_exclusions(self):
        """
        The field names that each write action excludes, keyed by action.

        ``model_fields`` and ``model_expands`` both read this mapping. The property builds it once per
        serializer instance, so one model info response builds the canonical viewset and serializer once
        per action.

        The canonical serializer's ``excluded_fields_for_action`` decides, as it does on a real write. Each call
        gets a context whose view is the canonical viewset, with ``action`` set to one of ``WRITE_ACTIONS``. An
        action that excludes no field has no key.

        The mapping is empty for a serializer registered without a viewset. Such a serializer never receives a
        ``create`` or ``update`` request. It is also empty for a serializer without ``excluded_fields_for_action``.
        """
        viewset = self.canonical["viewset"]
        if viewset is None:
            return {}
        serializer = self.canonical["serializer"]
        request = self.context.get("request")
        exclusions = {}
        for action in WRITE_ACTIONS:
            view = viewset(request=request, args=(), kwargs={}, format_kwarg=None, action=action)
            excluded_fields_for_action = getattr(
                serializer(context={**self.context, "view": view}), "excluded_fields_for_action", None
            )
            if excluded_fields_for_action is None:
                return {}
            excluded = excluded_fields_for_action()
            if excluded:
                exclusions[action] = frozenset(excluded)
        return exclusions

    # re: naming, we don't want to conflict with super's get_fields, we are unrelated to that method
    @conditional_extend_schema_field_decorator(serializers.DictField(child=ModelInfoFieldSerializer()))
    def get_model_fields(self, instance):
        """
        Get the fields for a model and their own metadata.

        A field whose ``read_only`` is ``False`` gets ``read_only_actions`` when ``write_exclusions`` excludes it
        for one or more actions. That key lists those actions in ``WRITE_ACTIONS`` order.
        """
        # the front-end doesn't care about model fields, but serializer fields.
        # we need to get a canonical serializer for the model to determine what fields are available
        serializer = self.canonical["serializer"]  # type: serializers.ModelSerializer

        # self.context carries this request's view, for a canonical serializer that reads the view
        # while building its fields.
        fields = self.get_model_fields_data(serializer, context=self.context)

        # Added before get_field_model_info, so an override can correct the locks.
        write_exclusions = self.write_exclusions
        for field_name, field_data in fields.items():
            if field_data["read_only"]:
                continue
            read_only_actions = [
                action for action in WRITE_ACTIONS if field_name in write_exclusions.get(action, frozenset())
            ]
            if read_only_actions:
                field_data["read_only_actions"] = read_only_actions

        # Registration doesn't require the canonical serializer to inherit VuedaExpandableFieldsSerializerMixin,
        # so get_field_model_info may not exist.
        # The override gets the same context as the field data it corrects, so reading self.fields in it
        # builds the same fields.
        get_field_model_info = getattr(serializer(context=self.context), "get_field_model_info", None)
        if get_field_model_info is not None:
            fields = get_field_model_info(fields)

        return fields

    @conditional_extend_schema_field_decorator(ModelInfoActionSerializer(many=True))
    def get_model_actions(self, instance):
        """
        Get the actions for a model and their own metadata.
        Actions will be sorted by method action, followed by sorted extra actions.

        Each CRUD action is checked against its own required permission through
        :func:`vueda.core.permissions.check_action_permission`, called with no instance --
        model-scope discovery decides through ``has_permission`` alone, the same model-level
        check a CRUD action's own per-object discovery relies on before it ever reaches a row, so
        a matching workflow-state grant can settle a model-level denial here too. A model-level
        action describes what a requester might do on some instance of the model, not a guarantee
        that holds for every instance; the per-object surfaces (an object's own
        ``available_actions``) decide that separately, through ``has_object_permission``.

        Each extra action lists the HTTP methods that the requesting user passes, from
        :func:`vueda.core.permissions.permitted_extra_action_methods` with no instance. With no
        request, it lists every method that the action accepts.

        The permission checks run against a viewset instance that carries the attributes that the
        router gives every routed view: this request, empty ``args`` and ``kwargs``, and no
        ``format_kwarg``. A permission class that reads ``view.request`` or ``view.kwargs``
        therefore runs here as it runs on a route that has no URL kwargs.

        ``iter_model_actions`` builds each entry. For a model registered with a viewset, the model info gate on
        ``ModelInfoViewSet`` reads the same entries, so a user gets model info exactly when this list is not empty.
        A model registered with ``register_serializer`` always has an empty list. ``model_info_is_permitted``
        admits a user to its model info by the model's CRUD codenames instead.
        """
        viewset = self.canonical["viewset"]
        if viewset is None:
            return []

        # The ModelInfoViewSet shares one instance of the model's viewset with its permission check, so the checks
        # that decided access are not run again here.
        view = self.context.get("view")
        if hasattr(view, "called_viewset"):
            called_viewset = view.called_viewset(viewset)
        else:
            called_viewset = routed_viewset_instance(viewset, self.context.get("request"))

        builtin_actions = []
        extra_actions = []
        for is_extra_action, action_data in iter_model_actions(called_viewset, self.context.get("request")):
            (extra_actions if is_extra_action else builtin_actions).append(action_data)

        builtin_actions.sort(key=lambda x: x["name"])
        extra_actions.sort(key=lambda x: x["name"])
        return builtin_actions + extra_actions

    @conditional_extend_schema_field_decorator(ModelInfoExpandSerializer(many=True))
    def get_model_expands(self, instance):
        """
        Get the expands for a model and their own metadata.
        """
        # Similar to actions, we'll need to have a canonical serializer to determine what expands are available
        serializer = self.canonical["serializer"]  # type: type[serializers.ModelSerializer]

        # self.context carries this request, which generate_expand_model_info passes on to each expand's
        # serializer.
        serializer_instance = serializer(context=self.context)

        # Registration doesn't require the canonical serializer to inherit VuedaExpandableFieldsSerializerMixin,
        # so neither hook may exist. A serializer with no concept of expandable fields simply has no expands to
        # report.
        generate_expand_model_info = getattr(serializer_instance, "generate_expand_model_info", None)
        expands = (
            generate_expand_model_info(write_exclusions=self.write_exclusions)
            if generate_expand_model_info is not None
            else []
        )

        get_expand_model_info = getattr(serializer_instance, "get_expand_model_info", None)
        if get_expand_model_info is not None:
            expands = get_expand_model_info(expands)

        fields_param = settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]

        generic_foreign_key_names = {
            field.name for field in serializer.Meta.model._meta.private_fields if isinstance(field, GenericForeignKey)
        }

        for expand in expands:
            if fields_param in expand:
                for field in expand[fields_param].values():
                    field.setdefault("hidden", False)
            if expand["name"] in generic_foreign_key_names:
                expand["type_db"] = None
                expand["type_model"] = "GenericForeignKey"
                expand["type_serializer"] = "GenericForeignKeySerializer"

        return expands

    @conditional_extend_schema_field_decorator(ModelInfoColumnTotalsSerializer())
    def get_model_column_totals(self, instance):
        """
        The column totals a ``list`` request may ask for.

        A section of its own rather than a flag on each entry of ``model_fields``, because the two
        don't line up: ``model_fields`` is built from the canonical serializer, while
        ``column_totals`` lives on the viewset and names its totals after the client's columns. A
        total named ``product_price`` that no serializer field matches would have nowhere to be
        reported, and a client's display columns include ``foo__bar`` names ``model_fields`` doesn't
        carry either.

        ``fields`` are the declared total names, in declaration order; a client asks for the ones
        its visible columns can render.

        The section reports which totals exist, not the parameter that asks for them. A client
        sends the parameter from its own constant, so a project that changes
        ``settings.COLUMN_TOTALS_PARAM`` needs a matching client change. Reporting the parameter
        name here is part of the wider parameter-name discovery work, which lands after v3.0.0
        rather than a parameter at a time.

        A viewset with no ``column_totals``, or one whose declaration isn't a mapping, reports no
        fields -- the same thing its ``list`` action offers. ``vueda_info.E013`` reports the
        misconfigured declaration itself.

        Read from the ``column_totals`` attribute rather than through
        ``VuedaViewSet.get_declared_column_totals()``, which is what ``list`` and the OpenAPI schema
        call. Registration stores the viewset class, and that hook is an instance method whose
        override is free to depend on the request -- there is no instance here to ask, and no
        request to ask about. So ``column_totals`` is the advertised set: a viewset narrowing its
        totals per request through that hook still advertises everything it declares, and a client
        asking for one the hook withheld gets the 400 that ``get_requested_column_totals`` raises.
        A total that no declaration carries cannot be advertised here at all.
        """
        viewset = self.canonical["viewset"]
        column_totals = getattr(viewset, "column_totals", None) if viewset is not None else None
        if not isinstance(column_totals, dict):
            column_totals = {}

        return {
            "fields": list(column_totals),
        }

    def get_ordering_data(self, model, order_by, *, include_ascending=True, queryset=None):
        """
        Metadata for one ordering term: the field name a client sends to request it, that field's
        semantic type, and (unless ``include_ascending`` is false) the direction the term sorts in.

        A term is a plain field name, optionally ``-`` prefixed, or any expression ``order_by()``
        takes — an ``F(...).asc(nulls_first=True)``, or a scalar function such as ``Lower("name")`` or
        ``Coalesce("nickname", Value(""))``. Ordering expressions are mentioned near the bottom of
        https://docs.djangoproject.com/en/5.2/ref/models/options/#ordering.

        The name reported is the dotted public form of the field path as declared, not the path it
        resolved through: a ``formatted_name`` ordering is reported as ``formatted_name``, which is
        the name the client sends back in ``?o=`` (dotted, for a path that crosses a relation) and
        the name the queryset annotation carries, not the lookup expression behind it. The type comes
        from the column that path lands on, so it describes the field the client orders by rather
        than what a function wrapped around it returns — ``Length("name")`` reports ``name`` as
        ``alpha``, not the integer the expression sorts on.

        A path that ends in a transform is different, because the transform is part of the name that
        the client sends back. ``created__year`` is reported as ``created.year`` and typed from the
        transform's output field, so it is ``numeric`` rather than ``datetime``.

        When ``queryset`` is given, a term that names one of its annotations, or a transform on one,
        is reported under that name and typed from the annotation (see
        ``get_annotation_ordering_type``). A path that resolves as a model field is typed from the field
        first, so a ``formatted_name`` reached through a lookup expression keeps the type of the column
        it lands on. Without ``queryset``, an annotation name resolves to nothing, as any unknown name
        does.

        Raises ``UnnameableOrderingTermError`` for a term that references no field or more than one, since
        neither has a single name a client could send back. A path with no ``?o=`` name that reads back
        as the same path raises it too (see ``has_public_ordering_name``). Raises ``FieldDoesNotExist``
        for a path that names nothing.
        """
        field_names = ordering_term_field_names(order_by)
        if len(field_names) != 1 or not has_public_ordering_name(field_names[0]):
            raise UnnameableOrderingTermError(order_by)

        field_name = field_names[0]
        try:
            field_type = FIELD_TYPE_MAPPING.get(ordering_path_field(model, field_name).get_internal_type(), "alpha")
        except FieldDoesNotExist:
            if queryset is None:
                raise
            if field_name in queryset.query.annotations:
                field_type = self.get_annotation_ordering_type(queryset, field_name)
            else:
                # One resolution answers both questions: whether the path names an annotation with
                # transforms that Django can apply, and what the last transform outputs.
                output_field = annotation_path_output_field(queryset.query, field_name)
                if output_field is None:
                    raise
                field_type = FIELD_TYPE_MAPPING.get(output_field.get_internal_type(), "alpha")

        ordering_data = {"name": orm_ordering_path_to_public(field_name)}

        if include_ascending:
            ordering_data["ascending"] = ordering_term_is_ascending(order_by)

        ordering_data["type"] = field_type

        return ordering_data

    @staticmethod
    def names_queryset_annotation(queryset, path):
        """
        Whether ``path`` names an annotation that ``queryset`` carries, either by its own name or with
        transforms that Django can apply to it, such as ``launched__year``.

        A plain annotation name always counts, even when Django can't determine its type. Such an
        annotation, such as a ``Coalesce`` over mixed types, makes every query on the queryset fail
        with Django's own ``FieldError`` until it declares an ``output_field``, so it is not an ordering
        mistake. A path with transforms counts only when they resolve, so a misspelled
        ``launched__yaer`` names nothing.
        """
        # `annotation_path_output_field` is None for a path that doesn't start with an annotation too.
        return path in queryset.query.annotations or annotation_path_output_field(queryset.query, path) is not None

    @staticmethod
    def get_annotation_ordering_type(queryset, annotation_name):
        """
        The semantic type of a queryset annotation a client may order by.

        An annotation has no model field behind it to read a type from, so the type comes from the
        expression's own ``output_field``. Django resolves that for most expressions and refuses to
        guess for some — a ``Coalesce`` over mixed types raises ``FieldError`` rather than pick one —
        so an annotation whose type can't be resolved falls back to ``"alpha"``, the same way a column
        of an unmapped type does.

        A path that applies transforms to an annotation, such as ``ordered__year``, is typed from the
        output of its last transform. ``ordered.year`` is ``numeric`` even when ``ordered`` is a date.
        """
        # An expression whose output field has no `get_internal_type()` is reported as "alpha" too, as
        # `_column_total_annotation_zero` treats it: the metadata endpoint describes the viewset and
        # shouldn't fail over one annotation it can't type.
        try:
            internal_type = annotation_path_output_field(queryset.query, annotation_name).get_internal_type()
        except AttributeError:
            return "alpha"

        return FIELD_TYPE_MAPPING.get(internal_type, "alpha")

    def get_default_ordering_data(self, model, ordering, queryset=None):
        """
        Metadata for every term of a default ordering (a model's ``Meta.ordering``, or a viewset's
        own ``ordering``). The result is empty when any one of those terms can't be resolved.

        A default ordering only means something as a whole: rows arrive sorted by the first term,
        then by the second, and so on. Reporting only the terms that do resolve would tell the
        client the rows are sorted in an order they aren't, so an unresolvable term drops the whole
        default ordering rather than part of it. A term that names a field the model does not have
        is unresolvable, and the ``vueda_info.E006`` system check reports it. A term that names
        several fields at once, such as a ``Concat`` of two columns, is unresolvable as well: it has
        no single name that stands for the sort it performs (see ``UnnameableOrderingTermError``).
        ``VuedaOrderingFilter`` still accepts an explicit ``?o=`` request on each of those fields.
        What is dropped is the claim about how the rows currently arrive, not the fields themselves.

        A term naming an annotation that ``queryset`` carries, or a transform on one, is reported
        under that name and typed from the annotation (see ``get_ordering_data``). ``queryset`` is the
        viewset's own, built without a request, so it carries every annotation that its
        ``get_queryset`` and its manager add. A model's ``Meta.ordering`` with no viewset to read is
        resolved without one, and a name there that isn't a model field drops the default as any
        unknown name does.
        """
        if not ordering:
            return []

        # Like DRF's own OrderingFilter.get_default_ordering, `ordering` may be a bare string
        # instead of a list/tuple; iterating a string directly would walk it character by character
        # instead of treating it as a single field name.
        if isinstance(ordering, str):
            ordering = (ordering,)

        default = []
        for order_by in ordering:
            try:
                terms = expand_ordering_pk(model, order_by)
                data = [self.get_ordering_data(model, term, queryset=queryset) for term in terms]
            except (FieldDoesNotExist, NotRelationField, UnnameableOrderingTermError):
                # A default ordering term isn't guaranteed to resolve to a real model field path: a
                # field can be renamed or removed without its model's `Meta.ordering` being updated,
                # and a viewset's `ordering` can drift from the model it points at the same way. A
                # request that falls back to this ordering fails with a `FieldError` (DRF hands a
                # viewset's `ordering` to `order_by()` unvalidated, and a model's `Meta.ordering`
                # raises the same at SQL compile time), so there's no ordering to report. The
                # `vueda_info.E006` system check reports the declaration itself.
                #
                # An `UnnameableOrderingTermError` is a working ordering rather than a broken one, so
                # nothing fails at request time; there is just no field name to report it under.
                return []

            default.extend(data)

        return default

    @conditional_extend_schema_field_decorator(ModelInfoOrderingSerializer())
    def get_model_ordering(self, instance):
        """
        Return the ``model_ordering`` section: the ordering a list request gets when it sends no
        ``o``, and every field that ``o`` may name.

        ``default`` lists field names in order. It comes from the viewset's ``ordering`` when that is
        declared, and from the model's ``Meta.ordering`` otherwise. The two are never merged, and a
        viewset ``ordering`` that fails to resolve does not fall back to the model's. A model with no
        canonical viewset still reports its ``Meta.ordering``, and ``fields`` then holds only the
        fields that ordering reads.

        ``fields`` lists a ``name`` and a ``type`` per field, built from the viewset's
        ``ordering_fields`` the way DRF's ``OrderingFilter`` reads that attribute:

        - An explicit list reports each entry, whether it is a plain name or a
          ``(field_name, label)`` pair. The label is never reported.
        - ``"__all__"`` reports the model's own fields by field name (a foreign key as ``customer``,
          never ``customer_id``) and every annotation that the viewset's ``get_queryset`` adds.
        - An undeclared ``ordering_fields`` (``None``, DRF's default) reports the canonical
          serializer's readable fields by ``source`` (see ``get_default_ordering_field_sources``).
          Model properties and fields with no orderable path are left out.
        - An empty list offers nothing beyond the default ordering's fields.

        Every field that the default ordering reads is added to ``fields``, because
        ``VuedaOrderingFilter`` accepts ``o`` for each of them. Only the fields named in the
        reported ``default`` carry ``ascending``.

        Names and types follow these rules:

        - Each name is the dotted public form that a client sends back in ``o``.
        - ``"pk"`` is reported as the field behind it: ``id``, or each field of a
          ``CompositePrimaryKey`` (see ``expand_ordering_pk``).
        - ``formatted_name`` is reported under that name when the model stores it as a column or
          reaches it through ``formatted_name_lookup_expression``, and is typed from the column it
          lands on. A ``formatted_name`` computed by ``get_formatted_name()`` has no column, so it is
          left out (see ``ordering_path_field``). A related ``formatted_name`` is reported under
          its declared path, dotted.
        - A path that ends in a transform is reported under its own dotted path, typed from the
          transform's output field. ``created__year`` is reported as
          ``{"name": "created.year", "type": "numeric"}``.
        - A scalar function over one column is reported under that column, typed from the column,
          with ``ascending`` from the term's direction. ``Lower("name").desc()`` is reported as
          ``{"name": "name", "type": "alpha", "ascending": false}``, and ``Length("name")`` is typed
          ``alpha``.
        - An annotation is typed from its ``output_field``, or ``"alpha"`` when Django cannot resolve
          one (see ``get_annotation_ordering_type``). A path that applies transforms to an annotation,
          such as ``ordered__year``, is reported as ``ordered.year`` and typed from the last
          transform's output. Both are reported whether ``ordering_fields`` or the default ordering
          names them.
        - ``"?"`` in ``ordering_fields`` names no field, so it is not reported, although DRF accepts
          ``o=?`` for it and returns the rows in random order.
        - An entry that resolves to no field is left out, and the ``vueda_info.E006`` system check
          reports it.

        ``default`` is reported whole or not at all (see ``get_default_ordering_data``). It is empty
        when any term resolves to no field or annotation, or reads more than one column or none. Each
        column that a multi-column term reads still appears in ``fields``, without ``ascending``.

        The queryset is built from the viewset class with no request. A ``get_queryset`` that reads
        ``self.request`` raises here, so the model-info request fails. The ``vueda_info.E006`` system
        check skips that viewset for the same reason.
        """
        ordering_data = {
            "default": [],
            "fields": [],
        }

        # Similar to actions, we'll need to have a canonical viewset to determine what fields are available
        from vueda.core.viewsets import VuedaViewSet  # noqa F401

        viewset = self.canonical["viewset"]  # type: viewsets.VuedaViewSet
        if viewset is None:
            model = instance.model_class()
            queryset = None
        else:
            queryset = viewset().get_queryset()
            model = queryset.model

        # The viewset's `ordering` takes precedence over the model's `Meta.ordering`, matching the
        # actual ordering DRF applies at request time (see VuedaOrderingFilter), so the client doesn't
        # need to replicate that logic. It's one or the other in full, never a field-by-field merge,
        # and never a fall back to the model's when the viewset declares an ordering of its own that
        # can't be resolved.
        viewset_ordering = getattr(viewset, "ordering", None)
        default_ordering = viewset_ordering if viewset_ordering else model._meta.ordering

        default = self.get_default_ordering_data(model, default_ordering, queryset=queryset)
        ordering_data["default"] = [data["name"] for data in default]

        # Every field the default ordering references, whether or not the default itself could be
        # reported. `VuedaOrderingFilter.get_valid_fields` makes each of them an explicit `?o=`
        # target, so each belongs in `fields` even when the term it came from has no single name to
        # report under — a `Coalesce("name", "formatted_name")` default offers both columns
        # individually, and saying nothing about either would leave them orderable but unreachable
        # for a metadata-driven client.
        default_field_names = self.get_default_ordering_field_names(model, default_ordering, queryset=queryset)

        fields_by_name = {}
        if viewset is not None:
            # An annotation is a column the queryset builds rather than one the model declares, so it
            # has no field path to resolve. Every one the viewset offers is collected here and typed
            # from the annotation itself after the loop below, whether it was reached through
            # "__all__" or named outright, because DRF accepts both
            # (`OrderingFilter.get_valid_fields` reads `queryset.query.annotations`).
            queryset_annotations = queryset.query.annotations
            annotation_names = []

            # `ordering_fields = None` is DRF's own class default and means "not declared", not "no
            # ordering fields" (`OrderingFilter.get_valid_fields` falls back to
            # `get_default_valid_fields` for it), so a viewset that spells the default out explicitly
            # has to reach the same branch as one that omits the attribute. `ordering_fields = []` is
            # the declaration that offers nothing.
            ordering_fields = getattr(viewset, "ordering_fields", None)
            if ordering_fields is not None:
                # DRF's OrderingFilter treats the string "__all__" as a special value meaning "any
                # model field", not a literal field name, so it must be expanded here too. The
                # expansion covers the queryset's annotations as well as the model's own fields.
                if ordering_fields == "__all__":
                    # An annotation whose name contains a dot or a comma can be named in no `?o=`
                    # request (see `has_public_ordering_name`), so it is not offered either.
                    annotation_names = [name for name in queryset_annotations if has_public_ordering_name(name)]
                    order_bys = [field.name for field in model._meta.fields] + annotation_names
                else:
                    # An entry may be a plain field name or a `(field_name, label)` pair; DRF offers
                    # `?o=` the same field either way and uses the label only to caption its own
                    # browsable-API control. Reading the name off each entry here keeps a pair's
                    # field in `fields` — the loop below has no name to resolve otherwise, so the
                    # field would be orderable but invisible to a metadata-driven client. An entry
                    # DRF itself could read no name from is dropped, since it offers nothing.
                    order_bys = [name for name in map(ordering_fields_entry_name, ordering_fields) if name is not None]
                    # An entry naming an annotation resolves to no model field, so it would be
                    # dropped by the loop below and never reported. DRF accepts `?o=` on it and
                    # `vueda_info.E006` deliberately stays quiet about it, so leaving it out would
                    # make it orderable but invisible to every client. An entry that applies
                    # transforms to an annotation (`ordered__year`) is collected the same way. Either
                    # kind is left out when its `?o=` name can't read back as the same path, such as an
                    # annotation named `v1.2` (see `has_public_ordering_name`); `vueda_info.E006`
                    # reports that one.
                    annotation_names = [
                        name
                        for name in order_bys
                        if has_public_ordering_name(name) and self.names_queryset_annotation(queryset, name)
                    ]
            else:
                # When `ordering_fields` isn't declared, DRF's OrderingFilter defaults to allowing
                # ordering on any readable field of the canonical serializer, keyed by each field's
                # `source` rather than its serializer name (OrderingFilter.get_default_valid_fields).
                order_bys = self.get_default_ordering_field_sources(model)

            for order_by in order_bys:
                try:
                    terms = expand_ordering_pk(model, order_by)
                    field_data = [self.get_ordering_data(model, term, include_ascending=False) for term in terms]
                except (FieldDoesNotExist, NotRelationField, UnnameableOrderingTermError):
                    # Not every serializer field with a default source resolves to a real orderable
                    # model path (e.g. a computed field declared without an explicit `source`). DRF
                    # itself would error out ordering by one of these, so we don't advertise it
                    # either. An `ordering_fields` entry that doesn't resolve is a misconfiguration
                    # rather than an ordinary miss, and the `vueda_info.E006` system check reports it.
                    #
                    # `UnnameableOrderingTermError` can't arise from these in practice — DRF matches a
                    # `?o=` value against `ordering_fields` as a string, so an expression there would
                    # never match anything — but it is caught for the same reason: an entry that
                    # names no single field is one no client could ask for.
                    continue

                for data in field_data:
                    if data["name"] in fields_by_name:
                        # Two entries can name the same field: "pk" expands to field(s) that may
                        # also be named outright, and `ordering_fields = "__all__"` lists a composite
                        # primary key alongside the fields it is built from.
                        continue

                    fields_by_name[data["name"]] = data
                    ordering_data["fields"].append(data)

            # An annotation the loop above already resolved as a real field path — a `formatted_name`
            # reached through `formatted_name_lookup_expression` — keeps the type taken from that
            # path, which describes the column a client sorts on better than the annotation's own
            # output field does. The rest are named here, since nothing else would report them. An
            # annotation is a queryset-local name rather than a relation path, so it is not expected
            # to carry `__`, but it is translated the same way every other name in `fields_by_name`
            # is, so the two can never disagree about what an already-resolved name looks like.
            for annotation_name in annotation_names:
                public_name = orm_ordering_path_to_public(annotation_name)
                if public_name in fields_by_name:
                    continue

                data = {
                    "name": public_name,
                    "type": self.get_annotation_ordering_type(queryset, annotation_name),
                }
                fields_by_name[public_name] = data
                ordering_data["fields"].append(data)

        # VuedaOrderingFilter accepts an explicit `?o=` request on a default-ordering field even when
        # `ordering_fields` doesn't whitelist it, so every default field belongs in `fields` too. Both
        # passes below add what `ordering_fields` didn't already cover; only a field the reported
        # default actually names carries an `ascending` flag, since that flag describes the default.
        for name, field_type in default_field_names.items():
            if name not in fields_by_name:
                new_entry = {"name": name, "type": field_type}
                fields_by_name[name] = new_entry
                ordering_data["fields"].append(new_entry)

        for data in default:
            name = data["name"]
            existing = fields_by_name.get(name)
            if existing is not None:
                existing["ascending"] = data["ascending"]
            else:
                new_entry = {"name": name, "type": data["type"], "ascending": data["ascending"]}
                fields_by_name[name] = new_entry
                ordering_data["fields"].append(new_entry)

        return ordering_data

    def get_default_ordering_field_names(
        self, model: type[Model], ordering: str | Iterable, queryset: QuerySet | None = None
    ) -> dict[str, str]:
        """
        Every field a default ordering references, mapped to that field's semantic type, in the order
        the terms name them. An annotation that ``queryset`` carries counts as a field here, typed the
        way ``get_ordering_data`` types it.

        This is the field-by-field view of a default ordering, as opposed to the term-by-term view
        ``get_default_ordering_data`` reports. The two differ for a term that names more than one
        field: such a term has no single name to report the *default* under (see
        ``UnnameableOrderingTermError``), but each field it names is still a valid explicit ``?o=``
        target, so each is still a field to advertise.

        A name that is an annotation on ``queryset``, or a transform on one, is included under that
        name, typed the way ``get_ordering_data`` types it. A path that resolves to neither a field nor
        an annotation is skipped, for the same reason it is elsewhere: DRF would raise on it, so there is nothing to
        offer. The ``vueda_info.E006`` system check reports the declaration.

        Args:
            model: The model the ordering is declared against.
            ordering: The default ordering declaration.
            queryset: The viewset's own queryset, whose annotations the ordering may name. None
                for a model's ``Meta.ordering`` with no viewset to read.

        Returns:
            Field path -> semantic type, in declaration order.
        """
        if not ordering:
            return {}

        # As in `get_default_ordering_data`: a bare string is one field name, not a sequence of
        # characters.
        if isinstance(ordering, str):
            ordering = (ordering,)

        # Keyed by the name after `pk` expansion, so `setdefault` is what dedupes: "pk" and "id" in
        # the same declaration are one field, and the first term to name a field fixes its position.
        field_types = {}
        for term in ordering:
            for field_name in ordering_term_field_names(term):
                try:
                    for expanded in expand_ordering_pk(model, field_name):
                        data = self.get_ordering_data(model, expanded, include_ascending=False, queryset=queryset)
                        field_types.setdefault(data["name"], data["type"])
                except (FieldDoesNotExist, NotRelationField, UnnameableOrderingTermError):
                    continue

        return field_types

    def get_default_ordering_field_sources(self, model):
        """
        Replicates ``rest_framework.filters.OrderingFilter.get_default_valid_fields``: the field
        sources DRF allows ordering on when a viewset doesn't declare ``ordering_fields``.

        The serializer is built with this serializer's own ``context``, which carries the ``view``.
        Reading ``fields`` runs ``get_fields()``, and a serializer may need the view to decide what
        those fields are. DRF passes a context here for the same reason.

        The ``view`` in that context is the model-info viewset, not the viewset being described, so a
        serializer that varies its field set by ``view.action`` is resolved against ``retrieve`` on
        ``/info/`` rather than against ``list`` on the endpoint the client will call. Such a
        serializer can advertise a different set of ordering fields than that endpoint accepts. There
        is no context that fits every serializer. DRF's own ``get_default_valid_fields`` passes
        ``{"request": request}`` with no ``view`` at all. Passing that here would make the two agree for
        a serializer that accepts a missing view. It would also make ``/info/`` raise for a serializer
        that requires a view, which already fails on the real list request. Declare ``ordering_fields``
        on a viewset whose serializer varies its fields by action, which takes both this method and
        DRF's out of the picture.
        """
        serializer_class = self.canonical["serializer"]

        model_property_names = {
            attr for attr in dir(model) if attr != "pk" and isinstance(getattr(model, attr), property)
        }

        return [
            # `or field_name` is DRF's own fallback, for a field whose `source` is empty rather than
            # absent; without it such a field would contribute an empty path.
            field.source.replace(".", "__") or field_name
            for field_name, field in serializer_class(context=self.context).fields.items()
            if (
                not getattr(field, "write_only", False)
                and field.source != "*"
                and field.source not in model_property_names
            )
        ]

    @staticmethod
    def get_model_filtering_fallback_label(filter_obj: Filter, filter_name: str) -> str:
        """
        A label in sentence case built from ``filter_name``, for a filter whose path django-filter can't name.

        It is built the way ``django_filters.utils.label_for_filter`` builds one, with the filter's
        name in place of the verbose field names: ``exclude`` first for a negated filter, then the name
        with its underscores read as spaces, then the lookup expression in words. Only the first letter
        of the label is a capital. A lookup expression that the name already ends with is taken off the
        name first, so ``customer_formatted_name_icontains`` reads ``Customer formatted name contains``
        and does not repeat the lookup. A dot in a public filter name reads as a space.

        Args:
            filter_obj: The filter to label.
            filter_name: The filter's name, as ``model_filtering`` reports it.

        Returns:
            The label.
        """
        name = filter_name.replace(PUBLIC_PATH_SEP, "_")
        lookup_expr = filter_obj.lookup_expr
        words = [gettext("exclude")] if filter_obj.exclude else []

        # A lookup expression list belongs to a `LookupChoiceFilter`, whose label names no lookup.
        if isinstance(lookup_expr, str) and lookup_expr:
            name = name.removesuffix(f"_{lookup_expr.replace(LOOKUP_SEP, '_')}")
            words += [name.replace("_", " "), django_filters.utils.verbose_lookup_expr(lookup_expr)]
        else:
            words.append(name.replace("_", " "))

        return generated_label(" ".join(str(word) for word in words if word))

    @staticmethod
    def get_model_filtering_label(filter_obj, model, declared_label=None, filter_name=None):
        """
        The filter's declared label, as written. When the filter declares no label, a label in sentence
        case generated from its field name and lookup expression.

        ``declared_label`` has to come from the filter as declared on the filterset *class*, not from
        the bound copy a filterset instance holds. ``Filter.label`` is a property that generates a
        label with ``label_for_filter`` the first time it is read on a model-bound filter and then
        caches it onto the filter, and building ``Filter.field`` reads it. So by the time we get here
        every bound filter reports a label, and none of them can still tell us whether that label was
        declared or generated.

        django-filter builds a label from the verbose names of the model fields that the path names.
        Only the first letter of the label becomes a capital, so a verbose name keeps its own casing:
        the ``id`` field's ``in`` filter reads ``ID is in``.

        A path that django-filter can't follow, such as a related ``formatted_name`` reached through a
        lookup expression or a path that ends in a transform, gives it nothing to name, and it labels the
        filter ``[invalid name]``. The label falls back to ``filter_name`` instead, with its underscores
        read as spaces and its first letter a capital: ``customer_name`` becomes ``Customer name``. A
        dotted public name reads the same way, so ``customer.formatted_name`` becomes
        ``Customer formatted name``.
        """
        label = declared_label
        if label is None:
            # The path as declared, which `FormattedNamePathFilterSetMixin` records when it points a
            # `formatted_name` filter at the column behind it. A generated label names the field a
            # client filters on, not the server-side path the query ends up using.
            field_name = getattr(filter_obj, "vueda_declared_field_name", filter_obj.field_name)
            if filter_name and django_filters.utils.verbose_field_name(model, field_name) == INVALID_FILTER_FIELD_NAME:
                label = ModelInfoSerializer.get_model_filtering_fallback_label(filter_obj, filter_name)
            else:
                label = generated_label(
                    django_filters.utils.label_for_filter(model, field_name, filter_obj.lookup_expr, filter_obj.exclude)
                )
        return label

    @staticmethod
    def get_choices_data(
        field: serializers.Field, widget: Widget, filter_obj: Filter | None = None
    ) -> list | tuple | bool:
        """
        Get the choices data for a field, widget, or filter object.

        We are careful to avoid evaluating querysets, as this can be expensive. Accessing .choices will evaluate the
         queryset for certain fields and filter objects.

        A ``ListField`` whose child is a ``ChoiceField`` reports the child's choices, because the field's value is a
        list of those choices.

        Args:
            field: A rest_framework field.
            widget: A django.forms widget.
            filter_obj: A django_filters filter object.

        Returns:
            The literal choices, or True if the choices are queryset-based, or False if there are no choices.
        """
        if filter_obj:
            if (
                hasattr(filter_obj, "queryset")
                or hasattr(filter_obj, "child_relation")
                and hasattr(filter_obj.child_relation, "queryset")
            ):
                return True
            elif hasattr(filter_obj, "choices"):
                return filter_obj.choices
        if hasattr(field, "queryset") or hasattr(field, "child_relation") and hasattr(field.child_relation, "queryset"):
            return True
        elif hasattr(field, "choices"):
            return field.choices
        elif isinstance(field, serializers.ListField) and isinstance(field.child, serializers.ChoiceField):
            return field.child.choices
        elif hasattr(widget, "choices"):
            return widget.choices
        return False

    @staticmethod
    def _get_readonly_relation_meta(model_field) -> Options | None:
        """
        Resolve the related-model ``_meta`` for a read-only relation field.

        A read-only relation field has no queryset, so the related model comes from the resolved
        model field's ``related_model``. That attribute names the model on the other side of the
        relation for forward fields (``ForeignKey``, ``ManyToManyField``, ``OneToOneField``) and for
        reverse relations (``ManyToOneRel``, ``ManyToManyRel``, ``OneToOneRel``) alike.

        Returns ``None`` when the field is not backed by a model relation.

        Args:
            model_field: The resolved model field, from ``resolve_serializer_field_model_field``.

        Returns:
            The ``Options`` (_meta) of the related model, or ``None``.
        """
        related_model = getattr(model_field, "related_model", None)
        if related_model is None:
            return None
        return related_model._meta

    @staticmethod
    def get_choices_meta(
        field: Filter | serializers.Field, choices: list | tuple | bool, *, model_field: ModelField | None = None
    ) -> Options | None:
        """
        Get the metadata for queryset-backed choices.

        Only queryset-backed choices get metadata. A field whose choices are literal values
        (``ChoiceFilter``, ``TypedChoiceFilter``, a model field's ``choices``, ...) reports those values
        directly, so it needs no ``app_label``/``model`` pointer for the client to follow.

        Filters that build their choices from the values currently stored in a column
        (``AllValuesFilter``, ``AllValuesMultipleFilter``) also look like literal choices here, but their
        set is dynamic and must be read from the choices endpoint. Their callers detect them by type and
        resolve the metadata themselves; do not try to detect them here. In particular, do not test for a
        ``model`` attribute: ``BaseFilterSet.__init__`` assigns ``model`` to *every* filter it holds, so
        that test passes for all filters on an instantiated filterset.

        A DRF relation field resolves its related model from the first of these sources that is available.
        Neither of the first two needs a request, so model info works without one even when the field overrides
        ``get_queryset()`` to narrow its values by the request.

        1. The ``queryset`` that the field passes.
        2. The ``related_model`` of ``model_field``, the model field behind the serializer field. A relation
           that overrides ``get_queryset()`` may pass no ``queryset``, so its ``queryset`` attribute is
           ``None``.
        3. The field's ``get_queryset()``, which is what DRF calls to list and validate the field's values.
           This applies only to a relation with no ``queryset`` and no model relation behind it. An override
           may read ``self.context["request"]``, so the caller must bind the field to a serializer that holds
           the request.

        Args:
            field: The field that the choices are attached to.
            choices: The choices data or True if the choices are queryset-based or False if there are no choices.
            model_field: The model field behind ``field``, from ``resolve_serializer_field_model_field``.
                It is ``None`` when no model field is behind ``field``.

        Returns:
            The metadata for the queryset-backed choices, or None if the choices are not queryset-backed.
        """
        meta = None
        if choices is True:
            # queryset based choices
            relation = field.child_relation if isinstance(field, serializers.ManyRelatedField) else field
            queryset_only_relation = _get_queryset_only_relation(field, model_field)
            if queryset_only_relation is not None:
                meta = queryset_only_relation.get_queryset().model._meta
            elif isinstance(relation, serializers.RelatedField) and relation.queryset is None:
                meta = model_field.related_model._meta
            elif hasattr(relation, "queryset"):
                meta = relation.queryset.model._meta
        return meta

    def get_model_field_choices(
        self,
        field: serializers.Field,
        widget: Widget,
        serializer: serializers.Serializer,
        *,
        model_field: ModelField | None = None,
    ) -> tuple[list | tuple | bool, Options | None]:
        """
        Get the choices for a model field.

        Args:
            field: A rest_framework field.
            widget: A django.forms widget.
            serializer: A rest_framework serializer.
            model_field: The model field behind ``field``. ``get_choices_meta`` reads the related model
                from it for a relation that passes no ``queryset``.

        Returns:
            Returns a tuple, with the first value being the choices list or True if the choices are model-based,
            or False if there are no choices. The second value is the metadata for the model-based choices: the
            related model's ``app_label`` and ``model``, ``searchable``, and ``opens_related_row``. ``searchable`` is
            true when the field choices endpoint searches the field's options, as ``relation_search_fields``
            decides. ``opens_related_row`` is true when the related model's routes can open a row by the field's
            value, as ``_opens_related_row`` decides.
        """
        choices = self.get_choices_data(field, widget)
        meta = self.get_choices_meta(field, choices, model_field=model_field)
        if meta is not None:
            relation = field.child_relation if isinstance(field, serializers.ManyRelatedField) else field
            return True, {
                "app_label": meta.app_label,
                "model": meta.model_name,
                "searchable": bool(relation_search_fields(relation, meta.model)),
                "opens_related_row": _opens_related_row(relation, meta.model),
            }
        if choices is True:
            # This shouldn't have happened; if true was returned from `get_choices_data`,
            #  then we should have been able to get the meta.
            raise ValueError(
                "Unexpected field configuration: Model-based choices expected but meta could not be retrieved."
            )

        # Convert choices to be {"label": label, "value": value}.
        if choices:
            choices_list = []
            for value, label in choices.items():
                choices_list.append(
                    {
                        "label": label,
                        "value": str(value),  # Convert ints to strings.
                    }
                )

            return choices_list, None

        return choices, None

    def get_model_filtering_type(self, filter_name, filter_obj, field):
        # Report value-derived filters by their own type, so the client maps them to an input that
        # fetches the column's stored values.
        if isinstance(filter_obj, AllValuesMultipleFilter):
            return "AllValuesMultipleChoiceField"
        if isinstance(filter_obj, AllValuesFilter):
            return "AllValuesChoiceField"
        return self.get_model_fields_serializer_field_type(filter_name, field, True)

    def get_model_filtering_choices(self, filterset, filter_obj, field, widget):
        if isinstance(filter_obj, (AllValuesFilter, AllValuesMultipleFilter)):
            # These filters build their choices from the values currently stored in the column, so the
            # set is dynamic. Report them as model-backed and let the client read the current values
            # from the filter choices endpoint, rather than reporting "no choices" for a column that
            # happens to hold no rows right now.
            meta = filter_obj.model._meta
            return True, {
                "app_label": meta.app_label,
                "model": meta.model_name,
                "filterset_name": filterset.__class__.__name__,
            }

        choices = self.get_choices_data(field, widget, filter_obj=filter_obj)
        meta = self.get_choices_meta(field, choices)
        if meta is not None:
            return True, {
                "app_label": meta.app_label,
                "model": meta.model_name,
                "filterset_name": filterset.__class__.__name__,
            }

        if isinstance(choices, ChoiceIterator) or (choices and isinstance(choices[0], tuple)):
            # Match the filter choices endpoint: values as strings, since a filter value arrives as a
            # query string, and no empty option, since "no filter" is the absence of the parameter.
            return [
                {"label": str(label), "value": str(value)} for value, label in choices if value not in EMPTY_VALUES
            ], None

        return choices, None

    @staticmethod
    def get_model_filtering_decimal_places(field, model_field):
        if hasattr(model_field, "field"):
            model_field = model_field.field

        if hasattr(field, "decimal_places") and field.decimal_places:
            return field.decimal_places

        elif model_field and hasattr(model_field, "decimal_places") and model_field.decimal_places:
            return model_field.decimal_places

    @staticmethod
    def get_model_filtering_error_messages(filter_obj, field):
        error_messages = field.error_messages.copy()
        if not field.required and "required" in error_messages:
            del error_messages["required"]
        # Overflow needs the min and max days added to the error message.
        if "overflow" in error_messages:
            error_messages["overflow"] = error_messages["overflow"].format(
                min_days=datetime.timedelta.min.days,
                max_days=datetime.timedelta.max.days,
            )
        if error_messages:
            return error_messages

    @staticmethod
    def get_model_filtering_input_type(filter_obj, field, widget):
        if hasattr(widget, "input_type"):
            return widget.input_type
        elif hasattr(field, "fields"):
            input_types = set()
            for sub_field in field.fields:
                input_types.add(sub_field.widget.input_type)
            if len(input_types) == 1:
                return next(iter(input_types))
        # Currently no test data returns unknown, so if you get this, how did you get it?
        return "unknown"

    @staticmethod
    def get_model_filtering_max_digits(field, model_field):
        if hasattr(model_field, "field"):
            model_field = model_field.field

        if hasattr(field, "max_digits") and field.max_digits:
            return field.max_digits

        elif model_field and hasattr(model_field, "max_digits") and model_field.max_digits:
            return model_field.max_digits

    @staticmethod
    def get_model_filtering_max_length(field, model_field):
        if hasattr(model_field, "field"):
            model_field = model_field.field

        if hasattr(field, "max_length"):
            if field.max_length is not None:
                return field.max_length
            elif model_field and hasattr(model_field, "max_length"):
                return model_field.max_length

    def get_model_filtering_max_value(self, field, model_field):
        if hasattr(field, "max_value"):
            if field.max_value is not None:
                return field.max_value
            else:
                max_value = self.get_model_fields_max_data(field, model_field)
                if max_value is not None:
                    return max_value

    @staticmethod
    def get_model_filtering_min_length(field, model_field):
        if hasattr(model_field, "field"):
            model_field = model_field.field

        if hasattr(field, "min_length"):
            if field.min_length is not None:
                return field.min_length
            elif model_field and hasattr(model_field, "min_length"):
                return model_field.min_length

    def get_model_filtering_min_value(self, field, model_field):
        if hasattr(field, "min_value"):
            if field.min_value is not None:
                return field.min_value
            else:
                min_value = self.get_model_fields_min_data(field, model_field)
                if min_value is not None:
                    return min_value

    @staticmethod
    def get_model_filtering_validators(field):
        extra_data = {}
        if hasattr(field, "validators"):
            validators = []
            for validator in field.validators:
                validator_data = {}
                if hasattr(validator, "code"):
                    if validator.code in ("max_value", "min_value"):
                        continue  # Min and max value are handled already.
                    validator_data["code"] = validator.code
                if hasattr(validator, "message"):
                    validator_data["message"] = validator.message
                    if hasattr(validator, "limit_value"):
                        limit_value = (
                            validator.limit_value() if callable(validator.limit_value) else validator.limit_value
                        )
                        # django/core/validators.py > BaseValidator > __call__
                        # Not adding show_value or value to the dict, because we don't have a value.
                        validator_data["message"] %= {"limit_value": limit_value}
                if isinstance(validator, StepValueValidator):
                    extra_data["step"] = validator.limit_value
                if validator_data:
                    validators.append(validator_data)

            if validators or extra_data:
                return validators, extra_data

        return None, None

    @conditional_extend_schema_field_decorator(serializers.DictField(child=ModelInfoFilterSerializer()))
    def get_model_filtering(self, instance):  # noqa C901 - complexity of 21
        """
        Get the filtering fields for a model and their own metadata.
        """
        # Similar to actions, we'll need to have a canonical viewset to determine what fields are available
        from vueda.core.viewsets import VuedaViewSet  # noqa F401

        viewset = self.canonical["viewset"]  # type: viewsets.VuedaViewSet
        if viewset is None:
            return {}

        queryset = viewset().get_queryset()
        model = queryset.model
        filtering_data = {}

        if hasattr(viewset, "filterset_class"):
            # Iterate the instance's `filters`, not the `get_filters()` classmethod: the latter hands
            # back the filter objects declared on the class, and `Filter.field` caches the form field
            # it builds, so reading it there would freeze the choices of value-derived filters
            # (AllValuesFilter and friends) for the life of the process. The instance also gives each
            # filter its `model`, which those filters need to read their choices.
            filterset = viewset.filterset_class(queryset=queryset)

            # The filters declared on the class are never bound to a model, so their labels stay as
            # declared instead of generating themselves on first read. See `get_model_filtering_label`.
            declared_filters = viewset.filterset_class.base_filters

            for filter_name, filter_obj in filterset.filters.items():
                field = filter_obj.field

                # A disabled form field accepts no input. A negated filter (`exclude=True`) is an
                # ordinary filter the list endpoint accepts, so it is reported like any other.
                if field.disabled:
                    continue

                widget = field.widget
                # Django resolves the path, so a `field_name` that ends in a transform
                # (`created__year`, or a rewritten `customer__data__formatted_name__lower`) is typed
                # from the transform's output rather than left untyped.
                try:
                    model_field = query_path_field(model, filter_obj.field_name)
                except Exception:
                    model_field = None

                # Label
                #
                # Read from `base_filters`, not `filter_obj` itself: `filter_obj` is the per-request
                # bound instance copy, and reading its `.label` first (rather than through
                # `get_model_filtering_label` below) could trigger a filter's lazy default-label
                # generation and freeze it. `PublicFilterAliasMixin.get_filters()` renames
                # `base_filters` itself, so it is keyed by the same public `filter_name` `filterset.
                # filters` is.
                declared_filter = declared_filters.get(filter_name)
                label = self.get_model_filtering_label(
                    filter_obj,
                    model,
                    declared_filter.label if declared_filter is not None else None,
                    filter_name=filter_name,
                )

                field_type_db = self.get_model_fields_db_field_type(filter_name, model_field, True)
                field_type_model = self.get_model_fields_model_field_type(filter_name, model_field, True)
                field_type_filter = self.get_model_filtering_type(filter_name, filter_obj, field)

                filtering_data[filter_name] = {
                    "hidden": widget.is_hidden if hasattr(widget, "is_hidden") else False,
                    "label": label,
                    # Lookup expressions are not a list for single values, so return them all as lists.
                    "lookup_exprs": (
                        filter_obj.lookup_expr if isinstance(filter_obj.lookup_expr, list) else [filter_obj.lookup_expr]
                    ),
                    "required": field.required,
                    "type_db": field_type_db,
                    "type_model": field_type_model,
                    "type_filter": field_type_filter,
                }

                # Choices
                # Returned as a list of values, if it is not a model of choices, otherwise true or false.
                choices, extra_data = self.get_model_filtering_choices(filterset, filter_obj, field, widget)
                filtering_data[filter_name]["choices"] = choices
                if extra_data is not None:
                    filtering_data[filter_name].update(extra_data)

                # Decimal Places - Optional
                decimal_places = self.get_model_filtering_decimal_places(field, model_field)
                if decimal_places:
                    filtering_data[filter_name]["decimal_places"] = decimal_places

                # Empty Label - Optional
                if hasattr(field, "empty_label"):
                    filtering_data[filter_name]["empty_label"] = field.empty_label

                # Empty Value - Optional
                if hasattr(field, "empty_value"):
                    filtering_data[filter_name]["empty_value"] = field.empty_value

                # Error Messages - Optional
                # If the field is not required, don't return the required error message.
                error_messages = self.get_model_filtering_error_messages(filter_obj, field)
                if error_messages:
                    filtering_data[filter_name]["error_messages"] = error_messages

                # Help Text - Optional
                if hasattr(field, "help_text") and field.help_text:
                    filtering_data[filter_name]["help_text"] = field.help_text

                # Input Formats - Optional
                if hasattr(field, "input_formats") and isinstance(field.input_formats, Iterable):
                    filtering_data[filter_name]["input_formats"] = list(field.input_formats)

                # Input Type
                input_type = self.get_model_filtering_input_type(filter_obj, field, widget)
                filtering_data[filter_name]["input_type"] = input_type

                # Suffixes - Optional
                # These are what is needed to do a query.
                if hasattr(widget, "suffixes"):
                    filtering_data[filter_name]["suffixes"] = widget.suffixes

                # Max Digits - Optional
                max_digits = self.get_model_filtering_max_digits(field, model_field)
                if max_digits:
                    filtering_data[filter_name]["max_digits"] = max_digits

                # Max Length - Optional
                max_length = self.get_model_filtering_max_length(field, model_field)
                if max_length:
                    filtering_data[filter_name]["max_length"] = max_length

                # Max Value - Optional
                max_value = self.get_model_filtering_max_value(field, model_field)
                if max_value:
                    filtering_data[filter_name]["max_value"] = max_value

                # Min Length - Optional
                min_length = self.get_model_filtering_min_length(field, model_field)
                if min_length:
                    filtering_data[filter_name]["min_length"] = min_length

                # Min Value - Optional
                min_value = self.get_model_filtering_min_value(field, model_field)
                if min_value is not None:
                    filtering_data[filter_name]["min_value"] = min_value

                # Null Label - Optional
                if hasattr(field, "null_label"):
                    filtering_data[filter_name]["null_label"] = field.null_label

                # Null Value - Optional
                if hasattr(field, "null_value"):
                    filtering_data[filter_name]["null_value"] = field.null_value

                # Validators - Optional
                validators, extra_data = self.get_model_filtering_validators(field)
                if validators:
                    filtering_data[filter_name]["validators"] = validators
                if extra_data:
                    filtering_data[filter_name].update(extra_data)

        return filtering_data

    def get_schema_operation_parameters(self, operation_id, parameters=()):  # pragma: no cover
        parameters = super().get_schema_operation_parameters(operation_id, parameters)

        match operation_id:
            case "vueda.info_model_info_list":
                for index, existing_parameter in reversed(tuple(enumerate(parameters))):
                    if existing_parameter["name"] in ("app_label", "model", settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]):
                        parameters.pop(index)

        return parameters

    def customize_schema_request_data(self, request_data):  # pragma: no cover
        match route_path(self.context["request"].path):
            case "/vueda.info/model_info/" | "/vueda.info/model_info/{app_label}/{model}/":
                request_data["content"] = {}  # This prevents a message of 'Schema not provided' for the body.

        return request_data

    def customize_schema_response_data(self, auto_schema, response_data):  # pragma: no cover

        request = self.context["request"]

        for status_code, data in tuple(response_data.items()):  # tuple because we may add items.
            match (request.method, route_path(request.path), status_code):
                # List models
                case ("GET", "/vueda.info/model_info/", "200"):
                    data["content"]["application/json"]["examples"] = {
                        "ListModelInfoExample": {
                            "summary": "With Results",
                            "description": "uri: /routes/vueda.info/model_info/",
                            "value": {
                                "results": [
                                    {
                                        "id": 1,
                                        "app_label": "store",
                                        "model": "distributor",
                                        "verbose_name": "distributor",
                                        "verbose_name_plural": "distributors",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 2,
                                        "app_label": "store",
                                        "model": "optiontype",
                                        "verbose_name": "option type",
                                        "verbose_name_plural": "option types",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 6,
                                        "app_label": "store",
                                        "model": "customer",
                                        "verbose_name": "customer",
                                        "verbose_name_plural": "customers",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 7,
                                        "app_label": "store",
                                        "model": "cart",
                                        "verbose_name": "cart",
                                        "verbose_name_plural": "carts",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 8,
                                        "app_label": "store",
                                        "model": "customerorder",
                                        "verbose_name": "customer order",
                                        "verbose_name_plural": "customer orders",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 11,
                                        "app_label": "store",
                                        "model": "inventoryrecordreason",
                                        "verbose_name": "inventory entry reason",
                                        "verbose_name_plural": "inventory entry reasons",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 13,
                                        "app_label": "store",
                                        "model": "product",
                                        "verbose_name": "product",
                                        "verbose_name_plural": "products",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 15,
                                        "app_label": "store",
                                        "model": "productoption",
                                        "verbose_name": "product option",
                                        "verbose_name_plural": "product options",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 16,
                                        "app_label": "store",
                                        "model": "orderitem",
                                        "verbose_name": "ORDER item",
                                        "verbose_name_plural": "ORDER items",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 17,
                                        "app_label": "store",
                                        "model": "inventoryrecord",
                                        "verbose_name": "inventory entry",
                                        "verbose_name_plural": "inventory entries",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 19,
                                        "app_label": "store",
                                        "model": "cartitem",
                                        "verbose_name": "cart item",
                                        "verbose_name_plural": "cart items",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                    {
                                        "id": 24,
                                        "app_label": "store",
                                        "model": "packingbox",
                                        "verbose_name": "Packing Box",
                                        "verbose_name_plural": "Packing Boxes",
                                        "workflow_enabled": False,
                                        "lookup_field": None,
                                    },
                                ],
                                "perPage": settings.MAX_PAGE_SIZE,
                                "totalPages": 1,
                                "totalRecords": 12,
                                "columnTotals": {},
                            },
                        },
                        "ListModelInfoNoResultsExample": {
                            "summary": "No Results",
                            "description": "uri: /routes/vueda.info/model_info/",
                            "value": {
                                "results": [],
                                "perPage": settings.MAX_PAGE_SIZE,
                                "totalPages": 1,
                                "totalRecords": 0,
                                "columnTotals": {},
                            },
                        },
                    }

                # Get model
                case ("GET", "/vueda.info/model_info/{app_label}/{model}/", "200"):
                    data["content"]["application/json"]["examples"] = MODEL_INFO_DETAIL_EXAMPLES

                    response_data["403"] = {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": [
                                        "detail",
                                        "serverStack",
                                    ],
                                    "properties": {
                                        "detail": {
                                            "type": "string",
                                        },
                                        "serverStack": {
                                            "type": "string",
                                        },
                                    },
                                    "readOnly": True,
                                },
                                "examples": {
                                    "GetModelPermissionDeniedExample": {
                                        "summary": "Permission denied",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info&ZeroWidthSpace;/store/customer/"
                                        ),
                                        "value": error_example_value(PermissionDenied()),
                                    },
                                },
                            }
                        }
                    }

                    response_data["404"] = {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": [
                                        "detail",
                                        "serverStack",
                                    ],
                                    "properties": {
                                        "detail": {
                                            "type": "string",
                                        },
                                        "serverStack": {
                                            "type": "string",
                                        },
                                    },
                                    "readOnly": True,
                                },
                                "examples": {
                                    "InvalidGetModelInfoContentTypeExample": {
                                        "summary": "Invalid content type",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info/store/pets/"
                                        ),
                                        "value": error_example_value(
                                            Http404('Unable to find the content type "store.pets".')
                                        ),
                                    },
                                },
                            }
                        }
                    }


class ModelInfoChoicesSerializer(
    VuedaExpandableFieldsSerializerMixin, FlexFieldsSerializerMixin, serializers.Serializer
):
    """
    A serializer for providing metadata about field choices.

    This is a read-only serializer.
    """

    label = serializers.CharField()
    value = serializers.CharField()

    class Meta:
        fields = ["label", "value"]  # value is the pk
        expandable_fields = {}

    def customize_schema_request_data(self, request_data):  # pragma: no cover
        match route_path(self.context["request"].path):
            case "/vueda.info/model_info_choices/{app_label}/{model}/{field}/":
                request_data["content"] = {}  # This prevents a message of 'Schema not provided' for the body.

        return request_data

    def customize_schema_response_data(self, auto_schema, response_data):  # pragma: no cover
        request = self.context["request"]

        for status_code, data in tuple(response_data.items()):  # tuple because we may add items.
            match (request.method, route_path(request.path), status_code):
                # List field choices
                case ("GET", "/vueda.info/model_info_choices/{app_label}/{model}/{field}/", "200"):
                    data["content"]["application/json"]["examples"] = {
                        "ListModelInfoChoicesWithResultsExample": {
                            "summary": "With Results",
                            "description": (
                                "uri: /routes/vueda.info/model_info_choices&ZeroWidthSpace;"
                                "/store/product/tangible_type/"
                            ),
                            "value": {
                                "results": [
                                    {"label": "Digital", "value": "1"},
                                    {"label": "Physical", "value": "2"},
                                ],
                                "perPage": settings.MAX_PAGE_SIZE,
                                "totalPages": 1,
                                "totalRecords": 2,
                                "columnTotals": {},
                            },
                        },
                        "ListModelInfoChoicesNoResultsExample": {
                            "summary": "No Results",
                            "description": (
                                "uri: /routes/vueda.info/model_info_choices&ZeroWidthSpace;"
                                "/store/product/tangible_type/"
                            ),
                            "value": {
                                "results": [],
                                "perPage": settings.MAX_PAGE_SIZE,
                                "totalPages": 1,
                                "totalRecords": 0,
                                "columnTotals": {},
                            },
                        },
                    }

                    response_data["403"] = {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": [
                                        "detail",
                                        "serverStack",
                                    ],
                                    "properties": {
                                        "detail": {
                                            "type": "string",
                                        },
                                        "serverStack": {
                                            "type": "string",
                                        },
                                    },
                                    "readOnly": True,
                                },
                                "examples": {
                                    "ListModelInfoChoicesPermissionDeniedExample": {
                                        "summary": "Permission denied",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info_choices&ZeroWidthSpace;"
                                            "/store/product/tangible_type/"
                                        ),
                                        "value": error_example_value(PermissionDenied()),
                                    },
                                },
                            }
                        }
                    }

                    response_data["404"] = {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": [
                                        "detail",
                                        "serverStack",
                                    ],
                                    "properties": {
                                        "detail": {
                                            "type": "string",
                                        },
                                        "serverStack": {
                                            "type": "string",
                                        },
                                    },
                                    "readOnly": True,
                                },
                                "examples": {
                                    "InvalidListModelInfoChoicesContentTypeExample": {
                                        "summary": "Invalid content type",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info_choices&ZeroWidthSpace;"
                                            "/store/pets/tangible_type/"
                                        ),
                                        "value": error_example_value(
                                            Http404('Unable to find the content type "store.pets".')
                                        ),
                                    },
                                    "InvalidListModelInfoChoicesFieldExample": {
                                        "summary": "Invalid field",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info_choices&ZeroWidthSpace;"
                                            "/store/customer/tangible_type/"
                                        ),
                                        "value": error_example_value(
                                            Http404(
                                                "Invalid field 'tangible_type'. Valid fields with choices are user."
                                            )
                                        ),
                                    },
                                },
                            }
                        }
                    }


class ModelInfoFilterSetChoicesSerializer(ModelInfoChoicesSerializer):
    def customize_schema_request_data(self, request_data):  # pragma: no cover
        match route_path(self.context["request"].path):
            case "/vueda.info/model_info_filter_choices/{app_label}/{model}/{field}/":
                request_data["content"] = {}  # This prevents a message of 'Schema not provided' for the body.

        return request_data

    def customize_schema_response_data(self, auto_schema, response_data):  # pragma: no cover
        request = self.context["request"]

        for status_code, data in tuple(response_data.items()):  # tuple because we may add items.
            match (request.method, route_path(request.path), status_code):
                # List filterset field choices
                case ("GET", "/vueda.info/model_info_filter_choices/{app_label}/{model}/{field}/", "200"):
                    data["content"]["application/json"]["examples"] = {
                        "ListModelInfoFilterChoicesWithResultsExample": {
                            "summary": "With Results",
                            "description": (
                                "uri: /routes/vueda.info/model_info_filter_choices&ZeroWidthSpace;"
                                "/store/product/tangible_type/"
                            ),
                            "value": {
                                "results": [
                                    {"label": "Digital", "value": "1"},
                                    {"label": "Physical", "value": "2"},
                                ],
                                "perPage": settings.MAX_PAGE_SIZE,
                                "totalPages": 1,
                                "totalRecords": 2,
                                "columnTotals": {},
                            },
                        },
                        "ListModelInfoFilterChoicesNoResultsExample": {
                            "summary": "No Results",
                            "description": (
                                "uri: /routes/vueda.info/model_info_filter_choices&ZeroWidthSpace;"
                                "/store/product/tangible_type/"
                            ),
                            "value": {
                                "results": [],
                                "perPage": settings.MAX_PAGE_SIZE,
                                "totalPages": 1,
                                "totalRecords": 0,
                                "columnTotals": {},
                            },
                        },
                    }

                    response_data["403"] = {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": [
                                        "detail",
                                        "serverStack",
                                    ],
                                    "properties": {
                                        "detail": {
                                            "type": "string",
                                        },
                                        "serverStack": {
                                            "type": "string",
                                        },
                                    },
                                    "readOnly": True,
                                },
                                "examples": {
                                    "ListModelInfoFilterChoicesPermissionDeniedExample": {
                                        "summary": "Permission denied",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info_filter_choices&ZeroWidthSpace;"
                                            "/store/product/tangible_type/"
                                        ),
                                        "value": error_example_value(PermissionDenied()),
                                    },
                                },
                            }
                        }
                    }

                    response_data["404"] = {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": [
                                        "detail",
                                        "serverStack",
                                    ],
                                    "properties": {
                                        "detail": {
                                            "type": "string",
                                        },
                                        "serverStack": {
                                            "type": "string",
                                        },
                                    },
                                    "readOnly": True,
                                },
                                "examples": {
                                    "InvalidListModelInfoFilterChoicesContentTypeExample": {
                                        "summary": "Invalid content type",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info_filter_choices&ZeroWidthSpace;"
                                            "/store/pets/tangible_type/"
                                        ),
                                        "value": error_example_value(
                                            Http404('Unable to find the content type "store.pets".')
                                        ),
                                    },
                                    "InvalidListModelInfoFilterChoicesFieldExample": {
                                        "summary": "Invalid field",
                                        "description": error_example_description(
                                            "/routes/vueda.info/model_info_filter_choices&ZeroWidthSpace;"
                                            "/store/product/invalid_filter/"
                                        ),
                                        "value": error_example_value(
                                            Http404(
                                                "Invalid filter 'invalid_filter'. Valid filters are condition, "
                                                "disabled, distributor, id, last_ordered, lookup, name, "
                                                "name_icontains, quantity, special_care, tangible_type."
                                            )
                                        ),
                                    },
                                },
                            }
                        }
                    }
