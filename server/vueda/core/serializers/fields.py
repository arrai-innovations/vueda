"""DRF serializer fields tied to Vueda domain concepts.

Custom serializer fields for available actions, template tags, and
templated text. Unlike the generic field-type helpers in
vueda.core.fields.serializers, these are specific to Vueda's
serialization layer and have no standalone Django field counterpart.
"""

__all__ = (
    "AvailableActionsField",
    "CompositePrimaryKeyField",
    "FormattedNameField",
    "TemplateTagsDataField",
    "TemplatedTextField",
    "VuedaPrimaryKeyRelatedField",
    "VuedaRelatedFieldMixin",
    "VuedaSlugRelatedField",
    "relation_links_any_row",
    "relation_options_queryset",
    "relation_search_fields",
    "relation_used_without_search",
)

import functools
from collections.abc import Iterable
from collections.abc import Mapping

from django.core.exceptions import FieldDoesNotExist
from django.core.serializers.base import DeserializationError
from django.core.serializers.base import SerializationError
from django.db.models import Model
from django.db.models import QuerySet
from rest_framework import serializers
from rest_framework.fields import SkipField
from rest_framework.fields import empty
from rest_framework.relations import RelatedField

from vueda.core.formatted_name import FORMATTED_NAME
from vueda.core.formatted_name import annotate_formatted_name
from vueda.core.formatted_name import formatted_name_is_python_only
from vueda.core.formatted_name import formatted_name_of
from vueda.core.open_api import conditional_extend_schema_field_decorator
from vueda.core.permissions import check_action_permission
from vueda.core.utils import implemented_builtin_actions


@conditional_extend_schema_field_decorator({"type": "string", "nullable": True})
class FormattedNameField(serializers.ReadOnlyField):
    """
    Serves a model's ``formatted_name``, hidden and read only.

    A row that the database loaded carries ``formatted_name`` as its column or as the annotation that
    ``formatted_name_lookup_expression`` adds, and this field returns that value as it is. A row
    without either value falls back to ``formatted_name_of()``. That covers a ``get_formatted_name()``
    model, and an instance that a create, an update, or code built without the annotation. An error
    that a model's ``get_formatted_name()`` raises is not caught, so it reaches the caller.

    It stays a ``ReadOnlyField`` whose source is ``formatted_name``, so model info resolves the
    column or the lookup expression behind it.

    To serve a different value, declare the field with your own ``source``, such as
    ``FormattedNameField(source="data.formatted_name")``. A field with any other ``source`` reads
    that path the way a ``ReadOnlyField`` does, with no fallback.
    """

    def __init__(self, **kwargs):
        # Keep the field hidden when a caller passes other style keys, such as list_default.
        kwargs["style"] = {"hidden": True, **(kwargs.get("style") or {})}
        super().__init__(**kwargs)

    def bind(self, field_name, parent):
        # A field declared under another name, such as customer_label, still serves the formatted
        # name unless it names its own source. DRF would default the source to the field's name.
        if self.source is None and field_name != FORMATTED_NAME:
            self.source = FORMATTED_NAME
        super().bind(field_name, parent)

    def get_attribute(self, instance):
        # An unbound field has no source yet, which means the default one.
        if self.source not in (None, FORMATTED_NAME):
            return super().get_attribute(instance)

        # A mapping, such as validated_data or a values() row, is not a model instance. Read its
        # key the way a ReadOnlyField does, and leave the field out when the key is missing.
        if isinstance(instance, Mapping):
            if FORMATTED_NAME not in instance:
                raise SkipField
            return instance[FORMATTED_NAME]

        # A loaded value lives in the instance's own __dict__. The `formatted_name = None` that a
        # lookup-expression or method model declares lives on the class, and means "not loaded".
        loaded = getattr(instance, "__dict__", {})
        if FORMATTED_NAME in loaded:
            return loaded[FORMATTED_NAME]

        # Django refuses to read a column that is missing from __dict__, such as a generated column,
        # on an instance whose primary key is not set. DRF leaves a read-only field out when it cannot
        # read the value, so this does the same. Only the column read is skipped this way. An error
        # that the model's own formatted-name method raises reaches the caller.
        if _formatted_name_column_is_unreadable(instance):
            raise SkipField
        return formatted_name_of(instance)


