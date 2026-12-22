"""System checks for the model, serializer, and viewset configuration that model info metadata reads."""

import re
import warnings
from collections.abc import Iterable

from django.contrib.admin.utils import NotRelationField
from django.contrib.admin.utils import get_fields_from_path
from django.core.checks import Error
from django.core.checks import Warning as CheckWarning
from django.core.exceptions import FieldDoesNotExist
from django.core.exceptions import FieldError
from django.db import DEFAULT_DB_ALIAS
from django.db.models import CharField
from django.db.models import F
from django.db.models import GeneratedField
from django.db.models import QuerySet
from django.db.models.constants import LOOKUP_SEP
from django.db.models.expressions import OrderBy
from django.db.models.manager import BaseManager
from django.db.models.sql.query import Query
from rest_flex_fields2.config import WILDCARD_VALUES
from rest_framework.filters import OrderingFilter
from rest_framework.relations import ManyRelatedField
from rest_framework.relations import RelatedField

from vueda.core.formatted_name import FORMATTED_NAME
from vueda.core.formatted_name import FORMATTED_NAME_LOOKUP_EXPRESSION
from vueda.core.formatted_name import FORMATTED_NAME_SELECT_RELATED
from vueda.core.formatted_name import formatted_name_is_python_only
from vueda.core.formatted_name import path_multiplies_rows
from vueda.core.formatted_name import resolve_formatted_name_transform_path
from vueda.core.ordering import NULLS_PLACEMENTS
from vueda.core.ordering import PK_ALIAS
from vueda.core.ordering import expand_ordering_pk
from vueda.core.ordering import ordering_field_key
from vueda.core.ordering import ordering_fields_entry_name
from vueda.core.ordering import ordering_path_field
from vueda.core.ordering import ordering_term_field_names
from vueda.core.ordering import ordering_term_is_ascending
from vueda.core.ordering import queryset_explicit_ordering
from vueda.core.ordering import rewrite_ordering_term_field_names
from vueda.core.paths import PUBLIC_PATH_SEP
from vueda.core.paths import annotation_path_field
from vueda.core.paths import annotation_path_output_field
from vueda.core.paths import has_public_ordering_name
from vueda.core.paths import path_annotation_name
from vueda.core.paths import public_ordering_path_to_orm
from vueda.core.paths import query_path_field
from vueda.core.paths import query_path_multiplies_rows
from vueda.core.paths import queryset_path_field
from vueda.core.serializers.fields import FormattedNameField
from vueda.core.serializers.fields import relation_options_queryset
from vueda.core.serializers.fields import relation_search_fields
from vueda.core.serializers.fields import relation_used_without_search
from vueda.core.utils import unwrap_expandable_field


# The column types `Sum` means something for. Numeric columns, plus `DurationField` -- an interval,
# which adds up the same way. Everything else (a `CharField`, a `BooleanField`, a `DateField`, a
# relation) either raises in the database or produces a number that stands for nothing.
SUMMABLE_INTERNAL_TYPES = frozenset(
    {
        "AutoField",
        "BigAutoField",
        "BigIntegerField",
        "DecimalField",
        "DurationField",
        "FloatField",
        "IntegerField",
        "PositiveBigIntegerField",
        "PositiveIntegerField",
        "PositiveSmallIntegerField",
        "SmallAutoField",
        "SmallIntegerField",
    }
)

# What VUEDA needs of a `column_totals` key beyond what Django needs of a column alias, and only
# that. Django's half of the question is asked of Django itself, in `_django_alias_problem` below.
#
# The key is three things at once: a value a client sends in the column totals query parameter, the
# alias VUEDA hands `queryset.aggregate()`, and the name of the column the total renders under. Only
# the first of those asks for anything Django does not, and what it asks is that the name survive
# `get_requested_column_totals` reading it back: that parser splits each value on commas (the
# convention `?e=` and `?f=` already use), strips what it gets, and drops what is left empty. So a
# name carrying a comma arrives as fragments that match nothing, and an empty name never arrives at
# all -- both are declared totals no client could ever ask for. Django already refuses whitespace,
# so the strip needs nothing here. The wildcard spellings are reserved as exact values, which is all
# the parser compares them as: `*a`, `**` and `load~all` are names like any other.
#
# Nothing about the rest of the round trip constrains the spelling. The name comes back as a key of
# the JSON `columnTotals` object and is read as `columnTotals[name]`, and a name that could not be a
# JavaScript variable is still a perfectly good object key.
COLUMN_TOTAL_SEPARATOR_PATTERN = re.compile(r",")


def _is_property_on_model(model, attr_name):
    """Return True if attr_name is defined as a @property anywhere in the model's MRO."""
    for klass in model.__mro__:
        if attr_name in klass.__dict__:
            return isinstance(klass.__dict__[attr_name], property)
    return False


def _validate_lookup_expression_path(model, lookup_expression):
    """
    Report a ``formatted_name_lookup_expression`` that reaches through a multi-valued relation.

    The expression names the database path VUEDA annotates as ``formatted_name`` — on every queryset
    the model builds, through ``FormattedNameManager``, and on the ones a viewset builds, through
    ``VuedaViewSet.get_queryset``. Annotating across a reverse foreign key, a many-to-many, or a
    ``GenericRelation`` joins a row per related object, so the model would silently return more rows
    than its table holds, everywhere, with no error to trace it back to the declaration. A
    single-valued relation is fine at any depth, nullable or not.

    A path that doesn't resolve at all is left alone here. It fails loudly the first time a queryset
    is built, and it isn't what this check is for.
    """
    try:
        fields = get_fields_from_path(model, lookup_expression)
    except (FieldDoesNotExist, NotRelationField):
        return []

    if not path_multiplies_rows(fields):
        return []

    return [
        Error(
            f"{model.__name__}.formatted_name_lookup_expression is '{lookup_expression}', which "
            "reaches through a relation that can match more than one row.",
            hint=(
                "VUEDA annotates this path as `formatted_name` on every queryset of the model, so "
                "joining a reverse foreign key, a many-to-many, or a GenericRelation would return a "
                "row per related object rather than a row per object. Point it at a column on this "
                "model, or at one reached through single-valued relations (a forward foreign key or "
                "a one-to-one, nullable or not)."
            ),
            obj=model,
            id="vueda_info.E008",
        )
    ]


def _validate_select_related_pairing(model):
    """
    Report a model that declares both ``formatted_name_lookup_expression`` and
    ``formatted_name_select_related``.

    ``formatted_name_select_related`` only takes effect alongside ``get_formatted_name()``. A
    lookup expression already reads ``formatted_name`` through the database annotation, so
    ``annotate_formatted_name`` skips the joins, which would load related rows that nothing reads.
    Declaring both suggests the model meant to use one and left the other behind.
    """
    lookup_expression = getattr(model, FORMATTED_NAME_LOOKUP_EXPRESSION, None)
    select_related = getattr(model, FORMATTED_NAME_SELECT_RELATED, None)
    if not lookup_expression or not select_related:
        return []

    return [
        Error(
            f"{model.__name__} defines both formatted_name_lookup_expression and formatted_name_select_related.",
            hint=(
                "formatted_name_select_related only takes effect alongside a get_formatted_name() method. "
                "formatted_name_lookup_expression already reads the name through a database annotation, "
                "so VUEDA skips the joins, which would load related rows that nothing reads. "
                "Remove whichever one the model doesn't use."
            ),
            obj=model,
            id="vueda_info.E011",
        )
    ]


def _validate_model_formatted_name(model):
    from vueda.core.models import FormattedNameBaseModel

    errors = []
    # Only validate models that inherit FormattedNameBaseModel.
    if not issubclass(model, FormattedNameBaseModel):
        return errors

    # Only check models that explicitly override formatted_name with None, signalling
    # the developer opted out of the default GeneratedField and must provide an alternative.
    if "formatted_name" not in model.__dict__ or model.__dict__["formatted_name"] is not None:
        return errors

    has_lookup = getattr(model, "formatted_name_lookup_expression", None)
    # callable() returns False for @property, so check that separately for a targeted error.
    has_method = callable(getattr(model, "get_formatted_name", None))
    has_property = _is_property_on_model(model, "get_formatted_name")

    if has_property:
        errors.append(
            Error(
                f"{model.__name__}.get_formatted_name is decorated with @property.",
                hint="Remove the @property decorator; get_formatted_name() must be a plain method.",
                obj=model,
                id="vueda_info.E003",
            )
        )
    elif has_lookup is not None and not isinstance(has_lookup, str):
        errors.append(
            Error(
                f"{model.__name__} defines formatted_name_lookup_expression as something other than a string.",
                hint=("formatted_name_lookup_expression is used by DB field lookups, so it must be a string."),
                obj=model,
                id="vueda_info.E004",
            )
        )
    elif has_lookup and has_method:
        errors.append(
            Error(
                f"{model.__name__} defines both formatted_name_lookup_expression and get_formatted_name().",
                hint=(
                    "Use formatted_name_lookup_expression for DB field lookups, "
                    "or get_formatted_name() for computed values — not both."
                ),
                obj=model,
                id="vueda_info.E002",
            )
        )
    elif not has_lookup and not has_method:
        errors.append(
            Error(
                f"{model.__name__} sets formatted_name = None but provides no alternative.",
                hint=(
                    "Set formatted_name_lookup_expression to a DB field name, "
                    "or define get_formatted_name() on the model."
                ),
                obj=model,
                id="vueda_info.E001",
            )
        )

    # What the expression points at, once it is known to be a usable string. Reported alongside
    # whatever the chain above found rather than instead of it: a model can declare both a
    # get_formatted_name() (E002) and an expression that multiplies rows, and each is fixed on its
    # own. A falsey value never reaches here — the chain above reads it as "not configured".
    if has_lookup and isinstance(has_lookup, str):
        errors.extend(_validate_lookup_expression_path(model, has_lookup))

    errors.extend(_validate_select_related_pairing(model))

    return errors


# Why vueda_info.E016 holds formatted_name to a CharField, shared by its model and serializer hints.
FORMATTED_NAME_TYPE_REASON = (
    "formatted_name must be a one-line string, because the client shows it as a label and "
    "VUEDA filters and orders it as text."
)

FORMATTED_NAME_TYPE_HINT = (
    f"{FORMATTED_NAME_TYPE_REASON} Point formatted_name_lookup_expression at a "
    "CharField, or give the formatted_name GeneratedField an output_field=CharField() and "
    'an expression that produces one, such as Cast(F("number"), output_field=CharField()).'
)


def _non_char_value_field(field):
    """
    The field whose values ``field`` stores, when that field is not a ``CharField``.

    A ``GeneratedField`` stores values of its ``output_field``, so its output field is judged. Both
    halves of ``vueda_info.E016`` apply this one rule. Returns ``None`` when there is nothing to
    report: no field, or a ``CharField``.
    """
    if isinstance(field, GeneratedField):
        field = field.output_field
    if field is None or isinstance(field, CharField):
        return None
    return field


def _formatted_name_value_field(model):
    """
    The model field whose values a model's ``formatted_name`` takes, and how the model names it.

    Returns a ``(field, source)`` pair. The field is the ``formatted_name`` column, or the field that
    ``formatted_name_lookup_expression`` ends at. A ``GeneratedField`` is returned as it is, and
    ``_non_char_value_field`` judges its ``output_field``. The pair is ``(None, None)`` for a
    ``get_formatted_name()`` model, whose values only the method knows. It is also ``(None, None)``
    for a lookup expression that resolves to nothing, which ``vueda_info.W001`` reports.
    """
    from vueda.info.field_resolution import resolve_lookup_expression

    try:
        field = model._meta.get_field(FORMATTED_NAME)
    except FieldDoesNotExist:
        lookup_expression = getattr(model, FORMATTED_NAME_LOOKUP_EXPRESSION, None)
        if not isinstance(lookup_expression, str) or not lookup_expression:
            return None, None
        field = resolve_lookup_expression(model, lookup_expression)
        if field is None:
            return None, None
        source = f"formatted_name_lookup_expression '{lookup_expression}'"
    else:
        source = "its formatted_name column"

    return field, source


def _validate_formatted_name_type(model):
    """
    Report a model whose ``formatted_name`` takes its values from a field that is not a ``CharField``.

    The client shows ``formatted_name`` as a one-line label, and VUEDA filters and orders it as
    text. A number, date, JSON, or relation value breaks text filters in the database. A
    ``TextField`` is refused too, because its values can span several lines.

    A ``get_formatted_name()`` method is not checked. Only running it shows what it returns, and it
    must return a string.
    """
    field, source = _formatted_name_value_field(model)
    field = _non_char_value_field(field)
    if field is None:
        return []

    return [
        Error(
            f"{model.__name__} takes formatted_name from {source}, whose field type is {type(field).__name__}, "
            "not CharField.",
            hint=FORMATTED_NAME_TYPE_HINT,
            obj=model,
            id="vueda_info.E016",
        )
    ]


def _validate_declared_formatted_name_type(serializer_class):
    """
    Report a serializer whose own ``formatted_name`` field reads a ``source`` that is not a ``CharField``.

    This holds a declared field, such as ``FormattedNameField(source="data.formatted_name")``, to
    the same rule that ``_validate_formatted_name_type`` holds the model to. A ``source`` that
    resolves to nothing is left to ``vueda_info.W001``. A field with ``source="*"``, such as a
    ``SerializerMethodField``, is not checked, because only running it shows what it returns.
    """
    from vueda.info.field_resolution import resolve_serializer_field_model_field

    field = getattr(serializer_class, "_declared_fields", {}).get(FORMATTED_NAME)
    if field is None or field.source in (None, "*", FORMATTED_NAME):
        return []

    model = serializer_class.Meta.model
    model_field, _unresolved_path = resolve_serializer_field_model_field(model, FORMATTED_NAME, field)
    model_field = _non_char_value_field(model_field)
    if model_field is None:
        return []

    return [
        Error(
            f"{serializer_class.__name__}.formatted_name reads source '{field.source}', whose field type is "
            f"{type(model_field).__name__}, not CharField.",
            hint=(
                f"{FORMATTED_NAME_TYPE_REASON} Point the field's source at a CharField, or remove "
                "the declaration so that VuedaSerializer builds the field from the model."
            ),
            obj=serializer_class,
            id="vueda_info.E016",
        )
    ]


