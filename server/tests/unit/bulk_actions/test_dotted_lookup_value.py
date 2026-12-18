"""Detail routes whose lookup value contains a ``.``, such as an email address or the text key ``v1.2``."""

from http import HTTPStatus

import pytest
from django.urls import Resolver404
from django.urls import include
from django.urls import path
from django.urls import resolve
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.settings import spectacular_settings
from rest_framework.routers import SimpleRouter

from tests.bulk_actions.models import IntegerKeyGadget
from tests.bulk_actions.models import LookupKeyGadget
from tests.bulk_actions.models import StringKeyGadget
from tests.bulk_actions.serializers import StringKeyGadgetSerializer
from tests.bulk_actions.viewsets import IntegerKeyGadgetViewSet
from tests.bulk_actions.viewsets import LookupKeyGadgetViewSet
from tests.bulk_actions.viewsets import StringKeyGadgetViewSet
from tests.bulk_actions.viewsets import UUIDKeyGadgetViewSet
from tests.conftest import response_body
from tests.employee.models import User
from vueda.core.routers import VuedaRouter
from vueda.core.serializers import VuedaSerializer
from vueda.core.viewsets import VuedaReadOnlyViewSet
from vueda.core.viewsets import VuedaViewSet


class UserSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = User
        fields = ["id", "email"]


class UserByEmailViewSet(VuedaViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    lookup_field = "email"


class ReadOnlyStringKeyGadgetViewSet(VuedaReadOnlyViewSet):
    queryset = StringKeyGadget.objects.all()
    serializer_class = StringKeyGadgetSerializer


class NoDotStringKeyGadgetViewSet(StringKeyGadgetViewSet):
    """Keeps DRF's default pattern, as a viewset that uses format suffixes does."""

    lookup_value_regex = "[^/.]+"


vueda_router = VuedaRouter()
vueda_router.register("users", UserByEmailViewSet)
vueda_router.register("integer-key-gadgets", IntegerKeyGadgetViewSet)
vueda_router.register("string-key-gadgets", StringKeyGadgetViewSet)
vueda_router.register("lookup-key-gadgets", LookupKeyGadgetViewSet)
vueda_router.register("read-only-gadgets", ReadOnlyStringKeyGadgetViewSet, basename="read-only-gadget")
vueda_router.register("no-dot-gadgets", NoDotStringKeyGadgetViewSet, basename="no-dot-gadget")

converter_router = SimpleRouter(use_regex_path=False)
converter_router.register("string-key-gadgets", StringKeyGadgetViewSet, basename="converter-gadget")

schema_router = SimpleRouter()
schema_router.register("integer-key-gadgets", IntegerKeyGadgetViewSet)
schema_router.register("uuid-key-gadgets", UUIDKeyGadgetViewSet)
schema_router.register("lookup-key-gadgets", LookupKeyGadgetViewSet)
schema_router.register("no-dot-gadgets", NoDotStringKeyGadgetViewSet, basename="no-dot-gadget")

urlpatterns = [
    path("", include(vueda_router.urls)),
    path("converter/", include(converter_router.urls)),
]


@pytest.fixture(autouse=True)
def lookup_value_urls(settings):
    settings.ROOT_URLCONF = __name__


@pytest.mark.django_db
class TestDottedLookupValueRequests:
    def test_retrieve_by_an_email_lookup_field(self, client_with_permissions):
        user = User.objects.create_user(email="ana@domain.invalid", name="Ana")
        client = client_with_permissions("employee.read_user")

        response = client.get("/users/ana@domain.invalid/")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["id"] == user.pk

    @pytest.mark.parametrize("prefix", ["string-key-gadgets", "read-only-gadgets", "converter/string-key-gadgets"])
    def test_retrieve_by_a_text_primary_key(self, client_with_permissions, prefix):
        StringKeyGadget.objects.create(code="v1", name="without a dot")
        StringKeyGadget.objects.create(code="v1.2", name="with a dot")
        client = client_with_permissions("bulk_actions.read_stringkeygadget")

        response = client.get(f"/{prefix}/v1.2/")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["code"] == "v1.2"

    def test_an_integer_primary_key_with_a_dot_answers_404(self, client_with_permissions):
        IntegerKeyGadget.objects.create(pk=1, name="one")
        client = client_with_permissions("bulk_actions.read_integerkeygadget")

        response = client.get("/integer-key-gadgets/1.5/")

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)

    def test_a_detail_action_receives_the_whole_value(self, client_with_permissions):
        LookupKeyGadget.objects.create(sage_id="SAGE", name="without a dot")
        LookupKeyGadget.objects.create(sage_id="SAGE.1", name="with a dot")
        client = client_with_permissions("bulk_actions.update_lookupkeygadget")

        response = client.patch("/lookup-key-gadgets/SAGE.1/deactivate/")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert LookupKeyGadget.objects.get(sage_id="SAGE").is_active
        assert not LookupKeyGadget.objects.get(sage_id="SAGE.1").is_active


class TestLookupValuePattern:
    def test_a_value_with_a_slash_matches_no_route(self):
        with pytest.raises(Resolver404):
            resolve("/string-key-gadgets/v1/2/")

    def test_a_viewset_keeps_its_own_pattern(self):
        assert resolve("/no-dot-gadgets/v1/").kwargs == {"pk": "v1"}
        with pytest.raises(Resolver404):
            resolve("/no-dot-gadgets/v1.2/")


class TestLookupValueSchema:
    """
    The type of a lookup value in the OpenAPI document.

    drf-spectacular reads the type from the model only for a route that uses DRF's default pattern. It
    documents any other pattern as a string.
    """

    @pytest.mark.parametrize(
        ("schema_path", "expected"),
        [
            ("/integer-key-gadgets/{id}/", {"type": "integer"}),
            ("/uuid-key-gadgets/{id}/", {"type": "string", "format": "uuid"}),
            ("/lookup-key-gadgets/{sage_id}/", {"type": "string"}),
            ("/no-dot-gadgets/{code}/", {"type": "string"}),
        ],
    )
    def test_the_type_comes_from_the_lookup_field(self, monkeypatch, schema_path, expected):
        # One of the default hooks registers a model, which fails when it is already registered.
        monkeypatch.setattr(spectacular_settings, "PREPROCESSING_HOOKS", [])

        schema = SchemaGenerator(patterns=schema_router.urls).get_schema(request=None, public=True)

        parameters = schema["paths"][schema_path]["get"]["parameters"]
        path_parameter = next(parameter for parameter in parameters if parameter["in"] == "path")
        assert path_parameter["schema"].items() >= expected.items()
        assert "pattern" not in path_parameter["schema"]
