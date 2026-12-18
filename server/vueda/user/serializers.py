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


def _state_rules(group, grant_or_deny):
    """
    Return the workflow state rules of ``group`` that grant (``grant_or_deny=True``) or deny a permission.

    Each rule is a ``(permission, state_pk)`` pair, with the permission as ``<app_label>.<codename>``. The result
    is empty when the workflow app is not installed.
    """
    if not workflow_is_installed():
        return set()
    from vueda.workflow.models import StatePermission

    rules = StatePermission.objects.filter(group=group, grant_or_deny=grant_or_deny).values_list(
        "permission__content_type__app_label", "permission__codename", "state_id"
    )
    return {(f"{app_label}.{codename}", state_pk) for app_label, codename, state_pk in rules}


def _group_grants(group):
    """
    Return the grants that membership in ``group`` gives.

    A grant is a ``(permission, state_pk)`` pair. A model permission of the group has ``None`` for its state. A
    workflow state rule that grants a permission keeps its state. Deny rules are left out; ``_state_rules`` returns
    them.
    """
    permissions = group.permissions.values_list("content_type__app_label", "codename")
    grants = {(f"{app_label}.{codename}", None) for app_label, codename in permissions}
    return grants | _state_rules(group, grant_or_deny=True)


def _user_access(user):
    """
    Return the grants and the denials that ``user`` holds directly or through a group.

    Both are sets of ``(permission, state_pk)`` pairs, in the form that ``_group_grants`` uses. The grants are
    the user's own permission rows and the grants of each of their groups. For an active user, they also include
    every permission that ``User.get_all_permissions()`` returns, such as one from a project's authentication
    backend. The function reads the permission rows directly, so an inactive user counts with the grants from
    those rows that they would regain on reactivation. ``User.get_all_permissions()`` returns no permissions for
    an inactive user. The denials are the deny rules of the user's groups.

    The same function counts the requesting user and the user that they change, so both sides compare alike.
    """
    permissions = user.user_permissions.values_list("content_type__app_label", "codename")
    grants = {(f"{app_label}.{codename}", None) for app_label, codename in permissions}
    if user.is_active:
        grants |= {(permission, None) for permission in user.get_all_permissions()}
    denials = set()
    for group in user.groups.all():
        grants |= _group_grants(group)
        denials |= _state_rules(group, grant_or_deny=False)
    return grants, denials


def _covers(access, grant, other_denials):
    """
    Return whether a user with ``access``, from ``_user_access``, holds ``grant`` wherever the other side does.

    ``other_denials`` are the denials of the side that holds or receives ``grant``. A model permission, whose
    state is ``None``, includes every state grant of the same permission. A denial of the user takes the
    permission away in its state, because a deny rule overrides a grant there. That denial does not matter when
    the other side is under the same denial. A state grant that the other side's own denial cancels gives the
    other side nothing, so it counts as covered.
    """
    grants, denials = access
    permission, state_pk = grant
    if state_pk is not None and grant in other_denials:
        return True
    if (permission, None) not in grants and grant not in grants:
        return False
    if state_pk is None:
        return all(denial in other_denials for denial in denials if denial[0] == permission)
    return grant not in denials or grant in other_denials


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


class GroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Group
        fields = ["id", "name"]


