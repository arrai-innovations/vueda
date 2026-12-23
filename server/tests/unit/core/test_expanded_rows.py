"""
An expand returns a related row's fields only to a user who may list that row.

The rows are the ones that a write may link: the related model's ``list`` check, its registered viewset's rows, and its
row rules for ``list``. A to-one expand of any other row returns the row's primary key. A to-many expand leaves the row
out.
"""

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Q
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.settings import spectacular_settings
from rest_framework import status
from rest_framework.serializers import BaseSerializer
from rest_framework.serializers import CharField
from rest_framework.serializers import ListSerializer
from rest_framework.test import APIRequestFactory

from tests.conftest import TEST_PASSWORD
from tests.conftest import response_body
from tests.store import models
from tests.timesheet.viewsets import TimesheetWithAliasedSupervisorViewSet
from tests.unit.filtering.urlconf import viewset_urlpatterns
from vueda.core.permissions import BaseRowLevelPermissions
from vueda.core.routers import VuedaRouter
from vueda.core.serializers import VuedaPrimaryKeyRelatedField
from vueda.core.serializers import VuedaSerializer
from vueda.core.serializers import VuedaSlugRelatedField
from vueda.core.serializers.expanded_rows import ExpandedRows
from vueda.core.viewsets import VuedaViewSet
from vueda.info import registration


pytestmark = pytest.mark.django_db
User = get_user_model()
CART_LIST_URL = "/routes/tests/store/expanded-carts/"
READ_CARTS = ("store.list_cart", "store.read_cart")
LIST_CUSTOMERS = "store.list_customer"
LIST_ITEMS = "store.list_cartitem"
LIST_USERS = "employee.list_user"


class UserSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = User
        fields = ["id", "email"]


class CustomerSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.Customer
        fields = ["id", "user"]
        expandable_fields = {"user": UserSerializer}


class CartItemSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.CartItem
        fields = ["id", "quantity"]


class LargestFirstListSerializer(ListSerializer):
    """A project's own list serializer, which orders the queryset that it receives."""

    def to_representation(self, data):
        return super().to_representation(data.order_by("-quantity"))


class LargestFirstItemSerializer(CartItemSerializer):
    class Meta(CartItemSerializer.Meta):
        list_serializer_class = LargestFirstListSerializer


class FirstItemsRow(BaseSerializer):
    """A serializer without fields, which only renders."""

    def to_representation(self, instance):
        return instance.quantity


class CartSerializer(VuedaSerializer):
    customer = VuedaPrimaryKeyRelatedField(queryset=models.Customer.objects.all(), links_any_row=True)

    class Meta(VuedaSerializer.Meta):
        model = models.Cart
        fields = ["id", "customer", "cart_items"]
        read_only_fields = ["cart_items"]
        expandable_fields = {
            "customer": CustomerSerializer,
            "cart_items": (CartItemSerializer, {"many": True}),
            "largest_first": (LargestFirstItemSerializer, {"many": True, "source": "cart_items"}),
            "item_rows": (FirstItemsRow, {"many": True, "source": "cart_items"}),
        }


class PlainMetaCartSerializer(VuedaSerializer):
    """Its ``Meta`` inherits nothing, so DRF renders a list of carts with its own ``ListSerializer``."""

    class Meta:
        model = models.Cart
        fields = ["id", "customer"]
        expandable_fields = {"customer": CustomerSerializer}


class CartViewSet(VuedaViewSet):
    queryset = models.Cart.objects.order_by("pk")
    serializer_class = CartSerializer
    permit_list_expands = ["customer", "customer.user", "cart_items", "largest_first", "item_rows"]


class PlainMetaCartViewSet(CartViewSet):
    serializer_class = PlainMetaCartSerializer
    permit_list_expands = ["customer"]


urlpatterns = [
    *viewset_urlpatterns("store", "expanded-carts", CartViewSet),
    *viewset_urlpatterns("store", "plain-meta-carts", PlainMetaCartViewSet),
]


@pytest.fixture(autouse=True)
def cart_urls(settings, monkeypatch):
    """Route the cart viewset. No related model has a registered viewset unless a test registers one."""
    settings.ROOT_URLCONF = __name__
    monkeypatch.setattr(registration, "_registry", {})


