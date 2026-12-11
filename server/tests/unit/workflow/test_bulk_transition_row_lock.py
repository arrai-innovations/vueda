"""A bulk transition while a second connection holds one object's row lock.

The second connection must see the objects, so the test commits them and runs as a transactional test.
"""

import threading
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from rest_framework import status

from tests.conftest import response_body
from tests.store import models as store_models
from vueda.workflow.models import WorkflowPermission


HOLD_LIMIT_SECONDS = 5


class RowLockHolder:
    """Hold a customer order's row lock from a second connection, in a thread, until ``finish`` is called."""

    def __init__(self, pk):
        self.pk = pk
        self.held = threading.Event()
        self.released = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self):
        self.thread.start()
        assert self.held.wait(HOLD_LIMIT_SECONDS), "the holder did not take the row lock"
        if self.error:
            raise self.error
        return self

    def __exit__(self, *exc_info):
        self.released.set()
        self.thread.join(HOLD_LIMIT_SECONDS * 2)
        if self.error:
            raise self.error

    def _run(self):
        try:
            with transaction.atomic():
                store_models.CustomerOrder.objects.select_for_update(of=("self",)).filter(pk=self.pk).get()
                self.held.set()
                self.released.wait(HOLD_LIMIT_SECONDS)
        except BaseException as exc:
            self.error = exc
            self.held.set()
        finally:
            connection.close()


@pytest.fixture
def fulfiller():
    """A user who holds only the permissions that a pack_order request needs."""
    user = get_user_model().objects.create(email="fulfiller@domain.invalid", name="Fulfiller")
    configured = WorkflowPermission.objects.filter(
        workflow__content_type__app_label="store", workflow__content_type__model="customerorder"
    ).values_list("permission_id", flat=True)
    user.user_permissions.set(
        Permission.objects.filter(
            Q(codename__in=["fulfill_orders", "read_customerorder", "read_workflow"]) | Q(pk__in=configured)
        )
    )
    return get_user_model().objects.get(pk=user.pk)


@pytest.fixture
def orders(fulfiller):
    customer = store_models.Customer.objects.create(user=fulfiller)
    order_state, _ = store_models.OrderState.objects.get_or_create(code="new", defaults={"name": "New"})
    return [
        store_models.CustomerOrder.objects.create(
            order_number=Decimal(number), customer=customer, order_state=order_state, shipping_method="free"
        )
        for number in ("1001", "1002")
    ]


@pytest.mark.django_db(transaction=True, databases=("default", "db_logging"))
def test_bulk_transition_commits_the_other_objects_while_one_row_lock_is_held(api_client, fulfiller, orders):
    locked_order, free_order = orders
    api_client.force_authenticate(fulfiller)
    bulk_url = reverse("workflow.workflow-execute-transition", kwargs={"app_label": "store", "model": "customerorder"})

    with RowLockHolder(locked_order.pk):
        response = api_client.patch(
            bulk_url,
            {"transition_code": "pack_order", "object_ids": [locked_order.pk, free_order.pk]},
            format="json",
        )

    assert response.status_code == status.HTTP_207_MULTI_STATUS, response_body(response)
    locked_entry = response.data["objects"][str(locked_order.pk)]
    assert [str(err) for err in locked_entry["errors"]] == [
        "This object cannot be updated right now. Please try again."
    ]
    assert locked_entry["locked"] is True
    assert "new_state" not in locked_entry
    assert response.data["objects"][str(free_order.pk)]["new_state"]["code"] == "packed"
    locked_order.refresh_from_db()
    free_order.refresh_from_db()
    assert locked_order.workflow_state.code == "new"
    assert free_order.workflow_state.code == "packed"