class UserSerializer(VuedaSerializer):
    """
    This is a public API, don't just change it without considering the impact.

    This is used to list, create, update, and delete users.

    ``groups`` reads and writes group primary keys, as any other many-to-many relation does. ``e=groups`` expands each
    group to its ``id`` and ``name``. The field declares ``links_any_row=True``, so a write may name any group,
    including a group that the requesting user may not list. ``validate_groups`` decides which membership changes the
    requesting user may make.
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
            "groups",
            "password_confirm",
            "send_welcome_email_on_create",
        ] + VuedaSerializer.Meta.fields
        read_only_fields = ["date_joined"]
        extra_kwargs = {
            "password": {"write_only": True, "required": False},
            # validate_groups decides each membership change, so the field does not narrow the groups to those that
            # the requesting user may list. Narrowing would also keep each group that the user may not list when a
            # write leaves it out, so such a group could never be removed.
            "groups": {"links_any_row": True},
        }
        expandable_fields = {
            "groups": (GroupSerializer, {"many": True}),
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

    def _requester_access(self, actor):
        """Return ``_user_access(actor)``, computed once for this serializer."""
        cached = self.__dict__.get("_requester_access_cache")
        if cached is None or cached[0] != actor.pk:
            cached = (actor.pk, _user_access(actor))
            self._requester_access_cache = cached
        return cached[1]

    def _check_target_user(self):
        """
        Refuse an update of another user who holds access that the requesting user lacks.

        The check runs for every update of another user, whatever fields the request sends, before any field
        validates. It refuses a target who is a superuser or the system user (``is_system``). It also refuses a
        target who holds a grant that the requesting user does not hold in the same states. ``_user_access`` counts
        both sides, so workflow state grants and deny rules count on both sides, and an inactive target counts with
        the grants that it would regain on reactivation. Access that a project's rules give through row ownership,
        such as a ``RowLevelPermissions`` rule, does not count.

        A user may always update their own account, and a superuser may update any user. Without a requesting
        user, as in a management command, every update passes. A refused update raises ``PermissionDenied``, which
        answers ``403``.
        """
        actor = getattr(self.context.get("request"), "user", None)
        target = self.instance
        if actor is None or actor.is_superuser or not isinstance(target, User) or target.pk == actor.pk:
            return
        refused = target.is_superuser or getattr(target, "is_system", False)
        if not refused:
            access = self._requester_access(actor)
            target_grants, target_denials = _user_access(target)
            refused = not all(_covers(access, grant, target_denials) for grant in target_grants)
        if refused:
            raise PermissionDenied("You may not change a user who holds permissions that you do not hold.")

    def validate_groups(self, groups):
        """
        Return ``groups`` when the requesting user may make each group change that it describes.

        A change adds the saved user to a group or removes them from one. The requesting user may change a group
        only when they hold every grant that the group gives: its model permissions, and each permission that one
        of its workflow state rules grants in a state. ``_user_access`` counts the requesting user's grants and
        denials, and ``_covers`` compares them. A denial of the requesting user means that they do not hold the
        denied permission in that state, unless the saved user is under the same denial after the change.

        Removing a group also lifts the permissions that its state rules deny, unless another of the saved user's
        groups after the change denies the same permission in the same state. The requesting user may remove such
        a group only when they hold each lifted permission in its state and are not under the same denial
        themselves. A user under the denial therefore cannot remove the group, including from their own account.

        A superuser may change any group. A group that the saved user belongs to and that ``groups`` keeps is not a
        change, so an update form can resend it. Without a requesting user, as in a management command, every
        change passes. A refused change raises a validation error under ``groups`` that names the refused groups.

        The check applies to a primary key write and to a write that names ``groups`` in ``nw``. ``_groups_after``
        describes how it reads the groups of each.
        """
        actor = getattr(self.context.get("request"), "user", None)
        if actor is None or actor.is_superuser:
            return groups

        current = set(self.instance.groups.all()) if isinstance(self.instance, User) and self.instance.pk else set()
        after = self._groups_after(groups)
        changed = current.symmetric_difference(after)
        if not changed:
            return groups
        access = self._requester_access(actor)
        denials_after = set().union(*(_state_rules(group, grant_or_deny=False) for group in after))

        def may_change(group):
            if not all(_covers(access, grant, denials_after) for grant in _group_grants(group)):
                return False
            if group in current and group not in after:
                lifted = _state_rules(group, grant_or_deny=False) - denials_after
                return all(_covers(access, denial, set()) for denial in lifted)
            return True

        refused = sorted(group.name for group in changed if not may_change(group))
        if refused:
            raise VuedaValidationError(f"You may not add or remove these groups: {', '.join(refused)}.")
        return groups

    def _groups_after(self, groups):
        """
        Return the existing groups that the saved user belongs to after the write, as a set of ``Group`` rows.

        ``groups`` is the validated value of the ``groups`` field. A primary key write validates to ``Group`` rows.
        A write that names ``groups`` in ``nw`` validates each row to the nested serializer's data, which holds no
        primary key. The keys then come from the submitted rows. A submitted key that names no group has already
        failed validation. A row without a key creates a group, which the registered ``Group`` viewset must allow.
        The new group does not exist yet and grants nothing, so it is left out.
        """
        if all(isinstance(group, Group) for group in groups):
            return set(groups)
        entries = self._link_rule_data.get("groups")
        if not isinstance(entries, list):
            return set()
        pks = {self._nested_entry_key(Group, entry) for entry in entries if isinstance(entry, Mapping)}
        pks.discard(None)
        return set(Group.objects.filter(pk__in=pks))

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
        """
        Create the user with ``User.objects.create_user()``, then save the user's relations.

        ``create_user()`` cannot take a many-to-many value such as ``groups``, so the groups are set after the row
        exists. A relation that the write names in ``nw`` saves as ``VuedaSerializer`` saves it on any create. The
        user row and its relations save in one transaction, so a failure leaves no user behind.
        """
        if "password_confirm" in validated_data:
            validated_data.pop("password_confirm")
        send_welcome_email_on_create = validated_data.pop("send_welcome_email_on_create", False)
        relations, reverse_relations = self._extract_relations(validated_data)
        many_to_many_names = {field.name for field in User._meta.many_to_many}
        many_to_many = {name: validated_data.pop(name) for name in tuple(validated_data) if name in many_to_many_names}
        with transaction.atomic():
            self.update_or_create_direct_relations(validated_data, relations)
            user = User.objects.create_user(**validated_data)
            for name, rows in many_to_many.items():
                getattr(user, name).set(rows)
            self.update_or_create_reverse_relations(user, reverse_relations)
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
