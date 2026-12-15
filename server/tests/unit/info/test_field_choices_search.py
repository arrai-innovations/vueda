"""
Search, order, and pages of a relation field's options on the field choices endpoint, the ``searchable`` flag in
model info, and the ``vueda_info.W003``, ``vueda_info.W004``, and ``vueda_info.E021`` system checks.

The serializers below are registered without a viewset, so every search runs without a viewset on the related
model.
"""

import datetime
from http import HTTPStatus

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import F
from django.db.models import Value
from django.db.models.functions import Concat
from django.test.utils import CaptureQueriesContext
from rest_framework.reverse import reverse

from tests.conftest import response_body
from tests.store import models as store_models
from vueda import info
from vueda.core.serializers import VuedaPrimaryKeyRelatedField
from vueda.core.serializers import VuedaSerializer
from vueda.core.serializers import VuedaSlugRelatedField
from vueda.info.checks import check_relation_search_configuration


PRODUCT_PERMISSIONS = (
    "store.read_product",
    "store.list_tangibletype",
    "store.list_distributor",
    "store.list_specialcare",
)
CART_ITEM_PERMISSIONS = ("store.read_cartitem", "store.list_cart")


class SearchProductSerializer(VuedaSerializer):
    """``tangible_type`` searches the formatted name. ``distributor`` and ``special_care`` declare their own
    ``search_fields`` through ``Meta.extra_kwargs``."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "tangible_type", "distributor", "special_care"]
        extra_kwargs = {
            "distributor": {"search_fields": ["product__name"]},
            "special_care": {"search_fields": ["code"]},
        }


class LookupLabelProductSerializer(VuedaSerializer):
    """``special_care`` searches the formatted name, which ``SpecialCare`` takes from its lookup expression."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "special_care"]


class SpecialCareByProductSerializer(VuedaSerializer):
    """``special_care`` searches the names of the products that use each special care, across the many-to-many."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "special_care"]
        extra_kwargs = {"special_care": {"search_fields": ["product__name"]}}


class SlugSpecialCareProductSerializer(VuedaSerializer):
    """``special_care`` keys its options by ``code`` and searches the formatted name."""

    special_care = VuedaSlugRelatedField(
        slug_field="code", queryset=store_models.SpecialCare.objects.all(), many=True, required=False
    )

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "special_care"]


class CodePrefixSpecialCareField(VuedaPrimaryKeyRelatedField):
    """Offers the special cares whose code starts with the ``code_prefix`` query parameter, when the request
    sends one."""

    def get_queryset(self):
        queryset = store_models.SpecialCare.objects.all()
        request = self.context.get("request")
        code_prefix = request.query_params.get("code_prefix") if request is not None else None
        if code_prefix:
            queryset = queryset.filter(code__startswith=code_prefix)
        return queryset


class CodePrefixProductSerializer(VuedaSerializer):
    special_care = CodePrefixSpecialCareField(many=True, required=False)

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "special_care"]


def special_cares_with_bin_codes():
    """Special cares with ``bin_code``, an annotation that the default manager does not add."""
    return store_models.SpecialCare.objects.annotate(bin_code=Concat(Value("bin-"), F("code")))


class BinCodeProductSerializer(VuedaSerializer):
    """``special_care`` searches ``bin_code``, which only the field's queryset annotates."""

    special_care = VuedaPrimaryKeyRelatedField(
        queryset=special_cares_with_bin_codes(), many=True, required=False, search_fields=["bin_code"]
    )

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "special_care"]


class BinCodeOrProductNameProductSerializer(VuedaSerializer):
    """``special_care`` searches ``bin_code`` and, across the many-to-many, the names of the products that use
    each special care."""

    special_care = VuedaPrimaryKeyRelatedField(
        queryset=special_cares_with_bin_codes(),
        many=True,
        required=False,
        search_fields=["bin_code", "product__name"],
    )

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "special_care"]


class ConditionProductSerializer(VuedaSerializer):
    """``condition`` has static choices."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "condition"]


class OptOutProductSerializer(VuedaSerializer):
    """``tangible_type`` opts out of search, although the database can search its formatted name."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "tangible_type"]
        extra_kwargs = {"tangible_type": {"used_without_search": True}}