def _names_formatted_name(ordering):
    """Return True when an ``ordering``/``ordering_fields``/``Meta.ordering`` declaration names formatted_name."""
    if not ordering:
        return False

    # Both a viewset's `ordering` and its `ordering_fields` may be a bare string rather than a
    # list/tuple. `ordering_fields = "__all__"` means every model field, which for a model with no
    # formatted_name column doesn't include one.
    if isinstance(ordering, str):
        ordering = (ordering,)

    # A term names formatted_name whether it is written as a plain name, as an ordering expression
    # (`F("formatted_name").asc(nulls_first=True)`), or with a scalar function over it
    # (`Lower("formatted_name")`), and a term built on several fields is caught if any one of them is
    # the formatted name. Only the model's own un-prefixed name counts: a related
    # `customer__formatted_name` is the related model's to resolve, not this one's. The model's own
    # name followed by transforms (`formatted_name__unaccent`) still names it, so it counts too.
    return any(
        field_name.partition(LOOKUP_SEP)[0] == FORMATTED_NAME
        for term in ordering
        for field_name in ordering_term_field_names(term)
    )


def _validate_formatted_name_ordering(model, viewset, *, include_model_ordering=True):
    """
    Report ordering declared on a formatted_name that only exists in Python.

    A get_formatted_name() method is computed per object, so there is no column or annotation for
    the database to sort by, and sorting in Python would mean loading every row of the table.

    ``include_model_ordering`` is how the caller keeps ``Meta.ordering`` from being reported once per
    registration. The viewset half has to run for every registration, because two viewsets on the
    same model can declare different orderings, but the model half is the same answer every time.
    """
    if not formatted_name_is_python_only(model):
        return []

    declarations = []
    if include_model_ordering and _names_formatted_name(model._meta.ordering):
        declarations.append(f"{model.__name__}.Meta.ordering")

    if viewset is not None:
        for attr_name in ("ordering", "ordering_fields"):
            if _names_formatted_name(getattr(viewset, attr_name, None)):
                declarations.append(f"{viewset.__name__}.{attr_name}")

    if not declarations:
        return []

    return [
        Error(
            f"Ordering by formatted_name is declared in {', '.join(declarations)}, but "
            f"{model.__name__}.formatted_name is computed by get_formatted_name().",
            hint=(
                "formatted_name cannot be used for ordering alongside a get_formatted_name() method: "
                "the value is computed in Python, so the database has no column to sort by, and "
                "sorting in Python would mean loading every row. Set "
                "formatted_name_lookup_expression to a database path instead, or order by a "
                "different field."
            ),
            obj=model,
            id="vueda_info.E005",
        )
    ]


def _queryset_query(viewset):
    """
    The query behind a viewset's own queryset. Its annotations are orderable without being model
    fields.

    ``None`` when the queryset can't be built at check time — a ``get_queryset`` that reaches for
    ``self.request`` raises here, and without knowing its annotations a term can't be judged.
    """
    try:
        return _as_queryset(viewset().get_queryset()).query
    except Exception:
        # Any failure here means the annotations are simply unknown, which is not the check's business.
        return None


def _as_sentence(message):
    """
    ``message`` ending as a sentence, so the next sentence in a check's text reads apart from it.

    Django ends some ``FieldError`` messages without punctuation, such as ``Cannot resolve keyword 'x'
    into field. Choices are: a, b``, and gets a full stop added. One that already ends in ``.``, ``?``,
    or ``!``, such as ``... perhaps you meant year?``, is returned unchanged.
    """
    return message if message.endswith((".", "?", "!")) else f"{message}."


def _ordering_path_error(model, path, query=None):
    """
    Why an ordering path doesn't resolve, as Django's own error message. ``None`` when it resolves.

    The message is the one that Django's ``FieldError`` carries, such as ``Cannot resolve keyword
    'yaer' into field. Join on 'released' not permitted.``, which is what a list request ordered by
    the path fails with. So a check reports the same error the request would.

    Resolving follows the same rules the metadata does, so a path the metadata resolves (a "pk" alias,
    a formatted_name reached through a lookup expression, or a path that ends in a transform such as
    ``created__year``) is never reported as if it were broken.

    A path that starts with an annotation on ``query``, such as ``launched__year``, is resolved
    against the annotation. That includes an annotation that ``.alias()`` added, because
    ``VuedaOrderingFilter`` orders by such a path through ``F()``. Django can't type every plain
    annotation, such as a ``Coalesce`` over mixed types. A queryset that carries one fails every
    query, sorted or not, with Django's own ``FieldError`` saying to set ``output_field``, so that is
    no ordering mistake to report. A caller accepts every plain annotation name before it asks this.
    """
    try:
        if query is not None and path_annotation_name(query.annotations, path) is not None:
            annotation_path_field(query, path)
        else:
            for expanded in expand_ordering_pk(model, path):
                ordering_path_field(model, expanded)
    except (FieldDoesNotExist, NotRelationField) as error:
        return _as_sentence(str(error))

    return None


def _ordering_path_resolves(model, path, query=None):
    """Whether an ordering path resolves. See :func:`_ordering_path_error`."""
    return _ordering_path_error(model, path, query) is None


def _requestable_ordering_names(viewset):
    """
    The ``__``-joined names that a list request can sort a viewset by.

    These are the names ``VuedaOrderingFilter.get_valid_fields`` accepts: the ``ordering_fields``
    entries, every field that the default ordering names, and the field behind each ``"pk"`` alias.
    The filter translates a ``?o=`` term to one of these names before it applies a nulls placement,
    and a default ordering term written as a string already is one. A placement keyed on any other
    name is never applied.

    The view is built without a request, the same way ``_queryset_query`` builds it, and is
    given the ``list`` action that ``?o=`` is sent to. When ``ordering_fields`` isn't declared, DRF
    builds the viewset's serializer to read its fields. The context carries the view because a
    serializer mixin may read ``context["view"].action`` to decide what those fields are.

    ``None`` when the names can't be read at check time. A serializer or ``get_queryset`` that needs
    the request raises here, and without the names nothing can be judged.
    """
    from vueda.core.filters import VuedaOrderingFilter

    try:
        view = viewset()
        queryset = view.get_queryset()
        view.action = "list"
        valid_fields = VuedaOrderingFilter().get_valid_fields(queryset, view, {"view": view})
    except Exception:
        # Any failure here means the names are simply unknown, which is not the check's business.
        return None

    return {item[0] for item in valid_fields if isinstance(item[0], str)}


def _validate_ordering_declarations(model, viewset):
    """
    Report a viewset's ``ordering``/``ordering_fields`` terms that name no orderable path.

    Django's own ``models.E015`` already covers a model's ``Meta.ordering``, but nothing covers the
    same drift on a viewset, where it is just as easy: a field renamed or removed leaves the
    declaration behind. What happens next depends on which attribute holds the stale term. An
    ``ordering`` term fails every list request that doesn't override it with ``?o=``, because DRF
    hands a viewset's default ordering to ``order_by()`` without validating it. An ``ordering_fields``
    entry fails nothing at all: the model-info metadata leaves it out of the fields it advertises, so
    no client is offered it, and DRF only raises if one asks for that exact name anyway. That one is
    silent everywhere, which is what this check is for.
    """
    if viewset is None:
        return []

    query = _queryset_query(viewset)
    if query is None:
        return []

    errors = []
    for attr_name in ("ordering", "ordering_fields"):
        declaration = getattr(viewset, attr_name, None)

        # Both may be a bare string rather than a list/tuple. `ordering_fields = "__all__"` is DRF's
        # shorthand for the model's own fields, which resolve by definition.
        if not declaration or declaration == "__all__":
            continue

        if isinstance(declaration, str):
            declaration = (declaration,)

        # An `ordering_fields` entry may be a `(field_name, label)` pair rather than a plain name, so
        # the name is read off it before the term walk below, which knows ordering terms and would
        # find no field path in a pair. Without this a stale pair is reported by nothing: the
        # metadata drops it for the same reason it drops a stale name. A viewset's `ordering` takes
        # no such pair — Django's `order_by()` wouldn't accept one — so only this attribute is read
        # that way.
        if attr_name == "ordering_fields":
            declaration = [name for name in map(ordering_fields_entry_name, declaration) if name is not None]

        # A term carries no path at all when it is `"?"` or an expression built on no column, and
        # several when a scalar function reads more than one (`Concat("first_name", "last_name")`).
        # Every path a term names has to resolve for the ordering to run, so each one is checked on
        # its own and reported by name rather than by the term it came from.
        for term in declaration:
            for path in ordering_term_field_names(term):
                # A formatted_name computed in Python resolves to nothing either, but
                # `vueda_info.E005` already reports that with an answer specific to it, so it isn't
                # reported twice.
                # A path that starts with an annotation, such as `formatted_name__lower` on a queryset
                # that annotates `formatted_name`, is resolved against the annotation below instead.
                if path_annotation_name(query.annotations, path) is None and (
                    _names_formatted_name((path,)) and formatted_name_is_python_only(model)
                ):
                    continue

                # Every plain annotation name resolves, whatever Django can tell about its type, so
                # it only has to pass the public-name rule below.
                django_error = None if path in query.annotations else _ordering_path_error(model, path, query)
                if django_error is not None:
                    # What a stale term costs depends on which attribute holds it, so the hint says
                    # which of the two this is rather than describing both.
                    if attr_name == "ordering":
                        consequence = ", and a list request that falls back to this ordering fails with a `FieldError`."
                    else:
                        consequence = ", so clients are never offered this field to order by."

                    # The message is Django's own, so the check reports the error that a list request
                    # ordered by this path fails with.
                    errors.append(
                        Error(
                            f"Ordering by '{path}' is declared in {viewset.__name__}.{attr_name}, but Django "
                            f"can't resolve it: {django_error}",
                            hint=(
                                f"Point it at a field {model.__name__} has, at a path through its "
                                "relations, or at an annotation the viewset's own `get_queryset` adds. "
                                "Model-info metadata leaves what it can't resolve out of "
                                f"`model_ordering`{consequence}"
                            ),
                            obj=viewset,
                            id="vueda_info.E006",
                        )
                    )
                elif not has_public_ordering_name(path):
                    # A key on a `JSONField` (`specs__v1.2`) or an annotation name passed through
                    # `**kwargs` (`"v1.2"`) can contain a `.` or `,`. The query sorts by it, but no
                    # `?o=` name reads back as it, because the client sends dotted names.
                    if attr_name == "ordering":
                        consequence = (
                            "The ordering still runs, but model-info metadata reports no "
                            "`model_ordering.default` for it."
                        )
                    else:
                        consequence = "Model-info metadata leaves it out of `model_ordering`."

                    errors.append(
                        Error(
                            f"Ordering by '{path}' is declared in {viewset.__name__}.{attr_name}, but no `?o=` "
                            "name can carry the path, because it contains a '.' or a ','.",
                            hint=(
                                f"No client can request this path. {consequence} Annotate the value under a "
                                "name without a dot or a comma in the viewset's own `get_queryset`, e.g. "
                                "`.annotate(v1_2=KeyTextTransform('v1.2', 'specs'))`, and order by that name."
                            ),
                            obj=viewset,
                            id="vueda_info.E006",
                        )
                    )

    return errors


def check_formatted_name_configuration(app_configs, **kwargs):
    """Report models whose ``formatted_name`` or ``<field>_lookup_expression`` configuration cannot resolve
    (``vueda_info.E001`` to ``E005``, ``E008``, ``E011``, ``E016``)."""
    from vueda.info.registration import get_all_registrations

    errors = []
    checked_models = set()
    checked_serializers = set()
    models_with_ordering_checked = set()

    for _key, registration in get_all_registrations().items():
        serializer_class = registration["serializer"]
        model = serializer_class.Meta.model
        if model not in checked_models:
            checked_models.add(model)
            errors.extend(_validate_model_formatted_name(model))
            errors.extend(_validate_formatted_name_type(model))
        if serializer_class not in checked_serializers:
            checked_serializers.add(serializer_class)
            errors.extend(_validate_declared_formatted_name_type(serializer_class))

        # Ordering is validated per registration rather than per model, because the declaration being
        # checked can live on the registered viewset as well as on the model. Only the model's own
        # `Meta.ordering` is held to one report across registrations, so two viewsets on the same
        # model don't produce the same message twice.
        errors.extend(
            _validate_formatted_name_ordering(
                model,
                registration["viewset"],
                include_model_ordering=model not in models_with_ordering_checked,
            )
        )
        models_with_ordering_checked.add(model)

        # Also validate models referenced in expandable_fields so misconfigured
        # related models are caught even if they are not directly registered.
        expandable = getattr(getattr(serializer_class, "Meta", None), "expandable_fields", {})
        for _field_name, field_data in expandable.items():
            child_serializer_class, _expand_options = unwrap_expandable_field(field_data)
            if isinstance(child_serializer_class, str):
                continue  # lazy-loaded; cannot resolve at check time
            child_model = getattr(getattr(child_serializer_class, "Meta", None), "model", None)
            if child_model and child_model not in checked_models:
                checked_models.add(child_model)
                errors.extend(_validate_model_formatted_name(child_model))
                errors.extend(_validate_formatted_name_type(child_model))
            # An expanded relation serves the child serializer's own formatted_name declaration.
            if child_model and child_serializer_class not in checked_serializers:
                checked_serializers.add(child_serializer_class)
                errors.extend(_validate_declared_formatted_name_type(child_serializer_class))

    return errors


def _unrequestable_nulls_ordering_error(model, viewset, attr_name, label, field_name, requestable_keys):
    """
    An error for a ``nulls_ordering`` or ``nulls_ordering_flip`` entry that names no field a list
    request can sort by. ``None`` when the entry names one.

    The filter looks a placement up by the exact ``__``-joined term it is about to order by, so an
    entry naming anything else applies nothing, and nothing fails. The hint says which of three
    mistakes this is, because each has a different fix:

    - A dotted entry whose ``__``-joined form works. ``?o=`` is dotted, so this is the likeliest
      spelling mistake, and the hint names the spelling the declaration needs.
    - An entry that resolves to a field that ``ordering_fields`` and the default ordering leave out.
      No request reaches that field, so its placement has nothing to apply to.
    - An entry that resolves to nothing at all.

    ``requestable_keys`` holds the ``ordering_field_key`` of each name a request can sort by, so a
    ``"pk"`` alias and the field behind it match each other here the same way the filter matches them.
    """

    def requestable(path):
        return ordering_field_key(model, path) in requestable_keys

    if requestable(field_name):
        return None

    query = _queryset_query(viewset)
    annotations = query.annotations if query is not None else {}

    def resolves(path):
        return requestable(path) or path in annotations or _ordering_path_resolves(model, path, query)

    spelling = field_name
    hint_parts = []
    # A dotted key that resolves as written is a `JSONField` key with a `.` in it (`specs__v1.2`),
    # not a misspelled `?o=` name, so its `__`-joined form would name a different key.
    if PUBLIC_PATH_SEP in field_name and not resolves(field_name):
        candidate = public_ordering_path_to_orm(field_name)
        if resolves(candidate):
            spelling = candidate
            hint_parts.append(
                f"Write it as '{candidate}'. `{attr_name}` uses `__`-joined paths, the same as `ordering`; "
                "only the `?o=` query parameter is dotted."
            )

    if not requestable(spelling):
        if resolves(spelling) and not has_public_ordering_name(spelling):
            # Adding it to `ordering_fields` wouldn't help: `vueda_info.E006` reports that, because no
            # `?o=` request can name a path with a `.` or a `,` in it.
            hint_parts.append(
                f"No `?o=` name can carry '{spelling}', because it contains a '.' or a ','. Annotate the value "
                "under a name without a dot or a comma in the viewset's own `get_queryset`, and key the "
                "placement on that name."
            )
        elif resolves(spelling):
            hint_parts.append(
                f"Add '{spelling}' to `ordering_fields`, or remove it from `{attr_name}`. A list request can "
                "only sort by a field that `ordering_fields` or the default ordering names."
            )
        else:
            hint_parts.append(f"Django can't resolve that path: {_ordering_path_error(model, spelling, query)}")

    hint_parts.append(
        "As declared, the placement is never applied, so nulls arrive wherever the database puts them by default."
    )

    return Error(
        f"{label} names no field that a list request can sort {viewset.__name__} by.",
        hint=" ".join(hint_parts),
        obj=viewset,
        id="vueda_info.E007",
    )


