import datetime
from http import HTTPStatus
from typing import ClassVar

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.db import models
from django.db.models.functions import Lower
from django.test.utils import CaptureQueriesContext
from django.test.utils import register_lookup
from rest_framework import serializers
from rest_framework.reverse import reverse

from tests.conftest import BaseTestGroupMixin
from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.store import models as store_models
from tests.store import serializers as store_serializers
from tests.store import viewsets as store_viewsets
from tests.unit.info.expected_results_model_info_choices import EXPECTED_RESULTS
from tests.unit.info.utils import create_test_data
from tests.unit.info.utils import idfn
from vueda import info
from vueda.info import viewsets as info_viewsets


# The choices endpoint checks "read" on the model under test, and also "list" on the related model
# when the field is a relation. These are only those permissions, so each group is the set that its own
# test cases consult rather than a full CRUD set for every store model.
ADMIN_PERMISSIONS = (
    ("employee", "User", "list"),
    ("store", "Cart", "list"),
    ("store", "Cart", "read"),
    ("store", "CartItem", "read"),
    ("store", "Customer", "list"),
    ("store", "Customer", "read"),
    ("store", "CustomerOrder", "list"),
    ("store", "CustomerOrder", "read"),
    ("store", "InventoryRecord", "list"),
    ("store", "InventoryRecord", "read"),
    ("store", "InventoryRecordReason", "list"),
    ("store", "OptionType", "list"),
    ("store", "OrderCompositePK", "list"),
    ("store", "OrderItem", "list"),
    ("store", "OrderItem", "read"),
    ("store", "OrderItemCompositePK", "read"),
    ("store", "OrderState", "list"),
    ("store", "Product", "list"),
    ("store", "Product", "read"),
    ("store", "ProductCompositePK", "list"),
    ("store", "ProductOption", "list"),
    ("store", "ProductOption", "read"),
    ("store", "SpecialCare", "list"),
    ("store", "TangibleType", "list"),
)

# The customer can "read" the models it owns but cannot "list" the models behind several of their
# relations, which is what makes the forbidden cases in the customer test forbidden. The absent
# permissions are as much a part of this set as the present ones.
CUSTOMER_PERMISSIONS = (
    ("store", "Cart", "read"),
    ("store", "CartItem", "read"),
    ("store", "Customer", "read"),
    ("store", "CustomerOrder", "read"),
    ("store", "OptionType", "list"),
    ("store", "OrderItem", "read"),
    ("store", "OrderState", "list"),
    ("store", "Product", "list"),
    ("store", "Product", "read"),
    ("store", "ProductOption", "list"),
    ("store", "ProductOption", "read"),
    ("store", "SpecialCare", "list"),
    ("store", "TangibleType", "list"),
)

# Every registration these tests need, as (serializer, viewset) pairs.
# A viewset of None means the model is registered with its serializer only.
REGISTRATIONS = (
    (store_serializers.CartSerializer, store_viewsets.CartViewSet),
    (store_serializers.CartItemSerializer, store_viewsets.CartItemViewSet),
    (store_serializers.CustomerSerializer, store_viewsets.CustomerViewSet),
    (store_serializers.CustomerOrderSerializer, store_viewsets.CustomerOrderViewSet),
    (store_serializers.DistributorSerializer, store_viewsets.DistributorViewSet),
    (store_serializers.InventoryRecordSerializer, store_viewsets.InventoryRecordViewSet),
    (store_serializers.OrderItemSerializer, None),
    (store_serializers.OrderItemCompositePKSerializer, store_viewsets.OrderItemCompositePKViewSet),
    (store_serializers.ProductSerializer, store_viewsets.ProductViewSet),
    (store_serializers.ProductOptionSerializer, store_viewsets.ProductOptionViewSet),
)

# The same registrations, keyed the way the parametrized cases and the choices route name a model.
REGISTRATIONS_BY_MODEL = {
    (serializer.Meta.model._meta.app_label, serializer.Meta.model._meta.model_name): (serializer, viewset)
    for serializer, viewset in REGISTRATIONS
}


def register_model(app_label, model_name):
    """
    Register the model under test and nothing else.

    The choices response is built from the canonical serializer of the model named in the URL, so
    the models behind its relations don't need registering; the related model is reached through the
    serializer field's own queryset, and the permission on it is a plain Django permission check.
    Registering the rest is work every parametrized case would pay for and no case would use.
    """
    info.registration.get_empty_registry()

    serializer, viewset = REGISTRATIONS_BY_MODEL[(app_label, model_name)]
    if viewset is None:
        info.register_serializer(serializer)
    else:
        info.register(serializer, viewset)


class AdminTestData(BaseTestUserMixin, BaseTestGroupMixin):
    """The admin group only, so admin tests don't create the customer group as well."""

    groups_to_create: ClassVar[dict] = {"Admin": ADMIN_PERMISSIONS}

    # All three users exist in every data class: the two customers own the objects create_test_data()
    # builds, and all three are expected choices for store.customer.user. Only the user a test
    # authenticates as needs a group.
    users_to_create: ClassVar[dict] = {
        "test_admin@domain.invalid": {
            "name": "Test Admin",
            "password": "testpass",
            "groups": ["Admin"],
        },
        "test_customer_1@domain.invalid": {
            "name": "Test Customer 1",
            "password": "testpass",
        },
        "test_customer_2@domain.invalid": {
            "name": "Test Customer 2",
            "password": "testpass",
        },
    }

    def __init__(self):
        create_test_data(self)


class CustomerTestData(BaseTestUserMixin, BaseTestGroupMixin):
    """The customer group only, so customer tests don't create the admin group as well."""

    groups_to_create: ClassVar[dict] = {"Customer": CUSTOMER_PERMISSIONS}

    users_to_create: ClassVar[dict] = {
        "test_admin@domain.invalid": {
            "name": "Test Admin",
            "password": "testpass",
        },
        "test_customer_1@domain.invalid": {
            "name": "Test Customer 1",
            "password": "testpass",
            "groups": ["Customer"],
        },
        "test_customer_2@domain.invalid": {
            "name": "Test Customer 2",
            "password": "testpass",
        },
    }

    def __init__(self):
        create_test_data(self)