class CartItemCartSerializer(VuedaSerializer):
    """``cart`` offers carts, whose formatted name ``get_formatted_name()`` computes. It sets no search."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.CartItem
        fields = ["id", "cart"]


class CartItemCartSearchSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.CartItem
        fields = ["id", "cart"]
        extra_kwargs = {"cart": {"search_fields": ["customer__user__name"]}}


class CartItemCartWithoutSearchSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.CartItem
        fields = ["id", "cart"]
        extra_kwargs = {"cart": {"used_without_search": True}}


class CartItemCartTruthyOptOutSerializer(VuedaSerializer):
    """``used_without_search`` counts only when it is ``True``."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.CartItem
        fields = ["id", "cart"]
        extra_kwargs = {"cart": {"used_without_search": "yes"}}


class CartItemCartNewestFirstSerializer(VuedaSerializer):
    cart = VuedaPrimaryKeyRelatedField(queryset=store_models.Cart.objects.order_by("-pk"), used_without_search=True)

    class Meta(VuedaSerializer.Meta):
        model = store_models.CartItem
        fields = ["id", "cart"]


def special_care_search_serializer(search_fields):
    """A ``Product`` serializer whose ``special_care`` field declares ``search_fields``."""

    class SpecialCareSearchProductSerializer(VuedaSerializer):
        class Meta(VuedaSerializer.Meta):
            model = store_models.Product
            fields = ["id", "name", "special_care"]
            extra_kwargs = {"special_care": {"search_fields": search_fields}}

    return SpecialCareSearchProductSerializer


def bin_code_search_serializer(search_fields):
    """A ``Product`` serializer whose ``special_care`` field searches a queryset that annotates ``bin_code``."""

    class BinCodeSearchProductSerializer(VuedaSerializer):
        special_care = VuedaPrimaryKeyRelatedField(
            queryset=special_cares_with_bin_codes(), many=True, required=False, search_fields=search_fields
        )

        class Meta(VuedaSerializer.Meta):
            model = store_models.Product
            fields = ["id", "name", "special_care"]

    return BinCodeSearchProductSerializer


def cart_search_serializer(search_fields):
    """A ``CartItem`` serializer whose ``cart`` field declares ``search_fields``."""

    class CartSearchCartItemSerializer(VuedaSerializer):
        class Meta(VuedaSerializer.Meta):
            model = store_models.CartItem
            fields = ["id", "cart"]
            extra_kwargs = {"cart": {"search_fields": search_fields}}

    return CartSearchCartItemSerializer


class RequestOnlySpecialCareField(VuedaPrimaryKeyRelatedField):
    """Builds its queryset from the request, so its annotations are unknown outside one."""

    def get_queryset(self):
        return store_models.SpecialCare.objects.annotate(
            request_code=Value(self.context["request"].query_params["code"])
        )


class RequestOnlySpecialCareProductSerializer(VuedaSerializer):
    special_care = RequestOnlySpecialCareField(many=True, required=False, search_fields=["request_code"])

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "special_care"]


@pytest.fixture(autouse=True)
def empty_registry():
    info.registration.get_empty_registry()
    yield
    info.registration.get_empty_registry()


def get_choices(client, app_label, model, field, **params):
    response = client.get(
        reverse("info.model_info_choices-list", args=(app_label, model, field)), params, format="json"
    )
    assert response.status_code == HTTPStatus.OK, response_body(response)
    return response.data


def labels(data):
    return [option["label"] for option in data["results"]]


def make_tangible_types(*names):
    return [
        store_models.TangibleType.objects.create(code=f"code-{index}", name=name) for index, name in enumerate(names)
    ]


def make_product(name, distributor, tangible_type):
    return store_models.Product.objects.create(
        name=name, distributor=distributor, tangible_type=tangible_type, order_between=[1, 2]
    )


