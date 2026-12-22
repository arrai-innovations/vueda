"""
A list response loads each plain to-many relation field that it returns in one query for all rows.

A plain to-many relation field is a ``ManyRelatedField``, which renders a list of keys. ``build_prefetch_plan``
prefetches such a field at the top level and inside an expanded object, so the query count of a list response does not
grow with the row count.
"""

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Prefetch
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.store import models as store_models
from tests.store import serializers as store_serializers
from vueda.core.viewsets import VuedaViewSet


pytestmark = pytest.mark.django_db
EXPAND_PARAM = settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]


class ProductViewSet(VuedaViewSet):
    queryset = store_models.Product.objects.all()
    serializer_class = store_serializers.ProductSerializer


class ProductWithPrefetchedCareViewSet(ProductViewSet):
    queryset = store_models.Product.objects.prefetch_related("special_care")


class ProductWithCarePrefetchQuerysetViewSet(ProductViewSet):
    queryset = store_models.Product.objects.prefetch_related(
        Prefetch("special_care", queryset=store_models.SpecialCare.objects.order_by("code"))
    )


class ProductOptionWithProductCareSerializer(store_serializers.ProductOptionSerializer):
    class Meta(store_serializers.ProductOptionSerializer.Meta):
        expandable_fields = {
            **store_serializers.ProductOptionSerializer.Meta.expandable_fields,
            "product": (
                store_serializers.ProductSerializer,
                {settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]: ["id", "special_care"]},
            ),
        }


class ProductOptionViewSet(VuedaViewSet):
    queryset = store_models.ProductOption.objects.all()
    serializer_class = ProductOptionWithProductCareSerializer
    permit_list_expands = ["product"]


class CustomerCartsViewSet(VuedaViewSet):
    queryset = store_models.Customer.objects.all()
    serializer_class = store_serializers.CustomerCartsBaseManagerSerializer


@pytest.fixture
def actor(user_with_permissions):
    user = user_with_permissions(
        "store.list_product", "store.list_productoption", "store.list_customer", "store.list_cart"
    )
    # Django caches a user's permissions at the first check. Loading the cache here keeps the permission queries out
    # of the counts that the tests compare.
    user.get_all_permissions()
    return user


def create_products(row_count):
    """Replace every product with `row_count` products, each with two special care rows and one option."""
    store_models.ProductOption.objects.all().delete()
    store_models.Product.objects.all().delete()
    distributor, _ = store_models.Distributor.objects.get_or_create(name="Prefetch Distributor")
    tangible_type, _ = store_models.TangibleType.objects.get_or_create(name="Prefetch Type")
    cares = [
        store_models.SpecialCare.objects.get_or_create(code=code, defaults={"field_that_contains_the_name": code})[0]
        for code in ("fragile", "cold")
    ]
    expected = {}
    for i in range(row_count):
        product = store_models.Product.objects.create(
            name=f"Product {i}", distributor=distributor, tangible_type=tangible_type, order_between=[1, 2]
        )
        product.special_care.set(cares)
        store_models.ProductOption.objects.create(product=product, name=f"Option {i}", sku=f"sku-{i}", gtin=f"{i}")
        expected[product.pk] = {care.pk for care in cares}
    return expected


def create_customers(row_count):
    """Replace every customer with `row_count` customers, each with two carts."""
    store_models.Cart.objects.all().delete()
    store_models.Customer.objects.all().delete()
    expected = {}
    for i in range(row_count):
        user = get_user_model().objects.create(email=f"carts-{row_count}-{i}@domain.invalid", name="Customer")
        customer = store_models.Customer.objects.create(user=user)
        carts = [store_models.Cart.objects.create(customer=customer) for _ in range(2)]
        expected[customer.pk] = {cart.pk for cart in carts}
    return expected


def list_rows(viewset, actor, query=""):
    """Return the response of `viewset`'s list action and the number of queries that it ran."""
    request = APIRequestFactory().get(f"/rows/{query}")
    force_authenticate(request, user=actor)
    with CaptureQueriesContext(connection) as captured:
        response = viewset.as_view({"get": "list"})(request)
        response.render()
    return response, len(captured)


@pytest.mark.parametrize(
    "viewset",
    [ProductViewSet, ProductWithPrefetchedCareViewSet, ProductWithCarePrefetchQuerysetViewSet],
    ids=["no-viewset-prefetch", "viewset-prefetch-lookup", "viewset-prefetch-queryset"],
)
def test_a_top_level_many_to_many_field_loads_in_one_query(actor, viewset):
    counts = {}
    for row_count in (2, 10):
        expected = create_products(row_count)

        response, counts[row_count] = list_rows(viewset, actor)

        assert response.status_code == status.HTTP_200_OK, response.data
        assert {row["id"]: set(row["special_care"]) for row in response.data["results"]} == expected

    assert len(set(counts.values())) == 1, f"query count grows with row count: {counts}"


def test_a_many_to_many_field_inside_an_expanded_object_loads_in_one_query(actor):
    counts = {}
    for row_count in (2, 10):
        expected = create_products(row_count)

        response, counts[row_count] = list_rows(ProductOptionViewSet, actor, f"?{EXPAND_PARAM}=product")

        assert response.status_code == status.HTTP_200_OK, response.data
        assert {
            row["product"]["id"]: set(row["product"]["special_care"]) for row in response.data["results"]
        } == expected

    assert len(set(counts.values())) == 1, f"query count grows with row count: {counts}"


def test_a_reverse_foreign_key_field_loads_in_one_query(actor):
    counts = {}
    for row_count in (2, 10):
        expected = create_customers(row_count)

        response, counts[row_count] = list_rows(CustomerCartsViewSet, actor)

        assert response.status_code == status.HTTP_200_OK, response.data
        assert {row["id"]: set(row["carts"]) for row in response.data["results"]} == expected

    assert len(set(counts.values())) == 1, f"query count grows with row count: {counts}"
