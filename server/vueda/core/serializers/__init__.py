"""Serializer base classes combining flex-fields, nested writes, and validation."""

__all__ = (
    "EmailSettingsBaseSerializer",
    "ExcludeFieldsSerializerMixin",
    "FlexFieldsWriteableNestedSerializerMixin",
    "GenericForeignKeySerializer",
    "MakeReadonly",
    "ModelFieldValueField",
    "ModelPrimaryKeyValueField",
    "NoExtraFieldsSerializerMixin",
    "PrimaryKeyListSerializer",
    "VuedaExpandableFieldsSerializerMixin",
    "VuedaListSerializer",
    "VuedaLookupSerializer",
    "VuedaPrimaryKeyRelatedField",
    "VuedaReadonlyListSerializer",
    "VuedaReadonlySerializer",
    "VuedaSerializer",
    "VuedaSlugRelatedField",
    "WorkflowFieldsSerializerMixin",
    "ensure_flex_fields_applied",
)

import copy
import inspect
from collections import defaultdict
from collections.abc import Mapping
from contextlib import contextmanager
from functools import partial
from types import SimpleNamespace
from typing import ClassVar

import drf_writable_nested
import rest_flex_fields2.serializers as flex_serializers
from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import FieldDoesNotExist
from django.core.exceptions import ImproperlyConfigured
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models
from django.db import transaction
from django.db.models import CompositePrimaryKey
from django.db.models import FileField as ModelFileField
from django.db.models import ImageField as ModelImageField
from django.db.models import ProtectedError
from django.db.models import RestrictedError
from django.http import Http404
from rest_flex_fields2.config import EXPAND_PARAM
from rest_flex_fields2.config import FIELDS_PARAM
from rest_flex_fields2.config import OMIT_PARAM
from rest_flex_fields2.config import WILDCARD_VALUES
from rest_flex_fields2.utils import split_levels
from rest_framework import serializers
from rest_framework.exceptions import NotAuthenticated
from rest_framework.exceptions import PermissionDenied

from vueda.core.exceptions import VuedaValidationError
from vueda.core.fields.serializers import FileField as VuedaFileField
from vueda.core.fields.serializers import ImageField as VuedaImageField
from vueda.core.formatted_name import FORMATTED_NAME
from vueda.core.formatted_name import annotate_formatted_name
from vueda.core.formatted_name import formatted_name_annotation_path
from vueda.core.formatted_name import formatted_name_of
from vueda.core.installed_apps import workflow_enabled
from vueda.core.open_api import conditional_extend_schema_field_decorator
from vueda.core.paths import PUBLIC_PATH_SEP
from vueda.core.permissions import linkable_rows
from vueda.core.serializers.expanded_rows import expanded_rows_for
from vueda.core.serializers.expanded_rows import readable_fields
from vueda.core.serializers.fields import AvailableActionsField
from vueda.core.serializers.fields import CompositePrimaryKeyField
from vueda.core.serializers.fields import FormattedNameField
from vueda.core.serializers.fields import TemplatedTextField
from vueda.core.serializers.fields import TemplateTagsDataField
from vueda.core.serializers.fields import VuedaPrimaryKeyRelatedField
from vueda.core.serializers.fields import VuedaRelatedFieldMixin
from vueda.core.serializers.fields import VuedaSlugRelatedField
from vueda.core.serializers.fields import relation_links_any_row
from vueda.core.utils import EXCLUDE_FIELDS_SETTING
from vueda.core.utils import action_setting_name
from vueda.core.utils import expands_within_expand_list
from vueda.core.utils import fields_within_expand_list
from vueda.core.utils import unwrap_expandable_field
from vueda.history.revision import REVISION_ANNOTATION
from vueda.history.revision import ObjectRevisionField
from vueda.history.revision import annotate_object_revision
from vueda.history.revision import is_tracked
from vueda.info.registration import get_registration
from vueda.info.registration import get_serializer_for_model


class ModelFieldValueField(serializers.Field):
    """
    Converts one value to the value that a filter on the ``field_name`` field of ``model`` expects.

    The model field does the conversion, so a UUID, string, or other value type converts the way
    the database lookup needs it. A composite primary key arrives as its JSON array string, such as
    ``'["1", "42"]'``, the same form that the detail route takes. It converts to a tuple of column
    values. A value that the field cannot convert fails as ``invalid``.
    """

    default_error_messages = {"invalid": "Values must be valid for the {field} field."}

    def __init__(self, model, field_name, **kwargs):
        self.model = model
        self.model_field = model._meta.get_field(field_name)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        if isinstance(self.model_field, CompositePrimaryKey):
            if not isinstance(data, str):
                self.fail("invalid", field=self.model_field.name)
            try:
                return tuple(self.model_field.to_python(data))
            except (TypeError, ValueError, DjangoValidationError):
                self.fail("invalid", field=self.model_field.name)
        try:
            return self.model_field.to_python(data)
        except (TypeError, ValueError, DjangoValidationError):
            self.fail("invalid", field=self.model_field.name)

    def to_representation(self, value):
        return value


class ModelPrimaryKeyValueField(ModelFieldValueField):
    """
    Converts one primary key value to the value that a ``pk`` filter on ``model`` expects.

    The primary key field does the conversion, as :class:`ModelFieldValueField` describes for any
    field. A composite key arrives as its JSON array string and converts to a tuple of column values.
    """

    default_error_messages = {"invalid": "Primary keys must be valid values for this model's primary key."}

    def __init__(self, model, **kwargs):
        super().__init__(model, model._meta.pk.name, **kwargs)


def _has_integer_primary_key(model):
    """Return whether ``model``'s primary key holds an integer, following a key that is a relation."""
    pk_field = model._meta.pk
    while pk_field.is_relation:
        pk_field = pk_field.target_field
    return isinstance(pk_field, models.IntegerField)


def _model_field_is_editable(model, name):
    """
    Return whether a write may set the model field ``name`` of ``model``.

    A field declared with ``editable=False`` cannot be set, including a forward many-to-many field and a
    generic foreign key.

    A reverse relation follows the forward field that declares it. This covers a reverse foreign key,
    reverse one-to-one, and reverse many-to-many. Django marks every reverse relation ``editable=False``, but
    the reverse side writes the same rows as the forward field. Locking that field with ``editable=False``
    therefore locks both sides. ``name`` matches a reverse relation by its accessor name, such as
    ``timesheet_set``, which is the attribute that a serializer reads.

    A ``GenericRelation`` counts as editable, and so does its reverse side. It is declared on the parent, but
    it holds another model's rows, as a reverse foreign key does. Django marks it ``editable=False`` all the
    same.

    A name that is not a model field counts as editable. So does any name when ``model`` is ``None``.
    """
    if model is None:
        return True
    try:
        model_field = model._meta.get_field(name)
    except FieldDoesNotExist:
        # _meta.get_field() knows a reverse relation only by its query name, which differs from the accessor
        # name when the relation has no related_name, or a related_query_name of its own.
        model_field = next(
            (relation for relation in model._meta.related_objects if relation.get_accessor_name() == name), None
        )
        if model_field is None:
            return True
    if model_field.editable:
        return True
    if isinstance(model_field, models.ForeignObjectRel):
        return isinstance(model_field.field, GenericRelation) or model_field.field.editable
    return isinstance(model_field, GenericRelation)


WRITE_ACTIONS = ("create", "update", "partial_update")
"""The ViewSet actions that write a row. Model info reports a field's per-action locks in this order."""


def _expand_is_locked(model, name, expand_options, excluded):
    """
    Return whether a write may not set the relation that the expand ``name`` writes.

    The expand writes the model field that its ``source`` option names. Without a ``source``, it writes the
    field with its own name. A dotted ``source`` writes through the field that its first part names.

    The expand is locked when ``excluded`` holds its name or that field. Otherwise, a ``read_only`` option in
    ``expand_options`` decides. Without that option, the expand is locked when the model field has
    ``editable=False`` (see ``_model_field_is_editable``).

    ``excluded`` holds the field names that the current write excludes. Model info passes an empty set,
    because it describes no particular write.
    """
    # A dotted source, such as "employee.user", writes through the relation that its first part names.
    source = (expand_options.get("source") or name).split(".", 1)[0]
    if name in excluded or source in excluded:
        return True
    if "read_only" in expand_options:
        return bool(expand_options["read_only"])
    return not _model_field_is_editable(model, source)


class PrimaryKeyListSerializer(serializers.Serializer):
    """
    Validates a ``pks`` body field containing a non-empty list of primary keys.

    Without ``model``, each entry must be an integer. With ``model``, each entry converts through
    that model's primary key field, as :class:`ModelPrimaryKeyValueField` describes. A model with
    an integer primary key keeps the integer check and its error message.
    """

    pks = serializers.ListField(
        child=serializers.IntegerField(error_messages={"invalid": "Primary keys must be valid integers."}),
        allow_empty=False,
        error_messages={
            "not_a_list": "pks must be a list of primary keys.",
            "empty": "pks list cannot be empty.",
        },
    )

    def __init__(self, *args, model=None, **kwargs):
        super().__init__(*args, **kwargs)
        if model is not None and not _has_integer_primary_key(model):
            pks = self.fields["pks"]
            pks.child = ModelPrimaryKeyValueField(model)
            pks.child.bind(field_name="", parent=pks)


def _is_wildcard(segment):
    """Return whether one segment of an expand path is a wildcard, such as ``*`` or ``~all``."""
    return segment in (WILDCARD_VALUES or ())


def _first_level_names(names):
    """
    Return the first level of each expand path in ``names``, without repeats and without wildcards.

    ``customer.user`` and ``customer.*`` give ``customer``. ``*`` and ``~all`` give nothing.
    """
    first_levels = (name.split(PUBLIC_PATH_SEP, 1)[0] for name in names)
    return tuple(dict.fromkeys(name for name in first_levels if not _is_wildcard(name)))


def nested_write_names(serializer):
    """
    Return the names that the request's nested-write parameter holds, without repeats.

    ``settings.NESTED_WRITE_PARAM`` (``nw`` by default) names the relations whose body value holds nested objects
    on a write. The parameter takes comma-separated names, a repeated parameter, or the bracket spelling
    (``nw[]=``). An empty value names nothing.

    Only a serializer without a parent reads the request. A nested serializer, and a serializer without a request
    in its context, gets an empty tuple.

    Args:
        serializer: The serializer whose context holds the request.

    Returns:
        The names in the order that the request gives them.
    """
    request = serializer.context.get("request")
    if serializer.parent is not None or request is None:
        return ()
    param = settings.NESTED_WRITE_PARAM
    values = request.query_params.getlist(param) or request.query_params.getlist(f"{param}[]")
    names = (name for value in values for name in value.split(","))
    return tuple(dict.fromkeys(name for name in names if name))


def invalid_nested_write_errors(serializer, names):
    """
    Map each nested-write name that ``serializer`` cannot accept to its message.

    A name is valid when it is a key of the serializer's ``Meta.expandable_fields``. When the serializer's context
    holds the action's permit list (``permitted_expands``), the list must also hold a path whose first level is the
    name. For example, ``customer`` and ``customer.user`` in the list both permit ``customer``.

    A wildcard, such as ``*``, and a dotted name, such as ``customer.user``, are invalid. Only the first level of a
    relation changes how the server reads the body, so a deeper name would accept input that the server ignores.

    Args:
        serializer: The serializer whose expandable fields and permit list decide validity.
        names: The names from the nested-write parameter, from ``nested_write_names``.

    Returns:
        A dict of invalid name to message. It is empty when every name is valid.
    """
    valid = list(getattr(serializer, "_expandable_fields", {}))
    if "permitted_expands" in serializer.context:
        permitted = set(_first_level_names(serializer.context["permitted_expands"] or ()))
        valid = [name for name in valid if name in permitted]
    invalid = [name for name in names if name not in valid]
    if not invalid:
        return {}
    param = settings.NESTED_WRITE_PARAM
    if valid:
        message = (
            f"Invalid nested write. The `{param}` parameter accepts these relation names: {', '.join(sorted(valid))}."
        )
    else:
        message = f"Invalid nested write. The `{param}` parameter accepts no relation names here."
    return dict.fromkeys(invalid, message)


