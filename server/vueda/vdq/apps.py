"""AppConfig for the vueda.vdq application."""

__all__ = (
    "VdqConfig",
    "register_vueda_emails",
)

from datetime import timedelta

from django.apps import AppConfig
from django.conf import settings
from django.core import checks
from django.core.exceptions import ImproperlyConfigured

from vueda.core.installed_apps import workflow_is_installed
from vueda.info import register
from vueda.vdq.registry import SECURITY_CATEGORY
from vueda.vdq.registry import STANDARD_CATEGORY
from vueda.vdq.registry import register_email
from vueda.vdq.registry import register_email_category


class VdqConfig(AppConfig):
    name = "vueda.vdq"
    label = "vueda_vdq"
    verbose_name = "VUEDA Dispatch Queue"

    def __init__(self, app_name, app_module):
        super().__init__(app_name, app_module)
        if not workflow_is_installed():
            raise ImproperlyConfigured("'vueda.vdq' requires 'vueda.workflow' in INSTALLED_APPS.")

    def ready(self):
        from vueda.vdq.checks import check_email_registry
        from vueda.vdq.serializers import QueueItemSerializer
        from vueda.vdq.serializers import SentItemSerializer
        from vueda.vdq.viewsets import SendQueueViewSet
        from vueda.vdq.viewsets import SentItemViewSet

        register(SentItemSerializer, SentItemViewSet)
        register(QueueItemSerializer, SendQueueViewSet)
        register_vueda_emails()
        checks.register(check_email_registry)


def _password_reset_timeout() -> timedelta:
    return timedelta(seconds=settings.PASSWORD_RESET_TIMEOUT)


def _sent_code_timeout() -> timedelta:
    return timedelta(seconds=settings.VUEDA_MFA_SENT_CODE_TIMEOUT)


def register_vueda_emails():
    """
    Register VUEDA's two email categories and the emails that VUEDA sends itself.

    The reset links, from the forgot password form or from staff, and the welcome link stay valid for
    ``PASSWORD_RESET_TIMEOUT`` seconds, and a sent sign-in code for
    ``VUEDA_MFA_SENT_CODE_TIMEOUT`` seconds, so their content expires at the same time. A project moves these emails
    into its own categories with ``override_email_category``.
    """
    register_email_category(STANDARD_CATEGORY, content_permission="vueda_vdq.read_standard_content")
    register_email_category(SECURITY_CATEGORY, content_permission="vueda_vdq.read_security_content")
    register_email("forgot_password", category=SECURITY_CATEGORY, content_expires_after=_password_reset_timeout)
    register_email("welcome_user", category=SECURITY_CATEGORY, content_expires_after=_password_reset_timeout)
    # The password reset link that a member of staff sends. A project whose adapter does not send it yet is not
    # affected by registering it.
    register_email("password_reset", category=SECURITY_CATEGORY, content_expires_after=_password_reset_timeout)
    register_email("totp_code", category=SECURITY_CATEGORY, content_expires_after=_sent_code_timeout)
