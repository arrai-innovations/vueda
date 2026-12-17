"""DRF serializer fields for general-purpose Django field types.

Serializer counterparts for content types, durations, ranges, and files.
These are not specific to any Vueda domain model; they bridge Django
field types that DRF does not handle out of the box.
"""

__all__ = (
    "ContentTypeField",
    "DurationSecondsField",
    "FileField",
    "ImageField",
    "RangeField",
)

import datetime
from collections.abc import Mapping

from django.contrib.postgres.fields.ranges import Range
from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.utils.encoding import smart_str
from rest_framework import serializers as drf_serializers
from rest_framework.fields import SkipField
from rest_framework.fields import empty

from vueda.core.exceptions import VuedaValidationError


class ContentTypeField(drf_serializers.RelatedField):
    """
    The content type of a generic foreign key, written as ``app_label/model``.

    The field accepts any content type of its queryset. A serializer built on ``VuedaSerializer`` applies the rule
    for related rows that a write links to the row that the generic foreign key points at. ``links_any_row=True``
    lets that write point at any row of the target model, including a row that the user may not list. Only the
    value ``True`` counts.
    """

    links_any_row = False

    default_error_messages = {
        "does_not_exist": "ContentType with {value} does not exist or is not allowed.",
        "invalid": "Invalid value.",
    }

    def __init__(self, *args, **kwargs):
        self.links_any_row = kwargs.pop("links_any_row", self.links_any_row)
        super().__init__(*args, **kwargs)

    def to_representation(self, obj):
        return f"{obj.app_label}/{obj.model}"

    def to_internal_value(self, data):
        queryset = self.get_queryset()
        try:
            app_label, model = data.split("/")
            return queryset.get(app_label=app_label, model=model)
        except ObjectDoesNotExist:
            self.fail("does_not_exist", value=smart_str(data))
        except (TypeError, ValueError):
            self.fail("invalid")


class DurationSecondsField(drf_serializers.Field):
    def to_internal_value(self, data):
        """
        Convert incoming value from seconds to a timedelta object.
        """
        try:
            # Ensure the input is an integer or convertible to an integer
            seconds = int(data)
        except (ValueError, TypeError):
            raise VuedaValidationError("Duration must be an integer number of seconds.")
        return datetime.timedelta(seconds=seconds)

    def to_representation(self, value):
        """
        Convert outgoing timedelta to total seconds.
        """
        if isinstance(value, datetime.timedelta):
            total_seconds = int(value.total_seconds())
            return total_seconds
        raise VuedaValidationError("Expected a timedelta object.")


class RangeField(drf_serializers.JSONField):
    def to_representation(self, value):
        if isinstance(value, Range):
            return {"upper": value.upper, "lower": value.lower}
        return value

    def to_internal_value(self, data):
        data = super().to_internal_value(data)
        try:
            lower = data["lower"]
            upper = data["upper"]
            return Range(lower, upper)
        except KeyError:
            raise VuedaValidationError("Invalid data for RangeField")


class FileField(drf_serializers.FileField):
    """
    File field that keeps a stored file when a full update leaves the field out of the body.

    A JSON body cannot send a stored file back, so a client that saves with ``PUT`` leaves the field out. On an
    update that is not partial, a required field that the body leaves out keeps the file that the saved row holds,
    as a ``PATCH`` does. A create, a new nested row, and a saved row with no stored file fail with "No file was
    submitted." An explicit ``null`` is validated as any other value. A ``PATCH`` keeps DRF's handling, which
    skips every field that the body leaves out.

    A nested row of a ``VuedaSerializer`` is validated twice: once in the parent's ``is_valid()``, and once when the
    parent saves the row. The first check has no saved row to read. When the row names a primary key, the field
    passes the first check and the save-time check decides. At save time, a row whose primary key matches no saved
    row of the relation fails. Only this field and its subclasses apply the rule. A plain DRF
    ``FileField`` declared on a serializer fails as required whenever a full update leaves it out.

    The representation is ``{"name": ..., "url": ...}``. The URL is absolute when the context holds a request.
    """

    def validate_empty_values(self, data):
        """
        Skip a required field that a full update leaves out when the saved row holds a file.

        A field that the body leaves out arrives as ``empty``. Every other value, ``None`` included, goes to DRF's
        validation. ``SkipField`` leaves the field out of the validated data, so the save keeps the stored file.
        """
        if data is empty and self.required and not getattr(self.root, "partial", False) and self._keeps_stored_file():
            raise SkipField()
        return super().validate_empty_values(data)

    def _keeps_stored_file(self):
        serializer = self.parent
        instance = getattr(serializer, "instance", None)
        if isinstance(instance, models.Model):
            stored = instance
            for attr in self.source_attrs:
                stored = getattr(stored, attr, None)
            return bool(stored)
        if instance is None and self._is_unmatched_nested_row(serializer):
            # The parent's own validation does not know which saved row this row updates. Deferring lets the
            # save-time check, which has the saved row, decide. A lookup of the saved row by its primary key here
            # would let this check decide, and report a missing file before the parent saves anything.
            return self._names_primary_key(serializer)
        return False

    @staticmethod
    def _is_unmatched_nested_row(serializer):
        """Whether ``serializer`` validates a row inside its parent's validation, where no saved row is matched."""
        if serializer is None:
            return False
        parent = serializer.parent
        if isinstance(parent, drf_serializers.ListSerializer):
            parent = parent.parent
        return parent is not None

    @staticmethod
    def _names_primary_key(serializer):
        """Whether the row that ``serializer`` validates names a primary key, which matches it to a saved row."""
        row = getattr(serializer, "_submitted_data", None)
        model = getattr(getattr(serializer, "Meta", None), "model", None)
        if not isinstance(row, Mapping) or model is None:
            return False
        return bool(row.get("pk") or row.get(model._meta.pk.attname))

    def to_representation(self, value):
        if not value:
            return None
        try:
            url = value.url
        except AttributeError:
            return None
        request = self.context.get("request", None)
        if request is not None:
            url = request.build_absolute_uri(url)
        return {"name": value.name, "url": url}


class ImageField(FileField):
    """Image counterpart to :class:`FileField`.

    Shares the ``{"name": ..., "url": ...}`` representation. Subclasses the file field rather than
    ``rest_framework.serializers.ImageField`` so it does not pull in Pillow; image content validation is
    left to the model field and upload pipeline.
    """
