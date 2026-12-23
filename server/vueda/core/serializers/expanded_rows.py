"""The read rule for the related rows that an expand returns."""

__all__ = (
    "ExpandedRows",
    "expanded_rows_for",
)

from collections.abc import Iterable
from contextlib import contextmanager

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import CompositePrimaryKey
from django.db.models import Manager
from django.db.models import Model
from django.db.models import QuerySet
from rest_framework.fields import SkipField
from rest_framework.relations import PrimaryKeyRelatedField
from rest_framework.relations import SlugRelatedField
from rest_framework.serializers import BaseSerializer
from rest_framework.serializers import ListSerializer

from vueda.core.permissions import linkable_rows
from vueda.core.permissions import may_list_related_model
from vueda.core.utils import serialized_pk


# The attribute that holds the rule on the root serializer while it renders.
_RULE_ATTRIBUTE = "_expanded_rows"


class ExpandedRows:
    """
    Decides which related rows an expand returns to the requesting user, for one rendered response.

    The user receives a related row's fields only when they may list that row. Those rows are the rows of the related
    model's default manager that ``linkable_rows`` keeps, which is the rule for the rows that a write links. A to-one
    and a to-many expand therefore return the same rows.

    ``prime`` decides the rows of a whole page with one query for each related model at each level of the expand, so
    the query count does not grow with the number of rows.

    Args:
        request: The request whose user receives the response.
    """

    def __init__(self, request):
        self.request = request
        # {model: {pk: whether the user may list the row}}
        self._decisions = {}

    def _decide(self, rows: Iterable[Model]) -> None:
        """Decide each row of ``rows`` that has no decision yet, with one query for each model."""
        undecided = {}
        for row in rows:
            model = type(row)
            if row._state.adding or row.pk in self._decisions.get(model, {}):
                continue
            if model not in undecided:
                undecided[model] = set()
            undecided[model].add(row.pk)
        for model, pks in undecided.items():
            # A lookup on a composite primary key accepts a tuple or a list, not a set.
            listed = linkable_rows(model._default_manager.filter(pk__in=tuple(pks)), self.request)
            listed_pks = set(listed.order_by().values_list("pk", flat=True))
            self._record(model, {pk: pk in listed_pks for pk in pks})

    def _record(self, model, decisions):
        if model not in self._decisions:
            self._decisions[model] = {}
        self._decisions[model].update(decisions)

    def allows(self, row: Model) -> bool:
        """
        Return whether the user may list ``row``.

        An unsaved row, such as a default that a property builds, has no row in the database to look up. The user may
        see it when they may list its model.
        """
        if row._state.adding:
            return may_list_related_model(type(row), self.request)
        self._decide([row])
        return self._decisions[type(row)][row.pk]

    def visible(self, rows: Iterable) -> list:
        """
        Return the rows of a to-many relation that the user may list, in their order.

        A queryset that has not run is narrowed in the database. Rows that are loaded already, such as those of a
        prefetch, are narrowed in memory, so the prefetch is not read again. A value that is not a model instance has
        no rule to apply, and stays.
        """
        if isinstance(rows, Manager):
            rows = rows.all()
        if _can_narrow(rows):
            rows = list(linkable_rows(rows, self.request))
            for row in rows:
                # A `values()` queryset yields dicts, which hold no primary key to record.
                if isinstance(row, Model):
                    self._record(type(row), {row.pk: True})
            return rows
        rows = list(rows)
        self._decide(row for row in rows if isinstance(row, Model))
        return [row for row in rows if not isinstance(row, Model) or self.allows(row)]

    def prime(self, serializer: BaseSerializer, instances: Iterable) -> None:
        """
        Decide the rows that every expand under ``serializer`` reads from ``instances``.

        A to-many relation that is not loaded yet is left alone, because reading it here would add a query. Its rows
        are decided when it is rendered. An expand whose ``source`` is not a relation is left alone too, because its
        value may be costly to compute twice.
        """
        instances = [instance for instance in instances if isinstance(instance, Model)]
        if not instances:
            return
        for field in expanded_serializers(serializer):
            related = {}
            for instance in instances:
                for row in _loaded_rows(field, instance):
                    related[type(row), row.pk] = row
            if not related:
                continue
            self._decide(related.values())
            child = field.child if isinstance(field, ListSerializer) else field
            self.prime(child, [row for row in related.values() if self.allows(row)])


