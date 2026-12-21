"""Workflow on models whose primary key is text, a UUID, a composite, or an integer that is not named ``id``.

``ObjectState.object_id`` holds the text that ``serialized_pk`` returns for the object. Each test runs once for
each model in ``tests.workflow_keys``. The text key holds a ``.``, which every workflow route accepts.
"""

import itertools
import uuid
from http import HTTPStatus

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.db.models import prefetch_related_objects
from django.db.models.signals import post_init
from django.urls import reverse

from tests.conftest import response_body
from tests.workflow_keys import models as key_models
from vueda.core.utils import serialized_pk
from vueda.workflow.models import ObjectState
from vueda.workflow.models import ObjectStateEvent
from vueda.workflow.models import State
from vueda.workflow.models import StatePermission
from vueda.workflow.relations import object_key_text


NUMBERS = itertools.count(1)


def create_integer_key_ticket():
    return key_models.IntegerKeyTicket.objects.create(name=f"Integer {next(NUMBERS)}")


def create_text_key_ticket():
    number = next(NUMBERS)
    return key_models.TextKeyTicket.objects.create(code=f"v1.{number}", name=f"Text {number}")


def create_uuid_key_ticket():
    return key_models.UUIDKeyTicket.objects.create(id=uuid.uuid4(), name=f"UUID {next(NUMBERS)}")


def create_composite_key_ticket():
    number = next(NUMBERS)
    return key_models.CompositeKeyTicket.objects.create(batch="A-1", number=number, name=f"Composite {number}")


@pytest.fixture(
    params=[
        create_integer_key_ticket,
        create_text_key_ticket,
        create_uuid_key_ticket,
        create_composite_key_ticket,
    ],
    ids=["integer-not-named-id", "text", "uuid", "composite"],
)
def create_ticket(request):
    """Return a function that creates an object of one of the ``tests.workflow_keys`` models."""
    return request.param


def model_name(ticket):
    return type(ticket)._meta.model_name


def state_of(ticket, code):
    return State.objects.get(workflow__content_type__model=model_name(ticket), code=f"{model_name(ticket)}_{code}")


def route_kwargs(ticket):
    return {"app_label": "workflow_keys", "model": model_name(ticket), "object_id": serialized_pk(ticket)}


@pytest.fixture
def workflow_user(db):
    """Return a function that creates a user who may read and transition objects of the model of ``ticket``."""

    def create(ticket):
        content_type = ContentType.objects.get_for_model(type(ticket))
        user = get_user_model().objects.create_user(
            email=f"workflow-keys-{next(NUMBERS)}@domain.invalid", name="Workflow keys user"
        )
        user.user_permissions.add(
            Permission.objects.get(content_type__app_label="vueda_workflow", codename="read_workflow"),
            *Permission.objects.filter(
                content_type=content_type,
                codename__in=[f"{action}_{model_name(ticket)}" for action in ("list", "read", "update")],
            ),
        )
        return user

    return create


