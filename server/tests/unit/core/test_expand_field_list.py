"""
An expand whose ``Meta.expandable_fields`` options hold a field list (``f``) returns the fields in that list.

``ProductOptionSerializer`` expands ``product`` with the list ``id``, ``distributor``, ``name``, ``disabled``, and
``tangible_type``. ``ProductSerializer`` expands ``distributor``, which is in that list, and ``special_care``,
which is not.
"""

from http import HTTPStatus

import pytest
from django.conf import settings
from django.urls import reverse
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from tests.conftest import response_body
from tests.store import serializers as store_serializers
from tests.store.models import Cart
from tests.store.models import CartItem
from tests.store.models import Customer
from tests.store.models import Distributor
from tests.store.models import OptionType
from tests.store.models import Product
from tests.store.models import ProductOption
from tests.store.models import TangibleType


EXPAND = settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]
FIELDS = settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]

PRODUCT_FIELDS = {"id", "distributor", "name", "disabled", "tangible_type"}


@pytest.fixture
def product_option():
    distributor = Distributor.objects.create(name="Field List Distributor", description="For expand field lists.")
    product = Product.objects.create(
        distributor=distributor,
        name="Field List Product",
        tangible_type=TangibleType.objects.get(code="physical"),
        order_between=(1, 10),
    )
    return ProductOption.objects.create(
        product=product,
        option_type=OptionType.objects.get(code="size"),
        name="Field List Option",
        sku="FIELD-LIST-SKU",
        gtin="1000000009999",
        price=1,
    )


@pytest.fixture
def read_product_option(client_with_permissions, product_option):
    api_client = client_with_permissions("store.read_productoption", "store.list_product", "store.list_distributor")

    def read(query):
        return api_client.get(
            reverse("store.productoption-detail", args=[product_option.pk]), data=query, format="json"
        )

    return read


@pytest.mark.django_db
class TestExpandFieldListOnReads:
    def test_expand_returns_the_fields_in_its_list(self, read_product_option):
        response = read_product_option({EXPAND: "product"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data["product"]) == PRODUCT_FIELDS

    @pytest.mark.parametrize("wildcard", ["*", "~all"])
    def test_wildcard_returns_the_fields_in_the_list(self, read_product_option, wildcard):
        response = read_product_option({EXPAND: "product", FIELDS: f"id,product.{wildcard}"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data["product"]) == PRODUCT_FIELDS

    def test_named_field_narrows_the_list(self, read_product_option):
        response = read_product_option({EXPAND: "product", FIELDS: "id,product.name"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data["product"]) == {"name"}

    def test_named_field_outside_the_list_is_rejected(self, read_product_option):
        response = read_product_option({EXPAND: "product", FIELDS: "id,product.description"})

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

    def test_nested_expand_in_the_list_is_expanded(self, read_product_option):
        response = read_product_option({EXPAND: "product,product.distributor"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data["product"]) == PRODUCT_FIELDS
        assert response.data["product"]["distributor"]["name"] == "Field List Distributor"

    def test_nested_expand_outside_the_list_is_rejected(self, read_product_option):
        response = read_product_option({EXPAND: "product,product.special_care"})

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

    @pytest.mark.parametrize("wildcard", ["*", "~all"])
    def test_wildcard_nested_expand_expands_the_relations_in_the_list(self, read_product_option, wildcard):
        response = read_product_option({EXPAND: f"product.{wildcard}"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data["product"]) == PRODUCT_FIELDS
        assert response.data["product"]["distributor"]["name"] == "Field List Distributor"

    def test_wildcard_nested_expand_with_a_named_field(self, read_product_option):
        response = read_product_option({EXPAND: "product.*", FIELDS: "id,product.name"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data["product"]) == {"name", "distributor"}

    def test_expand_without_a_list_returns_every_field(self, read_product_option):
        response = read_product_option({EXPAND: "product,product.distributor"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        serializer_fields = set(store_serializers.DistributorSerializer().fields) - {"available_actions"}
        assert set(response.data["product"]["distributor"]) == serializer_fields

    def test_write_response_returns_the_fields_in_the_list(self, client_with_permissions, product_option):
        api_client = client_with_permissions(
            "store.update_productoption", "store.read_productoption", "store.list_product"
        )

        response = api_client.patch(
            reverse("store.productoption-detail", args=[product_option.pk], query={EXPAND: "product"}),
            data={"name": "Renamed Option"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["name"] == "Renamed Option"
        assert set(response.data["product"]) == PRODUCT_FIELDS


@pytest.mark.django_db
class TestExpandFieldListInTheSerializer:
    """
    The serializer applies the list itself, so an action that does not check ``f`` still returns the list.

    Each test builds ``ProductOptionSerializer`` with ``e`` and ``f`` arguments, as a custom action can.
    """

    @pytest.fixture
    def serialize(self, user_with_permissions, product_option):
        request = Request(APIRequestFactory().get("/"))
        request.user = user_with_permissions("store.read_productoption", "store.list_product", "store.list_distributor")

        def serialize(fields, expand=("product",)):
            serializer = store_serializers.ProductOptionSerializer(
                product_option, context={"request": request}, **{EXPAND: expand, FIELDS: fields}
            )
            return serializer.data["product"]

        return serialize

    def test_named_field_outside_the_list_is_left_out(self, serialize):
        assert set(serialize(["id", "product.name", "product.description"])) == {"name"}

    def test_only_names_outside_the_list_return_the_list(self, serialize):
        assert set(serialize(["id", "product.description"])) == PRODUCT_FIELDS

    def test_wildcard_leaves_out_names_outside_the_list(self, serialize):
        assert set(serialize(["id", "product.*", "product.description"])) == PRODUCT_FIELDS

    def test_formatted_name_outside_the_list_is_left_out(self, serialize):
        assert set(serialize(["id", "product.name", "product.formatted_name"])) == {"name"}

    def test_nested_expand_outside_the_list_is_left_out(self, serialize):
        product = serialize(["*"], expand=["product.special_care", "product.distributor"])

        assert set(product) == PRODUCT_FIELDS
        assert product["distributor"]["name"] == "Field List Distributor"


@pytest.mark.django_db
@pytest.mark.parametrize("wildcard", ["*", "~all"])
def test_nested_write_through_a_wildcard_list_accepts_every_field(
    api_client, user_with_permissions, product_option, monkeypatch, wildcard
):
    serializer_path, options = store_serializers.CartSerializer.Meta.expandable_fields["cart_items"]
    monkeypatch.setitem(
        store_serializers.CartSerializer.Meta.expandable_fields,
        "cart_items",
        (serializer_path, {**options, FIELDS: [wildcard]}),
    )
    user = user_with_permissions("store.update_cart", "store.read_cart", "store.list_cartitem")
    cart = Cart.objects.create(customer=Customer.objects.create(user=user))
    cart_item = CartItem.objects.create(cart=cart, product_option=product_option, quantity=1)
    api_client.force_authenticate(user)
    new_quantity = cart_item.quantity + 1

    response = api_client.patch(
        reverse("store.cart-detail", args=[cart.pk], query={settings.NESTED_WRITE_PARAM: "cart_items"}),
        data={"cart_items": [{"id": cart_item.pk, "product_option": product_option.pk, "quantity": new_quantity}]},
        format="json",
    )

    assert response.status_code == HTTPStatus.OK, response_body(response)
    cart_item.refresh_from_db()
    assert cart_item.quantity == new_quantity
