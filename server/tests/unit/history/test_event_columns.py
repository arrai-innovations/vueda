"""
A migration that makes a tracked field stricter succeeds on a database that holds history for it.

Each test records events for a ``ProductOption``, then applies a stricter version of one of its fields as ``migrate``
would. The tracked table gets the stricter field, and the event table gets the event field that ``track_model``
builds for it. The event table keeps pghistory's append-only trigger, so a step that rewrote event rows would fail.
The test transaction rolls the schema changes back.
"""

from decimal import Decimal

import pghistory
import pytest
from django.apps import apps
from django.contrib.postgres.fields import ArrayField
from django.db import connection
from django.db import models
from django.utils.module_loading import import_string
from pghistory import config as pghistory_config
from pghistory import models as pghistory_models

from tests.store import models as store_models
from vueda.history.apps import _event_obj_field
from vueda.history.apps import _loosened_field
from vueda.history.snapshots import _recorded_generated_value
from vueda.history.snapshots import last_recorded


pytestmark = pytest.mark.django_db
ProductOption = store_models.ProductOption
ProductOptionEvent = apps.get_model("store", "ProductOptionEvent")
POSITIVE_INTEGER_FIELDS = (
    models.PositiveBigIntegerField,
    models.PositiveIntegerField,
    models.PositiveSmallIntegerField,
)


class DecodingCharField(models.CharField):
    """A CharField subclass without a default length that converts the values that it reads."""

    def from_db_value(self, value, expression, connection):
        return value if value is None else value.upper()


class FixedLengthCharField(models.CharField):
    """A CharField subclass that sets its own length and rejects any other."""

    fixed_length = 10

    def __init__(self, *args, max_length=fixed_length, **kwargs):
        if max_length != self.fixed_length:
            raise ValueError(f"FixedLengthCharField always has max_length={self.fixed_length}.")
        super().__init__(*args, max_length=max_length, **kwargs)


@pytest.fixture
def product():
    return store_models.Product.objects.create(
        name="Event column product",
        distributor=store_models.Distributor.objects.create(name="Event column distributor"),
        tangible_type=store_models.TangibleType.objects.create(name="Event column type"),
        order_between=[1, 2],
    )


def create_option(product, **values):
    return ProductOption.objects.create(product=product, **{"sku": "event-columns", "gtin": "event-columns", **values})


def apply_stricter_field(field_name, **changes):
    """
    Apply ``changes`` to ``ProductOption``'s field ``field_name``, and to its event field, as ``migrate`` would.

    The event field comes from the stricter tracked field, as ``track_model`` builds it for the next migration.
    """
    tracked_field = ProductOption._meta.get_field(field_name)
    _, path, args, kwargs = tracked_field.deconstruct()
    stricter_field = import_string(path)(*args, **{**kwargs, **changes})
    stricter_field.set_attributes_from_name(field_name)
    stricter_field.model = ProductOption

    event_field = ProductOptionEvent._meta.get_field(field_name)
    next_event_field = _loosened_field(stricter_field, pghistory_config.field().kwargs)
    next_event_field.set_attributes_from_name(field_name)
    next_event_field.model = ProductOptionEvent

    # The rows that the test wrote leave deferred foreign key checks pending, and PostgreSQL refuses to alter a table
    # while one is pending. Running the checks clears them.
    connection.check_constraints()
    with connection.schema_editor() as editor:
        editor.alter_field(ProductOption, tracked_field, stricter_field)
        editor.alter_field(ProductOptionEvent, event_field, next_event_field)


def recorded_values(option, field_name):
    return set(ProductOptionEvent.objects.filter(pgh_obj=option).values_list(field_name, flat=True))


def test_a_nullable_field_becomes_not_null_with_a_default(product):
    option = create_option(product, name="Unpriced", price=None)

    apply_stricter_field("price", null=False, default=Decimal("0.00"))

    assert ProductOption.objects.get(pk=option.pk).price == Decimal("0.00")
    assert None in recorded_values(option, "price")


def test_a_char_field_gets_a_lower_max_length(product):
    # `name` feeds the generated `formatted_name` column, and PostgreSQL does not change the type of such a column on
    # the tracked table either, so this test shortens `sku`.
    option = create_option(product, name="Long SKU", sku="A SKU longer than five characters")
    option.sku = "Short"
    option.save()

    apply_stricter_field("sku", max_length=5)

    assert recorded_values(option, "sku") == {"A SKU longer than five characters", "Short"}


def test_a_decimal_field_gets_fewer_max_digits(product):
    option = create_option(product, name="Expensive", price=Decimal("1234567.89"))
    option.price = Decimal("1.00")
    option.save()

    apply_stricter_field("price", max_digits=5)

    assert recorded_values(option, "price") == {Decimal("1234567.89"), Decimal("1.00")}


def test_a_decimal_field_gets_more_decimal_places_at_the_same_max_digits(product):
    option = create_option(product, name="Expensive", price=Decimal("1234567890.12"))
    option.price = Decimal("1.00")
    option.save()

    apply_stricter_field("price", decimal_places=3)

    assert recorded_values(option, "price") == {Decimal("1234567890.12"), Decimal("1.00")}