@pytest.mark.django_db
class TestObjectState:
    def test_saving_an_object_gives_it_the_initial_state_under_its_key_text(self, create_ticket):
        ticket = create_ticket()

        object_state = ObjectState.objects.get(workflow__content_type__model=model_name(ticket))
        assert object_state.object_id == serialized_pk(ticket)
        assert ticket.object_state == object_state
        assert ticket.workflow_state == state_of(ticket, "open")

    def test_a_transition_moves_the_object_and_its_history_records_the_key_text(self, create_ticket):
        ticket = create_ticket()

        ticket.fast_transition(f"{model_name(ticket)}_close")

        assert ticket.workflow_state == state_of(ticket, "closed")
        assert list(
            ObjectStateEvent.objects.filter(pgh_obj_id=ticket.object_state.pk).values_list("object_id", "pgh_label")
        ) == [(serialized_pk(ticket), "insert"), (serialized_pk(ticket), "update")]

    def test_queries_through_object_states_proxy_find_the_object(self, create_ticket):
        model = type(create_ticket())
        closed_ticket = create_ticket()
        closed_ticket.fast_transition(f"{model_name(closed_ticket)}_close")
        closed = state_of(closed_ticket, "closed")

        assert list(model.objects.filter(object_states_proxy__state=closed)) == [closed_ticket]
        assert closed_ticket not in model.objects.exclude(object_states_proxy__state=closed)
        assert model.objects.exclude(object_states_proxy__state=closed).count() == 1
        assert [proxy.state for proxy in closed_ticket.object_states_proxy.all()] == [closed]
        prefetched = model.objects.prefetch_related("object_states_proxy").get(pk=closed_ticket.pk)
        assert [proxy.state for proxy in prefetched.object_states_proxy.all()] == [closed]

    def test_available_transitions_for_accepts_objects_and_primary_keys(self, create_ticket):
        ticket = create_ticket()
        model = type(ticket)
        close = f"{model_name(ticket)}_close"

        assert list(model.available_transitions_for([ticket]).values_list("code", flat=True)) == [close]
        assert list(model.available_transitions_for([ticket.pk]).values_list("code", flat=True)) == [close]
        assert list(model.available_transitions_for([serialized_pk(ticket)]).values_list("code", flat=True)) == [close]

    def test_available_transitions_for_converts_each_part_of_a_composite_key_tuple(self):
        ticket = create_composite_key_ticket()

        # The number arrives as text with a leading zero, as a form or URL can send it.
        transitions = key_models.CompositeKeyTicket.available_transitions_for([(ticket.batch, f"0{ticket.number}")])

        assert list(transitions.values_list("code", flat=True)) == ["compositekeyticket_close"]

    def test_a_state_proxy_row_finds_its_object(self, create_ticket):
        ticket = create_ticket()

        proxy = ticket.object_states_proxy.get()

        assert proxy.object == ticket
        assert str(proxy) == f"workflow: {proxy.workflow}, object:{ticket}, state:{proxy.state}"

    @pytest.mark.parametrize(
        "model, fields",
        [
            (key_models.IntegerKeyTicket, {"number": "007"}),
            (key_models.UUIDKeyTicket, {"id": "A0EEBC99-9C0B-4EF8-BB6D-6BB9BD380A11"}),
            (key_models.CompositeKeyTicket, {"batch": "A-1", "number": "042"}),
        ],
        ids=["integer-with-leading-zeros", "upper-case-uuid", "composite-with-leading-zeros"],
    )
    def test_a_key_set_in_another_form_keeps_the_state_under_the_stored_text(self, model, fields):
        # Django saves each of these keys in its stored form, but the instance keeps the value as it was set.
        ticket = model.objects.create(name="Set in another form", **fields)
        stored = model.objects.get(pk=ticket.pk)

        ticket.fast_transition(f"{model_name(ticket)}_close")

        assert ObjectState.objects.get(workflow__content_type__model=model_name(ticket)).object_id == (
            serialized_pk(stored)
        )
        assert stored.workflow_state == state_of(stored, "closed")

    def test_a_prefetch_across_models_gives_each_object_its_own_state(self):
        integer_ticket = create_integer_key_ticket()
        # The same key text as the integer ticket, so only the content type tells their states apart.
        text_ticket = key_models.TextKeyTicket.objects.create(code=str(integer_ticket.pk), name="Same key text")
        text_ticket.fast_transition("textkeyticket_close")
        composite_ticket = create_composite_key_ticket()
        tickets = [
            key_models.IntegerKeyTicket.objects.get(pk=integer_ticket.pk),
            key_models.TextKeyTicket.objects.get(pk=text_ticket.pk),
            key_models.CompositeKeyTicket.objects.get(pk=composite_ticket.pk),
        ]

        # A prefetch through a generic foreign key passes objects of several models to one manager in this way.
        prefetch_related_objects(tickets, "object_states_proxy")

        assert [[proxy.state for proxy in ticket.object_states_proxy.all()] for ticket in tickets] == [
            [state_of(integer_ticket, "open")],
            [state_of(text_ticket, "closed")],
            [state_of(composite_ticket, "open")],
        ]

    def test_reading_the_key_text_does_not_create_an_instance(self):
        ticket = create_integer_key_ticket()
        created = []

        def count_instance(sender, instance, **kwargs):
            created.append(instance)

        post_init.connect(count_instance, sender=key_models.IntegerKeyTicket)
        try:
            object_key_text(key_models.IntegerKeyTicket, str(ticket.pk))
            assert ticket.object_state.object_id == str(ticket.pk)
        finally:
            post_init.disconnect(count_instance, sender=key_models.IntegerKeyTicket)

        assert created == []

    def test_an_unsaved_object_has_no_key_text_and_no_state(self):
        create_integer_key_ticket()
        unsaved = [key_models.IntegerKeyTicket(name="Unsaved"), key_models.CompositeKeyTicket(batch="A-1")]

        assert [object_key_text(type(ticket), ticket) for ticket in unsaved] == [None, None]
        assert [ticket.workflow_state for ticket in unsaved] == [None, None]

    def test_backfillworkflowstates_gives_a_missing_state_the_initial_state(self, create_ticket):
        ticket = create_ticket()
        ObjectState.objects.filter(workflow__content_type__model=model_name(ticket)).delete()

        call_command("backfillworkflowstates", type(ticket)._meta.label, verbosity=0)

        assert ObjectState.objects.get(object_id=serialized_pk(ticket)).state == state_of(ticket, "open")