def make_special_cares(*names):
    return [
        store_models.SpecialCare.objects.create(code=f"special-care-{index}", field_that_contains_the_name=name)
        for index, name in enumerate(names)
    ]


def count_choices_queries(client, app_label, model, field, page_sizes, **params):
    """Return the number of queries that each page size runs, after one request that warms per-request caches."""
    page_size_param = settings.PAGE_SIZE_QUERY_PARAM
    get_choices(client, app_label, model, field, **params)
    counts = []
    for page_size in page_sizes:
        with CaptureQueriesContext(connection) as captured:
            data = get_choices(client, app_label, model, field, **params, **{page_size_param: page_size})
        assert len(data["results"]) == page_size
        counts.append(len(captured))
    return counts


def make_carts(count, prefix="cart-owner"):
    carts = []
    for index in range(count):
        user = get_user_model().objects.create(
            email=f"{prefix}-{index}@domain.invalid", name=f"Cart Owner {index}", is_active=True
        )
        carts.append(store_models.Cart.objects.create(customer=store_models.Customer.objects.create(user=user)))
    return carts


@pytest.mark.django_db
class TestSearchByFormattedName:
    @pytest.fixture
    def client(self, client_with_permissions):
        info.register_serializer(SearchProductSerializer)
        return client_with_permissions(*PRODUCT_PERMISSIONS)

    def test_search_matches_the_formatted_name(self, client):
        make_tangible_types("Apple", "Banana", "Pineapple")

        data = get_choices(client, "store", "product", "tangible_type", s="apple")

        assert labels(data) == ["Apple", "Pineapple"]

    def test_options_sort_by_label_with_the_primary_key_breaking_ties(self, client):
        first_plum, cherry, second_plum = make_tangible_types("Plum", "Cherry", "Plum")

        data = get_choices(
            client, "store", "product", "tangible_type", value=[str(first_plum.pk), str(cherry.pk), str(second_plum.pk)]
        )

        assert [option["value"] for option in data["results"]] == [
            str(cherry.pk),
            str(first_plum.pk),
            str(second_plum.pk),
        ]

    def test_search_finds_the_row_whose_label_sorts_last(self, client):
        row_count = store_models.TangibleType.objects.count() + 250
        store_models.TangibleType.objects.bulk_create(
            store_models.TangibleType(code=f"code-{index}", name=f"Type {index:03}") for index in range(250)
        )

        all_options = get_choices(client, "store", "product", "tangible_type")
        searched = get_choices(client, "store", "product", "tangible_type", s="Type 249")

        assert all_options["totalRecords"] == row_count
        assert "Type 249" not in labels(all_options)
        assert labels(searched) == ["Type 249"]

    def test_pages_follow_the_search(self, client):
        make_tangible_types("Red 1", "Blue", "Red 2", "Red 3", "Green", "Red 4", "Red 5")
        page_size_param = settings.PAGE_SIZE_QUERY_PARAM
        page_param = settings.PAGE_QUERY_PARAM

        pages = [
            get_choices(client, "store", "product", "tangible_type", s="red", **{page_size_param: 2, page_param: page})
            for page in (1, 2, 3)
        ]

        assert [page["totalRecords"] for page in pages] == [5, 5, 5]
        assert [labels(page) for page in pages] == [["Red 1", "Red 2"], ["Red 3", "Red 4"], ["Red 5"]]

    def test_search_combines_with_value(self, client):
        _apple, banana, pineapple = make_tangible_types("Apple", "Banana", "Pineapple")

        matching = get_choices(client, "store", "product", "tangible_type", s="apple", value=str(pineapple.pk))
        not_matching = get_choices(client, "store", "product", "tangible_type", s="apple", value=str(banana.pk))

        assert labels(matching) == ["Pineapple"]
        assert labels(not_matching) == []

    def test_search_matches_a_formatted_name_from_a_lookup_expression(self, client_with_permissions):
        info.register_serializer(LookupLabelProductSerializer)
        client = client_with_permissions(*PRODUCT_PERMISSIONS)
        make_special_cares("Keep qzx dry", "Handle with care", "Qzx side up")

        data = get_choices(client, "store", "product", "special_care", s="qzx")

        assert labels(data) == ["Keep qzx dry", "Qzx side up"]

    def test_page_size_adds_no_queries(self, client_with_permissions):
        info.register_serializer(LookupLabelProductSerializer)
        client = client_with_permissions(*PRODUCT_PERMISSIONS)
        make_special_cares(*(f"Qzx care {index}" for index in range(6)))

        counts = count_choices_queries(client, "store", "product", "special_care", (2, 5), s="qzx")

        assert counts[0] == counts[1]


