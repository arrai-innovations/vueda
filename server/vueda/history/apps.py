"""AppConfig for the vueda.history application, and its ``class Vueda`` feature section."""

__all__ = (
    "HISTORY_SECTION",
    "MANDATORY_EXCLUDED_FIELDS",
    "HistoryConfig",
    "track_model",
)

import inspect

import pghistory
from django.apps import AppConfig
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils.module_loading import import_string
from django.utils.text import slugify
from pghistory import config as pghistory_config
from pghistory import constants as pghistory_constants

from vueda.core.features import FeatureOption
from vueda.core.features import FeatureSection
from vueda.core.features import register_feature_section


# Always applied, because a model declaration replaces inherited policy rather than adding to it.
# Identifying further sensitive fields in downstream models stays the integrator's responsibility.
MANDATORY_EXCLUDED_FIELDS = ("password",)


def _validate_field_names(value):
    """Reject an ``exclude_fields`` value that holds anything other than field names."""
    invalid = [entry for entry in value if not isinstance(entry, str)]
    if invalid:
        return f"Every entry must be a field name. Found: {invalid!r}."
    return None


def _concrete_field_names(model):
    """Return the names of the fields pghistory would copy onto the event model."""
    return {field.name for field in model._meta.concrete_fields}


def _resolve_exclusions(model, declared):
    """
    Return the field names pghistory must not copy, as author policy plus the mandatory floor.

    The floor holds ``MANDATORY_EXCLUDED_FIELDS`` and every ``GeneratedField``. A generated value comes from the other
    columns of the same row, so history that records those columns can compute it again, and storing it would only
    grow the event table.
    """
    names = _concrete_field_names(model)
    mandatory = [name for name in MANDATORY_EXCLUDED_FIELDS if name in names]
    generated = [field.name for field in model._meta.concrete_fields if isinstance(field, models.GeneratedField)]
    return list(dict.fromkeys([*declared, *mandatory, *generated]))


def _validate_history_section(model, options):
    """Report a history policy that pghistory cannot honour for this model.

    A failed section never reaches ``contribute``, which is what keeps an unsupported model away
    from ``pghistory.track``. That matters for a composite primary key: pghistory raises while
    Django constructs the model, before any system check can run, so an unguarded call would stop
    the app registry from populating and no check would ever report the cause.
    """
    if not options["enabled"]:
        return []

    if isinstance(model._meta.pk, models.CompositePrimaryKey):
        return [
            f"{model.__name__} has a composite primary key, which pghistory cannot track. Declare "
            f"enabled = False in its History section."
        ]

    errors = []
    declared = tuple(options["exclude_fields"])
    unknown = sorted(set(declared) - _concrete_field_names(model))
    if unknown:
        errors.append(f"exclude_fields names fields {model.__name__} does not have: {unknown}.")

    return errors


# A positive integer column carries a CHECK constraint. Its event column uses the plain integer field
# of the same size, which holds any value that the tracked column ever held.
_UNCHECKED_INTEGER_FIELDS = (
    (models.PositiveBigIntegerField, models.BigIntegerField),
    (models.PositiveIntegerField, models.IntegerField),
    (models.PositiveSmallIntegerField, models.SmallIntegerField),
)

# Field types whose PostgreSQL column is varchar(max_length). Each one's event column is plain varchar.
_VARCHAR_INTERNAL_TYPES = frozenset(("CharField", "FileField", "FilePathField", "SlugField"))

# The arguments that every Django field accepts, plus CharField's db_collation. A field that becomes
# another class on the event model keeps only these.
_COMMON_FIELD_ARGUMENTS = frozenset(inspect.signature(models.Field.__init__).parameters) - {"self"}
_CHAR_FIELD_ARGUMENTS = _COMMON_FIELD_ARGUMENTS | {"db_collation"}


def _keeps_unbounded_length(field_class, args, kwargs):
    """
    Report whether ``field_class`` keeps ``max_length=None`` through a migration and gets a plain ``varchar`` column.

    A migration rebuilds a field from its ``deconstruct()``, which leaves out ``max_length=None``. A class such as
    ``EmailField`` or ``PhoneNumberField`` then restores its default length. A class whose column type is not
    ``CharField``'s own, such as ``SlugField``, builds ``varchar(None)``.
    """
    try:
        unbounded = field_class(*args, **{**kwargs, "max_length": None})
        if unbounded.max_length is not None or unbounded.get_internal_type() != "CharField":
            return False
        _, _, rebuilt_args, rebuilt_kwargs = unbounded.deconstruct()
        return field_class(*rebuilt_args, **rebuilt_kwargs).max_length is None
    except (TypeError, ValueError):
        # A class whose constructor rejects max_length=None, or computes its own length, cannot keep it.
        return False