def expanded_serializers(serializer: BaseSerializer) -> list[BaseSerializer]:
    """
    Return the fields of ``serializer`` that a request or an ``expand`` argument expanded into a nested serializer.

    A nested serializer that the class declares is not an expand. An expand whose ``source`` is ``"*"`` renders the
    row itself, so it has no related row to check.
    """
    # Building `fields` is what fills `expanded_fields`, so `fields` comes first. A plain `BaseSerializer` has none.
    declared = getattr(serializer, "fields", {})
    names = dict.fromkeys(getattr(serializer, "expanded_fields", ()))
    fields = (declared.get(name) for name in names)
    return [
        field for field in fields if isinstance(field, BaseSerializer) and field.source != "*" and not field.write_only
    ]


def _can_narrow(rows):
    """Return whether ``rows`` is a queryset that has not run and that accepts another filter."""
    return (
        isinstance(rows, QuerySet)
        and rows._result_cache is None
        and not rows.query.is_sliced
        and not rows.query.combinator
    )


def _loaded_rows(field, instance):
    """Return the related rows of ``instance`` that the expand ``field`` renders, when reading them is cheap."""
    # vueda.core.viewsets imports the serializers.
    from vueda.core.viewsets import _relation_field
    from vueda.core.viewsets import resolve_relation_path

    source = field.source
    # A generic foreign key has no fixed related model, so it is a relation that does not resolve as a path.
    is_relation = resolve_relation_path(type(instance), source) is not None or (
        "." not in source and _relation_field(type(instance), source) is not None
    )
    if not is_relation:
        return []
    try:
        value = field.get_attribute(instance)
    except (AttributeError, KeyError, ObjectDoesNotExist, SkipField):
        # The parent handles the same exception when it renders the field.
        return []
    if isinstance(value, Model):
        return [value]
    if isinstance(value, Manager):
        value = value.all()
    if isinstance(value, QuerySet) and value._result_cache is not None:
        return list(value)
    return []


class _ExpandedField:
    """
    Stands in for an expanded field while its parent renders, and returns only the rows that the user may list.

    A to-one relation to another row returns the value that the relation's plain field holds, which a write accepts
    back. That is the row's primary key, as the field's ``pk_field`` writes it, or the slug of a plain
    ``SlugRelatedField``. ``VuedaSerializer`` builds such a field for a foreign key that sets ``to_field``. The primary
    key itself comes back when the relation has no plain field that a response shows, or when the slug is empty. An
    empty value would read as a relation that links no row.
    """

    def __init__(self, field, rule, plain_field=None):
        self._field = field
        self._rule = rule
        self._plain_field = plain_field
        self.field_name = field.field_name

    def get_attribute(self, instance):
        return self._field.get_attribute(instance)

    def to_representation(self, value):
        if isinstance(self._field, ListSerializer):
            return self._field.to_representation(self._visible_rows(value))
        if not isinstance(value, Model) or self._renders_nothing(value) or self._rule.allows(value):
            return self._field.to_representation(value)
        if isinstance(self._plain_field, (PrimaryKeyRelatedField, SlugRelatedField)):
            plain_value = self._plain_field.to_representation(value)
            if plain_value not in (None, ""):
                return plain_value
        if isinstance(value._meta.pk, CompositePrimaryKey):
            return serialized_pk(value)
        return value.pk

    def _renders_lists(self):
        """Return whether the list serializer renders a plain list of rows, as DRF's and VUEDA's own ones do."""
        if type(self._field).to_representation is ListSerializer.to_representation:
            return True
        return getattr(self._field, "renders_lists", False)

    def _renders_nothing(self, value):
        """Return whether a generic foreign key has no serializer for ``value``, so it renders ``None`` for any user."""
        return getattr(self._field, "renders_nothing", None) is not None and self._field.renders_nothing(value)

    def _visible_rows(self, value):
        """Return the to-many ``value`` with the rows that the user may list, for the field to render."""
        resolve_rows = getattr(self._field, "resolve_rows", None)
        if resolve_rows is not None:
            value = resolve_rows(value)
        elif isinstance(value, Manager):
            value = value.all()
        if isinstance(value, QuerySet) and not self._renders_lists():
            # A project's own list serializer may filter or order the queryset that it receives, so it gets one.
            if _can_narrow(value):
                return linkable_rows(value, self._rule.request)
            visible = self._rule.visible(value)
            if len(visible) == len(value):
                return value
            if value.query.is_sliced or value.query.combinator:
                # Such a queryset accepts no filter, so the list serializer gets the rows themselves.
                return visible
            return linkable_rows(value, self._rule.request)
        rows = self._rule.visible(value)
        self._rule.prime(self._field.child, rows)
        return rows