def _validate_nulls_ordering(model, viewset):
    """
    Report a viewset's ``nulls_ordering`` entries that name no usable nulls placement.

    ``VuedaOrderingFilter`` turns a placement into the ``nulls_first``/``nulls_last`` keyword of
    ``F().asc()``/``F().desc()``, so only ``"first"`` and ``"last"`` have a keyword to become.
    Anything else is ignored at request time rather than raising, which keeps a list endpoint working
    but silently drops the placement the declaration asked for — so the declaration is what gets
    reported.

    ``nulls_ordering_flip`` names fields rather than placements, and a name in it that
    ``nulls_ordering`` doesn't cover simply has no placement to flip, so it is reported here too:
    it means the pair was meant to work together and one half is missing.

    Both declarations are validated on every run, and every problem found in either is reported. The
    two are separate attributes that fail independently, so stopping at the first would hide the rest
    of the work behind however many ``manage.py check`` runs it took to walk them one at a time. An
    unusable ``nulls_ordering`` is read as giving no field a placement, which is what it does, so each
    ``nulls_ordering_flip`` entry is then reported as having nothing to flip — accurate, and it goes
    away with the one fix that caused it.

    An entry in either declaration must also name a field that a list request can sort by. The filter
    looks a placement up by the ``__``-joined term it orders by, so an entry naming anything else is
    never applied (see ``_unrequestable_nulls_ordering_error``). The flip entry is checked on its own
    even when ``nulls_ordering`` names the same field, because each declaration needs its own fix.
    """
    if viewset is None:
        return []

    errors = []

    # `or {}` first, so an empty declaration of any type — `{}`, `[]`, `None` — reads as "not
    # declared" and reports nothing. Only a non-empty value reaches the type check below, which is the
    # only case where the author meant something the filter can't use.
    nulls_ordering = getattr(viewset, "nulls_ordering", None) or {}
    if isinstance(nulls_ordering, dict):
        for field_name, placement in nulls_ordering.items():
            if placement in NULLS_PLACEMENTS:
                continue

            errors.append(
                Error(
                    f"{viewset.__name__}.nulls_ordering['{field_name}'] is {placement!r}, which is not a "
                    "nulls placement.",
                    hint=(
                        "Use "
                        f"{' or '.join(repr(valid_placement) for valid_placement in sorted(NULLS_PLACEMENTS))}. "
                        "Ordering by this field still works; the nulls placement is ignored, so nulls "
                        "arrive wherever the database puts them by default."
                    ),
                    obj=viewset,
                    id="vueda_info.E007",
                )
            )
    else:
        errors.append(
            Error(
                f"{viewset.__name__}.nulls_ordering is a {type(nulls_ordering).__name__}, not a dict.",
                hint=(
                    "Declare it as a dict of field name -> "
                    f"{' or '.join(repr(placement) for placement in sorted(NULLS_PLACEMENTS))}, e.g. "
                    '`nulls_ordering = {"due_date": "first"}`.'
                ),
                obj=viewset,
                id="vueda_info.E007",
            )
        )
        # Nothing to look a field up in, so the flip pass below reports each of its entries as
        # unpaired rather than being skipped along with the declaration it depends on.
        nulls_ordering = {}

    nulls_ordering_flip = getattr(viewset, "nulls_ordering_flip", None) or ()
    if isinstance(nulls_ordering_flip, str):
        nulls_ordering_flip = (nulls_ordering_flip,)
    elif not isinstance(nulls_ordering_flip, Iterable):
        errors.append(
            Error(
                f"{viewset.__name__}.nulls_ordering_flip is a {type(nulls_ordering_flip).__name__}, not a "
                "list of field names.",
                hint=(
                    "Declare it as a list or tuple of the field names whose nulls placement should "
                    'flip when sorted descending, e.g. `nulls_ordering_flip = ["due_date"]`. A single '
                    "field name may be given as a bare string."
                ),
                obj=viewset,
                id="vueda_info.E007",
            )
        )
        # No field names to read, so there is nothing left for the flip pass to report.
        nulls_ordering_flip = ()

    # Each entry is also checked against the names a list request can sort by. That needs the viewset
    # built, so the entries are collected first and the viewset is built once, only when there is
    # something to check. Only a string can match a term the filter orders by.
    entries = [
        ("nulls_ordering", f"{viewset.__name__}.nulls_ordering['{field_name}']", field_name)
        for field_name in nulls_ordering
        if isinstance(field_name, str)
    ]

    placement_keys = {
        ordering_field_key(model, field_name) for field_name in nulls_ordering if isinstance(field_name, str)
    }

    for field_name in nulls_ordering_flip:
        if isinstance(field_name, str):
            entries.append(
                ("nulls_ordering_flip", f"'{field_name}' in {viewset.__name__}.nulls_ordering_flip", field_name)
            )

        # The filter pairs a flip entry with a placement the same way it pairs a request term with
        # one, so a "pk" alias and the field behind it pair with each other here too.
        if field_name in nulls_ordering or (
            isinstance(field_name, str) and ordering_field_key(model, field_name) in placement_keys
        ):
            continue

        errors.append(
            Error(
                f"'{field_name}' is listed in {viewset.__name__}.nulls_ordering_flip, but "
                f"{viewset.__name__}.nulls_ordering gives it no placement to flip.",
                hint=(
                    "Add it to `nulls_ordering` with the placement it should use when sorted "
                    "ascending, or remove it from `nulls_ordering_flip`."
                ),
                obj=viewset,
                id="vueda_info.E007",
            )
        )

    # A "pk" that stands for several columns reaches only a list sorted by `pk` itself.
    # `model_ordering` advertises each column of a composite key separately, so a metadata-driven
    # client sorts by one column at a time, and only a placement keyed on that column matches the
    # term. A composite "pk" entry is reported when its own declaration leaves out any of the columns,
    # and is not checked again below. Once every column is declared too, it is checked like any other
    # entry.
    flip_keys = {
        ordering_field_key(model, field_name) for field_name in nulls_ordering_flip if isinstance(field_name, str)
    }
    declared_keys = {"nulls_ordering": placement_keys, "nulls_ordering_flip": flip_keys}
    checked_entries = []
    for attr_name, label, field_name in entries:
        columns = ordering_field_key(model, field_name)
        missing_columns = [column for column in columns if (column,) not in declared_keys[attr_name]]
        if len(columns) == 1 or not missing_columns:
            checked_entries.append((attr_name, label, field_name))
            continue

        missing = ", ".join(repr(column) for column in missing_columns)
        errors.append(
            Error(
                f"{label} names a primary key made of {len(columns)} columns, but `{attr_name}` leaves out {missing}.",
                hint=(
                    f"Add {missing} to `{attr_name}` as well. `model_ordering` advertises each column of the "
                    "key separately, so a client sorts by one column at a time, and only a placement on that "
                    f"column reaches the request. The placement on '{field_name}' still applies when the list "
                    "is sorted by the whole key."
                ),
                obj=viewset,
                id="vueda_info.E007",
            )
        )
    entries = checked_entries

    if entries:
        requestable_names = _requestable_ordering_names(viewset)
        # Unknown names leave nothing to judge an entry against, the same way `vueda_info.E006`
        # stays quiet when the viewset's annotations are unknown.
        if requestable_names is not None:
            requestable_keys = {ordering_field_key(model, name) for name in requestable_names}
            for attr_name, label, field_name in entries:
                error = _unrequestable_nulls_ordering_error(
                    model, viewset, attr_name, label, field_name, requestable_keys
                )
                if error is not None:
                    errors.append(error)

    return errors


def _effective_nulls_placement(term, ascending):
    """
    The nulls placement that an ordering term states.

    The result is ``None`` when the term sorts nulls where PostgreSQL does by default.

    PostgreSQL puts nulls last in an ascending sort and first in a descending one. A term that states
    the default placement sorts exactly like one that states none, so both read as ``None`` and compare
    equal. Only a term that moves nulls to the other end has a placement worth comparing.
    """
    if getattr(term, "nulls_first", None):
        placement = "first"
    elif getattr(term, "nulls_last", None):
        placement = "last"
    else:
        return None

    default_placement = "last" if ascending else "first"
    return None if placement == default_placement else placement


def _ordering_term_expression(term):
    """
    The expression that an ordering term sorts by, without its direction or nulls placement.

    A string becomes an ``F()`` of its path, an ``OrderBy`` gives up the expression it wraps, and
    anything else is already the expression.
    """
    if isinstance(term, str):
        return F(term.removeprefix("-"))

    if isinstance(term, OrderBy):
        return term.expression

    return term


def _comparable_ordering(model, ordering):
    """
    An ordering rendered as terms that can be compared with another ordering's.

    The result is ``None`` when a term in the ordering has no single column to compare.

    Each term becomes a ``(label, nulls placement, plain, sql)`` tuple, and two orderings sort the same
    way when their tuples are equal, in the same sequence. The label is the term as a check message
    quotes it: the resolved path for a plain column, or Django's own rendering of the expression for a
    term that wraps its column in a function, each with a ``-`` for descending. ``plain`` says which of
    the two it is. ``sql`` is the SQL that Django compiles the expression to (see
    ``_ordering_expression_sql``), which tells apart two terms whose rendering is the same, such as a
    ``Cast`` to two different types or a ``Collate`` with two different collations. So ``"name"`` and
    ``F("name").asc()`` compare equal, and ``Lower("name")`` and ``"name"`` don't. Django's own
    expression equality isn't used, because it reads the constructor arguments, so ``Lower("name")``
    and ``Lower(F("name"))`` would differ although they compile to the same SQL.

    Three spellings of one sort compare equal. A ``"pk"`` alias is expanded to the field or fields
    behind it. A ``formatted_name`` is resolved through ``formatted_name_lookup_expression`` to the
    column behind it. A plain name and an ``F()`` of the same name are the same expression. The nulls
    placement is the one that moves away from PostgreSQL's default (see ``_effective_nulls_placement``).

    ``None`` is the answer for an ordering this can say nothing about, so a caller stays quiet rather
    than guessing. A term reads no column at all (``"?"``, ``Now()``) or more than one
    (``Concat("first_name", "last_name")``), and neither has a path that stands for the sort it
    performs — the same terms that ``model_ordering.default`` withholds, for the same reason. A path
    whose part before ``"pk"`` doesn't resolve gets ``None`` too, because the alias can't be expanded.
    Any other path is compared as written. A stale path in a viewset's ``ordering`` is
    ``vueda_info.E006``'s to report, and one in ``Meta.ordering`` is Django's ``models.E015``'s. A list
    queryset is compiled before its ordering gets here, so a path in it that Django rejects is reported
    as that rejection instead (see ``_validate_queryset_ordering``).

    Direction is part of the comparison because reversing it is the one difference that shows up in
    every row of a response while looking like agreement in a diff: ``queued`` and ``-queued`` name
    the same field and sort the opposite way. Nulls placement is part of it for the same reason, on
    the rows whose value is null.
    """
    if not ordering:
        return []

    # Both a viewset's `ordering` and a model's `Meta.ordering` may be a bare string rather than a
    # list/tuple, which would otherwise be walked character by character.
    if isinstance(ordering, str):
        ordering = (ordering,)

    comparable = []
    for term in ordering:
        try:
            expanded_terms = expand_ordering_pk(model, term)
        except (FieldDoesNotExist, NotRelationField):
            return None

        for expanded in expanded_terms:
            field_names = ordering_term_field_names(expanded)
            if len(field_names) != 1:
                return None

            field_name = field_names[0]
            path = resolve_formatted_name_transform_path(model, field_name) or field_name
            expression = _ordering_term_expression(expanded)
            if isinstance(expression, F):
                expression = F(path)
            else:
                expression = rewrite_ordering_term_field_names(expression, lambda _name, path=path: path)

            ascending = ordering_term_is_ascending(expanded)
            prefix = "" if ascending else "-"
            plain = isinstance(expression, F)
            label = f"{prefix}{path}" if plain else f"{prefix}{expression}"
            sql = None if plain else _ordering_expression_sql(model, expression)
            comparable.append((label, _effective_nulls_placement(expanded, ascending), plain, sql))

    return comparable


def _ordering_expression_sql(model, expression):
    """
    The SQL and parameters that Django compiles an ordering expression to, on a query of the model.

    The result is ``None`` when the expression can't be compiled on its own. That is the case for an
    expression over an annotation, which only the queryset that adds the annotation can resolve.
    Compiling resolves names and renders SQL without touching the database.
    """
    query = Query(model)
    try:
        resolved = expression.resolve_expression(query)
        sql, params = query.get_compiler(DEFAULT_DB_ALIAS).compile(resolved)
    except Exception:
        return None

    return sql, tuple(params)


def _format_ordering_terms(terms):
    """The comparable terms of an ordering, quoted for a check message, each with any nulls placement."""
    return ", ".join(
        f"'{label}' (nulls {placement})" if placement else f"'{label}'" for label, placement, _plain, _sql in terms
    )


def _ordering_declaration(terms):
    """
    The viewset declaration that sorts the way the comparable ``terms`` do, as source to quote in a
    hint.

    A term with a nulls placement goes into ``nulls_ordering`` rather than into an expression in
    ``ordering``, since ``nulls_ordering`` keeps the placement on a client's ``?o=`` request too. A
    term that wraps its column in a function has no string spelling, so the declaration is then
    described rather than quoted.
    """
    if not all(plain for _label, _placement, plain, _sql in terms):
        return "an `ordering` with the same terms"

    declaration = f"`ordering = [{', '.join(repr(label) for label, _placement, _plain, _sql in terms)}]`"
    placements = {label.removeprefix("-"): placement for label, placement, _plain, _sql in terms if placement}
    if placements:
        declaration += f" with `nulls_ordering = {placements!r}`"

    return declaration