@pytest.fixture
def product_option():
    product = models.Product.objects.create(
        distributor=models.Distributor.objects.create(name="Expanded rows", description=""),
        tangible_type=models.TangibleType.objects.first(),
        name="Expanded rows",
        order_between=(1, 10),
    )
    return models.ProductOption.objects.create(product=product, name="Option", sku="expanded", gtin="expanded")


@pytest.fixture
def make_cart(product_option):
    """Return a function that creates a cart with its own customer and two items, of quantity 1 and 2."""

    def make(name):
        user = User.objects.create_user(email=f"{name}@domain.invalid", name=name, password=TEST_PASSWORD)
        cart = models.Cart.objects.create(customer=models.Customer.objects.create(user=user))
        for quantity in (1, 2):
            models.CartItem.objects.create(cart=cart, product_option=product_option, quantity=quantity)
        return cart

    return make


def hide_by_row_rule(monkeypatch, model, *hidden_pks):
    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_queryset(cls, queryset, perm, user, perm_type):
            return ~Q(pk__in=hidden_pks)

    monkeypatch.setattr(model, "RowLevelPermissions", RowLevelPermissions, raising=False)


def get_rows(client, carts, action, expand):
    """Return the expanded row of each cart in ``carts``, from one list request or from a retrieve for each cart."""
    query = {"e": expand} if expand else {}
    if action == "list":
        response = client.get(CART_LIST_URL, query)
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        rows = {row["id"]: row for row in response.data["results"]}
        return [rows[cart.pk] for cart in carts]
    rows = []
    for cart in carts:
        response = client.get(f"{CART_LIST_URL}{cart.pk}/", query)
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        rows.append(response.data)
    return rows


@pytest.mark.parametrize("action", ["list", "retrieve"])
class TestReads:
    def test_to_one_returns_the_key_of_a_row_that_a_row_rule_hides(
        self, client_with_permissions, monkeypatch, make_cart, action
    ):
        shown, hidden = make_cart("shown"), make_cart("hidden")
        hide_by_row_rule(monkeypatch, models.Customer, hidden.customer_id)
        client = client_with_permissions(*READ_CARTS, LIST_CUSTOMERS)

        shown_row, hidden_row = get_rows(client, [shown, hidden], action, "customer")

        assert shown_row["customer"]["user"] == shown.customer.user_id
        assert hidden_row["customer"] == hidden.customer_id

    def test_to_many_leaves_out_a_row_that_a_row_rule_hides(
        self, client_with_permissions, monkeypatch, make_cart, action
    ):
        cart = make_cart("cart")
        hidden, shown = cart.cart_items.order_by("quantity")
        hide_by_row_rule(monkeypatch, models.CartItem, hidden.pk)
        client = client_with_permissions(*READ_CARTS, LIST_ITEMS)

        [row] = get_rows(client, [cart], action, "cart_items")

        assert [item["id"] for item in row["cart_items"]] == [shown.pk]

    def test_a_user_without_the_list_permission_gets_no_related_fields(
        self, client_with_permissions, make_cart, action
    ):
        cart = make_cart("cart")
        client = client_with_permissions(*READ_CARTS)

        [row] = get_rows(client, [cart], action, "customer,customer.user,cart_items")

        assert row["customer"] == cart.customer_id
        assert row["cart_items"] == []

    def test_each_level_of_a_dotted_expand_applies_its_own_models_rule(
        self, client_with_permissions, make_cart, action
    ):
        cart = make_cart("cart")

        [without_users] = get_rows(
            client_with_permissions(*READ_CARTS, LIST_CUSTOMERS), [cart], action, "customer,customer.user"
        )
        [with_users] = get_rows(
            client_with_permissions(*READ_CARTS, LIST_CUSTOMERS, LIST_USERS), [cart], action, "customer,customer.user"
        )

        assert without_users["customer"]["user"] == cart.customer.user_id
        assert with_users["customer"]["user"]["email"] == "cart@domain.invalid"

    def test_a_row_that_the_related_viewset_hides_is_hidden(
        self, client_with_permissions, monkeypatch, make_cart, action
    ):
        shown, hidden = make_cart("shown"), make_cart("hidden")

        class CustomerViewSet(VuedaViewSet):
            queryset = models.Customer.objects.all()
            serializer_class = CustomerSerializer

            def get_queryset(self):
                return super().get_queryset().exclude(pk=hidden.customer_id)

        monkeypatch.setitem(
            registration._registry,
            models.Customer._meta.label_lower,
            {"serializer": CustomerSerializer, "viewset": CustomerViewSet},
        )
        client = client_with_permissions(*READ_CARTS, LIST_CUSTOMERS)

        shown_row, hidden_row = get_rows(client, [shown, hidden], action, "customer")

        assert shown_row["customer"]["id"] == shown.customer_id
        assert hidden_row["customer"] == hidden.customer_id

    def test_a_projects_own_list_serializer_receives_a_queryset_of_the_visible_rows(
        self, client_with_permissions, monkeypatch, make_cart, product_option, action
    ):
        cart = make_cart("cart")
        models.CartItem.objects.create(cart=cart, product_option=product_option, quantity=3)
        hidden = cart.cart_items.get(quantity=2)
        hide_by_row_rule(monkeypatch, models.CartItem, hidden.pk)
        client = client_with_permissions(*READ_CARTS, LIST_ITEMS)

        [row] = get_rows(client, [cart], action, "largest_first")

        assert [item["quantity"] for item in row["largest_first"]] == [3, 1]

    def test_a_serializer_without_fields_renders_the_visible_rows(
        self, client_with_permissions, monkeypatch, make_cart, action
    ):
        cart = make_cart("cart")
        hide_by_row_rule(monkeypatch, models.CartItem, cart.cart_items.get(quantity=1).pk)
        client = client_with_permissions(*READ_CARTS, LIST_ITEMS)

        [row] = get_rows(client, [cart], action, "item_rows")

        assert row["item_rows"] == [2]

    def test_the_plain_fields_keep_every_key(self, client_with_permissions, monkeypatch, make_cart, action):
        cart = make_cart("cart")
        hide_by_row_rule(monkeypatch, models.Customer, cart.customer_id)
        client = client_with_permissions(*READ_CARTS)

        [row] = get_rows(client, [cart], action, "")

        assert row["customer"] == cart.customer_id
        assert set(row["cart_items"]) == set(cart.cart_items.values_list("pk", flat=True))


