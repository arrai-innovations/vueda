"""
``UserSerializer`` checks each password that a write sends against the user that the write leaves, and no response
carries ``password``.

Each test sets ``AUTH_PASSWORD_VALIDATORS`` itself. VUEDA's default list includes ``PwnedPasswordsValidator``, which
calls a remote service.
"""

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import TemporaryUploadedFile
from django.db import transaction
from django.http import QueryDict
from rest_framework import status
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.conftest import generated_password
from tests.store.models import Customer
from tests.utils import FakeRequest
from tests.utils import FakeView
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
MINIMUM_LENGTH = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
]
SIMILARITY = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("email", "name")},
    },
]
STRONG_PASSWORD = generated_password()


class UserViewSet(VuedaViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer


class CustomerWithUserSerializer(VuedaSerializer):
    """A sign-up style serializer that creates or updates the customer's user in the same request."""

    user = UserSerializer()

    class Meta(VuedaSerializer.Meta):
        model = Customer
        fields = ["id", "user"]


class CustomerWithUserViewSet(VuedaViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerWithUserSerializer


@pytest.fixture(autouse=True)
def registered(monkeypatch):
    monkeypatch.setitem(
        registration._registry, User._meta.label_lower, {"serializer": UserSerializer, "viewset": UserViewSet}
    )


@pytest.fixture(autouse=True)
def recently_reauthenticated(monkeypatch):
    # Setting a password needs a recent reauthentication, which test_password_reauthentication.py covers.
    monkeypatch.setattr("vueda.user.serializers.did_recently_authenticate", lambda request: True)


@pytest.fixture(autouse=True)
def no_validators(settings):
    settings.AUTH_PASSWORD_VALIDATORS = []


@pytest.fixture
def actor(user_with_permissions):
    return user_with_permissions(*USER_PERMISSIONS)


@pytest.fixture
def target(user_with_permissions):
    target = user_with_permissions(name="Target User")
    target.set_password(STRONG_PASSWORD)
    target.save()
    return target


def send(actor, method, data=None, pk=None):
    request = getattr(APIRequestFactory(), method)("/users/", data, format="json")
    force_authenticate(request, user=actor)
    action = {"get": "retrieve", "post": "create", "patch": "partial_update"}[method]
    with transaction.atomic():
        if pk is None:
            return UserViewSet.as_view({method: action})(request)
        return UserViewSet.as_view({method: action})(request, pk=pk)


def new_user(email="new-user@domain.invalid", name="New User", **values):
    return {"email": email, "name": name, **values}


def test_a_create_with_a_password_that_a_validator_refuses_answers_400(actor, settings):
    settings.AUTH_PASSWORD_VALIDATORS = MINIMUM_LENGTH

    # Eight characters, under the configured minimum of 12.
    response = send(actor, "post", new_user(password=generated_password()[:8]))

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "too short" in str(response.data["password"])
    assert not User.objects.filter(email="new-user@domain.invalid").exists()


def test_an_update_with_a_password_that_a_validator_refuses_keeps_the_stored_password(actor, target, settings):
    settings.AUTH_PASSWORD_VALIDATORS = MINIMUM_LENGTH

    response = send(actor, "patch", {"password": generated_password()[:8]}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "too short" in str(response.data["password"])
    assert User.objects.get(pk=target.pk).check_password(STRONG_PASSWORD)


def test_a_create_whose_password_confirm_differs_answers_400(actor):
    response = send(actor, "post", new_user(password=STRONG_PASSWORD, password_confirm=generated_password()))

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "must be the same" in str(response.data["password_confirm"])
    assert not User.objects.filter(email="new-user@domain.invalid").exists()


def test_a_refused_password_and_a_differing_password_confirm_are_reported_together(actor, settings):
    settings.AUTH_PASSWORD_VALIDATORS = MINIMUM_LENGTH

    # Eight characters, under the configured minimum of 12, and a confirmation that differs.
    response = send(actor, "post", new_user(password=generated_password()[:8], password_confirm=generated_password()))

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "must be the same" in str(response.data["password_confirm"])
    assert [error.code for error in response.data["password"]] == ["password_too_short"]


def test_an_update_whose_password_confirm_differs_keeps_the_stored_password(actor, target):
    response = send(
        actor, "patch", {"password": generated_password(), "password_confirm": generated_password()}, pk=target.pk
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "must be the same" in str(response.data["password_confirm"])
    assert User.objects.get(pk=target.pk).check_password(STRONG_PASSWORD)


@pytest.mark.parametrize("attribute", ["email address", "name"])
def test_a_create_whose_password_resembles_the_submitted_account_answers_400(actor, settings, attribute):
    settings.AUTH_PASSWORD_VALIDATORS = SIMILARITY
    email, name = "jane.smith@domain.invalid", "Jane Smith"
    # A password built from the account's own words, as someone guessing it would try them.
    if attribute == "email address":
        password = email.replace("@", ".").removesuffix(".invalid")
    else:
        password = name.replace(" ", "") + "!!"

    response = send(actor, "post", new_user(email=email, name=name, password=password))

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert f"too similar to the {attribute}" in str(response.data["password"])
    assert not User.objects.filter(email="jane.smith@domain.invalid").exists()


def test_an_update_whose_password_resembles_the_email_that_it_sends_answers_400(actor, target, settings):
    settings.AUTH_PASSWORD_VALIDATORS = SIMILARITY
    saved_email = target.email

    new_email = "marmaduke@domain.invalid"
    # Built from the new address that the same write sends.
    password = new_email.replace("@", "-").removesuffix(".invalid")

    response = send(actor, "patch", {"email": new_email, "password": password}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "too similar to the email address" in str(response.data["password"])
    saved = User.objects.get(pk=target.pk)
    assert saved.email == saved_email
    assert saved.check_password(STRONG_PASSWORD)


def test_an_update_without_a_password_checks_no_password_rule(actor, target, settings):
    settings.AUTH_PASSWORD_VALIDATORS = MINIMUM_LENGTH

    response = send(actor, "patch", {"email": "renamed-target@domain.invalid"}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=target.pk).email == "renamed-target@domain.invalid"


def test_a_password_that_passes_every_validator_is_stored(actor, target, settings):
    settings.AUTH_PASSWORD_VALIDATORS = MINIMUM_LENGTH + SIMILARITY

    new_password = generated_password()

    response = send(actor, "patch", {"password": new_password}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=target.pk).check_password(new_password)


@pytest.mark.parametrize(
    ("method", "with_target", "data"),
    [
        pytest.param("get", True, None, id="read"),
        pytest.param("post", False, new_user(password=STRONG_PASSWORD, password_confirm=STRONG_PASSWORD), id="create"),
        pytest.param("patch", True, {"password": STRONG_PASSWORD, "password_confirm": STRONG_PASSWORD}, id="update"),
    ],
)
def test_a_response_leaves_the_password_out(actor, target, method, with_target, data):
    response = send(actor, method, data, pk=target.pk if with_target else None)

    assert response.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), response.data
    assert "email" in response.data
    assert "password" not in response.data
    assert "password_confirm" not in response.data


@pytest.fixture
def customer_editor(user_with_permissions):
    return user_with_permissions(
        "store.create_customer",
        "store.update_customer",
        *USER_PERMISSIONS,
        f"{User._meta.app_label}.list_{User._meta.model_name}",
    )


def send_customer(actor, method, data, pk=None):
    request = getattr(APIRequestFactory(), method)("/customers/", data, format="json")
    force_authenticate(request, user=actor)
    action = {"post": "create", "patch": "partial_update"}[method]
    with transaction.atomic():
        if pk is None:
            return CustomerWithUserViewSet.as_view({method: action})(request)
        return CustomerWithUserViewSet.as_view({method: action})(request, pk=pk)


def test_a_nested_welcome_email_create_without_a_password_stores_an_unusable_password(customer_editor, monkeypatch):
    monkeypatch.setattr(User, "send_welcome_email", lambda user: None)

    response = send_customer(
        customer_editor,
        "post",
        {"user": new_user(email="nested-new@domain.invalid", password="", send_welcome_email_on_create=True)},
    )

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert User.objects.get(email="nested-new@domain.invalid").has_usable_password() is False


def test_a_nested_welcome_email_update_without_a_password_keeps_the_stored_password(customer_editor, target):
    customer = Customer.objects.create(user=target)

    response = send_customer(
        customer_editor,
        "patch",
        {"user": {"id": target.pk, "password": "", "send_welcome_email_on_create": True}},
        pk=customer.pk,
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=target.pk).check_password(STRONG_PASSWORD)


@pytest.mark.parametrize("welcome_row", [0, 1], ids=["welcome-row-first", "welcome-row-last"])
def test_each_row_of_a_many_create_keeps_its_own_password_rule(monkeypatch, welcome_row):
    # No VUEDA route creates users in bulk, so the list serializer is built directly.
    monkeypatch.setattr(User, "send_welcome_email", lambda user: None)
    rows = [
        new_user(email="row-password@domain.invalid", password=STRONG_PASSWORD, password_confirm=STRONG_PASSWORD),
        new_user(email="row-welcome@domain.invalid", password="", send_welcome_email_on_create=True),
    ]
    if welcome_row == 0:
        rows.reverse()
    request = FakeRequest(data=rows, method="POST")
    serializer = UserSerializer(
        data=rows, many=True, context={"request": request, "view": FakeView(request, UserSerializer, "create")}
    )

    assert serializer.is_valid(), serializer.errors
    serializer.save()

    assert User.objects.get(email="row-password@domain.invalid").check_password(STRONG_PASSWORD)
    assert User.objects.get(email="row-welcome@domain.invalid").has_usable_password() is False


def test_a_welcome_email_form_with_a_large_uploaded_file_validates():
    # Django spools an upload above FILE_UPLOAD_MAX_MEMORY_SIZE to disk, and such a file cannot be deep-copied.
    data = QueryDict("", mutable=True)
    data.update({"email": "upload@domain.invalid", "name": "Upload User", "password": ""})
    data["send_welcome_email_on_create"] = "true"
    upload = TemporaryUploadedFile("large.bin", "application/octet-stream", 1, None)
    data["attachment"] = upload

    validated = UserSerializer().to_internal_value(data)

    assert "password" not in validated
    assert data["password"] == ""
    assert data["attachment"] is upload


def test_a_nested_update_checks_the_password_against_the_saved_user(customer_editor, target, settings):
    # The parent validates the nested row before the row has an instance, so the check reads the saved user it names.
    settings.AUTH_PASSWORD_VALIDATORS = SIMILARITY
    customer = Customer.objects.create(user=target)
    data = {"user": {"id": target.pk, "password": target.email.replace("@", ".")}}
    request = FakeRequest(data=data, method="PATCH", user=customer_editor)
    serializer = CustomerWithUserSerializer(
        customer,
        data=data,
        partial=True,
        context={"request": request, "view": FakeView(request, CustomerWithUserSerializer, "partial_update")},
    )

    # The save would refuse the password too, so only the parent's validation shows that the lookup works.
    assert serializer.is_valid() is False
    assert "too similar to the email address" in str(serializer.errors["user"]["password"])

    response = send_customer(customer_editor, "patch", data, pk=customer.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "too similar to the email address" in str(response.data["user"]["password"])
    assert User.objects.get(pk=target.pk).check_password(STRONG_PASSWORD)
