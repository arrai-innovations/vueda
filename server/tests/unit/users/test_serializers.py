import secrets
import string
from typing import ClassVar

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status

from tests.conftest import BaseTestGroupMixin
from tests.conftest import BaseTestUserMixin
from tests.conftest import resolve_permissions
from tests.conftest import response_body
from tests.utils import FakeRequest
from tests.utils import FakeView
from vueda.user.serializers import UserSerializer
from vueda.user.serializers import WhoIsSerializer


@pytest.mark.django_db
def test_expanding_groups_works_after_patch(api_client):
    """
    Group is patched in InfoConfig.ready() with _has_formatted_name_field and
    formatted_name_lookup_expression='name', so expanding groups doesn't raise AttributeError
    when the viewset recurses into GroupSerializer.
    """
    User = get_user_model()  # noqa: N806
    user = User.objects.create_user(email="expand-test@domain.invalid", name="Expand Test", password="testpass")
    group = Group.objects.create(name="Editors")
    user.groups.add(group)
    user.user_permissions.add(*resolve_permissions(["auth.list_group"]))
    api_client.force_authenticate(user=user)

    response = api_client.get(reverse("employee.usergroup-list"), {"e": "groups"})
    assert response.status_code == status.HTTP_200_OK, response_body(response)
    row = next(row for row in response.data["results"] if row["id"] == user.pk)
    assert [expanded["name"] for expanded in row["groups"]] == ["Editors"]


@pytest.mark.django_db
def test_permission_formatted_name_patch(api_client):
    """
    Permission is patched with _has_formatted_name_field and formatted_name_lookup_expression='name'.
    Expanding user_permissions exercises the full viewset + serializer code path for Permission.
    Catches Django changes that remove or rename the name field or break the patch.
    """
    User = get_user_model()  # noqa: N806
    user = User.objects.create_user(email="expand-perm@domain.invalid", name="Expand Perm", password="testpass")
    user.user_permissions.add(*resolve_permissions(["auth.list_permission"]))
    api_client.force_authenticate(user=user)

    response = api_client.get(reverse("employee.userpermission-list"), {"e": "user_permissions"})
    assert response.status_code == status.HTTP_200_OK, response_body(response)


@pytest.mark.django_db
def test_content_type_formatted_name_patch(api_client):
    """
    ContentType is patched with get_formatted_name() -> app_labeled_name.
    Expanding content_type on a Permission viewset exercises the full code path for ContentType.
    Catches Django changes that remove or rename app_labeled_name or break the patch.
    """
    User = get_user_model()  # noqa: N806
    user = User.objects.create_user(email="expand-ct@domain.invalid", name="Expand CT", password="testpass")
    user.user_permissions.add(*resolve_permissions(["contenttypes.list_contenttype"]))
    api_client.force_authenticate(user=user)

    response = api_client.get(reverse("employee.permission-list"), {"e": "content_type"})
    assert response.status_code == status.HTTP_200_OK, response_body(response)


@pytest.mark.django_db
class TestWhoIsSerializerDirectly(BaseTestUserMixin, BaseTestGroupMixin):
    groups_to_create: ClassVar[dict] = {
        "Timesheet Reader": [
            ("timesheet", "Timesheet", "read"),
        ],
        "Timesheet Updater": [
            ("timesheet", "Timesheet", "update"),
        ],
    }

    users_to_create: ClassVar[dict] = {
        "testuser@domain.invalid": {
            "name": "Test User",
            "password": "testpass",
            "groups": ["Timesheet Reader"],
        },
        "test_my_user@domain.invalid": {
            "name": "Test User update",
            "password": "testpass",
            "groups": ["Timesheet Updater"],
        },
    }

    def test_as_user(self):
        user = self.users["testuser@domain.invalid"]
        # Get the user again, so we can confirm that user != self.instance doesn't fail.
        user_2 = get_user_model().objects.get(
            email="testuser@domain.invalid",
        )
        get_data = {"user": {"id": user}}

        request = FakeRequest(data=get_data, method="GET", user=user)

        context = {"request": request, "view": FakeView(request, WhoIsSerializer)}
        serializer = WhoIsSerializer(instance=user_2, data=get_data, context=context)

        fields = serializer.get_fields()
        assert tuple(fields.keys()) == (
            "id",
            "email",
            "name",
            "groups",
            "is_superuser",
            "totp_devices",
            "auth_pending_flow",
            "formatted_name",
            "available_actions",
            "object_revision",
        )

    def test_as_another_user(self):
        user = self.users["testuser@domain.invalid"]
        another_user = self.users["test_my_user@domain.invalid"]
        get_data = {"user": {"id": another_user}}

        request = FakeRequest(data=get_data, method="GET", user=user)
        context = {"request": request, "view": FakeView(request, WhoIsSerializer)}
        serializer = WhoIsSerializer(instance=another_user, data=get_data, context=context)

        fields = serializer.get_fields()
        assert tuple(fields.keys()) == (
            "id",
            "email",
            "name",
            "totp_devices",
            "auth_pending_flow",
            "formatted_name",
            "object_revision",
        )


def test_who_is_has_no_pending_flow_without_a_request():
    assert WhoIsSerializer(context={}).get_auth_pending_flow(None) is None


@pytest.mark.django_db
class TestUserSerializerCreate:
    def test_create_user_without_password_sends_welcome_and_sets_unusable_password(self, monkeypatch):
        welcome_email_calls = []

        def record_welcome_email(self):
            welcome_email_calls.append(self)

        monkeypatch.setattr(get_user_model(), "send_welcome_email", record_welcome_email)

        data = {
            "email": "welcome-user@domain.invalid",
            "name": "Welcome User",
            "password": "",
            "password_confirm": "",
            "send_welcome_email_on_create": True,
        }

        request = FakeRequest(data=data, method="POST")
        view = FakeView(request, UserSerializer, action="create")
        serializer = UserSerializer(data=data, context={"request": request, "view": view})

        assert serializer.is_valid(), serializer.errors

        user = serializer.save()

        assert welcome_email_calls == [user]
        assert user.has_usable_password() is False
        # The caller's data keeps its empty password: the serializer leaves it out of a copy.
        assert data["password"] == ""

    def test_create_user_with_a_password_and_a_welcome_email_keeps_the_password(self, monkeypatch, settings):
        settings.AUTH_PASSWORD_VALIDATORS = []
        monkeypatch.setattr(get_user_model(), "send_welcome_email", lambda user: None)
        # Four random digits, then four random lowercase and four random uppercase letters.
        password = "".join(
            secrets.choice(alphabet)
            for alphabet in [string.digits] * 4 + [string.ascii_lowercase] * 4 + [string.ascii_uppercase] * 4
        )
        data = {
            "email": "welcome-with-password@domain.invalid",
            "name": "Welcome With Password",
            "password": password,
            "password_confirm": password,
            "send_welcome_email_on_create": True,
        }

        request = FakeRequest(data=data, method="POST")
        view = FakeView(request, UserSerializer, action="create")
        serializer = UserSerializer(data=data, context={"request": request, "view": view})

        assert serializer.is_valid(), serializer.errors

        user = serializer.save()

        assert user.check_password(password) is True