def _keeps_unbounded_precision(field_class, args, kwargs):
    """
    Report whether ``field_class`` keeps ``max_digits`` and ``decimal_places`` of ``None`` through a migration.

    A ``DecimalField`` subclass that sets a default precision restores it when a migration rebuilds the field.
    """
    try:
        unbounded = field_class(*args, **kwargs)
        if unbounded.max_digits is not None or unbounded.decimal_places is not None:
            return False
        _, _, rebuilt_args, rebuilt_kwargs = unbounded.deconstruct()
        rebuilt = field_class(*rebuilt_args, **rebuilt_kwargs)
        return rebuilt.max_digits is None and rebuilt.decimal_places is None
    except (TypeError, ValueError):
        # A class whose constructor requires a precision cannot drop it.
        return False


def _loosened_field(field, overrides, *, apply_excluded_kwargs=True):
    """
    Return a field for an event column that accepts every value that ``field``'s column accepts.

    The result also accepts every value of an earlier version of ``field`` with a longer length or
    a wider precision. ``overrides`` replaces arguments of the copy, such as pghistory's event field
    defaults. The result drops these limits:

    - A ``max_length`` on a field whose column is ``varchar``. The result keeps ``field``'s class
      when that class keeps ``max_length=None`` through a migration, so its value conversion stays
      the same. Otherwise, the result is a plain ``CharField``. Either way, the column is plain
      ``varchar``.
    - The ``max_digits`` and ``decimal_places`` of a ``DecimalField``. The column becomes ``numeric``
      without a precision limit, which keeps each value at the scale that it was written with. A
      subclass that restores a default precision becomes a plain ``DecimalField``.
    - The ``CHECK`` constraint of a positive integer field.
    - The ``size`` of an ``ArrayField``, and every limit of its base field.

    With ``apply_excluded_kwargs``, the result also leaves out the arguments that
    ``PGHISTORY_EXCLUDE_FIELD_KWARGS`` names for ``field``'s class, as pghistory does for its own
    copies.

    Return ``None`` when ``field`` has none of these limits.
    """
    _, path, args, kwargs = field.deconstruct()
    field_class = import_string(path)
    argument_names = None
    if isinstance(field, ArrayField):
        base_field = _loosened_field(field.base_field, {}, apply_excluded_kwargs=False)
        kwargs["base_field"] = base_field or field.base_field.clone()
        kwargs.pop("size", None)
    elif isinstance(field, models.DecimalField):
        kwargs.pop("max_digits", None)
        kwargs.pop("decimal_places", None)
        if not _keeps_unbounded_precision(field_class, args, kwargs):
            field_class, argument_names = models.DecimalField, _COMMON_FIELD_ARGUMENTS
    elif field.get_internal_type() in _VARCHAR_INTERNAL_TYPES and field.max_length is not None:
        if not _keeps_unbounded_length(field_class, args, kwargs):
            field_class, argument_names = models.CharField, _CHAR_FIELD_ARGUMENTS
        kwargs["max_length"] = None
    else:
        unchecked = next((plain for positive, plain in _UNCHECKED_INTEGER_FIELDS if isinstance(field, positive)), None)
        if unchecked is None:
            return None
        field_class, argument_names = unchecked, _COMMON_FIELD_ARGUMENTS
    kwargs.update(overrides)
    if apply_excluded_kwargs:
        kwargs = _without_excluded_kwargs(field, kwargs)
    if argument_names is not None:
        kwargs = {name: value for name, value in kwargs.items() if name in argument_names}
    return field_class(*args, **kwargs)


def _without_excluded_kwargs(field, kwargs):
    """Return ``kwargs`` without the arguments that ``PGHISTORY_EXCLUDE_FIELD_KWARGS`` names for ``field``'s class."""
    excluded = set()
    for field_class, names in pghistory_config.exclude_field_kwargs().items():
        if isinstance(field, field_class):
            excluded.update(names)
    return {name: value for name, value in kwargs.items() if name not in excluded}


