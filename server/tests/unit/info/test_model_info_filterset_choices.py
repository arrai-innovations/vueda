from http import HTTPStatus
from typing import ClassVar

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.db.models import Q
from django.test.utils import CaptureQueriesContext
from django_filters import rest_framework
from rest_framework.reverse import reverse

from tests.conftest import BaseTestGroupMixin
from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.store import models as store_models
from tests.store import serializers as store_serializers
from tests.store import viewsets as store_viewsets
from tests.unit.info.utils import create_test_data
from tests.unit.info.utils import idfn
from vueda import info
from vueda.core.filters import VuedaFilterSet
from vueda.core.permissions import BaseRowLevelPermissions
from vueda.core.viewsets import VuedaViewSet
from vueda.info import viewsets as info_viewsets
from vueda.workflow.models import State
from vueda.workflow.models import StatePermission
from vueda.workflow.models import Workflow


DETAIL_CHOICES_FILTERING_PARAMETRIZE = [
    (
        "store",
        "cart",
        "product_quantity",
        (
            {"label": "0", "value": "0"},
            {"label": "10", "value": "10"},
            {"label": "4", "value": "4"},
            {"label": "6", "value": "6"},
        ),
    ),
    (
        "store",
        "cart",
        "product_name",
        (
            {"label": "Men's White T-Shirt", "value": "Men's White T-Shirt"},
            {"label": "Shaped Cookies For Drapes", "value": "Shaped Cookies For Drapes"},
            {"label": "Square Cookies For Squares", "value": "Square Cookies For Squares"},
            {"label": "Women's White T-Shirt", "value": "Women's White T-Shirt"},
        ),
    ),
    (
        "store",
        "product",
        "disabled",
        (
            {"label": "Yes", "value": "true"},
            {"label": "No", "value": "false"},
        ),
    ),
    (
        "store",
        "product",
        "distributor",
        (
            {"label": "Awesome Music Co.", "value": "Awesome Music Co."},
            {"label": "Tasty Treats Assoc.", "value": "Tasty Treats Assoc."},
            {"label": "T-Shirt Corp.", "value": "T-Shirt Corp."},
            {"label": "Vibrant Looks Inc.", "value": "Vibrant Looks Inc."},
        ),
    ),
    (
        "store",
        "product",
        "special_care",
        (
            {"label": "Dangerous"},
            {"label": "Fragile"},
            {"label": "Perishable"},
            {"label": "Temperature Controlled"},
        ),
    ),
    (
        "store",
        "product",
        "tangible_type",
        (
            {
                "label": "Digital",
            },
            {
                "label": "Physical",
            },
        ),
    ),
    (
        "store",
        "productoption",
        "disabled",
        (
            {"label": "True", "value": "true"},
            {"label": "False", "value": "false"},
        ),
    ),
    (
        "store",
        "inventoryrecord",
        "is_added",
        (
            {"label": "No", "value": "false"},
            {"label": "Yes", "value": "true"},
        ),
    ),
    (
        "store",
        "inventoryrecord",
        "reason",
        (
            {"label": "Damaged Inventory"},
            {"label": "Order Fulfillment"},
            {"label": "Received Inventory"},
            {"label": "Returned Inventory"},
        ),
    ),
    (
        "store",
        "customerorder",
        "shipping_method",
        (
            {"label": "Regular", "value": "regular"},
            {"label": "Express", "value": "express"},
        ),
    ),
]

# The filterset choices endpoint checks "read" on the model under test, and also "list" on the
# related model when the filter is queryset-backed. These are only those permissions, so each group
# is the set that its own test cases consult rather than a full CRUD set for every store model.
ADMIN_PERMISSIONS = (
    ("store", "Cart", "read"),
    ("store", "CustomerOrder", "read"),
    ("store", "InventoryRecord", "read"),
    ("store", "InventoryRecordReason", "list"),
    ("store", "Product", "read"),
    ("store", "ProductOption", "read"),
    ("store", "SpecialCare", "list"),
    ("store", "TangibleType", "list"),
)

# The customer has no inventory record permissions at all, which is what makes the two inventory
# record cases in the customer test forbidden. The absent permissions are as much a part of this set
# as the present ones.
CUSTOMER_PERMISSIONS = (
    ("store", "Cart", "read"),
    ("store", "CustomerOrder", "read"),
    ("store", "Product", "read"),
    ("store", "ProductOption", "read"),
    ("store", "SpecialCare", "list"),
    ("store", "TangibleType", "list"),
)