@pytest.mark.django_db(transaction=True, databases=("default", "db_logging"))
class TestGeneratedWorkflowMigration:
    def test_reversing_and_reapplying_the_migration_recreates_each_object_state(self, create_ticket):
        ticket = create_ticket()

        call_command("migrate", "workflow_keys", "0001_initial", verbosity=0)
        assert not ObjectState.objects.filter(object_id=serialized_pk(ticket)).exists()

        call_command("migrate", "workflow_keys", "0002_workflow_migrations_2026_12_18", verbosity=0)
        assert ObjectState.objects.get(object_id=serialized_pk(ticket)).state == state_of(ticket, "open")


@pytest.mark.django_db
class TestWorkflowRoutes:
    def test_execute_transition_moves_one_object(self, api_client, create_ticket, workflow_user):
        ticket = create_ticket()
        api_client.force_authenticate(workflow_user(ticket))

        response = api_client.patch(
            reverse("workflow.workflow-execute-transition", kwargs=route_kwargs(ticket)),
            {"transition_code": f"{model_name(ticket)}_close"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["new_state"]["code"] == f"{model_name(ticket)}_closed"
        assert ticket.workflow_state == state_of(ticket, "closed")

    def test_execute_transition_moves_each_object_of_a_bulk_request(self, api_client, create_ticket, workflow_user):
        tickets = [create_ticket(), create_ticket()]
        api_client.force_authenticate(workflow_user(tickets[0]))
        kwargs = route_kwargs(tickets[0])
        del kwargs["object_id"]

        response = api_client.patch(
            reverse("workflow.workflow-execute-transition", kwargs=kwargs),
            {
                "transition_code": f"{model_name(tickets[0])}_close",
                "object_ids": [serialized_pk(ticket) for ticket in tickets],
            },
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert set(response.data["objects"]) == {serialized_pk(ticket) for ticket in tickets}
        assert [ticket.workflow_state for ticket in tickets] == [state_of(tickets[0], "closed")] * 2

    def test_object_state_reports_the_current_state(self, api_client, create_ticket, workflow_user):
        ticket = create_ticket()
        api_client.force_authenticate(workflow_user(ticket))

        response = api_client.get(reverse("workflow.workflow-object-state", kwargs=route_kwargs(ticket)))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["state"]["code"] == f"{model_name(ticket)}_open"

    def test_object_transitions_lists_the_available_transitions(self, api_client, create_ticket, workflow_user):
        ticket = create_ticket()
        api_client.force_authenticate(workflow_user(ticket))

        response = api_client.get(reverse("workflow.workflow-object-transitions", kwargs=route_kwargs(ticket)))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [transition["code"] for transition in response.data] == [f"{model_name(ticket)}_close"]

    def test_a_model_attribute_named_model_does_not_hide_the_model(
        self, api_client, monkeypatch, create_ticket, workflow_user
    ):
        # A field named model puts its descriptor on the class under that name.
        ticket = create_ticket()
        monkeypatch.setattr(type(ticket), "model", "a field of that name", raising=False)
        api_client.force_authenticate(workflow_user(ticket))

        response = api_client.get(reverse("workflow.workflow-object-state", kwargs=route_kwargs(ticket)))

        assert response.status_code == HTTPStatus.OK, response_body(response)

    def test_a_key_that_does_not_convert_answers_not_found(self, api_client, create_ticket, workflow_user):
        ticket = create_ticket()
        api_client.force_authenticate(workflow_user(ticket))
        kwargs = {**route_kwargs(ticket), "object_id": "[not-a-key"}

        response = api_client.get(reverse("workflow.workflow-object-state", kwargs=kwargs))

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)

    def test_workflow_state_history_lists_each_recorded_state(self, api_client, settings, create_ticket, workflow_user):
        settings.ROOT_URLCONF = "tests.unit.history.urls_workflow_state_history"
        ticket = create_ticket()
        ticket.fast_transition(f"{model_name(ticket)}_close")
        api_client.force_authenticate(workflow_user(ticket))

        response = api_client.get(reverse("workflow-state-history", kwargs=route_kwargs(ticket)))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [entry["state"] for entry in response.data] == [
            f"{model_name(ticket)}_open",
            f"{model_name(ticket)}_closed",
        ]


@pytest.mark.django_db
class TestListQueries:
    def test_the_workflow_state_filter_matches_objects_in_the_state(self, api_client, create_ticket, workflow_user):
        open_ticket = create_ticket()
        closed_ticket = create_ticket()
        closed_ticket.fast_transition(f"{model_name(closed_ticket)}_close")
        api_client.force_authenticate(workflow_user(open_ticket))

        response = api_client.get(
            reverse(f"workflow_keys.{model_name(open_ticket)}-list"),
            data={"workflow_state": state_of(closed_ticket, "closed").pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [row["name"] for row in response.data["results"]] == [closed_ticket.name]

    def test_a_state_grant_admits_only_objects_in_the_granted_state(self, api_client, create_ticket):
        open_ticket = create_ticket()
        closed_ticket = create_ticket()
        closed_ticket.fast_transition(f"{model_name(closed_ticket)}_close")
        group = Group.objects.create(name=f"Workflow keys grant {next(NUMBERS)}")
        StatePermission.objects.create(
            state=state_of(open_ticket, "open"),
            permission=Permission.objects.get(
                content_type=ContentType.objects.get_for_model(type(open_ticket)),
                codename=f"list_{model_name(open_ticket)}",
            ),
            group=group,
            grant_or_deny=True,
        )
        user = get_user_model().objects.create_user(
            email=f"workflow-keys-{next(NUMBERS)}@domain.invalid", name="Workflow keys grantee"
        )
        user.groups.add(group)
        api_client.force_authenticate(user)

        response = api_client.get(reverse(f"workflow_keys.{model_name(open_ticket)}-list"), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [row["name"] for row in response.data["results"]] == [open_ticket.name]


@pytest.mark.django_db
def test_an_integer_key_query_succeeds_while_other_object_states_hold_text(api_client):
    """The join casts the integer key to text, so it never casts another model's text key, such as v1, to an integer."""
    key_models.TextKeyTicket.objects.create(code="v1", name="Text")
    integer_ticket = create_integer_key_ticket()
    open_state = state_of(integer_ticket, "open")

    assert list(key_models.IntegerKeyTicket.objects.filter(object_states_proxy__state=open_state)) == [integer_ticket]
