"""Single-use codes that VUEDA sends by email or SMS, kept in the session of the browser that asked for them."""

__all__ = (
    "SECOND_FACTOR",
    "SETUP",
    "discard_code",
    "issue_code",
    "matches_code",
)

import secrets
import time

from allauth.mfa import app_settings as mfa_settings
from django.conf import settings
from django.utils.crypto import constant_time_compare
from django.utils.crypto import salted_hmac


SECOND_FACTOR = "second_factor"
"""The purpose of a code that confirms the second factor at sign-in or reauthentication."""

SETUP = "setup"
"""The purpose of a code that confirms the destination of an email or SMS device during setup."""

SESSION_KEY = "vueda_sent_codes"


def _digest(user, purpose, code):
    return salted_hmac(f"vueda.user.sent_codes.{purpose}", f"{user.pk}:{code}", algorithm="sha256").hexdigest()


def issue_code(request, user, purpose):
    """
    Return a new random code for ``user`` and ``purpose``, and keep its digest in the session.

    The code replaces any earlier code for the same purpose, so only the newest code works, and it always differs
    from the code that it replaces. It expires
    ``VUEDA_MFA_SENT_CODE_TIMEOUT`` seconds after it is issued. It has ``MFA_TOTP_DIGITS`` digits, so the form
    that takes an authenticator app code also takes it.
    """
    digits = mfa_settings.TOTP_DIGITS
    codes = request.session.get(SESSION_KEY, {})
    replaced_digest = codes.get(purpose, {}).get("digest")
    while True:
        code = f"{secrets.randbelow(10**digits):0{digits}d}"
        if _digest(user, purpose, code) != replaced_digest:
            break
    codes[purpose] = {
        "digest": _digest(user, purpose, code),
        "expires_at": time.time() + settings.VUEDA_MFA_SENT_CODE_TIMEOUT,
    }
    request.session[SESSION_KEY] = codes
    return code


def matches_code(request, user, purpose, code):
    """Return whether ``code`` is the unexpired code that the session holds for ``user`` and ``purpose``."""
    entry = request.session.get(SESSION_KEY, {}).get(purpose)
    if entry is None or time.time() >= entry["expires_at"]:
        return False
    return constant_time_compare(entry["digest"], _digest(user, purpose, str(code)))


def discard_code(request, purpose):
    """Remove the session's code for ``purpose``, so a code that was accepted works only once."""
    codes = request.session.get(SESSION_KEY, {})
    if codes.pop(purpose, None) is not None:
        request.session[SESSION_KEY] = codes