class NoExtraFieldsSerializerMixin:
    """
    Reject a body key that the serializer does not declare, with a 400 that lists the valid fields.

    The check covers the view's own serializer and every nested row whose serializer uses this mixin, at any
    depth. A nested row's error appears under that row's path. A nested row also accepts ``pk`` and the name of
    its model's primary key, which drf-writable-nested reads to match the row to an existing object. A nested
    serializer that does not use this mixin, such as a plain DRF ``ModelSerializer``, drops an unknown key
    without an error. Every check accepts ``formatted_name`` on a model that has one.
    """

    def to_internal_value(self, data):
        """
        Reject each ``e`` value that the serializer cannot expand, before the body is read.

        The check uses the rules and messages of ``validate_flex_expand_and_field_param``, through
        ``invalid_expand_errors``. It runs before any field validates, as the viewset's own check runs
        before the body. A body error therefore cannot hide an invalid name. It runs on the view's own
        serializer, or a subclass of it, which reads ``e`` from the request. A nested serializer reads no ``e``.
        Only ``e`` is checked here. ``f`` shapes the response only, and only the standard actions' viewset check
        validates it, so a custom action does not check ``f``.
        """
        view = self.context.get("view")
        get_serializer_class = getattr(view, "get_serializer_class", None)
        requested_expands = getattr(self, "_requested_expands", None)
        if requested_expands is None and hasattr(self, "_get_query_param_value"):
            # A flex serializer without FlexFieldsWriteableNestedSerializerMixin reads `e` here. An `expand`
            # argument replaces the request's `e`, as it does in rest_flex_fields2.
            if getattr(self, "_flex_options_base", {}).get("expand"):
                requested_expands = ()
            else:
                requested_expands = tuple(self._get_query_param_value(settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]))
        if requested_expands and get_serializer_class is not None and isinstance(self, get_serializer_class()):
            # Local import: vueda.core.viewsets imports this module.
            from vueda.core.viewsets import invalid_expand_errors

            expand_errors = invalid_expand_errors(self, frozenset(requested_expands))
            if expand_errors:
                raise VuedaValidationError({name: [message] for name, message in expand_errors.items()})
        # The body that this call validates. For a row of a `many=True` write, `initial_data` holds the whole
        # list, and each row reaches this method on its own, so `validate()` reads the row from here.
        self._submitted_data = data
        return super().to_internal_value(data)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        errors = {}
        model = getattr(getattr(self, "Meta", None), "model", None)
        valid_fields = set(self.fields.keys())
        view = self.context.get("view")
        if self._is_nested_row():
            # The row that to_internal_value() received. drf-writable-nested reads `pk` or the primary key's
            # name to match the row to an existing object, and VUEDA reads them to link a shared row.
            body = self._submitted_data
            if model is not None:
                valid_fields |= {"pk", model._meta.pk.attname}
        elif hasattr(self, "initial_data") and view is not None and view.get_serializer_class() == self.__class__:
            # A row of a `many=True` write holds the whole list in `initial_data`, so the row comes from the data
            # that to_internal_value() received. Any other write keeps reading its raw body.
            body = self.initial_data
            if not isinstance(body, Mapping):
                body = getattr(self, "_submitted_data", body)
        else:
            body = None
        if isinstance(body, Mapping):
            initial_fields = set()
            for field_name in body:
                # Handle data like cart_items[0]quantity.
                if field_name.find("[") != -1:
                    field_name = field_name.split("[")[0]

                # Handle data like cart_items.quantity
                if "." in field_name:
                    field_name = field_name.split(".")[0]

                initial_fields.add(field_name)

            # formatted_name is a virtual, model-computed field. It's always a valid field to send
            # back, even when FIELDS_PARAM has restricted self.fields down to a set that excludes it.
            has_formatted_name_field = getattr(model, "_has_formatted_name_field", None)
            if has_formatted_name_field is not None and has_formatted_name_field():
                valid_fields.add("formatted_name")

            extra_keys_fields = initial_fields - valid_fields
            for extra_key in extra_keys_fields:
                msg = f"Invalid field.  Valid fields are {', '.join(sorted(valid_fields))}."
                if extra_key in errors:
                    errors[extra_key].append(msg)
                else:
                    errors[extra_key] = [msg]

        if errors:
            raise VuedaValidationError(errors)
        return attrs

    def _is_nested_row(self):
        """
        Whether this serializer validates one row of a parent's nested relation.

        A row that a parent validates has the parent above it, directly or through a ``ListSerializer``. A
        serializer that drf-writable-nested builds to save a row has no parent, so the parent marks it.
        """
        if getattr(self, "_validates_nested_row", False):
            return True
        parent = self.parent
        if isinstance(parent, serializers.ListSerializer):
            parent = parent.parent
        return parent is not None


def ensure_flex_fields_applied(serializer):
    """
    Apply the request's query-param-driven expand/fields/omit resolution (``_flex_options_rep_only``)
    to ``serializer.fields``. ``rest_flex_fields2`` only applies this resolution automatically inside
    ``to_representation()``; merely accessing ``.fields`` does not, because the ``get_fields()`` that
    triggers applies a separate, constructor-kwarg-driven options set (``_flex_options_base``)
    instead, which is empty for a serializer built the normal way from a request.

    Needed by a caller that must inspect the resolved field tree -- which fields a request's ``?e=``
    actually turned into nested serializers -- without first serializing an instance, such as a
    queryset's prefetch plan (``vueda.core.viewsets.build_prefetch_plan``).

    A no-op if this serializer instance already applied it, whether by a prior call here or by
    ``to_representation`` itself, so calling this before a representation happens does not double
    the expansion work or clobber ``fields`` that expansion already added to.
    """
    if not serializer._flex_fields_rep_applied:
        serializer.apply_flex_fields(serializer.fields, serializer._flex_options_rep_only)
        serializer._flex_fields_rep_applied = True


