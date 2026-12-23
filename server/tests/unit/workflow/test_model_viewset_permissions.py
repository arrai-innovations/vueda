from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.conftest import TEST_PASSWORD
from tests.conftest import response_body
from tests.store import models as store_models
from tests.store import viewsets as store_viewsets
from vueda.core.decorators import action
from vueda.core.permissions import ObjectPermissions
from vueda.workflow.models import State
from vueda.workflow.models import StatePermission
from vueda.workflow.models import Workflow


@pytest.mark.django_db(databases=("default", "db_logging"))
class TestWorkflowModelViewSetPermissions:
    @pytest.fixture
    def permission_group(self):
        group, _ = Group.objects.get_or_create(name="Issue 173 permissions")
        group.permissions.clear()
        return group

    @pytest.fixture
    def user(self, permission_group):
        user = get_user_model().objects.create_user(
            email="issue-173-user@domain.invalid",
            name="Issue 173 User",
            password=TEST_PASSWORD,
        )
        user.groups.add(permission_group)
        return user

    @pytest.fixture
    def customer(self, user):
        return store_models.Customer.objects.create(user=user)

    @pytest.fixture
    def order_state(self):
        order_state, _ = store_models.OrderState.objects.get_or_create(code="new", defaults={"name": "New"})
        return order_state

    @pytest.fixture
    def customer_order(self, customer, order_state):
        return store_models.CustomerOrder.objects.create(
            order_number=Decimal("17301"),
            customer=customer,
            order_state=order_state,
            shipping_method="free",
        )

    @pytest.fixture
    def another_order(self, customer, order_state):
        order = store_models.CustomerOrder.objects.create(
            order_number=Decimal("17302"),
            customer=customer,
            order_state=order_state,
            shipping_method="free",
        )
        object_state = order.object_state
        object_state.state = State.objects.get(workflow=order.workflow, code="packed")
        object_state.save()
        return order

    @pytest.fixture
    def workflow(self, customer_order):
        workflow = Workflow.objects.get(content_type=customer_order.get_content_type())
        StatePermission.objects.filter(state__workflow=workflow).delete()
        return workflow

    @pytest.fixture
    def content_type(self):
        return ContentType.objects.get_for_model(store_models.CustomerOrder)

    @staticmethod
    def add_state_permission(*, workflow, content_type, group, codename, state="new", grant=True):
        permission = Permission.objects.get(content_type=content_type, codename=codename)
        return StatePermission.objects.create(
            state=State.objects.get(workflow=workflow, code=state),
            permission=permission,
            group=group,
            grant_or_deny=grant,
        )

    def test_list_denies_user_when_only_unrelated_state_grant_matches_group(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )
        api_client.force_authenticate(user)

        response = api_client.get(reverse("store.customerorder-list"), format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)

    def test_list_denies_user_when_state_grant_matches_another_group(
        self, api_client, user, customer_order, workflow, content_type
    ):
        other_group = Group.objects.create(name="Issue 173 other permissions")
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=other_group,
            codename="list_customerorder",
        )
        api_client.force_authenticate(user)

        response = api_client.get(reverse("store.customerorder-list"), format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)

    def test_list_denies_user_when_only_matching_state_deny_exists(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="list_customerorder",
            grant=False,
        )
        api_client.force_authenticate(user)

        response = api_client.get(reverse("store.customerorder-list"), format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)

    def test_list_state_grant_admits_only_rows_in_granted_state(
        self, api_client, user, permission_group, customer_order, another_order, workflow, content_type
    ):
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="list_customerorder",
        )
        api_client.force_authenticate(user)

        response = api_client.get(reverse("store.customerorder-list"), format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert [result["id"] for result in response.data["results"]] == [customer_order.pk]
        assert another_order.pk not in {result["id"] for result in response.data["results"]}

    def test_list_reads_permission_names_mapping_at_call_time(
        self, settings, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        # apply_row_level_filter previously closed over PERMISSION_NAMES_MAPPING at import
        # (vueda/core/viewsets/__init__.py), so overriding "list" left the workflow
        # state-permission lookup pinned to the "list_customerorder" codename below regardless of
        # what the override requested.
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="list_customerorder",
        )
        api_client.force_authenticate(user)

        settings.PERMISSION_NAMES_MAPPING = {"list": "mutated_list"}
        response = api_client.get(reverse("store.customerorder-list"), format="json")

        # The state grant above targets "list_customerorder"; once the override maps "list" to
        # "mutated_list", apply_row_level_filter looks for a "mutated_list_customerorder" state
        # permission instead, finds none, and admits no rows.
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["results"] == []

    def test_list_state_deny_filters_row_from_user_with_model_permission(
        self, api_client, user, permission_group, customer_order, another_order, workflow, content_type
    ):
        permission_group.permissions.add(
            Permission.objects.get(content_type=content_type, codename="list_customerorder")
        )
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="list_customerorder",
            grant=False,
        )
        api_client.force_authenticate(user)

        response = api_client.get(reverse("store.customerorder-list"), format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert [result["id"] for result in response.data["results"]] == [another_order.pk]
        assert customer_order.pk not in {result["id"] for result in response.data["results"]}

    def test_list_state_deny_wins_when_user_groups_have_conflicting_rules(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        deny_group = Group.objects.create(name="Issue 173 deny permissions")
        user.groups.add(deny_group)
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="list_customerorder",
        )
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=deny_group,
            codename="list_customerorder",
            grant=False,
        )
        api_client.force_authenticate(user)

        response = api_client.get(reverse("store.customerorder-list"), format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["results"] == []

    def test_create_does_not_defer_to_matching_state_grant(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="create_customerorder",
        )
        api_client.force_authenticate(user)
        original_count = store_models.CustomerOrder.objects.count()

        response = api_client.post(
            reverse("store.customerorder-list"),
            data={
                "order_number": "17303",
                "customer": customer_order.customer.pk,
                "order_state": customer_order.order_state.pk,
                "shipping_method": "free",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)
        assert store_models.CustomerOrder.objects.count() == original_count

    def test_retrieve_defers_to_matching_state_grant(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )
        api_client.force_authenticate(user)

        response = api_client.get(
            reverse("store.customerorder-detail", kwargs={"pk": customer_order.pk}),
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response_body(response)

    def test_retrieve_matching_state_deny_overrides_model_permission(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        permission_group.permissions.add(
            Permission.objects.get(content_type=content_type, codename="read_customerorder")
        )
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
            grant=False,
        )
        api_client.force_authenticate(user)

        response = api_client.get(
            reverse("store.customerorder-detail", kwargs={"pk": customer_order.pk}),
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND, response_body(response)

    def test_history_list_defers_to_matching_state_grant(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )
        api_client.force_authenticate(user)

        response = api_client.get(
            reverse("store.customerorder-history-list", kwargs={"pk": customer_order.pk}),
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response_body(response)

    def test_history_list_denies_user_with_no_grant_and_no_model_permission(self, api_client, user, customer_order):
        api_client.force_authenticate(user)

        response = api_client.get(
            reverse("store.customerorder-history-list", kwargs={"pk": customer_order.pk}),
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)

    def test_history_list_state_deny_overrides_model_permission(
        self, api_client, user, permission_group, customer_order, workflow, content_type
    ):
        permission_group.permissions.add(
            Permission.objects.get(content_type=content_type, codename="read_customerorder")
        )
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
            grant=False,
        )
        api_client.force_authenticate(user)

        response = api_client.get(
            reverse("store.customerorder-history-list", kwargs={"pk": customer_order.pk}),
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND, response_body(response)

    def test_history_list_defers_to_a_matching_state_grant_for_a_subclass_with_its_own_workflow_object_permission_actions(  # noqa: E501
        self, user, permission_group, customer_order, workflow, content_type
    ):
        """
        A subclass declaring `workflow_object_permission_actions` for its own action must still
        reach `history_list`.
        """
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )

        class SubclassViewSet(store_viewsets.CustomerOrderViewSet):
            workflow_object_permission_actions = frozenset(("custom_object_action",))

        request = APIRequestFactory().get(f"/store/customerorders/{customer_order.pk}/history/")
        force_authenticate(request, user=user)

        response = SubclassViewSet.as_view({"get": "history_list"})(request, pk=customer_order.pk)

        assert response.status_code == status.HTTP_200_OK, response.data

    def test_history_list_defers_when_workflow_object_permission_actions_comes_from_a_mixin(
        self, user, permission_group, customer_order, workflow, content_type
    ):
        """
        A class that never declares `workflow_object_permission_actions` itself, and instead
        inherits the collection from a mixin listed ahead of the `VuedaViewSet` chain, must still
        gain `history_list`'s deferral -- not only a class that declares the attribute directly.
        """
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )

        class ActionsMixin:
            workflow_object_permission_actions = frozenset(("custom_object_action",))

        class MixedViewSet(ActionsMixin, store_viewsets.CustomerOrderViewSet):
            pass

        assert MixedViewSet.workflow_object_permission_actions == frozenset(("custom_object_action", "history_list"))

        request = APIRequestFactory().get(f"/store/customerorders/{customer_order.pk}/history/")
        force_authenticate(request, user=user)

        response = MixedViewSet.as_view({"get": "history_list"})(request, pk=customer_order.pk)

        assert response.status_code == status.HTTP_200_OK, response.data

    def test_history_list_defers_for_a_subclass_declaring_its_own_collection_alongside_a_mixin(
        self, user, permission_group, customer_order, workflow, content_type
    ):
        """
        A class that both inherits from a mixin supplying `workflow_object_permission_actions`
        *and* declares its own value must still gain `history_list`'s deferral, and its own value
        -- not the mixin's -- is what ordinary attribute lookup would have already picked.
        """
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )

        class ActionsMixin:
            workflow_object_permission_actions = frozenset(("mixin_action",))

        class MixedViewSet(ActionsMixin, store_viewsets.CustomerOrderViewSet):
            workflow_object_permission_actions = frozenset(("own_action",))

        assert MixedViewSet.workflow_object_permission_actions == frozenset(("own_action", "history_list"))
        assert "mixin_action" not in MixedViewSet.workflow_object_permission_actions

        request = APIRequestFactory().get(f"/store/customerorders/{customer_order.pk}/history/")
        force_authenticate(request, user=user)

        response = MixedViewSet.as_view({"get": "history_list"})(request, pk=customer_order.pk)

        assert response.status_code == status.HTTP_200_OK, response.data

    def test_subclass_explicitly_removing_a_parents_custom_action_from_deferral_is_preserved(
        self, user, permission_group, customer_order, workflow, content_type
    ):
        """
        A subclass that overrides a parent's custom action so it no longer performs an object
        permission check, and removes that action from `workflow_object_permission_actions` to
        match, must not have that action silently restored just because `history_list` also needs
        adding to the same collection. Restoring it would let a state grant -- which only speaks to
        an object's current state -- admit a request whose action never checks that state at all.
        """
        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )

        class ParentViewSet(store_viewsets.CustomerOrderViewSet):
            workflow_object_permission_actions = frozenset(("custom_object_action",))

            @action(detail=True, methods=["get"])
            def custom_object_action(self, request, pk=None):
                instance = self.get_object()
                return Response({"id": instance.pk})

        class ChildViewSet(ParentViewSet):
            workflow_object_permission_actions = frozenset()

            @action(detail=True, methods=["get"])
            def custom_object_action(self, request, pk=None):
                # Fetches straight from the queryset, relying on model permission alone -- no
                # object permission check, so this action must not defer to a state grant.
                instance = self.get_queryset().get(pk=pk)
                return Response({"id": instance.pk})

        assert ChildViewSet.workflow_object_permission_actions == frozenset(("history_list",))

        request = APIRequestFactory().get(f"/store/customerorders/{customer_order.pk}/custom-object-action/")
        force_authenticate(request, user=user)

        response = ChildViewSet.as_view({"get": "custom_object_action"})(request, pk=customer_order.pk)

        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data

    def test_additional_permission_class_denial_is_not_suppressed(
        self,
        api_client,
        user,
        permission_group,
        customer_order,
        workflow,
        content_type,
        monkeypatch,
    ):
        class DenyPermission(BasePermission):
            def has_permission(self, request, view):
                return False

        self.add_state_permission(
            workflow=workflow,
            content_type=content_type,
            group=permission_group,
            codename="read_customerorder",
        )
        monkeypatch.setattr(
            store_viewsets.CustomerOrderViewSet,
            "permission_classes",
            [ObjectPermissions & DenyPermission],
        )
        api_client.force_authenticate(user)

        response = api_client.get(
            reverse("store.customerorder-detail", kwargs={"pk": customer_order.pk}),
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN, response_body(response)