def test_a_decimal_field_gets_fewer_decimal_places_without_rounding_events(product):
    option = create_option(product, name="Fractional", price=Decimal("1.25"))

    apply_stricter_field("price", decimal_places=1)

    assert recorded_values(option, "price") == {Decimal("1.25")}


def test_every_copied_event_column_allows_null_and_has_no_length_or_precision_limit():
    limits = []
    checked = 0
    for event_model in apps.get_models():
        if not issubclass(event_model, pghistory_models.Event):
            continue
        obj_field = event_model._meta.get_field("pgh_obj")
        if obj_field.null or obj_field.remote_field.related_name != "events":
            limits.append(f"{event_model._meta.label}.pgh_obj changed")
        tracked_pk = event_model.pgh_tracked_model._meta.pk.name
        for field in event_model._meta.local_fields:
            if isinstance(field, models.GeneratedField):
                limits.append(f"{event_model._meta.label}.{field.name} is a generated column")
                continue
            if field.name.startswith("pgh_") or field.name == tracked_pk:
                continue
            checked += 1
            label = f"{event_model._meta.label}.{field.name}"
            column = field.base_field if isinstance(field, ArrayField) else field
            if not field.null:
                limits.append(f"{label} is NOT NULL")
            if isinstance(column, (models.CharField, models.FileField, models.FilePathField)) and column.max_length:
                limits.append(f"{label} has max_length={column.max_length}")
            if isinstance(column, models.DecimalField) and (column.max_digits or column.decimal_places is not None):
                limits.append(f"{label} has max_digits={column.max_digits}, decimal_places={column.decimal_places}")
            if isinstance(column, POSITIVE_INTEGER_FIELDS):
                limits.append(f"{label} is a {type(column).__name__}")

    assert checked, "no copied event column found"
    assert limits == []


def test_a_char_field_subclass_without_a_default_length_keeps_its_class():
    event_field = _loosened_field(DecodingCharField(max_length=20), {})

    assert type(event_field) is DecodingCharField
    assert event_field.max_length is None


@pytest.mark.parametrize(
    "tracked_field",
    [models.EmailField(max_length=100), models.SlugField(max_length=20), models.FileField(max_length=40)],
    ids=["email", "slug", "file"],
)
def test_a_field_that_cannot_keep_an_unbounded_length_becomes_a_plain_char_field(tracked_field):
    event_field = _loosened_field(tracked_field, {})

    assert type(event_field) is models.CharField
    assert event_field.max_length is None


def test_an_event_field_leaves_out_the_arguments_that_pghistory_excludes(settings):
    settings.PGHISTORY_EXCLUDE_FIELD_KWARGS = {models.CharField: ["db_collation"]}

    event_field = _loosened_field(models.CharField(max_length=10, db_collation="C"), {})

    assert event_field.db_collation is None


def test_a_char_field_subclass_that_rejects_an_unbounded_length_becomes_a_plain_char_field():
    event_field = _loosened_field(FixedLengthCharField(), {})

    assert type(event_field) is models.CharField
    assert event_field.max_length is None


class DefaultPrecisionDecimalField(models.DecimalField):
    """A DecimalField subclass that sets a default precision."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_digits", 12)
        kwargs.setdefault("decimal_places", 2)
        super().__init__(*args, **kwargs)


def test_a_decimal_field_subclass_with_a_default_precision_becomes_a_plain_decimal_field():
    event_field = _loosened_field(DefaultPrecisionDecimalField(), {})

    assert type(event_field) is models.DecimalField
    assert (event_field.max_digits, event_field.decimal_places) == (None, None)


def test_last_recorded_computes_a_generated_value_from_the_recorded_columns(product):
    option = create_option(product, name="Recorded name")
    option_pk = option.pk
    option.delete()

    recorded = last_recorded(ProductOption, option_pk)

    assert recorded.formatted_name == "Recorded name"


def test_a_generated_value_that_reads_an_unrecorded_column_is_none(product):
    option = create_option(product, name="Recorded name")
    event = ProductOptionEvent.objects.filter(pgh_obj=option).get()
    generated = models.GeneratedField(
        expression=models.F("not_recorded"), output_field=models.CharField(), db_persist=True
    )

    assert _recorded_generated_value(event, generated, ProductOption) is None


def test_a_generated_value_that_reads_pk_reads_the_tracked_primary_key(product):
    option = create_option(product, name="Recorded name")
    event = ProductOptionEvent.objects.filter(pgh_obj=option).get()
    generated = models.GeneratedField(expression=models.F("pk"), output_field=models.IntegerField(), db_persist=True)

    assert _recorded_generated_value(event, generated, ProductOption) == option.pk


def test_pgh_obj_keeps_the_projects_obj_field_setting_and_stays_not_null(settings):
    settings.PGHISTORY_OBJ_FIELD = pghistory.ObjForeignKey(related_name="audit_entries", db_index=False)

    obj_field = _event_obj_field().kwargs

    assert (obj_field["null"], obj_field["related_name"], obj_field["db_index"]) == (False, "audit_entries", False)
    assert "null" not in settings.PGHISTORY_OBJ_FIELD._kwargs


def test_pgh_obj_keeps_a_null_that_the_projects_obj_field_setting_names(settings):
    settings.PGHISTORY_OBJ_FIELD = pghistory.ObjForeignKey(null=True, on_delete=models.SET_NULL)

    assert _event_obj_field().kwargs["null"] is True