class FlexFieldsWriteableNestedSerializerMixin(
    drf_writable_nested.UniqueFieldsMixin,
    flex_serializers.FlexFieldsSerializerMixin,
    drf_writable_nested.NestedCreateMixin,
    drf_writable_nested.NestedUpdateMixin,
):
    """
    This is a utility mixin making a single class that makes serializers flex & nested writable.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The request's own `e`, read once. A serializer that a ListSerializer wraps for a bulk write is built
        # before the ListSerializer becomes its parent, so it reads `e` here like a single write does. A
        # serializer with a parent reads nothing. An `expand` argument replaces the request's `e`, as it does
        # in rest_flex_fields2, and get_fields() applies it.
        if self._flex_options_base["expand"]:
            self._requested_expands = ()
        else:
            self._requested_expands = tuple(self._get_query_param_value(settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]))
        # The saved row that the data under validation updates, the keys that its relations link already, the data
        # itself, and the saved rows that its nested entries update. to_internal_value() sets them for each row
        # that it validates.
        self._link_rule_row = None
        self._current_linked_pks_cache = {}
        self._link_rule_data = {}
        self._saved_nested_rows_cache = {}
        # The request's nested-write names (`settings.NESTED_WRITE_PARAM`), read once. An `expand` argument does not
        # replace them. It swaps its own relations in get_fields(), and the request's names swap theirs on top.
        self._requested_nested_writes = nested_write_names(self)
        # What a create or update does to each related row, decided before anything is saved. Set while one runs.
        self._write_plan = None
        # The keys of the related rows that this serializer saved, by relation source.
        self._saved_related_pks = {}
        # The entries of `fields` that _expand_fields_for_write() replaced, by name. None marks a name that had none.
        self._nested_write_replaced_fields = {}

    @transaction.atomic
    def save(self, **kwargs):
        """Roll back the whole nested write if any related mutation is denied or invalid."""
        return super().save(**kwargs)

    def _get_serializer_for_field(self, field, **kwargs):
        """
        Build the serializer that saves one nested row.

        drf-writable-nested builds the serializer from the field's class alone. The serializer also gets the
        ``fields``, ``omit``, and ``expand`` arguments that the field was built with, such as the field list of
        an expand in ``expandable_fields``. The row is then validated against the same fields at save time as
        during the parent's validation. The serializer is marked so that it checks the row as a nested row.
        """
        flex_kwargs = getattr(field, "_kwargs", {})
        for name in (FIELDS_PARAM, OMIT_PARAM, EXPAND_PARAM):
            if name in flex_kwargs:
                kwargs.setdefault(name, copy.deepcopy(flex_kwargs[name]))
        serializer = super()._get_serializer_for_field(field, **kwargs)
        serializer._validates_nested_row = True
        return serializer

    def apply_flex_fields(self, fields, flex_options):
        # The first call receives the fields before any expand replaces them. A pk-only nested entry resolves
        # through the plain relation field that an expand replaces, so keep each of them.
        self.__dict__.setdefault("_unexpanded_fields", dict(fields.items()))
        expand_fields, _next_expand_fields = split_levels(flex_options["expand"])
        sparse_fields, next_sparse_fields = split_levels(flex_options["fields"])

        if self._contains_wildcard_value(expand_fields):
            expand_fields = self._expandable_fields.keys()

        added_wildcard_expands = False
        for expand_field in expand_fields:
            if expand_field not in next_sparse_fields:
                flex_options["fields"].append(f"{expand_field}.*")
                added_wildcard_expands = True

        # If no fields were specified (which can occur through tests) and we added
        # expanded field wildcards, then we also need all fields from the main model.
        if added_wildcard_expands and not sparse_fields:
            flex_options["fields"].append("*")

        return super().apply_flex_fields(fields, flex_options)

    def to_representation(self, instance):
        """
        ``?f=``/``?om=`` (``_flex_options_rep_only``, sourced from query params) narrow the
        representation only. Applying them here, rather than in ``to_internal_value``, keeps a
        write validating against the serializer's full field set while still narrowing the
        response a write returns, since ``to_representation`` runs after ``save()``.

        ``fields=``/``omit=`` passed as serializer kwargs (``_flex_options_base``) are a
        different entry point: ``get_fields()`` applies them before either
        ``to_internal_value`` or ``to_representation`` runs, so they narrow validation and
        representation alike. That is unchanged and deliberate -- a caller constructing a
        serializer with explicit kwargs is opting in to restricting both directions, unlike a
        client shaping a response with a query parameter.

        Delegates the view-bound check and the actual application to
        ``ensure_flex_fields_applied``, the same helper a caller like
        ``VuedaViewSet.get_queryset`` uses to resolve ``.fields`` before an instance is ever
        serialized (for prefetch planning). Both call sites must agree on when application is
        safe and on the ``_flex_fields_rep_applied`` double-application guard, so that logic
        lives in one place rather than two copies that could drift.

        An expand returns a related row's fields only to a user who may list that row. ``expanded_rows_for``
        applies that rule while this serializer and its nested serializers render.
        """
        self._apply_request_fields()
        with expanded_rows_for(self, self._link_rule_request(), [instance]):
            return super().to_representation(instance)

    def _apply_request_fields(self):
        """Resolve ``fields`` for the response when this serializer is the view's own."""
        if "view" in self.context and isinstance(self, self.context["view"].get_serializer_class()):
            self._restore_nested_write_fields()
            ensure_flex_fields_applied(self)

    @property
    def _readable_fields(self):
        return readable_fields(self, super()._readable_fields)

    def _restore_nested_write_fields(self):
        """
        Put back each entry of ``fields`` that ``_expand_fields_for_write`` replaced for ``?nw=``.

        A relation that ``?nw=`` names then appears in the response as it would without ``?nw=``, and ``?e=`` alone
        decides whether the response expands it. An entry that did not exist before the swap, such as an expand
        that only ``Meta.expandable_fields`` declares, leaves ``fields``.
        """
        for name, field in self._nested_write_replaced_fields.items():
            if field is None:
                self.fields.pop(name, None)
            else:
                # The saved field is already bound to this serializer. Assigning it through `fields` binds it again,
                # which DRF rejects, so it goes into BindingDict's own mapping.
                self.fields.fields[name] = field
        self._nested_write_replaced_fields.clear()

    def to_internal_value(self, data):
        """
        Read the body with each relation that ``?nw=`` names swapped for its nested serializer.

        ``settings.NESTED_WRITE_PARAM`` (``nw`` by default) names the relations whose body value holds nested
        objects. Each named relation reads its value through its expanded serializer. Every other relation reads
        a primary key, whatever ``?e=`` names. On a write, ``?e=`` shapes only the response. See the
        nested-writable-inlines guide for the query parameter contract.

        Before any field validates, the view's own serializer rejects two kinds of request with a ``400``:

        - A name in ``?nw=`` that ``invalid_nested_write_errors`` rejects.
        - A body that sends an object, or a list that holds an object, for a relation that ``?nw=`` does not
          name. The message names the parameter.

        ``?f=``/``?om=`` are not applied here. They narrow the representation only, in
        ``to_representation`` (via ``ensure_flex_fields_applied``), so a required field they
        exclude still fails validation instead of silently losing its validator. Deserialization
        must not call ``ensure_flex_fields_applied`` for this reason: that helper runs the full
        ``apply_flex_fields``, sparse-fieldset removal included, which is exactly what would
        drop the validator.
        """
        if "view" in self.context and isinstance(self, self.context["view"].get_serializer_class()):
            self._reject_invalid_nested_writes(data)
            self._expand_fields_for_write(self.fields)

        # Django REST Framework does not automatically pass `initial_data` to nested serializers.
        # Some nested serializers may need access to `initial_data` for validation,
        # so this loop explicitly assigns it to ensure it is available.
        initial_data = self.get_initial()
        for field_name, field in self.fields.items():
            if isinstance(field, serializers.BaseSerializer) and field_name in initial_data:
                field.initial_data = initial_data[field_name]
        # A nested entry's key names the saved row that the entry updates, so a key that the model cannot hold fails
        # here, before the save pass matches or deletes any row.
        if self._nested_write_parent() is not None and isinstance(data, Mapping):
            self._nested_entry_key(self.Meta.model, data)
        self._link_rule_row = self._find_link_rule_row(data)
        self._current_linked_pks_cache = {}
        self._link_rule_data = data if isinstance(data, Mapping) else {}
        self._saved_nested_rows_cache = {}
        with self._validate_nested_links():
            validated = super().to_internal_value(data)
        self._check_generic_foreign_key_links(validated)
        return validated

    def _check_generic_foreign_key_links(self, validated):
        """
        Refuse a generic foreign key that ``validated`` points at a row that the user may not link.

        The rule for related rows that a write links applies to each ``GenericForeignKey`` of the serializer's model
        whose content type field or object id field the serializer writes. The pair takes each field from
        ``validated``. When ``validated`` does not hold a field, the pair takes it from the saved row that
        ``_find_link_rule_row`` returned. A pair that matches the saved row's pair passes, as an unchanged value of
        any relation does. So does a pair whose content type field declares ``links_any_row=True``, and every pair
        when the rule has no requesting user.

        The target must be a row that ``linkable_rows`` keeps among the target model's rows. A target that the
        user may not list, a target that does not exist, and an object id that the target model's primary key
        cannot hold fail with the same error under the object id field. A content type without a model class fails
        under the content type field.
        """
        model = getattr(getattr(self, "Meta", None), "model", None)
        if model is None or not isinstance(validated, Mapping):
            return
        request = self._link_rule_request()
        if request is None:
            return
        for generic_key in model._meta.private_fields:
            if isinstance(generic_key, GenericForeignKey):
                self._check_generic_foreign_key_link(generic_key, validated, request)

    def _check_generic_foreign_key_link(self, generic_key, validated, request):
        """Apply the rule that ``_check_generic_foreign_key_links`` describes to one ``GenericForeignKey``."""
        ct_name, fk_name = generic_key.ct_field, generic_key.fk_field
        written = {field.source: field for field in self._writable_fields if field.source in (ct_name, fk_name)}
        if not written:
            return
        declared_ct_field = next((field for field in self.fields.values() if field.source == ct_name), None)
        if declared_ct_field is not None and relation_links_any_row(declared_ct_field):
            return

        saved = self._link_rule_row if isinstance(self._link_rule_row, models.Model) else None
        ct_attname = generic_key.model._meta.get_field(ct_name).attname
        saved_ct_id = getattr(saved, ct_attname, None)
        saved_object_id = getattr(saved, fk_name, None)

        if ct_name in validated:
            content_type = validated[ct_name]
            ct_id = getattr(content_type, "pk", None)
        else:
            ct_id = saved_ct_id
            content_type = ContentType.objects.get_for_id(ct_id) if ct_id is not None else None
        object_id = validated.get(fk_name, saved_object_id)

        if content_type is None or object_id is None:
            # An empty half sets no link. A create whose missing half arrives at save time is not checked here.
            return
        if saved is not None and ct_id == saved_ct_id and str(object_id) == str(saved_object_id):
            return

        fk_field = written.get(fk_name)
        error_key = (fk_field or written[ct_name]).field_name
        target_model = content_type.model_class()
        if target_model is None:
            ct_field = written.get(ct_name)
            raise serializers.ValidationError(
                {(ct_field or fk_field).field_name: [f"Content type {ct_id} names no model in this project."]},
                code="invalid",
            )
        try:
            target_pk = target_model._meta.pk.to_python(object_id)
        except (DjangoValidationError, TypeError, ValueError):
            target_pk = None
        rows = linkable_rows(target_model._default_manager.all(), request)
        if target_pk is None or not rows.filter(pk=target_pk).exists():
            message = serializers.PrimaryKeyRelatedField.default_error_messages["does_not_exist"]
            raise serializers.ValidationError({error_key: [message.format(pk_value=object_id)]}, code="does_not_exist")

    def _link_rule_request(self):
        """
        Return the request whose user the link rule applies to.

        The method returns ``None`` when the rule does not apply: the context holds no request, or the request has
        no user.
        """
        request = self.context.get("request")
        if getattr(request, "user", None) is None:
            return None
        return request

    def _find_link_rule_row(self, data):
        """
        Return the saved row that the submitted ``data`` updates, or ``None`` for a new row.

        A serializer with an ``instance`` updates that row. A nested row asks its parent serializer, which matches
        the row as the save pass matches it. The rule for linked rows compares each relation with this row.
        """
        if isinstance(self.instance, models.Model):
            return self.instance
        if self._link_rule_request() is None:
            return None
        parent = self._nested_write_parent()
        if parent is None or not isinstance(data, Mapping):
            return None
        return parent._saved_nested_row(self, data)

    def _nested_write_parent(self):
        """
        Return the nested-write serializer that holds this serializer as a nested entry.

        A serializer inside a ``ListSerializer`` returns the parent of that list. The method returns ``None`` for a
        top-level serializer.
        """
        parent = self.parent
        if isinstance(parent, serializers.ListSerializer):
            parent = parent.parent
        return parent if isinstance(parent, FlexFieldsWriteableNestedSerializerMixin) else None

    def _nested_entry_key(self, model, data):
        """
        Return the primary key that the nested entry ``data`` carries, converted to the key type of ``model``.

        The key comes from ``pk`` or from the model's primary key name. The method returns ``None`` when ``data``
        carries no key. A key that is not a valid primary key of ``model``, such as ``"abc"`` for an integer key,
        raises a validation error under the model's primary key name.
        """
        pk = self._get_related_pk(data, model)
        if pk is None:
            return None
        try:
            return model._meta.pk.to_python(pk)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({model._meta.pk.attname: exc.messages}) from exc

    def _saved_nested_row(self, field, data):
        """
        Return the saved row that the save pass matches with the nested entry ``data`` of ``field``.

        ``field`` is the nested serializer, or the child of a ``ListSerializer``. The match depends on the relation:

        - A direct relation and a many-to-many relation name a shared row by primary key. The row comes from the
          rows that a pk-only entry may name, as ``_nested_link_rows`` returns them.
        - A reverse relation matches the primary key only among the rows that belong to the parent's saved row.

        Only a row that the user may list matches, because the entry changes the row.

        An entry that matches no saved row is validated as a new row. The save pass creates a row only for an entry
        without a primary key, or with a key that the client may choose. It refuses any other key. For a reverse
        one-to-one relation, the new row that the save pass creates for the entry replaces the parent's current
        related row.

        The first entry of a relation reads the saved rows of every entry that the relation submits, in one query.
        The method returns ``None`` when the entry matches no saved row, so the save pass creates a new row.
        """
        bound = field.parent if isinstance(field.parent, serializers.ListSerializer) else field
        try:
            related_field, direct = self._get_related_field(bound)
        except FieldDoesNotExist:
            return None
        model = field.Meta.model
        shared = related_field.many_to_many or direct
        parent_row = self._link_rule_row
        if not shared and not isinstance(parent_row, models.Model):
            return None
        if self._nested_entry_key(model, data) is None:
            return None
        key = self._get_related_pk(data, model)

        cache = self._saved_nested_rows_cache
        if bound.field_name not in cache:
            if shared:
                rows = self._nested_link_rows(field)
            else:
                rows = model.objects.filter(**self._get_reverse_relation_lookup(parent_row, related_field))
            rows = self._listable(rows)
            entries = self._link_rule_data.get(bound.field_name)
            if bound is field or not isinstance(entries, list):
                entries = [data]
            cache[bound.field_name] = self._saved_rows_by_pk(rows, field, entries)
        return cache[bound.field_name].get(key)

    def _current_linked_pks(self, source):
        """
        Return the primary keys of the rows that the relation ``source`` links on the saved row.

        The saved row is the one that ``_find_link_rule_row`` returned for the data that this serializer validates.
        The set is empty for a new row. The keys of each relation are read once for each validated row.
        """
        instance = self._link_rule_row
        if not isinstance(instance, models.Model):
            return frozenset()
        cache = self._current_linked_pks_cache
        if source in cache:
            return cache[source]
        try:
            model_field = instance._meta.get_field(source)
        except FieldDoesNotExist:
            model_field = None
        if model_field is not None and model_field.concrete and model_field.is_relation:
            # A foreign key or one-to-one field holds the key on the row, so no query reads it unless the field
            # points at a column other than the related primary key.
            value = getattr(instance, model_field.attname)
            if value is None:
                pks = frozenset()
            elif model_field.target_field.primary_key:
                pks = frozenset((value,))
            else:
                pks = frozenset(
                    model_field.related_model._base_manager.filter(
                        **{model_field.target_field.attname: value}
                    ).values_list("pk", flat=True)
                )
        else:
            linked = getattr(instance, source, None)
            if isinstance(linked, models.Model):
                pks = frozenset((linked.pk,))
            elif hasattr(linked, "values_list"):
                pks = frozenset(linked.values_list("pk", flat=True))
            else:
                pks = frozenset()
        cache[source] = pks
        return pks

    def _listable(self, rows):
        """
        Return the rows of ``rows`` that the requesting user may list, which a nested write may change or remove.

        ``linkable_rows`` decides them, as it does for the rows that a write links. Without a requesting user, the
        method returns ``rows`` unchanged.
        """
        request = self._link_rule_request()
        return rows if request is None else linkable_rows(rows, request)

    @staticmethod
    def _linked_rows(instance, source):
        """
        Return every row that the to-many relation ``source`` links on ``instance``.

        A viewset's queryset can prefetch the relation through a filtered queryset, and the manager then returns only
        the filtered rows. A copy of the instance without its prefetched rows reads the database.
        """
        unprefetched = copy.copy(instance)
        unprefetched._prefetched_objects_cache = {}
        return getattr(unprefetched, source).all()

    def _may_change_row(self, field, row):
        """
        Return whether a nested entry of ``field`` may change ``row``, a shared row that the entry names.

        The write plan holds the rows that each direct and many-to-many entry names, narrowed to those that the user
        could list before anything was saved. A row that this serializer saved earlier in the request may change too.
        """
        bound = field.parent if isinstance(field.parent, serializers.ListSerializer) else field
        plan = self._write_plan
        if plan is None:
            return self._listable(field.Meta.model._base_manager.filter(pk=row.pk)).exists()
        listable = plan.shared.get(bound.source, frozenset())
        return row.pk in listable or row.pk in self._saved_related_pks.get(bound.source, ())

    def _linkable(self, rows, source):
        """
        Return the rows of ``rows`` that this serializer may link through the relation ``source``.

        Those are the rows that ``linkable_rows`` keeps, plus the rows that the saved row already links through
        ``source``. Without a requesting user, the method returns ``rows`` unchanged. ``VuedaRelatedFieldMixin``
        narrows a relation field's queryset with this method.
        """
        request = self._link_rule_request()
        if request is None:
            return rows
        current = self._current_linked_pks(source)
        if not current:
            return linkable_rows(rows, request)
        return rows.filter(models.Q(pk__in=linkable_rows(rows, request).values("pk")) | models.Q(pk__in=current))

    @contextmanager
    def _validate_nested_links(self):
        """Let pk-only shared relations validate as links, including in POST and PUT bodies.

        A link needs no child create fields. Adapt each nested serializer's validation for
        this call only, leaving DRF's field, list, and parent validators in place. Mutations
        still run the original nested validation. This also works with plain DRF children.
        """
        restored = []
        try:
            for field in self._writable_fields:
                try:
                    relation, direct = self._get_related_field(field)
                except FieldDoesNotExist:
                    continue
                if not direct and not relation.many_to_many:
                    continue
                child = field.child if isinstance(field, serializers.ListSerializer) else field
                if not isinstance(child, serializers.ModelSerializer) or isinstance(child, VuedaReadonlySerializer):
                    continue
                original_attribute = child.__dict__.get("run_validation", serializers.empty)
                restored.append((child, original_attribute))
                child.run_validation = partial(self._validate_nested_link, child, child.run_validation)
            yield
        finally:
            for child, original in restored:
                if original is serializers.empty:
                    child.__dict__.pop("run_validation", None)
                else:
                    child.run_validation = original

    def _validate_nested_link(self, field, validate, data=serializers.empty):
        if self._is_nested_link(field, data) and self._resolve_nested_instance(field, data) is not None:
            return {}
        return validate(data)

    @staticmethod
    def _is_nested_link(field, data):
        pk_names = FlexFieldsWriteableNestedSerializerMixin._primary_key_names(field.Meta.model)
        return isinstance(data, Mapping) and bool(data) and set(data) <= pk_names

    def _resolve_nested_instance(self, field, data):
        """
        Return the existing row that a nested entry names by primary key.

        The row comes from the rows that ``_nested_link_rows`` returns. A key outside those rows raises the same
        error as an unknown key. The method returns ``None`` for an entry without a primary key.
        """
        model = field.Meta.model
        pk = self._get_related_pk(data, model)
        if pk is None:
            return None
        try:
            instance = self._nested_link_rows(field).filter(pk=model._meta.pk.to_python(pk)).first()
        except (DjangoValidationError, ValueError, TypeError):
            instance = None
        if instance is None:
            if self._is_new_client_key(field, data, model, pk):
                # The entry creates a row with a key that the client chooses, which no row has.
                return None
            raise self._unknown_key_error(model, pk)
        return instance

    @staticmethod
    def _unknown_key_error(model, pk):
        """Return the error for a key that names no row, or a row that the user may not list."""
        return serializers.ValidationError({model._meta.pk.attname: [f"Object with pk={pk} does not exist."]})

    def _nested_link_rows(self, field):
        """
        Return the rows that a pk-only entry of the nested serializer ``field`` may name.

        Those are the rows that the plain relation field for the same name accepts, the field that the nested
        serializer replaced. A VUEDA relation field returns them from ``get_queryset()``, which keeps only the
        rows that the user may link. When the serializer has no writable plain field for the name, the rows are
        those of the field that ``VuedaSerializer`` builds for the relation: the related model's rows within
        ``limit_choices_to``, narrowed to the rows that the user may link.
        """
        bound = field.parent if isinstance(field.parent, serializers.ListSerializer) else field
        name, source = bound.field_name, bound.source
        model = field.Meta.model
        plain = self.__dict__.get("_unexpanded_fields", {}).get(name)
        relation = getattr(plain, "child_relation", plain)
        if isinstance(relation, serializers.RelatedField) and not relation.read_only:
            if plain.parent is None:
                plain.bind(name, self)
            rows = relation.get_queryset()
            return model._default_manager.none() if rows is None else rows
        rows = model._default_manager.all()
        try:
            model_field = self.Meta.model._meta.get_field(source)
        except FieldDoesNotExist:
            model_field = None
        limit_choices_to = model_field.get_limit_choices_to() if model_field is not None else None
        if limit_choices_to:
            rows = rows.complex_filter(limit_choices_to)
        return self._linkable(rows, source)

    def _check_nested_write_permission(self, field, instance, data):
        """Check the related model's canonical viewset as its own create or update action."""
        model = field.Meta.model
        request = self.context.get("request")
        try:
            registered = get_registration(ContentType.objects.get_for_model(model, for_concrete_model=False).pk)
        except KeyError:
            registered = None
        view_class = registered["viewset"] if registered else None
        action = "update" if instance is not None else "create"
        if request is None or view_class is None or not callable(getattr(view_class, action, None)):
            raise serializers.ValidationError([f"Cannot establish {action} permission for {model._meta.label}."])

        # Keep authentication and application request attributes, but make action-dependent
        # permission selection and checks see the related operation and its submitted data.
        related_request = copy.copy(request)
        related_request.method = "PUT" if instance is not None else "POST"
        related_request._full_data = data
        view = view_class()
        view.request = related_request
        view.action = action
        view.detail = instance is not None
        view.args = ()
        view.kwargs = (
            {view.lookup_url_kwarg or view.lookup_field: getattr(instance, view.lookup_field)} if instance else {}
        )
        view.format_kwarg = None
        try:
            view.check_permissions(related_request)
            if instance is not None:
                # get_object applies the canonical view's queryset restrictions and calls
                # its object-permission hook, just as a direct update would.
                view.get_object()
        except (PermissionDenied, NotAuthenticated, DjangoPermissionDenied, Http404) as exc:
            raise serializers.ValidationError([f"You do not have permission to {action} {model._meta.label}."]) from exc

    def _save_nested_shared_row(self, field, data, save_kwargs):
        instance = self._resolve_nested_instance(field, data)
        is_link = self._is_nested_link(field, data) and instance is not None
        if is_link and not save_kwargs:
            return instance
        # The parent may already link a row that the user may not list. The link may stay, but the row may not change.
        if instance is not None and not self._may_change_row(field, instance):
            if is_link:
                return instance
            model = field.Meta.model
            raise self._unknown_key_error(model, self._get_related_pk(data, model))
        self._check_nested_write_permission(field, instance, data)
        serializer = self._get_serializer_for_field(field, instance=instance, data=data)
        serializer.is_valid(raise_exception=True)
        saved = serializer.save(**save_kwargs)
        bound = field.parent if isinstance(field.parent, serializers.ListSerializer) else field
        self._note_saved_row(bound.source, saved.pk)
        return saved

    def _reject_invalid_nested_writes(self, data):
        """
        Raise a ``400`` for an invalid ``?nw=`` name, or for nested objects that a relation may not accept.

        A relation accepts nested objects only when ``?nw=`` names it. A body value that is an object, or a list
        that holds an object, fails for an expandable relation that ``?nw=`` does not name. The check skips two kinds of
        expandable name. One is a relation that the serializer's ``expand`` argument already swapped. The other has a
        writable plain field that is not a relation, because that field reads its own value.
        """
        names = self._requested_nested_writes
        errors = {name: [message] for name, message in invalid_nested_write_errors(self, names).items()}
        if errors:
            raise VuedaValidationError(errors)
        if not isinstance(data, Mapping):
            return
        param = settings.NESTED_WRITE_PARAM
        for name in self._expandable_fields:
            if name in names or name not in data:
                continue
            field = self.fields.get(name)
            if isinstance(field, serializers.BaseSerializer):
                # An `expand` argument already swapped this relation in get_fields().
                continue
            if (
                field is not None
                and not field.read_only
                and not isinstance(field, (serializers.RelatedField, serializers.ManyRelatedField))
            ):
                # A writable plain field that is not a relation, such as a JSON field, reads its own value.
                continue
            value = data[name]
            if isinstance(value, Mapping) or (
                isinstance(value, (list, tuple)) and any(isinstance(item, Mapping) for item in value)
            ):
                errors[name] = [
                    f"Name this relation in the `{param}` query parameter to send nested objects for it. "
                    "Without that, the relation accepts primary keys."
                ]
        if errors:
            raise VuedaValidationError(errors)

    def _expand_fields_for_write(self, fields):
        """
        Swap each ``?nw=`` relation for its nested serializer, the expand half of
        ``apply_flex_fields``, without its sparse-fieldset removal -- a write validates every
        field regardless of ``?f=``/``?om=``, so removal has no place on this path. Nested
        ``?f=``/``?om=`` selectors for the expanded relation (e.g. ``f=employee.name``) are not
        passed down either, for the same reason: they must not narrow the nested serializer's
        own validation. ``to_representation`` re-swaps the relation with a fresh nested
        serializer that does carry them, for the response.

        ``_make_expanded_field_serializer`` locks each expand that the write may not set.

        A single-object relation that can be empty accepts ``null``. See
        ``_allow_null_when_relation_can_be_empty``.

        ``?nw=`` holds first-level relation names only, and ``_reject_invalid_nested_writes`` rejects any other
        name before this runs. ``?e=`` swaps nothing here. It shapes only the response, through
        ``to_representation``.
        Swapping a relation changes how the body is read and makes the relation required on a ``create``
        or a full ``update``.
        """
        # The loop replaces entries of `fields`, so the null rule reads the plain fields from a copy taken first.
        plain_fields = dict(fields.items())
        for name in self._requested_nested_writes:
            if name in self._expandable_fields:
                # to_representation() puts the entry back, so that only `e` shapes the response.
                self._nested_write_replaced_fields.setdefault(name, plain_fields.get(name))
                # A swapped relation gets no expands of its own. drf-writable-nested saves each nested row through
                # a new serializer, which receives none of the levels below, so a deeper nested object could pass
                # validation here and then fail when the row is saved.
                field = self._make_expanded_field_serializer(name, {}, {}, {})
                if not field.read_only:
                    self._allow_null_when_relation_can_be_empty(name, field, plain_fields)
                fields[name] = field

    def _allow_null_when_relation_can_be_empty(self, name, field, fields):
        """
        Let the expanded serializer ``field`` accept ``null`` when the single relation ``name`` can be empty.

        A reverse one-to-one relation can always be empty. ``null`` deletes the saved child. When the child's
        one-to-one field uses ``SET_NULL`` or ``SET_DEFAULT``, ``null`` sets that field to null or its default
        instead, and the child stays. When another row holds the child with ``PROTECT`` or ``RESTRICT``, the
        delete fails and the response is a ``400``. A forward foreign key or one-to-one relation can be empty
        when its model field has ``null=True``. ``null`` then clears the link and keeps the related row.

        Without this rule, the nested serializer rejects ``null`` with "This field may not be null.", so a
        client could not remove a single related object through the expand that it edits the object with.

        A writable plain field in ``fields`` that writes the same relation can change the result. ``fields``
        holds the serializer's bound fields, before any expand replaces them. A ``HiddenField`` does not count,
        because a client does not send it. For a forward relation, the
        plain field's ``allow_null`` decides. DRF builds that field from the model field's ``null`` and
        ``Meta.extra_kwargs``, and a field that the serializer declares sets its own ``allow_null``. For a
        reverse relation, only a field that the serializer declares decides, because DRF builds every reverse
        relation's plain field with ``allow_null=False``. A read-only plain field, such as one that
        ``Meta.read_only_fields`` lists, does not count. An ``allow_null`` option in ``Meta.expandable_fields``
        wins over all of these. A collection (``"many": True``) is left as it is, because an empty list removes
        its rows.

        Only ``_expand_fields_for_write`` applies the rule, so it covers the relations that the view's
        serializer expands. drf-writable-nested saves each nested row through a new serializer that has none
        of that row's expands, so a deeper level, such as ``profile`` in ``e=items.profile``, could not save
        the ``null``. Its expanded serializer keeps rejecting ``null``.
        """
        if isinstance(field, serializers.ListSerializer) or not isinstance(field, serializers.BaseSerializer):
            return
        _field_serializer, expand_options = unwrap_expandable_field(self._expandable_fields[name])
        if "allow_null" in expand_options:
            return
        source = expand_options.get("source") or name
        # `field` is not bound yet, so drf-writable-nested's lookup gets the source on a stand-in object.
        try:
            related_field, direct = self._get_related_field(SimpleNamespace(source=source))
        except (AttributeError, FieldDoesNotExist):
            return
        plain = next(
            (
                plain_field
                for plain_name, plain_field in fields.items()
                if plain_field.source == source
                and not plain_field.read_only
                and not isinstance(plain_field, (serializers.BaseSerializer, serializers.HiddenField))
                and (direct or plain_name in self._declared_fields)
            ),
            None,
        )
        if plain is not None:
            field.allow_null = plain.allow_null
        elif direct:
            field.allow_null = bool(getattr(related_field, "null", False)) and not related_field.many_to_many
        else:
            field.allow_null = related_field.one_to_one

    def excluded_fields_for_action(self):
        """
        Return the names of the fields that the current write may not set. The default excludes none.

        ``ExcludeFieldsSerializerMixin`` overrides this with its ``exclude_create_fields``,
        ``exclude_update_fields``, and ``exclude_partial_update_fields``. ``_make_expanded_field_serializer``
        locks the expand of each name it returns.
        """
        return frozenset()

    def _make_expanded_field_serializer(self, name, nested_expand, nested_fields, nested_omit):
        """
        Build the nested serializer for the expand ``name``, read-only when a write may not set its relation.

        Every expand is built here, whether a request's ``e`` parameter, an ``expand`` argument, or a parent's
        nested expand names it. A locked expand ignores the relation's data on a write, as a read-only plain
        field does. A response still expands it. ``_expand_is_locked`` decides the lock from
        ``excluded_fields_for_action``, the expand's ``read_only`` option, and the model field's ``editable``.

        ``Meta.read_only_fields`` and a ``read_only`` entry in ``Meta.extra_kwargs`` do not lock an expand.
        They make the plain field read-only, which stops a list of primary keys from being written. An expand
        has its own read-only switches: a ``VuedaReadonlySerializer``, or ``read_only`` in its expand options.
        A serializer can therefore list a reverse foreign key in ``Meta.read_only_fields`` and still write the
        relation's rows through its expand.

        An expand whose options hold a field list (``f``) gets the fields that ``fields_within_expand_list``
        keeps. A wildcard for the expand, such as ``owner.*``, means every field in the list. ``apply_flex_fields``
        adds that wildcard when the request names no field of the expand. A field that the request names, such as
        ``owner.name``, narrows the object within the list. ``expands_within_expand_list`` keeps the nested expands
        within the list too, so ``e=owner.*`` expands only the relations in it. A ``GenericForeignKeySerializer``
        applies its list itself, for each related model.
        """
        field_serializer, expand_options = unwrap_expandable_field(self._expandable_fields[name])
        if isinstance(field_serializer, str):
            field_serializer = self._get_serializer_class_from_lazy_string(field_serializer)
        own_fields = expand_options.get(FIELDS_PARAM)
        if own_fields and not (
            inspect.isclass(field_serializer) and issubclass(field_serializer, GenericForeignKeySerializer)
        ):
            nested_fields = {**nested_fields, name: fields_within_expand_list(own_fields, nested_fields.get(name))}
            if name in nested_expand:
                expandable_names = getattr(getattr(field_serializer, "Meta", None), "expandable_fields", {})
                nested_expand = {
                    **nested_expand,
                    name: expands_within_expand_list(own_fields, nested_expand[name], expandable_names),
                }
        field = super()._make_expanded_field_serializer(name, nested_expand, nested_fields, nested_omit)
        model = getattr(getattr(self, "Meta", None), "model", None)
        if _expand_is_locked(model, name, expand_options, self.excluded_fields_for_action()):
            # DRF forbids a field that is both read-only and required, so drop `required` with it.
            field.read_only = True
            field.required = False
        return field

    def update_or_create_direct_relations(self, attrs, relations):
        """Save each direct relation's row after checking the related viewset's permissions.

        An entry that holds only a primary key links the existing row without saving it or
        checking permissions, when the field has no save arguments. With save arguments, the
        serializer checks and saves the row like any other entry. An unknown primary key raises a validation error
        under the field name.
        """
        for field_name, (field, field_source) in relations.items():
            try:
                attrs[field_source] = self._save_nested_shared_row(
                    field, self.get_initial()[field_name], self._get_save_kwargs(field_name)
                )
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({field_name: exc.detail}) from exc

    def _plan_nested_write(self, instance, relations, reverse_relations):
        """
        Decide, before anything is saved, what the write does to each related row.

        Django's admin works the same way: each inline loads the rows that the user may see, matches every submitted
        row against them, and only then saves. Saving the parent, or another relation, can change which rows a rule
        lets the user list. Deciding first keeps every step on the rows that the user could see when the request
        arrived, which are the rows that a form shows.

        The plan holds, for each reverse and many-to-many relation, the row that each entry updates and the rows that
        the write removes. It also holds, for each direct and many-to-many relation, the rows that the entries name and
        that the user may list. An entry that cannot be planned raises a validation error, so a refused write saves
        nothing. ``instance`` is ``None`` for a create.
        """
        plan = SimpleNamespace(reverse={}, shared={})
        for field_name, (field, source) in relations.items():
            plan.shared[source] = self._listable_named_rows(field, [self.get_initial().get(field_name)])
        for field_name, (related_field, field, source) in reverse_relations.items():
            # A form body builds the nested rows again on each read, so every step uses this one copy.
            entries = self.get_initial().get(field_name)
            if related_field.many_to_many:
                plan.shared[source] = self._listable_named_rows(field, entries or [])
            plan.reverse[field_name] = self._plan_relation(instance, field_name, related_field, field, source, entries)
        return plan

    def _listable_named_rows(self, field, entries):
        """Return the keys of the rows that ``entries`` name by primary key and that the user may list."""
        model = field.Meta.model
        keys = self._entry_pks(model, entries)
        if not keys:
            return frozenset()
        rows = model._base_manager.filter(pk__in=tuple(keys))
        return frozenset(self._listable(rows).order_by().values_list("pk", flat=True))

    def _entry_pks(self, model, entries):
        """Return the primary keys that ``entries`` carry, converted to the key type of ``model``."""
        keys = set()
        for entry in entries:
            if not isinstance(entry, Mapping):
                continue
            pk = self._get_related_pk(entry, model)
            if pk is None:
                continue
            try:
                value = model._meta.pk.to_python(pk)
            except DjangoValidationError:
                continue
            keys.add(tuple(value) if isinstance(value, list) else value)
        return keys

    def _plan_relation(self, instance, field_name, related_field, field, source, entries):
        """
        Plan one reverse or many-to-many relation: the row that each entry updates, and the rows to remove.

        The rows come from the parent's saved rows that the user may list. An entry whose key matches none of them
        fails, with the same error for a row that the user may not list, a row of another parent, and a key that no row
        has. An entry may still carry a key that no row has, when the child serializer lets a client choose the key.

        Every saved row that the user may list and that no entry names is removed. A reverse one-to-one relation holds
        one row, so an entry without a key replaces it. When the user may not list that row, the entry fails, because
        the new row cannot take its place.
        """
        model = field.Meta.model
        many_to_many = related_field.many_to_many
        if instance is None:
            rows = model._base_manager.none()
        elif many_to_many:
            rows = self._linked_rows(instance, source)
        else:
            rows = model.objects.filter(**self._get_reverse_relation_lookup(instance, related_field))
        linked = frozenset(rows.order_by().values_list("pk", flat=True))
        if linked and self._link_rule_request() is not None:
            listable = frozenset(self._listable(rows).order_by().values_list("pk", flat=True))
            # A row that this serializer saved earlier in the request may change again.
            listable |= linked & frozenset(self._saved_related_pks.get(source, ()))
        else:
            listable = linked
        relation = SimpleNamespace(
            related_field=related_field,
            field=field,
            source=source,
            entries=entries,
            linked=linked,
            rows={},
            remove=(),
        )
        if entries is None:
            # `null` for a reverse one-to-one relation removes its row.
            relation.remove = tuple(listable)
            return relation

        single = related_field.one_to_one
        items = [entries] if single else list(entries)
        if many_to_many:
            # The shared rows themselves are checked when each entry saves.
            relation.remove = tuple(listable - self._entry_pks(model, items))
            return relation

        saved = self._saved_rows_by_pk(rows.filter(pk__in=tuple(listable)), field, items)
        errors = []
        for index, item in enumerate(items):
            pk = self._get_related_pk(item, model) if isinstance(item, Mapping) else None
            if pk is not None and pk in saved:
                relation.rows[index] = saved[pk]
                errors.append({})
            elif pk is None or self._is_new_client_key(field, item, model, pk):
                errors.append({})
            else:
                errors.append(self._unknown_key_error(model, pk).detail)
        if any(errors):
            raise serializers.ValidationError({field_name: errors[0] if single else errors})
        if single and not relation.rows and linked - listable:
            raise serializers.ValidationError({field_name: ["This related object cannot be saved."]})
        matched = {row.pk for row in relation.rows.values()}
        relation.remove = tuple(listable - matched)
        return relation

    def _remove_planned_rows(self, instance):
        """Remove the rows that the plan leaves out, one relation at a time in reverse order, as the library does."""
        for relation in reversed(self._write_plan.reverse.values()):
            if relation.remove:
                self.perform_nested_delete_or_update(
                    list(relation.remove), relation.field.Meta.model, instance, relation.related_field, relation.source
                )

    def update_or_create_reverse_relations(self, instance, reverse_relations):
        """
        Save the rows of each reverse and many-to-many relation, as the write plan decided them.

        drf-writable-nested looks up submitted child pks across the whole child table, then saves
        each match with its foreign key set to this parent. A pk that belongs to another parent's
        row would move that row here and update it, although the request was authorized only for
        this parent. The plan matches each entry only among this parent's rows that the user may
        list, before anything was saved, and refuses any other key.

        Many-to-many entries may link shared rows by pk. Changes to those rows require the
        related model's permissions, while parent-owned reverse children keep their matching rules.
        """
        if self._write_plan is None:
            # Called on its own, outside create() and update(), so it plans and removes nothing else.
            self._write_plan = self._plan_nested_write(instance, {}, reverse_relations)
            try:
                return self.update_or_create_reverse_relations(instance, reverse_relations)
            finally:
                self._write_plan = None
        for field_name in reverse_relations:
            relation = self._write_plan.reverse[field_name]
            if relation.entries is None:
                continue
            if relation.related_field.many_to_many:
                self._save_nested_many_to_many(instance, field_name, relation)
            else:
                self._save_planned_reverse_rows(instance, field_name, relation)

    def _save_planned_reverse_rows(self, instance, field_name, relation):
        """Save each entry of a reverse relation over the row that the plan matched, or as a new row."""
        related_field, field = relation.related_field, relation.field
        single = related_field.one_to_one
        items = [relation.entries] if single else relation.entries
        save_kwargs = dict(self._get_save_kwargs(field_name))
        if isinstance(related_field, GenericRelation):
            save_kwargs.update(self._get_generic_lookup(instance, related_field))
        else:
            save_kwargs[related_field.name] = instance
        # The plan holds the keys. The rows are read now, after the parent saved, because saving the parent can change
        # its children, and a row that a removal deleted is saved as a new row, as drf-writable-nested does.
        keys = tuple(row.pk for row in relation.rows.values())
        fresh = {row.pk: row for row in field.Meta.model.objects.filter(pk__in=keys)} if keys else {}
        rows = {index: fresh[row.pk] for index, row in relation.rows.items() if row.pk in fresh}
        if single and not rows and not self._get_related_pk(relation.entries, field.Meta.model):
            # Saving the parent can create its child, such as in a `post_save` receiver. The entry updates that child,
            # as drf-writable-nested does. The plan removed every child that the user could list.
            current = field.Meta.model.objects.filter(**self._get_reverse_relation_lookup(instance, related_field))
            made_by_the_save = current.exclude(pk__in=tuple(relation.linked)).first()
            if made_by_the_save is not None:
                rows[0] = made_by_the_save
        errors = []
        for index, item in enumerate(items):
            serializer = self._get_serializer_for_field(field, instance=rows.get(index), data=item)
            try:
                serializer.is_valid(raise_exception=True)
                item["pk"] = serializer.save(**save_kwargs).pk
                self._note_saved_row(relation.source, item["pk"])
                errors.append({})
            except serializers.ValidationError as exc:
                errors.append(exc.detail)
        if any(errors):
            raise serializers.ValidationError({field_name: errors[0] if single else errors})

    def _note_saved_row(self, source, pk):
        """
        Keep the key of a related row that this serializer created, changed, or linked through ``source``.

        A view can save the serializer twice, and the second save may change these rows again although the user may
        not list them. A row that another part of the save created, such as a ``post_save`` receiver, is not kept.
        """
        if source not in self._saved_related_pks:
            self._saved_related_pks[source] = set()
        self._saved_related_pks[source].add(pk)

    @staticmethod
    def _is_new_client_key(field, entry, model, pk):
        """Return whether ``entry`` chooses a primary key through a writable field, and no row has that key."""
        names = FlexFieldsWriteableNestedSerializerMixin._primary_key_names(model)
        writable = any(
            name in entry and not child.read_only and child.source in names for name, child in field.fields.items()
        )
        if not writable:
            return False
        try:
            key = model._meta.pk.to_python(pk)
        except DjangoValidationError:
            return False
        # A multi-table inheritance child shares its key with each parent table, and saving the child would update a
        # parent row that has the key.
        return not any(table._base_manager.filter(pk=key).exists() for table in (model, *model._meta.get_parent_list()))

    def _save_nested_many_to_many(self, instance, field_name, relation):
        field, field_source = relation.field, relation.source
        instances, errors = [], []
        for entry in relation.entries:
            try:
                related = self._save_nested_shared_row(field, entry, self._get_save_kwargs(field_name))
                entry["pk"] = related.pk
                if related.pk not in relation.linked:
                    self._note_saved_row(field_source, related.pk)
                instances.append(related)
                errors.append({})
            except serializers.ValidationError as exc:
                errors.append(exc.detail)
        if any(errors):
            raise serializers.ValidationError({field_name: errors})
        getattr(instance, field_source).add(*instances)

    def perform_nested_delete_or_update(self, pks_to_delete, model_class, instance, related_field, field_source):
        """
        Remove the rows that a nested update leaves out, and report a protected or restricted delete as a validation
        error.

        The write plan passes only rows that the user could list before anything was saved. A many-to-many row loses
        its link, a row whose foreign key uses ``SET_NULL`` or ``SET_DEFAULT`` gets that value, and any other row is
        deleted.

        drf-writable-nested turns a ``ProtectedError`` into a ``400``. A row that another model references with
        ``on_delete=RESTRICT`` raises ``RestrictedError`` instead, which the library does not catch, so the request
        would fail with a ``500``. It gets the same ``400`` as a protected row.
        """
        try:
            return super().perform_nested_delete_or_update(
                pks_to_delete, model_class, instance, related_field, field_source
            )
        except ProtectedError as exc:
            self.fail("cannot_delete_protected", instances=", ".join(str(protected) for protected in exc.args[1]))
        except RestrictedError as exc:
            self.fail(
                "cannot_delete_protected",
                instances=", ".join(sorted(str(restricted) for restricted in exc.restricted_objects)),
            )

    def _get_reverse_relation_lookup(self, instance, related_field):
        """Return the filter that selects the rows of ``related_field`` that belong to ``instance``."""
        if isinstance(related_field, GenericRelation):
            return self._get_generic_lookup(instance, related_field)
        if related_field.many_to_many:
            return None
        return {related_field.name: instance}

    def _keep_hidden_links(self, instance, validated_data):
        """
        Add to each plain list of related rows the linked rows that the user may not list.

        DRF saves the list with the related manager's ``set()``, which unlinks every row that the list leaves out.
        The rule follows the field's rule for rows that a write links. A plain DRF relation field and a field that
        declares ``links_any_row=True`` link rows that the user may not list, so they unlink such rows too. A list that
        server code passes to ``save()`` is not the user's, so it is saved as it is.
        """
        if self._link_rule_request() is None:
            return
        passed_to_save = getattr(self, "_save_kwargs", {})
        for field in self._writable_fields:
            relation = getattr(field, "child_relation", None)
            if not isinstance(relation, VuedaRelatedFieldMixin) or relation_links_any_row(relation):
                continue
            if field.source in passed_to_save:
                continue
            manager = getattr(instance, field.source, None) if field.source in validated_data else None
            if not hasattr(manager, "set"):
                continue
            linked = self._linked_rows(instance, field.source)
            hidden = linked.exclude(pk__in=self._listable(linked).order_by().values("pk"))
            # Code such as `validate()` can set plain keys, which Django's `set()` accepts.
            kept = {getattr(row, "pk", row) for row in validated_data[field.source]}
            validated_data[field.source] = [
                *validated_data[field.source],
                *(row for row in hidden if row.pk not in kept),
            ]

    def _saved_rows_by_pk(self, rows, field, related_data):
        """
        Return the rows of ``rows`` that the nested entries ``related_data`` of ``field`` name by primary key.

        The result maps each submitted key, as a string, to its row, so another spelling of a key, such as an
        uppercase UUID, finds the row too. One query reads every row. An entry that is not a mapping, or whose key is
        not a valid primary key of the model, names no row.
        """
        pk_field = field.Meta.model._meta.pk
        pks = {}
        for pk in self._extract_related_pks(field, [entry for entry in related_data if isinstance(entry, Mapping)]):
            try:
                value = pk_field.to_python(pk)
            except DjangoValidationError:
                continue
            pks[pk] = tuple(value) if isinstance(value, list) else value
        found = {row.pk: row for row in rows.filter(pk__in=tuple(pks.values()))}
        return {pk: found[value] for pk, value in pks.items() if value in found}

    @staticmethod
    def _primary_key_names(model):
        """
        Return the names under which a nested entry can carry the primary key of ``model``.

        drf-writable-nested reads ``pk`` and the key's column name. A key that is a relation has a field name of its
        own, such as ``user`` for ``user_id``. A multi-table inheritance child keeps its key in the link to its parent,
        such as ``line_ptr``, while DRF returns it under the root model's key name, such as ``id``.
        """
        pk_field = model._meta.pk
        names = {"pk", pk_field.name, pk_field.attname}
        while pk_field.is_relation and getattr(pk_field.remote_field, "parent_link", False):
            pk_field = pk_field.target_field
            names.add(pk_field.name)
        return names

    def _get_related_pk(self, data, model_class):
        """
        Return the primary key that a nested entry carries, as a string, or ``None``.

        An entry can carry the key under any name that ``_primary_key_names`` returns. An entry that carries two
        different keys fails, because one key would choose the row and the other would be saved into it.
        """
        keys = {
            str(value)
            for name in self._primary_key_names(model_class)
            if (value := data.get(name)) not in (None, "") and not isinstance(value, (Mapping, list))
        }
        if len(keys) > 1:
            raise serializers.ValidationError(
                {model_class._meta.pk.attname: ["The row names more than one primary key."]}
            )
        return next(iter(keys), None)

    def _extract_relations(self, validated_data):
        # A read-only serializer validates any input, even a missing key, to `{}`, which the
        # library pops from `validated_data` as a direct relation to save. Keep a model instance
        # passed to `save()` for a read-only direct relation, so the parent still stores it.
        readonly_values = {
            field.source: validated_data[field.source]
            for field in self._writable_fields
            if isinstance(field, VuedaReadonlySerializer) and field.source in validated_data
        }
        relations, reverse_relations = super()._extract_relations(validated_data)

        # Tuples, so we can modify inline, as needed. You cannot create or update a readonly
        # serializer, so its relation takes no part in the save.
        for field_name, (field, field_source) in tuple(relations.items()):
            if isinstance(field, VuedaReadonlySerializer):
                del relations[field_name]
                if isinstance(readonly_values.get(field_source), models.Model):
                    validated_data[field_source] = readonly_values[field_source]
        for field_name, (_related_field, field, _field_source) in tuple(reverse_relations.items()):
            if isinstance(field, (VuedaReadonlySerializer, VuedaReadonlyListSerializer)):
                del reverse_relations[field_name]

        return relations, reverse_relations

    def _validate_unique_fields(self, validated_data):
        """
        Run the unique validators that ``UniqueFieldsMixin`` moved out of field validation.

        Each field's value is read from ``validated_data`` at the field's ``source``. The check skips a field
        whose value the data lacks or holds as ``None``, because DRF field validation runs no validators on those
        values. A ``None`` value can clash with no row, because the database accepts any number of ``NULL``
        values in a unique column. A value that another row holds raises a ``ValidationError`` keyed by the
        field name.
        """
        for field_name, unique_validator in self._unique_fields:
            field = self.fields[field_name]
            value = self._unique_field_value(field, validated_data)
            if value is None:
                continue
            try:
                unique_validator(value, field)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({field_name: exc.detail}) from exc

    @staticmethod
    def _unique_field_value(field, validated_data):
        """Return the value that ``validated_data`` holds at ``field``'s source. Return ``None`` when it holds none."""
        value = validated_data
        for attr in field.source_attrs:
            if not isinstance(value, Mapping) or attr not in value:
                return None
            value = value[attr]
        return value

    def create(self, validated_data):
        """
        Create the parent and its related rows from a plan that is made before anything is saved.

        drf-writable-nested's ``create`` runs the same steps. ``UniqueFieldsMixin`` checks the unique fields first,
        which this method does too, because it calls the model serializer's ``create`` directly.
        """
        self._validate_unique_fields(validated_data)
        relations, reverse_relations = self._extract_relations(validated_data)
        self._write_plan = self._plan_nested_write(None, relations, reverse_relations)
        try:
            self.update_or_create_direct_relations(validated_data, relations)
            instance = super(drf_writable_nested.NestedUpdateMixin, self).create(validated_data)
            self.update_or_create_reverse_relations(instance, reverse_relations)
            return instance
        finally:
            self._write_plan = None

    def update(self, instance, validated_data):
        """
        Update the parent and its related rows from a plan that is made before anything is saved.

        The steps follow Django's admin: plan every relation, save the direct relations, save the parent, remove the
        rows that the plan leaves out, then save each relation's rows. drf-writable-nested saves before it removes, and
        decides each step after the steps before it wrote.
        """
        # UniqueFieldsMixin moves unique checks from field validation to create/update, and the
        # super() call below skips its update, so run the check here before anything is written.
        self._validate_unique_fields(validated_data)
        relations, reverse_relations = self._extract_relations(validated_data)
        self._write_plan = self._plan_nested_write(instance, relations, reverse_relations)
        try:
            self._keep_hidden_links(instance, validated_data)
            self.update_or_create_direct_relations(validated_data, relations)
            instance = super(drf_writable_nested.NestedUpdateMixin, self).update(instance, validated_data)
            # Removing first keeps a form body's new rows: it builds the rows again on each read, so the keys that the
            # save writes into one copy are missing from the next.
            self._remove_planned_rows(instance)
            self.update_or_create_reverse_relations(instance, reverse_relations)
            instance.refresh_from_db()
            return instance
        finally:
            self._write_plan = None


