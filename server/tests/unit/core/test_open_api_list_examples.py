"""List examples that drf-spectacular reuses from a serializer, generated in this process."""

import pytest
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.utils import OpenApiExample
from drf_spectacular.utils import extend_schema_serializer
from rest_framework import mixins
from rest_framework import pagination
from rest_framework import serializers
from rest_framework import viewsets
from rest_framework.routers import SimpleRouter

from tests.product.models import Product
from vueda import info
from vueda.core.pagination import VUEDAPageNumberPagination


@extend_schema_serializer(examples=[OpenApiExample("OneProductExample", value={"name": "Apple"})])
class OneProductExampleSerializer(serializers.Serializer):
    name = serializers.CharField()


@extend_schema_serializer(
    examples=[OpenApiExample("TwoProductsExample", value=[{"name": "Apple"}, {"name": "Pear"}], response_only=True)]
)
class TwoProductsExampleSerializer(serializers.Serializer):
    name = serializers.CharField()


@extend_schema_serializer(examples=[OpenApiExample("OnePairExample", value=[[1, 2]], response_only=True)])
class PairExampleSerializer(serializers.Serializer):
    """A serializer whose example has one item that is a list. Its tests check how the value is wrapped, not fields."""

    pair = serializers.ListField(child=serializers.IntegerField())


@extend_schema_serializer(
    examples=[OpenApiExample("ExternalProductsExample", external_value="https://example.com/products.json")]
)
class ExternalProductsExampleSerializer(serializers.Serializer):
    name = serializers.CharField()


class PlainSchemaPagination(pagination.BasePagination):
    """A paginator that keeps DRF's default get_paginated_response_schema, which returns the schema it is given."""


class UnreadableSchemaPagination(VUEDAPageNumberPagination):
    """A paginator whose response schema lacks one example value, so drf-spectacular cannot wrap an example."""

    def get_paginated_response_schema(self, schema):
        response_schema = super().get_paginated_response_schema(schema)
        del response_schema["properties"]["totalRecords"]["example"]
        return response_schema


class LinksPagination(VUEDAPageNumberPagination):
    """A paginator that adds a links key to its response schema but does not override get_example_response."""

    def get_paginated_response_schema(self, schema):
        response_schema = super().get_paginated_response_schema(schema)
        response_schema["required"] = [*response_schema["required"], "links"]
        response_schema["properties"]["links"] = {"type": "object", "example": {"next": None}}
        return response_schema


@pytest.fixture
def empty_registry():
    """Schema generation registers store.cart with model info, so start and end with an empty registry."""
    info.registration.get_empty_registry()
    yield
    info.registration.get_empty_registry()


@pytest.mark.usefixtures("empty_registry")
def test_a_serializer_example_of_one_item_gets_the_envelope_of_one_item(settings):
    class ProductViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = OneProductExampleSerializer
        pagination_class = VUEDAPageNumberPagination

    router = SimpleRouter()
    router.register("example-products", ProductViewSet, basename="example-product")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-products/"]["get"]["responses"]["200"]["content"]
    retrieve_content = document["paths"]["/example-products/{id}/"]["get"]["responses"]["200"]["content"]
    assert list_content["application/json"]["examples"]["OneProductExample"]["value"] == {
        "results": [{"name": "Apple"}],
        "columnTotals": {},
        "perPage": settings.REST_FRAMEWORK["PAGE_SIZE"],
        "totalPages": 1,
        "totalRecords": 1,
    }
    assert retrieve_content["application/json"]["examples"]["OneProductExample"]["value"] == {"name": "Apple"}


@pytest.mark.usefixtures("empty_registry")
def test_an_example_that_drf_spectacular_cannot_wrap_keeps_its_value():
    class ProductViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = OneProductExampleSerializer
        pagination_class = UnreadableSchemaPagination

    router = SimpleRouter()
    router.register("example-products", ProductViewSet, basename="example-product")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-products/"]["get"]["responses"]["200"]["content"]
    assert list_content["application/json"]["examples"]["OneProductExample"]["value"] == {"name": "Apple"}