# Every registration these tests need, as (serializer, viewset) pairs. The filterset comes off the
# viewset, so every model under test here is registered with one.
REGISTRATIONS = (
    (store_serializers.CartSerializer, store_viewsets.CartViewSet),
    (store_serializers.CustomerOrderSerializer, store_viewsets.CustomerOrderViewSet),
    (store_serializers.InventoryRecordSerializer, store_viewsets.InventoryRecordViewSet),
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

    The choices come from the filterset on the canonical viewset of the model named in the URL, so
    the models behind its queryset-backed filters don't need registering; the related model is
    reached through the filter's own queryset, and the permission on it is a plain Django permission
    check. Registering the rest is work every parametrized case would pay for and no case would use.
    """
    info.registration.get_empty_registry()
    info.register(*REGISTRATIONS_BY_MODEL[(app_label, model_name)])


class AdminTestData(BaseTestUserMixin, BaseTestGroupMixin):
    """The admin group only, so admin tests don't create the customer group as well."""

    groups_to_create: ClassVar[dict] = {"Admin": ADMIN_PERMISSIONS}

    # Both customers exist in every data class because they own the objects create_test_data()
    # builds. Only the user a test authenticates as needs a group.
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


class InvalidFilterTestData(BaseTestUserMixin, BaseTestGroupMixin):
    """
    One user who holds ``read`` on ``store.Product``, and none of the store objects.

    The endpoint resolves the filter after it checks ``read`` on the model, and it raises the
    invalid-filter response without reading a row, so the test data is not needed to reach it.
    """

    groups_to_create: ClassVar[dict] = {"Reader": (("store", "Product", "read"),)}

    users_to_create: ClassVar[dict] = {
        "test_admin@domain.invalid": {
            "name": "Test Admin",
            "password": "testpass",
            "groups": ["Reader"],
        },
    }


class FilterSetChoicesRequestMixin:
    """
    Shared setup for the filterset choices tests. ``test_data_class`` names the group and users the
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

    @staticmethod
    def get_choice_labels(client, model_name, field_name, **params):
        """The labels the choices endpoint offers for a store model's filter, as a set."""
        response = client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", model_name, field_name)),
            data=params or None,
            format="json",
        )
        assert response.status_code == HTTPStatus.OK, response_body(response)
        return frozenset(result["label"] for result in response.data["results"])


class BaseModelInfoFilterSetChoices(FilterSetChoicesRequestMixin):
    """The request fixtures plus the checks every group's choices share."""

    @staticmethod
    def assert_choice_value_contract(response_data, expected_choices, context):
        """
        Filter-choice responses always include a serialized `value` field.
        The serializer contract is CharField, so runtime values are expected as strings.
        """
        response_values_by_label = {result["label"]: result["value"] for result in response_data["results"]}
        for expected_choice in expected_choices:
            label = expected_choice["label"]
            msg = f"{context} -> label={label!r}"
            assert label in response_values_by_label, msg

            response_value = response_values_by_label[label]
            assert isinstance(response_value, str), f"{msg} -> value should be str, got {type(response_value).__name__}"

            if "value" in expected_choice:
                assert response_value == expected_choice["value"], (
                    f"{msg} -> expected value={expected_choice['value']!r}, got {response_value!r}"
                )


@pytest.mark.django_db
class TestModelInfoFiltersetChoicesPermissionNamesMapping(FilterSetChoicesRequestMixin):
    """The choices endpoint checks permissions named by PERMISSION_NAMES_MAPPING as it stands per request.

    The test creates its own users with the permissions it needs, so it needs neither the admin nor the
    customer test data, and runs once rather than once per subclass.
    """

    def test_filter_choices_reads_permission_names_mapping_at_call_time(self, settings, api_client):
        # ModelInfoFilterSetChoicesViewSet.get_queryset previously closed over
        # PERMISSION_NAMES_MAPPING at import (vueda/info/viewsets.py), so overriding "read"/"list"
        # left choices_permissions pinned to "read_product"/"list_tangibletype" regardless of what
        # the override requested. Both permissions are settings-driven here (unlike the plain
        # choices viewset, where the related model's "list" permission is hardcoded).
        product_content_type = ContentType.objects.get_for_model(store_models.Product)
        tangible_type_content_type = ContentType.objects.get_for_model(store_models.TangibleType)
        stale_read_permission, _ = Permission.objects.get_or_create(
            content_type=product_content_type, codename="read_product", defaults={"name": "Can read product"}
        )
        stale_list_permission = Permission.objects.get(
            content_type=tangible_type_content_type, codename="list_tangibletype"
        )
        mutated_read_permission, _ = Permission.objects.get_or_create(
            content_type=product_content_type,
            codename="mutated_read_product",
            defaults={"name": "Can mutated read product"},
        )
        mutated_list_permission, _ = Permission.objects.get_or_create(
            content_type=tangible_type_content_type,
            codename="mutated_list_tangibletype",
            defaults={"name": "Can mutated list tangible type"},
        )
        stale_reader = get_user_model().objects.create_user(
            email="filterset-choices-stale-reader@domain.invalid",
            name="Filterset Choices Stale Reader",
            password="password",
        )
        stale_reader.user_permissions.add(stale_read_permission, stale_list_permission)
        mutated_reader = get_user_model().objects.create_user(
            email="filterset-choices-mutated-reader@domain.invalid",
            name="Filterset Choices Mutated Reader",
            password="password",
        )
        mutated_reader.user_permissions.add(mutated_read_permission, mutated_list_permission)

        register_model("store", "product")
        choices_url = reverse("info.model_info_filterset_choices-list", args=("store", "product", "tangible_type"))

        # Hit the endpoint once outside the override so any lazily-imported module involved is
        # already loaded under the default setting, like a real app import at process startup.
        api_client.force_authenticate(stale_reader)
        baseline_response = api_client.get(choices_url, format="json")
        assert baseline_response.status_code == HTTPStatus.OK, response_body(baseline_response)

        settings.PERMISSION_NAMES_MAPPING = {"read": "mutated_read", "list": "mutated_list"}

        api_client.force_authenticate(stale_reader)
        stale_permission_response = api_client.get(choices_url, format="json")

        api_client.force_authenticate(mutated_reader)
        mutated_permission_response = api_client.get(choices_url, format="json")

        # stale_reader holds the stale "read_product"/"list_tangibletype" permissions, which no
        # longer satisfy the check once the override maps "read"/"list" to mutated names.
        assert stale_permission_response.status_code == HTTPStatus.FORBIDDEN, response_body(stale_permission_response)
        assert mutated_permission_response.status_code == HTTPStatus.OK, response_body(mutated_permission_response)


