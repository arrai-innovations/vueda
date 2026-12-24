import json
import re
import time
from http import HTTPStatus
from types import SimpleNamespace
from typing import ClassVar

import pytest
from allauth.mfa.totp.internal.auth import TOTP
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.test import RequestFactory
from django.urls import resolve
from django.urls import reverse
from django.utils import timezone
from hashids import Hashids
from rest_framework.test import APIClient
from rest_framework.test import APIRequestFactory

from tests.conftest import TOTP_SECRET
from tests.conftest import BaseTestGroupMixin
from tests.conftest import BaseTestUserMixin
from tests.conftest import current_totp_code
from tests.conftest import reauthenticate_with_password
from tests.conftest import reauthenticate_with_second_factor
from tests.conftest import response_body
from tests.conftest import sign_in
from vueda.core.tokens import Sha3PasswordResetTokenGenerator
from vueda.user.models import GroupChange
from vueda.user.models import TOTPDevice
from vueda.user.serializers import UserSerializer
from vueda.user.views import PermissionDeleteView
from vueda.user.views import PermissionSaveView
from vueda.user.views import VuedaForgotPasswordView
from vueda.vdq.models import QueueItem


GROUP_EDIT_CODENAMES = ("create_group", "update_group", "delete_permission")


@pytest.mark.django_db
class TestWhoIsView(BaseTestUserMixin, BaseTestGroupMixin):
    groups_to_create: ClassVar[dict] = {
        "Timesheet Reader": [
            ("timesheet", "Timesheet", "read"),
        ],
    }

    users_to_create: ClassVar[dict] = {
        "test_user+timesheet+reader@domain.invalid": {
            "name": "Test User reader",
            "password": "testpass",
            "groups": ["Timesheet Reader"],
        },
    }

    def test_as_user(self, api_client):
        user = self.users["test_user+timesheet+reader@domain.invalid"]
        api_client.force_authenticate(user=user)

        url = reverse("who-is")
        response = api_client.get(url, format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data) == {
            "id",
            "email",
            "name",
            "groups",
            "is_superuser",
            "formatted_name",
            "totp_devices",
            "auth_pending_flow",
            "object_revision",
        }
        assert response.data["email"] == "test_user+timesheet+reader@domain.invalid"
        assert response.data["formatted_name"] == response.data["email"]


@pytest.fixture
def group_editor(db):
    user = get_user_model().objects.create_user(
        email="group-editor@domain.invalid",
        password="testpass",
        name="Group Editor",
    )
    user.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="auth", codename__in=GROUP_EDIT_CODENAMES)
    )
    return user


@pytest.fixture
def plain_user(db):
    return get_user_model().objects.create_user(
        email="plain-user@domain.invalid",
        password="testpass",
        name="Plain User",
    )


@pytest.mark.django_db
class TestPermissionGroupEditViews:
    def _save(self, user, permission, group_name):
        request = RequestFactory().post(
            "/",
            data=json.dumps({"permissionId": str(permission.pk), "groupId": None, "groupName": group_name}),
            content_type="application/json",
        )
        request.user = user
        return PermissionSaveView.as_view()(request)

    def _delete(self, user, permission, group):
        request = RequestFactory().delete("/")
        request.user = user
        return PermissionDeleteView.as_view()(request, permission_id=permission.pk, group_id=group.pk)

    def test_save_allowed_with_auth_group_permissions(self, group_editor):
        permission = Permission.objects.get(content_type__app_label="auth", codename="read_group")

        response = self._save(group_editor, permission, "Editors")

        assert response.status_code == HTTPStatus.OK
        assert Group.objects.get(name="Editors").permissions.filter(pk=permission.pk).exists()

    def test_save_denied_without_auth_group_permissions(self, plain_user):
        permission = Permission.objects.get(content_type__app_label="auth", codename="read_group")

        with pytest.raises(PermissionDenied):
            self._save(plain_user, permission, "Editors")

        assert not Group.objects.filter(name="Editors").exists()

    def test_delete_allowed_with_auth_group_permissions(self, group_editor):
        permission = Permission.objects.get(content_type__app_label="auth", codename="read_group")
        group = Group.objects.create(name="Editors")
        group.permissions.add(permission)

        response = self._delete(group_editor, permission, group)

        assert response.status_code == HTTPStatus.OK
        assert not group.permissions.filter(pk=permission.pk).exists()

    def test_delete_of_the_last_permission_keeps_the_group_and_its_members(self, group_editor, plain_user):
        permission = Permission.objects.get(content_type__app_label="auth", codename="read_group")
        group = Group.objects.create(name="Editors")
        group.permissions.add(permission)
        plain_user.groups.add(group)

        response = self._delete(group_editor, permission, group)

        assert response.status_code == HTTPStatus.OK
        group.refresh_from_db()
        assert not group.permissions.exists()
        assert plain_user.groups.filter(pk=group.pk).exists()
        assert list(GroupChange.objects.values_list("group_name", "change_type")) == [
            ("Editors", GroupChange.UNASSOCIATED)
        ]

    def test_delete_denied_without_auth_group_permissions(self, plain_user):
        permission = Permission.objects.get(content_type__app_label="auth", codename="read_group")
        group = Group.objects.create(name="Editors")
        group.permissions.add(permission)

        with pytest.raises(PermissionDenied):
            self._delete(plain_user, permission, group)

        assert group.permissions.filter(pk=permission.pk).exists()


