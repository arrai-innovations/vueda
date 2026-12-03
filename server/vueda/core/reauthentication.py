"""Reauthentication policy: which flow a user must complete, and whether their session completed one recently."""

__all__ = (
    "did_recently_authenticate",
    "required_flow",
)

from allauth.account import app_settings as account_settings
from allauth.account.authentication import get_authentication_records
from allauth.account.decorators import reauthentication_required
from allauth.core.exceptions import ReauthenticationRequired
from allauth.headless.constants import Flow
from allauth.mfa.utils import is_mfa_enabled


def required_flow(user):
    """
    Return the allauth ``Flow`` the user must complete to reauthenticate.

    A user with an MFA authenticator confirms a second factor (``Flow.MFA_REAUTHENTICATE``). A user with only
    a usable password confirms the password (``Flow.REAUTHENTICATE``). The result is ``None`` for an anonymous
    user and for a user with neither, because they have no way to reauthenticate.

    The password reauthentication view accepts only a user whose flow is ``Flow.REAUTHENTICATE``.
    ``did_recently_authenticate`` counts only a second-factor reauthentication for a user whose flow is
    ``Flow.MFA_REAUTHENTICATE``.
    """
    if not user.is_authenticated:
        return None
    if is_mfa_enabled(user):
        return Flow.MFA_REAUTHENTICATE
    if user.has_usable_password():
        return Flow.REAUTHENTICATE
    return None


@reauthentication_required
def _pass_recent_reauthentication(request):
    return True


def _newest_reauthentication_method(request):
    """Return the method of the newest reauthentication record that allauth counts, or ``None`` if there is none."""
    records = [
        record
        for record in get_authentication_records(request, request.user)
        if record.get("reauthenticated") and record.get("method") in account_settings.REAUTHENTICATION_METHODS
    ]
    return records[-1]["method"] if records else None


def did_recently_authenticate(request):
    """
    Return whether the signed-in user reauthenticated with their required flow within
    ``ACCOUNT_REAUTHENTICATION_TIMEOUT``.

    allauth's ``reauthentication_required`` decides the timeout, so VUEDA applies the same rule as the allauth
    flows that it calls. A sign-in does not count; only an explicit reauthentication does. The result is ``False``
    for an anonymous user, and for a user with no way to reauthenticate.

    allauth counts the newest reauthentication of any method. For a user whose flow is
    ``Flow.MFA_REAUTHENTICATE``, that newest reauthentication must also be a second factor, so a password
    reauthentication from before the user added an MFA authenticator does not count.
    """
    try:
        _pass_recent_reauthentication(request)
    except ReauthenticationRequired:
        return False
    if required_flow(request.user) == Flow.MFA_REAUTHENTICATE:
        return _newest_reauthentication_method(request) == "mfa"
    return True