@pytest.mark.django_db
class TestModelInfoFiltersetChoicesCustomer(BaseModelInfoFilterSetChoices):
    test_data_class = CustomerTestData
    user_email = "test_customer_1@domain.invalid"

    @pytest.mark.parametrize(
        "app_label, model_name, field_name, expected_choices",
        DETAIL_CHOICES_FILTERING_PARAMETRIZE,  # pytest dumps the whole def, so move the parameterize details elsewhere
        ids=idfn,
    )
    def test_info_choices_filter_customer(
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
                "info.model_info_filterset_choices-list",
                args=(
                    app_label,
                    model_name,
                    field_name,
                ),
            ),
            format="json",
        )

        # The customer is not able to list inventory records.
        match (app_label, model_name, field_name):
            case ("store", "inventoryrecord", "is_added") | ("store", "inventoryrecord", "reason"):
                assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

            case _:
                msg = (
                    f"DETAIL_CHOICES_FILTERING_PARAMETRIZE -> {(app_label, model_name, field_name)} -> expected_choices"
                )

                assert response.status_code == HTTPStatus.OK, response_body(response)
                assert frozenset(result["label"] for result in response.data["results"]) == frozenset(
                    result["label"] for result in expected_choices
                ), msg
                self.assert_choice_value_contract(response.data, expected_choices, msg)
        assert_matches_documented_response(
            response, "/vueda.info/model_info_filter_choices/{app_label}/{model}/{field}/", "get"
        )

    def test_denied_filter_choices_request_does_not_read_the_addressed_models(self, authenticated_client, monkeypatch):
        """
        A denied request used to narrow and evaluate the whole choices queryset before anything
        checked whether the user could see it. The customer may not list inventory records, so the
        response is 403 and neither the record table nor the reason table is read.
        """
        register_model("store", "inventoryrecord")

        handled = []
        original_get_queryset = info_viewsets.ModelInfoFilterSetChoicesViewSet.get_queryset

        def recording_get_queryset(self):
            handled.append(self.choices_field)
            return original_get_queryset(self)

        monkeypatch.setattr(info_viewsets.ModelInfoFilterSetChoicesViewSet, "get_queryset", recording_get_queryset)

        with CaptureQueriesContext(connection) as captured:
            response = authenticated_client.get(
                reverse("info.model_info_filterset_choices-list", args=("store", "inventoryrecord", "reason")),
                format="json",
            )

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
        assert handled == [], "the handler ran for a request the user is not allowed to make"

        read_tables = [query["sql"] for query in captured.captured_queries if "store_inventoryrecord" in query["sql"]]
        assert read_tables == [], read_tables