@pytest.fixture
def sent(monkeypatch):
    """Record each email the password views ask the account adapter to send."""
    sent = []

    class RecordingAdapter:
        def send_mail(self, to_email, to_name, code, context):
            sent.append((to_email, code))

    monkeypatch.setattr("vueda.user.views.get_adapter", RecordingAdapter)
    return sent


@pytest.mark.django_db
class TestVuedaForgotPasswordView:
    @staticmethod
    def request_reset(email):
        request = APIRequestFactory().post("/forgot-password/", {"email": email}, format="json")
        return VuedaForgotPasswordView.as_view()(request)

    def test_emails_a_reset_link_to_an_active_account(self, sent):
        get_user_model().objects.create_user(email="reset+active@domain.invalid", password="testpass", name="Active")

        response = self.request_reset("reset+active@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sent == [("reset+active@domain.invalid", "forgot_password")]

    def test_emails_the_stored_address_when_the_typed_address_differs_in_case(self, sent):
        get_user_model().objects.create_user(email="reset+case@domain.invalid", password="testpass", name="Case")

        response = self.request_reset("RESET+Case@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sent == [("reset+case@domain.invalid", "forgot_password")]

    @pytest.mark.parametrize(
        ("stored", "typed"),
        [
            ("sam@domain.invalid", "\u017fam@domain.invalid"),
            ("kim@domain.invalid", "\u212aim@domain.invalid"),
            ("ian@domain.invalid", "\u0131an@domain.invalid"),
            ("ian@domain.invalid", "\u0130an@domain.invalid"),
        ],
        ids=["long-s", "kelvin-sign", "dotless-i", "capital-i-with-dot"],
    )
    def test_refuses_a_look_alike_address_and_sends_nothing(self, sent, stored, typed):
        get_user_model().objects.create_user(email=stored, password="testpass", name="Real")

        response = self.request_reset(typed)

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert "email" in response.data
        assert sent == []

    @pytest.mark.parametrize("is_active", [False, None])
    def test_answers_the_same_for_an_inactive_or_unknown_address(self, sent, is_active):
        if is_active is not None:
            get_user_model().objects.create_user(
                email="reset+other@domain.invalid", password="testpass", name="Other", is_active=is_active
            )

        response = self.request_reset("reset+other@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sent == []

    def test_emails_a_user_who_has_no_password_and_has_never_signed_in(self, sent):
        user = get_user_model().objects.create_user(email="reset+new@domain.invalid", name="New")

        response = self.request_reset(user.email)

        assert not user.has_usable_password()
        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sent == [(user.email, "forgot_password")]

    @pytest.mark.parametrize(
        "account",
        [
            pytest.param({"password": None, "last_login": timezone.now()}, id="no password, has signed in"),
            pytest.param({"password": None, "is_system": True}, id="system user without a password"),
            pytest.param({"password": "testpass", "is_system": True}, id="system user with a password"),
            pytest.param({"password": None, "is_active": False}, id="inactive, no password"),
        ],
    )
    def test_answers_the_same_for_an_account_that_gets_no_link(self, sent, account):
        user = get_user_model().objects.create_user(email="reset+refused@domain.invalid", name="Refused", **account)

        refused = self.request_reset(user.email)
        unknown = self.request_reset("reset+unknown@domain.invalid")

        assert (refused.status_code, refused.data) == (unknown.status_code, unknown.data)
        assert refused.status_code == HTTPStatus.NO_CONTENT
        assert sent == []

    @pytest.mark.parametrize(
        ("is_active", "allowed", "emails"),
        [(True, False, 0), (True, True, 1), (False, True, 0)],
    )
    def test_a_project_can_override_the_rule_for_active_users(self, sent, monkeypatch, is_active, allowed, emails):
        user_model = get_user_model()
        # The default rule would decide the opposite for each active user.
        last_login = timezone.now() if allowed else None
        user = user_model.objects.create_user(
            email="reset+override@domain.invalid", name="Override", is_active=is_active, last_login=last_login
        )
        assert user.can_request_password_reset() is not allowed
        monkeypatch.setattr(user_model, "can_request_password_reset", lambda self: allowed)

        response = self.request_reset(user.email)

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert len(sent) == emails

    def test_a_user_whose_welcome_link_expired_sets_a_password_with_a_new_link(self, api_client, settings):
        def set_password(email_text):
            pk, token = re.search(r"/([^/\s]+)\?token=([^\s\"<]+)", email_text).groups()
            password = "tangerine-Kettle-42"
            return api_client.post(
                reverse("reset_password"),
                {"pk": pk, "token": token, "password": password, "password_confirm": password},
                format="json",
            )

        serializer = UserSerializer(
            data={"email": "reset+expired@domain.invalid", "name": "Expired", "send_welcome_email_on_create": True}
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        welcome_email = QueueItem.objects.get()
        # A token's age is counted in whole seconds, so a negative timeout expires a token that was just made.
        settings.PASSWORD_RESET_TIMEOUT = -1
        expired = set_password(welcome_email.anymail.text)
        settings.PASSWORD_RESET_TIMEOUT = 60 * 60 * 24

        requested = api_client.post(reverse("forgot_password"), {"email": user.email}, format="json")
        new_email = QueueItem.objects.exclude(pk=welcome_email.pk).get()
        reset = set_password(new_email.anymail.html)

        assert expired.status_code == HTTPStatus.BAD_REQUEST, response_body(expired)
        assert requested.status_code == HTTPStatus.NO_CONTENT, response_body(requested)
        assert list(new_email.anymail.to.values_list("email", flat=True)) == [user.email]
        assert reset.status_code == HTTPStatus.NO_CONTENT, response_body(reset)
        user.refresh_from_db()
        assert user.check_password("tangerine-Kettle-42")

    def test_applies_the_cooldown_whether_or_not_an_account_matches(self, sent):
        get_user_model().objects.create_user(email="reset+active@domain.invalid", password="testpass", name="Active")

        for email in ("reset+active@domain.invalid", "reset+unknown@domain.invalid"):
            assert self.request_reset(email).status_code == HTTPStatus.NO_CONTENT
            assert self.request_reset(email).status_code == HTTPStatus.TOO_MANY_REQUESTS

        assert sent == [("reset+active@domain.invalid", "forgot_password")]

    def test_applies_one_cooldown_to_every_spelling_that_matches_the_same_account(self, sent):
        get_user_model().objects.create_user(email="reset+fold@domain.invalid", password="testpass", name="Fold")

        first = self.request_reset("reset+fold@domain.invalid")
        # U+FF44 is a fullwidth "d". The account lookup folds it onto "d", so it names the same account.
        second = self.request_reset("reset+fold@\uff44omain.invalid")

        assert first.status_code == HTTPStatus.NO_CONTENT
        assert second.status_code == HTTPStatus.TOO_MANY_REQUESTS
        assert sent == [("reset+fold@domain.invalid", "forgot_password")]

    # Memcached refuses a key with a space, and the other backends warn. The warning fails this test.
    @pytest.mark.filterwarnings("error::django.core.cache.backends.base.CacheKeyWarning")
    def test_answers_an_address_whose_domain_folds_to_a_space(self, sent):
        # U+2002 is an en space. Django's validator accepts it in the domain, and NFKC folds it to an ASCII space.
        response = self.request_reset("reset+space@do\u2002main.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sent == []

    @staticmethod
    def fake_clock(monkeypatch, elapsed):
        """Make the view's clock report ``elapsed`` seconds for the request, and return the list of sleeps."""
        readings = iter((100.0, 100.0 + elapsed))
        sleeps = []
        monkeypatch.setattr(
            "vueda.user.views.time", SimpleNamespace(monotonic=lambda: next(readings), sleep=sleeps.append)
        )
        return sleeps

    @pytest.mark.parametrize("account_matches", [True, False])
    def test_pads_every_answer_to_the_minimum_response_time(self, sent, monkeypatch, settings, account_matches):
        settings.VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS = 1.0
        if account_matches:
            get_user_model().objects.create_user(email="reset+pad@domain.invalid", password="testpass", name="Pad")
        sleeps = self.fake_clock(monkeypatch, elapsed=0.25)

        response = self.request_reset("reset+pad@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sleeps == [pytest.approx(0.75)]
        assert len(sent) == (1 if account_matches else 0)

    def test_answers_and_waits_the_same_when_sending_the_email_fails(self, monkeypatch, settings, caplog):
        settings.VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS = 1.0
        get_user_model().objects.create_user(email="reset+fail@domain.invalid", password="testpass", name="Fail")

        class FailingAdapter:
            def send_mail(self, to_email, to_name, code, context):
                raise ConnectionRefusedError("mail server down")

        monkeypatch.setattr("vueda.user.views.get_adapter", FailingAdapter)
        sleeps = self.fake_clock(monkeypatch, elapsed=0.25)

        response = self.request_reset("reset+fail@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sleeps == [pytest.approx(0.75)]
        assert "could not be sent" in caplog.text

    def test_emails_the_account_whose_address_matches_when_a_look_alike_domain_also_matches(self, sent):
        get_user_model().objects.create_user(email="reset+two@domain.invalid", password="testpass", name="Real")
        # U+0131 is a dotless i. The case-insensitive lookup matches this domain too, and it is created last.
        get_user_model().objects.create_user(email="reset+two@doma\u0131n.invalid", password="testpass", name="Other")

        response = self.request_reset("reset+two@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sent == [("reset+two@domain.invalid", "forgot_password")]

    def test_answers_and_waits_the_same_when_the_account_check_fails(self, sent, monkeypatch, settings, caplog):
        settings.VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS = 1.0
        get_user_model().objects.create_user(email="reset+check@domain.invalid", password="testpass", name="Check")

        def fail_check(user):
            raise RuntimeError("a project's own rule failed")

        monkeypatch.setattr(get_user_model(), "can_request_password_reset", fail_check)
        sleeps = self.fake_clock(monkeypatch, elapsed=0.25)

        response = self.request_reset("reset+check@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sleeps == [pytest.approx(0.75)]
        assert sent == []
        assert "could not be sent" in caplog.text

    def test_a_failed_account_lookup_is_not_hidden(self, sent, monkeypatch):
        def fail_lookup(**lookup):
            raise OperationalError("database is down")

        monkeypatch.setattr(get_user_model().objects, "filter", fail_lookup)

        response = self.request_reset("reset+unknown@domain.invalid")

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert sent == []

    def test_the_routed_view_runs_outside_the_request_transaction(self):
        # With ATOMIC_REQUESTS, a transaction around the whole view would stay open while the view waits.
        assert "default" in resolve(reverse("forgot_password")).func._non_atomic_requests

    def test_does_not_wait_when_the_request_already_took_the_minimum(self, sent, monkeypatch, settings):
        settings.VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS = 1.0
        sleeps = self.fake_clock(monkeypatch, elapsed=1.5)

        response = self.request_reset("reset+slow@domain.invalid")

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert sleeps == []

    def test_refuses_one_ip_address_past_twenty_requests_an_hour_whatever_x_forwarded_for_claims(
        self, api_client, sent, assert_matches_documented_response
    ):
        for index in range(20):
            response = api_client.post(
                reverse("forgot_password"),
                {"email": f"reset+{index}@domain.invalid"},
                format="json",
                HTTP_X_FORWARDED_FOR=f"198.51.100.{index}",
            )
            assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)

        response = api_client.post(
            reverse("forgot_password"),
            {"email": "reset+late@domain.invalid"},
            format="json",
            HTTP_X_FORWARDED_FOR="198.51.100.99",
        )

        assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS, response_body(response)
        assert "Retry-After" in response
        assert_matches_documented_response(response, "/vueda.user/forgot-password/", "post")

    def test_lets_a_cross_origin_client_read_retry_after(self, api_client, sent):
        response = api_client.post(
            reverse("forgot_password"),
            {"email": "reset+cors@domain.invalid"},
            format="json",
            HTTP_ORIGIN="https://demo.vueda.dev",
        )

        assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
        assert "retry-after" in response["Access-Control-Expose-Headers"].split(", ")


@pytest.mark.django_db
class TestPasswordResetRoutes:
    """The password reset endpoints are routed under vueda.user, with no project routes needed."""

    def test_forgot_password_is_routed(self, api_client, sent):
        response = api_client.post(reverse("forgot_password"), {"email": "route@domain.invalid"}, format="json")

        assert reverse("forgot_password") == "/routes/vueda.user/forgot-password/"
        assert response.status_code == HTTPStatus.NO_CONTENT

    def test_reset_password_check_is_routed(self, api_client):
        response = api_client.get(reverse("reset_password"), {"pk": "unknown", "token": "unknown"})

        assert reverse("reset_password") == "/routes/vueda.user/reset-password/"
        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert response.data == {"detail": "This token is invalid or has already been used."}


@pytest.mark.django_db
class TestVuedaResetPasswordView:
    @staticmethod
    def reset_link_params(user):
        return {
            "pk": Hashids(min_length=16).encode(user.pk),
            "token": Sha3PasswordResetTokenGenerator().make_token(user),
        }

    def test_reports_a_password_too_similar_to_the_account_as_a_field_error(self, api_client, settings):
        settings.AUTH_PASSWORD_VALIDATORS = [
            {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
        ]
        user = get_user_model().objects.create_user(
            email="similarcustomer@domain.invalid", password="old-password", name="Similar"
        )

        response = api_client.post(
            reverse("reset_password"),
            {"password": "similarcustomer", "password_confirm": "similarcustomer", **self.reset_link_params(user)},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert list(response.data) == ["password"]
        user.refresh_from_db()
        assert user.check_password("old-password")


# The default ``totp_send_user`` and ``totp_send_destination`` rates allow this many codes an hour.
CODE_SEND_LIMIT = 5


@pytest.fixture
def reauth_user(db):
    return get_user_model().objects.create_user(
        email="reauth@domain.invalid",
        password="test-pass",
        name="Reauth User",
    )


@pytest.fixture
def totp_device(reauth_user):
    authenticator = TOTP.activate(reauth_user, TOTP_SECRET).instance
    return TOTPDevice.objects.create(
        authenticator=authenticator, method="email", user=reauth_user, email=reauth_user.email
    )


@pytest.mark.django_db
def test_who_is_has_no_pending_flow_for_an_anonymous_visitor(api_client):
    response = api_client.get(reverse("who-is"), format="json")

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert response.data == {"auth_pending_flow": None}


@pytest.mark.django_db
def test_who_is_names_the_pending_flow_while_a_sign_in_waits_for_a_second_factor(api_client, totp_device):
    login = api_client.post(
        reverse("login2"), {"email": totp_device.user.email, "password": "test-pass"}, format="json"
    )
    assert login.status_code == HTTPStatus.UNAUTHORIZED, response_body(login)

    response = api_client.get(reverse("who-is"), format="json")

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert response.data == {"auth_pending_flow": "mfa_authenticate"}


@pytest.mark.django_db
def test_who_is_asks_an_mfa_user_for_a_second_factor_until_they_confirm_one(api_client, totp_device):
    api_client.force_login(totp_device.user)
    assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] == "mfa_reauthenticate"

    reauthenticate_with_second_factor(api_client, current_totp_code(TOTP_SECRET))

    assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] is None


@pytest.mark.django_db
def test_who_is_asks_a_password_only_user_for_the_password_until_they_confirm_it(api_client, reauth_user):
    api_client.force_login(reauth_user)
    assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] == "reauthenticate"

    reauthenticate_with_password(api_client)

    assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] is None


@pytest.mark.django_db
def test_who_is_names_the_reauthentication_flow_right_after_a_sign_in(api_client, reauth_user):
    login = api_client.post(reverse("login2"), {"email": reauth_user.email, "password": "test-pass"}, format="json")
    assert login.status_code == HTTPStatus.OK, response_body(login)

    response = api_client.get(reverse("who-is"), format="json")

    assert response.data["id"] == reauth_user.pk
    assert response.data["auth_pending_flow"] == "reauthenticate"


@pytest.mark.django_db
def test_who_is_names_the_second_factor_flow_right_after_a_two_factor_sign_in(api_client, totp_device):
    login = api_client.post(
        reverse("login2"), {"email": totp_device.user.email, "password": "test-pass"}, format="json"
    )
    assert login.status_code == HTTPStatus.UNAUTHORIZED, response_body(login)
    confirmed = api_client.post(reverse("authenticate"), {"code": current_totp_code(TOTP_SECRET)}, format="json")
    assert confirmed.status_code == HTTPStatus.OK, response_body(confirmed)

    response = api_client.get(reverse("who-is"), format="json")

    assert response.data["id"] == totp_device.user.pk
    assert response.data["auth_pending_flow"] == "mfa_reauthenticate"


@pytest.mark.django_db
def test_who_is_has_no_pending_flow_for_an_account_with_no_way_to_reauthenticate(api_client, reauth_user):
    reauth_user.set_unusable_password()
    reauth_user.save()
    api_client.force_login(reauth_user)

    assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] is None


@pytest.mark.django_db
class TestAllAuthReauthenticateView:
    def test_password_user_reauthenticates_with_the_password(self, api_client, reauth_user):
        api_client.force_login(reauth_user)

        response = api_client.post(reverse("reauthenticate"), {"password": "test-pass"}, format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] is None

    def test_wrong_password_is_rejected(self, api_client, reauth_user):
        api_client.force_login(reauth_user)

        response = api_client.post(reverse("reauthenticate"), {"password": "wrong-pass"}, format="json")

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] == "reauthenticate"

    def test_mfa_user_is_refused_and_still_owes_a_second_factor(self, api_client, totp_device):
        api_client.force_login(totp_device.user)

        response = api_client.post(reverse("reauthenticate"), {"password": "test-pass"}, format="json")

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
        assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] == "mfa_reauthenticate"


@pytest.mark.django_db
class TestAllAuthMFAReauthenticateView:
    def test_valid_code_reauthenticates_the_user(self, api_client, totp_device):
        api_client.force_login(totp_device.user)

        response = api_client.post(
            reverse("mfa_reauthenticate"), {"code": current_totp_code(TOTP_SECRET)}, format="json"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] is None

    def test_invalid_code_is_rejected(self, api_client, totp_device):
        api_client.force_login(totp_device.user)

        response = api_client.post(reverse("mfa_reauthenticate"), {"code": "000000"}, format="json")

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert response.data["non_field_errors"] == ["Incorrect code."]
        assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] == "mfa_reauthenticate"


@pytest.mark.django_db
class TestTotpCodeForSignedInUser:
    def test_lists_methods_for_a_signed_in_user_with_no_pending_login(self, api_client, totp_device):
        api_client.force_login(totp_device.user)

        response = api_client.get(reverse("totp_code"), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data == {"methods": ["email"]}

    def test_sends_a_code_to_a_signed_in_user(self, api_client, totp_device, monkeypatch):
        sent = []
        monkeypatch.setattr(
            "vueda.user.views.get_adapter",
            lambda: SimpleNamespace(send_mail=lambda *args: sent.append(args), send_sms=lambda *args: None),
        )
        api_client.force_login(totp_device.user)

        response = api_client.post(reverse("totp_code"), {"method": "email"}, format="json")

        assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
        assert sent[0][0] == totp_device.email
        reauthenticate_with_second_factor(api_client, sent[0][3]["code"])

    def test_sends_an_sms_code_that_reauthenticates_a_signed_in_user(self, api_client, totp_device, monkeypatch):
        TOTPDevice.objects.create(
            authenticator=totp_device.authenticator, method="sms", user=totp_device.user, phone_number="+18005550100"
        )
        sent = []
        monkeypatch.setattr(
            "vueda.user.views.get_adapter",
            lambda: SimpleNamespace(send_mail=lambda *args: None, send_sms=lambda *args: sent.append(args)),
        )
        api_client.force_login(totp_device.user)

        response = api_client.post(reverse("totp_code"), {"method": "sms"}, format="json")

        assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
        assert sent[0][0] == "+18005550100"
        reauthenticate_with_second_factor(api_client, sent[0][3]["code"])

    def test_refuses_an_anonymous_visitor_with_no_pending_login(self, api_client, totp_device):
        response = api_client.get(reverse("totp_code"), format="json")

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)


# The default ``login_failed`` rate allows this many second-factor attempts per user in 5 minutes.
LOGIN_ATTEMPT_LIMIT = 5


@pytest.fixture
def emailed_codes(monkeypatch):
    """Record each code that ``totp_code`` sends by email, in the order it sends them."""
    codes = []
    monkeypatch.setattr(
        "vueda.user.views.get_adapter",
        lambda: SimpleNamespace(send_mail=lambda to, name, template, context: codes.append(context["code"])),
    )
    return codes


def email_a_code(client, emailed_codes):
    response = client.post(reverse("totp_code"), {"method": "email"}, format="json")
    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    return emailed_codes[-1]


def post_second_factor_reauthentication(client, code):
    return client.post(reverse("mfa_reauthenticate"), {"code": code}, format="json")


@pytest.mark.django_db
class TestEmailedSecondFactorCode:
    def test_user_who_signs_in_with_an_emailed_code_reauthenticates_with_a_new_one(
        self, api_client, totp_device, emailed_codes
    ):
        login = sign_in(api_client, totp_device.user)
        assert login.status_code == HTTPStatus.UNAUTHORIZED, response_body(login)
        sign_in_code = email_a_code(api_client, emailed_codes)
        confirmed = api_client.post(reverse("authenticate"), {"code": sign_in_code}, format="json")
        assert confirmed.status_code == HTTPStatus.OK, response_body(confirmed)

        reauthentication_code = email_a_code(api_client, emailed_codes)
        reauthenticate_with_second_factor(api_client, reauthentication_code)

        assert reauthentication_code != sign_in_code
        assert api_client.get(reverse("who-is"), format="json").data["auth_pending_flow"] is None

    def test_code_works_only_once(self, api_client, totp_device, emailed_codes):
        api_client.force_login(totp_device.user)
        code = email_a_code(api_client, emailed_codes)
        reauthenticate_with_second_factor(api_client, code)

        response = post_second_factor_reauthentication(api_client, code)

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

    def test_only_the_newest_code_works(self, api_client, totp_device, emailed_codes, monkeypatch):
        # The random source repeats the first code once, so the second send must draw again.
        draws = iter([111111, 111111, 222222])
        monkeypatch.setattr("vueda.user.sent_codes.secrets.randbelow", lambda limit: next(draws))
        api_client.force_login(totp_device.user)
        older_code = email_a_code(api_client, emailed_codes)
        newer_code = email_a_code(api_client, emailed_codes)

        refused = post_second_factor_reauthentication(api_client, older_code)
        reauthenticate_with_second_factor(api_client, newer_code)

        assert newer_code != older_code
        assert refused.status_code == HTTPStatus.BAD_REQUEST, response_body(refused)

    def test_unused_sign_in_code_stops_working_once_the_user_signs_in_another_way(
        self, api_client, totp_device, emailed_codes
    ):
        login = sign_in(api_client, totp_device.user)
        assert login.status_code == HTTPStatus.UNAUTHORIZED, response_body(login)
        unused_code = email_a_code(api_client, emailed_codes)
        confirmed = api_client.post(reverse("authenticate"), {"code": current_totp_code(TOTP_SECRET)}, format="json")
        assert confirmed.status_code == HTTPStatus.OK, response_body(confirmed)

        response = post_second_factor_reauthentication(api_client, unused_code)

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

    def test_code_stops_working_when_its_lifetime_ends(self, api_client, totp_device, emailed_codes, settings):
        settings.VUEDA_MFA_SENT_CODE_TIMEOUT = 0
        api_client.force_login(totp_device.user)
        code = email_a_code(api_client, emailed_codes)

        response = post_second_factor_reauthentication(api_client, code)

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

    def test_code_works_only_in_the_session_that_asked_for_it(self, api_client, totp_device, emailed_codes):
        other_client = APIClient()
        for client in (api_client, other_client):
            client.force_login(totp_device.user)
        code = email_a_code(api_client, emailed_codes)

        response = post_second_factor_reauthentication(other_client, code)

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

    def test_emailed_code_counts_as_one_login_attempt(self, api_client, totp_device, emailed_codes):
        api_client.force_login(totp_device.user)
        code = email_a_code(api_client, emailed_codes)
        for _ in range(LOGIN_ATTEMPT_LIMIT - 1):
            wrong = post_second_factor_reauthentication(api_client, "000000")
            assert wrong.status_code == HTTPStatus.BAD_REQUEST, response_body(wrong)

        reauthenticate_with_second_factor(api_client, code)

    def test_emailed_code_is_refused_once_the_login_attempts_are_used_up(self, api_client, totp_device, emailed_codes):
        api_client.force_login(totp_device.user)
        code = email_a_code(api_client, emailed_codes)
        for _ in range(LOGIN_ATTEMPT_LIMIT):
            post_second_factor_reauthentication(api_client, "000000")

        response = post_second_factor_reauthentication(api_client, code)

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert response.data["non_field_errors"] == ["Too many failed login attempts. Try again later."]


@pytest.fixture
def mid_step_clock(monkeypatch):
    """Stop the clock halfway through the current 30-second step, so no step ends while a test runs."""
    now = (int(time.time()) // 30) * 30 + 15
    monkeypatch.setattr("time.time", lambda: now)


@pytest.mark.django_db
@pytest.mark.usefixtures("mid_step_clock")
class TestAuthenticatorAppCodeWindow:
    @pytest.mark.parametrize("steps", [-1, 1])
    def test_code_one_step_away_works(self, api_client, totp_device, steps):
        api_client.force_login(totp_device.user)

        reauthenticate_with_second_factor(api_client, current_totp_code(TOTP_SECRET, steps))

    @pytest.mark.parametrize("steps", [-2, 2])
    def test_code_two_steps_away_is_refused(self, api_client, totp_device, steps):
        api_client.force_login(totp_device.user)

        response = post_second_factor_reauthentication(api_client, current_totp_code(TOTP_SECRET, steps))

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)


@pytest.fixture
def sent_codes(monkeypatch):
    """Record each code ``totp_code`` asks the account adapter to send, as ``(destination, method)``."""
    sent = []
    monkeypatch.setattr(
        "vueda.user.views.get_adapter",
        lambda: SimpleNamespace(
            send_mail=lambda to, *args: sent.append((to, "email")),
            send_sms=lambda to, *args: sent.append((to, "sms")),
        ),
    )
    return sent


@pytest.mark.django_db
class TestTotpCodeSendLimits:
    def test_refuses_a_sixth_code_in_an_hour_during_a_pending_login(
        self, api_client, totp_device, sent_codes, assert_matches_documented_response
    ):
        login = api_client.post(
            reverse("login2"), {"email": totp_device.user.email, "password": "test-pass"}, format="json"
        )
        assert login.status_code == HTTPStatus.UNAUTHORIZED, response_body(login)

        for _ in range(CODE_SEND_LIMIT):
            response = api_client.post(reverse("totp_code"), {"method": "email"}, format="json")
            assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
        response = api_client.post(reverse("totp_code"), {"method": "email"}, format="json")

        assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS, response_body(response)
        assert "Retry-After" in response
        assert_matches_documented_response(response, "/vueda.user/totp_code/", "post")
        assert len(sent_codes) == CODE_SEND_LIMIT

    def test_still_lists_methods_after_the_send_limit(self, api_client, totp_device, sent_codes):
        api_client.force_login(totp_device.user)
        for _ in range(CODE_SEND_LIMIT + 1):
            api_client.post(reverse("totp_code"), {"method": "email"}, format="json")

        response = api_client.get(reverse("totp_code"), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)

    def test_counts_each_method_on_its_own(self, api_client, totp_device, sent_codes):
        TOTPDevice.objects.create(
            authenticator=totp_device.authenticator, method="sms", user=totp_device.user, phone_number="+18005550100"
        )
        api_client.force_login(totp_device.user)
        for _ in range(CODE_SEND_LIMIT):
            api_client.post(reverse("totp_code"), {"method": "sms"}, format="json")
        assert api_client.post(reverse("totp_code"), {"method": "sms"}, format="json").status_code == (
            HTTPStatus.TOO_MANY_REQUESTS
        )

        response = api_client.post(reverse("totp_code"), {"method": "email"}, format="json")

        assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
        assert sent_codes[-1] == (totp_device.email, "email")

    def test_does_not_count_a_request_for_a_method_with_no_device(self, api_client, totp_device, sent_codes):
        api_client.force_login(totp_device.user)
        for _ in range(CODE_SEND_LIMIT):
            response = api_client.post(reverse("totp_code"), {"method": "sms"}, format="json")
            assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

        response = api_client.post(reverse("totp_code"), {"method": "email"}, format="json")

        assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)


@pytest.mark.django_db
class TestChangePasswordLimit:
    def test_refuses_a_sixth_attempt_in_a_minute(self, api_client, reauth_user, assert_matches_documented_response):
        api_client.force_login(reauth_user)
        attempt = {"old_password": "wrong-pass", "new_password1": "N3w-pass-word", "new_password2": "N3w-pass-word"}
        for _ in range(5):
            response = api_client.post(reverse("change_password"), attempt, format="json")
            assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

        response = api_client.post(reverse("change_password"), {**attempt, "old_password": "test-pass"}, format="json")

        assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS, response_body(response)
        assert_matches_documented_response(response, "/vueda.user/change_password/", "post")
        reauth_user.refresh_from_db()
        assert reauth_user.check_password("test-pass")


ALLAUTH_ROUTE_NAMES = ("login2", "authenticate", "reauthenticate", "mfa_reauthenticate", "recovery_codes")


@pytest.mark.django_db
class TestAllAuthRoutesCheckCsrf:
    """
    The allauth sign-in and second-factor routes that VUEDA mounts go through Django's CSRF check, and a visitor who
    has not signed in can get the token from who-is.
    """

    @pytest.mark.parametrize("route_name", ALLAUTH_ROUTE_NAMES)
    def test_refuses_a_post_without_the_csrf_token(self, reauth_user, route_name):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(reauth_user)

        response = client.post(reverse(route_name), {}, format="json")

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
        assert b"CSRF verification failed" in response.content

    def test_who_is_sets_the_csrf_cookie_for_a_visitor_who_has_not_signed_in(self, settings):
        client = APIClient(enforce_csrf_checks=True)

        response = client.get(reverse("who-is"), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert settings.CSRF_COOKIE_NAME in response.cookies

    def test_signs_in_with_the_token_that_who_is_set(self, reauth_user, settings):
        client = APIClient(enforce_csrf_checks=True)
        client.get(reverse("who-is"), format="json")
        token = client.cookies[settings.CSRF_COOKIE_NAME].value

        response = client.post(
            reverse("login2"),
            {"email": reauth_user.email, "password": "test-pass"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