def _formatted_name_column_is_unreadable(instance):
    meta = getattr(instance, "_meta", None)
    if meta is None:
        return False
    try:
        field = meta.get_field(FORMATTED_NAME)
    except FieldDoesNotExist:
        return False
    return field.concrete and not instance._is_pk_set()


class AvailableActionsField(serializers.ListField):
    def __init__(self):
        kwargs = {
            "child": serializers.CharField(read_only=True),
            "read_only": True,
            "required": False,
            "style": {"hidden": True},
            "source": "*",
        }
        super().__init__(**kwargs)

    def get_value(self, dictionary):
        """
        Read no submitted value, because the field is read-only.

        DRF calls this method with the request data, not an object. A write's validation calls it
        through ``Serializer.get_initial()``, even though the field is read-only. Returning
        ``empty`` keeps that validation from checking action permissions against the request body.
        """
        return empty

    def get_attribute(self, instance):
        """
        Return the actions that the requester may take on ``instance``.

        DRF calls this method with the object that a response renders. When the serializer renders
        its ``validated_data`` dict instead of a saved object, there is no object to check. The field
        is then left out of the response.
        """
        if instance is not None and not isinstance(instance, Model):
            raise SkipField()
        return self._available_actions(instance)

    def _available_actions(self, instance):
        request = self.context["request"]

        viewset = self.context["view"]

        available_actions = []
        if hasattr(viewset, "get_permissions"):
            if instance is None:
                instances = self.parent.instance
                if instances is None:
                    instances = self.root.instance
                if not isinstance(instances, Iterable):
                    instances = (instances,)
            else:
                instances = (instance,)

            for action in implemented_builtin_actions(viewset):
                # Create doesn't make sense on an instance
                if action == "create" and instance:
                    continue

                allowed = False
                for instance in instances:
                    if check_action_permission(viewset, request, instance, action):
                        allowed = True
                        break
                if allowed:
                    available_actions.append(action)

        if hasattr(viewset, "get_allowed_extra_actions"):
            available_actions.extend(sorted(viewset.get_allowed_extra_actions(request, instance=instance)))

        return available_actions

    def to_internal_value(self, data):
        raise NotImplementedError()

    def to_representation(self, data):
        return data

    def run_child_validation(self, data):
        return data


class TemplateTagsDataField(serializers.JSONField):
    """
    This field is for clients to know what component to use.
    """


class TemplatedTextField(serializers.JSONField):
    """
    This field is for client widget mapping purpose.
    """


class CompositePrimaryKeyField(serializers.CharField):
    """
    CompositePrimaryKey returns the pk as a json list:
    '["1", "1"]'

    Internally it needs to convert it back to a list or tuple queries won't work:
        TupleExact
        TupleGreaterThan
        TupleGreaterThanOrEqual
        TupleLessThan
        TupleLessThanOrEqual
        TupleIn
        TupleIsNull
    """

    def to_representation(self, value):
        # value_to_string requires a class with a pk attribute.
        class PK:
            def __init__(self, pk):
                self.pk = pk

        obj = PK(value)

        # Get the CompositePrimaryKey field off the model, so we can call value_to_string.
        composite_primary_key = self.parent.Meta.model._meta.pk
        try:
            return composite_primary_key.value_to_string(obj)
        except Exception as e:
            raise SerializationError(f"{e}: ({self.parent.Meta.model}:pk={composite_primary_key}) pk was '{value}'")

    def to_internal_value(self, data):
        # Get the CompositePrimaryKey field off the model, so we can call to_python.
        composite_primary_key = self.parent.Meta.model._meta.pk
        try:
            return composite_primary_key.to_python(data)
        except Exception as e:
            raise DeserializationError.WithData(e, self.parent.Meta.model, composite_primary_key, data)