class ExcludeFieldsSerializerMixin:
    """
    Make fields read-only for one kind of write, named in the serializer's ``Meta``.

    ``Meta.exclude_create_fields`` lists the fields that a ``create`` (``POST``) cannot set.
    ``Meta.exclude_update_fields`` lists the fields that an ``update`` (``PUT``) cannot set.
    ``Meta.exclude_partial_update_fields`` lists the fields that a ``partial_update`` (``PATCH``) cannot set.
    Each action reads only its own list. A ``PATCH`` does not read ``exclude_update_fields``, so a serializer
    that sets only that list lets a ``PATCH`` set its fields. The ``vueda_core.W002`` system check warns about
    such a serializer. The fields stay in responses. Model info reports each locked field, and each expand of one, with
    ``read_only_actions``. That key lists the write actions that lock it, so the client's default forms
    show the field read-only or leave it out. Fields made read-only this way still show as writable in
    OPTIONS responses: https://github.com/encode/django-rest-framework/discussions/8606#discussioncomment-3899252

    The action comes from the view in the serializer's context. When the context has no view, no fields
    are excluded and every field keeps its declared writability.

    Use a serializer with this mixin only on a ViewSet. Only a ViewSet has an ``action``. A DRF generic
    view such as ``UpdateAPIView`` handles writes without one, so the mixin cannot tell a ``create`` from
    an ``update``, and a write through it could set every field that the exclusions lock. Building the
    fields with any view that has no ``action`` in context raises ``ImproperlyConfigured``.

    An expand of an excluded field cannot set it either. Naming the field in ``e`` gives it a read-only nested
    serializer for that write.
    """

    def get_extra_kwargs(self):
        kwargs = super().get_extra_kwargs()
        for field in self.excluded_fields_for_action():
            if field not in kwargs:
                kwargs[field] = {}
            kwargs[field]["read_only"] = True
        return kwargs

    def excluded_fields_for_action(self):
        """
        Return the names of the fields that the view's current action excludes.

        The method returns the ``Meta.exclude_<action>_fields`` list for the view's action. A ``create`` returns
        ``Meta.exclude_create_fields``. An ``update`` returns ``Meta.exclude_update_fields``. A ``partial_update``
        returns ``Meta.exclude_partial_update_fields``. The set is empty when the list is not set, when the
        action is not one of these, or when the context has no view.

        Raises:
            ImproperlyConfigured: The view in the context has no ``action``, so it is not a ViewSet.
        """
        view = self.context.get("view")
        if view is not None and not hasattr(view, "action"):
            raise ImproperlyConfigured(
                f"{type(self).__name__} uses ExcludeFieldsSerializerMixin, but its view, {type(view).__name__}, "
                "is not a ViewSet. The mixin picks its exclusions by the ViewSet's action, which tells a create "
                "from an update. Without an action, a write through this view could set every field that "
                "exclude_create_fields, exclude_update_fields, or exclude_partial_update_fields locks. Use the "
                "serializer on a ViewSet. If the view must stay as it is, give it a serializer without the mixin, "
                "and lock fields there with read_only=True."
            )
        action = getattr(view, "action", None)
        # Only the write actions have exclusions. An extra action gets none, even when Meta has an
        # exclude_<action>_fields attribute that matches its name.
        if action not in WRITE_ACTIONS:
            return frozenset()
        return frozenset(getattr(self.Meta, action_setting_name(EXCLUDE_FIELDS_SETTING, action), None) or ())