@pytest.mark.django_db
class TestSearchFields:
    @pytest.fixture
    def client(self, client_with_permissions):
        info.register_serializer(SearchProductSerializer)
        return client_with_permissions(*PRODUCT_PERMISSIONS)

    def test_field_search_fields_replace_the_formatted_name(self, client):
        store_models.SpecialCare.objects.create(code="QZX-HANDLE", field_that_contains_the_name="Handle with care")
        store_models.SpecialCare.objects.create(code="QZY-COLD", field_that_contains_the_name="Keep qzx items cold")

        by_code = get_choices(client, "store", "product", "special_care", s="qzx")

        assert labels(by_code) == ["Handle with care"]

    def test_search_through_a_to_many_relation_returns_each_row_once(self, client):
        (tangible_type,) = make_tangible_types("Furniture")
        red = store_models.Distributor.objects.create(name="Red Furniture Co")
        blue = store_models.Distributor.objects.create(name="Blue Furniture Co")
        make_product("Red chair", red, tangible_type)
        make_product("Red table", red, tangible_type)
        make_product("Blue chair", blue, tangible_type)

        data = get_choices(client, "store", "product", "distributor", s="red")

        assert data["totalRecords"] == 1
        assert labels(data) == ["Red Furniture Co"]

    def test_search_through_a_many_to_many_relation_returns_each_row_once(self, client_with_permissions):
        info.register_serializer(SpecialCareByProductSerializer)
        client = client_with_permissions(*PRODUCT_PERMISSIONS)
        fragile, cold = make_special_cares("Fragile", "Keep cold")
        (tangible_type,) = make_tangible_types("Furniture")
        distributor = store_models.Distributor.objects.create(name="Furniture Co")
        for name, special_cares in (("Qzx chair", [fragile]), ("Qzx table", [fragile]), ("Sofa", [cold])):
            make_product(name, distributor, tangible_type).special_care.set(special_cares)

        data = get_choices(client, "store", "product", "special_care", s="qzx")

        assert data["totalRecords"] == 1
        assert labels(data) == ["Fragile"]

    def test_search_fields_match_a_column_that_the_field_queryset_annotates(self, client_with_permissions):
        info.register_serializer(BinCodeProductSerializer)
        client = client_with_permissions(*PRODUCT_PERMISSIONS)
        store_models.SpecialCare.objects.create(code="qzx", field_that_contains_the_name="Fragile")
        store_models.SpecialCare.objects.create(code="qzy", field_that_contains_the_name="Keep cold")

        data = get_choices(client, "store", "product", "special_care", s="bin-qzx")

        assert labels(data) == ["Fragile"]

    def test_search_through_a_many_to_many_relation_matches_against_the_field_queryset(self, client_with_permissions):
        info.register_serializer(BinCodeOrProductNameProductSerializer)
        client = client_with_permissions(*PRODUCT_PERMISSIONS)
        fragile, cold, _dry = make_special_cares("Fragile", "Keep cold", "Keep dry")
        (tangible_type,) = make_tangible_types("Furniture")
        distributor = store_models.Distributor.objects.create(name="Furniture Co")
        make_product("Qzx chair", distributor, tangible_type).special_care.set([fragile])

        by_product_name = get_choices(client, "store", "product", "special_care", s="qzx")
        by_bin_code = get_choices(client, "store", "product", "special_care", s=f"bin-{cold.code}")

        assert labels(by_product_name) == ["Fragile"]
        assert labels(by_bin_code) == ["Keep cold"]