def _with_link_rule(get_queryset):
    """
    Return a ``get_queryset`` method that narrows the rows of ``get_queryset`` to the rows that the user may link.

    A ``get_queryset`` that calls ``super().get_queryset()`` reaches another wrapped method. Only the outermost
    call narrows the rows, so the rule runs once for each call that DRF makes.
    """

    @functools.wraps(get_queryset)
    def get_linkable_queryset(self):
        if self.__dict__.get("_building_queryset"):
            return get_queryset(self)
        self._building_queryset = True
        try:
            rows = get_queryset(self)
        finally:
            del self._building_queryset
        if relation_links_any_row(self):
            return rows
        return self._linkable_rows(rows)

    get_linkable_queryset.applies_link_rule = True
    return get_linkable_queryset


class VuedaRelatedFieldMixin:
    """
    Adds the search settings of a relation field's options on the field choices endpoint, and the rule
    for the related rows that a write may link through the field.

    ``search_fields`` lists the columns of the related model that a search term matches, written as
    a viewset's ``search_fields`` are, with the same ``^``, ``=``, ``#``, ``~``, and ``V:`` prefixes.
    The search runs against the field's queryset, so an entry can name a column that the queryset
    annotates. The ``vueda_info.E021`` system check reports an entry that the field's queryset cannot
    resolve. When ``search_fields`` is ``None``, a search matches the related row's
    ``formatted_name``. A string ``search_fields`` raises ``TypeError``. An empty ``search_fields``
    raises ``ValueError``, because ``used_without_search`` is the one setting for a field without
    search.

    ``used_without_search=True`` declares that the field's options need no search. Only the value
    ``True`` counts. The field then reports in model info that it is not searchable, and the
    ``vueda_info.W003`` system check leaves it out.

    Pass both settings as keyword arguments when declaring the field, or through ``Meta.extra_kwargs``
    for a field that ``VuedaSerializer`` builds from the model. With ``many=True``, DRF passes them to
    the field's ``child_relation``.

    ``get_queryset()`` returns only the rows that the requesting user may link. A write accepts only
    those rows, and the field choices endpoint offers only those rows. The permission model page
    describes the rule. The rule applies when the field belongs to a ``VuedaSerializer`` whose context
    holds a request with a user. Without one, ``get_queryset()`` returns the field's whole queryset.

    A subclass can override ``get_queryset()`` to choose the field's rows, with or without calling
    ``super().get_queryset()``. The mixin narrows the rows that the override returns by the same rule.
    The rule also applies when the mixin is not the first base class.

    ``links_any_row=True`` declares that a write may link any row of the field's queryset, including a row
    that the user may not list. Only the value ``True`` counts. Use it for a field whose rows a user links
    without seeing them, such as a referral code on a public sign-up form. ``get_queryset()`` then returns
    the field's whole queryset. A pk-only nested entry that resolves through the field accepts the same
    rows. The field choices endpoint still offers only the rows that the user may list, so a form for the
    field offers fewer rows than a write accepts. Through the field, a user can tell which keys exist, and a
    request that expands the relation returns the linked row's fields. Related Rows That a Write Links, on the
    permission model page, describes both effects and how to keep the relation's expand off the parent's
    viewset. Pass it as a keyword argument when declaring the field, or through ``Meta.extra_kwargs`` for a
    field that ``VuedaSerializer`` builds from the model. With ``many=True``, DRF passes it to the field's
    ``child_relation``.
    """

    search_fields = None
    used_without_search = False
    links_any_row = False

    def __init__(self, *args, **kwargs):
        self.search_fields = kwargs.pop("search_fields", self.search_fields)
        self.used_without_search = kwargs.pop("used_without_search", self.used_without_search)
        self.links_any_row = kwargs.pop("links_any_row", self.links_any_row)
        if isinstance(self.search_fields, str):
            raise TypeError(
                f"search_fields must be a list of field paths, such as [{self.search_fields!r}], not a string."
            )
        if self.search_fields is not None and len(self.search_fields) == 0:
            raise ValueError(
                "search_fields is empty, so a search matches nothing. "
                "Pass used_without_search=True for a field whose options need no search."
            )
        super().__init__(*args, **kwargs)

    def __init_subclass__(cls, **kwargs):
        # A subclass's own get_queryset(), or DRF's when the mixin is not the first base class, would replace the
        # mixin's method and drop the rule, so the method that the subclass resolves is wrapped with it.
        super().__init_subclass__(**kwargs)
        if not getattr(cls.get_queryset, "applies_link_rule", False):
            cls.get_queryset = _with_link_rule(cls.get_queryset)

    @_with_link_rule
    def get_queryset(self):
        """
        Return the rows of the field's queryset that the requesting user may link.

        A field declared with ``many=True`` is the ``child_relation`` of a ``ManyRelatedField``. The
        serializer of that ``ManyRelatedField`` then decides the rows.
        """
        return super().get_queryset()

    def _linkable_rows(self, rows):
        """Return the rows of ``rows`` that the serializer that holds this field may link through it."""
        bound = self.parent if isinstance(getattr(self, "parent", None), serializers.ManyRelatedField) else self
        linkable = getattr(getattr(bound, "parent", None), "_linkable", None)
        if rows is None or linkable is None:
            return rows
        return linkable(rows, bound.source)