class InvalidFieldTestData(BaseTestUserMixin, BaseTestGroupMixin):
    """
    One user who holds ``read`` on the models that the tests address, and none of the store objects.

    The endpoint resolves the field after it checks ``read`` on the model, and it raises the
    invalid-field response without reading a row, so the test data is not needed to reach it.
    """

    groups_to_create: ClassVar[dict] = {
        "Reader": (("store", "Product", "read"), ("store", "Distributor", "read")),
    }

    users_to_create: ClassVar[dict] = {
        "test_admin@domain.invalid": {
            "name": "Test Admin",
            "password": "testpass",
            "groups": ["Reader"],
        },
    }


class BaseModelInfoChoices:
    """
    Shared setup for the model info choices tests. ``test_data_class`` names the group and users the
    subclass needs, so each test creates one group instead of all of them.
    """

    test_data_class: ClassVar[type]
    user_email: ClassVar[str]

    @pytest.fixture(autouse=True)
    def registry(self):
        """Leave an empty registry behind, whichever module runs next."""
        yield
        info.registration.get_empty_registry()

    @pytest.fixture
    def test_data(self):
        return self.test_data_class()

    @pytest.fixture
    def authenticated_client(self, api_client, test_data):
        api_client.force_authenticate(user=test_data.users[self.user_email])
        return api_client


@pytest.mark.django_db
class TestModelInfoChoicesCustomer(BaseModelInfoChoices):
    test_data_class = CustomerTestData
    user_email = "test_customer_1@domain.invalid"

    def test_choices_reads_permission_names_mapping_at_call_time(self, settings, api_client):
        # ModelInfoChoicesViewSet.get_queryset previously closed over PERMISSION_NAMES_MAPPING at
        # import (vueda/info/viewsets.py), so overriding "read" left choices_permissions pinned to
        # "read_product" regardless of what the override requested. "tangible_type" is a relation
        # field, so it also requires "list_tangibletype" on the related model. This test overrides
        # "read" only, so both users need that list permission unconditionally.
        product_content_type = ContentType.objects.get_for_model(store_models.Product)
        tangible_type_content_type = ContentType.objects.get_for_model(store_models.TangibleType)
        list_tangible_type_permission = Permission.objects.get(
            content_type=tangible_type_content_type, codename="list_tangibletype"
        )
        stale_permission, _ = Permission.objects.get_or_create(
            content_type=product_content_type, codename="read_product", defaults={"name": "Can read product"}
        )
        mutated_permission, _ = Permission.objects.get_or_create(
            content_type=product_content_type,
            codename="mutated_read_product",
            defaults={"name": "Can mutated read product"},
        )
        stale_reader = get_user_model().objects.create_user(
            email="choices-stale-reader@domain.invalid", name="Choices Stale Reader", password="password"
        )
        stale_reader.user_permissions.add(stale_permission, list_tangible_type_permission)
        mutated_reader = get_user_model().objects.create_user(
            email="choices-mutated-reader@domain.invalid", name="Choices Mutated Reader", password="password"
        )
        mutated_reader.user_permissions.add(mutated_permission, list_tangible_type_permission)

        register_model("store", "product")
        choices_url = reverse("info.model_info_choices-list", args=("store", "product", "tangible_type"))

        # Hit the endpoint once outside the override so any lazily-imported module involved is
        # already loaded under the default setting, like a real app import at process startup.
        api_client.force_authenticate(stale_reader)
        baseline_response = api_client.get(choices_url, format="json")
        assert baseline_response.status_code == HTTPStatus.OK, response_body(baseline_response)

        settings.PERMISSION_NAMES_MAPPING = {"read": "mutated_read"}

        api_client.force_authenticate(stale_reader)
        stale_permission_response = api_client.get(choices_url, format="json")

        api_client.force_authenticate(mutated_reader)
        mutated_permission_response = api_client.get(choices_url, format="json")

        # stale_reader holds the stale "read_product" permission, which no longer satisfies the
        # check once the override maps "read" to "mutated_read".
        assert stale_permission_response.status_code == HTTPStatus.FORBIDDEN, response_body(stale_permission_response)
        assert mutated_permission_response.status_code == HTTPStatus.OK, response_body(mutated_permission_response)

    def test_related_choices_map_the_list_permission_name(self, settings, api_client):
        # A relation field's choices also require list permission on the related model. That name
        # goes through PERMISSION_NAMES_MAPPING, as the filter-choices endpoint's does.
        product_content_type = ContentType.objects.get_for_model(store_models.Product)
        tangible_type_content_type = ContentType.objects.get_for_model(store_models.TangibleType)
        read_product_permission, _ = Permission.objects.get_or_create(
            content_type=product_content_type, codename="read_product", defaults={"name": "Can read product"}
        )
        default_list_permission = Permission.objects.get(
            content_type=tangible_type_content_type, codename="list_tangibletype"
        )
        mapped_list_permission, _ = Permission.objects.get_or_create(
            content_type=tangible_type_content_type,
            codename="mutated_list_tangibletype",
            defaults={"name": "Can mutated list tangible type"},
        )
        default_lister = get_user_model().objects.create_user(
            email="choices-default-lister@domain.invalid", name="Choices Default Lister", password="password"
        )
        default_lister.user_permissions.add(read_product_permission, default_list_permission)
        mapped_lister = get_user_model().objects.create_user(
            email="choices-mapped-lister@domain.invalid", name="Choices Mapped Lister", password="password"
        )
        mapped_lister.user_permissions.add(read_product_permission, mapped_list_permission)

        register_model("store", "product")
        choices_url = reverse("info.model_info_choices-list", args=("store", "product", "tangible_type"))
        settings.PERMISSION_NAMES_MAPPING = {"list": "mutated_list"}

        api_client.force_authenticate(default_lister)
        default_response = api_client.get(choices_url, format="json")
        api_client.force_authenticate(mapped_lister)
        mapped_response = api_client.get(choices_url, format="json")

        assert default_response.status_code == HTTPStatus.FORBIDDEN, response_body(default_response)
        assert mapped_response.status_code == HTTPStatus.OK, response_body(mapped_response)

    @pytest.mark.parametrize(
        "app_label, model_name, field_name, expected_choices",
        EXPECTED_RESULTS,  # pytest likes to dump the whole def, so we move the parameterize details elsewhere
        ids=idfn,
    )
    def test_info_choices_list_customer(
        self,
        authenticated_client,
        assert_matches_documented_response,
        app_label,
        model_name,
        field_name,
        expected_choices,
    ):
        register_model(app_label, model_name)

        response = authenticated_client.get(
            reverse(
                "info.model_info_choices-list",
                args=(
                    app_label,
                    model_name,
                    field_name,
                ),
            ),
            format="json",
        )

        # Forbidden where the customer can't read the model holding the field (inventory records and
        # composite key order items), or can't list the model the field points at (users, customers,
        # customer orders and carts).
        match (app_label, model_name, field_name):
            case (
                ("store", "customer", "user")
                | ("store", "cart", "customer")
                | ("store", "customerorder", "customer")
                | ("store", "orderitem", "customer_order")
                | ("store", "inventoryrecord", "product_option")
                | ("store", "inventoryrecord", "reason")
                | ("store", "inventoryrecord", "added_inventory_record")
                | ("store", "inventoryrecord", "order_item")
                | ("store", "cartitem", "cart")
                | ("store", "orderitemcompositepk", "order")
                | ("store", "orderitemcompositepk", "product")
            ):
                assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

            case _:
                assert response.status_code == HTTPStatus.OK, (
                    f"{(app_label, model_name, field_name)}",
                    response_body(response),
                )
                assert frozenset(result["label"] for result in response.data["results"]) == frozenset(expected_choices)
        assert_matches_documented_response(
            response, "/vueda.info/model_info_choices/{app_label}/{model}/{field}/", "get"
        )

    def test_denied_choices_request_does_not_read_the_addressed_models(self, authenticated_client, monkeypatch):
        """
        A denied request used to build and evaluate the whole choices queryset before anything
        checked whether the user could see it. The customer may read a cart but may not list
        customers, so the response is 403 and neither table is read.
        """
        register_model("store", "cart")

        handled = []
        original_get_queryset = info_viewsets.ModelInfoChoicesViewSet.get_queryset

        def recording_get_queryset(self):
            handled.append(self.choices_field)
            return original_get_queryset(self)

        monkeypatch.setattr(info_viewsets.ModelInfoChoicesViewSet, "get_queryset", recording_get_queryset)

        with CaptureQueriesContext(connection) as captured:
            response = authenticated_client.get(
                reverse("info.model_info_choices-list", args=("store", "cart", "customer")), format="json"
            )

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
        assert handled == [], "the handler ran for a request the user is not allowed to make"

        read_tables = [
            query["sql"]
            for query in captured.captured_queries
            if "store_customer" in query["sql"] or "store_cart" in query["sql"]
        ]
        assert read_tables == [], read_tables


