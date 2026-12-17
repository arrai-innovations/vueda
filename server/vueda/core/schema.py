"""OpenAPI schema descriptions that VUEDA's apps share.

The serializers here describe JSON for schema generation and never serialize data. Each one becomes a named
component that the endpoints of every app reference.
"""

__all__ = ("VuedaErrorSerializer",)

from rest_framework import serializers


class VuedaErrorSerializer(serializers.Serializer):
    """The body of an error response that VUEDA's exception handler sends, such as a 403 or a 404."""

    detail = serializers.CharField(help_text="The error message.")
    serverStack = serializers.CharField(help_text="The exception, with its traceback when `DEBUG` is on.")  # noqa: N815