class VuedaPrimaryKeyRelatedField(VuedaRelatedFieldMixin, serializers.PrimaryKeyRelatedField):
    """
    A ``PrimaryKeyRelatedField`` with the search settings of ``VuedaRelatedFieldMixin``.

    ``VuedaSerializer`` builds its primary key relations from the model with this class.
    """


class VuedaSlugRelatedField(VuedaRelatedFieldMixin, serializers.SlugRelatedField):
    """
    A ``SlugRelatedField`` with the search settings of ``VuedaRelatedFieldMixin``.

    ``VuedaSerializer`` builds a foreign key that sets ``to_field`` with this class.
    """


def relation_links_any_row(relation: RelatedField) -> bool:
    """
    Report whether a relation field declares ``links_any_row=True``.

    Args:
        relation: A DRF relation field. For a to-many field, pass its ``child_relation``.
    """
    return getattr(relation, "links_any_row", False) is True


def relation_used_without_search(relation: RelatedField) -> bool:
    """
    Report whether a relation field declares ``used_without_search=True``.

    Args:
        relation: A DRF relation field. For a to-many field, pass its ``child_relation``.
    """
    return getattr(relation, "used_without_search", False) is True


def relation_options_queryset(relation: RelatedField) -> QuerySet | None:
    """
    Return the rows that a relation field offers, with their ``formatted_name``.

    The rows come from the field's ``get_queryset()``, so they keep every filter and annotation that
    the field's queryset adds. ``annotate_formatted_name`` then adds ``formatted_name`` when the related
    model has a database path for it. The field choices endpoint lists and searches these rows.

    The result is ``None`` when ``get_queryset()`` returns ``None``. Such a field offers no rows.

    A field that declares ``links_any_row=True`` returns its whole queryset from ``get_queryset()``. Its
    options are still only the rows that the requesting user may list, because the setting changes what a
    write accepts, not which rows a user may see.

    Args:
        relation: A DRF relation field. For a to-many field, pass its ``child_relation``.
    """
    queryset = relation.get_queryset()
    if queryset is None:
        return None
    if relation_links_any_row(relation):
        queryset = relation._linkable_rows(queryset)
    return annotate_formatted_name(queryset)


def relation_search_fields(relation: RelatedField, related_model: type[Model]) -> list[str] | None:
    """
    Return the ``search_fields`` that a search of a relation field's options uses.

    The first rule that applies decides the result:

    1. A field that declares ``used_without_search=True`` has no search, so the result is ``None``.
    2. A field that declares ``search_fields`` uses them.
    3. A related model whose ``formatted_name`` the database can read is searched by
       ``formatted_name``.
    4. A related model whose ``formatted_name`` comes from ``get_formatted_name()`` gives the
       database nothing to match, so the result is ``None``.

    A field is searchable when the result is a non-empty list.

    Args:
        relation: A DRF relation field. For a to-many field, pass its ``child_relation``.
        related_model: The model of the field's queryset.
    """
    if relation_used_without_search(relation):
        return None
    search_fields = getattr(relation, "search_fields", None)
    if search_fields is not None:
        return list(search_fields)
    if formatted_name_is_python_only(related_model):
        return None
    return [FORMATTED_NAME]