@pytest.mark.django_db
class TestModelInfoFiltersetChoicesAdmin(BaseModelInfoFilterSetChoices):
    test_data_class = AdminTestData
    user_email = "test_admin@domain.invalid"

    @pytest.mark.parametrize(
        "app_label, model_name, field_name, expected_choices",
        DETAIL_CHOICES_FILTERING_PARAMETRIZE,  # pytest dumps the whole def, so move the parameterize details elsewhere
        ids=idfn,
    )
    def test_info_choices_filter_admin(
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
                "info.model_info_filterset_choices-list",
                args=(
                    app_label,
                    model_name,
                    field_name,
                ),
            ),
            format="json",
        )

        msg = f"DETAIL_CHOICES_FILTERING_PARAMETRIZE -> {(app_label, model_name, field_name)} -> expected_choices"

        assert response.status_code == HTTPStatus.OK, response_body(response)

        assert frozenset(result["label"] for result in response.data["results"]) == frozenset(
            result["label"] for result in expected_choices
        ), msg
        self.assert_choice_value_contract(response.data, expected_choices, msg)

    def test_all_values_filter_choices_drop_blank_string_values(self, authenticated_client, test_data):
        register_model("store", "product")

        blank_distributor = store_models.Distributor.objects.create(name="", description="Blank distributor")
        store_models.Product.objects.create(
            distributor=blank_distributor,
            name="Blank Distributor Product",
            order_between=[1, 2],
            tangible_type=test_data.tangible_type["physical"],
        )

        response = authenticated_client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", "product", "distributor")),
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert "" not in {result["label"] for result in response.data["results"]}
        assert "" not in {result["value"] for result in response.data["results"]}

    def test_successful_filter_choices_response_runs_one_dispatch(
        self, authenticated_client, django_assert_num_queries, monkeypatch
    ):
        """
        The viewset used to answer a filter choices request by running the whole request twice,
        because the first run populated choices_permissions as a side effect of get_queryset.
        Resolution now happens before the handler, and one request is one dispatch.

        The query count is exact so that a reintroduced second dispatch fails here. Send one
        request before measuring: the first request for a user fills that user's permission cache.
        """
        register_model("store", "product")

        url = reverse("info.model_info_filterset_choices-list", args=("store", "product", "tangible_type"))
        warm_up_response = authenticated_client.get(url, format="json")
        assert warm_up_response.status_code == HTTPStatus.OK, response_body(warm_up_response)

        dispatched = []
        original_initial = info_viewsets.ModelInfoChoicesBaseViewSet.initial

        def counting_initial(self, request, *args, **kwargs):
            dispatched.append(request)
            return original_initial(self, request, *args, **kwargs)

        monkeypatch.setattr(info_viewsets.ModelInfoChoicesBaseViewSet, "initial", counting_initial)

        with django_assert_num_queries(11):
            response = authenticated_client.get(url, format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert len(dispatched) == 1


@pytest.mark.django_db
class TestModelInfoFiltersetChoicesInvalidFilter(BaseModelInfoFilterSetChoices):
    """The invalid-filter responses to a user with ``read`` on the model, which come before any row is read."""

    test_data_class = InvalidFilterTestData
    user_email = "test_admin@domain.invalid"

    def test_info_choices_filter_list_invalid_field(self, authenticated_client):
        register_model("store", "product")

        response = authenticated_client.get(
            reverse(
                "info.model_info_filterset_choices-list",
                args=(
                    "store",
                    "product",
                    "invalid_filterset_field",
                ),
            ),
            format="json",
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        assert response.data["detail"] == (
            "Invalid filter 'invalid_filterset_field'. Valid filters are condition, disabled, "
            "distributor, id, last_ordered, lookup, name, name_icontains, quantity, special_care, tangible_type."
        )

    @pytest.mark.parametrize("registration", ["serializer_only", "viewset_without_filterset"])
    def test_info_choices_filter_list_without_a_filterset(self, authenticated_client, registration):
        info.registration.get_empty_registry()
        if registration == "serializer_only":
            info.register_serializer(store_serializers.ProductSerializer)
        else:

            class ProductNoFiltersetViewSet(VuedaViewSet):
                queryset = store_models.Product.objects.all()
                serializer_class = store_serializers.ProductSerializer

            info.register(store_serializers.ProductSerializer, ProductNoFiltersetViewSet)

        response = authenticated_client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", "product", "name")),
            format="json",
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        assert response.data["detail"] == "Invalid filter 'name'. store.product has no filterset."


@pytest.mark.django_db
class TestModelInfoFilterSetChoicesQueryParamFiltering(BaseModelInfoFilterSetChoices):
    """Tests that passing filterset query params to the choices endpoint narrows the returned choices."""

    test_data_class = AdminTestData
    user_email = "test_admin@domain.invalid"

    def test_distributor_choices_filtered_by_name_icontains_cookies(self, authenticated_client):
        """name_icontains=cookies matches only the two Tasty Treats products, so only that distributor appears."""
        register_model("store", "product")

        response = authenticated_client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", "product", "distributor")),
            data={"name_icontains": "cookies"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        result_labels = frozenset(r["label"] for r in response.data["results"])
        assert result_labels == frozenset({"Tasty Treats Assoc."}), (
            f"Expected distributor choices filtered to cookie-product distributor only, got: {result_labels}"
        )

    def test_distributor_choices_filtered_by_quantity_of_ten(self, authenticated_client):
        """quantity=10 narrows the distributor choices to T-Shirt Corp. and Vibrant Looks Inc."""
        register_model("store", "product")

        response = authenticated_client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", "product", "distributor")),
            data={"quantity": "10"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        result_labels = frozenset(r["label"] for r in response.data["results"])
        assert result_labels == frozenset({"T-Shirt Corp.", "Vibrant Looks Inc."}), (
            f"Expected distributor choices narrowed to T-Shirt Corp. and Vibrant Looks Inc., got: {result_labels}"
        )

    def test_special_care_choices_filtered_by_name_icontains_cookies(self, authenticated_client):
        """name_icontains=cookies narrows special_care choices (queryset path) to only those used by cookie products.

        Cookie products use: fragile, perishable, temperature_controlled.
        Dangerous (paint products only) and Oversized (unused) should be absent.
        """
        register_model("store", "product")

        response = authenticated_client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", "product", "special_care")),
            data={"name_icontains": "cookies"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        result_labels = frozenset(r["label"] for r in response.data["results"])
        assert result_labels == frozenset({"Fragile", "Perishable", "Temperature Controlled"}), (
            f"Expected special_care choices filtered to cookie-product values only, got: {result_labels}"
        )

    def test_tangible_type_choices_filtered_by_name_icontains_cookies(self, authenticated_client):
        """name_icontains=cookies narrows tangible_type choices (queryset path) to only those used by cookie products.

        Every cookie product is Physical, so Digital, which only non-cookie products use, is absent.
        """
        register_model("store", "product")

        response = authenticated_client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", "product", "tangible_type")),
            data={"name_icontains": "cookies"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        result_labels = frozenset(r["label"] for r in response.data["results"])
        assert result_labels == frozenset({"Physical"}), (
            f"Expected tangible_type choices filtered to cookie-product values only, got: {result_labels}"
        )

    def test_condition_choices_filtered_by_ne(self, authenticated_client):
        """Passing condition=ne filters static choices to those whose value contains 'ne'.

        'ne' is a substring of 'new' and 'like_new' but not 'refurbished' or 'used'.
        The ChoiceFilter blank placeholder ('---------', empty value) is dropped from the
        choices metadata, and the empty 'None' choice is no longer prepended by default.
        """
        register_model("store", "product")

        response = authenticated_client.get(
            reverse("info.model_info_filterset_choices-list", args=("store", "product", "condition")),
            data={"condition": "ne"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        result_labels = frozenset(r["label"] for r in response.data["results"])
        assert result_labels == frozenset({"New", "Like New"}), (
            f"Expected only choices containing 'ne', got: {result_labels}"
        )


class CartItemCartChoiceTestData(BaseTestUserMixin, BaseTestGroupMixin):
    groups_to_create: ClassVar[dict] = {
        "Admin": [
            ("store", "CartItem", "read"),
            ("store", "Cart", "list"),
        ],
    }

    users_to_create: ClassVar[dict] = {
        "test_admin@domain.invalid": {
            "name": "Test Admin",
            "password": "testpass",
            "groups": ["Admin"],
        },
    }


@pytest.mark.django_db
def test_filterset_choices_query_count_does_not_grow_with_row_count_for_get_formatted_name(api_client):
    """ModelInfoFilterSetChoicesViewSet.get_queryset's own annotate_formatted_name call, on the
    ModelChoiceFilter branch that resolves a get_formatted_name() model's choices.

    Cart resolves formatted_name through get_formatted_name() (self.customer.user.email) and
    declares formatted_name_select_related = ("customer__user",). CartItemCartBaseManagerChoiceFilterSet
    declares its `cart` filter's queryset against Cart._base_manager rather than Cart.objects
    (FormattedNameManager), so FormattedNameManager never gets a chance to apply that select_related
    first the way it would through Cart.objects.all() -- a flat query count here can only be this
    resolver's own doing.
    """
    info.registration.get_empty_registry()
    try:
        info.register(store_serializers.CartItemSerializer, store_viewsets.CartItemCartBaseManagerChoiceFilterViewSet)

        test_data = CartItemCartChoiceTestData()
        api_client.force_authenticate(user=test_data.users["test_admin@domain.invalid"])

        distributor = store_models.Distributor.objects.create(name="Distributor", description="Distributor")
        product = store_models.Product.objects.create(
            distributor=distributor,
            name="Product",
            tangible_type=store_models.TangibleType.objects.get(code="physical"),
            order_between=(1, 10),
        )
        product_option = store_models.ProductOption.objects.create(
            product=product,
            option_type=store_models.OptionType.objects.get(code="size"),
            name="Option",
            sku="cart-item-choice-sku",
            gtin="9999999999991",
            price="9.99",
        )

        url = reverse("info.model_info_filterset_choices-list", args=("store", "cartitem", "cart"))

        # Send one request before measuring: the first request for a user fills that user's
        # permission cache, which would otherwise show up as a one-time cost on whichever row count
        # happens to run first rather than as a per-row cost.
        warm_up_response = api_client.get(url, format="json")
        assert warm_up_response.status_code == HTTPStatus.OK, response_body(warm_up_response)

        counts = {}
        for row_count in (2, 10):
            store_models.CartItem.objects.all().delete()
            store_models.Cart.objects.all().delete()
            store_models.Customer.objects.all().delete()

            expected = {}
            for i in range(row_count):
                user = get_user_model().objects.create(
                    email=f"cart-owner-{row_count}-{i}@domain.invalid", name=f"Cart Owner {i}", is_active=True
                )
                customer = store_models.Customer.objects.create(user=user)
                cart = store_models.Cart.objects.create(customer=customer)
                store_models.CartItem.objects.create(cart=cart, product_option=product_option, quantity=1)
                expected[str(cart.pk)] = user.email

            with CaptureQueriesContext(connection) as captured:
                response = api_client.get(url, format="json")

            assert response.status_code == HTTPStatus.OK, response_body(response)
            actual = {result["value"]: result["label"] for result in response.data["results"]}
            assert actual == expected
            counts[row_count] = len(captured)

        assert len(set(counts.values())) == 1, f"filterset choices query count grows with row count: {counts}"
    finally:
        info.registration.get_empty_registry()


def hide_rows(monkeypatch, model, hidden, calls=None):
    """
    Install a row rule on ``model`` that hides the rows ``hidden`` matches, whatever the permission.

    ``calls`` collects each ``(perm, perm_type)`` the rule is asked about, for a test that checks
    which permission the choices endpoint consults.
    """

    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_queryset(cls, queryset, perm, user, perm_type):
            if calls is not None:
                calls.append((perm, perm_type))
            return ~hidden

    monkeypatch.setattr(model, "RowLevelPermissions", RowLevelPermissions, raising=False)


class ProductDistributorAllValuesFilterSet(VuedaFilterSet):
    """`ProductFilterSet.distributor` is an `AllValuesMultipleFilter`; this is its single-valued twin."""

    distributor = rest_framework.AllValuesFilter(field_name="distributor__name")

    class Meta:
        model = store_models.Product
        fields = []


class ProductDistributorAllValuesViewSet(store_viewsets.ProductViewSet):
    filterset_class = ProductDistributorAllValuesFilterSet


@pytest.mark.django_db
class TestModelInfoFiltersetChoicesRowRules(FilterSetChoicesRequestMixin):
    """
    Dynamic choices come from the rows the user may list.

    The admin holds every model-level permission these cases consult, so a missing choice can only
    be a row rule's doing. The store models declare no row rules of their own; each case installs
    the one it needs.
    """

    test_data_class = AdminTestData
    user_email = "test_admin@domain.invalid"

    @pytest.mark.parametrize(
        "viewset",
        [store_viewsets.ProductViewSet, ProductDistributorAllValuesViewSet],
        ids=["AllValuesMultipleFilter", "AllValuesFilter"],
    )
    def test_value_choices_omit_values_found_only_on_hidden_main_rows(self, authenticated_client, monkeypatch, viewset):
        """Tasty Treats Assoc. distributes only the two cookie products. Hide those, and it is not a choice."""
        info.registration.get_empty_registry()
        info.register(store_serializers.ProductSerializer, viewset)
        hide_rows(monkeypatch, store_models.Product, Q(name__icontains="cookies"))

        labels = self.get_choice_labels(authenticated_client, "product", "distributor")

        assert labels == frozenset({"Awesome Music Co.", "T-Shirt Corp.", "Vibrant Looks Inc."})

    def test_model_choices_omit_a_hidden_related_row_that_a_visible_main_row_references(
        self, authenticated_client, monkeypatch
    ):
        """The two music releases are digital. Hiding the Digital row hides the choice, not the releases."""
        register_model("store", "product")
        hide_rows(monkeypatch, store_models.TangibleType, Q(code="digital"))

        tangible_types = self.get_choice_labels(authenticated_client, "product", "tangible_type")
        distributors = self.get_choice_labels(authenticated_client, "product", "distributor")

        assert tangible_types == frozenset({"Physical"})
        assert "Awesome Music Co." in distributors, "the products that reference the hidden row are still listed"

    def test_model_choices_keep_the_configured_related_queryset(self, authenticated_client, test_data, monkeypatch):
        """
        `ProductFilterSet.special_care` excludes the alcohol row by configuration. A product that
        references it still does not make it a choice, and the row rule narrows the same set.
        """
        register_model("store", "product")
        rum_cake = store_models.Product.objects.create(
            distributor=test_data.distributors["Tasty Treats Assoc."],
            name="Rum Cake",
            order_between=[1, 2],
            tangible_type=test_data.tangible_type["physical"],
        )
        rum_cake.special_care.add(test_data.special_care["alcohol"])
        hide_rows(monkeypatch, store_models.SpecialCare, Q(code="dangerous"))

        labels = self.get_choice_labels(authenticated_client, "product", "special_care")

        assert labels == frozenset({"Fragile", "Perishable", "Temperature Controlled"})

    def test_row_rules_narrow_alongside_the_other_active_filters(self, authenticated_client, test_data, monkeypatch):
        """
        Hiding the cookie products drops Tasty Treats Assoc.; the tangible type filter drops the
        digital music distributor. Both apply at once.
        """
        register_model("store", "product")
        hide_rows(monkeypatch, store_models.Product, Q(name__icontains="cookies"))

        labels = self.get_choice_labels(
            authenticated_client, "product", "distributor", tangible_type=test_data.tangible_type["physical"].pk
        )

        assert labels == frozenset({"T-Shirt Corp.", "Vibrant Looks Inc."})

    def test_the_row_rules_are_asked_about_list_on_the_main_and_the_related_model(
        self, authenticated_client, monkeypatch
    ):
        """
        The endpoint requires `read` on the main model at the model level, but the rows it offers
        choices from are the ones the user may `list`, on both models.
        """
        register_model("store", "product")
        calls = []
        hide_rows(monkeypatch, store_models.Product, Q(name__icontains="cookies"), calls)
        hide_rows(monkeypatch, store_models.TangibleType, Q(code="digital"), calls)

        self.get_choice_labels(authenticated_client, "product", "tangible_type")

        assert sorted(calls) == [("store.list_product", "list"), ("store.list_tangibletype", "list")]


class ProductWithoutCookiesViewSet(store_viewsets.ProductViewSet):
    """Lists every product except the two cookie products, which are all that Tasty Treats Assoc. distributes."""

    def get_queryset(self):
        return super().get_queryset().exclude(name__icontains="cookies")


class ProductDistributorAllValuesWithoutCookiesViewSet(ProductWithoutCookiesViewSet):
    filterset_class = ProductDistributorAllValuesFilterSet


class ProductWithoutDigitalViewSet(store_viewsets.ProductViewSet):
    """Lists every product except the two music releases, which are the only digital products."""

    def get_queryset(self):
        return super().get_queryset().exclude(tangible_type__code="digital")


class ProductRecordingViewSet(store_viewsets.ProductViewSet):
    """Records the state that each ``get_queryset()`` call sees on the viewset instance."""

    seen: ClassVar[list] = []

    def get_queryset(self):
        self.seen.append(
            {
                "request": self.request,
                "action": self.action,
                "detail": self.detail,
                "args": self.args,
                "kwargs": self.kwargs,
            }
        )
        return super().get_queryset()


class ProductUnreadQuerysetViewSet(store_viewsets.ProductViewSet):
    """Fails any request that builds its queryset."""

    def get_queryset(self):
        raise AssertionError("static choices read no rows")


@pytest.mark.django_db
class TestModelInfoFiltersetChoicesViewSetQueryset(FilterSetChoicesRequestMixin):
    """
    Dynamic choices come from the rows that the registered viewset's ``get_queryset()`` returns for a
    ``list`` request, narrowed by the row rules and the other active filters.

    The admin holds every model-level permission these cases consult, so a missing choice can only
    come from the viewset's queryset or from a row rule that a case installs.
    """

    test_data_class = AdminTestData
    user_email = "test_admin@domain.invalid"

    @staticmethod
    def register_product(viewset):
        info.registration.get_empty_registry()
        info.register(store_serializers.ProductSerializer, viewset)

    @pytest.mark.parametrize(
        "viewset",
        [ProductWithoutCookiesViewSet, ProductDistributorAllValuesWithoutCookiesViewSet],
        ids=["AllValuesMultipleFilter", "AllValuesFilter"],
    )
    def test_value_choices_omit_values_found_only_on_rows_the_viewset_excludes(self, authenticated_client, viewset):
        self.register_product(viewset)

        labels = self.get_choice_labels(authenticated_client, "product", "distributor")

        assert labels == frozenset({"Awesome Music Co.", "T-Shirt Corp.", "Vibrant Looks Inc."})

    def test_model_choices_omit_a_related_row_referenced_only_by_rows_the_viewset_excludes(self, authenticated_client):
        """Only the music releases are digital. The Digital row still exists, but no listed product references it."""
        self.register_product(ProductWithoutDigitalViewSet)

        labels = self.get_choice_labels(authenticated_client, "product", "tangible_type")

        assert labels == frozenset({"Physical"})
        assert store_models.TangibleType.objects.filter(code="digital").exists()

    def test_multiple_model_choices_omit_related_rows_referenced_only_by_rows_the_viewset_excludes(
        self, authenticated_client
    ):
        """The cookies carry Perishable, Temperature Controlled, and Fragile. The paints carry Dangerous."""
        self.register_product(ProductWithoutCookiesViewSet)

        labels = self.get_choice_labels(authenticated_client, "product", "special_care")

        assert labels == frozenset({"Dangerous"})

    def test_main_model_row_rules_and_other_filters_narrow_the_viewset_rows(
        self, authenticated_client, test_data, monkeypatch
    ):
        """
        The viewset drops Tasty Treats Assoc., the row rule drops Vibrant Looks Inc. (the paints), and
        the tangible type filter drops Awesome Music Co. (the digital releases).
        """
        self.register_product(ProductWithoutCookiesViewSet)
        hide_rows(monkeypatch, store_models.Product, Q(name__icontains="paint"))

        labels = self.get_choice_labels(
            authenticated_client, "product", "distributor", tangible_type=test_data.tangible_type["physical"].pk
        )

        assert labels == frozenset({"T-Shirt Corp."})

    def test_related_model_row_rules_narrow_the_related_rows_of_the_viewset_rows(
        self, authenticated_client, monkeypatch
    ):
        """The listed products reference only Dangerous. Hiding that row leaves no choice."""
        self.register_product(ProductWithoutCookiesViewSet)
        hide_rows(monkeypatch, store_models.SpecialCare, Q(code="dangerous"))

        labels = self.get_choice_labels(authenticated_client, "product", "special_care")

        assert labels == frozenset()

    @pytest.mark.parametrize("filter_name", ["distributor", "tangible_type"])
    def test_viewset_get_queryset_runs_as_a_list_request(
        self, authenticated_client, test_data, monkeypatch, filter_name
    ):
        self.register_product(ProductRecordingViewSet)
        seen = []
        monkeypatch.setattr(ProductRecordingViewSet, "seen", seen)

        self.get_choice_labels(authenticated_client, "product", filter_name, name_icontains="shirt")

        assert len(seen) == 1
        state = seen[0]
        assert state["action"] == "list"
        assert state["detail"] is False
        assert state["args"] == ()
        assert state["kwargs"] == {}
        assert state["request"].user == test_data.users[self.user_email]
        assert state["request"].query_params["name_icontains"] == "shirt"

    @pytest.mark.parametrize(
        ("filter_name", "expected"),
        [
            ("disabled", frozenset({"Yes", "No"})),
            ("condition", frozenset({"New", "Like New", "Refurbished", "Used"})),
        ],
    )
    def test_static_choices_do_not_build_the_viewset_queryset(self, authenticated_client, filter_name, expected):
        self.register_product(ProductUnreadQuerysetViewSet)

        labels = self.get_choice_labels(authenticated_client, "product", filter_name)

        assert labels == expected

    @pytest.mark.parametrize("filter_name", ["distributor", "tangible_type", "special_care"])
    def test_query_count_does_not_grow_with_row_count(self, authenticated_client, test_data, filter_name):
        self.register_product(ProductWithoutCookiesViewSet)
        url = reverse("info.model_info_filterset_choices-list", args=("store", "product", filter_name))

        # The first request for a user fills that user's permission cache, a one-time cost that
        # would otherwise land on whichever row count runs first.
        warm_up_response = authenticated_client.get(url, format="json")
        assert warm_up_response.status_code == HTTPStatus.OK, response_body(warm_up_response)

        counts = {}
        for row_count in (2, 10):
            for i in range(row_count):
                distributor = store_models.Distributor.objects.create(
                    name=f"Distributor {row_count}-{i}", description="Distributor"
                )
                product = store_models.Product.objects.create(
                    distributor=distributor,
                    name=f"Product {row_count}-{i}",
                    order_between=(1, 10),
                    tangible_type=test_data.tangible_type["physical"],
                )
                product.special_care.add(test_data.special_care["fragile"])

            with CaptureQueriesContext(connection) as captured:
                response = authenticated_client.get(url, format="json")

            assert response.status_code == HTTPStatus.OK, response_body(response)
            counts[row_count] = len(captured)

        assert len(set(counts.values())) == 1, f"filterset choices query count grows with row count: {counts}"


class WorkflowChoicesTestData(BaseTestUserMixin, BaseTestGroupMixin):
    """
    A fulfillment user who may list customer orders at the model level, so that a state rule is
    the only thing that can hide an order from them.
    """

    groups_to_create: ClassVar[dict] = {
        "Fulfillment": (
            ("store", "CustomerOrder", "read"),
            ("store", "CustomerOrder", "list"),
            ("store", "OrderItem", "read"),
        ),
    }

    users_to_create: ClassVar[dict] = {
        "test_fulfillment@domain.invalid": {
            "name": "Test Fulfillment",
            "password": "testpass",
            "groups": ["Fulfillment"],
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


class CustomerOrderShippingMethodFilterSet(VuedaFilterSet):
    shipping_method = rest_framework.AllValuesFilter(field_name="shipping_method")

    class Meta:
        model = store_models.CustomerOrder
        fields = []


class CustomerOrderShippingMethodViewSet(store_viewsets.CustomerOrderViewSet):
    filterset_class = CustomerOrderShippingMethodFilterSet


class OrderItemCustomerOrderFilterSet(VuedaFilterSet):
    customer_order = rest_framework.ModelChoiceFilter(queryset=store_models.CustomerOrder.objects.all())

    class Meta:
        model = store_models.OrderItem
        fields = []


class OrderItemCustomerOrderViewSet(VuedaViewSet):
    queryset = store_models.OrderItem.objects.all()
    serializer_class = store_serializers.OrderItemSerializer
    filterset_class = OrderItemCustomerOrderFilterSet


@pytest.mark.django_db(databases=("default", "db_logging"))
class TestModelInfoFiltersetChoicesWorkflowState(FilterSetChoicesRequestMixin):
    """
    Workflow state rules decide which rows a user may list the same way row rules do, on the main
    model and on a related model alike.

    Every order starts in the `new` state. Order 1004 is moved to `packed`, and a test that denies
    `list` in `new` for the user's group leaves 1004 the only order the user may list. The orders
    carry no shipping method, so the two the tests set are the only values the shipping method
    filter can offer.
    """

    test_data_class = WorkflowChoicesTestData
    user_email = "test_fulfillment@domain.invalid"

    @pytest.fixture
    def orders(self, test_data):
        workflow = Workflow.objects.get(content_type=ContentType.objects.get_for_model(store_models.CustomerOrder))
        # The store fixtures ship state rules of their own. Clearing them lets each test state the
        # rule it means to exercise.
        StatePermission.objects.filter(state__workflow=workflow).delete()

        new_order = test_data.customer_orders[1001]
        new_order.shipping_method = "regular"
        new_order.save()
        packed_order = test_data.customer_orders[1004]
        packed_order.shipping_method = "express"
        packed_order.save()
        packed_order.update_object_state(State.objects.get(workflow=workflow, code="packed"))

        return {"workflow": workflow, "new": new_order, "packed": packed_order}

    @staticmethod
    def deny_list_in_new(orders):
        StatePermission.objects.create(
            state=State.objects.get(workflow=orders["workflow"], code="new"),
            permission=Permission.objects.get(
                content_type=ContentType.objects.get_for_model(store_models.CustomerOrder),
                codename="list_customerorder",
            ),
            group=Group.objects.get(name="Fulfillment"),
            grant_or_deny=False,
        )

    @pytest.mark.parametrize("denied", [False, True], ids=["no_state_rule", "list_denied_in_new"])
    def test_value_choices_follow_the_main_model_state_rules(self, authenticated_client, orders, denied):
        info.registration.get_empty_registry()
        info.register(store_serializers.CustomerOrderSerializer, CustomerOrderShippingMethodViewSet)
        if denied:
            self.deny_list_in_new(orders)

        labels = self.get_choice_labels(authenticated_client, "customerorder", "shipping_method")

        assert labels == (frozenset({"express"}) if denied else frozenset({"express", "regular"}))

    @pytest.mark.parametrize("denied", [False, True], ids=["no_state_rule", "list_denied_in_new"])
    def test_model_choices_follow_the_related_model_state_rules(self, authenticated_client, test_data, orders, denied):
        """Every order has order items, so without a state rule every order is a choice."""
        info.registration.get_empty_registry()
        info.register(store_serializers.OrderItemSerializer, OrderItemCustomerOrderViewSet)
        if denied:
            self.deny_list_in_new(orders)

        labels = self.get_choice_labels(authenticated_client, "orderitem", "customer_order")

        every_order = frozenset(str(number) for number in test_data.customer_orders)
        assert labels == (frozenset({"1004"}) if denied else every_order)