@pytest.mark.django_db
class TestSlugAndRequestNarrowedOptions:
    def test_slug_options_search_and_page_by_label(self, client_with_permissions):
        info.register_serializer(SlugSpecialCareProductSerializer)
        client = client_with_permissions(*PRODUCT_PERMISSIONS)
        store_models.SpecialCare.objects.create(code="qzx-c", field_that_contains_the_name="Qzx Cold")
        store_models.SpecialCare.objects.create(code="qzx-a", field_that_contains_the_name="Qzx Airy")
        store_models.SpecialCare.objects.create(code="qzx-b", field_that_contains_the_name="Qzx Boxed")
        store_models.SpecialCare.objects.create(code="other", field_that_contains_the_name="Fragile")
        page_size_param = settings.PAGE_SIZE_QUERY_PARAM
        page_param = settings.PAGE_QUERY_PARAM

        pages = [
            get_choices(client, "store", "product", "special_care", s="qzx", **{page_size_param: 2, page_param: page})
            for page in (1, 2)
        ]

        assert [page["totalRecords"] for page in pages] == [3, 3]
        assert [page["results"] for page in pages] == [
            [{"label": "Qzx Airy", "value": "qzx-a"}, {"label": "Qzx Boxed", "value": "qzx-b"}],
            [{"label": "Qzx Cold", "value": "qzx-c"}],
        ]

    def test_field_get_queryset_narrows_options_by_a_query_parameter(self, client_with_permissions):
        info.register_serializer(CodePrefixProductSerializer)
        client = client_with_permissions(*PRODUCT_PERMISSIONS)
        store_models.SpecialCare.objects.create(code="qzx-1", field_that_contains_the_name="Qzx Dry")
        store_models.SpecialCare.objects.create(code="qzx-2", field_that_contains_the_name="Qzx Wet")
        store_models.SpecialCare.objects.create(code="qzy-1", field_that_contains_the_name="Qzy Dry")

        narrowed = get_choices(client, "store", "product", "special_care", code_prefix="qzx")
        narrowed_and_searched = get_choices(client, "store", "product", "special_care", code_prefix="qzx", s="dry")
        searched = get_choices(client, "store", "product", "special_care", s="dry")

        assert labels(narrowed) == ["Qzx Dry", "Qzx Wet"]
        assert labels(narrowed_and_searched) == ["Qzx Dry"]
        assert "Qzy Dry" in labels(searched)


@pytest.mark.django_db
def test_static_choices_ignore_s(client_with_permissions):
    info.register_serializer(ConditionProductSerializer)
    client = client_with_permissions("store.read_product")

    all_choices = get_choices(client, "store", "product", "condition")
    searched = get_choices(client, "store", "product", "condition", s="refurb")

    assert labels(searched) == labels(all_choices) == ["Like New", "New", "Refurbished", "Used"]