def _list_queryset(viewset):
    """
    The queryset that a list request on the viewset starts from, as far as a check can build it.

    That is what ``get_queryset()`` returns, called on a view built without a request, the same way
    ``_queryset_query`` builds it. A ``get_queryset()`` that needs the request raises here,
    and the class-level ``queryset`` is used instead. ``None`` when neither is available.

    A ``FieldError`` is raised to the caller instead. ``order_by()`` checks a plain string name as soon
    as it is called, so a misspelled name in ``get_queryset()`` raises here, and every list request
    would raise it too.
    """
    try:
        return _as_queryset(viewset().get_queryset())
    except FieldError:
        raise
    except Exception:
        # Any other failure here means only that the method needs a request, which is not the check's
        # business. The class attribute is still a declaration the check can read.
        return _as_queryset(getattr(viewset, "queryset", None))


def _as_queryset(value):
    """
    A queryset that a viewset gives as a manager, such as ``queryset = Order.objects``, as a queryset.

    A manager has no query of its own to read, so this calls ``.all()`` on it, the way any query of the
    manager starts. DRF's ``GenericAPIView.get_queryset`` returns a manager unchanged, so a check has to
    do this itself. A ``FieldError`` from the manager is raised to the caller, because every query of
    the manager would raise it. The result is ``None`` when the manager fails in any other way, such as
    needing a request.
    """
    if not isinstance(value, BaseManager):
        return value

    try:
        return value.all()
    except FieldError:
        raise
    except Exception:
        return None


def _class_queryset(viewset):
    """
    The viewset's class-level ``queryset``, as a queryset (see ``_as_queryset``).

    The result is ``None`` when the viewset declares none, or when it can't be built at check time.
    This is only read to name where an ordering or a grouping was written, so a failure here is never
    reported.
    """
    try:
        return _as_queryset(getattr(viewset, "queryset", None))
    except Exception:
        return None


def _default_manager_queryset(model):
    """
    The queryset that the model's default manager builds.

    The result is ``None`` when the manager can't build one at check time. ``vueda_info.E015`` reports a
    manager whose query Django rejects.
    """
    try:
        return model._default_manager.all()
    except Exception:
        return None


def _has_ordering_backend(viewset):
    """
    Whether the viewset's ``filter_backends`` include an ordering backend, which is what applies the
    viewset's ``ordering`` and a client's ``?o=`` to a list request.

    A viewset without one never calls ``order_by()`` for a list request. Its declared ``ordering`` does
    nothing, so the three ordering rules can't judge it.
    """
    filter_backends = getattr(viewset, "filter_backends", ())
    return any(isinstance(backend, type) and issubclass(backend, OrderingFilter) for backend in filter_backends)


def _orders_by_own_annotation(queryset, ordering, *, for_meta_ordering=False):
    """
    Whether an ordering names an annotation that the queryset itself adds.

    These are the orderings that a declaration can't always hold. ``Meta.ordering`` can't name an
    annotation, and an aggregate such as ``Count("items")`` in ``Meta.ordering`` fails with a
    ``GROUP BY`` error. So ``vueda_info.E010`` and ``vueda_info.E015`` let such an ordering stay in a
    manager or in ``get_queryset()``.

    An aggregate always reaches an ordering through an annotation. Django's ``order_by()`` rejects a
    term that contains an aggregate with a ``FieldError`` that says to annotate it, so the ordering has
    to name the annotation instead (``Query.add_ordering``).

    ``formatted_name`` doesn't count. ``FormattedNameManager`` adds it to every queryset of a model
    that reaches the name through a lookup expression, and both ``Meta.ordering`` and a viewset's
    ``ordering`` can name it, so an ordering by it is not one that only a queryset can hold.

    A path that applies transforms to such an annotation, such as ``launched__year``, names it too.
    With ``for_meta_ordering``, a transform on the annotated ``formatted_name``, such as
    ``formatted_name__lower``, counts as well. VUEDA lets ``Meta.ordering`` name the bare
    ``formatted_name`` only, so Django's ``models.E015`` rejects the transform there. A viewset's
    ``ordering`` can hold it, because ``VuedaOrderingFilter`` resolves it.
    """
    annotations = queryset.query.annotations

    def names_own_annotation(name):
        annotation_name = path_annotation_name(annotations, name)
        if annotation_name is None:
            return False
        if annotation_name != FORMATTED_NAME:
            return True
        return for_meta_ordering and name != FORMATTED_NAME

    return any(names_own_annotation(name) for term in ordering for name in ordering_term_field_names(term))


def _ordering_state(queryset):
    """
    The ordering that a queryset's query holds, as ``order_by()`` received its terms, together with
    whether ``.reverse()`` flipped it.

    Two querysets whose states are equal sort the same way because they hold the same ordering, not
    merely because their orderings match. The terms are compared as they were received, and the
    ``.reverse()`` flag (``Query.standard_ordering``) is compared alongside them. Comparing flipped
    terms instead would not work. A reversed copy of an expression such as ``F("name").asc()``
    compares equal to the original, because Django's expression equality reads the arguments that
    the expression was built with, and ``reverse_ordering()`` changes the copy in place.
    """
    query = queryset.query
    return tuple(query.order_by), query.standard_ordering


def _default_manager_ordering_state(model):
    """
    The ordering state (see ``_ordering_state``) of the queryset that the model's default manager
    builds.

    The result is ``None`` when the manager applies no ordering and no ``.reverse()`` of its own. It is
    also ``None`` when the manager can't build a queryset at check time.
    """
    try:
        queryset = model._default_manager.all()
    except Exception:
        # A manager that can't build a queryset without a request has no ordering to read here, and a
        # `FieldError` from it is `vueda_info.E015`'s to report.
        return None

    if not queryset_explicit_ordering(queryset) and queryset.query.standard_ordering:
        return None

    return _ordering_state(queryset)


def _rejection_key(error):
    """
    The part of a ``FieldError`` message that two reports of the same mistake share.

    Django ends a "Cannot resolve keyword" message with the names that the query could have used
    ("Choices are: ..."). A queryset that adds annotations lists more names there, so that list is left
    out.
    """
    return str(error).split(" Choices are:")[0]


def _default_manager_rejection(model):
    """
    The message of the ``FieldError`` that ``vueda_info.E015`` reports for the model's default manager,
    as ``_rejection_key`` reduces it.

    That is a ``FieldError`` while the manager builds its queryset, or while an ordered queryset is
    compiled. An unordered manager isn't compiled, the same way ``_validate_default_manager_ordering``
    doesn't compile it. The result is ``None`` when E015 reports no such error.
    """
    try:
        queryset = model._default_manager.all()
    except FieldError as error:
        return _rejection_key(error)
    except Exception:
        return None

    if not queryset_explicit_ordering(queryset):
        return None

    try:
        queryset.query.sql_with_params()
    except FieldError as error:
        return _rejection_key(error)
    except Exception:
        return None

    return None


def _queryset_ordering_source(model, viewset, queryset, from_default_manager):
    """
    Where a list queryset's ordering was written, as ``(source, location)``: the subject of a
    ``vueda_info.E010`` message, and the place its hint points at.

    The default manager is the source when the queryset holds exactly the manager's ordering.
    Otherwise it is the class-level ``queryset``, unless ``get_queryset()`` changed the ordering that
    the class-level ``queryset`` holds.
    """
    if from_default_manager:
        manager_name = model._default_manager.name
        return (
            f"{model.__name__}.{manager_name}, the default manager that {viewset.__name__} starts from,",
            f"{model.__name__}.{manager_name}",
        )

    class_queryset = _class_queryset(viewset)
    if class_queryset is None or _ordering_state(queryset) != _ordering_state(class_queryset):
        return f"{viewset.__name__}.get_queryset()", "`get_queryset()`"

    return f"{viewset.__name__}.queryset", "the queryset"


def _queryset_layer_source(model, viewset, applies):
    """
    The layer of a list queryset that applies something, as ``(source, location)``.

    ``applies`` is called with a queryset and says whether that queryset has the thing being reported,
    such as a ``.reverse()`` or a ``GROUP BY``. Each layer starts from the one below it, so the lowest
    layer that has it is where it was written: the model's default manager, then the class-level
    ``queryset``, then ``get_queryset()``.
    """
    manager_queryset = _default_manager_queryset(model)
    class_queryset = _class_queryset(viewset)
    if (
        manager_queryset is not None
        and applies(manager_queryset)
        and (class_queryset is None or applies(class_queryset))
    ):
        manager_name = model._default_manager.name
        return (
            f"{model.__name__}.{manager_name}, the default manager that {viewset.__name__} starts from,",
            f"{model.__name__}.{manager_name}",
        )

    if class_queryset is not None and applies(class_queryset):
        return f"{viewset.__name__}.queryset", "the queryset"

    return f"{viewset.__name__}.get_queryset()", "`get_queryset()`"


def _reversed_list_queryset_error(model, viewset, queryset):
    """
    The ``vueda_info.E010`` error for a list queryset that ``.reverse()`` flipped.

    The result is ``None`` when the flip can't change the order that a client asks for.

    Django keeps a ``.reverse()`` on the query through a later ``order_by()``, because
    ``QuerySet.order_by`` never resets ``Query.standard_ordering``. DRF's ordering backend calls
    ``order_by()`` with the viewset's ``ordering`` or a client's ``?o=``, so on a reversed list queryset
    each of those comes back in the opposite order. A client that asks for a column ascending gets it
    descending, and ``model_ordering.default`` describes the opposite of the rows.

    That matters only when a client has an order to get backwards: the viewset declares ``ordering``,
    or a list request can sort by at least one name. A viewset with neither always lists its rows in
    one fixed order, so a ``.reverse()`` there is left to the three rules, like any other ordering.
    When the names can't be read at check time, the viewset counts as sortable when its
    ``ordering_fields`` are missing or not empty, or when its model declares ``Meta.ordering``. DRF sorts by the
    serializer's fields when ``ordering_fields`` is missing, and ``VuedaOrderingFilter`` accepts every
    field that the default ordering names.

    The message names the lowest layer of the list queryset that is reversed (see
    ``_queryset_layer_source``).
    """
    if queryset.query.standard_ordering:
        return None

    if not getattr(viewset, "ordering", None):
        requestable_names = _requestable_ordering_names(viewset)
        if requestable_names is None:
            ordering_fields = getattr(viewset, "ordering_fields", None)
            sortable = ordering_fields is None or bool(ordering_fields) or bool(model._meta.ordering)
        else:
            sortable = bool(requestable_names)
        if not sortable:
            return None

    source, location = _queryset_layer_source(model, viewset, lambda layer: not layer.query.standard_ordering)

    return Error(
        f"{source} calls `.reverse()`, which stays on the query when DRF sorts it, so every list request on "
        f"{viewset.__name__} returns the opposite of the order that it asks for.",
        hint=(
            f"Remove the `.reverse()` from {location}, and declare the order that you want as "
            f"{viewset.__name__}.ordering. DRF's ordering backend calls `order_by()` with "
            f"{viewset.__name__}.ordering or a client's `?o=`, and Django keeps a `.reverse()` through that "
            "call, so a client that sorts by a column gets the rows in the opposite order."
        ),
        obj=viewset,
        id="vueda_info.E010",
    )


def _grouped_list_queryset_error(model, viewset, queryset):
    """
    The ``vueda_info.E010`` error for a grouped list queryset that drops ``Meta.ordering``.

    The result is ``None`` when the rows still arrive in the order that ``model_ordering.default``
    reports.

    Django leaves ``Meta.ordering`` out of a query that has a ``GROUP BY``, such as one that annotates
    an aggregate (``SQLCompiler.as_sql``). With no ``ordering`` on the viewset, DRF applies no ordering
    either, so the rows arrive unordered while ``model_ordering.default`` reports ``Meta.ordering``.
    That breaks rule 1, the metadata must not lie. A declared ``ordering`` fixes it, because DRF calls
    ``order_by()`` with it, and Django applies an explicit ordering to a grouped query.

    A grouped queryset ordered by ``extra(order_by=...)`` still has an order, so it isn't reported.

    The message names the lowest layer of the list queryset that is grouped (see
    ``_queryset_layer_source``), because the grouping is what this reports, not an ordering.
    """
    query = queryset.query
    if query.group_by is None or query.extra_order_by or getattr(viewset, "ordering", None):
        return None

    source, _location = _queryset_layer_source(model, viewset, lambda layer: layer.query.group_by is not None)

    meta_terms = _comparable_ordering(model, model._meta.ordering)
    if not meta_terms:
        return None

    return Error(
        f"{source} groups its rows, so Django leaves out {model.__name__}.Meta.ordering "
        f"({_format_ordering_terms(meta_terms)}) and the rows arrive unordered, but "
        f"`model_ordering.default` reports that ordering for {viewset.__name__}.",
        hint=(
            f"Declare {_ordering_declaration(meta_terms)} on {viewset.__name__}, so DRF applies it to every "
            "list request and `model_ordering.default` reports it. Django doesn't use `Meta.ordering` in a "
            "query with `GROUP BY`, such as one that annotates an aggregate."
        ),
        obj=viewset,
        id="vueda_info.E010",
    )


def _unsortable_reverse_note(model, viewset, queryset):
    """
    A sentence for a hint about a reversed list queryset on a viewset that can't be sorted, naming the
    layer that holds the ``.reverse()`` (see ``_queryset_layer_source``).

    Declaring the order isn't enough while the ``.reverse()`` stays, because DRF's ``order_by()`` keeps
    it and would flip the declaration. The result is empty when the queryset isn't reversed.
    """
    if queryset.query.standard_ordering:
        return ""

    _source, location = _queryset_layer_source(model, viewset, lambda layer: not layer.query.standard_ordering)
    return f" Remove the `.reverse()` from {location} as well, because DRF's `order_by()` keeps it."


def _applied_viewset_ordering(model, viewset, ordering):
    """
    The viewset's declared ``ordering`` as a list request gets it.

    ``VuedaOrderingFilter`` applies the viewset's ``nulls_ordering`` to it first. DRF's own
    ``OrderingFilter`` doesn't, so the ordering is used as declared on a viewset without the VUEDA
    backend.
    """
    from vueda.core.filters import VuedaOrderingFilter

    filter_backends = getattr(viewset, "filter_backends", ())
    if any(isinstance(backend, type) and issubclass(backend, VuedaOrderingFilter) for backend in filter_backends):
        return VuedaOrderingFilter.apply_nulls_ordering(ordering, viewset, model)

    return ordering