def test_a_write_response_applies_the_rule(client_with_permissions, monkeypatch, make_cart):
    """``customer`` declares ``links_any_row``, so the write links a customer that the response may not describe."""
    cart, other = make_cart("cart"), make_cart("other")
    hidden, shown = cart.cart_items.order_by("quantity")
    hide_by_row_rule(monkeypatch, models.CartItem, hidden.pk)
    client = client_with_permissions("store.update_cart", LIST_ITEMS)

    response = client.patch(
        f"{CART_LIST_URL}{cart.pk}/?e=customer,cart_items", {"customer": other.customer_id}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert response.data["customer"] == other.customer_id
    assert [item["id"] for item in response.data["cart_items"]] == [shown.pk]


@pytest.mark.parametrize(
    ("url", "expand"),
    [
        (CART_LIST_URL, "customer,customer.user,cart_items"),
        ("/routes/tests/store/plain-meta-carts/", "customer"),
    ],
    ids=["vueda-list-serializer", "drf-list-serializer"],
)
def test_the_query_count_does_not_grow_with_the_row_count(
    user_with_permissions, api_client, monkeypatch, make_cart, url, expand
):
    user = user_with_permissions(*READ_CARTS, LIST_CUSTOMERS, LIST_ITEMS, LIST_USERS)
    # Django caches a user's permissions at the first check, so load them before counting.
    user.get_all_permissions()
    api_client.force_authenticate(user)
    first = make_cart("cart-0")
    hide_by_row_rule(monkeypatch, models.Customer, first.customer_id)

    query = {"e": expand}
    # The first request fills caches that later requests reuse, such as the content types.
    api_client.get(url, query)

    counts = {}
    for row_count in (2, 10):
        for index in range(models.Cart.objects.count(), row_count):
            make_cart(f"cart-{index}")
        with CaptureQueriesContext(connection) as captured:
            response = api_client.get(url, query)
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        expanded = [row["customer"] for row in response.data["results"] if isinstance(row["customer"], dict)]
        assert len(expanded) == row_count - 1
        if "customer.user" in expand:
            assert all(customer["user"]["email"] for customer in expanded)
        counts[row_count] = len(captured)

    assert len(set(counts.values())) == 1, f"query count grows with row count: {counts}"


def test_a_serializer_without_a_request_returns_every_row(make_cart):
    """Code that renders a serializer itself, such as a management command, has no user to check."""
    cart = make_cart("cart")

    data = CartSerializer(cart, context={}, e=["customer", "cart_items"]).data

    assert data["customer"]["id"] == cart.customer_id
    assert len(data["cart_items"]) == cart.cart_items.count()


class PrefixedKeyField(CharField):
    """Writes a primary key as text with a prefix, as a project that encodes its keys does."""

    def to_representation(self, value):
        return f"C-{value}"


@pytest.mark.parametrize(
    ("make_field", "expected"),
    [
        pytest.param(
            lambda rows: VuedaSlugRelatedField(slug_field="user_id", queryset=rows),
            lambda customer: customer.user_id,
            id="slug",
        ),
        pytest.param(
            lambda rows: VuedaSlugRelatedField(slug_field="user_id", queryset=rows, write_only=True),
            lambda customer: customer.pk,
            id="write-only-slug",
        ),
        pytest.param(
            lambda rows: VuedaSlugRelatedField(slug_field="no_code", queryset=rows),
            lambda customer: customer.pk,
            id="empty-slug",
        ),
        pytest.param(
            lambda rows: VuedaPrimaryKeyRelatedField(queryset=rows, pk_field=PrefixedKeyField()),
            lambda customer: f"C-{customer.pk}",
            id="pk-field",
        ),
    ],
)
def test_a_hidden_row_comes_back_as_the_value_that_its_plain_field_shows(
    client_with_permissions, monkeypatch, make_cart, make_field, expected
):
    """A write reads the value back through the plain field. A value that no response shows stays hidden."""
    cart = make_cart("cart")
    monkeypatch.setattr(models.Customer, "no_code", None, raising=False)

    class PlainFieldCartSerializer(CartSerializer):
        customer = make_field(models.Customer.objects.all())

    monkeypatch.setattr(CartViewSet, "serializer_class", PlainFieldCartSerializer)
    client = client_with_permissions(*READ_CARTS)

    [row] = get_rows(client, [cart], "retrieve", "customer")

    assert row["customer"] == expected(cart.customer)


@pytest.mark.parametrize(("permissions", "shown"), [((LIST_ITEMS,), True), ((), False)])
def test_an_unsaved_row_needs_only_the_list_permission(user_with_permissions, permissions, shown):
    """A property can build a default row that no database query finds."""
    request = APIRequestFactory().get("/")
    request.user = user_with_permissions(*permissions)

    assert ExpandedRows(request).allows(models.CartItem(quantity=1)) is shown


class TestQuerysetsThatAcceptNoRowFilter:
    """``ExpandedRows`` also receives what a property or method returns, which a ``source`` may name."""

    @pytest.fixture
    def rule(self, user_with_permissions, monkeypatch, make_cart):
        self.cart = make_cart("cart")
        self.hidden, self.shown = self.cart.cart_items.order_by("quantity")
        hide_by_row_rule(monkeypatch, models.CartItem, self.hidden.pk)
        request = APIRequestFactory().get("/")
        request.user = user_with_permissions(LIST_ITEMS)
        return ExpandedRows(request)

    def test_a_sliced_queryset_loses_its_hidden_rows(self, rule):
        assert rule.visible(self.cart.cart_items.order_by("quantity")[:2]) == [self.shown]

    def test_a_values_queryset_is_narrowed_and_keeps_its_dicts(self, rule):
        assert rule.visible(self.cart.cart_items.values("quantity")) == [{"quantity": self.shown.quantity}]


def test_the_schema_describes_a_to_one_expand_as_the_object_or_its_key(monkeypatch):
    monkeypatch.setattr(spectacular_settings, "PREPROCESSING_HOOKS", [])
    router = VuedaRouter()
    router.register("timesheets", TimesheetWithAliasedSupervisorViewSet)

    schema = SchemaGenerator(patterns=router.urls).get_schema(request=None, public=True)

    [manager] = [
        component["properties"]["manager"]
        for component in schema["components"]["schemas"].values()
        if "manager" in component.get("properties", {})
    ]
    assert [option.get("type", "object") for option in manager["oneOf"]] == ["object", "integer", "string"]
    assert manager["readOnly"] is True
    assert not any("readOnly" in option for option in manager["oneOf"])