@pytest.mark.django_db
class TestLabelsFromGetFormattedName:
    def test_a_field_without_search_ignores_s(self, client_with_permissions):
        info.register_serializer(CartItemCartSerializer)
        client = client_with_permissions(*CART_ITEM_PERMISSIONS)
        carts = make_carts(3)

        data = get_choices(client, "store", "cartitem", "cart", s="cart-owner-1")

        assert [option["value"] for option in data["results"]] == [str(cart.pk) for cart in carts]

    def test_search_fields_search_the_database(self, client_with_permissions):
        info.register_serializer(CartItemCartSearchSerializer)
        client = client_with_permissions(*CART_ITEM_PERMISSIONS)
        make_carts(3)

        data = get_choices(client, "store", "cartitem", "cart", s="Owner 1")

        assert labels(data) == ["cart-owner-1@domain.invalid"]

    def test_page_size_adds_no_queries(self, client_with_permissions):
        info.register_serializer(CartItemCartSearchSerializer)
        client = client_with_permissions(*CART_ITEM_PERMISSIONS)
        make_carts(6)

        counts = count_choices_queries(client, "store", "cartitem", "cart", (2, 5), s="Cart Owner")

        assert counts[0] == counts[1]

    def test_pages_follow_meta_ordering_and_hold_each_row_once(self, client_with_permissions, monkeypatch):
        info.register_serializer(CartItemCartSerializer)
        client = client_with_permissions(*CART_ITEM_PERMISSIONS)
        carts = make_carts(5)
        # Meta.ordering sorts by expected_delivery_time, nulls first. The two carts without one come first,
        # by primary key, then the rest by delivery time.
        for cart, days in zip(carts[:3], (3, 1, 2), strict=True):
            cart.expected_delivery_time = datetime.timedelta(days=days)
            cart.save()
        expected = [carts[3], carts[4], carts[1], carts[2], carts[0]]

        calls = []
        get_formatted_name = store_models.Cart.get_formatted_name

        def counting_get_formatted_name(self):
            calls.append(self.pk)
            return get_formatted_name(self)

        monkeypatch.setattr(store_models.Cart, "get_formatted_name", counting_get_formatted_name)

        page_size_param = settings.PAGE_SIZE_QUERY_PARAM
        page_param = settings.PAGE_QUERY_PARAM
        values = []
        for page in (1, 2, 3):
            calls.clear()
            data = get_choices(client, "store", "cartitem", "cart", **{page_size_param: 2, page_param: page})
            values.extend(option["value"] for option in data["results"])
            assert len(calls) == len(data["results"])

        assert values == [str(cart.pk) for cart in expected]

    def test_options_follow_the_field_querysets_own_order(self, client_with_permissions):
        info.register_serializer(CartItemCartNewestFirstSerializer)
        client = client_with_permissions(*CART_ITEM_PERMISSIONS)
        carts = make_carts(3)

        data = get_choices(client, "store", "cartitem", "cart")

        assert [option["value"] for option in data["results"]] == [str(cart.pk) for cart in reversed(carts)]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("serializer_class", "field", "permissions", "searchable"),
    [
        pytest.param(SearchProductSerializer, "tangible_type", PRODUCT_PERMISSIONS, True, id="formatted_name"),
        pytest.param(SearchProductSerializer, "special_care", PRODUCT_PERMISSIONS, True, id="search_fields_many"),
        pytest.param(OptOutProductSerializer, "tangible_type", PRODUCT_PERMISSIONS, False, id="opt_out"),
        pytest.param(CartItemCartSerializer, "cart", CART_ITEM_PERMISSIONS, False, id="get_formatted_name"),
        pytest.param(CartItemCartSearchSerializer, "cart", CART_ITEM_PERMISSIONS, True, id="get_formatted_name_search"),
        pytest.param(
            CartItemCartWithoutSearchSerializer, "cart", CART_ITEM_PERMISSIONS, False, id="get_formatted_name_opt_out"
        ),
    ],
)
def test_model_info_reports_whether_a_relation_field_is_searchable(
    client_with_permissions, serializer_class, field, permissions, searchable
):
    info.register_serializer(serializer_class)
    client = client_with_permissions(*permissions)
    meta = serializer_class.Meta.model._meta

    response = client.get(
        reverse("info.model_info-detail", args=(meta.app_label, meta.model_name)),
        {settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_fields"},
        format="json",
    )

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert response.data["model_fields"][field]["searchable"] is searchable


def test_relation_fields_built_from_the_model_take_the_search_settings():
    fields = SearchProductSerializer().fields

    assert isinstance(fields["distributor"], VuedaPrimaryKeyRelatedField)
    assert fields["distributor"].search_fields == ["product__name"]
    assert fields["special_care"].child_relation.search_fields == ["code"]


@pytest.mark.parametrize("many", [False, True], ids=["single", "many"])
def test_string_search_fields_raise(many):
    with pytest.raises(TypeError, match=r"\['name'\]"):
        VuedaPrimaryKeyRelatedField(queryset=store_models.SpecialCare.objects.all(), many=many, search_fields="name")


@pytest.mark.parametrize("many", [False, True], ids=["single", "many"])
def test_empty_search_fields_raise(many):
    with pytest.raises(ValueError, match="used_without_search=True"):
        VuedaPrimaryKeyRelatedField(queryset=store_models.SpecialCare.objects.all(), many=many, search_fields=[])


@pytest.mark.parametrize(
    ("serializer_class", "expected_ids"),
    [
        pytest.param(CartItemCartSerializer, ["vueda_info.W003"], id="get_formatted_name_without_search"),
        pytest.param(CartItemCartTruthyOptOutSerializer, ["vueda_info.W003"], id="opt_out_must_be_true"),
        pytest.param(CartItemCartSearchSerializer, [], id="search_fields"),
        pytest.param(CartItemCartWithoutSearchSerializer, [], id="opt_out"),
        pytest.param(SearchProductSerializer, [], id="database_formatted_name"),
        pytest.param(OptOutProductSerializer, ["vueda_info.W004"], id="opt_out_with_database_formatted_name"),
    ],
)
def test_relation_search_check(serializer_class, expected_ids):
    info.register_serializer(serializer_class)

    warnings = check_relation_search_configuration(None)

    assert [warning.id for warning in warnings] == expected_ids
    assert all(warning.obj is serializer_class for warning in warnings)


@pytest.mark.parametrize(
    ("serializer_class", "unresolved_path"),
    [
        pytest.param(special_care_search_serializer(["nmae"]), "nmae", id="first_name"),
        pytest.param(special_care_search_serializer(["product__nmae"]), "product__nmae", id="later_name_many"),
        pytest.param(cart_search_serializer(["customer__user__nmae"]), "customer__user__nmae", id="later_name_single"),
        pytest.param(special_care_search_serializer(["^nmae"]), "nmae", id="prefixed"),
        pytest.param(special_care_search_serializer(["V:product__nmae"]), "product__nmae", id="ranked_prefix"),
        pytest.param(bin_code_search_serializer(["bin_code__nmae"]), "bin_code__nmae", id="after_annotation"),
    ],
)
def test_relation_search_check_reports_unresolved_path(serializer_class, unresolved_path):
    info.register_serializer(serializer_class)

    messages = check_relation_search_configuration(None)

    assert [message.id for message in messages] == ["vueda_info.E021"]
    assert messages[0].obj is serializer_class
    assert f"search_fields names '{unresolved_path}'" in messages[0].msg
    # Django's own reason follows, naming the segment that it cannot resolve.
    assert "'nmae'" in messages[0].msg.partition("cannot resolve.")[2]


@pytest.mark.parametrize(
    ("serializer_class", "relation_path"),
    [
        pytest.param(special_care_search_serializer(["product"]), "product", id="many"),
        pytest.param(cart_search_serializer(["customer"]), "customer", id="single"),
        pytest.param(cart_search_serializer(["customer__user"]), "customer__user", id="later_name"),
        pytest.param(special_care_search_serializer(["^product"]), "product", id="prefixed"),
    ],
)
def test_relation_search_check_reports_path_that_ends_on_relation(serializer_class, relation_path):
    info.register_serializer(serializer_class)

    messages = check_relation_search_configuration(None)

    assert [message.id for message in messages] == ["vueda_info.E021"]
    assert messages[0].obj is serializer_class
    assert f"search_fields names '{relation_path}', which ends on a relation" in messages[0].msg
    assert f"'{relation_path}__name'" in messages[0].hint


@pytest.mark.parametrize(
    "serializer_class",
    [
        pytest.param(special_care_search_serializer(["code", "^field_that_contains_the_name"]), id="single_valued"),
        pytest.param(special_care_search_serializer(["product__name"]), id="many_valued"),
        pytest.param(cart_search_serializer(["customer__user__name"]), id="single_valued_depth"),
        pytest.param(bin_code_search_serializer(["bin_code", "product__name"]), id="annotation"),
        pytest.param(LookupLabelProductSerializer, id="default_formatted_name"),
        pytest.param(RequestOnlySpecialCareProductSerializer, id="queryset_needs_request"),
    ],
)
def test_relation_search_check_accepts_resolved_path(serializer_class):
    info.register_serializer(serializer_class)

    assert check_relation_search_configuration(None) == []