def _checked_list_queryset(model, viewset):
    """
    The viewset's list queryset (see ``_list_queryset``), checked for a query that Django rejects, as
    ``(queryset, errors)``.

    A ``FieldError`` while ``get_queryset()`` builds the queryset, or while an ordered queryset is
    compiled, is reported with Django's own message, and the queryset is then ``None``. The queryset is
    also ``None``, with no errors, when it can't be built at check time. The default manager's own
    rejected query is ``vueda_info.E015``'s to report, once for the model, so it isn't repeated here
    for every viewset that starts from it. A different error is the viewset's own.
    """

    def rejected_query_errors(source, error):
        if _rejection_key(error) == _default_manager_rejection(model):
            return []

        return [
            Error(
                f"{source} builds a query that Django rejects: {error}",
                hint=(
                    f"Fix the query that {viewset.__name__} lists from. Django raises this `FieldError` when it "
                    "builds or runs the query, so the check reports it at startup."
                ),
                obj=viewset,
                id="vueda_info.E010",
            )
        ]

    try:
        queryset = _list_queryset(viewset)
    except FieldError as error:
        # The class-level `queryset` raises the same error when the failure is in it, such as a manager
        # whose own query Django rejects. `get_queryset()` is the source otherwise.
        try:
            _as_queryset(getattr(viewset, "queryset", None))
        except FieldError as class_error:
            if _rejection_key(class_error) == _rejection_key(error):
                return None, rejected_query_errors(f"{viewset.__name__}.queryset", error)
        except Exception:
            pass
        return None, rejected_query_errors(f"{viewset.__name__}.get_queryset()", error)

    if not isinstance(queryset, QuerySet):
        # Nothing to read, such as a `RawQuerySet`, whose raw SQL has no ordering terms or flags.
        return None, []

    if not queryset_explicit_ordering(queryset):
        return queryset, []

    try:
        queryset.query.sql_with_params()
    except FieldError as error:
        return None, rejected_query_errors(f"The list queryset of {viewset.__name__}", error)
    except Exception:
        # A query that can't be compiled for another reason, such as an empty `none()` queryset, says
        # nothing about whether its ordering resolves.
        pass

    return queryset, []


def _validate_queryset_ordering(model, viewset):
    """
    Report a viewset whose list queryset orders the rows in a way that breaks one of three rules.

    The list queryset is what ``get_queryset()`` returns, built without a request (see
    ``_list_queryset``). Its ordering may come from ``get_queryset()``, from the class-level
    ``queryset``, from a custom QuerySet method, or from the model's default manager. This reads the
    ordering that the queryset carries, not the call that put it there. A ``get_queryset()`` that
    needs the request falls back to the class-level ``queryset``. An ordering that varies by request
    is out of reach of any startup check, and the documentation says so (see the "Queryset Ordering"
    section of ``docs/core-concepts/filtering-and-ordering-semantics.md``).

    1. **The metadata must not lie.** With no ``ordering`` on the viewset, DRF applies no ordering,
       so the rows arrive in the queryset's order while ``model_ordering.default`` reports the model's
       ``Meta.ordering``. A ``Meta.ordering`` that names a different order is reported. An empty
       default makes no claim, so it can't lie.
    2. **Declare what can be declared.** An ordering made only of fields belongs in the viewset's
       ``ordering``, where ``model_ordering.default`` can report it. An ordering that names an
       annotation is exempt, because a declaration can't always hold it: ``Meta.ordering`` can't name
       an annotation, and an aggregate has to be annotated before any ordering can sort by it. A
       fields-only ordering from the default manager is ``vueda_info.E015``'s to report, once for the
       model, so it isn't repeated here for every viewset.
    3. **No dead ``order_by()``.** With an ``ordering`` on the viewset, DRF replaces the queryset's
       ordering on every list request. A queryset ordering that differs reaches no response, and it
       reads as if it were the list's order. An ordering from the default manager is exempt, because
       it still sorts every other query of the model.

    A list queryset that Django rejects is reported first, with Django's own ``FieldError`` message.
    That is a ``FieldError`` while ``get_queryset()`` builds it, or while an ordered queryset is
    compiled.

    A viewset without an ordering backend in ``filter_backends`` is judged no further (see
    ``_has_ordering_backend``). Nothing applies its declared ``ordering``, so the rules can't judge it.

    A ``.reverse()`` on a viewset that a client can sort is reported next (see
    ``_reversed_list_queryset_error``). It falls outside the three rules, because it flips every sort
    that a client asks for, not only the default. A grouped list queryset that drops ``Meta.ordering``
    is reported under rule 1 (see ``_grouped_list_queryset_error``).

    The comparison includes nulls placement. A declared ``ordering`` has the viewset's
    ``nulls_ordering`` applied first, the same way ``VuedaOrderingFilter`` applies it on a list
    request. ``Meta.ordering`` does not, because the filter never sees it.

    An ordering that either side of the comparison has no single path for — ``"?"``, a multi-column
    expression — is not judged, since there is nothing to compare it against with any confidence.
    """

    if viewset is None:
        return []

    queryset, rejected_errors = _checked_list_queryset(model, viewset)
    if queryset is None:
        return rejected_errors

    explicit_ordering = queryset_explicit_ordering(queryset)

    if not _has_ordering_backend(viewset):
        return []

    reversed_error = _reversed_list_queryset_error(model, viewset, queryset)
    if reversed_error is not None:
        return [reversed_error]

    if not explicit_ordering:
        # Nothing on the queryset to compare, unless grouping drops `Meta.ordering` (rule 1).
        grouped_error = _grouped_list_queryset_error(model, viewset, queryset)
        return [grouped_error] if grouped_error is not None else []

    manager_state = _default_manager_ordering_state(model)
    from_default_manager = manager_state is not None and manager_state == _ordering_state(queryset)
    source, location = _queryset_ordering_source(model, viewset, queryset, from_default_manager)

    queryset_terms = _comparable_ordering(model, explicit_ordering)
    if not queryset_terms:
        # Nothing there that can be compared.
        return []

    # A default manager's ordering is judged against `Meta.ordering`, as E015 judges it, so a transform
    # on the annotated `formatted_name` counts as an annotation there.
    uses_annotation = _orders_by_own_annotation(queryset, explicit_ordering, for_meta_ordering=from_default_manager)
    formatted_queryset_terms = _format_ordering_terms(queryset_terms)
    viewset_ordering = getattr(viewset, "ordering", None)
    # A `.reverse()` that gets here is on a viewset that can't be sorted. Declaring its order isn't
    # enough while it stays, because DRF's `order_by()` keeps it and would flip the declaration.
    reverse_note = _unsortable_reverse_note(model, viewset, queryset)

    # Rule 3: a declared `ordering` replaces the queryset's on every list request.
    if viewset_ordering:
        if from_default_manager:
            return []

        if isinstance(viewset_ordering, str):
            viewset_ordering = (viewset_ordering,)
        declared_terms = _comparable_ordering(model, _applied_viewset_ordering(model, viewset, viewset_ordering))
        if declared_terms is None or declared_terms == queryset_terms:
            return []

        message = (
            f"{source} orders by {formatted_queryset_terms}, which "
            f"{viewset.__name__}.ordering ({_format_ordering_terms(declared_terms)}) replaces on every list request."
        )
        hint = (
            f"Remove the `order_by()` from {location}, or make the two agree. DRF's ordering "
            f"backend applies {viewset.__name__}.ordering, so the queryset's ordering reaches no "
            "response and no metadata; leaving it in place reads as if it were the default order."
        )
        return [Error(message, hint=hint, obj=viewset, id="vueda_info.E010")]

    meta_terms = _comparable_ordering(model, model._meta.ordering)
    if meta_terms is None or meta_terms == queryset_terms:
        return []

    if uses_annotation:
        # Rule 2 exempts this ordering, so only rule 1 applies: it may stay unless it contradicts a
        # declared `Meta.ordering`.
        if not meta_terms:
            return []

        message = (
            f"{source} orders by {formatted_queryset_terms}, but the default ordering reported for "
            f"{viewset.__name__} comes from {model.__name__}.Meta.ordering ({_format_ordering_terms(meta_terms)}), "
            "which no list request here applies."
        )
        hint = (
            f"Declare {_ordering_declaration(queryset_terms)} on {viewset.__name__}, so the ordering DRF "
            "applies is the one `model_ordering.default` reports. Or "
            f"remove {model.__name__}.Meta.ordering, so that `model_ordering.default` makes no claim about the "
            "order. An ordering that names an annotation may stay in "
            f"{location} when no default ordering is declared."
        )
        return [Error(message, hint=hint, obj=viewset, id="vueda_info.E010")]

    if from_default_manager:
        # A fields-only ordering in the default manager: `vueda_info.E015` reports it once for the model.
        return []

    move_it = (
        f"Declare it as {_ordering_declaration(queryset_terms)} on {viewset.__name__} instead, so the "
        "ordering DRF applies is the one `model_ordering.default` reports"
    )

    if meta_terms:
        message = (
            f"{source} orders by {formatted_queryset_terms}, but the default ordering "
            f"reported for it comes from {model.__name__}.Meta.ordering ({_format_ordering_terms(meta_terms)}), "
            "which no list request here applies."
        )
        hint = (
            f"{move_it}. DRF's ordering backend reads a view's `ordering` and nothing else, so with "
            "none declared it applies no ordering and the queryset's own survives to the response — "
            f"while `model_ordering.default` falls back to {model.__name__}.Meta.ordering and "
            "describes a different order to every client. Dropping the `order_by()` is the other answer, "
            "and changes the list's order."
        )
    else:
        message = (
            f"{source} orders by {formatted_queryset_terms}, which neither "
            f"{viewset.__name__}.ordering nor {model.__name__}.Meta.ordering declares."
        )
        hint = (
            f"{move_it}. A list request arrives in the queryset's order, and DRF's ordering backend "
            "never sees that ordering, so `model_ordering.default` reports no default ordering at "
            f"all and a client can't show which column the rows are sorted by.{reverse_note}"
        )

    return [Error(message, hint=hint, obj=viewset, id="vueda_info.E010")]


def _validate_default_manager_ordering(model):
    """
    Report a default manager that orders every query of its model by fields alone, unless
    ``Meta.ordering`` already declares that order, or whose query Django can't compile.

    A model's default manager sorts every query that names no other manager: the admin, related
    lookups, and the expanded children that ``VuedaViewSet`` loads through ``_default_manager``. Django's
    declaration for that model-wide order is ``Meta.ordering``, which is what ``model_ordering.default``
    reads. So an ordering made only of fields belongs in ``Meta.ordering``, which is rule 2 of the
    ordering checks: declare what can be declared. A manager ordering that sorts the same way as
    ``Meta.ordering`` passes, compared the way ``vueda_info.E010`` compares orderings.
    ``model_ordering.default`` then describes the order that the manager applies.

    The manager is ``model._default_manager``, which Django resolves from ``Meta.default_manager_name``
    or else from the first manager declared on the model or its bases. Its attribute name doesn't
    matter, and any other manager is left alone: it orders only the code that names it, the same as
    a QuerySet method, and a viewset that starts from it is compared by ``vueda_info.E010``.

    An ordering that names an annotation that the manager adds is allowed, however simple or complex the
    annotation is. ``Meta.ordering`` cannot name an annotation, and an aggregate such as
    ``Count("items")`` there fails every query with a ``GROUP BY`` error, so the manager is the only
    place such an ordering can live. Django rejects an aggregate written straight into the manager's
    ``order_by()``, with a ``FieldError`` that says to annotate it, and that error is reported below.
    Plain-field tie-breakers alongside the annotation are allowed too, because a manager's
    ``order_by()`` replaces ``Meta.ordering`` entirely and the tie-breakers can't move there on their
    own. ``formatted_name`` doesn't count as such an annotation:
    ``FormattedNameManager`` adds it, and ``Meta.ordering`` can name it. Rule 1, that the metadata must
    not lie, is ``vueda_info.E010``'s to apply, for each viewset that falls back to ``Meta.ordering``.

    A manager that orders is also compiled with ``sql_with_params()``, which resolves every name in its
    query without touching the database. A manager builds its queryset only when code first uses it,
    and Django resolves an ``F()`` name or a transform only when a query runs, so nothing fails when
    the model is imported. A ``FieldError`` from building or compiling the query is reported with
    Django's own message, so a misspelling is a startup error rather than a failure on the first
    query. An unordered manager isn't compiled, because this check is about ordering.
    """
    manager = model._default_manager

    def rejected_query_error(error):
        return Error(
            f"{model.__name__}.{manager.name}, the default manager, builds a query that Django rejects: {error}",
            hint=(
                "Fix the manager's `get_queryset()`. A manager builds its queryset only when code first uses "
                f"it, so nothing fails when {model.__name__} is imported, and the first query of "
                f"{model.__name__} would raise this `FieldError`."
            ),
            obj=model,
            id="vueda_info.E015",
        )

    try:
        queryset = manager.all()
    except FieldError as error:
        return [rejected_query_error(error)]
    except Exception:
        # A manager that can't build a queryset without a request has nothing to read here.
        return []

    ordering = queryset_explicit_ordering(queryset)
    if not ordering:
        return []

    try:
        queryset.query.sql_with_params()
    except FieldError as error:
        return [rejected_query_error(error)]
    except Exception:
        # A query that can't be compiled for another reason, such as an empty `none()` queryset, says
        # nothing about whether the ordering names resolve. The ordering is still checked below.
        pass

    if _orders_by_own_annotation(queryset, ordering, for_meta_ordering=True):
        return []

    terms = _comparable_ordering(model, ordering)
    if not terms:
        # An ordering with no single column per term, such as `"?"`, has nothing to compare.
        return []

    if terms == _comparable_ordering(model, model._meta.ordering):
        # `model_ordering.default` reads `Meta.ordering`, so it already describes this order.
        return []

    return [
        Error(
            f"{model.__name__}.{manager.name}, the default manager, orders every query of {model.__name__} "
            f"by {_format_ordering_terms(terms)}, which `model_ordering.default` never reports.",
            hint=(
                f"Declare the ordering as {model.__name__}.Meta.ordering and remove the `order_by()` or "
                "`.reverse()` from the manager. `Meta.ordering` is the model-wide default that Django, DRF, and "
                "`model_ordering.default` all read. A default manager may keep an ordering that names "
                "an annotation that it adds, since `Meta.ordering` can't name one."
            ),
            obj=model,
            id="vueda_info.E015",
        )
    ]


