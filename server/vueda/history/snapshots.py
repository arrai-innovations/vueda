"""Rebuild a deleted row from the last thing history recorded about it."""

__all__ = ("last_recorded",)

from django.core.exceptions import FieldError
from django.db import models


def last_recorded(model, pk):
    """Return an unsaved ``model`` instance holding the row's last recorded values, or ``None``.

    A deleted row still has to be nameable. A record that references one prints something about it,
    and reading the live row would raise. The instance this returns is never saved; it exists so
    ``__str__`` and the like have the values they need.

    ``None`` comes back when the model records no history, or when history holds nothing for that
    row. A field history excludes is simply absent from the instance, keeping its model default.

    History records no ``GeneratedField``. The instance gets each generated value from the field's expression, which
    the database computes from the recorded columns. A generated field whose expression reads a column that history
    excludes holds ``None``. Reading a generated value never queries the tracked table, where the row may no longer
    exist.
    """
    event_model = getattr(model._meta.concrete_model, "pgh_event_model", None)
    if event_model is None:
        return None

    event = event_model.objects.filter(pgh_obj_id=pk).order_by("-pgh_id").first()
    if event is None:
        return None

    instance = model(
        **{
            field.attname: getattr(event, field.attname)
            for field in model._meta.concrete_fields
            if hasattr(event, field.attname)
        }
    )
    for field in model._meta.concrete_fields:
        if isinstance(field, models.GeneratedField):
            # An unset generated field reads itself from the tracked row, so the value goes into the instance's dict.
            instance.__dict__[field.attname] = _recorded_generated_value(event, field, model)
    return instance


def _recorded_generated_value(event, field, model):
    """
    Return the value that the generated ``field`` of ``model`` gives for the columns that ``event`` recorded.

    The database computes the expression against the event row, whose columns carry the tracked field names. A
    reference to ``pk`` reads the tracked primary key's column. The result is ``None`` when the expression reads a
    column that the event model does not have.
    """
    # On the event model, pk names the event's own key, so the expression reads the tracked key's column instead.
    expression = field.expression.replace_expressions({models.F("pk"): models.F(model._meta.pk.name)})
    try:
        return (
            type(event)
            .objects.filter(pk=event.pk)
            .annotate(_generated_value=models.ExpressionWrapper(expression, output_field=field.output_field))
            .values_list("_generated_value", flat=True)
            .get()
        )
    except FieldError:
        return None