class VuedaExpandableFieldsSerializerMixin:
    """
    Serializer mixin that builds structured metadata about expandable fields for the
    ``/info/`` meta-API and OpenAPI schema. Automatically omits ``available_actions``
    from nested expand representations.
    """

    field_display_choices: ClassVar[dict] = {}

    def apply_flex_fields(self, fields, flex_options):
        """Omit ``available_actions`` from every expanded object.

        Each requested expand name gains a ``<name>.available_actions`` omit. A next-level omit on a
        name also keeps that name from being dropped by a top-level ``?om=``, as flex-fields treats
        it as an omit inside the expanded object rather than of the object itself.

        A wildcard expand resolves to the declared expandable names first, as flex-fields does, so each
        expanded serializer receives the omit. Names the request omits get no nested omit, so a
        top-level ``?om=`` still drops them from a wildcard expand.
        """
        expand_fields, _next_expand_fields = split_levels(flex_options["expand"])
        omit = list(flex_options["omit"])
        if self._contains_wildcard_value(expand_fields):
            expand_fields = [name for name in self._expandable_fields if name not in omit]
        for field_name in expand_fields:
            omit_path = f"{field_name}.available_actions"
            if omit_path not in omit:
                omit.append(omit_path)
        return super().apply_flex_fields(fields, {**flex_options, "omit": omit})

    def generate_expand_model_info(self, write_exclusions=None) -> list:
        """
        Build the base list of expand descriptors for the ``/info/`` meta-API from
        ``Meta.expandable_fields``. This is the internal generation step; serializers that need to
        customize the final expand metadata should override ``get_expand_model_info`` instead.

        ``write_exclusions`` maps a write action, such as ``update``, to the field names that the action
        excludes. Model info builds it from ``excluded_fields_for_action``. An expand whose ``read_only`` is
        ``False`` gets ``read_only_actions`` when an action in this mapping locks it. That key lists each
        locking action, in ``WRITE_ACTIONS`` order. Without the mapping, no expand gets the key.

        Each expand's serializer is built with a context that holds only this serializer's request. A
        relation field with no ``queryset`` and no model relation behind it gets its related model from
        ``get_queryset()``, and that override can then read the request. The context has no view, so a
        serializer that reads the view sees none and acts as it does outside a request. The parent's view
        stays out because a serializer that reads it, such as one using ``ExcludeFieldsSerializerMixin``,
        must not act on the parent view's action (``vueda_core.E008``).
        """
        from vueda.info.serializers import ModelInfoSerializer

        meta = self.Meta if hasattr(self, "Meta") else None
        expandable_fields = meta.expandable_fields if hasattr(meta, "expandable_fields") else {}

        request = self.context.get("request")
        expand_context = {"request": request} if request is not None else {}

        expands_data = []

        for field_name, field_data in expandable_fields.items():
            expand_item = {
                "name": field_name,
                "read_only": False,
                "many": False,
            }

            # flex fields only deals with tuples, not lists.
            field_serializer, expand_options = unwrap_expandable_field(field_data)

            # Copied to deal with serializer strings.
            # https://github.com/openbook-education/drf-flex-fields2/blob/433ea0ce084504766b19486de279f27b9df8d0dc/
            #   src/rest_flex_fields2/serializers.py#L155-L156
            if isinstance(field_serializer, str):
                field_serializer = self._get_serializer_class_from_lazy_string(field_serializer)

            # For ways that bypass system checks, validate that this is a class.
            if not inspect.isclass(field_serializer):
                raise VuedaValidationError(
                    "This is not a valid `expandable_fields` definition. It must be a tuple of a Serializer/Field"
                    " class and options, or simply a Serializer/Field Class.",
                    {"name": field_name},
                )

            if "many" in expand_options:
                expand_item["many"] = expand_options["many"]

            if issubclass(field_serializer, (GenericForeignKeySerializer, VuedaReadonlySerializer)):
                expand_item["read_only"] = True
            else:
                # The write path's rule without a write's exclusions, so an expand that no write can set is
                # reported read-only, and the client does not offer it.
                expand_item["read_only"] = _expand_is_locked(
                    getattr(meta, "model", None), field_name, expand_options, frozenset()
                )
                if not expand_item["read_only"] and write_exclusions:
                    read_only_actions = [
                        action
                        for action in WRITE_ACTIONS
                        if _expand_is_locked(
                            getattr(meta, "model", None),
                            field_name,
                            expand_options,
                            write_exclusions.get(action, frozenset()),
                        )
                    ]
                    if read_only_actions:
                        expand_item["read_only_actions"] = read_only_actions

            if hasattr(field_serializer, "Meta") and hasattr(field_serializer.Meta, "model"):
                field_meta = field_serializer.Meta.model._meta
                expand_item["app_label"] = field_meta.app_label
                expand_item["model"] = field_meta.model_name

                # Expandable fields don't need available actions.
                fields = ModelInfoSerializer().get_model_fields_data(
                    field_serializer, excluded_fields={"available_actions"}, context=expand_context
                )

                # Mirror ModelInfoSerializer.get_model_fields: this expand's own nested serializer may
                # correct its generated field metadata (e.g. for a SerializerMethodField), and that
                # correction must be applied here too, not just when the nested serializer is used as
                # a root canonical serializer. The override gets the same context as the field data
                # that it corrects.
                get_field_model_info = getattr(field_serializer(context=expand_context), "get_field_model_info", None)
                if get_field_model_info is not None:
                    fields = get_field_model_info(fields)

                if settings.REST_FLEX_FIELDS2["FIELDS_PARAM"] in expand_options:
                    # We need to call tuple, as we are modifying the dictionary.
                    for field_name, field in tuple(fields.items()):
                        if field.get("pk"):  # Always keep the pk.
                            continue
                        if field_name not in expand_options[settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]]:
                            del fields[field_name]
                        if "many" not in field:
                            field["many"] = False
                        if "read_only" not in field:
                            field["read_only"] = False
                        if "required" not in field:
                            field["required"] = False
                        if "choices" not in field:
                            field["choices"] = False

                expand_item[settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]] = fields

            expands_data.append(expand_item)

        return expands_data

    def get_expand_model_info(self, expands):
        """
        Customization hook for the ``model_expands`` metadata the ``/info/`` meta-API returns for this
        serializer. Receives the generated list of expand descriptors and must return a list in the same
        shape; override to add or adjust entries, such as the real type of a ``SerializerMethodField``.
        The default implementation returns ``expands`` unchanged.
        """
        return expands

    def get_field_model_info(self, fields):
        """
        Customization hook for the ``model_fields`` metadata the ``/info/`` meta-API returns for this
        serializer. Receives the generated field metadata dict (keyed by field name) and must return a
        dict in the same shape; override to correct or add entries, such as the real type of a
        ``SerializerMethodField``. The default implementation applies ``field_display_choices``.
        """
        for field_name, choices in self.get_field_display_choices().items():
            if field_name in fields:
                fields[field_name]["display_choices"] = self.serialize_display_choices(choices)
        return fields

    def get_field_display_choices(self):
        """
        Return display label mappings for serializer fields.

        ``field_display_choices`` should be keyed by serializer field name. Each value may be either a
        mapping of ``{stored_value: label}``, an iterable of ``(stored_value, label)`` pairs, or an
        iterable of objects with ``value`` and ``label`` keys. The client shows these labels in read views
        and list columns. On create and update forms, it also shows them beside the toggle of a boolean
        field without choices. The labels do not change validation choices.
        """
        return self.field_display_choices

    @staticmethod
    def serialize_display_choices(choices):
        """Return model-info ``display_choices`` entries from a display-choice declaration."""
        if isinstance(choices, Mapping):
            choices = choices.items()

        choice_data = []
        for choice in choices:
            if isinstance(choice, Mapping):
                value = choice["value"]
                label = choice["label"]
            else:
                value, label = choice
            choice_data.append({"label": label, "value": value})

        return choice_data

    def get_schema_operation_parameters(self, operation_id, parameters):
        expandable_fields = self.get_schema_expandable_fields()

        enums = set()
        for expandable_field in expandable_fields:
            name = expandable_field["name"]
            enums.add(name)

        if enums:
            parameters.append(
                {
                    "name": settings.REST_FLEX_FIELDS2["EXPAND_PARAM"],
                    "required": False,
                    "in": "query",
                    "description": "Replaces simple values with complex, nested serializations.",
                    "schema": {
                        "title": "Expandable Fields",
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": sorted(enums),
                        },
                    },
                }
            )

        schema_fields = self.get_schema_fields()

        if schema_fields:
            parameters.append(
                {
                    "name": settings.REST_FLEX_FIELDS2["FIELDS_PARAM"],
                    "required": False,
                    "in": "query",
                    "description": "Selects a sparse subset of fields to include in the response.",
                    "schema": {
                        "title": "Sparse Fields",
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": sorted(schema_fields),
                        },
                    },
                }
            )

        return parameters

    @staticmethod
    def _reduce_field_model_info_for_schema(original_expands_data):
        """
        Reduce ``model_fields``/``model_expands``-shaped metadata (as produced by ``generate_expand_model_info``/
        ``ModelInfoSerializer.get_model_fields_data`` and corrected by ``get_expand_model_info``/
        ``get_field_model_info``) to what an OpenAPI schema needs: a label, the DRF field type (renamed from
        ``type_serializer`` to ``type``), whether the value is required, and its choices. Drops the database/model
        type detail (``type_db``/``type_model``), the serializer class ancestry (``type_serializer_ancestors``), the
        ``many``/``read_only`` flags, the ``hidden`` and ``list_default``
        flags, help text, and constraint bookkeeping (``max_value``, ``min_value``, ``max_length``, ``min_length``,
        ``max_digits``, ``decimal_places``, ``pk``) that ``/info/`` also reports but the schema does not need.

        Handles three shapes: a flat ``model_fields``-style dict keyed by field name (from ``get_schema_fields``);
        a list of ``model_expands``-style descriptors with nested per-field metadata under the
        ``FIELDS_PARAM`` key (a related-model-backed expand); and a list of descriptors with no nested fields
        (a ``SerializerMethodField``-backed expand with no related model), whose own type metadata sits directly
        on the descriptor instead of under ``FIELDS_PARAM``. The reduction applies to the descriptor itself as
        well as to any nested fields, so a descriptor's own ``many``/``read_only``/type keys are reduced too.
        """

        drop_keys = (
            "type_db",
            "type_model",
            "type_serializer_ancestors",
            "many",
            "read_only",
            "hidden",
            "list_default",
            "help_text",
            "max_value",
            "min_value",
            "max_length",
            "min_length",
            "max_digits",
            "decimal_places",
            "pk",
            "display_choices",
        )

        def update_data(field_data):
            for key in drop_keys:
                field_data.pop(key, None)
            if "type_serializer" in field_data:
                if "type" not in field_data:
                    field_data["type"] = field_data["type_serializer"]
                del field_data["type_serializer"]

        if isinstance(original_expands_data, dict):
            expands_data = original_expands_data.values()
        else:
            expands_data = original_expands_data

        for expand_item in expands_data:
            if not isinstance(expand_item, dict):
                continue
            fields_param = expand_item.get(settings.REST_FLEX_FIELDS2["FIELDS_PARAM"])
            if isinstance(fields_param, dict):
                for field_data in fields_param.values():
                    update_data(field_data)
            update_data(expand_item)

        return original_expands_data

    def get_schema_expandable_fields(self):
        """
        Build the ``expand`` query parameter's documented values for the OpenAPI schema, reusing the same
        generation (``generate_expand_model_info``) and customization hook (``get_expand_model_info``) the
        ``/info/`` meta-API uses for ``model_expands``, then reducing the result to what the schema needs.
        """
        expands_data = self.generate_expand_model_info()
        expands_data = self.get_expand_model_info(expands_data)
        return self._reduce_field_model_info_for_schema(expands_data)

    def get_schema_fields(self):
        """
        Build this serializer's own field metadata for OpenAPI schema purposes, mirroring how ``model_fields``
        is generated for the ``/info/`` meta-API: inspect the serializer's own fields with
        ``ModelInfoSerializer.get_model_fields_data``, then run the result through ``get_field_model_info`` so
        a serializer that already corrects a ``SerializerMethodField``'s metadata for ``/info/`` gets the same
        correction reflected in its schema, then reduce to the keys the schema needs. Returns an empty dict when
        this serializer has no ``Meta.model`` to inspect.

        Passes ``self.context`` along so ``get_model_fields_data`` re-instantiates this *same* serializer
        class with the view already in context (rather than bare) -- this is describing this serializer's
        own fields, not another serializer's, so reusing ``self``'s context here is always correct.
        """
        from vueda.info.serializers import ModelInfoSerializer

        meta = self.Meta if hasattr(self, "Meta") else None
        model = meta.model if hasattr(meta, "model") else None

        if model is None:
            return {}

        fields = ModelInfoSerializer().get_model_fields_data(self.__class__, context=self.context)
        fields = self.get_field_model_info(fields)

        return self._reduce_field_model_info_for_schema(fields)


