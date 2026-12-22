"""
``UserSerializer`` sets a password only for a signed-in user who reauthenticated recently.

Each request carries the session of a client that signed in with ``force_login``, so allauth's record of a
reauthentication decides, as it does in production.
"""

import secrets
import string
from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.models import Permission
from django.db import transaction
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.conftest import reauthenticate_with_password
from tests.store.models import Customer
from tests.utils import FakeRequest
from vueda.core.serializers import VuedaSerializer
from vueda.core.viewsets import VuedaViewSet
from vueda.info import registration
from vueda.user.serializers import UserSerializer


pytestmark = pytest.mark.django_db
User = get_user_model()
USER_PERMISSIONS = (
    f"{User._meta.app_label}.create_{User._meta.model_name}",
    f"{User._meta.app_label}.read_{User._meta.model_name}",
    f"{User._meta.app_label}.update_{User._meta.model_name}",
)


def generated_password():
    """Return four random digits, then four random lowercase and four random uppercase letters."""
    alphabets = [string.digits] * 4 + [string.ascii_lowercase] * 4 + [string.ascii_uppercase] * 4
    return "".join(secrets.choice(alphabet) for alphabet in alphabets)


class UserViewSet(VuedaViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer


@pytest.fixture(autouse=True)
def registered(monkeypatch):
    monkeypatch.setitem(
        registration._registry, User._meta.label_lower, {"serializer": UserSerializer, "viewset": UserViewSet}
    )


@pytest.fixture(autouse=True)
def no_validators(settings):
    # VUEDA's default list includes PwnedPasswordsValidator, which calls a remote service.
    settings.AUTH_PASSWORD_VALIDATORS = []


@pytest.fixture
def actor_password():
    return generated_password()


@pytest.fixture
def actor(user_with_permissions, actor_password):
    actor = user_with_permissions(*USER_PERMISSIONS)
    actor.set_password(actor_password)
    actor.save()
    return actor


@pytest.fixture
def signed_in(api_client, actor):
    api_client.force_login(actor)
    return api_client


def send(client, actor, method, data, pk=None):
    """Send a user write as ``actor``, with the session of ``client``."""
    request = getattr(APIRequestFactory(), method)("/users/", data, format="json")
    request.session = client.session
    force_authenticate(request, user=actor)
    action = {"post": "create", "patch": "partial_update"}[method]
    with transaction.atomic():
        if pk is None:
            return UserViewSet.as_view({method: action})(request)
        return UserViewSet.as_view({method: action})(request, pk=pk)


def assert_reauthentication_required(response):
    assert response.status_code == HTTPStatus.UNAUTHORIZED, response.data
    assert response.data == {"detail": "Reauthentication required"}


def test_setting_one_s_own_password_without_a_reauthentication_answers_401(signed_in, actor, actor_password):
    response = send(signed_in, actor, "patch", {"password": generated_password()}, pk=actor.pk)

    assert_reauthentication_required(response)
    assert User.objects.get(pk=actor.pk).check_password(actor_password)


def test_setting_another_user_s_password_without_a_reauthentication_answers_401(
    signed_in, actor, user_with_permissions
):
    target = user_with_permissions(name="Target")
    target_password = generated_password()
    target.set_password(target_password)
    target.save()

    response = send(signed_in, actor, "patch", {"password": generated_password()}, pk=target.pk)

    assert_reauthentication_required(response)
    assert User.objects.get(pk=target.pk).check_password(target_password)


def test_creating_a_user_with_a_password_without_a_reauthentication_answers_401(signed_in, actor):
    data = {"email": "new-user@domain.invalid", "name": "New User", "password": generated_password()}

    response = send(signed_in, actor, "post", data)

    assert_reauthentication_required(response)
    assert not User.objects.filter(email="new-user@domain.invalid").exists()


def test_a_recent_reauthentication_lets_a_write_set_a_password(signed_in, actor, actor_password):
    reauthenticate_with_password(signed_in, password=actor_password)
    new_password = generated_password()

    response = send(signed_in, actor, "patch", {"password": new_password}, pk=actor.pk)

    assert response.status_code == HTTPStatus.OK, response.data
    assert User.objects.get(pk=actor.pk).check_password(new_password)


def test_a_reauthentication_older_than_the_timeout_no_longer_counts(signed_in, actor, actor_password, settings):
    reauthenticate_with_password(signed_in, password=actor_password)
    settings.ACCOUNT_REAUTHENTICATION_TIMEOUT = 0

    response = send(signed_in, actor, "patch", {"password": generated_password()}, pk=actor.pk)

    assert_reauthentication_required(response)


def test_a_write_without_a_password_needs_no_reauthentication(signed_in, actor):
    response = send(signed_in, actor, "patch", {"name": "Renamed"}, pk=actor.pk)

    assert response.status_code == HTTPStatus.OK, response.data
    assert User.objects.get(pk=actor.pk).name == "Renamed"


def test_a_welcome_email_create_without_a_password_needs_no_reauthentication(signed_in, actor, monkeypatch):
    monkeypatch.setattr(User, "send_welcome_email", lambda user: None)
    data = {"email": "welcome@domain.invalid", "name": "Welcome", "password": "", "send_welcome_email_on_create": True}

    response = send(signed_in, actor, "post", data)

    assert response.status_code == HTTPStatus.CREATED, response.data
    assert User.objects.get(email="welcome@domain.invalid").has_usable_password() is False


@pytest.mark.parametrize(
    "user",
    [pytest.param(AnonymousUser(), id="anonymous"), pytest.param(None, id="no-user")],
)
def test_a_write_without_a_signed_in_user_needs_no_reauthentication(user):
    # A public sign-up that sets its own password, or a management command, has no session to reauthenticate.
    request = FakeRequest(data={}, method="POST", user=user)
    serializer = UserSerializer(context={"request": request})

    serializer._check_recent_reauthentication({"password": generated_password()})


@pytest.fixture
def actor_without_a_way_to_reauthenticate(actor):
    # A user who signs in through another provider has no usable password and no two-factor device.
    actor.set_unusable_password()
    actor.save()
    return actor


def test_a_user_without_a_way_to_reauthenticate_may_set_their_own_password(
    signed_in, actor_without_a_way_to_reauthenticate
):
    actor = actor_without_a_way_to_reauthenticate
    new_password = generated_password()

    response = send(signed_in, actor, "patch", {"password": new_password}, pk=actor.pk)

    assert response.status_code == HTTPStatus.OK, response.data
    assert User.objects.get(pk=actor.pk).check_password(new_password)


def test_a_user_without_a_way_to_reauthenticate_may_not_set_another_user_s_password(
    signed_in, actor_without_a_way_to_reauthenticate, user_with_permissions
):
    target = user_with_permissions(name="Target")
    target_password = generated_password()
    target.set_password(target_password)
    target.save()

    response = send(
        signed_in, actor_without_a_way_to_reauthenticate, "patch", {"password": generated_password()}, pk=target.pk
    )

    assert response.status_code == HTTPStatus.FORBIDDEN, response.data
    assert "before you change an email address or another user's password" in str(response.data["detail"])
    assert User.objects.get(pk=target.pk).check_password(target_password)


def test_a_client_that_is_not_signed_in_through_a_session_needs_no_reauthentication(actor):
    # A token client has no session to record a reauthentication in, so it could never pass the check.
    request = APIRequestFactory().patch("/users/", {"password": generated_password()}, format="json")
    force_authenticate(request, user=actor)

    with transaction.atomic():
        response = UserViewSet.as_view({"patch": "partial_update"})(request, pk=actor.pk)

    assert response.status_code == HTTPStatus.OK, response.data


class CustomerWithUserSerializer(VuedaSerializer):
    user = UserSerializer()

    class Meta(VuedaSerializer.Meta):
        model = Customer
        fields = ["id", "user"]


class CustomerWithUserViewSet(VuedaViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerWithUserSerializer


def test_a_user_without_a_way_to_reauthenticate_may_set_their_own_password_through_a_nested_write(
    signed_in, actor_without_a_way_to_reauthenticate
):
    actor = actor_without_a_way_to_reauthenticate
    actor.user_permissions.add(*Permission.objects.filter(codename="update_customer"))
    actor = User.objects.get(pk=actor.pk)
    customer = Customer.objects.create(user=actor)
    new_password = generated_password()
    request = APIRequestFactory().patch(
        "/customers/", {"user": {"id": actor.pk, "password": new_password}}, format="json"
    )
    request.session = signed_in.session
    force_authenticate(request, user=actor)

    with transaction.atomic():
        response = CustomerWithUserViewSet.as_view({"patch": "partial_update"})(request, pk=customer.pk)

    assert response.status_code == HTTPStatus.OK, response.data
    assert User.objects.get(pk=actor.pk).check_password(new_password)


def test_changing_one_s_own_email_without_a_reauthentication_answers_401(signed_in, actor):
    saved_email = actor.email

    response = send(signed_in, actor, "patch", {"email": "moved@domain.invalid"}, pk=actor.pk)

    assert_reauthentication_required(response)
    assert User.objects.get(pk=actor.pk).email == saved_email


def test_changing_another_user_s_email_without_a_reauthentication_answers_401(signed_in, actor, user_with_permissions):
    target = user_with_permissions(name="Target")
    saved_email = target.email

    response = send(signed_in, actor, "patch", {"email": "moved@domain.invalid"}, pk=target.pk)

    assert_reauthentication_required(response)
    assert User.objects.get(pk=target.pk).email == saved_email


def test_resending_the_saved_email_needs_no_reauthentication(signed_in, actor):
    # An update form sends every field, and it resends the saved address unchanged.
    response = send(signed_in, actor, "patch", {"email": actor.email, "name": "Renamed"}, pk=actor.pk)

    assert response.status_code == HTTPStatus.OK, response.data
    assert User.objects.get(pk=actor.pk).name == "Renamed"


def test_a_recent_reauthentication_lets_a_write_change_an_email(signed_in, actor, actor_password):
    reauthenticate_with_password(signed_in, password=actor_password)

    response = send(signed_in, actor, "patch", {"email": "moved@domain.invalid"}, pk=actor.pk)

    assert response.status_code == HTTPStatus.OK, response.data
    assert User.objects.get(pk=actor.pk).email == "moved@domain.invalid"


def test_a_user_without_a_way_to_reauthenticate_may_not_change_their_own_email(
    signed_in, actor_without_a_way_to_reauthenticate
):
    # Unlike a password, a new address gives them no way to reauthenticate, and it opens a password reset.
    actor = actor_without_a_way_to_reauthenticate
    saved_email = actor.email

    response = send(signed_in, actor, "patch", {"email": "moved@domain.invalid"}, pk=actor.pk)

    assert response.status_code == HTTPStatus.FORBIDDEN, response.data
    assert User.objects.get(pk=actor.pk).email == saved_email


def test_an_email_that_differs_only_in_letter_case_counts_as_a_change(signed_in, actor):
    # A looser comparison, such as casefold, would treat "strasse" and "straße" as the same mailbox.
    saved_email = actor.email

    response = send(signed_in, actor, "patch", {"email": saved_email.upper()}, pk=actor.pk)

    assert_reauthentication_required(response)
    assert User.objects.get(pk=actor.pk).email == saved_email