@pytest.mark.django_db
class TestModelInfoChoicesAdmin(BaseModelInfoChoices):
    test_data_class = AdminTestData
    user_email = "test_admin@domain.invalid"

    @pytest.mark.parametrize(
        "app_label, model_name, field_name, expected_choices",
        EXPECTED_RESULTS,  # pytest likes to dump the whole def, so we move the parameterize details elsewhere
        ids=idfn,
    )
    def test_info_choices_list_admin(
        self,
        authenticated_client,
        app_label,
        model_name,
        field_name,
        expected_choices,
    ):
        register_model(app_label, model_name)

        response = authenticated_client.get(
            reverse(
                "info.model_info_choices-list",
                args=(
                    app_label,
                    model_name,
                    field_name,
                ),
            ),
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, (
            f"{(app_label, model_name, field_name)}",
            response_body(response),
        )

        match (app_label, model_name, field_name):
            case ("store", "inventoryrecord", "added_inventory_record"):
                # Remove the date from the label.  The date has 2
                # dashes and the 3rd is the separator after the date.
                assert frozenset(
                    "-".join(result["label"].split("-")[3:]).strip() for result in response.data["results"]
                ) == frozenset(expected_choices)

            case _:
                assert frozenset(result["label"] for result in response.data["results"]) == frozenset(expected_choices)

    def test_successful_choices_response_runs_one_dispatch(
        self, authenticated_client, django_assert_num_queries, monkeypatch
    ):
        """
        The viewset used to answer a choices request by running the whole request twice. The first
        run populated choices_permissions as a side effect of get_queryset, so only the second run
        could deny. Resolution now happens before the handler, and one request is one dispatch.

        The query count is exact so that a reintroduced second dispatch fails here. Send one
        request before measuring: the first request for a user fills that user's permission cache.
        """
        register_model("store", "product")

        url = reverse("info.model_info_choices-list", args=("store", "product", "tangible_type"))
        warm_up_response = authenticated_client.get(url, format="json")
        assert warm_up_response.status_code == HTTPStatus.OK, response_body(warm_up_response)

        dispatched = []
        original_initial = info_viewsets.ModelInfoChoicesBaseViewSet.initial

        def counting_initial(self, request, *args, **kwargs):
            dispatched.append(request)
            return original_initial(self, request, *args, **kwargs)

        monkeypatch.setattr(info_viewsets.ModelInfoChoicesBaseViewSet, "initial", counting_initial)

        with django_assert_num_queries(9):
            response = authenticated_client.get(url, format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert len(dispatched) == 1


@pytest.mark.django_db
class TestModelInfoChoicesInvalidField(BaseModelInfoChoices):
    """The invalid-field responses to a user with ``read`` on the model, which come before any row is read."""

    test_data_class = InvalidFieldTestData
    user_email = "test_admin@domain.invalid"

    def test_info_choices_list_non_choice_field_on_model_with_choice_fields(self, authenticated_client):
        register_model("store", "product")

        response = authenticated_client.get(
            reverse(
                "info.model_info_choices-list",
                args=(
                    "store",
                    "product",
                    "name",
                ),
            ),
            format="json",
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        assert (
            response.data["detail"]
            == "Invalid field 'name'. Valid fields with choices are distributor, special_care, tangible_type."
        )

    def test_info_choices_list_non_choice_field_on_model_with_no_choice_fields(self, authenticated_client):
        register_model("store", "distributor")

        response = authenticated_client.get(
            reverse(
                "info.model_info_choices-list",
                args=(
                    "store",
                    "distributor",
                    "name",
                ),
            ),
            format="json",
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        assert response.data["detail"] == "Invalid field 'name'. No choice fields found on store.Distributor."

    def test_info_choices_list_invalid_field_on_model_with_choice_fields(self, authenticated_client):
        register_model("store", "product")

        response = authenticated_client.get(
            reverse(
                "info.model_info_choices-list",
                args=(
                    "store",
                    "product",
                    "named",
                ),
            ),
            format="json",
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        assert (
            response.data["detail"]
            == "Invalid field 'named'. Valid fields with choices are distributor, special_care, tangible_type."
        )

    def test_info_choices_list_invalid_field_on_model_with_no_choice_fields(self, authenticated_client):
        register_model("store", "distributor")

        response = authenticated_client.get(
            reverse(
                "info.model_info_choices-list",
                args=(
                    "store",
                    "distributor",
                    "named",
                ),
            ),
            format="json",
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        assert response.data["detail"] == "Invalid field 'named'. No choice fields found on store.Distributor."


# The choices of a relation need read on the model that the URL names and list on the related model. The tests
# below list the Cart choices of a CartItem field or a Customer field.
CART_ITEM_CART_CHOICES_PERMISSIONS = ("store.read_cartitem", "store.list_cart")
CUSTOMER_CARTS_CHOICES_PERMISSIONS = ("store.read_customer", "store.list_cart")


def _make_carts(row_count):
    """`row_count` Carts, each with its own Customer and User, keyed by (str) pk -> owner email --
    the shape Cart.get_formatted_name() (self.customer.user.email) renders and a choices response's
    "value"/"label" pair uses.

    A field's choices come from its own queryset in full (see the three tests below), not from any
    particular addressed row, so nothing here needs a CartItem or a Customer "under test" -- only the
    Cart rows themselves.
    """
    carts = {}
    for i in range(row_count):
        user = get_user_model().objects.create(
            email=f"cart-owner-{row_count}-{i}@domain.invalid", name=f"Cart Owner {i}", is_active=True
        )
        customer = store_models.Customer.objects.create(user=user)
        cart = store_models.Cart.objects.create(customer=customer)
        carts[str(cart.pk)] = user.email
    return carts


@pytest.mark.django_db
def test_field_choices_query_count_does_not_grow_with_row_count_for_the_plain_queryset_branch(client_with_permissions):
    """ModelInfoChoicesViewSet.get_queryset's own annotate_formatted_name call, on the plain
    (non-`slug_field`) `hasattr(field, "queryset")` branch.

    CartItemCartBaseManagerSerializer's `cart` field builds its queryset from `Cart._base_manager`
    rather than `Cart.objects` (`FormattedNameManager`), so FormattedNameManager never gets a chance
    to apply `formatted_name_select_related` first the way it would through `Cart.objects.all()` --
    a flat query count here can only be this resolver's own doing.
    """
    info.registration.get_empty_registry()
    try:
        info.register(
            store_serializers.CartItemCartBaseManagerSerializer, store_viewsets.CartItemCartBaseManagerViewSet
        )

        api_client = client_with_permissions(*CART_ITEM_CART_CHOICES_PERMISSIONS)

        url = reverse("info.model_info_choices-list", args=("store", "cartitem", "cart"))

        # The first request loads the user's permissions, and the user object keeps them for later requests. A
        # request before the counted ones keeps those queries out of the counts.
        warm_up_response = api_client.get(url, format="json")
        assert warm_up_response.status_code == HTTPStatus.OK, response_body(warm_up_response)

        counts = {}
        for row_count in (2, 10):
            store_models.Cart.objects.all().delete()
            store_models.Customer.objects.all().delete()
            expected = _make_carts(row_count)

            with CaptureQueriesContext(connection) as captured:
                response = api_client.get(url, format="json")

            assert response.status_code == HTTPStatus.OK, response_body(response)
            actual = {result["value"]: result["label"] for result in response.data["results"]}
            assert actual == expected
            counts[row_count] = len(captured)

        assert len(set(counts.values())) == 1, f"field choices query count grows with row count: {counts}"
    finally:
        info.registration.get_empty_registry()


@pytest.mark.django_db
def test_field_choices_query_count_does_not_grow_with_row_count_for_the_slug_field_branch(client_with_permissions):
    """ModelInfoChoicesViewSet.get_queryset's own annotate_formatted_name call, on the `slug_field`
    (`SlugRelatedField`) branch -- also covers the fix to that branch's "value", which previously read
    the literal attribute `instance.key_field` instead of `getattr(instance, key_field)` and so raised
    AttributeError the moment anything exercised it (nothing did, until now).

    CartItemCartSlugBaseManagerSerializer's `cart` field builds its queryset from `Cart._base_manager`
    for the same isolation reason as the plain-queryset-branch test above.
    """
    info.registration.get_empty_registry()
    try:
        info.register(
            store_serializers.CartItemCartSlugBaseManagerSerializer, store_viewsets.CartItemCartSlugBaseManagerViewSet
        )

        api_client = client_with_permissions(*CART_ITEM_CART_CHOICES_PERMISSIONS)

        url = reverse("info.model_info_choices-list", args=("store", "cartitem", "cart"))

        # The first request loads the user's permissions, and the user object keeps them for later requests. A
        # request before the counted ones keeps those queries out of the counts.
        warm_up_response = api_client.get(url, format="json")
        assert warm_up_response.status_code == HTTPStatus.OK, response_body(warm_up_response)

        counts = {}
        for row_count in (2, 10):
            store_models.Cart.objects.all().delete()
            store_models.Customer.objects.all().delete()
            expected = _make_carts(row_count)

            with CaptureQueriesContext(connection) as captured:
                response = api_client.get(url, format="json")

            assert response.status_code == HTTPStatus.OK, response_body(response)
            actual = {result["value"]: result["label"] for result in response.data["results"]}
            assert actual == expected
            counts[row_count] = len(captured)

        assert len(set(counts.values())) == 1, f"field choices query count grows with row count: {counts}"
    finally:
        info.registration.get_empty_registry()


@pytest.mark.django_db
def test_field_choices_query_count_does_not_grow_with_row_count_for_the_child_relation_branch(client_with_permissions):
    """ModelInfoChoicesViewSet.get_queryset's own annotate_formatted_name call, on the
    `hasattr(field, "child_relation")` (`ManyRelatedField`) branch.

    CustomerCartsBaseManagerSerializer's `carts` field (source="cart_set") builds its queryset from
    `Cart._base_manager` for the same isolation reason as the other two tests above.
    """
    info.registration.get_empty_registry()
    try:
        info.register(
            store_serializers.CustomerCartsBaseManagerSerializer, store_viewsets.CustomerCartsBaseManagerViewSet
        )

        api_client = client_with_permissions(*CUSTOMER_CARTS_CHOICES_PERMISSIONS)

        url = reverse("info.model_info_choices-list", args=("store", "customer", "carts"))

        # The first request loads the user's permissions, and the user object keeps them for later requests. A
        # request before the counted ones keeps those queries out of the counts.
        warm_up_response = api_client.get(url, format="json")
        assert warm_up_response.status_code == HTTPStatus.OK, response_body(warm_up_response)

        counts = {}
        for row_count in (2, 10):
            store_models.Cart.objects.all().delete()
            store_models.Customer.objects.all().delete()
            expected = _make_carts(row_count)

            with CaptureQueriesContext(connection) as captured:
                response = api_client.get(url, format="json")

            assert response.status_code == HTTPStatus.OK, response_body(response)
            actual = {result["value"]: result["label"] for result in response.data["results"]}
            assert actual == expected
            counts[row_count] = len(captured)

        assert len(set(counts.values())) == 1, f"field choices query count grows with row count: {counts}"
    finally:
        info.registration.get_empty_registry()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("serializer_class", "viewset_class", "url_args", "permissions"),
    [
        pytest.param(
            store_serializers.CartItemCartBaseManagerSerializer,
            store_viewsets.CartItemCartBaseManagerViewSet,
            ("store", "cartitem", "cart"),
            CART_ITEM_CART_CHOICES_PERMISSIONS,
            id="plain_queryset_branch",
        ),
        pytest.param(
            store_serializers.CartItemCartSlugBaseManagerSerializer,
            store_viewsets.CartItemCartSlugBaseManagerViewSet,
            ("store", "cartitem", "cart"),
            CART_ITEM_CART_CHOICES_PERMISSIONS,
            id="slug_field_branch",
        ),
        pytest.param(
            store_serializers.CustomerCartsBaseManagerSerializer,
            store_viewsets.CustomerCartsBaseManagerViewSet,
            ("store", "customer", "carts"),
            CUSTOMER_CARTS_CHOICES_PERMISSIONS,
            id="child_relation_branch",
        ),
    ],
)
def test_field_choices_from_get_formatted_name_follow_queryset_order(
    client_with_permissions, serializer_class, viewset_class, url_args, permissions
):
    """Choices whose labels come from ``get_formatted_name()`` follow the model's ``Meta.ordering``,
    which sorts carts by ``expected_delivery_time``. The delivery durations put the carts in an order
    that differs from both their label order and their primary key order."""
    info.registration.get_empty_registry()
    try:
        info.register(serializer_class, viewset_class)

        api_client = client_with_permissions(*permissions)

        for letter, delivery_days in (("c", 2), ("b", 3), ("a", 1)):
            user = get_user_model().objects.create(
                email=f"{letter}-cart-owner@domain.invalid", name=f"Cart Owner {letter}", is_active=True
            )
            store_models.Cart.objects.create(
                customer=store_models.Customer.objects.create(user=user),
                expected_delivery_time=datetime.timedelta(days=delivery_days),
            )

        response = api_client.get(reverse("info.model_info_choices-list", args=url_args), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [result["label"] for result in response.data["results"]] == [
            "a-cart-owner@domain.invalid",
            "c-cart-owner@domain.invalid",
            "b-cart-owner@domain.invalid",
        ]
    finally:
        info.registration.get_empty_registry()


class _DistributorSerializerOnlyChoicesSerializer(store_serializers.DistributorSerializer):
    """Declares a choice field and a related field that map to no model field or relation."""

    priority = serializers.ChoiceField(choices=[("low", "Low"), ("high", "High")], write_only=True, required=False)
    related_product = serializers.PrimaryKeyRelatedField(
        queryset=store_models.Product.objects.all(), write_only=True, required=False
    )

    class Meta(store_serializers.DistributorSerializer.Meta):
        fields = [*store_serializers.DistributorSerializer.Meta.fields, "priority", "related_product"]


@pytest.mark.django_db
class TestSerializerOnlyFieldChoicesPermissions:
    """A field with no model field or relation behind it still needs ``read`` on the serializer's
    model, and a related one also needs ``list`` on its queryset's model."""

    @pytest.fixture(autouse=True)
    def registration(self):
        info.registration.get_empty_registry()
        info.register(_DistributorSerializerOnlyChoicesSerializer, store_viewsets.DistributorViewSet)
        yield
        info.registration.get_empty_registry()

    @staticmethod
    def user_with(*codenames):
        user = get_user_model().objects.create_user(
            email=f"choices-{'-'.join(codenames) or 'none'}@domain.invalid", name="Choices User", password="testpass"
        )
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="store", codename__in=codenames))
        return get_user_model().objects.get(pk=user.pk)

    @staticmethod
    def get(api_client, field):
        return api_client.get(reverse("info.model_info_choices-list", args=("store", "distributor", field)))

    @pytest.mark.parametrize("field", ["priority", "related_product"])
    def test_anonymous_is_refused(self, api_client, field):
        response = self.get(api_client, field)

        assert response.status_code in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}, response_body(response)

    @pytest.mark.parametrize("field", ["priority", "related_product"])
    def test_without_read_on_the_model_is_refused(self, api_client, field):
        api_client.force_authenticate(user=self.user_with("list_product"))

        response = self.get(api_client, field)

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

    def test_static_choices_need_only_read(self, api_client):
        api_client.force_authenticate(user=self.user_with("read_distributor"))

        response = self.get(api_client, "priority")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert {result["value"] for result in response.data["results"]} == {"low", "high"}

    def test_related_choices_also_need_list_on_the_related_model(self, api_client):
        api_client.force_authenticate(user=self.user_with("read_distributor"))

        response = self.get(api_client, "related_product")

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

    def test_related_choices_with_read_and_list(self, api_client):
        store_models.Product.objects.create(
            name="Choices Product",
            distributor=store_models.Distributor.objects.create(name="Choices Distributor"),
            order_between=[1, 2],
            tangible_type=store_models.TangibleType.objects.create(name="Choices Type"),
        )
        api_client.force_authenticate(user=self.user_with("read_distributor", "list_product"))

        response = self.get(api_client, "related_product")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert "Choices Product" in {result["label"] for result in response.data["results"]}


class _DistributorValueFilterSerializer(store_serializers.DistributorSerializer):
    """Declares one serializer-only field for each way that the choices endpoint keys an option."""

    priority = serializers.ChoiceField(choices=[("low", "Low"), ("high", "High")], write_only=True, required=False)
    special_care_code = serializers.SlugRelatedField(
        slug_field="code", queryset=store_models.SpecialCare.objects.all(), write_only=True, required=False
    )
    special_care_codes = serializers.SlugRelatedField(
        slug_field="code",
        queryset=store_models.SpecialCare.objects.all(),
        many=True,
        write_only=True,
        required=False,
    )
    special_care_pk = serializers.PrimaryKeyRelatedField(
        queryset=store_models.SpecialCare.objects.all(), write_only=True, required=False
    )
    cart_pks = serializers.PrimaryKeyRelatedField(
        queryset=store_models.Cart.objects.all(), many=True, write_only=True, required=False
    )
    cart_owner_email = serializers.SlugRelatedField(
        slug_field="customer__user__email", queryset=store_models.Cart.objects.all(), write_only=True, required=False
    )
    option_type_code = serializers.SlugRelatedField(
        slug_field="option_type__code",
        queryset=store_models.ProductOption.objects.all(),
        write_only=True,
        required=False,
    )
    special_care_code_lower = serializers.SlugRelatedField(
        slug_field="code__lower", queryset=store_models.SpecialCare.objects.all(), write_only=True, required=False
    )
    cart_modified_year = serializers.SlugRelatedField(
        slug_field="last_modified__year", queryset=store_models.Cart.objects.all(), write_only=True, required=False
    )
    # The test that uses this field patches a `cart_number` property onto Cart.
    cart_number = serializers.SlugRelatedField(
        slug_field="cart_number", queryset=store_models.Cart.objects.all(), write_only=True, required=False
    )
    # The test that uses this field patches a `customer_number` property onto Customer.
    cart_customer_number = serializers.SlugRelatedField(
        slug_field="customer__customer_number",
        queryset=store_models.Cart.objects.all(),
        write_only=True,
        required=False,
    )

    class Meta(store_serializers.DistributorSerializer.Meta):
        fields = [
            *store_serializers.DistributorSerializer.Meta.fields,
            "priority",
            "special_care_code",
            "special_care_codes",
            "special_care_pk",
            "cart_pks",
            "cart_owner_email",
            "option_type_code",
            "special_care_code_lower",
            "cart_modified_year",
            "cart_number",
            "cart_customer_number",
        ]


@pytest.mark.django_db
class TestModelInfoChoicesValueFilter:
    """The ``value`` query parameter keeps only the options whose value matches, keyed the same way
    as the unfiltered list."""

    @pytest.fixture(autouse=True)
    def registration(self):
        info.registration.get_empty_registry()
        info.register(_DistributorValueFilterSerializer, store_viewsets.DistributorViewSet)
        yield
        info.registration.get_empty_registry()

    # Each field needs read on Distributor, the serializer's model. A related field also needs list on the model of
    # its queryset. The static choices client grants read only, and each other client also grants list on one
    # related model.
    @pytest.fixture
    def static_choices_client(self, client_with_permissions):
        return client_with_permissions("store.read_distributor")

    @pytest.fixture
    def special_care_client(self, client_with_permissions):
        return client_with_permissions("store.read_distributor", "store.list_specialcare")

    @pytest.fixture
    def cart_client(self, client_with_permissions):
        return client_with_permissions("store.read_distributor", "store.list_cart")

    @pytest.fixture
    def product_option_client(self, client_with_permissions):
        return client_with_permissions("store.read_distributor", "store.list_productoption")

    @pytest.fixture
    def special_cares(self):
        return {
            code: store_models.SpecialCare.objects.create(code=code, field_that_contains_the_name=name)
            for code, name in (("CT", "Connecticut"), ("ON", "Ontario"), ("BC", "British Columbia"))
        }

    @pytest.fixture
    def carts(self):
        carts = {}
        for letter in ("a", "b", "c"):
            user = get_user_model().objects.create(
                email=f"{letter}-value-filter@domain.invalid", name=f"Cart Owner {letter}", is_active=True
            )
            carts[letter] = store_models.Cart.objects.create(customer=store_models.Customer.objects.create(user=user))
        return carts

    def test_static_choices_keep_the_matching_entries(self, static_choices_client):
        response = static_choices_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "priority")) + "?value=high"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "High", "value": "high"}]

    def test_repeated_values_return_every_match_sorted_by_label(self, special_care_client, special_cares):
        response = special_care_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_code"))
            + "?value=ON&value=CT"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [
            {"label": "Connecticut", "value": "CT"},
            {"label": "Ontario", "value": "ON"},
        ]

    def test_a_many_related_slug_field_is_keyed_by_its_slug(self, special_care_client, special_cares):
        response = special_care_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_codes")) + "?value=BC"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "British Columbia", "value": "BC"}]

    def test_a_primary_key_relation_is_filtered_by_primary_key(self, special_care_client, special_cares):
        pk = special_cares["ON"].pk

        response = special_care_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_pk")) + f"?value={pk}"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "Ontario", "value": str(pk)}]

    def test_a_value_that_the_key_cannot_hold_matches_nothing(self, special_care_client, special_cares):
        response = special_care_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_pk")) + "?value=abc"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    def test_a_value_outside_the_integer_range_matches_nothing(self, special_care_client, special_cares):
        response = special_care_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_pk"))
            + "?value=99999999999999999999999"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    def test_a_value_with_a_nul_character_matches_nothing(self, special_care_client, special_cares):
        response = special_care_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_code")) + "?value=C%00T"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    def test_a_value_with_no_match_returns_an_empty_list(self, special_care_client, special_cares):
        response = special_care_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_code")) + "?value=XX"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    def test_get_formatted_name_runs_only_for_the_matching_rows(self, cart_client, carts, monkeypatch):
        labelled = []
        get_formatted_name = store_models.Cart.get_formatted_name

        def recording_get_formatted_name(cart):
            labelled.append(cart.pk)
            return get_formatted_name(cart)

        monkeypatch.setattr(store_models.Cart, "get_formatted_name", recording_get_formatted_name)

        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_pks"))
            + f"?value={carts['b'].pk}"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "b-value-filter@domain.invalid", "value": str(carts["b"].pk)}]
        assert labelled == [carts["b"].pk]

    def test_a_stored_key_that_the_field_validators_reject_still_matches(self, cart_client):
        # objects.create skips validation, as rows saved before a validator existed did.
        user = get_user_model().objects.create(email="legacy-address", name="Legacy Owner", is_active=True)
        store_models.Cart.objects.create(customer=store_models.Customer.objects.create(user=user))

        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_owner_email"))
            + "?value=legacy-address"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "legacy-address", "value": "legacy-address"}]

    def test_a_null_relation_in_the_key_path_gives_a_null_value(self, product_option_client, monkeypatch):
        # ProductOption labels through get_formatted_name here, so its key is read row by row.
        monkeypatch.setattr(store_models.ProductOption, "get_formatted_name", lambda option: option.name, raising=False)
        product = store_models.Product.objects.create(
            name="Value Filter Product",
            distributor=store_models.Distributor.objects.create(name="Value Filter Distributor"),
            order_between=[1, 2],
            tangible_type=store_models.TangibleType.objects.create(name="Value Filter Type"),
        )
        store_models.ProductOption.objects.create(product=product, name="No Type", sku="NT", gtin="value-filter-nt")

        response = product_option_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "option_type_code"))
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "No Type", "value": None}]

    def test_a_slug_field_that_names_a_property_lists_its_options(self, cart_client, carts, monkeypatch):
        monkeypatch.setattr(store_models.Cart, "cart_number", property(lambda cart: f"cart-{cart.pk}"), raising=False)

        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_number"))
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert {result["value"] for result in response.data["results"]} == {
            f"cart-{cart.pk}" for cart in carts.values()
        }

    def test_a_value_filter_on_a_transform_slug_field_filters_in_the_database(self, special_care_client, special_cares):
        # Django does not register `lower` on CharField by default.
        with register_lookup(models.CharField, Lower):
            response = special_care_client.get(
                reverse("info.model_info_choices-list", args=("store", "distributor", "special_care_code_lower"))
                + "?value=ct"
            )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "Connecticut", "value": "ct"}]

    def test_a_value_filter_on_a_transform_slug_field_converts_the_values(self, cart_client, carts):
        # Mid-year, so the database's local-time year and the UTC year read from the row agree.
        store_models.Cart.objects.update(last_modified=datetime.datetime(2026, 6, 15, 12, tzinfo=datetime.UTC))
        year = 2026

        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_modified_year"))
            + f"?value=abc&value={year}"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert {result["value"] for result in response.data["results"]} == {str(year)}
        assert len(response.data["results"]) == len(carts)

    def test_a_value_filter_on_a_transform_slug_field_drops_a_value_it_cannot_convert(self, cart_client, carts):
        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_modified_year")) + "?value=abc"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    def test_a_value_filter_on_a_property_slug_field_reads_the_property(self, cart_client, carts, monkeypatch):
        monkeypatch.setattr(store_models.Cart, "cart_number", property(lambda cart: f"cart-{cart.pk}"), raising=False)
        pk = carts["b"].pk

        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_number")) + f"?value=cart-{pk}"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "b-value-filter@domain.invalid", "value": f"cart-{pk}"}]

    def test_a_value_filter_on_a_property_after_a_relation_reads_the_property(self, cart_client, carts, monkeypatch):
        monkeypatch.setattr(
            store_models.Customer,
            "customer_number",
            property(lambda customer: f"customer-{customer.pk}"),
            raising=False,
        )
        customer_pk = carts["c"].customer.pk

        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_customer_number"))
            + f"?value=customer-{customer_pk}"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [
            {"label": "c-value-filter@domain.invalid", "value": f"customer-{customer_pk}"}
        ]

    def test_a_slug_through_a_relation_keys_get_formatted_name_options_by_the_slug(self, cart_client, carts):
        response = cart_client.get(
            reverse("info.model_info_choices-list", args=("store", "distributor", "cart_owner_email"))
            + "?value=c-value-filter@domain.invalid"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [
            {"label": "c-value-filter@domain.invalid", "value": "c-value-filter@domain.invalid"}
        ]


class _ProductsFromGetQuerysetField(serializers.PrimaryKeyRelatedField):
    """Sets no queryset and lists the rows that its get_queryset scopes to the requesting user, which
    DRF allows."""

    def get_queryset(self):
        return store_models.Product.objects.filter(name=f"For {self.context['request'].user.email}")


class _DistributorGetQuerysetChoicesSerializer(store_serializers.DistributorSerializer):
    """Declares serializer-only relations, one many-related, whose rows come from get_queryset."""

    product_from_get_queryset = _ProductsFromGetQuerysetField(write_only=True, required=False)
    products_from_get_queryset = _ProductsFromGetQuerysetField(many=True, write_only=True, required=False)

    class Meta(store_serializers.DistributorSerializer.Meta):
        fields = [
            *store_serializers.DistributorSerializer.Meta.fields,
            "product_from_get_queryset",
            "products_from_get_queryset",
        ]


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["product_from_get_queryset", "products_from_get_queryset"])
class TestRelationWithOverriddenGetQuerysetChoices:
    """A relation that lists its rows from ``get_queryset`` gets the request through the
    serializer's context, and needs ``list`` on that queryset's model, as one with a ``queryset``
    argument does."""

    @pytest.fixture(autouse=True)
    def registration(self):
        info.registration.get_empty_registry()
        info.register(_DistributorGetQuerysetChoicesSerializer, store_viewsets.DistributorViewSet)
        yield
        info.registration.get_empty_registry()

    @staticmethod
    def user_with(*codenames):
        user = get_user_model().objects.create_user(
            email=f"get-queryset-{'-'.join(codenames)}@domain.invalid", name="Choices User", password="testpass"
        )
        user.user_permissions.add(*Permission.objects.filter(content_type__app_label="store", codename__in=codenames))
        return get_user_model().objects.get(pk=user.pk)

    def test_without_list_on_the_related_model_is_refused(self, api_client, field):
        api_client.force_authenticate(user=self.user_with("read_distributor"))

        response = api_client.get(reverse("info.model_info_choices-list", args=("store", "distributor", field)))

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

    def test_lists_the_rows_that_get_queryset_scopes_to_the_request(self, api_client, field):
        user = self.user_with("read_distributor", "list_product")
        distributor = store_models.Distributor.objects.create(name="Scoped Distributor")
        tangible_type = store_models.TangibleType.objects.create(name="Scoped Type")
        for name in (f"For {user.email}", "For someone else"):
            store_models.Product.objects.create(
                name=name, distributor=distributor, order_between=[1, 2], tangible_type=tangible_type
            )
        api_client.force_authenticate(user=user)

        response = api_client.get(reverse("info.model_info_choices-list", args=("store", "distributor", field)))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [result["label"] for result in response.data["results"]] == [f"For {user.email}"]