def _loosened_event_fields(model, excluded):
    """
    Return the event fields that replace pghistory's copies of ``model``'s fields, by field name.

    pghistory copies each local concrete field that ``excluded`` does not name. Its copy keeps the
    tracked field's length and precision limits, so this function returns a loosened field for each
    copy that ``_loosened_field`` changes. Each one also takes pghistory's event field defaults,
    which include ``null=True`` from ``PGHISTORY_FIELD``. Relations keep pghistory's copy.
    """
    event_defaults = pghistory_config.field().kwargs
    fields = {}
    for field in (model._meta.concrete_model or model)._meta.local_fields:
        if field.name in excluded or field.is_relation:
            continue
        loosened = _loosened_field(field, event_defaults)
        if loosened is not None:
            fields[field.name] = loosened
    return fields


def _event_obj_field():
    """
    Return the ``pgh_obj`` configuration for an event model that ``track_model`` registers.

    It starts from the project's ``PGHISTORY_OBJ_FIELD``. Unless that setting names ``null``, it keeps ``pgh_obj`` NOT
    NULL, which ``PGHISTORY_FIELD``'s ``null=True`` would otherwise reach. When the setting names no related name, it
    gets the one that pghistory generates from the base event model's plural name, ``events`` by default. The result
    is a new object on each call, because pghistory writes the related name into a configuration that it receives
    without one.
    """
    kwargs = dict(pghistory_config.obj_field()._kwargs)
    # Only PGHISTORY_FIELD's null=True is kept off. A null that the project's own setting names stays.
    if "null" not in kwargs:
        kwargs["null"] = False
    if kwargs.get("related_name", pghistory_constants.DEFAULT) == pghistory_constants.DEFAULT:
        plural = pghistory_config.base_model()._meta.verbose_name_plural
        kwargs["related_name"] = slugify(plural).replace("-", "_")
    return pghistory.ObjForeignKey(**kwargs)


def track_model(model, *, exclude_fields=()):
    """Register pghistory event models and triggers for ``model`` under VUEDA's backend policy.

    Two callers reach this. The ``class Vueda.History`` contributor calls it for every model in the
    feature-policy family. A model outside that family calls it directly, which is how workflow's
    configuration and object-state records get event models that share the context field,
    append-only behaviour, and mandatory exclusions of a policy-driven model.

    Call it on a prepared model. The contributor runs on ``class_prepared``, and a direct caller
    writes the call after the class body, so pghistory sees every field either way. The trackers are
    built per call rather than shared, because a tracker resolves its trigger condition against the
    first model it is applied to and keeps it, which leaks one model's field list into the next.

    Every copied event column accepts every value that its tracked column has ever accepted. An
    event row cannot be rewritten to meet a stricter rule, so a migration that makes the tracked
    column stricter must leave the event column as it is. ``PGHISTORY_FIELD`` lets every copied
    column hold NULL, and ``_loosened_event_fields`` drops the length and precision limits.

    Returns ``model``, so a caller can register and re-export in one statement.
    """
    if not model._meta.managed:
        return model

    excluded = _resolve_exclusions(model, exclude_fields)
    pghistory.track(
        pghistory.InsertEvent(),
        pghistory.UpdateEvent(),
        pghistory.DeleteEvent(),
        exclude=excluded or None,
        obj_field=_event_obj_field(),
        attrs=_loosened_event_fields(model, excluded) or None,
    )(model)
    return model


def _contribute_history(model, options):
    """Register event models for a model whose ``class Vueda.History`` policy enables history."""
    section = options["History"]
    if not section["enabled"]:
        return

    track_model(model, exclude_fields=section["exclude_fields"])


HISTORY_SECTION = register_feature_section(
    FeatureSection(
        name="History",
        app_label="vueda_history",
        options={
            "enabled": FeatureOption(default=True, types=(bool,)),
            "exclude_fields": FeatureOption(
                default=(),
                types=(list, tuple),
                validate=_validate_field_names,
                migration_relevant=True,
            ),
            "reason": FeatureOption(default="", types=(str,)),
        },
        validate=_validate_history_section,
        contribute=_contribute_history,
        # Event models must include fields that earlier contributors add.
        contribute_order=100,
    )
)
"""The ``History`` section of ``class Vueda``, which controls change history for a model.

Its options are ``enabled`` (default ``True``) to record insert, update, and delete events,
``exclude_fields`` (default empty) to leave fields out of the recorded events, and ``reason``
(default empty), a note on why the model has this policy that VUEDA does not read. A composite
primary key needs ``enabled = False``.
"""


class HistoryConfig(AppConfig):
    name = "vueda.history"
    label = "vueda_history"
    verbose_name = "VUEDA History"

    def ready(self):
        from django.core.checks import register

        from vueda.history.checks import check_history_middleware

        register(check_history_middleware)