@pytest.mark.usefixtures("empty_registry")
def test_a_paginator_with_other_envelope_keys_keeps_the_drf_spectacular_envelope(settings):
    class ProductViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = OneProductExampleSerializer
        pagination_class = LinksPagination

    router = SimpleRouter()
    router.register("example-products", ProductViewSet, basename="example-product")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-products/"]["get"]["responses"]["200"]["content"]
    value = list_content["application/json"]["examples"]["OneProductExample"]["value"]
    assert value["results"] == [{"name": "Apple"}]
    assert value["links"] == {"next": None}
    assert value["perPage"] == settings.MAX_PAGE_SIZE


@pytest.mark.usefixtures("empty_registry")
@pytest.mark.parametrize(
    "pagination_class",
    (LinksPagination, pagination.PageNumberPagination),
    ids=("subclass-with-other-keys", "drf-page-number"),
)
def test_a_list_of_items_fills_results_in_the_drf_spectacular_envelope(pagination_class):
    class ProductViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = TwoProductsExampleSerializer

    ProductViewSet.pagination_class = pagination_class
    router = SimpleRouter()
    router.register("example-products", ProductViewSet, basename="example-product")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-products/"]["get"]["responses"]["200"]["content"]
    value = list_content["application/json"]["examples"]["TwoProductsExample"]["value"]
    assert value["results"] == [{"name": "Apple"}, {"name": "Pear"}]


@pytest.mark.usefixtures("empty_registry")
@pytest.mark.parametrize(
    "pagination_class",
    (None, PlainSchemaPagination, UnreadableSchemaPagination),
    ids=("no-paginator", "plain-schema", "unreadable-schema"),
)
def test_a_list_of_items_without_an_envelope_is_the_example_value(pagination_class):
    class ProductViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = TwoProductsExampleSerializer

    ProductViewSet.pagination_class = pagination_class
    router = SimpleRouter()
    router.register("example-products", ProductViewSet, basename="example-product")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-products/"]["get"]["responses"]["200"]["content"]
    value = list_content["application/json"]["examples"]["TwoProductsExample"]["value"]
    assert value == [{"name": "Apple"}, {"name": "Pear"}]


@pytest.mark.usefixtures("empty_registry")
@pytest.mark.parametrize(
    "pagination_class",
    (None, PlainSchemaPagination, UnreadableSchemaPagination),
    ids=("no-paginator", "plain-schema", "unreadable-schema"),
)
def test_one_item_that_is_a_list_keeps_its_list_without_an_envelope(pagination_class):
    class PairViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = PairExampleSerializer

    PairViewSet.pagination_class = pagination_class
    router = SimpleRouter()
    router.register("example-pairs", PairViewSet, basename="example-pair")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-pairs/"]["get"]["responses"]["200"]["content"]
    assert list_content["application/json"]["examples"]["OnePairExample"]["value"] == [[1, 2]]


@pytest.mark.usefixtures("empty_registry")
@pytest.mark.parametrize(
    "pagination_class",
    (VUEDAPageNumberPagination, UnreadableSchemaPagination),
    ids=("vueda", "unreadable-schema"),
)
def test_an_example_with_an_external_value_keeps_it(pagination_class):
    class ProductViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = ExternalProductsExampleSerializer

    ProductViewSet.pagination_class = pagination_class
    router = SimpleRouter()
    router.register("example-products", ProductViewSet, basename="example-product")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-products/"]["get"]["responses"]["200"]["content"]
    example = list_content["application/json"]["examples"]["ExternalProductsExample"]
    assert example["externalValue"] == "https://example.com/products.json"


@extend_schema_serializer(
    examples=[OpenApiExample("RunWithResultsExample", value={"name": "Run", "results": [{"score": 1}]})]
)
class RunWithResultsExampleSerializer(serializers.Serializer):
    name = serializers.CharField()
    results = serializers.ListField(child=serializers.DictField())


@pytest.mark.usefixtures("empty_registry")
def test_an_unwrapped_example_with_its_own_results_keeps_its_value():
    class RunViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
        queryset = Product.objects.all()
        serializer_class = RunWithResultsExampleSerializer
        pagination_class = UnreadableSchemaPagination

    router = SimpleRouter()
    router.register("example-runs", RunViewSet, basename="example-run")
    document = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    list_content = document["paths"]["/example-runs/"]["get"]["responses"]["200"]["content"]
    assert list_content["application/json"]["examples"]["RunWithResultsExample"]["value"] == {
        "name": "Run",
        "results": [{"score": 1}],
    }
