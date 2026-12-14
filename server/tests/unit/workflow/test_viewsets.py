from decimal import Decimal
from http import HTTPStatus
from typing import ClassVar
from unittest.mock import Mock
from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.db import OperationalError
from django.db import connection
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.urls import reverse
from rest_framework import status
from rest_framework.settings import api_settings

from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.store import models as store_models
from tests.store import serializers as store_serializers
from tests.store.viewsets import CustomerOrderViewSet
from vueda import info
from vueda.core.exceptions import VuedaValidationError
from vueda.history.revision import object_revision
from vueda.workflow.exceptions import InvalidTransitionError
from vueda.workflow.models import ObjectState
from vueda.workflow.models import State
from vueda.workflow.models import WorkflowPermission


class CustomerOrderByOrderNumberViewSet(CustomerOrderViewSet):
    """A customer order viewset whose detail URLs carry the order number instead of the primary key."""

    lookup_field = "order_number"


@pytest.mark.django_db(databases=("default", "db_logging"))
class TestWorkflowViewSet(BaseTestUserMixin):
    groups_to_create: ClassVar[dict] = {}
    users_to_create: ClassVar[dict] = {
        "workflow-user@domain.invalid": {
            "name": "Workflow User",
            "password": "password",
            "groups": ["Order Workflow Managers"],
        },
        "workflow-reader@domain.invalid": {
            "name": "Workflow Reader",
            "password": "password",
            "groups": ["Order Workflow Readers"],
        },
        "workflow-read-only@domain.invalid": {
            "name": "Workflow Read Only",
            "password": "password",
            "groups": ["Workflow Read Only"],
        },
        "customer-reader@domain.invalid": {
            "name": "Customer Reader",
            "password": "password",
            "groups": ["Customer Readers"],
        },
    }

    @pytest.fixture
    def workflow_user(self):
        return self.users["workflow-user@domain.invalid"]

    @pytest.fixture
    def workflow_reader(self):
        return self.users["workflow-reader@domain.invalid"]

    @pytest.fixture
    def workflow_read_only_user(self):
        return self.users["workflow-read-only@domain.invalid"]

    @pytest.fixture
    def customer_reader(self):
        return self.users["customer-reader@domain.invalid"]

    @property
    def groups(self):
        if hasattr(self, "_groups"):
            return self._groups

        self._groups = []
        manager_group, _ = Group.objects.get_or_create(name="Order Workflow Managers")
        # A workflow manager holds the workflow's own configured permissions, the target model's
        # read permission that object transition discovery and execution require, and
        # read_workflow. The workflow gates and the target model's gate are separate authorities,
        # so a manager needs both.
        configured_workflow_permission_ids = WorkflowPermission.objects.filter(
            workflow__content_type__app_label="store",
            workflow__content_type__model="customerorder",
        ).values_list("permission_id", flat=True)
        manager_permissions = Permission.objects.filter(
            Q(codename__in=["fulfill_orders", "read_customerorder", "read_workflow"])
            | Q(pk__in=configured_workflow_permission_ids)
        )
        manager_group.permissions.set(manager_permissions)
        self._groups.append(manager_group)

        reader_group, _ = Group.objects.get_or_create(name="Order Workflow Readers")
        reader_permissions = Permission.objects.filter(
            codename__in=["fulfill_orders", "read_workflow", "read_customerorder"]
        )
        reader_group.permissions.set(reader_permissions)
        self._groups.append(reader_group)

        read_only_group, _ = Group.objects.get_or_create(name="Workflow Read Only")
        read_only_permissions = Permission.objects.filter(codename__in=["read_workflow"])
        read_only_group.permissions.set(read_only_permissions)
        self._groups.append(read_only_group)

        customer_reader_group, _ = Group.objects.get_or_create(name="Customer Readers")
        customer_reader_permissions = Permission.objects.filter(
            codename="read_customer", content_type__app_label="store"
        )
        customer_reader_group.permissions.set(customer_reader_permissions)
        self._groups.append(customer_reader_group)
        return self._groups

    @pytest.fixture
    def order_state(self):
        order_state, _ = store_models.OrderState.objects.get_or_create(code="new", defaults={"name": "New"})
        return order_state

    @pytest.fixture
    def customer(self, workflow_user):
        return store_models.Customer.objects.create(user=workflow_user)

    @pytest.fixture
    def other_customer(self):
        user = get_user_model().objects.create(email="workflow-user2@domain.invalid", name="Workflow User 2")
        user.set_password("password")
        user.save()
        return store_models.Customer.objects.create(user=user)

    @pytest.fixture
    def customer_order(self, customer, order_state):
        return store_models.CustomerOrder.objects.create(
            order_number=Decimal("1001"),
            customer=customer,
            order_state=order_state,
            shipping_method="free",
        )

    @pytest.fixture
    def another_order(self, other_customer, order_state):
        return store_models.CustomerOrder.objects.create(
            order_number=Decimal("1002"),
            customer=other_customer,
            order_state=order_state,
            shipping_method="free",
        )

    @pytest.fixture
    def express_order(self, customer, order_state):
        # CustomerOrder.get_transition_warnings warns on any transition when shipping_method is
        # "express"; the other fixtures use "free" so existing tests stay ungated.
        return store_models.CustomerOrder.objects.create(
            order_number=Decimal("2001"),
            customer=customer,
            order_state=order_state,
            shipping_method="express",
        )

    @pytest.fixture
    def another_express_order(self, other_customer, order_state):
        return store_models.CustomerOrder.objects.create(
            order_number=Decimal("2002"),
            customer=other_customer,
            order_state=order_state,
            shipping_method="express",
        )

    def test_object_state_returns_state_when_user_has_object_read_permission(
        self, api_client, workflow_reader, customer_order, assert_matches_documented_response
    ):
        api_client.force_authenticate(workflow_reader)
        object_state_url = reverse(
            "workflow.workflow-object-state",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        response = api_client.get(object_state_url, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["state"] == {"code": "new", "name": "New"}
        assert response.data["object_state_revision"] == object_revision(customer_order.object_state)
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/object-state/{object_id}/", "get"
        )

    def test_object_state_revision_names_the_event_not_the_row(
        self, api_client, workflow_reader, workflow_user, customer_order
    ):
        """The revision must move when the state does, which the object state's own id never did."""
        api_client.force_authenticate(workflow_reader)
        object_state_url = reverse(
            "workflow.workflow-object-state",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        object_state_pk = customer_order.object_state.pk
        before = api_client.get(object_state_url, format="json").data["object_state_revision"]
        customer_order.apply_transition("pack_order", user=workflow_user)
        after = api_client.get(object_state_url, format="json").data["object_state_revision"]

        assert before.startswith("vueda_workflow.ObjectState:")
        assert before != after
        # The row keeps its id across the transition, so a revision naming the row would not have
        # moved either.
        assert customer_order.object_state.pk == object_state_pk

    def test_object_state_returns_403_without_object_read_permission(
        self, api_client, workflow_read_only_user, customer_order, assert_matches_documented_response
    ):
        api_client.force_authenticate(workflow_read_only_user)
        object_state_url = reverse(
            "workflow.workflow-object-state",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        response = api_client.get(object_state_url, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)
        assert response.data["detail"] == "You do not have permission to perform this action."
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/object-state/{object_id}/", "get"
        )

    def test_object_state_reads_permission_names_mapping_at_call_time(
        self, settings, api_client, workflow_reader, customer_order
    ):
        # object_state previously closed over PERMISSION_NAMES_MAPPING at import (vueda/workflow/
        # viewsets.py), so overriding the setting left the permission check pinned to
        # "read_customerorder" regardless of what the override requested.
        read_workflow = Permission.objects.get(codename="read_workflow")
        mutated_read_permission, _ = Permission.objects.get_or_create(
            codename="mutated_read_customerorder",
            content_type=ContentType.objects.get_for_model(store_models.CustomerOrder),
            defaults={"name": "Can mutated read customer order"},
        )
        mutated_reader = get_user_model().objects.create(
            email="workflow-mutated-reader@domain.invalid", name="Workflow Mutated Reader"
        )
        mutated_reader.set_password("password")
        mutated_reader.save()
        mutated_reader.user_permissions.add(read_workflow, mutated_read_permission)

        object_state_url = reverse(
            "workflow.workflow-object-state",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        settings.PERMISSION_NAMES_MAPPING = {"read": "mutated_read"}

        api_client.force_authenticate(workflow_reader)
        stale_permission_response = api_client.get(object_state_url, format="json")

        api_client.force_authenticate(mutated_reader)
        mutated_permission_response = api_client.get(object_state_url, format="json")

        # workflow_reader holds the stale "read_customerorder" permission, which no longer
        # satisfies the check once the override maps "read" to "mutated_read".
        assert stale_permission_response.status_code == status.HTTP_403_FORBIDDEN, response_body(
            stale_permission_response
        )
        assert mutated_permission_response.status_code == status.HTTP_200_OK, response_body(mutated_permission_response)

    def test_permitted_transitions_returns_transitions_when_user_has_workflow_permissions(
        self, api_client, workflow_reader, customer_order, assert_matches_documented_response
    ):
        workflow_permission_ids = WorkflowPermission.objects.filter(
            workflow__content_type=customer_order.get_content_type()
        ).values_list("permission_id", flat=True)
        workflow_reader.user_permissions.add(*Permission.objects.filter(pk__in=workflow_permission_ids))
        api_client.force_authenticate(workflow_reader)
        permitted_transitions_url = reverse(
            "workflow.workflow-permitted-transitions",
            kwargs={"app_label": "store", "model": "customerorder"},
        )

        response = api_client.get(permitted_transitions_url, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert isinstance(response.data, list)
        assert "pack_order" in {transition["code"] for transition in response.data}
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/permitted_transitions/", "get"
        )

    def test_permitted_transitions_returns_403_without_workflow_permissions(self, api_client, workflow_read_only_user):
        # Model-level read is the prerequisite this action checks first, so granting it here leaves
        # the workflow's own configured permissions as the only thing that can deny the request.
        workflow_read_only_user.user_permissions.add(
            Permission.objects.get(codename="read_customerorder", content_type__app_label="store")
        )
        api_client.force_authenticate(workflow_read_only_user)
        permitted_transitions_url = reverse(
            "workflow.workflow-permitted-transitions",
            kwargs={"app_label": "store", "model": "customerorder"},
        )

        response = api_client.get(permitted_transitions_url, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)
        assert "does not have workflow permissions" in response.data["detail"]

    def test_permitted_transitions_returns_403_when_workflow_has_no_permissions_configured(
        self, api_client, workflow_read_only_user, customer_order
    ):
        WorkflowPermission.objects.filter(workflow__content_type=customer_order.get_content_type()).delete()
        workflow_read_only_user.user_permissions.add(
            Permission.objects.get(codename="read_customerorder", content_type__app_label="store")
        )
        api_client.force_authenticate(workflow_read_only_user)
        permitted_transitions_url = reverse(
            "workflow.workflow-permitted-transitions",
            kwargs={"app_label": "store", "model": "customerorder"},
        )

        response = api_client.get(permitted_transitions_url, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)
        assert "does not have workflow permissions" in response.data["detail"]

    def test_permitted_transitions_returns_empty_list_for_readable_model_without_workflow(
        self, api_client, customer_reader
    ):
        api_client.force_authenticate(customer_reader)
        permitted_transitions_url = reverse(
            "workflow.workflow-permitted-transitions",
            kwargs={"app_label": "store", "model": "customer"},
        )

        response = api_client.get(permitted_transitions_url, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data == []

    def test_permitted_transitions_returns_403_for_unreadable_model_without_workflow(
        self, api_client, workflow_read_only_user
    ):
        api_client.force_authenticate(workflow_read_only_user)
        permitted_transitions_url = reverse(
            "workflow.workflow-permitted-transitions",
            kwargs={"app_label": "store", "model": "customer"},
        )

        response = api_client.get(permitted_transitions_url, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)

    @pytest.mark.parametrize("model", ["customerorder", "customer_order"])
    def test_permitted_transitions_returns_403_for_configured_workflow_without_read_workflow(
        self, api_client, customer_reader, customer_order, model
    ):
        # customer_reader can read customerorder but lacks vueda_workflow.read_workflow; the
        # missing-workflow exception must not extend to models with a configured workflow. The
        # underscore-spelled "customer_order" case guards get_workflow(), which resolves this
        # model's identity by stripping underscores -- the same normalization the object
        # permission check applies -- so both agree a workflow is configured, and neither lets
        # the alternate spelling fall into the missing-workflow exception.
        customer_reader.user_permissions.add(
            Permission.objects.get(codename="read_customerorder", content_type__app_label="store")
        )
        api_client.force_authenticate(customer_reader)
        permitted_transitions_url = reverse(
            "workflow.workflow-permitted-transitions",
            kwargs={"app_label": "store", "model": model},
        )

        response = api_client.get(permitted_transitions_url, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)
        assert response.data["detail"] == "You do not have permission to perform this action."

    def test_object_state_follows_object_read_without_read_workflow(self, api_client, customer_reader, customer_order):
        # An object's current state is that object's own data. read_workflow admits a caller to
        # workflow definitions and operations, so it is not a second gate on reading this.
        customer_reader.user_permissions.add(
            Permission.objects.get(codename="read_customerorder", content_type__app_label="store")
        )
        api_client.force_authenticate(customer_reader)
        object_state_url = reverse(
            "workflow.workflow-object-state",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        response = api_client.get(object_state_url, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["state"]["code"] == "new"

    def test_object_transitions_returns_state_scoped_transitions(
        self, api_client, workflow_user, customer_order, assert_matches_documented_response
    ):
        api_client.force_authenticate(workflow_user)
        object_transitions_url = reverse(
            "workflow.workflow-object-transitions",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        response = api_client.get(object_transitions_url, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert {transition["code"] for transition in response.data} == {
            "cancel_order",
            "hold_order",
            "pack_order",
        }
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/object-transitions/{object_id}/", "get"
        )

    def _get_valid_transitions(self, api_client, customer_order):
        return api_client.get(
            reverse("store.customerorder-detail", kwargs={"pk": customer_order.pk}),
            data={settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]: "valid_transitions"},
            format="json",
        )

    def test_object_detail_returns_named_valid_transitions(self, api_client, workflow_user, customer_order):
        api_client.force_authenticate(workflow_user)

        response = self._get_valid_transitions(api_client, customer_order)

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["valid_transitions"] == [
            {"code": "cancel_order", "name": "Cancel Order"},
            {"code": "hold_order", "name": "Hold Order"},
            {"code": "pack_order", "name": "Pack Order"},
        ]

    def test_object_detail_offers_no_transitions_the_object_transitions_endpoint_refuses(
        self, api_client, workflow_reader, customer_order
    ):
        # The reader holds the transitions' own permissions but not every configured workflow
        # permission, so object-transitions refuses them and valid_transitions must agree.
        api_client.force_authenticate(workflow_reader)

        response = self._get_valid_transitions(api_client, customer_order)
        object_transitions = api_client.get(
            reverse(
                "workflow.workflow-object-transitions",
                kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
            ),
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["valid_transitions"] == []
        assert object_transitions.status_code == status.HTTP_403_FORBIDDEN, response_body(object_transitions)

    def test_object_detail_succeeds_when_workflow_has_no_permissions(self, api_client, workflow_user, customer_order):
        WorkflowPermission.objects.filter(workflow__content_type=customer_order.get_content_type()).delete()
        api_client.force_authenticate(workflow_user)

        response = self._get_valid_transitions(api_client, customer_order)

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["valid_transitions"] == []

    def test_execute_transition_dry_run_detail_skips_lock_and_state_change(
        self, api_client, workflow_user, customer_order
    ):
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )
        with patch.object(
            store_models.CustomerOrder.objects,
            "select_for_update",
            side_effect=AssertionError("Locking should be skipped"),
        ) as lock_spy:
            response = api_client.patch(
                detail_url,
                {"transition_code": "pack_order"},
                format="json",
                HTTP_DRY_RUN="true",
            )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["new_state"]["code"] == "packed"
        assert {transition["code"] for transition in response.data["new_transitions"]} == {
            "cancel_order",
            "ship_order",
        }
        customer_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        lock_spy.assert_not_called()

    def test_execute_transition_dry_run_bulk_skips_lock_and_state_change(
        self, api_client, workflow_user, customer_order, another_order
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        with patch.object(
            store_models.CustomerOrder.objects,
            "select_for_update",
            side_effect=AssertionError("Locking should be skipped"),
        ) as lock_spy:
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
                HTTP_DRY_RUN="true",
            )
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["objects"][str(customer_order.pk)]["new_state"]["code"] == "packed"
        assert response.data["objects"][str(another_order.pk)]["new_state"]["code"] == "packed"
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        assert another_order.workflow_state.code == "new"
        lock_spy.assert_not_called()

    @pytest.fixture
    def orders_looked_up_by_order_number(self):
        """Register a canonical customer order viewset that addresses each order by its unique ``order_number``."""
        info.registration.get_empty_registry()
        info.register(store_serializers.CustomerOrderSerializer, CustomerOrderByOrderNumberViewSet)
        yield
        info.registration.get_empty_registry()

    @pytest.mark.usefixtures("orders_looked_up_by_order_number")
    def test_object_state_identifies_the_object_by_primary_key_for_a_custom_lookup(
        self, api_client, workflow_reader, customer_order
    ):
        api_client.force_authenticate(workflow_reader)

        def object_state(object_id):
            url = reverse(
                "workflow.workflow-object-state",
                kwargs={"app_label": "store", "model": "customerorder", "object_id": object_id},
            )
            return api_client.get(url, format="json")

        by_primary_key = object_state(customer_order.pk)
        by_lookup_value = object_state(str(customer_order.order_number))

        assert by_primary_key.status_code == status.HTTP_200_OK, response_body(by_primary_key)
        assert by_primary_key.data["state"] == {"code": "new", "name": "New"}
        assert by_lookup_value.status_code == status.HTTP_404_NOT_FOUND, response_body(by_lookup_value)

    def test_execute_transition_detail_commits_and_locks_without_dry_run(
        self, api_client, workflow_user, customer_order, assert_matches_documented_response
    ):
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        with patch.object(
            store_models.CustomerOrder.objects,
            "select_for_update",
            wraps=store_models.CustomerOrder.objects.select_for_update,
        ) as lock_spy:
            response = api_client.patch(detail_url, {"transition_code": "pack_order"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        customer_order.refresh_from_db()
        assert customer_order.workflow_state.code == "packed"
        assert lock_spy.call_count == 1
        assert response.data["new_state"]["code"] == "packed"
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/execute-transition/{object_id}/", "patch"
        )

    def test_execute_transition_locks_only_the_model_row_when_formatted_name_joins_a_nullable_relation(
        self, api_client, workflow_user, customer_order, monkeypatch
    ):
        # The reverse one-to-one "shipment" relation joins as an outer join on every CustomerOrder
        # query, and Postgres refuses to lock the nullable side of an outer join. No order in this
        # test has a shipment, but Postgres decides from the query, not the data.
        monkeypatch.setattr(store_models.CustomerOrder, "formatted_name_select_related", ("shipment",))
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        response = api_client.patch(detail_url, {"transition_code": "pack_order"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        customer_order.refresh_from_db()
        assert customer_order.workflow_state.code == "packed"

    def test_execute_transition_locks_only_the_model_row_when_formatted_name_lookup_joins_a_nullable_relation(
        self, api_client, workflow_user
    ):
        # Parcel's formatted_name_lookup_expression follows the reverse one-to-one "label" relation, so
        # the formatted_name annotation joins it as an outer join on every Parcel query. Postgres refuses
        # to lock the nullable side of an outer join, and it decides from the query, not the data, so
        # this parcel has a label.
        workflow_user.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="store", codename__in=["read_parcel", "update_parcel"])
        )
        user = get_user_model().objects.get(pk=workflow_user.pk)
        parcel = store_models.Parcel.objects.create(reference="P-1")
        store_models.ParcelLabel.objects.create(parcel=parcel, tracking_number="TRACK-1")
        api_client.force_authenticate(user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "parcel", "object_id": parcel.pk},
        )

        response = api_client.patch(detail_url, {"transition_code": "deliver"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["new_state"]["code"] == "delivered"
        parcel = store_models.Parcel.objects.get(pk=parcel.pk)
        assert parcel.formatted_name == "TRACK-1"
        assert parcel.workflow_state.code == "delivered"

    def test_execute_transition_detail_returns_validation_error_when_locked(
        self, api_client, workflow_user, customer_order
    ):
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )

        lock_mock = Mock()
        lock_mock.filter.return_value.first.return_value = None

        with patch.object(store_models.CustomerOrder.objects, "select_for_update", return_value=lock_mock):
            response = api_client.patch(detail_url, {"transition_code": "pack_order"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert (
            str(response.data[api_settings.NON_FIELD_ERRORS_KEY][0])
            == "This object cannot be updated right now. Please try again."
        )
        customer_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"

    def test_execute_transition_bulk_commits_and_locks_without_dry_run(
        self, api_client, workflow_user, customer_order, another_order, assert_matches_documented_response
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        with patch.object(
            store_models.CustomerOrder.objects,
            "select_for_update",
            wraps=store_models.CustomerOrder.objects.select_for_update,
        ) as lock_spy:
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "packed"
        assert another_order.workflow_state.code == "packed"
        called_times = 2
        assert lock_spy.call_count == called_times
        assert response.data["target_state"] == {"code": "packed", "name": "Packed"}
        assert response.data["objects"][str(customer_order.pk)]["state"] == {"code": "new", "name": "New"}
        assert response.data["objects"][str(customer_order.pk)]["new_state"]["code"] == "packed"
        assert response.data["objects"][str(another_order.pk)]["new_state"]["code"] == "packed"
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/execute-transition/", "patch"
        )

    def test_execute_transition_bulk_returns_validation_error_when_locked(
        self, api_client, workflow_user, customer_order, another_order, assert_matches_documented_response
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        lock_mock = Mock()
        lock_mock.filter.return_value.first.return_value = None

        with patch.object(store_models.CustomerOrder.objects, "select_for_update", return_value=lock_mock):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        message = "This object cannot be updated right now. Please try again."

        objects = response.data["objects"]
        assert [str(err) for err in objects[str(customer_order.pk)]["errors"]] == [message]
        assert [str(err) for err in objects[str(another_order.pk)]["errors"]] == [message]
        # A held lock is temporary, so the client keeps the object in the next attempt instead of skipping it.
        assert objects[str(customer_order.pk)]["locked"] is True
        assert objects[str(another_order.pk)]["locked"] is True
        assert "already_in_target_state" not in objects[str(customer_order.pk)]
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/execute-transition/", "patch"
        )
        # No object moved, so the 400 reports no new state and nothing was written.
        assert all("new_state" not in entry for entry in objects.values())
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        assert another_order.workflow_state.code == "new"

    def test_execute_transition_bulk_marks_no_lock_for_an_object_deleted_before_its_lock(
        self, api_client, workflow_user, customer_order, another_order
    ):
        # The locked query also finds nothing for a deleted row. Retrying a deleted row can never succeed, so the
        # page has to skip it, and only a held lock gets the marker that keeps an object in the next confirm.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        select_for_update = store_models.CustomerOrder.objects.select_for_update

        def delete_then_lock(*args, **kwargs):
            store_models.CustomerOrder.objects.filter(pk=customer_order.pk).delete()
            return select_for_update(*args, **kwargs)

        with patch.object(store_models.CustomerOrder.objects, "select_for_update", side_effect=delete_then_lock):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_207_MULTI_STATUS, response_body(response)
        entry = response.data["objects"][str(customer_order.pk)]
        assert [str(err) for err in entry["errors"]] == ["This object no longer exists."]
        assert "locked" not in entry

    def test_execute_transition_bulk_marks_no_lock_for_a_project_error_with_a_locked_code(
        self, api_client, workflow_user, customer_order
    ):
        # Only the row-lock miss is retryable. A project's own error is a refusal, whatever code it carries.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        def refuse(instance, transition, user=None, dry_run=False):
            raise VuedaValidationError("The period is locked.", code="locked")

        with patch.object(store_models.CustomerOrder, "on_transition", refuse):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        entry = response.data["objects"][str(customer_order.pk)]
        assert [str(err) for err in entry["errors"]] == ["The period is locked."]
        assert "locked" not in entry

    def test_execute_transition_bulk_rolls_back_only_an_object_refused_under_its_lock(
        self, api_client, workflow_user, customer_order, another_order, assert_matches_documented_response
    ):
        # The first check passes for every object. The recheck under the row lock refuses only customer_order.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        check_transition = store_models.CustomerOrder.check_transition
        checked = []

        def refuse_customer_order_under_lock(instance, transition_code, user=None):
            if instance.pk == customer_order.pk and instance.pk in checked:
                raise InvalidTransitionError("Pack Order is not available right now.")
            checked.append(instance.pk)
            return check_transition(instance, transition_code, user)

        with patch.object(store_models.CustomerOrder, "check_transition", refuse_customer_order_under_lock):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_207_MULTI_STATUS, response_body(response)
        objects = response.data["objects"]
        refused = objects[str(customer_order.pk)]
        assert [str(err) for err in refused["errors"]] == ["Pack Order is not available right now."]
        assert "new_state" not in refused
        assert "locked" not in refused
        assert objects[str(another_order.pk)]["new_state"]["code"] == "packed"
        assert "errors" not in objects[str(another_order.pk)]
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        assert another_order.workflow_state.code == "packed"
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/execute-transition/", "patch"
        )

    def test_execute_transition_bulk_rolls_back_only_the_object_whose_hook_refuses(
        self, api_client, workflow_user, customer_order, another_order, django_capture_on_commit_callbacks
    ):
        # The refused object comes first, so the objects after it still move and keep their callbacks.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        sent = []

        def send_then_maybe_refuse(instance, transition, user=None, dry_run=False):
            transaction.on_commit(lambda: sent.append(instance.pk))
            if instance.pk == customer_order.pk:
                raise VuedaValidationError("The period is closed.")

        with (
            patch.object(store_models.CustomerOrder, "on_transition", send_then_maybe_refuse),
            django_capture_on_commit_callbacks(execute=True),
        ):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_207_MULTI_STATUS, response_body(response)
        refused = response.data["objects"][str(customer_order.pk)]
        assert [str(err) for err in refused["errors"]] == ["The period is closed."]
        assert "new_state" not in refused
        assert response.data["objects"][str(another_order.pk)]["new_state"]["code"] == "packed"
        # The refused object's savepoint rolled back its callback with its state change.
        assert sent == [another_order.pk]
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        assert another_order.workflow_state.code == "packed"

    @pytest.mark.parametrize("sqlstate", ["serialization_failure", "deadlock_detected", "lock_not_available"])
    def test_execute_transition_bulk_rolls_back_only_the_object_whose_write_fails_in_the_database(
        self, api_client, workflow_user, customer_order, another_order, sqlstate
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        def fail_in_the_database(instance, transition, user=None, dry_run=False):
            if instance.pk == another_order.pk:
                with connection.cursor() as cursor:
                    cursor.execute(f"DO $$ BEGIN RAISE EXCEPTION 'retry me' USING ERRCODE = '{sqlstate}'; END $$")

        with (
            patch.object(store_models.CustomerOrder, "on_transition", fail_in_the_database),
            patch("vueda.workflow.viewsets._capture_unhandled_exception") as capture,
        ):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_207_MULTI_STATUS, response_body(response)
        failed = response.data["objects"][str(another_order.pk)]
        assert [str(err) for err in failed["errors"]] == ["This object could not be updated. Please try again."]
        assert "new_state" not in failed
        assert response.data["objects"][str(customer_order.pk)]["new_state"]["code"] == "packed"
        capture.assert_called_once()
        assert isinstance(capture.call_args.args[0], OperationalError)
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "packed"
        assert another_order.workflow_state.code == "new"

    def test_execute_transition_bulk_rolls_back_every_object_when_a_write_fails_in_the_database_for_good(
        self, api_client, workflow_user, customer_order, another_order
    ):
        # Another attempt cannot avoid an error in the write itself, so it stays a 500 and the request transaction
        # undoes every write.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        def divide_by_zero(instance, transition, user=None, dry_run=False):
            if instance.pk == another_order.pk:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1 / 0")

        with patch.object(store_models.CustomerOrder, "on_transition", divide_by_zero):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR, response_body(response)
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        assert another_order.workflow_state.code == "new"

    def test_execute_transition_bulk_rolls_back_every_object_when_a_hook_raises_another_error(
        self, api_client, workflow_user, customer_order, another_order
    ):
        # A programming error in a hook stays a 500, and the request transaction undoes every write.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        def crash_on_another_order(instance, transition, user=None, dry_run=False):
            if instance.pk == another_order.pk:
                raise RuntimeError("hook bug")

        with patch.object(store_models.CustomerOrder, "on_transition", crash_on_another_order):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR, response_body(response)
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        assert another_order.workflow_state.code == "new"

    def test_execute_transition_bulk_answers_404_for_a_hook_that_raises_http404(
        self, api_client, workflow_user, customer_order, another_order
    ):
        # Only the permission recheck under the lock becomes a refusal. A hook's own 404 answers for the whole
        # request, and the request transaction undoes every write.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        def not_found_on_another_order(instance, transition, user=None, dry_run=False):
            if instance.pk == another_order.pk:
                raise Http404("No related invoice.")

        with patch.object(store_models.CustomerOrder, "on_transition", not_found_on_another_order):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_404_NOT_FOUND, response_body(response)
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"
        assert another_order.workflow_state.code == "new"

    def test_execute_transition_bulk_preflight_refusal_runs_no_hook(
        self, api_client, workflow_user, customer_order, another_order
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        another_order.apply_transition("pack_order")
        hook = Mock()

        with patch.object(store_models.CustomerOrder, "on_transition", hook):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        hook.assert_not_called()
        customer_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"

    @pytest.mark.parametrize("dry_run", [False, True], ids=["confirm", "dry_run"])
    def test_execute_transition_bulk_dry_run_reports_a_write_failure_as_a_confirm_does(
        self, api_client, workflow_user, customer_order, another_order, dry_run
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        def refuse_customer_order(instance, transition, user=None, dry_run=False):
            if instance.pk == customer_order.pk:
                raise VuedaValidationError("The period is closed.")

        with patch.object(store_models.CustomerOrder, "on_transition", refuse_customer_order):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
                format="json",
                **({"HTTP_DRY_RUN": "true"} if dry_run else {}),
            )

        assert response.status_code == status.HTTP_207_MULTI_STATUS, response_body(response)
        objects = response.data["objects"]
        assert [str(err) for err in objects[str(customer_order.pk)]["errors"]] == ["The period is closed."]
        assert objects[str(another_order.pk)]["new_state"]["code"] == "packed"
        another_order.refresh_from_db()
        assert another_order.workflow_state.code == ("new" if dry_run else "packed")

    def test_execute_transition_bulk_returns_validation_error_when_object_ids_not_a_list(
        self, api_client, workflow_user
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": "not-a-list"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert "object_ids" in response.data

    @pytest.mark.parametrize("body", [{}, {"transition_code": ""}, {"transition_code": ["pack_order"]}])
    def test_execute_transition_returns_validation_error_without_transition_code(
        self, api_client, workflow_user, customer_order, body
    ):
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )
        response = api_client.patch(detail_url, body, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["transition_code"] == ["This field is required."]

    def test_execute_transition_detail_returns_validation_error_for_unknown_transition_code(
        self, api_client, workflow_user, customer_order
    ):
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": customer_order.pk},
        )
        response = api_client.patch(detail_url, {"transition_code": "no_such_transition"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert "'no_such_transition' does not exist" in str(response.data[api_settings.NON_FIELD_ERRORS_KEY][0])
        customer_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"

    def test_execute_transition_bulk_returns_validation_error_for_unknown_transition_code(
        self, api_client, workflow_user, customer_order, another_order
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        response = api_client.patch(
            bulk_url,
            {"transition_code": "no_such_transition", "object_ids": [customer_order.pk, another_order.pk]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["transition_code"] == [
            "Transition 'no_such_transition' does not exist for workflow 'order_fulfillment'."
        ]

    def test_execute_transition_single_is_gated_then_applies_on_acknowledgement(
        self, api_client, workflow_user, express_order
    ):
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": express_order.pk},
        )

        gated = api_client.patch(detail_url, {"transition_code": "pack_order"}, format="json")

        assert gated.status_code == HTTPStatus.CONFLICT, response_body(gated)
        assert gated.data["confirmation_required"] is True
        assert gated.data["warnings"] == {
            "non_field_errors": [
                f"Order {express_order.order_number} ships express; Pack Order needs a fulfillment double-check."
            ]
        }
        assert gated.data["digest"]
        express_order.refresh_from_db()
        assert express_order.workflow_state.code == "new"  # no mutation happened

        confirmed = api_client.patch(
            detail_url,
            {"transition_code": "pack_order"},
            format="json",
            HTTP_ACKNOWLEDGE_WARNINGS=gated.data["digest"],
        )

        assert confirmed.status_code == HTTPStatus.OK, response_body(confirmed)
        assert confirmed.data["new_state"]["code"] == "packed"
        express_order.refresh_from_db()
        assert express_order.workflow_state.code == "packed"

    def test_execute_transition_single_stale_digest_re_prompts_with_current_warnings(
        self, api_client, workflow_user, express_order
    ):
        api_client.force_authenticate(workflow_user)
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={"app_label": "store", "model": "customerorder", "object_id": express_order.pk},
        )

        response = api_client.patch(
            detail_url,
            {"transition_code": "pack_order"},
            format="json",
            HTTP_ACKNOWLEDGE_WARNINGS="not-the-right-digest",
        )

        assert response.status_code == HTTPStatus.CONFLICT, response_body(response)
        assert response.data["warnings"] == {
            "non_field_errors": [
                f"Order {express_order.order_number} ships express; Pack Order needs a fulfillment double-check."
            ]
        }
        assert response.data["digest"]
        express_order.refresh_from_db()
        assert express_order.workflow_state.code == "new"

    def test_execute_transition_bulk_is_gated_with_one_aggregate_digest_then_applies_on_acknowledgement(
        self, api_client, workflow_user, express_order, another_express_order
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        payload = {"transition_code": "pack_order", "object_ids": [express_order.pk, another_express_order.pk]}

        gated = api_client.patch(bulk_url, payload, format="json")

        assert gated.status_code == HTTPStatus.CONFLICT, response_body(gated)
        assert gated.data["warnings"] == {
            str(express_order.pk): {
                "non_field_errors": [
                    f"Order {express_order.order_number} ships express; Pack Order needs a fulfillment double-check."
                ]
            },
            str(another_express_order.pk): {
                "non_field_errors": [
                    f"Order {another_express_order.order_number} ships express; Pack Order needs a fulfillment "
                    "double-check."
                ]
            },
        }
        assert gated.data["target_state"] == {"code": "packed", "name": "Packed"}
        assert gated.data["objects"] == {
            str(express_order.pk): {"state": {"code": "new", "name": "New"}},
            str(another_express_order.pk): {"state": {"code": "new", "name": "New"}},
        }
        express_order.refresh_from_db()
        another_express_order.refresh_from_db()
        # No partial writes: neither instance transitioned before acknowledgement.
        assert express_order.workflow_state.code == "new"
        assert another_express_order.workflow_state.code == "new"

        confirmed = api_client.patch(bulk_url, payload, format="json", HTTP_ACKNOWLEDGE_WARNINGS=gated.data["digest"])

        assert confirmed.status_code == HTTPStatus.OK, response_body(confirmed)
        express_order.refresh_from_db()
        another_express_order.refresh_from_db()
        assert express_order.workflow_state.code == "packed"
        assert another_express_order.workflow_state.code == "packed"

    def test_execute_transition_bulk_missing_object_id_takes_precedence_over_warnings(
        self, api_client, workflow_user, express_order, another_express_order
    ):
        # A missing object_id in the batch is reported (and stops the bulk write) the same way it
        # was before warnings existed, without ever exposing the warnings gate.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        missing_pk = another_express_order.pk + 1000

        response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": [express_order.pk, missing_pk]},
            format="json",
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        express_order.refresh_from_db()
        assert express_order.workflow_state.code == "new"

    def test_execute_transition_bulk_accepts_mixed_int_and_string_object_ids(
        self, api_client, workflow_user, express_order, another_express_order
    ):
        # object_ids is client-supplied JSON and may mix numeric and string types for the same
        # request (e.g. [5, "12"]). Warnings are keyed by the resolved instance's own pk (always
        # str), not the raw request value.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        payload = {
            "transition_code": "pack_order",
            "object_ids": [express_order.pk, str(another_express_order.pk)],
        }

        gated = api_client.patch(bulk_url, payload, format="json")

        assert gated.status_code == HTTPStatus.CONFLICT, response_body(gated)
        assert gated.data["digest"]
        express_order.refresh_from_db()
        another_express_order.refresh_from_db()
        assert express_order.workflow_state.code == "new"
        assert another_express_order.workflow_state.code == "new"

        confirmed = api_client.patch(bulk_url, payload, format="json", HTTP_ACKNOWLEDGE_WARNINGS=gated.data["digest"])

        assert confirmed.status_code == HTTPStatus.OK, response_body(confirmed)
        express_order.refresh_from_db()
        another_express_order.refresh_from_db()
        assert express_order.workflow_state.code == "packed"
        assert another_express_order.workflow_state.code == "packed"

    def test_execute_transition_bulk_digest_is_stable_across_object_id_types(
        self, api_client, workflow_user, express_order, another_express_order
    ):
        # The same logical batch, submitted once with int object_ids and once with string
        # object_ids, must gate with the same digest. Keying warnings by the raw request value
        # would sort int keys numerically and string keys lexicographically, changing the digest
        # for identical warning content depending on which JSON type the client happened to send.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        int_ids_response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": [express_order.pk, another_express_order.pk]},
            format="json",
        )
        str_ids_response = api_client.patch(
            bulk_url,
            {
                "transition_code": "pack_order",
                "object_ids": [str(another_express_order.pk), str(express_order.pk)],
            },
            format="json",
        )

        assert int_ids_response.status_code == HTTPStatus.CONFLICT, response_body(int_ids_response)
        assert str_ids_response.status_code == HTTPStatus.CONFLICT, response_body(str_ids_response)
        assert int_ids_response.data["digest"] == str_ids_response.data["digest"]

    def test_execute_transition_bulk_aggregates_pre_check_errors_for_every_failing_instance(
        self, api_client, workflow_user, customer_order, another_order
    ):
        # Both instances fail the pre-check loop (pack_order is not available from "shipped"), not
        # just one, so the aggregation contract must report every failing object_id -- not stop at
        # the first -- and the batch must write nothing for either instance.
        api_client.force_authenticate(workflow_user)
        shipped_state = State.objects.get(code="shipped", workflow__code="order_fulfillment")
        for order in (customer_order, another_order):
            object_state = order.object_state
            object_state.state = shipped_state
            object_state.save()

        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        message = "Pack Order is not available from the Shipped state."
        assert response.data["objects"][str(customer_order.pk)]["errors"] == [message]
        assert response.data["objects"][str(another_order.pk)]["errors"] == [message]
        customer_order.refresh_from_db()
        another_order.refresh_from_db()
        assert customer_order.workflow_state.code == "shipped"
        assert another_order.workflow_state.code == "shipped"

    def test_execute_transition_bulk_reports_each_state_and_refusal_in_one_response(
        self, api_client, workflow_user, customer_order, another_order, assert_matches_documented_response
    ):
        # A confirmation page reads the target state, every object's current state, and the refused
        # objects' reasons from the dry run that it runs when it opens.
        api_client.force_authenticate(workflow_user)
        shipped_state = State.objects.get(code="shipped", workflow__code="order_fulfillment")
        object_state = another_order.object_state
        object_state.state = shipped_state
        object_state.save()
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
            format="json",
            HTTP_DRY_RUN="true",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["target_state"] == {"code": "packed", "name": "Packed"}
        assert response.data["objects"] == {
            str(customer_order.pk): {"state": {"code": "new", "name": "New"}},
            str(another_order.pk): {
                "state": {"code": "shipped", "name": "Shipped"},
                "errors": ["Pack Order is not available from the Shipped state."],
            },
        }
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/execute-transition/", "patch"
        )
        customer_order.refresh_from_db()
        assert customer_order.workflow_state.code == "new"

    def test_execute_transition_bulk_marks_an_object_already_in_the_target_state(
        self, api_client, workflow_user, customer_order, another_order, assert_matches_documented_response
    ):
        # A confirmation page skips an object that already sits in the target state, and reports every
        # other refused object as blocked. Only the server's marker tells the two apart.
        api_client.force_authenticate(workflow_user)
        for order, state_code in ((customer_order, "packed"), (another_order, "shipped")):
            object_state = order.object_state
            object_state.state = State.objects.get(code=state_code, workflow__code="order_fulfillment")
            object_state.save()
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
            format="json",
            HTTP_DRY_RUN="true",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["objects"] == {
            str(customer_order.pk): {
                "state": {"code": "packed", "name": "Packed"},
                "errors": ["Already in the Packed state."],
                "already_in_target_state": True,
            },
            str(another_order.pk): {
                "state": {"code": "shipped", "name": "Shipped"},
                "errors": ["Pack Order is not available from the Shipped state."],
            },
        }
        assert_matches_documented_response(
            response, "/vueda.workflow/workflows/{app_label}/{model}/execute-transition/", "patch"
        )

    def test_execute_transition_bulk_marks_an_object_that_reached_the_target_state_before_its_lock(
        self, api_client, workflow_user, customer_order
    ):
        # The write loop checks each object again under its row lock. An object that another request
        # moved to the target state in between gets the same marker as one refused before the write.
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )
        check_transition = store_models.CustomerOrder.check_transition
        packed_state = State.objects.get(code="packed", workflow__code="order_fulfillment")
        calls = []

        def move_to_target_after_first_check(instance, transition_code, user=None):
            if calls:
                ObjectState.objects.filter(pk=instance.object_state.pk).update(state=packed_state)
            calls.append(transition_code)
            return check_transition(instance, transition_code, user)

        with patch.object(store_models.CustomerOrder, "check_transition", move_to_target_after_first_check):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk]},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        entry = response.data["objects"][str(customer_order.pk)]
        assert entry["errors"] == ["Already in the Packed state."]
        assert entry["already_in_target_state"] is True

    def test_execute_transition_bulk_reports_the_allow_transition_message(
        self, api_client, workflow_user, customer_order
    ):
        api_client.force_authenticate(workflow_user)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        with patch.object(store_models.CustomerOrder, "allow_transition", return_value="Payment has not cleared."):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk]},
                format="json",
                HTTP_DRY_RUN="true",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["objects"][str(customer_order.pk)]["errors"] == ["Payment has not cleared."]

    def test_execute_transition_bulk_reports_the_allow_transition_message_in_the_target_state(
        self, api_client, workflow_user, customer_order
    ):
        # A hook's reason reaches the page as a refusal, so the entry holds no marker that would skip it quietly.
        api_client.force_authenticate(workflow_user)
        object_state = customer_order.object_state
        object_state.state = State.objects.get(code="packed", workflow__code="order_fulfillment")
        object_state.save()
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        with patch.object(store_models.CustomerOrder, "allow_transition", return_value="Payment has not cleared."):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk]},
                format="json",
                HTTP_DRY_RUN="true",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        entry = response.data["objects"][str(customer_order.pk)]
        assert entry["errors"] == ["Payment has not cleared."]
        assert "already_in_target_state" not in entry

    @pytest.mark.parametrize(
        ("hook_result", "message"),
        (
            ("Credit hold.", "Credit hold."),
            (False, "Pack Order is not available for an object with no state."),
        ),
    )
    def test_execute_transition_bulk_refuses_an_object_without_a_state(
        self, api_client, workflow_user, customer_order, hook_result, message
    ):
        api_client.force_authenticate(workflow_user)
        ObjectState.objects.filter(pk=customer_order.object_state.pk).delete()
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        with patch.object(store_models.CustomerOrder, "allow_transition", return_value=hook_result):
            response = api_client.patch(
                bulk_url,
                {"transition_code": "pack_order", "object_ids": [customer_order.pk]},
                format="json",
                HTTP_DRY_RUN="true",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["objects"][str(customer_order.pk)] == {"state": None, "errors": [message]}

    def test_execute_transition_bulk_reports_a_missing_workflow_permission_for_each_object(
        self, api_client, workflow_reader, customer_order, another_order
    ):
        # The reader holds fulfill_orders but not the workflow's configured permissions. The run
        # reports that refusal under each object, beside the object's state.
        api_client.force_authenticate(workflow_reader)
        bulk_url = reverse(
            "workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"}
        )

        response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": [customer_order.pk, another_order.pk]},
            format="json",
            HTTP_DRY_RUN="true",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        for entry in response.data["objects"].values():
            assert entry["state"] == {"code": "new", "name": "New"}
            assert "does not have permission for workflow 'order_fulfillment'" in str(entry["errors"][0])
