"""DRF serializers for user authentication, profile management, and TOTP devices."""

__all__ = (
    "AuthenticatorSerializer",
    "ForgotPasswordSerializer",
    "GroupSerializer",
    "LoginSerializer",
    "ResetPasswordSerializer",
    "TOTPDeviceSerializer",
    "TOTPSetupSerializer",
    "UserSerializer",
    "VuedaTokenSerializer",
    "WhoIsSerializer",
)

from collections.abc import Mapping

from allauth.mfa.models import Authenticator
from dj_rest_auth.serializers import TokenSerializer
from django.contrib.auth import authenticate
from django.contrib.auth import get_user_model
from django.contrib.auth import password_validation
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from phonenumber_field.validators import validate_international_phonenumber
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError

from vueda.core.exceptions import VuedaValidationError
from vueda.core.installed_apps import workflow_is_installed
from vueda.core.reauthentication import did_recently_authenticate
from vueda.core.reauthentication import required_flow
from vueda.core.serializers import FormattedNameSerializerMixin
from vueda.core.serializers import VuedaExpandableFieldsSerializerMixin
from vueda.core.serializers import VuedaSerializer
from vueda.user.fields import TOTPMethodChoiceField
from vueda.user.models import TOTPDevice


User = get_user_model()


def _group_permissions(group):
    """
    Return the names of the permissions that ``group`` grants or that a workflow state rule names for it.

    Each name has the form ``<app_label>.<codename>``, as ``User.get_all_permissions()`` returns it. The state
    rules count whether they grant or deny, because joining or leaving the group changes what they allow.
    """
    permissions = group.permissions.values_list("content_type__app_label", "codename")
    names = {f"{app_label}.{codename}" for app_label, codename in permissions}
    if workflow_is_installed():
        from vueda.workflow.models import StatePermission

        state_permissions = StatePermission.objects.filter(group=group).values_list(
            "permission__content_type__app_label", "permission__codename"
        )
        names.update(f"{app_label}.{codename}" for app_label, codename in state_permissions)
    return names


def _user_permissions(user):
    """
    Return the names of the permissions that ``user`` holds directly or through a group.

    Each name has the form ``<app_label>.<codename>``. The names include the permissions that
    ``_group_permissions`` returns for each of the user's groups. The function reads the permission rows
    directly, so it returns them for an inactive user too. ``User.get_all_permissions()`` returns no
    permissions for an inactive user.
    """
    permissions = user.user_permissions.values_list("content_type__app_label", "codename")
    names = {f"{app_label}.{codename}" for app_label, codename in permissions}
    for group in user.groups.all():
        names |= _group_permissions(group)
    return names


class LoginSerializer(serializers.Serializer):
    """
    This is a custom login serializer that uses the email instead of the username.

    These fields are required to authenticate a user.
    """

    email = serializers.EmailField()
    password = serializers.CharField(style={"input_type": "password"})

    def validate(self, attrs):
        attrs = super().validate(attrs)
        email = attrs.get("email")
        password = attrs.get("password")
        user = authenticate(self.context["request"], username=email, password=password)

        if not user:
            msg = _("Invalid email or password, or user is inactive.")
            raise VuedaValidationError(msg)

        attrs["user"] = user
        return attrs


class WhoIsSerializer(VuedaSerializer):
    """
    This is a serializer for the current user, it is simpler than the other user serializers.

    These fields give the user information about themselves, after they login or when they return to the site.

    ``auth_pending_flow`` names the reauthentication flow the session owes: ``mfa_reauthenticate`` for a user
    with an MFA authenticator, and ``reauthenticate`` for a user with only a password. A sign-in does not count
    as a reauthentication, so a user who has just signed in owes their flow. The value is ``None`` when the user
    reauthenticated within ``ACCOUNT_REAUTHENTICATION_TIMEOUT``. It is also ``None`` for a user with neither a
    usable password nor an MFA authenticator; that user has no flow to complete, and ``recent_auth_required``
    refuses them. The value comes from ``vueda.core.reauthentication``, the same policy that
    ``recent_auth_required`` enforces, so the client shows the form that the server accepts.
    """

    groups = serializers.SlugRelatedField(many=True, queryset=Group.objects.all(), slug_field="name")
    auth_pending_flow = serializers.SerializerMethodField()

    class Meta(VuedaSerializer.Meta):
        model = User
        fields = [
            "id",
            "email",
            "name",
            "groups",
            "is_superuser",
            "totp_devices",
            "auth_pending_flow",
        ] + VuedaSerializer.Meta.fields

    def get_fields(self):
        fields = super().get_fields()

        user = None
        if "request" in self.context and self.context["request"].user:
            user = self.context["request"].user

        if user != self.instance:
            del fields["groups"]
            del fields["is_superuser"]
            del fields["available_actions"]

        return fields

    def get_auth_pending_flow(self, _) -> str | None:
        request = self.context.get("request")
        if request is None or did_recently_authenticate(request):
            return None
        return required_flow(request.user)