def check_ordering_configuration(app_configs, **kwargs):
    """
    Report viewset and model ordering that model info cannot describe (``vueda_info.E006``, ``E007``,
    ``E010``, ``E015``).
    """
    from vueda.info.registration import get_all_registrations

    errors = []
    models_with_manager_checked = set()

    # Per registration rather than per model: the declarations being checked live on the viewset, and
    # two viewsets on the same model can declare different orderings. Only the default manager belongs
    # to the model, so it is checked once however many viewsets the model has.
    for _key, registration in get_all_registrations().items():
        model = registration["serializer"].Meta.model
        if model not in models_with_manager_checked:
            models_with_manager_checked.add(model)
            errors.extend(_validate_default_manager_ordering(model))

        errors.extend(_validate_ordering_declarations(model, registration["viewset"]))
        errors.extend(_validate_queryset_ordering(model, registration["viewset"]))
        errors.extend(_validate_nulls_ordering(model, registration["viewset"]))

    return errors


_LOOKUP_FILTER_USE = (
    "For a model with a custom lookup field, the client's delete, action, and transition pages load their rows "
    "through that filter."
)


def _meta_fields_name_lookup(filterset_class):
    """
    Return whether the ``Meta`` options of ``filterset_class`` ask for a filter named ``lookup`` on a model field.

    ``Meta.fields`` asks for the filters that it names. ``Meta.fields = "__all__"`` and a ``Meta.exclude`` without
    ``Meta.fields`` ask for a filter on every model field that they do not exclude. django-filter gives such a filter
    the name of a declared filter, so the declared filter replaces it.
    """
    from django_filters.utils import get_model_field

    model = filterset_class._meta.model
    if model is None or (filterset_class._meta.fields is None and filterset_class._meta.exclude is None):
        return False
    return any(
        get_model_field(model, field_name) is not None
        and any(filterset_class.get_filter_name(field_name, lookup_expr) == "lookup" for lookup_expr in lookups)
        for field_name, lookups in filterset_class.get_fields().items()
    )


def _lookup_filter_conflict(filterset_class, filterset):
    """
    Return the message and hint of the E018 error for ``filterset_class``.

    The result is ``None`` when the ``lookup`` filter of ``filterset_class`` is the lookup value filter that
    ``LookupInFilterSet`` adds.
    """
    from vueda.core.filters import LookupInFilter

    name = filterset_class.__name__
    lookup_filter = filterset.filters.get("lookup")
    if lookup_filter is None:
        return (
            f"{name} removes the lookup value filter 'lookup' that LookupInFilterSet adds. {_LOOKUP_FILTER_USE}",
            "Remove the 'lookup = None' declaration so that the subclass keeps the inherited filter.",
        )
    if not isinstance(lookup_filter, LookupInFilter):
        return (
            f"{name} declares its own 'lookup' filter, which replaces the lookup value filter that LookupInFilterSet "
            f"adds. {_LOOKUP_FILTER_USE}",
            "Rename the filter so that query parameter 'lookup' keeps matching lookup values.",
        )
    if not _meta_fields_name_lookup(filterset_class):
        return None
    meta = filterset_class._meta
    if isinstance(meta.fields, (list, tuple, dict)):
        setting = "Meta.fields names model field 'lookup'"
        hint = "Remove 'lookup' from Meta.fields, and declare that field's filter under another name."
    else:
        setting = (
            "Meta.fields = '__all__' includes model field 'lookup'"
            if meta.fields is not None
            else "Meta.exclude leaves model field 'lookup' in"
        )
        hint = "Add 'lookup' to Meta.exclude, and declare that field's filter under another name."
    return (
        f"{name}.{setting}, but the lookup value filter that LookupInFilterSet adds already uses the name 'lookup'. "
        f"{_LOOKUP_FILTER_USE}",
        hint,
    )


def check_filter_query_param_configuration(app_configs, **kwargs):
    """
    Report filtersets whose filters bind the same public query parameter (``vueda_info.E012``).

    Also report a subclass of :class:`~vueda.core.filters.LookupInFilterSet`, such as a ``VuedaFilterSet``
    subclass, that does not keep the lookup value filter ``lookup`` that ``LookupInFilterSet`` adds
    (``vueda_info.E018``). A subclass loses the filter when it declares its own ``lookup`` filter, or
    removes the filter with ``lookup = None``. It also loses the filter when its ``Meta`` options ask for a
    filter on a model field named ``lookup``.
    """
    from django_filters.filterset import BaseFilterSet

    from vueda.core.filters import LookupInFilterSet
    from vueda.core.viewsets import iter_filterset_query_param_names
    from vueda.info.registration import get_all_registrations

    errors = []
    for registration in get_all_registrations().values():
        viewset = registration["viewset"]
        filterset_class = getattr(viewset, "filterset_class", None)
        if filterset_class is None:
            continue

        # Only the declared filters are needed. Custom constructors can query tables that do not
        # exist before migrations, so build the instance copy through django-filter's base initializer.
        model = filterset_class._meta.model or registration["serializer"].Meta.model
        queryset = model._default_manager.none()
        filterset = filterset_class.__new__(filterset_class)
        BaseFilterSet.__init__(filterset, queryset=queryset)

        conflict = (
            _lookup_filter_conflict(filterset_class, filterset)
            if issubclass(filterset_class, LookupInFilterSet)
            else None
        )
        if conflict is not None:
            message, hint = conflict
            errors.append(Error(message, hint=hint, obj=viewset, id="vueda_info.E018"))

        owners = {}
        for param_name, filter_name in iter_filterset_query_param_names(filterset):
            owners.setdefault(param_name, set()).add(filter_name)

        for param_name, filter_names in sorted(owners.items()):
            if len(filter_names) == 1:
                continue
            names = ", ".join(f"'{name}'" for name in sorted(filter_names))
            errors.append(
                Error(
                    f"{filterset_class.__name__} filters {names} all accept query parameter '{param_name}'.",
                    hint="Rename or remove a filter so each query parameter belongs to one filter.",
                    obj=viewset,
                    id="vueda_info.E012",
                )
            )

    return errors


def _filters_across_rows(queryset):
    """
    Whether a queryset filters on a value computed across rows: an aggregate, which Django compiles
    to ``HAVING``, or a window function, which it compiles to ``QUALIFY``. Such a filter depends on
    which rows the query holds, so it gives a different answer inside a search subquery that holds
    only the matching related rows.
    """
    where = queryset.query.where
    return where.contains_aggregate or where.contains_over_clause


def _names_nothing_on(search_queryset, path):
    """Whether a search path starts with a name that is neither a field of the model nor an annotation
    of the search queryset."""
    name = path.split(LOOKUP_SEP)[0]
    if name == PK_ALIAS or name in search_queryset.query.annotations:
        return False
    try:
        search_queryset.model._meta.get_field(name)
    except FieldDoesNotExist:
        return True
    return False


def _search_queryset_source(viewset, model, from_hook):
    return f"{viewset.__name__}.get_search_queryset()" if from_hook else f"{model.__name__}'s default manager"


def _unresolved_search_field_error(viewset, model, path, from_hook):
    name = viewset.__name__
    source = _search_queryset_source(viewset, model, from_hook)
    message = (
        f"{name}.search_fields names '{path}', which is neither a field of {model.__name__} nor an annotation "
        f"of {source}. {name}.search_fields reach through a multi-valued relation (a reverse foreign key or a "
        f"many-to-many), so the search matches inside a subquery built from {source}, and a search request "
        "fails with a FieldError."
    )
    if from_hook:
        hint = f"Add the '{path}' annotation to {name}.get_search_queryset()."
    else:
        hint = (
            f"If '{path}' names an annotation {name}.get_queryset() adds, define {name}.get_search_queryset() "
            f"returning a {model.__name__} queryset with the same annotation and no filters."
        )
    return Error(message, hint=hint, obj=viewset, id="vueda_info.E014")


def _search_queryset_filter_error(viewset):
    name = viewset.__name__
    message = (
        f"{name}.get_search_queryset() filters on an aggregate or a window function, and {name}.search_fields "
        "reach through a multi-valued relation (a reverse foreign key or a many-to-many). The search matches "
        "inside a subquery that holds only the matching related rows, where that filter gives a different "
        "answer, so the search drops objects that match."
    )
    hint = (
        "Remove that filter from get_search_queryset(). The viewset's queryset applies its filters outside the "
        "subquery, where they see every related row."
    )
    return Error(message, hint=hint, obj=viewset, id="vueda_info.E014")


def _validate_search_queryset(model, viewset):
    """
    Report a viewset whose search through a multi-valued relation can't match against its search
    queryset. See ``VuedaSearchFilterBackend.get_search_queryset``.

    The search queryset is what ``get_search_queryset()`` returns when the viewset defines one, and
    the model's default manager otherwise. The check reports two problems with it:

    - A ``search_fields`` entry that names neither a model field nor an annotation of the search
      queryset, typically an annotation only the viewset's ``get_queryset()`` adds. A search request
      fails with a ``FieldError`` on it.
    - A ``get_search_queryset()`` that filters on an aggregate or a window function, which drops
      objects that match.

    A ``get_search_queryset()`` that can't be built outside a request, such as one that reads
    ``self.request``, is skipped, and so is a relation path that names no field.
    """
    from vueda.core.filters import VuedaSearchFilterBackend

    if viewset is None:
        return []

    search_fields = getattr(viewset, "search_fields", None)
    backend_class = next(
        (backend for backend in viewset.filter_backends if issubclass(backend, VuedaSearchFilterBackend)), None
    )
    if not search_fields or backend_class is None:
        return []

    try:
        view = viewset()
        get_search_queryset = getattr(view, "get_search_queryset", None)
        from_hook = get_search_queryset is not None
        search_queryset = get_search_queryset() if from_hook else model._default_manager.all()

        backend = backend_class()
        paths = [backend.search_field_path(field) for field in search_fields]
        unresolved = [path for path in paths if _names_nothing_on(search_queryset, path)]
        multi_valued = backend.must_call_distinct(search_queryset, [path for path in paths if path not in unresolved])
    except Exception:
        # A queryset or a field path that can't be resolved here is unknown to this check, not its business.
        return []

    # A search that follows only foreign keys matches against the viewset's queryset itself, where the
    # viewset's own annotations resolve, so only a multi-valued search reads the search queryset.
    if not multi_valued:
        return []

    errors = [_unresolved_search_field_error(viewset, model, path, from_hook) for path in unresolved]
    if from_hook and _filters_across_rows(search_queryset):
        errors.append(_search_queryset_filter_error(viewset))
    return errors


def check_search_queryset_configuration(app_configs, **kwargs):
    """Report viewsets whose multi-valued search cannot run against the search queryset (``vueda_info.E014``)."""
    from vueda.info.registration import get_all_registrations

    errors = []
    for registration in get_all_registrations().values():
        model = registration["serializer"].Meta.model
        errors.extend(_validate_search_queryset(model, registration["viewset"]))

    return errors


def _column_totals_error(viewset, message, hint):
    return Error(message, hint=hint, obj=viewset, id="vueda_info.E013")


def _django_alias_problem(name):
    """
    What Django makes of ``name`` as a column alias: ``(error, deprecation)``, either may be None.

    Asked of Django rather than restated here, so the two can never disagree and a project is held
    to the rule its own Django enforces. The blocklist has grown across releases, and a percent sign
    is currently a deprecation that becomes an error in Django 7.0 -- restating either would mean
    keeping a copy in step with a rule that is still moving.

    ``check_alias`` reports both outcomes the way the ORM does, by raising and by warning, so both
    are collected here rather than only the one that stops a request.
    """
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            Query(None).check_alias(name)
        except ValueError as err:
            return str(err), None
    deprecation = next(
        (
            str(entry.message)
            for entry in caught
            if issubclass(entry.category, DeprecationWarning | PendingDeprecationWarning)
        ),
        None,
    )
    return None, deprecation


def _validate_column_total_name(viewset, name):
    """
    Report a ``column_totals`` key a client could not ask for, or the database could not be handed.

    The key is the name a client sends in the column totals query parameter and the alias
    ``queryset.aggregate()`` is called with, so it has to survive both. Django answers for the
    alias; see ``COLUMN_TOTAL_SEPARATOR_PATTERN`` for what the query parameter adds.

    A name Django only deprecates is reported as ``vueda_info.W002`` rather than an error, so a
    project keeps the behaviour its Django gives it today and hears about the upgrade that ends it.
    """
    if not isinstance(name, str):
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals declares a total named {name!r}, which is not a string.",
                hint=(
                    "A total's name is sent by a client, handed to `aggregate()` as an alias, and returned as a "
                    'JSON key, so it has to be text, e.g. `{"product_price": "product_option__price"}`.'
                ),
            )
        ]

    if not name:
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals declares a total with an empty name.",
                hint=(
                    "The column totals query parameter drops empty values, so an empty name is a total no "
                    "client could ask for. Name the total after the column it belongs under, e.g. "
                    '`{"product_price": "product_option__price"}`.'
                ),
            )
        ]

    if name in WILDCARD_VALUES:
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals declares a total named '{name}', which is a wildcard value.",
                hint=(
                    f"{', '.join(sorted(WILDCARD_VALUES))} are reserved: a client sends one of them to request "
                    "every declared total, so a total of that name could never be asked for on its own. Name "
                    "the total after the column it belongs under."
                ),
            )
        ]

    if COLUMN_TOTAL_SEPARATOR_PATTERN.search(name):
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals declares a total named {name!r}, which contains a comma.",
                hint=(
                    "The column totals query parameter separates the names it carries with commas, so a name "
                    "containing one is split into pieces that match no declared total and can never be "
                    "requested. Name the total after the column it belongs under."
                ),
            )
        ]

    error, deprecation = _django_alias_problem(name)
    if error:
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals declares a total named {name!r}, which Django will not accept "
                "as a column alias.",
                hint=(
                    f"{error} The name is handed to `aggregate()` as the alias the total comes back under, so "
                    'anything `aggregate()` refuses fails the request, e.g. `{"product_price": '
                    '"product_option__price"}`.'
                ),
            )
        ]

    if deprecation:
        # RemovedInDjango70Warning: when Django folds the percent sign into its own blocklist this
        # becomes unreachable, because `check_alias` will raise instead of warn. Remove it then.
        return [
            CheckWarning(
                f"{viewset.__name__}.column_totals declares a total named {name!r}, which Django deprecates as a "
                "column alias.",
                hint=(
                    f"{deprecation} It still works, and VUEDA still accepts it, but the Django release that "
                    "removes it will turn every list request asking for this total into a server error. Rename "
                    "the total before then."
                ),
                obj=viewset,
                id="vueda_info.W002",
            )
        ]

    return []


