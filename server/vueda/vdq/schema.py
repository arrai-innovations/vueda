"""OpenAPI request shapes for ``vueda.vdq`` endpoints that no model backs."""

__all__ = ("TwilioStatusCallbackSerializer",)

from rest_framework import serializers


class TwilioStatusCallbackSerializer(serializers.Serializer):
    """The form fields that VUEDA reads from a Twilio message status callback. Twilio sends others as well."""

    MessageSid = serializers.CharField(help_text="Twilio's identifier for the message.")
    MessageStatus = serializers.CharField(help_text="The message's new status, such as `delivered`.")
    ErrorCode = serializers.CharField(required=False, help_text="Twilio's error code, when the message failed.")