@pytest.mark.django_db
class TestModelInfoChoicesCompositePrimaryKey:
    """
    The relations of a model whose primary key is a ``CompositePrimaryKey``. The serializer's ``pk``
    is then a ``CompositePrimaryKeyField``, but each relation still offers the related model's rows,
    keyed by that model's own primary key.
    """

    @pytest.fixture(autouse=True)
    def registration(self):
        info.registration.get_empty_registry()
        info.register(store_serializers.OrderItemCompositePKSerializer, store_viewsets.OrderItemCompositePKViewSet)
        yield
        info.registration.get_empty_registry()

    @pytest.fixture
    def related_rows(self):
        """Two rows of each related model, so that a filtered request has a row to leave out."""
        orders = [store_models.OrderCompositePK.objects.create(order_number=number) for number in ("1234", "99")]
        products = [store_models.ProductCompositePK.objects.create(name=name) for name in ("Widget", "Gadget")]
        store_models.OrderItemCompositePK.objects.create(order=orders[0], product=products[0], quantity=1)
        return {"order": orders, "product": products}

    def client_with_permissions(self, api_client, *permissions):
        """Authenticate as a new user who holds exactly the given ``(model, action)`` permissions."""
        user = get_user_model().objects.create_user(
            email="composite-choices@domain.invalid", name="Composite Choices", password="testpass"
        )
        user.user_permissions.add(
            *(
                Permission.objects.get(
                    content_type=ContentType.objects.get_for_model(model),
                    codename=f"{action}_{model._meta.model_name}",
                )
                for model, action in permissions
            )
        )
        api_client.force_authenticate(user=user)
        return api_client

    def allowed_client(self, api_client):
        return self.client_with_permissions(
            api_client,
            (store_models.OrderItemCompositePK, "read"),
            (store_models.OrderCompositePK, "list"),
            (store_models.ProductCompositePK, "list"),
        )

    @staticmethod
    def choices_url(field_name):
        return reverse("info.model_info_choices-list", args=("store", "orderitemcompositepk", field_name))

    @pytest.mark.parametrize("field_name", ["order", "product"])
    def test_relation_offers_each_related_row_keyed_by_its_primary_key(self, api_client, related_rows, field_name):
        client = self.allowed_client(api_client)

        response = client.get(self.choices_url(field_name), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == sorted(
            ({"label": row.formatted_name, "value": str(row.pk)} for row in related_rows[field_name]),
            key=lambda option: option["label"],
        )

    @pytest.mark.parametrize("field_name", ["order", "product"])
    def test_value_keeps_only_the_matching_row(self, api_client, related_rows, field_name):
        client = self.allowed_client(api_client)
        row = related_rows[field_name][1]

        response = client.get(self.choices_url(field_name) + f"?value={row.pk}", format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": row.formatted_name, "value": str(row.pk)}]

    @pytest.mark.parametrize("field_name", ["order", "product"])
    def test_value_that_matches_no_row_returns_no_options(self, api_client, related_rows, field_name):
        client = self.allowed_client(api_client)
        missing_pk = max(row.pk for row in related_rows[field_name]) + 1

        response = client.get(self.choices_url(field_name) + f"?value={missing_pk}", format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    @pytest.mark.parametrize(
        "field_name, related_model",
        [("order", store_models.OrderCompositePK), ("product", store_models.ProductCompositePK)],
    )
    def test_relation_requires_read_on_the_model(self, api_client, related_rows, field_name, related_model):
        client = self.client_with_permissions(api_client, (related_model, "list"))

        response = client.get(self.choices_url(field_name), format="json")

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

    @pytest.mark.parametrize("field_name", ["order", "product"])
    def test_relation_requires_list_on_the_related_model(self, api_client, related_rows, field_name):
        client = self.client_with_permissions(api_client, (store_models.OrderItemCompositePK, "read"))

        response = client.get(self.choices_url(field_name), format="json")

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
