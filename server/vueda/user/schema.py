"""OpenAPI request and response shapes for ``vueda.user`` endpoints that no model backs."""

__all__ = (
    "RateLimitedSerializer",
    "TotpCodeRequestSerializer",
)

from rest_framework import serializers


class RateLimitedSerializer(serializers.Serializer):
    """The body of a 429 response from a rate-limited auth endpoint."""

    detail = serializers.CharField(help_text="Why the request was refused, and how long to wait when known.")
    serverStack = serializers.CharField(  # noqa: N815
        required=False, help_text="The exception, with its traceback when `DEBUG` is on."
    )


class TotpCodeRequestSerializer(serializers.Serializer):
    """The body of a request that sends a second-factor code."""

    method = serializers.ChoiceField(
        choices=("email", "sms"), help_text="How to send the code. The user needs a TOTP device with this method."
    )
