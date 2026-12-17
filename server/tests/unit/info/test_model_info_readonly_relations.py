"""
Model-info `model_fields` reports the related model's `app_label` and `model` for a read-only relation field, for
forward relations and reverse relations alike, with the `opens_related_row` link value and `labels_from_choices`.
"""

from http import HTTPStatus

import pytest
from django.urls import reverse
from rest_framework import serializers

from tests.conftest import response_body
from tests.store import models as store_models
from tests.store.models import Cart
from tests.store.models import Product
from tests.store.models import SpecialCare
from tests.store.serializers import CustomerSerializer
from tests.store.serializers import DistributorSerializer
from tests.store.serializers import ProductSerializer
from tests.store.viewsets import CartViewSet
from tests.store.viewsets import CustomerViewSet
from tests.store.viewsets import DistributorViewSet
from tests.store.viewsets import ProductViewSet
from vueda import info
from vueda.core.serializers import VuedaSerializer
from vueda.info.field_resolution import read_only_relation_labels_from_choices
from vueda.info.field_resolution import read_only_relation_model


class ProductWithOptionsSerializer(ProductSerializer):
    product_options = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    distributor_name = serializers.SlugRelatedField(source="distributor", slug_field="name", read_only=True)
    distributor_text = serializers.StringRelatedField(source="distributor")

    class Meta(ProductSerializer.Meta):
        fields = [*ProductSerializer.Meta.fields, "product_options", "distributor_name", "distributor_text"]


class ProductWithOptionsViewSet(ProductViewSet):
    serializer_class = ProductWithOptionsSerializer


class CustomerWithDataSerializer(CustomerSerializer):
    customer_data = serializers.PrimaryKeyRelatedField(source="data", read_only=True)

    class Meta(CustomerSerializer.Meta):
        fields = [*CustomerSerializer.Meta.fields, "customer_data"]


class CustomerWithDataViewSet(CustomerViewSet):
    serializer_class = CustomerWithDataSerializer


class CartWithReadOnlyItemsSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = Cart
        fields = ["id", "cart_items", *VuedaSerializer.Meta.fields]
        read_only_fields = ["cart_items"]


class CartWithReadOnlyItemsViewSet(CartViewSet):
    serializer_class = CartWithReadOnlyItemsSerializer


@pytest.mark.django_db
class TestModelInfoReadOnlyRelations:
    @pytest.fixture(autouse=True)
    def register_models(self):
        info.registration.get_empty_registry()
        info.register(ProductWithOptionsSerializer, ProductWithOptionsViewSet)
        info.register(CustomerWithDataSerializer, CustomerWithDataViewSet)
        info.register(CartWithReadOnlyItemsSerializer, CartWithReadOnlyItemsViewSet)
        info.register(DistributorSerializer, DistributorViewSet)
        yield
        info.registration.get_empty_registry()

    # The model info detail answers when the user may run at least one action of the model's viewset. One read
    # permission passes that check for Product and Customer. CartViewSet has extra actions with no permission
    # classes, so a user who holds no permission may already run one, and the cart case grants nothing.
    # Distributor has a registered viewset that implements `retrieve` and looks rows up by primary key, so a primary
    # key relation to it opens the related row. The other related models have no registered viewset.
    @pytest.mark.parametrize(
        ("model_name", "field_name", "expected_model", "permissions", "opens_related_row"),
        [
            pytest.param(
                "product", "distributor", "distributor", ["store.read_product"], True, id="forward-foreign-key"
            ),
            pytest.param(
                "product",
                "distributor_name",
                "distributor",
                ["store.read_product"],
                False,
                id="forward-foreign-key-slug",
            ),
            pytest.param(
                "product", "product_options", "productoption", ["store.read_product"], False, id="reverse-foreign-key"
            ),
            pytest.param(
                "customer", "customer_data", "customerdata", ["store.read_customer"], False, id="reverse-one-to-one"
            ),
            pytest.param("cart", "cart_items", "cartitem", [], False, id="reverse-foreign-key-meta-read-only-fields"),
        ],
    )
    def test_reports_related_model(
        self, client_with_permissions, settings, model_name, field_name, expected_model, permissions, opens_related_row
    ):
        api_client = client_with_permissions(*permissions)

        response = api_client.get(
            reverse("info.model_info-detail", args=("store", model_name)),
            data={settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_fields"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        field_data = response.data["model_fields"][field_name]
        assert field_data["read_only"] is True, response_body(response)
        assert field_data["app_label"] == "store", response_body(response)
        assert field_data["model"] == expected_model, response_body(response)
        assert field_data["choices"] is False, response_body(response)
        assert field_data["opens_related_row"] is opens_related_row, response_body(response)
        assert field_data["labels_from_choices"] is True, response_body(response)

    def test_a_relation_whose_values_are_not_keys_is_not_labeled_from_choices(self, client_with_permissions, settings):
        # A StringRelatedField holds each row's text, which names no row, so the field choices endpoint cannot label
        # it. Model info still names its related model.
        api_client = client_with_permissions("store.read_product")

        response = api_client.get(
            reverse("info.model_info-detail", args=("store", "product")),
            data={settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_fields"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        field_data = response.data["model_fields"]["distributor_text"]
        assert field_data["read_only"] is True, response_body(response)
        assert field_data["app_label"] == "store", response_body(response)
        assert field_data["model"] == "distributor", response_body(response)
        assert field_data["opens_related_row"] is False, response_body(response)
        assert field_data["labels_from_choices"] is False, response_body(response)


@pytest.mark.parametrize(
    ("model_field", "expected_model"),
    [
        pytest.param(Product._meta.get_field("special_care"), SpecialCare, id="many-to-many-field"),
        pytest.param(SpecialCare._meta.get_field("product"), Product, id="many-to-many-rel"),
    ],
)
def test_read_only_relation_model_follows_many_to_many(model_field, expected_model):
    # The store app has no reverse many-to-many relation that a serializer field can name: `special_care` sets no
    # `related_name`, so its accessor `product_set` differs from the `product` name that `_meta.get_field()` knows.
    # This checks the helper on both sides of the relation directly.
    field = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    assert read_only_relation_model(field, model_field) is expected_model


def test_read_only_relation_model_ignores_a_writable_relation():
    field = serializers.PrimaryKeyRelatedField(queryset=SpecialCare.objects.all(), many=True)

    assert read_only_relation_model(field, Product._meta.get_field("special_care")) is None


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        pytest.param(serializers.PrimaryKeyRelatedField(read_only=True), True, id="primary-key"),
        pytest.param(serializers.SlugRelatedField(slug_field="name", read_only=True), True, id="slug"),
        pytest.param(
            serializers.SlugRelatedField(slug_field="name", many=True, read_only=True), True, id="to-many-slug"
        ),
        pytest.param(serializers.StringRelatedField(), False, id="string"),
        pytest.param(serializers.StringRelatedField(many=True, read_only=True), False, id="to-many-string"),
        pytest.param(
            serializers.HyperlinkedRelatedField(view_name="distributor-detail", read_only=True),
            False,
            id="hyperlinked",
        ),
    ],
)
def test_read_only_relation_labels_from_choices_needs_a_key_relation(field, expected):
    model_field = Product._meta.get_field("distributor")

    assert read_only_relation_model(field, model_field) is store_models.Distributor
    assert read_only_relation_labels_from_choices(field, model_field) is expected


def test_read_only_relation_model_ignores_a_relation_without_a_model_relation():
    field = serializers.PrimaryKeyRelatedField(read_only=True)

    assert read_only_relation_model(field, None) is None
    assert read_only_relation_labels_from_choices(field, None) is False
