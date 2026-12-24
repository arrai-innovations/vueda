"""User models and managers for VUEDA authentication with TOTP support."""

__all__ = (
    "TWO_FACTOR_AUTHENTICATION_OPTIONS",
    "AbstractVUEDAUser",
    "AbstractVUEDAUserMeta",
    "GroupChange",
    "TOTPDevice",
    "VUEDAUserManager",
)

from urllib.parse import urljoin

from allauth.mfa.models import Authenticator
from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import UserManager
from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F
from django.db.models.functions import Now
from django.utils import timezone
from hashids import Hashids
from phonenumber_field.modelfields import PhoneNumberField

from vueda.core.models import ActivatableBaseModel
from vueda.core.models import BaseModelMeta
from vueda.core.models import FormattedNameBaseModel
from vueda.core.models import VuedaModel
from vueda.core.tokens import Sha3PasswordResetTokenGenerator
from vueda.user.mixins import VUEDAPermissionsMixin
from vueda.user.validators import validate_ascii_email_local_part


class VUEDAUserManager(UserManager):
    """User manager that uses email as the unique identifier instead of username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        """
        Create and save a user with the given email and password.

        Raises ``ValueError`` when the address has a non-ASCII character before the ``@``, as
        ``validate_ascii_email_local_part`` describes.
        """
        email = self.normalize_email(email)
        try:
            validate_ascii_email_local_part(email)
        except ValidationError as exc:
            raise ValueError(exc.messages[0]) from exc
        # Lookup the real model class from the global app registry so this
        # manager method can be used in migrations. This is fine because
        # managers are by definition working on the real model.
        user = self.model(email=email, **extra_fields)
        user.password = make_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        """Create and save a regular (non-superuser) account."""
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        """Create and save a superuser account. Raises ``ValueError`` if ``is_superuser`` is not ``True``."""
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


class AbstractVUEDAUserMeta(BaseModelMeta):
    """Shared ``Meta`` options for all VUEDA user models: ordering, GIN indexes, and extra permissions."""

    ordering = ("-date_joined",)
    default_related_name = "users"
    indexes = [
        GinIndex(fields=["email"], name="gin_email_idx", opclasses=["gin_trgm_ops"]),
        GinIndex(fields=["name"], name="gin_name_idx", opclasses=["gin_trgm_ops"]),
    ]


class AbstractVUEDAUser(AbstractBaseUser, ActivatableBaseModel, FormattedNameBaseModel, VUEDAPermissionsMixin):
    """
    Default user for VUEDA

    Verses django default, it features:
    - row level permissions, via Meta.row_level_permissions.check_instance, see BaseRowLevelPermissions
    - workflow state permissions
    - email as the unique identifier
    - email as a case-insensitive unique field
    - name as a required field
    - name as a single field, instead of first_name and last_name
    - is_system flag
    """

    email = models.EmailField("email address", unique=True, db_collation="case_insensitive")
    name = models.CharField("name", max_length=255)
    # name matters, django contrib.auth.backends.ModelBackend.user_can_authenticate checks for is_active
    date_joined = models.DateTimeField("date joined", default=timezone.now)
    is_system = models.BooleanField(
        "system",
        default=False,
    )

    EMAIL_FIELD = "email"
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    formatted_name = models.GeneratedField(
        expression=F(EMAIL_FIELD),
        output_field=models.CharField(),
        db_persist=True,
    )

    objects = VUEDAUserManager()

    class Meta(AbstractVUEDAUserMeta):
        abstract = True

    def __str__(self):
        return f"{self.email}"

    def can_request_password_reset(self) -> bool:
        """
        Return whether the forgot password form sends this user a password reset link.

        The default accepts a user who has a usable password. It also accepts a user who has no usable password and
        has never signed in, such as a user whose welcome link expired. An empty ``last_login`` means that the user
        has never signed in through a session. The default refuses the system user. It also refuses a user who has
        signed in and has no usable password.

        Override this method when a user without a password signs in another way and may have an empty ``last_login``.
        Examples are a single sign-on account that exists before its first sign-in, and an account that authenticates
        only with API tokens. The forgot password view excludes an inactive user before it calls this method.
        """
        if self.is_system:
            return False
        return self.has_usable_password() or self.last_login is None

    def send_welcome_email(self) -> None:
        """Send a welcome email with a password-reset link to the user's email address."""
        self._send_reset_link_email("welcome_user")

    def send_password_reset_email(self) -> None:
        """
        Send the user a password reset link that another person asked VUEDA to send.

        The email uses the adapter's ``password_reset`` template. The link works for a user who has never set a
        password. The user's current password keeps working until they use the link to set a new one.
        """
        self._send_reset_link_email("password_reset")

    def _send_reset_link_email(self, code) -> None:
        """Send the adapter template that ``code`` names, with a new password reset link in its context."""
        from vueda.user.adapters import get_adapter

        context = {
            "reset_url": self.generate_reset_url(),
            "login_url": f"{settings.FRONTEND_DOMAIN}{settings.FRONTEND_LOGIN_URL}",
            "support_email": settings.SUPPORT_EMAIL,
        }
        get_adapter().send_mail(self.email, self.name, code, context)

    def generate_reset_url(self):
        """
        Generates a password reset URL for the given user.
        """
        token_generator = Sha3PasswordResetTokenGenerator()
        hashids = Hashids(min_length=16)
        return (
            urljoin(
                f"{settings.FRONTEND_DOMAIN}{settings.FRONTEND_RESET_URL}/",
                hashids.encode(self.pk),
            )
            + "?token="
            + token_generator.make_token(self)
        )