class UserSerializer(VuedaSerializer):
    """
    This is a public API, don't just change it without considering the impact.

    This is used to list, create, update, and delete users.
    """

    password_confirm = serializers.CharField(write_only=True, required=False)
    send_welcome_email_on_create = serializers.BooleanField(write_only=True, required=False, default=False)
    TEMPORARY_PASSWORD = "TEMPORARY_DUMMY_PASSWORD"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._used_temp_password = False

    class Meta(VuedaSerializer.Meta):
        model = User
        fields = [
            "id",
            "email",
            "name",
            "password",
            "date_joined",
            "is_active",
            "last_login",
            "password_confirm",
            "send_welcome_email_on_create",
        ] + VuedaSerializer.Meta.fields
        read_only_fields = ["date_joined"]
        extra_kwargs = {"password": {"write_only": True, "required": False}}
        expandable_fields = {
            "groups": (
                serializers.SlugRelatedField,
                {"many": True, "queryset": Group.objects.all(), "slug_field": "name"},
            ),
        }
        expandable_fields.update(VuedaSerializer.Meta.expandable_fields)

    def to_internal_value(self, data):
        self._check_target_user()
        self._used_temp_password = False
        # Guard against non-mapping data (e.g. a bare pk submitted while this field is expanded)
        # so the base serializer's own "Expected a dictionary" validation error can be raised,
        # rather than an AttributeError from calling .get() below.
        if self.instance is None and isinstance(data, Mapping):
            send_welcome_email = data.get("send_welcome_email_on_create", False)
            password = data.get("password")

            if send_welcome_email and not password:
                data["password"] = self.TEMPORARY_PASSWORD
                data["password_confirm"] = self.TEMPORARY_PASSWORD
                self._used_temp_password = True

        return super().to_internal_value(data)

    def _check_target_user(self):
        """
        Refuse an update of another user who is a superuser or holds a permission that the requesting user lacks.

        The check runs for every update of another user, whatever fields the request sends, before any field
        validates. A user may always update their own account, and a superuser may update any user. The target's
        permissions are the ones that ``_user_permissions`` returns, so an inactive target counts with the
        permissions that it would regain on reactivation. Without a requesting user, as in a management command,
        every update passes. A refused update raises ``PermissionDenied``, which answers ``403``.
        """
        actor = getattr(self.context.get("request"), "user", None)
        target = self.instance
        if actor is None or actor.is_superuser or not isinstance(target, User) or target.pk == actor.pk:
            return
        if target.is_superuser or not _user_permissions(target) <= actor.get_all_permissions():
            raise PermissionDenied("You may not change a user who holds permissions that you do not hold.")

    def validate_groups(self, groups):
        """
        Return ``groups`` when the requesting user may make each group change that it describes.

        A change adds the saved user to a group or removes them from one. The requesting user may change a group
        only when they hold every permission that the group names. Those are the group's own permissions and the
        permissions of the workflow state rules that grant or deny something to the group. A superuser may change
        any group. A group that the saved user belongs to and that ``groups`` keeps is not a change, so an update
        form can resend it. Without a requesting user, as in a management command, every change passes.

        A refused change raises a validation error under ``groups`` that names the refused groups.
        """
        actor = getattr(self.context.get("request"), "user", None)
        if actor is None or actor.is_superuser:
            return groups

        current = set(self.instance.groups.all()) if isinstance(self.instance, User) and self.instance.pk else set()
        held = actor.get_all_permissions()
        refused = sorted(
            group.name for group in current.symmetric_difference(groups) if not _group_permissions(group) <= held
        )
        if refused:
            raise VuedaValidationError(f"You may not add or remove these groups: {', '.join(refused)}.")
        return groups

    def validate_password(self, value):
        try:
            password_validation.validate_password(value, self.instance)
        except ValidationError as err:
            raise VuedaValidationError(" ".join(err))
        return value

    def validate_password_confirm(self, value):
        password = self.initial_data.get("password")
        if password != value:
            raise VuedaValidationError("Password and Confirm Password must be the same.")
        return value

    def create(self, validated_data):
        if "password_confirm" in validated_data:
            validated_data.pop("password_confirm")
        send_welcome_email_on_create = validated_data.pop("send_welcome_email_on_create", False)
        with transaction.atomic():
            user = User.objects.create_user(**validated_data)
            if self._used_temp_password:
                user.set_unusable_password()
                user.save()
            if send_welcome_email_on_create:
                user.send_welcome_email()
        return user

    def update(self, instance, validated_data):
        if "password" in validated_data:
            password = validated_data.pop("password")
            instance.set_password(password)
        if "password_confirm" in validated_data:
            validated_data.pop("password_confirm")
        return super().update(instance, validated_data)


class GroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Group
        fields = ["id", "name"]


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ResetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField()
    password_confirm = serializers.CharField()
    pk = serializers.CharField()
    token = serializers.CharField()

    class Meta:
        extra_kwargs = {"password": {"write_only": True, "required": True}, "password_confirm": {"required": True}}

    def validate(self, data):
        if data["password"] != data["password_confirm"]:
            raise VuedaValidationError("Password and Confirm Password must be the same.")

        return data

    def validate_password(self, value):
        try:
            password_validation.validate_password(value, self.instance)
        except ValidationError as err:
            raise VuedaValidationError(" ".join(err))
        return value


# If you have "TOKEN_MODEL": None in settings, then you will need to
# use this token serializer in order to generate API documentation.
# https://github.com/iMerica/dj-rest-auth/issues/517
class VuedaTokenSerializer(TokenSerializer, serializers.ModelSerializer):
    def get_fields(self):
        return {}


class AuthenticatorSerializer(serializers.Serializer):
    class Meta:
        model = Authenticator
        fields = ["id", "created_at", "last_used_at", "type"]


class TOTPSetupSerializer(serializers.Serializer):
    method = TOTPMethodChoiceField(
        required=True,
    )
    destination = serializers.CharField(required=False, allow_blank=True)

    def validate(self, data):
        method = data.get("method")
        destination = data.get("destination")

        if method == "email":
            if not destination:
                raise VuedaValidationError({"destination": "Email address is required for email method."})
            try:
                validate_email(destination)
            except DjangoValidationError:
                raise VuedaValidationError({"destination": "Enter a valid email address."})

        elif method == "sms":
            if not destination:
                raise VuedaValidationError({"destination": "Phone number is required for SMS method."})

            try:
                validate_international_phonenumber(destination)
            except DjangoValidationError:
                raise VuedaValidationError({"destination": "Enter a valid phone number."})

        return data


class TOTPDeviceSerializer(
    serializers.ModelSerializer, VuedaExpandableFieldsSerializerMixin, FormattedNameSerializerMixin
):
    created_at = serializers.SerializerMethodField()
    last_used_at = serializers.SerializerMethodField()
    method = TOTPMethodChoiceField()
    formatted_name = serializers.SerializerMethodField()

    class Meta:
        model = TOTPDevice
        fields = [
            "id",
            "created_at",
            "method",
            "last_used_at",
            "user",
            "phone_number",
            "email",
            "formatted_name",
        ]
        read_only_fields = fields

    def get_created_at(self, obj):
        return obj.authenticator.created_at

    def get_last_used_at(self, obj):
        return obj.authenticator.last_used_at
