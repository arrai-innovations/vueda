"""allauth headless inputs that also accept the second-factor code that VUEDA sent by email or SMS."""

__all__ = (
    "AuthenticateInput",
    "ReauthenticateInput",
)

from allauth.core import context
from allauth.headless.mfa.inputs import AuthenticateInput as AllAuthAuthenticateInput
from allauth.headless.mfa.inputs import ReauthenticateInput as AllAuthReauthenticateInput
from allauth.mfa.base.internal.flows import check_rate_limit
from allauth.mfa.models import Authenticator

from vueda.user.sent_codes import SECOND_FACTOR
from vueda.user.sent_codes import discard_code
from vueda.user.sent_codes import matches_code


class SentCodeMixin:
    """
    Accept the code that ``totp_code`` sent, then fall back to allauth's check of authenticator app and recovery
    codes. A second factor that passes either check also discards the sent code, so a code that the user asked for
    and did not use stops working once they confirm another way.

    A sent code counts toward the same ``login_failed`` rate limit as allauth's check, and each attempt counts once:
    a matching sent code takes the attempt here, and any other code takes it in allauth's check. A matching sent code
    confirms the user's TOTP authenticator, so allauth records the same ``mfa`` authentication as for an app code.
    """

    def clean_code(self):
        code = self.cleaned_data["code"]
        if matches_code(context.request, self.user, SECOND_FACTOR, code):
            authenticator = Authenticator.objects.filter(user=self.user, type=Authenticator.Type.TOTP).first()
            if authenticator is not None:
                # allauth's check counts second-factor attempts under its own key, and it has no public function for
                # that count, so the internal check_rate_limit keeps sent codes and app codes on one count.
                clear_rate_limit = check_rate_limit(self.user)
                discard_code(context.request, SECOND_FACTOR)
                authenticator.user = self.user
                self.authenticator = authenticator
                clear_rate_limit()
                return code
        code = super().clean_code()
        discard_code(context.request, SECOND_FACTOR)
        return code


class AuthenticateInput(SentCodeMixin, AllAuthAuthenticateInput):
    """The second-factor step of sign-in, which ``AllAuthTwoFactorAuthView`` takes."""


class ReauthenticateInput(SentCodeMixin, AllAuthReauthenticateInput):
    """A second-factor reauthentication, which ``AllAuthMFAReauthenticateView`` takes."""