class FormattedNameSerializerMixin:
    """
    Builds a model serializer's ``formatted_name`` field from the model's formatted name source.

    Every model gets a ``FormattedNameField``, which reads the ``formatted_name`` column or the
    annotation that ``formatted_name_lookup_expression`` adds. When a row has neither value loaded,
    the field falls back to the model's methods. A serializer that declares its own
    ``formatted_name`` field keeps that declaration.

    List this mixin before ``ModelSerializer`` in the class's bases. Otherwise DRF's own
    ``build_field()`` and ``get_default_field_names()`` run instead of this mixin's.
    """

    def get_default_field_names(self, declared_fields, model_info):
        """
        Add ``formatted_name`` to the fields that ``Meta.fields = "__all__"`` selects.

        DRF selects the declared fields and the model's own fields. A model whose formatted name
        comes from a lookup expression or a method has no ``formatted_name`` column, so DRF would
        leave the field out.
        """
        field_names = super().get_default_field_names(declared_fields, model_info)
        if FORMATTED_NAME not in field_names:
            field_names.append(FORMATTED_NAME)
        return field_names

    def build_field(self, field_name, info, model_class, nested_depth):
        """
        Build ``formatted_name`` as a ``FormattedNameField``.

        DRF calls this only for a name in ``Meta.fields`` that the serializer does not declare, so
        a declared ``formatted_name`` field always takes precedence.
        """
        if field_name != FORMATTED_NAME:
            return super().build_field(field_name, info, model_class, nested_depth)
        return FormattedNameField, {}

    @conditional_extend_schema_field_decorator({"type": "string", "nullable": True})
    def get_formatted_name(self, obj):
        return formatted_name_of(obj)