def _validate_column_total_path(model, viewset, name, path, query):
    """
    Report a ``column_totals`` value that can't be summed as declared.

    ``query`` is the query behind the viewset's own queryset, from :func:`_queryset_query`. A path
    naming one of its annotations is accepted and checked no further: there is no model field behind
    it to read a type from, and ``aggregate()`` resolves it perfectly well. This is the same allowance
    ordering makes for the same reason (see :func:`_validate_ordering_declarations`), so the two
    declarations accept the same paths.

    A path may end in one or more transforms, such as ``hours__ceil`` when a project registers
    ``Ceil`` on ``DecimalField``, or ``launched__year`` on an annotation. The transforms are resolved
    the way Django resolves them, and the type check reads the output of the last one. Whether the sum
    means something is the project's to judge.

    Four ways it can fail, each with its own answer:

    - It applies something to an annotation that is not a transform Django can apply, such as a
      misspelled ``launched__yaer``. An annotation whose own type Django can't determine takes no
      transform at all, and gets a message of its own. A list request asking for either raises
      ``FieldError``.
    - It doesn't name a field on the model, walking ``__`` through relations the way the ORM does,
      and isn't one of those annotations either. ``queryset.aggregate()`` raises ``FieldError`` on
      the first list request that asks for it.
    - It reaches through a relation that can match more than one related row. This one is the
      reason a declaration is validated at all rather than left to fail at request time: such a
      join adds a row per related object, which inflates *every* total computed in the same
      ``aggregate()`` call. Ask for a good total alongside a bad one and the good one comes back
      wrong, with nothing to say so. Supporting totals across those relations needs a different
      aggregation design than one ``aggregate()`` call, so they are refused here.
    - It lands on something ``Sum`` means nothing for -- a relation itself, or a column or transform
      output that isn't numeric or a duration.
    """
    if not isinstance(path, str) or not path:
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals['{name}'] is {path!r}, not a field path.",
                hint=(
                    "Declare each total as a mapping entry of client-facing column name -> ORM field path, "
                    'e.g. `column_totals = {"product_price": "product_option__price"}`.'
                ),
            )
        ]

    if path in query.annotations:
        # An annotation the viewset's own `get_queryset` adds. `aggregate()` resolves it like any
        # other expression, and there is no model field behind it to check a type or a join against,
        # so the rest of this function has nothing to say about it. What it sums is the project's
        # own to get right, the same as for an annotation named in `ordering_fields`.
        return []

    # The `FieldError` message Django raises for a path it can't resolve, which is what a list request
    # asking for the total fails with. The check reports Django's own words for it.
    annotation_name = path_annotation_name(query.annotations, path)
    if annotation_name is not None:
        # Transforms on an annotation. There is still no join to check, but the transforms have to
        # resolve, and their output has to be something `Sum` means something for.
        try:
            field = annotation_path_field(query, path)
        except FieldDoesNotExist as error:
            if annotation_path_output_field(query, annotation_name) is None:
                # The annotation itself has no type Django can determine, such as a `Coalesce` over
                # mixed types, so no transform can be looked up for it, however it is spelled.
                hint = (
                    "Give the annotation's expression an `output_field`, e.g. "
                    "`Coalesce(..., output_field=DateTimeField())`. A list request asking for this total "
                    "raises `FieldError`."
                )
            else:
                hint = (
                    "Check the spelling. A transform that isn't built in has to be registered first, e.g. "
                    "`DecimalField.register_lookup(Ceil)`. A list request asking for this total raises "
                    "`FieldError`."
                )
            return [
                _column_totals_error(
                    viewset,
                    f"{viewset.__name__}.column_totals['{name}'] is '{path}', but Django can't resolve it: "
                    f"{_as_sentence(str(error))}",
                    hint=hint,
                )
            ]

        # An annotation belongs to the rows being totalled, so it joins nothing of its own here.
        multiplies_rows = False
    else:
        try:
            field = query_path_field(model, path)
        except FieldDoesNotExist as error:
            return [
                _column_totals_error(
                    viewset,
                    f"{viewset.__name__}.column_totals['{name}'] is '{path}', but Django can't resolve it: "
                    f"{_as_sentence(str(error))}",
                    hint=(
                        f"Point it at a column on {model.__name__}, at one reached through its relations with "
                        "`__`, or at an annotation the viewset's own `get_queryset` adds. Where the value needs "
                        "a join or an aggregate, model it as a database view (a `managed = False` model related "
                        "by `OneToOneField`) and total a real column on that view. A list request asking for "
                        "this total raises `FieldError` from `queryset.aggregate()`."
                    ),
                )
            ]
        multiplies_rows = query_path_multiplies_rows(model, path)

    if multiplies_rows:
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals['{name}'] is '{path}', which reaches through a relation "
                "that can match more than one row.",
                hint=(
                    "Totals over real columns are computed in one `aggregate()` call, so a reverse foreign key, "
                    "a many-to-many, or a GenericRelation joins a row per related object and inflates every "
                    "one of them, not only this one -- a correctly declared total requested alongside this one "
                    "comes back wrong. Point it at a column on this model, or at one reached through "
                    "single-valued relations (a forward foreign key or a one-to-one, nullable or not)."
                ),
            )
        ]

    if field.is_relation:
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals['{name}'] is '{path}', which names a relation rather than a column.",
                hint=(
                    "Add the column to sum to the end of the path, e.g. "
                    f"'{path}__<field>'. Every total is a `Sum`, and there is nothing to sum here."
                ),
            )
        ]

    internal_type = field.get_internal_type()
    if internal_type not in SUMMABLE_INTERNAL_TYPES:
        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals['{name}'] is '{path}', which is a {internal_type} and "
                "cannot be summed.",
                hint=(
                    "Every total is a `Sum`, so it needs a numeric column or a DurationField: "
                    f"{', '.join(sorted(SUMMABLE_INTERNAL_TYPES))}. A list request asking for this total "
                    "fails in the database."
                ),
            )
        ]

    return []


def _validate_column_totals(model, viewset):
    """
    Report a viewset's ``column_totals`` declaration that no ``list`` request could honor.

    Nothing else catches these. A bad path or an unsummable column raises in the database, but only
    for the request that asks for that total -- and since totals are opt-in, that may be no request
    at all for a long time. A path through a multi-valued relation raises nothing ever and silently
    returns wrong numbers, for every total computed alongside it.

    Note that ``manage.py check`` has to be run for any of this to be reported: Django does not run
    system checks when starting a WSGI application, so a deployment that never invokes the command
    still ships whatever it declared. See
    https://docs.djangoproject.com/en/5.2/topics/checks/ for when checks do and don't run.
    """
    if viewset is None:
        return []

    column_totals = getattr(viewset, "column_totals", None)
    if not column_totals:
        # Not declared, or declared empty -- in any shape. An empty declaration offers no totals,
        # which is exactly what it says.
        return []

    if not isinstance(column_totals, dict):
        if isinstance(column_totals, (list, tuple)) and all(isinstance(entry, str) for entry in column_totals):
            as_mapping = ", ".join(f"{entry!r}: {entry!r}" for entry in column_totals)
            hint = (
                "`column_totals` is a mapping of client-facing column name -> ORM field path. Rewrite the "
                "list as one, naming each total after the column it renders under: "
                f"`column_totals = {{{as_mapping}}}`. Under the list form the ORM path doubled as the "
                "response key, so a total only reached a column when the two happened to be spelled the same."
            )
        else:
            hint = (
                "Declare it as a mapping of client-facing column name -> ORM field path, e.g. "
                '`column_totals = {"product_price": "product_option__price"}`.'
            )

        return [
            _column_totals_error(
                viewset,
                f"{viewset.__name__}.column_totals is a {type(column_totals).__name__}, not a dict.",
                hint=hint,
            )
        ]

    # `None` means the queryset could not be built here -- a `get_queryset` that reaches for
    # `self.request`, most often -- so there is no telling an annotation from a stale path. Ordering
    # skips its whole check in that case; here only the path half depends on it, so the names are
    # still checked and the paths are left alone.
    query = _queryset_query(viewset)

    errors = []
    for name, path in column_totals.items():
        name_messages = _validate_column_total_name(viewset, name)
        errors.extend(name_messages)
        # An unusable name has no total to speak of, so its path is not reported on top of it; the
        # one fix brings both back into scope. A name Django only deprecates still works today, so
        # its path is checked as usual -- the warning is about an upgrade, not about this total
        # being broken now.
        if query is not None and not any(isinstance(message, Error) for message in name_messages):
            errors.extend(_validate_column_total_path(model, viewset, name, path, query))

    return errors


def check_column_totals_configuration(app_configs, **kwargs):
    """Report viewsets whose ``column_totals`` declaration or total names are invalid (``vueda_info.E013``,
    ``W002``)."""
    from vueda.info.registration import get_all_registrations

    errors = []

    # Registered viewsets, which is every viewset with a metadata surface: the registry holds one
    # per model and a second registration for the same model raises at startup, so there is no
    # "other" viewset for a model to miss here. A second surface over the same data is a proxy
    # model, which registers in its own right and comes back around through this loop.
    #
    # A viewset routed without being registered is the one thing outside this boundary, and nothing
    # can widen it -- an unregistered viewset is not discoverable from here. It matters more for
    # totals than for the ordering checks beside it, where a stale declaration raises at request
    # time: a `column_totals` path through a reverse foreign key or a many-to-many raises nothing,
    # ever, and silently inflates every total computed beside it. The guide says so.
    for _key, registration in get_all_registrations().items():
        model = registration["serializer"].Meta.model
        errors.extend(_validate_column_totals(model, registration["viewset"]))

    return errors


class _CheckContextView:
    """Minimal stand-in for a DRF view, so a canonical serializer that reads
    ``self.context["view"]`` while building its fields can still be introspected outside of any
    request. This check runs through ``manage.py check``, not a request, so there is no real view to
    supply here. ``action = None`` matches no action that a serializer might special-case, which is
    the least surprising default -- no field gets excluded that a plain "list"/"retrieve" response
    wouldn't also include.
    """

    action = None


def _get_field_model_info_corrected_fields(serializer_class, serializer_instance):
    """
    Build the model_fields metadata dict a real /info/ request would see for this serializer,
    including whatever get_field_model_info corrects -- so the check can tell a field the
    developer has already described (its real type_db/type_model filled in) from one that is
    still genuinely unresolved. Never raises: this feeds an advisory check, so a serializer this
    cannot safely introspect just yields no corrections rather than blocking manage.py check.
    """
    from vueda.info.serializers import ModelInfoSerializer

    try:
        fields = ModelInfoSerializer().get_model_fields_data(serializer_class, context={"view": _CheckContextView()})
        get_field_model_info = getattr(serializer_instance, "get_field_model_info", None)
        if get_field_model_info is not None:
            fields = get_field_model_info(fields)
        return fields
    except Exception:
        return {}


def _validate_field_source_resolution(serializer_class, model):
    from vueda.info.field_resolution import resolve_serializer_field_model_field

    warnings = []
    try:
        serializer_instance = serializer_class(context={"view": _CheckContextView()})
        fields = serializer_instance.get_fields()
    except Exception:
        # Advisory only: a canonical serializer this check cannot safely introspect outside a
        # request must not prevent manage.py check, or any other command, from completing.
        return warnings

    corrected_fields = None

    for field_name, field in fields.items():
        _model_field, unresolved_path = resolve_serializer_field_model_field(model, field_name, field)
        if unresolved_path is None:
            continue

        # A lookup_expression is fed straight to models.F() for queryset annotation and to Django
        # admin's lookup_field(); neither can reach a @property or method, so it has no legitimate
        # non-model-backed reading the way a field's source= does -- get_field_model_info only
        # corrects the metadata dict, it cannot fix what those runtime consumers will also break.
        # A field with its own source reads that path, not the lookup expression. A
        # FormattedNameField under another name reads formatted_name's lookup expression.
        resolved_name = field_name
        if isinstance(field, FormattedNameField) and field.source in (None, FORMATTED_NAME):
            resolved_name = FORMATTED_NAME
        is_lookup_expression = field.source in (None, field_name, resolved_name) and isinstance(
            getattr(model, f"{resolved_name}_lookup_expression", None), str
        )

        if not is_lookup_expression:
            if corrected_fields is None:
                corrected_fields = _get_field_model_info_corrected_fields(serializer_class, serializer_instance)
            corrected = corrected_fields.get(field_name) or {}
            if corrected.get("type_db") is not None or corrected.get("type_model") is not None:
                continue

        if is_lookup_expression:
            hint = (
                f"'{unresolved_path}' did not resolve to a model field. formatted_name_lookup_expression is "
                "used for queryset annotation and Django admin field lookups, both DB-level operations, so it "
                "must name a real field path. Fix the model's lookup expression."
            )
        else:
            hint = (
                f"'{unresolved_path}' did not resolve to a model field. If {field_name} is genuinely not "
                "model-backed, override get_field_model_info to correct its model_fields metadata. "
                "Otherwise, fix the field's source=."
            )

        warnings.append(
            CheckWarning(
                f"{serializer_class.__name__}.{field_name} does not resolve to a field on {model.__name__}.",
                hint=hint,
                obj=serializer_class,
                id="vueda_info.W001",
            )
        )
    return warnings


def check_field_source_resolution(app_configs, **kwargs):
    """Warn about serializer fields whose ``source`` model info cannot resolve to a model field
    (``vueda_info.W001``)."""
    from vueda.info.registration import get_all_registrations

    warnings = []
    checked = set()

    for _key, registration in get_all_registrations().items():
        serializer_class = registration["serializer"]
        model = serializer_class.Meta.model
        if serializer_class not in checked:
            checked.add(serializer_class)
            warnings.extend(_validate_field_source_resolution(serializer_class, model))

    return warnings


def _is_unique_field(model, field):
    """
    Return whether every row of ``model`` holds a different value in ``field``.

    The field is unique when it declares ``unique=True``. It is also unique when a ``UniqueConstraint``
    names that field alone and has no condition and no expressions.
    """
    if field.unique:
        return True
    return any(tuple(constraint.fields) == (field.name,) for constraint in model._meta.total_unique_constraints)


