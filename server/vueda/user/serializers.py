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

import copy
from collections.abc import Mapping
from functools import partial

from allauth.mfa.models import Authenticator
from dj_rest_auth.app_settings import api_settings as rest_auth_settings
from dj_rest_auth.serializers import TokenSerializer
from django.contrib.auth import SESSION_KEY
from django.contrib.auth import authenticate
from django.contrib.auth import get_user_model
from django.contrib.auth import password_validation
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from phonenumber_field.validators import validate_international_phonenumber
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError
from rest_framework.fields import get_error_detail

from vueda.core.exceptions import ReauthenticationRequired
from vueda.core.exceptions import VuedaValidationError
from vueda.core.installed_apps import workflow_is_installed
from vueda.core.reauthentication import did_recently_authenticate
from vueda.core.reauthentication import required_flow
from vueda.core.serializers import FormattedNameSerializerMixin
from vueda.core.serializers import VuedaExpandableFieldsSerializerMixin
from vueda.core.serializers import VuedaSerializer
from vueda.user.fields import TOTPMethodChoiceField
from vueda.user.models import TOTPDevice
from vueda.user.validators import validate_ascii_email_local_part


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


def _signed_in_by_session(request, user):
    """Return whether ``user`` is signed in through ``request``'s session, where a reauthentication is recorded."""
    session = getattr(request, "session", None)
    # Django stores the signed-in user's key in the session as its primary key field writes it as text.
    return session is not None and session.get(SESSION_KEY) == user._meta.pk.value_to_string(user)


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
        """
        Validate ``data``, leaving out an empty password when the write asks for a welcome email.

        A write that sets ``send_welcome_email_on_create`` and sends no password, or an empty one, sets no password.
        The user then chooses one through the welcome email, and a create stores an unusable password until then.
        The rule depends only on the data, not on this serializer object, so it holds for every serializer that
        validates the same row: a nested write validates a row once for its parent and again when it saves the row.
        The caller's ``data`` is copied, not changed.

        Non-mapping data, such as a bare primary key, reaches the base class unchanged, which reports it.
        """
        self._check_target_user()
        if isinstance(data, Mapping) and data.get("send_welcome_email_on_create") and not data.get("password"):
            # A shallow copy. QueryDict.copy() deep-copies, which fails on an uploaded file that Django spooled to
            # disk. copy.copy keeps a QueryDict mutable and keeps its repeated values.
            data = copy.copy(data) if isinstance(data, dict) else dict(data)
            data.pop("password", None)
            data.pop("password_confirm", None)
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

    def validate_email(self, value):
        """
        Refuse a new address with a non-ASCII character before the ``@``, as ``validate_ascii_email_local_part``
        describes. An unchanged address passes, so a user whose stored address predates the rule can still be edited.
        """
        saved = self._saved_user()
        if saved is None or saved.email != value:
            try:
                validate_ascii_email_local_part(value)
            except DjangoValidationError as exc:
                raise serializers.ValidationError(exc.messages, code="email_local_part_not_ascii") from exc
        return value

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
        """
        actor = getattr(self.context.get("request"), "user", None)
        if actor is None or actor.is_superuser:
            return groups

        current = set(self.instance.groups.all()) if isinstance(self.instance, User) and self.instance.pk else set()
        changed = current.symmetric_difference(groups)
        if not changed:
            return groups
        access = self._requester_access(actor)
        denials_after = set().union(*(_state_rules(group, grant_or_deny=False) for group in groups))

        def may_change(group):
            if not all(_covers(access, grant, denials_after) for grant in _group_grants(group)):
                return False
            if group in current and group not in groups:
                lifted = _state_rules(group, grant_or_deny=False) - denials_after
                return all(_covers(access, denial, set()) for denial in lifted)
            return True

        refused = sorted(group.name for group in changed if not may_change(group))
        if refused:
            raise VuedaValidationError(f"You may not add or remove these groups: {', '.join(refused)}.")
        return groups

    def validate(self, attrs):
        """
        Check the password that the write sends, after every field has validated.

        A signed-in requesting user must have reauthenticated recently to create a user, to set any password, or to
        change the email address of an existing user, as ``_check_recent_reauthentication`` describes. That check
        runs after field validation and before the password validators.

        A ``password_confirm`` that differs from ``password`` fails under ``password_confirm``. The password then
        runs through ``AUTH_PASSWORD_VALIDATORS`` with the user that the write leaves: the saved user with the
        write's values applied on an update, or a new unsaved user on a create. A validator that compares the
        password with the account, such as ``UserAttributeSimilarityValidator``, therefore sees the email and name
        that the same write sends. Django's ``createsuperuser`` validates against an unsaved user in the same way.
        A refused password fails under ``password``, with one message for each validator that refuses it. One response
        reports both errors.

        A write that sends no password runs no password check. ``to_internal_value`` leaves out the empty password of
        a welcome-email write, so such a write runs none either.

        A subclass that overrides ``validate`` must call ``super().validate(attrs)``. Without that call, no
        reauthentication, password validator, or ``password_confirm`` check runs, and ``VuedaSerializer.validate``
        no longer refuses fields that the serializer does not have. To refuse a password for a reason of your own,
        override ``validate_password``, which runs first, and return the value.
        """
        attrs = super().validate(attrs)
        password = attrs.get("password")
        if password is not None or self._saved_user() is None or self._changes_email(attrs):
            self._check_recent_reauthentication(attrs)
        errors = {}
        if "password_confirm" in attrs and attrs["password_confirm"] != password:
            errors["password_confirm"] = ["Password and Confirm Password must be the same."]
        if password is not None:
            try:
                password_validation.validate_password(password, self._user_after_write(attrs))
            except DjangoValidationError as error:
                errors["password"] = get_error_detail(error)
        if errors:
            raise VuedaValidationError(errors)
        return attrs

    def validate_password(self, value):
        """
        Return ``value``. This field-level hook runs before ``validate``, which checks the password.

        A subclass can override the hook to refuse a password for a reason of its own, and calls
        ``super().validate_password(value)``. ``validate`` runs ``AUTH_PASSWORD_VALIDATORS`` afterwards, against the
        account that the write leaves.
        """
        return value

    def validate_password_confirm(self, value):
        """
        Return ``value``. This field-level hook runs before ``validate``, which compares it with ``password``.

        A subclass can override the hook and calls ``super().validate_password_confirm(value)``.
        """
        return value

    def _saved_user(self):
        """Return the saved user that this write updates, or ``None`` for a create.

        It is the user that a top-level write updates, or the one that a nested row names, as ``_find_link_rule_row``
        finds it.
        """
        saved = self._link_rule_row if isinstance(self._link_rule_row, User) else self.instance
        return saved if isinstance(saved, User) else None

    def _changes_email(self, attrs):
        """Return whether the write changes the email address of an existing user.

        A password reset sends its link to that address, so changing it is a way to take over the account. An update
        form sends every field, and it resends the saved address unchanged, which is no change. Any other difference
        counts, even one of letter case only, because a looser comparison can treat two different mailboxes as one.
        A create has no saved address to change. ``validate`` asks for a reauthentication on every create.
        """
        saved = self._saved_user()
        return saved is not None and "email" in attrs and attrs["email"] != saved.email

    def _check_recent_reauthentication(self, attrs):
        """
        Refuse a write unless the user reauthenticated recently.

        ``validate`` calls this method for a write that creates a user, sets a password, or changes an email address.

        A signed-in user must have reauthenticated within ``ACCOUNT_REAUTHENTICATION_TIMEOUT``, as
        ``did_recently_authenticate`` decides, whether the account is their own or another user's. Without the
        check, someone with a stolen session could set the password of the account, or of any account that the user
        may update. They could also change its email address, then set a new password through a password reset. Or
        they could create a user of their own, with a password or with a welcome email to their own address, and keep
        that access after the session ends. Every create is checked, so no combination of fields avoids the rule.
        Otherwise the write raises ``ReauthenticationRequired``, which answers ``401`` with
        ``Reauthentication required``.

        A user with neither a usable password nor a two-factor device, such as one who signs in through another
        provider, has no way to reauthenticate. They may still set their own password, which is how they get a way
        to reauthenticate, as allauth's own set-password flow allows. That is a deliberate trade-off: a stolen session
        of such a user can set a password that outlasts the session, but without it the user could never get one.
        Any other such write raises ``PermissionDenied`` with a message that says why: a new user, a change of their
        own email address, which gives them no way to reauthenticate, and either change on another user's account.

        Only a user who signed in through a session can reauthenticate, because the reauthentication is recorded in
        the session. So the check applies only to such a user, the case that a stolen session cookie creates. A
        client that authenticates in another way, such as with a token, has nothing to reauthenticate and passes.
        So do an anonymous request, such as a public sign-up that sets its own password, and a write without a
        request, such as one from a management command.

        ``_saved_user`` decides whether the account is the requesting user's own.
        """
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or not _signed_in_by_session(request, user):
            return
        if did_recently_authenticate(request):
            return
        if required_flow(user) is not None:
            raise ReauthenticationRequired()
        saved = self._saved_user()
        if saved is not None and saved.pk == user.pk and not self._changes_email(attrs):
            return
        raise PermissionDenied(
            "Set a password for your own account first. Until then, you may not create a user, change an email "
            "address, or set another user's password."
        )

    def _user_after_write(self, attrs):
        """
        Return an unsaved user that holds the values that the write leaves, for the password validators.

        An update starts from a copy of the saved user, so the saved row and ``self.instance`` stay as they were.
        The saved user is the one that a top-level write updates, or the one that a nested row names, as
        ``_find_link_rule_row`` finds it. A nested row has no ``instance`` while its parent validates it. Each
        submitted value of a concrete field other than the password replaces the copy's value. Relation fields are
        left out: the validators compare the password with plain values, and a nested write puts the related row's
        data there, which a foreign key does not accept.
        """
        saved = self._saved_user()
        user = User() if saved is None else copy.copy(saved)
        concrete_names = {field.name for field in User._meta.concrete_fields if not field.is_relation}
        for name, value in attrs.items():
            if name in concrete_names and name != "password":
                setattr(user, name, value)
        return user

    def create(self, validated_data):
        if "password_confirm" in validated_data:
            validated_data.pop("password_confirm")
        send_welcome_email_on_create = validated_data.pop("send_welcome_email_on_create", False)
        with transaction.atomic():
            # Without a password, create_user stores an unusable one.
            user = User.objects.create_user(**validated_data)
            if send_welcome_email_on_create:
                user.send_welcome_email()
        return user

    def update(self, instance, validated_data):
        password_changed = "password" in validated_data
        if password_changed:
            instance.set_password(validated_data.pop("password"))
        if "password_confirm" in validated_data:
            validated_data.pop("password_confirm")
        updated = super().update(instance, validated_data)
        if password_changed:
            self._keep_requester_signed_in(updated)
        return updated

    def _keep_requester_signed_in(self, user):
        """
        Keep the requesting user's session after they change their own password.

        Django ends every session whose password hash no longer matches. The change password route keeps the session
        that made the change, unless ``REST_AUTH["LOGOUT_ON_PASSWORD_CHANGE"]`` is set, and so does this method. The
        user's other sessions end.
        """
        request = self.context.get("request")
        requester = getattr(request, "user", None)
        if requester is None or requester.pk != user.pk or not _signed_in_by_session(request, requester):
            return
        if not rest_auth_settings.LOGOUT_ON_PASSWORD_CHANGE:
            # A session in the cache does not roll back with the database, so it changes only once the password has.
            transaction.on_commit(partial(update_session_auth_hash, request, user))


class GroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Group
        fields = ["id", "name"]


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(validators=[validate_ascii_email_local_part])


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