def readable_fields(serializer: BaseSerializer, fields: Iterable) -> Iterable:
    """
    Return ``fields`` with each expanded one replaced by a stand-in that applies the rule.

    The fields come back unchanged outside a response that the rule applies to.
    """
    rule = serializer.root.__dict__.get(_RULE_ATTRIBUTE)
    if rule is None:
        return fields
    expanded = {field.field_name for field in expanded_serializers(serializer)}
    return (
        _ExpandedField(field, rule, _plain_field(serializer, field)) if field.field_name in expanded else field
        for field in fields
    )


def _plain_field(serializer, field):
    """
    Return the field that the expand ``field`` replaced, when a response without the expand shows it.

    The result is ``None`` for a ``write_only`` field, whose value no response shows, and for a field with another
    source.
    """
    plain = getattr(serializer, "_unexpanded_fields", {}).get(field.field_name)
    # A field that is not bound yet has no source, and reads the attribute of its own name.
    if plain is None or plain.write_only or (plain.source or field.field_name) != field.source:
        return None
    return plain


@contextmanager
def expanded_rows_for(serializer: BaseSerializer, request, instances: Iterable, rendered: BaseSerializer | None = None):
    """
    Apply the rule to everything that the root of ``serializer`` renders inside the block.

    The outermost block creates the rule and decides the rows of ``instances``. A block inside it shares the rule.
    The rule ends with the outermost block, so a later response decides its rows again. Under a list serializer other
    than ``VuedaListSerializer``, the rule lasts as long as that serializer. Without a ``request``, no rule applies.

    Args:
        serializer: The serializer that renders. Its root holds the rule.
        request: The request whose user receives the response, or ``None``.
        instances: The rows that the outermost block renders.
        rendered: The serializer that renders each row of ``instances``. The default is ``serializer``.
    """
    root = serializer.root
    if request is None or _RULE_ATTRIBUTE in root.__dict__:
        yield
        return
    rule = ExpandedRows(request)
    root.__dict__[_RULE_ATTRIBUTE] = rule
    if rendered is None and isinstance(root, ListSerializer):
        # A list serializer other than VuedaListSerializer renders each row through this block, and only the row
        # tells it which rows come next. Keep the rule for the rest of them, and decide the whole page now. The list
        # renders once, because DRF keeps its data.
        # The page holds the rows of the list's own child. A serializer deeper in the tree renders other rows.
        page = _page_of(root) if serializer is root.child else []
        rule.prime(serializer, page or instances)
        yield
        return
    try:
        rule.prime(rendered or serializer, instances)
        yield
    finally:
        del root.__dict__[_RULE_ATTRIBUTE]


def _page_of(list_serializer):
    """Return the rows that ``list_serializer`` renders, or an empty list when reading them would run a query."""
    rows = list_serializer.instance
    if isinstance(rows, QuerySet):
        return list(rows) if rows._result_cache is not None else []
    return rows if isinstance(rows, list) else []