def _validate_lookup_field(viewset, serializer_class, model):
    """
    Report a viewset ``lookup_field`` that cannot identify exactly one row of ``model``.

    The lookup field's value is the lookup value in the viewset's detail URLs, so it has to name a
    unique concrete field that rejects null. A field that holds text also has to reject an empty
    string. The client reads that value from each row, so the canonical serializer has to return the
    field under the same name. A lookup field that names the
    primary key passes: the primary key is unique and non-null, and
    :func:`_validate_primary_key_returned` checks that the serializer returns it.
    """
    from vueda.info.registration import viewset_lookup_field

    lookup_field = viewset_lookup_field(viewset, model)
    if lookup_field == model._meta.pk.name:
        return []

    label = f"{viewset.__name__}.lookup_field"
    try:
        field = model._meta.get_field(lookup_field)
    except FieldDoesNotExist:
        return [
            Error(
                f"{label} is '{lookup_field}', which is not a field of {model.__name__}.",
                hint="Set lookup_field to a unique field of the model, or remove it to use the primary key.",
                obj=viewset,
                id="vueda_info.E017",
            )
        ]
    if not field.concrete or not _is_unique_field(model, field):
        return [
            Error(
                f"{label} is '{lookup_field}', which is not a unique column of {model.__name__}, so one URL "
                "value can match several rows.",
                hint=(
                    "Declare the field with unique=True or a UniqueConstraint on that field alone, or set "
                    "lookup_field to a unique field."
                ),
                obj=viewset,
                id="vueda_info.E017",
            )
        ]
    if field.null:
        return [
            Error(
                f"{label} is '{lookup_field}', which allows null on {model.__name__}, so a row that holds null "
                "has no URL value.",
                hint="Declare the field with null=False, or set lookup_field to a field that always holds a value.",
                obj=viewset,
                id="vueda_info.E017",
            )
        ]
    if field.blank and field.empty_strings_allowed:
        return [
            Error(
                f"{label} is '{lookup_field}', which allows an empty string on {model.__name__}, so a row that "
                "holds an empty string has no URL value.",
                hint="Declare the field with blank=False, or set lookup_field to a field that always holds a value.",
                obj=viewset,
                id="vueda_info.E017",
            )
        ]

    errors = []
    try:
        serializer_fields = serializer_class(context={"view": _CheckContextView()}).get_fields()
    except Exception:
        # A canonical serializer this check cannot introspect outside a request must not prevent
        # manage.py check, or any other command, from completing.
        serializer_fields = None
    if serializer_fields is not None and lookup_field not in serializer_fields:
        errors.append(
            Error(
                f"{label} is '{lookup_field}', but {serializer_class.__name__} does not return that field, so the "
                "client cannot read an object's lookup value from its row.",
                hint=f"Add '{lookup_field}' to {serializer_class.__name__}.Meta.fields.",
                obj=viewset,
                id="vueda_info.E017",
            )
        )
    return errors


def _validate_lookup_filter_available(viewset, model):
    """
    Report a viewset with a custom ``lookup_field`` whose filterset has no ``lookup`` filter.

    A route carries lookup values. For a model whose lookup field is not its primary key, the
    client's delete, action, and transition pages need the primary keys that the loaded rows carry,
    and they load those rows through the ``lookup`` filter. A route of a model whose lookup field is
    its primary key already carries the primary keys, so that viewset needs no ``lookup`` filter.
    """
    from vueda.core.filters import LookupInFilterSet
    from vueda.info.registration import viewset_lookup_field

    if viewset_lookup_field(viewset, model) == model._meta.pk.name:
        return []
    filterset_class = getattr(viewset, "filterset_class", None)
    if filterset_class is not None and issubclass(filterset_class, LookupInFilterSet):
        return []
    filterset_text = (
        f"its filterset_class {filterset_class.__name__} does not extend LookupInFilterSet"
        if filterset_class is not None
        else "it declares no filterset_class"
    )
    return [
        Error(
            f"{viewset.__name__} has no 'lookup' filter, because {filterset_text}, so the client cannot load the "
            "rows that a route names.",
            hint="Set filterset_class to a VuedaFilterSet subclass, or add LookupInFilterSet to its bases.",
            obj=viewset,
            id="vueda_info.E017",
        )
    ]


def _validate_primary_key_returned(serializer_class, model):
    """
    Report a canonical serializer that does not return the primary key of ``model``.

    The client identifies each row by its primary key. It keys rows by that value and sends it in
    bulk bodies, update bodies, workflow requests, and live-update subscriptions. On a multi-table inheritance child,
    the serializer returns that value through the root model's primary key field, such as ``id``.
    """
    from vueda.info.field_resolution import primary_key_root_field
    from vueda.info.field_resolution import serializer_primary_key_field_name

    pk_name = primary_key_root_field(model).name
    try:
        serializer_fields = serializer_class(context={"view": _CheckContextView()}).get_fields()
    except Exception:
        # A canonical serializer this check cannot introspect outside a request must not prevent
        # manage.py check, or any other command, from completing.
        return []
    if serializer_primary_key_field_name(model, serializer_fields) is not None:
        return []
    return [
        Error(
            f"{serializer_class.__name__} does not return '{pk_name}', the primary key of {model.__name__}, so "
            "the client cannot identify a row.",
            hint=f"Add '{pk_name}' to {serializer_class.__name__}.Meta.fields.",
            obj=serializer_class,
            id="vueda_info.E019",
        )
    ]


def check_lookup_field_configuration(app_configs, **kwargs):
    """
    Report registrations whose rows the client cannot address or identify.

    A registered viewset's ``lookup_field`` has to identify one object, and a viewset with a custom
    ``lookup_field`` needs a filterset that carries the ``lookup`` filter (``vueda_info.E017``). Each
    canonical serializer has to return the primary key (``vueda_info.E019``).
    """
    from vueda.info.registration import get_all_registrations

    errors = []
    for registration in get_all_registrations().values():
        serializer_class = registration["serializer"]
        model = serializer_class.Meta.model
        errors.extend(_validate_primary_key_returned(serializer_class, model))
        viewset = registration["viewset"]
        if viewset is not None:
            errors.extend(_validate_lookup_field(viewset, serializer_class, model))
            errors.extend(_validate_lookup_filter_available(viewset, model))
    return errors


def _relation_search_path_errors(serializer_class, label, relation, search_fields):
    """
    Report each ``search_fields`` path of a relation field that the field's options queryset cannot
    search. Such a path either names nothing on that queryset, or ends on a relation instead of a
    column. The field choices endpoint searches that queryset, so a search request fails on such a
    path.

    A field whose ``get_queryset()`` cannot run outside a request is skipped, because its annotations
    are unknown here.
    """
    from vueda.core.filters import VuedaSearchFilterBackend

    try:
        search_queryset = relation_options_queryset(relation)
    except Exception:
        return []
    if search_queryset is None:
        return []

    backend = VuedaSearchFilterBackend()
    model_name = search_queryset.model.__name__
    errors = []
    for search_field in search_fields:
        path = backend.search_field_path(search_field)
        try:
            field = queryset_path_field(search_queryset, path)
        except FieldDoesNotExist as error:
            problem = f"which the field's {model_name} queryset cannot resolve. {_as_sentence(str(error))}"
            fix = "Correct the path, or annotate the column that it names on the field's queryset."
        else:
            if not field.is_relation:
                continue
            problem = (
                f"which ends on a relation of the field's {model_name} queryset. A search compares text with a "
                "column, and a relation is not a column."
            )
            fix = f"Extend the path to a column of the related model, such as '{path}__name'."
        errors.append(
            Error(
                f"{label}.search_fields names '{path}', {problem}",
                hint=(
                    f"{fix} Until then, a search of the field's options on the field choices endpoint fails "
                    "with a FieldError."
                ),
                obj=serializer_class,
                id="vueda_info.E021",
            )
        )
    return errors


def _relation_search_messages(serializer_class, model):
    from vueda.info.field_resolution import resolve_serializer_field_model_field
    from vueda.info.serializers import ModelInfoSerializer

    messages = []
    try:
        fields = serializer_class(context={"view": _CheckContextView()}).get_fields()
    except Exception:
        # Advisory only: a canonical serializer that this check cannot introspect outside a request
        # must not stop manage.py check, or any other command, from completing.
        return messages

    for field_name, field in fields.items():
        if field.read_only:
            continue
        relation = field.child_relation if isinstance(field, ManyRelatedField) else field
        if not isinstance(relation, RelatedField):
            continue
        model_field, _unresolved_path = resolve_serializer_field_model_field(model, field_name, field)
        try:
            related_meta = ModelInfoSerializer.get_choices_meta(field, True, model_field=model_field)
        except Exception:
            # A relation whose get_queryset() needs a request names its model only during one.
            continue
        if related_meta is None:
            continue
        related_model = related_meta.model
        label = f"{serializer_class.__name__}.{field_name}"

        if relation_used_without_search(relation):
            if not formatted_name_is_python_only(related_model):
                messages.append(
                    CheckWarning(
                        f"{label} sets used_without_search=True, but the database can search "
                        f"{related_model.__name__}.formatted_name.",
                        hint=(
                            f"{related_model.__name__}.formatted_name does not come from get_formatted_name(), "
                            "so the field choices endpoint can search the field's options. Remove "
                            "used_without_search to show the search box."
                        ),
                        obj=serializer_class,
                        id="vueda_info.W004",
                    )
                )
            continue

        search_fields = relation_search_fields(relation, related_model)
        if search_fields is None:
            messages.append(
                CheckWarning(
                    f"{label} offers {related_model.__name__} rows, whose formatted_name is computed by "
                    "get_formatted_name(), and declares no search_fields.",
                    hint=(
                        "The database has no column to match a search term against, and searching in Python "
                        "would read every row for each search. Set search_fields on the field to database "
                        f"columns, set formatted_name_lookup_expression on {related_model.__name__}, or set "
                        "used_without_search=True on the field to offer its options without search."
                    ),
                    obj=serializer_class,
                    id="vueda_info.W003",
                )
            )
            continue

        messages.extend(_relation_search_path_errors(serializer_class, label, relation, search_fields))
    return messages


def check_relation_search_configuration(app_configs, **kwargs):
    """
    Report the search settings of writable relation fields on registered serializers
    (``vueda_info.W003``, ``vueda_info.W004``, ``vueda_info.E021``).

    The field choices endpoint searches a relation field's options. ``vueda_info.W003`` reports a field
    whose related model computes its formatted name with ``get_formatted_name()``, when the field declares
    neither ``search_fields`` nor ``used_without_search=True``. ``vueda_info.W004`` reports a field that
    declares ``used_without_search=True`` while the database can search the related model's formatted
    name. ``vueda_info.E021`` reports each ``search_fields`` path that names neither a field nor an
    annotation of the field's queryset, at any depth of the path, such as ``nmae`` or ``product__nmae``.
    It also reports each path that ends on a relation, such as ``product``, because a search compares
    text with a column. A search of the field's options fails on either kind of path.

    The check skips a field whose related model it cannot find outside a request, such as a field
    whose ``get_queryset()`` reads the request and that no model field backs. It checks the paths of a
    field only when the field's ``get_queryset()`` runs outside a request.
    """
    from vueda.info.registration import get_all_registrations

    messages = []
    checked = set()

    for _key, registration in get_all_registrations().items():
        serializer_class = registration["serializer"]
        if serializer_class in checked:
            continue
        checked.add(serializer_class)
        messages.extend(_relation_search_messages(serializer_class, serializer_class.Meta.model))

    return messages


def _plain_relation_field_error(serializer_class, label, field):
    """
    Return the ``vueda_info.E020`` error for ``field`` when it is a writable relation field that is not a
    VUEDA relation field. Otherwise, return ``None``. ``label`` names the field in the message.
    """
    from vueda.core.fields.serializers import ContentTypeField
    from vueda.core.serializers.fields import VuedaRelatedFieldMixin

    if field.read_only:
        return None
    relation = field.child_relation if isinstance(field, ManyRelatedField) else field
    if not isinstance(relation, RelatedField) or isinstance(relation, VuedaRelatedFieldMixin):
        return None
    if isinstance(relation, ContentTypeField):
        # The serializer applies the rule for linked rows to the row that a generic foreign key points at, so the
        # content type field needs no rule of its own.
        return None
    return Error(
        f"{label} is a {type(relation).__name__}, which links any row of its queryset.",
        hint=(
            "A VUEDA relation field links only the related rows that the requesting user may list. "
            "Declare the field as a VuedaPrimaryKeyRelatedField or a VuedaSlugRelatedField. For "
            "another relation field class, make VuedaRelatedFieldMixin the first base class of a "
            "subclass, and declare the field with that subclass. For a field that should link any row of its "
            "queryset, declare the VUEDA relation field with links_any_row=True."
        ),
        obj=serializer_class,
        id="vueda_info.E020",
    )


def _plain_relation_field_errors(serializer_class):
    try:
        serializer = serializer_class(context={"view": _CheckContextView()})
        fields = serializer.get_fields()
    except Exception:
        # A canonical serializer that this check cannot introspect outside a request must not stop
        # manage.py check, or any other command, from completing.
        return []

    labeled_fields = [(f"{serializer_class.__name__}.{name}", field) for name, field in fields.items()]

    # An expand replaces its plain field only when a write names it in ``nw``, so get_fields() leaves it
    # out. Each expand is built as a write builds it, which also marks read-only the expands that no write
    # may set.
    for name in serializer._expandable_fields:
        try:
            field = serializer._make_expanded_field_serializer(name, {}, {}, {})
        except Exception:
            # An expand that this check cannot build outside a request is skipped, as a serializer is.
            continue
        labeled_fields.append((f"{serializer_class.__name__}.Meta.expandable_fields[{name!r}]", field))

    errors = []
    for label, field in labeled_fields:
        error = _plain_relation_field_error(serializer_class, label, field)
        if error is not None:
            errors.append(error)
    return errors


def check_relation_field_classes(app_configs, **kwargs):
    """
    Report each writable relation field on a registered ``VuedaSerializer`` that is not a VUEDA
    relation field (``vueda_info.E020``). The check covers the relation fields that
    ``Meta.expandable_fields`` entries declare too.

    A VUEDA relation field, one whose class uses ``VuedaRelatedFieldMixin``, links only the related rows
    that the requesting user may list. Any other DRF relation field, such as a
    ``PrimaryKeyRelatedField`` that the serializer declares, links every row of its queryset. The
    check covers the ``child_relation`` of a many-related field too. It skips read-only fields, and it
    skips ``ContentTypeField``, the content type of a generic foreign key. A field that should link any
    row of its queryset is a VUEDA relation field declared with ``links_any_row=True``, which the check
    does not report.

    An expand that names a relation field class, such as
    ``(serializers.PrimaryKeyRelatedField, {"queryset": Customer.objects.all()})``, replaces the plain
    field when a write names it in ``nw``, and that write links rows with it. The check builds each
    expand as a write does. An expand that no write may set is read-only, so the check
    skips it.

    The check skips a serializer that it cannot build outside a request. It skips an expand that it
    cannot build outside a request too.
    """
    from vueda.core.serializers import VuedaSerializer
    from vueda.info.registration import get_all_registrations

    errors = []
    checked = set()

    for registration in get_all_registrations().values():
        serializer_class = registration["serializer"]
        if serializer_class in checked or not issubclass(serializer_class, VuedaSerializer):
            continue
        checked.add(serializer_class)
        errors.extend(_plain_relation_field_errors(serializer_class))

    return errors
