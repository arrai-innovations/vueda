"""The request bodies that the OpenAPI document gives to views without a request serializer."""

import pytest
from allauth.headless.account.inputs import LoginInput
from django.urls import path
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.utils import extend_schema
from rest_framework import serializers

from vueda import info
from vueda.user.views import AllAuthLoginView


# POST operations that read nothing from the body.
OPERATIONS_WITHOUT_A_BODY = {
    "/vueda.user/logout/",
    "/vueda.user/2fa/recovery-codes/",
}


class SignInCodeSerializer(serializers.Serializer):
    sign_in_code = serializers.CharField()


@pytest.fixture
def empty_registry():
    """Schema generation registers store.cart with model info, so start and end with an empty registry."""
    info.registration.get_empty_registry()
    yield
    info.registration.get_empty_registry()


def test_every_write_operation_that_reads_a_body_documents_its_schema(openapi_document):
    without_schema = set()
    for url, operations in openapi_document["paths"].items():
        for method in ("post", "put", "patch"):
            if method not in operations:
                continue
            content = operations[method].get("requestBody", {}).get("content", {})
            if not content or not all(media.get("schema") for media in content.values()):
                without_schema.add(url)
    assert without_schema == OPERATIONS_WITHOUT_A_BODY


@pytest.mark.parametrize(
    ("url", "media_type", "properties", "required"),
    [
        ("/vueda.user/login/", "application/json", {"email", "password"}, {"email", "password"}),
        ("/vueda.user/reauthenticate/", "application/json", {"password"}, {"password"}),
        ("/vueda.user/2fa/authenticate/", "application/json", {"code"}, {"code"}),
        ("/vueda.user/2fa/reauthenticate/", "application/json", {"code"}, {"code"}),
        ("/vueda.user/totp_code/", "application/json", {"method"}, {"method"}),
        (
            "/vueda.vdq/twilio-status-callback/",
            "application/x-www-form-urlencoded",
            {"MessageSid", "MessageStatus", "ErrorCode"},
            {"MessageSid", "MessageStatus"},
        ),
    ],
)
def test_request_body_documents_the_fields_that_the_view_reads(openapi_document, url, media_type, properties, required):
    body = openapi_document["paths"][url]["post"]["requestBody"]
    assert set(body["content"]) == {media_type}
    assert body["required"] is True

    component_name = body["content"][media_type]["schema"]["$ref"].rsplit("/", 1)[-1]
    component = openapi_document["components"]["schemas"][component_name]
    assert set(component["properties"]) == properties
    assert set(component["required"]) == required
    assert all(field.get("description") for field in component["properties"].values())
    if "password" in properties:
        assert component["properties"]["password"]["format"] == "password"


@pytest.mark.usefixtures("empty_registry")
def test_login_request_body_follows_the_login_methods_setting(settings):
    settings.ACCOUNT_LOGIN_METHODS = {"email", "username"}

    document = SchemaGenerator(patterns=[path("login/", AllAuthLoginView.as_api_view(client="browser"))]).get_schema(
        request=None, public=True
    )

    component = document["components"]["schemas"]["AllAuthLoginRequest"]
    assert set(component["properties"]) == {"email", "username", "password"}
    assert component["required"] == ["password"]


@pytest.mark.usefixtures("empty_registry")
def test_input_class_for_another_method_documents_no_body():
    class PutOnlyInputView(AllAuthLoginView):
        input_class = {"PUT": LoginInput}

    document = SchemaGenerator(patterns=[path("login/", PutOnlyInputView.as_api_view(client="browser"))]).get_schema(
        request=None, public=True
    )

    assert "requestBody" not in document["paths"]["/login/"]["post"]


@pytest.mark.usefixtures("empty_registry")
def test_a_declared_request_replaces_the_input_class_fields():
    @extend_schema(request=SignInCodeSerializer)
    class SignInCodeView(AllAuthLoginView):
        pass

    document = SchemaGenerator(patterns=[path("login/", SignInCodeView.as_api_view(client="browser"))]).get_schema(
        request=None, public=True
    )

    content = document["paths"]["/login/"]["post"]["requestBody"]["content"]
    assert content["application/json"]["schema"] == {"$ref": "#/components/schemas/SignInCode"}
