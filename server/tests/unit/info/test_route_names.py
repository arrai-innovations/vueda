import pytest
from django.contrib.contenttypes.models import ContentType
from rest_framework import status

from tests.store import models as store_models
from tests.store import serializers as store_serializers
from tests.store import viewsets as store_viewsets
from vueda import info
from vueda.workflow.models import State
from vueda.workflow.models import Transition
from vueda.workflow.models import Workflow


ROUTE_NAMES_URL = "/routes/vueda.info/route_names/"


@pytest.fixture(autouse=True)
def registry():
    info.registration.get_empty_registry()
    info.register(store_serializers.CartSerializer, store_viewsets.CartViewSet)
    info.register(store_serializers.CustomerOrderSerializer, store_viewsets.CustomerOrderViewSet)
    info.register_serializer(store_serializers.ProductSerializer)
    yield
    info.registration.get_empty_registry()


@pytest.fixture
def debug(settings):
    settings.DEBUG = True


def entries_by_key(response):
    return {f"{entry['app']}.{entry['model']}": entry for entry in response.json()}


@pytest.mark.django_db
class TestRouteNames:
    def test_lists_every_action_and_transition_for_a_user_without_permissions(self, debug, client_with_permissions):
        workflow = Workflow.objects.get(content_type=ContentType.objects.get_for_model(store_models.CustomerOrder))
        # A transition with no permission rows is offered to nobody today, but a later data change can add rows.
        Transition.objects.create(
            workflow=workflow,
            code="unassigned_hold",
            name="Unassigned hold",
            target=State.objects.filter(workflow=workflow).first(),
        )

        response = client_with_permissions().get(ROUTE_NAMES_URL)

        assert response.status_code == status.HTTP_200_OK
        entries = entries_by_key(response)
        cart = entries["store.cart"]
        assert cart["transitions"] == []
        assert {"list", "create", "retrieve", "update", "partial_update", "destroy"} <= set(cart["actions"])
        assert {"dry-run-outer", "dry-run-inner", "create-order", "abandoned-carts-count"} <= set(cart["actions"])
        order = entries["store.customerorder"]
        expected_codes = sorted(workflow.transitions.values_list("code", flat=True))
        assert "unassigned_hold" in expected_codes
        assert order["transitions"] == expected_codes

    def test_model_registered_without_a_viewset_has_no_actions(self, debug, client_with_permissions):
        response = client_with_permissions().get(ROUTE_NAMES_URL)

        assert entries_by_key(response)["store.product"] == {
            "app": "store",
            "model": "product",
            "actions": [],
            "transitions": [],
        }

    def test_refuses_an_anonymous_request(self, debug, api_client):
        response = api_client.get(ROUTE_NAMES_URL)

        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    def test_not_served_when_debug_is_off(self, settings, client_with_permissions):
        settings.DEBUG = False

        response = client_with_permissions().get(ROUTE_NAMES_URL)

        assert response.status_code == status.HTTP_404_NOT_FOUND