class VuedaListSerializer(serializers.ListSerializer):
    """
    List serializer for ``VuedaSerializer`` subclasses. Annotates the queryset with
    ``formatted_name`` when the child serializer's model has ``formatted_name_lookup_expression``,
    mirroring the annotation that ``VuedaViewSet.get_queryset()`` applies for direct requests.
    This ensures ``formatted_name`` is populated even when objects are fetched via a related
    manager during expand (which bypasses the viewset queryset).

    The annotate is skipped when ``formatted_name`` is already present in the queryset's
    annotations -- not only to avoid redundant work, but because annotating a queryset that is
    serving a prefetched relation clones it, discarding the cached prefetch result and forcing a
    fresh query per row. ``vueda.core.viewsets.build_prefetch_plan`` pre-annotates a to-many
    expand's ``Prefetch`` queryset for exactly this reason, so this check finds it already done.

    A ``many=True`` write validates and saves every row through one child serializer. DRF builds that child with the
    list's ``data=``, so the child's ``initial_data`` is the whole list, and ``get_initial()`` returns ``{}``. The
    nested-write mixins read each relation's nested data through ``get_initial()``. Before the child validates or saves
    a row, the list therefore sets the child's ``initial_data`` to that row. This applies to the list that a view or an
    integrator builds with ``many=True``. A to-many relation inside a row is saved by drf-writable-nested through a new
    serializer for each of its rows, so a list with a parent leaves its child as it is.
    """

    def to_internal_value(self, data):
        self._submitted_rows = []
        return super().to_internal_value(data)

    def run_child_validation(self, data):
        if self.parent is None:
            self._submitted_rows.append(data)
            self.child.initial_data = data
        return super().run_child_validation(data)

    @transaction.atomic
    def save(self, **kwargs):
        """
        Save every row, and roll back every row if any row's nested write is denied or invalid.

        A single write rolls back the same way. drf-writable-nested reads the keyword arguments of ``save()`` for each
        relation from the serializer's own ``save()``, which a list write never calls, so the list records them on its
        child as that method would.
        """
        if self.parent is None:
            self.child._save_kwargs = defaultdict(dict, kwargs)
        return super().save(**kwargs)

    def create(self, validated_data):
        rows = getattr(self, "_submitted_rows", None)
        if self.parent is not None or rows is None:
            return super().create(validated_data)
        instances = []
        for row, attrs in zip(rows, validated_data, strict=True):
            self.child.initial_data = row
            instances.append(self.child.create(attrs))
        return instances

    @property
    def renders_lists(self):
        """Whether ``to_representation`` renders a list of rows. A subclass that overrides it may need a queryset."""
        return type(self).to_representation is VuedaListSerializer.to_representation

    def resolve_rows(self, data):
        """
        Return the rows of ``data`` with the annotations that the child serializer reads.

        ``data`` is a relation's manager, a queryset, or a list of rows.
        """
        child_model = getattr(getattr(self.child, "Meta", None), "model", None)
        if child_model:
            # A relation arrives as its manager. Resolve it the way the parent does, because a
            # manager reports no annotations and no result cache, so every check below would say
            # "not yet done" and annotate a prefetched relation into a fresh query per row.
            if hasattr(data, "all"):
                data = data.all()
            if hasattr(data, "annotate"):
                existing = getattr(getattr(data, "query", None), "annotations", {})
                # Annotating a queryset that has already run clones it and discards the prefetch
                # cache. A relation the project prefetched itself arrives that way, so leave it be;
                # its rows publish no revision.
                already_fetched = getattr(data, "_result_cache", None) is not None
                if not already_fetched:
                    if "formatted_name" not in existing:
                        data = annotate_formatted_name(data)
                    if REVISION_ANNOTATION not in existing:
                        data = annotate_object_revision(data)
        return data

    def to_representation(self, data):
        data = self.resolve_rows(data)
        if self.parent is not None or not isinstance(self.child, FlexFieldsWriteableNestedSerializerMixin):
            return super().to_representation(data)
        # The outermost list decides the expanded rows of every row at once, so the query count stays the same for
        # any number of rows.
        self.child._apply_request_fields()
        rows = list(data)
        with expanded_rows_for(self, self.child._link_rule_request(), rows, rendered=self.child):
            return super().to_representation(rows)


class WorkflowFieldsSerializerMixin:
    """
    Adds the workflow fields to a serializer whose model enables ``class Vueda.Workflow``.

    It sits just above ``ModelSerializer``, below flex-fields, so ``?f=`` and ``?omit=`` select the
    workflow fields the same way they select a model field. A workflow field the serializer declares
    itself replaces the default and does not have to be listed in ``Meta.fields``.
    """

    def get_field_names(self, declared_fields, info):
        if self._receives_workflow_fields(getattr(self.Meta, "model", None)):
            from vueda.workflow.serializers import WORKFLOW_SERIALIZER_FIELDS

            # A declared workflow field that Meta.fields leaves out is added by get_fields, so
            # ModelSerializer must not reject it as declared but not included.
            listed = getattr(self.Meta, "fields", None)
            listed = set(listed) if isinstance(listed, (list, tuple)) else set()
            declared_fields = {
                name: field
                for name, field in declared_fields.items()
                if name not in WORKFLOW_SERIALIZER_FIELDS or name in listed
            }
        return super().get_field_names(declared_fields, info)

    def get_fields(self):
        fields = super().get_fields()
        if self._receives_workflow_fields(getattr(self.Meta, "model", None)):
            from vueda.workflow.serializers import workflow_serializer_fields

            for field_name, field in workflow_serializer_fields().items():
                if field_name in fields:
                    continue
                declared = self._declared_fields.get(field_name)
                fields[field_name] = copy.deepcopy(declared) if declared is not None else field
        return fields

    def _receives_workflow_fields(self, model):
        """Whether this serializer's model enables ``class Vueda.Workflow`` and it has not opted out.

        Every serializer of a workflow model receives the workflow fields unless its ``Meta`` sets
        ``workflow_fields = False``. That opt-out is for a secondary serializer, such as a compact one
        nested in a different model's payload, since ``valid_transitions`` resolves permitted
        transitions for every row it renders.
        """
        meta = getattr(self, "Meta", None)
        return model is not None and getattr(meta, "workflow_fields", True) and workflow_enabled(model)