class GroupChange(models.Model):
    """
    For local use of the permission overview screen, where you can add/edit/delete
    groups, we need to keep track of group changes, since they don't have history.
    With this info, we can make migrations based on the changes.  In case permissions
    are deleted, we store the historical values from the permission, instead of a
    foreign key, since the ids can be different on machines where the migration is run.
    """

    ADDED = "added"
    ASSOCIATED = "associated"
    CHANGED = "changed"
    UNASSOCIATED = "unassociated"
    DELETED = "deleted"

    group_name = models.CharField(max_length=100, blank=True)
    group_name_old = models.CharField(max_length=100, blank=True)
    change_type = models.CharField(
        max_length=100,
        choices=(
            (ADDED, ADDED),
            (ASSOCIATED, ASSOCIATED),
            (CHANGED, CHANGED),
            (UNASSOCIATED, UNASSOCIATED),
            (DELETED, DELETED),
        ),
    )
    # The database's clock (the statement's time), as pghistory stamps workflow events with clock_timestamp(), so
    # makevuedamigrations orders group and workflow changes by one clock. The app server's clock can drift from it.
    when = models.DateTimeField(db_default=Now(), editable=False)
    historical_permission_codename = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_app_label = models.CharField(max_length=100, blank=True)
    historical_permission_content_type_model_name = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name = "group_change"
        verbose_name_plural = "group_changes"

    def __str__(self):
        return (
            f"Group {self.group_name} for permission {self.historical_permission_codename} "
            f"({self.historical_permission_content_type_app_label}, "
            f"{self.historical_permission_content_type_model_name}"
        )


TWO_FACTOR_AUTHENTICATION_OPTIONS = [
    ("sms", "Phone SMS"),
    ("email", "Email"),
    ("totp", "Time Based Key from an Authenticator App"),
]


class TOTPDevice(VuedaModel):
    """
    Stores a two-factor authentication device for a user. Links a ``django-allauth``
    ``Authenticator`` to a user and records the delivery method (TOTP app, SMS, or email)
    along with the relevant contact detail (phone number or email address).
    """

    authenticator = models.ForeignKey(Authenticator, on_delete=models.CASCADE, related_name="device")
    method = models.CharField(max_length=255, choices=TWO_FACTOR_AUTHENTICATION_OPTIONS)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="totp_devices",
    )
    phone_number = PhoneNumberField(blank=True, null=True)
    email = models.EmailField(blank=True, default="")
    formatted_name = None

    def __str__(self):
        return f"TOTP Device {self.method}"

    class Meta(BaseModelMeta):
        default_related_name = "totp_devices"
        constraints = [
            models.UniqueConstraint(
                fields=["authenticator", "method", "user"],
                name="uniq_authenticator_method_user",
            ),
        ]
        ordering = ["method"]

    def get_formatted_name(self) -> str:
        """Return the human-readable label for the authentication method."""
        return self.get_method_display()
