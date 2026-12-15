"""Utility functions for Twilio configuration checks."""

__all__ = ("is_twilio_configured",)

from django.conf import settings


def is_twilio_configured():
    """Return True when the Twilio account SID, auth token, and caller ID settings are all set.

    VUEDA offers and sends SMS messages only when this is True.
    """
    return all(
        [
            getattr(settings, "TWILIO_ACCOUNT_SID", None),
            getattr(settings, "TWILIO_AUTH_TOKEN", None),
            getattr(settings, "TWILIO_CALLER_ID", None),
        ]
    )