class VuedaSerializer(
    NoExtraFieldsSerializerMixin,
    VuedaExpandableFieldsSerializerMixin,
    FlexFieldsWriteableNestedSerializerMixin,
    FormattedNameSerializerMixin,
    WorkflowFieldsSerializerMixin,
    serializers.ModelSerializer,
):
    """
    Standard serializer base for all VUEDA models. Combines extra-field rejection,
    flex-fields expansion, writable nested relations, and an ``available_actions``
    field that exposes permitted actions for the current user.

    ``Meta.fields`` lists ``formatted_name``, and ``FormattedNameSerializerMixin`` builds the field
    from the model. A subclass keeps the name in its own ``Meta.fields`` and needs no
    ``formatted_name`` field declaration.
    """

    available_actions = AvailableActionsField()
    object_revision = ObjectRevisionField()

    # Relations built from the model take the search settings of VuedaRelatedFieldMixin, so
    # Meta.extra_kwargs can set search_fields and used_without_search on them.
    serializer_related_field = VuedaPrimaryKeyRelatedField
    serializer_related_to_field = VuedaSlugRelatedField

    def get_fields(self):
        fields = super().get_fields()
        model = getattr(getattr(self, "Meta", None), "model", None)
        if model is not None and not is_tracked(model):
            # An opted-out model publishes no revision, because it records nothing to revise.
            fields.pop("object_revision", None)
        return fields

    def get_field_model_info(self, fields):
        fields = super().get_field_model_info(fields)
        if self._receives_workflow_fields(getattr(getattr(self, "Meta", None), "model", None)):
            from vueda.workflow.serializers import workflow_field_model_info

            fields = workflow_field_model_info(fields)
        return fields

    def _reload_with_revision(self, instance):
        """Re-read a written row so its revision annotation is present.

        A create or update returns the instance the write produced, which carries no annotation.
        The nested writable path reuses one serializer class for parent and child, so the view's
        queryset may belong to a different model than the instance; fall back to the instance's own
        manager in that case.
        """
        if not is_tracked(type(instance)):
            return instance
        model = type(instance)
        view = self.context.get("view")
        view_queryset = view.get_queryset() if view is not None else None
        queryset = view_queryset if view_queryset is not None and view_queryset.model is model else None
        if queryset is None:
            queryset = annotate_object_revision(model._default_manager.all())
        reloaded = queryset.filter(pk=instance.pk).first()
        return reloaded if reloaded is not None else instance

    def create(self, validated_data):
        return self._reload_with_revision(super().create(validated_data))

    def update(self, instance, validated_data):
        instance = super().update(instance, validated_data)
        # The formatted_name annotation was read before the write, so it may name the old values.
        # Dropping it makes FormattedNameField follow the lookup expression on the updated instance,
        # unless the reload below annotates it again.
        if formatted_name_annotation_path(type(instance)) is not None:
            instance.__dict__.pop(FORMATTED_NAME, None)
        return self._reload_with_revision(instance)

    def get_warnings(self):
        """
        Return advisory warnings for the current create/update as a mapping of
        ``{field_name: [messages], "non_field_errors": [messages]}``. An empty mapping means no
        warnings.

        Override to surface non-blocking concerns the user should confirm before the write commits
        (for example, "this will deactivate the last administrator"). This is called by the viewset
        after validation succeeds, so ``self.validated_data`` is populated and ``self.instance`` holds
        the current (pre-save) instance on updates. It must not raise: blocking conditions belong in
        ``validate``/``VuedaValidationError`` (which return 400), whereas warnings gate the save behind
        an explicit client confirmation (see ``WarningConfirmationMixin``).
        """
        return {}

    def to_representation(self, instance):
        """
        Drops ``available_actions`` from ``self.fields`` before rendering when a client hasn't
        named it through ``?f=``, rather than computing it and discarding the result afterward.
        Unlike an ordinary field, ``available_actions`` is not part of the default response -- a
        client must ask for it explicitly -- and computing it runs a permission check per CRUD
        action and per extra action, so a response that will drop it anyway must not pay for it.
        """
        sparse_fields, _ = split_levels(self._flex_options_all["fields"])
        if "available_actions" not in sparse_fields:
            self.fields.pop("available_actions", None)
        return super().to_representation(instance)

    serializer_field_mapping: ClassVar[dict] = {
        **serializers.ModelSerializer.serializer_field_mapping,
        CompositePrimaryKey: CompositePrimaryKeyField,
        # Route file and image columns through VUEDA's serializer fields so they emit the
        # {"name": ..., "url": ...} representation the client widgets consume. ImageField is keyed
        # explicitly (not just inherited via FileField) so ClassLookupDict resolves it before FileField.
        ModelFileField: VuedaFileField,
        ModelImageField: VuedaImageField,
    }

    def build_standard_field(self, field_name, model_field):
        """
        Accept ``null`` for a file or image column that the model marks ``blank=True``.

        DRF only allows ``null`` for a ``null=True`` column, and Django file columns are rarely nullable,
        so an optional file had no value that means "no file". Accepting ``null`` lets a form send its empty
        value, and lets a client clear a stored file. Django saves the cleared file as an empty name.
        """
        field_class, field_kwargs = super().build_standard_field(field_name, model_field)
        if isinstance(model_field, ModelFileField) and model_field.blank:
            field_kwargs["allow_null"] = True
        return field_class, field_kwargs

    class Meta:
        expandable_fields = {}
        fields = ["formatted_name", "available_actions", "object_revision"]
        list_serializer_class = VuedaListSerializer


class VuedaLookupSerializer(VuedaSerializer):
    """``VuedaSerializer`` pre-configured for ``Lookup`` subclasses with ``id``, ``code``, and ``name`` fields."""

    class Meta(VuedaSerializer.Meta):
        fields = ["id", "code", "name", "formatted_name"] + VuedaSerializer.Meta.fields


class MakeReadonly(serializers.SerializerMetaclass):
    """
    Metaclass that hides ``create`` and ``update`` on any serializer class it is applied to.
    Used internally by ``VuedaReadonlySerializer`` and ``VuedaReadonlyListSerializer``.
    """

    # __new__ is taken from https://stackoverflow.com
    #   /questions/23181442/how-to-hide-remove-some-methods-in-inherited-class-in-python#answer-23182583
    def __new__(cls, cls_name, cls_bases, cls_dict):
        cls_dict.setdefault("__excluded__", ())
        out_cls = super().__new__(cls, cls_name, cls_bases, cls_dict)

        def __getattribute__(self, name):  # noqa N807
            if name in cls_dict["__excluded__"]:
                raise AttributeError(name)
            else:
                return super(out_cls, self).__getattribute__(name)

        out_cls.__getattribute__ = __getattribute__

        def __dir__(self):  # noqa N807
            return sorted((set(dir(out_cls)) | set(self.__dict__.keys())) - set(cls_dict["__excluded__"]))

        out_cls.__dir__ = __dir__

        return out_cls


class VuedaReadonlyListSerializer(VuedaListSerializer, metaclass=MakeReadonly):
    """List serializer that disables ``create`` and ``update``. Used as the list class for
    ``VuedaReadonlySerializer``."""

    __excluded__ = ("create", "update")

    def validate_empty_values(self, data):
        # An empty list, not None: ListSerializer.save() iterates validated_data before ever
        # reaching self.update/self.create, so None would raise TypeError instead of the
        # intended AttributeError from the hidden methods.
        return True, []


class VuedaReadonlySerializer(VuedaSerializer, metaclass=MakeReadonly):
    """
    Read-only variant of ``VuedaSerializer``. Disables ``create`` and ``update``,
    and marks all fields as read-only. Use for nested expansions that must not be
    written through the parent serializer.
    """

    __excluded__ = ("create", "update")

    class Meta(VuedaSerializer.Meta):
        list_serializer_class = VuedaReadonlyListSerializer

    # Dynamically add all field names to read_only_fields. 2
    # Tried a @property in class meta, but that doesn't work.
    def get_field_names(self, declared_fields, info):
        fields = super().get_field_names(declared_fields, info)

        if not hasattr(self.Meta, "read_only_fields"):
            self.Meta.read_only_fields = fields

        else:
            if not isinstance(self.Meta.read_only_fields, list):
                self.Meta.read_only_fields = list(self.Meta.read_only_fields)

            for field_name in fields:
                if field_name not in self.Meta.read_only_fields:
                    self.Meta.read_only_fields.append(field_name)

        return fields

    def validate_empty_values(self, data):
        # An empty dict, not None: Serializer.save() unpacks validated_data before ever
        # reaching self.update/self.create, so None would raise TypeError instead of the
        # intended AttributeError from the hidden methods.
        return True, {}


class EmailSettingsBaseSerializer(VuedaSerializer):
    """
    Serializer base for ``EmailTemplateBase`` subclasses. Uses ``TemplatedTextField``
    for subject and body, which can hold the ``$name`` tags that ``render_template()``
    replaces. Uses ``TemplateTagsDataField`` for ``preview_tag_data``, which gives the
    tag legend its descriptions and the template preview its sample values.
    """

    subject = TemplatedTextField()
    body = TemplatedTextField()
    preview_tag_data = TemplateTagsDataField(label="Legend")

    class Meta(VuedaSerializer.Meta):
        fields = [
            "id",
            "subject",
            "body",
            "from_email",
            "bcc_email",
            "preview_tag_data",
        ]


def _parse_model_targeted_field(field_name: str) -> tuple[str, str, str] | None:
    """Parse a model-targeted field specifier like ``_store__distributor__description``.

    Returns ``(app_label, model_name, field)`` for a well-formed specifier, or ``None``
    for regular field names or malformed specifiers.

    Syntax: leading ``_`` followed by ``app_label``, ``model_name``, and ``field_name``
    separated by ``__``.  Single underscores within any component are allowed (e.g.
    ``_my_app__my_model__first_name``); double underscores are not, which matches
    Django's own restriction on field names.
    """
    if not field_name.startswith("_") or field_name.startswith("__"):
        return None
    parts = field_name[1:].split("__")
    if len(parts) != 3 or not all(parts):  # noqa: PLR2004
        return None
    return parts[0], parts[1], parts[2]


class GenericForeignKeySerializer(flex_serializers.FlexFieldsSerializerMixin, serializers.Serializer):
    """Serializer for GenericForeignKey expand fields.

    Dynamically serializes the related object's concrete fields at to_representation
    time, since the related model is unknown until then. Supports flex field filtering
    (fields/omit) via rest_flex_fields2 options passed through expandable_fields.

    The instance is not available at get_fields() time — for nested serializers DRF
    passes the related value directly to to_representation(), never setting self.instance.
    All dynamic field logic therefore lives in to_representation().

    Always includes app_label, model, and formatted_name in the output regardless of
    field filtering.

    Model-targeted field specifiers (``_applabel__modelname__field``) may be used in
    the ``FIELDS_PARAM`` and ``OMIT_PARAM`` lists inside ``expandable_fields`` to apply
    filtering only when the related object is an instance of the named model.  Plain
    field names and wildcards apply to every related model type.  If no static filtering
    is needed, ``GenericForeignKeySerializer`` may be declared as a bare class without
    options.
    """

    def get_fields(self):
        # Fields are dynamic — resolved from the related instance in to_representation.
        return {}

    def renders_nothing(self, instance):
        """Return whether the model of ``instance`` has no registered serializer, so the expand is ``None``."""
        return get_serializer_for_model(type(instance)) is None

    def to_representation(self, instance):
        if instance is None:
            return None

        serializer_class = get_serializer_for_model(type(instance))
        if serializer_class is None:
            return None

        # Flex options are lost when serializers are created, so we need to get the raw expandable data and process it.
        _field_serializer, expand_options = unwrap_expandable_field(
            self.parent._expandable_fields.get(self.field_name, ())
        )
        serializer_settings = copy.deepcopy(expand_options)

        fields_param = settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]
        omit_param = settings.REST_FLEX_FIELDS2["OMIT_PARAM"]

        # Resolve model-targeted field specifiers for the concrete instance type first, so the static
        # declaration is in its final per-model form before we apply request-time selections on top.
        # Specifiers matching the current model are replaced with their bare field name;
        # specifiers targeting a different model are dropped.  Plain field names and
        # wildcards pass through unchanged.
        meta = instance._meta
        for param in (fields_param, omit_param):
            if param in serializer_settings:
                resolved = []
                for field in serializer_settings[param]:
                    parsed = _parse_model_targeted_field(field)
                    if parsed is None:
                        resolved.append(field)
                    elif parsed[0] == meta.app_label and parsed[1] == meta.model_name:
                        resolved.append(parsed[2])
                serializer_settings[param] = resolved

        # Apply request-time field/omit selections (stored by flex-fields on self._flex_options_all).
        # Runtime selections further restrict the static declaration — they cannot expand it:
        # - fields: narrow within the static list (see fields_within_expand_list)
        # - omit: union with static (both sets of exclusions apply)
        runtime_fields = self._flex_options_all["fields"]
        runtime_omit = self._flex_options_all["omit"]

        serializer_settings[fields_param] = list(
            fields_within_expand_list(serializer_settings.get(fields_param), runtime_fields)
        )

        # runtime_omits will always be at least 'available_actions' because of
        # 'VuedaExpandableFieldsSerializerMixin' > 'apply_flex_fields'.
        static_omit = serializer_settings.get(omit_param, [])
        extra = [f for f in runtime_omit if f not in static_omit]
        if extra:
            serializer_settings[omit_param] = static_omit + extra

        serializer_settings["context"] = self.context
        serializer_settings["instance"] = instance

        serializer = serializer_class(**serializer_settings)
        results = serializer.data

        # Always include GFK identity metadata regardless of field filtering.
        results["app_label"] = meta.app_label
        results["model"] = meta.model_name
        if "formatted_name" not in results or results["formatted_name"] is None:
            results["formatted_name"] = formatted_name_of(instance)

        return results
