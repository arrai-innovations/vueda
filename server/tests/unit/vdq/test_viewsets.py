from http import HTTPStatus
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.conftest import response_body
from vueda import info
from vueda.vdq.models import AnyMailQueueItem
from vueda.vdq.models import QueueItem
from vueda.vdq.models import SentItem
from vueda.vdq.models import SMSQueueItem
from vueda.vdq.serializers import QueueItemSerializer
from vueda.vdq.serializers import SentItemSerializer
from vueda.vdq.viewsets import DefaultSendQueueViewSet
from vueda.vdq.viewsets import DefaultSentItemViewSet
from vueda.vdq.viewsets import SendQueueViewSet
from vueda.vdq.viewsets import SentItemViewSet


@pytest.mark.django_db(transaction=True)
class TestQueueItemWorkflowTransitions:
    # A transition request needs the workflow endpoint's gate, read access to the queue item, and
    # the queue item workflow's own permission. Each transition then adds its transition permission.
    TRANSITION_REQUEST_PERMISSIONS = (
        "vueda_workflow.read_workflow",
        "vueda_vdq.read_queueitem",
        "vueda_vdq.list_queueitem",
    )

    @pytest.fixture
    def cancelling_client(self, client_with_permissions):
        return client_with_permissions(*self.TRANSITION_REQUEST_PERMISSIONS, "vueda_vdq.can_cancel")

    @pytest.fixture
    def retrying_client(self, client_with_permissions):
        return client_with_permissions(*self.TRANSITION_REQUEST_PERMISSIONS, "vueda_vdq.can_retry")

    @pytest.fixture
    def delayed_queue_item(self, sending_email_without_detail):
        sending_email_without_detail.fast_transition("delay")
        return sending_email_without_detail

    def test_cancel_queueitem_with_dry_run(self, cancelling_client, delayed_queue_item):
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={
                "app_label": delayed_queue_item._meta.app_label,
                "model": delayed_queue_item._meta.model_name,
                "object_id": delayed_queue_item.pk,
            },
        )
        with patch("vueda.vdq.celery.app.control.revoke") as mock_revoke:
            response = cancelling_client.patch(
                detail_url,
                {"transition_code": "cancel"},
                format="json",
                HTTP_DRY_RUN="true",
            )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["new_state"]["code"] == "cancelled"
        delayed_queue_item.refresh_from_db()
        assert delayed_queue_item.workflow_state.code == "delayed"
        mock_revoke.assert_not_called()

    def test_cancel_queueitem(self, cancelling_client, delayed_queue_item):
        delayed_queue_item.task_id = "test-task-id-123"
        delayed_queue_item.save()
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={
                "app_label": delayed_queue_item._meta.app_label,
                "model": delayed_queue_item._meta.model_name,
                "object_id": delayed_queue_item.pk,
            },
        )
        with patch("vueda.vdq.celery.app.control.revoke") as mock_revoke:
            response = cancelling_client.patch(
                detail_url,
                {"transition_code": "cancel"},
                format="json",
            )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["new_state"]["code"] == "cancelled"
        delayed_queue_item.refresh_from_db()
        assert delayed_queue_item.workflow_state.code == "cancelled"
        mock_revoke.assert_called_once_with("test-task-id-123", terminate=False)

    def test_retry_queueitem_with_dry_run(self, retrying_client, delayed_queue_item):
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={
                "app_label": delayed_queue_item._meta.app_label,
                "model": delayed_queue_item._meta.model_name,
                "object_id": delayed_queue_item.pk,
            },
        )
        with patch("vueda.vdq.tasks.send_message.delay") as send_message:
            response = retrying_client.patch(
                detail_url,
                {"transition_code": "retry"},
                format="json",
                HTTP_DRY_RUN="true",
            )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["new_state"]["code"] == "queued"
        delayed_queue_item.refresh_from_db()
        assert delayed_queue_item.workflow_state.code == "delayed"
        send_message.assert_not_called()

    def test_retry_queueitem(self, retrying_client, delayed_queue_item):
        detail_url = reverse(
            "workflow.workflow-execute-transition",
            kwargs={
                "app_label": delayed_queue_item._meta.app_label,
                "model": delayed_queue_item._meta.model_name,
                "object_id": delayed_queue_item.pk,
            },
        )
        with patch("vueda.vdq.schedulers.send_message.delay") as send_message:
            response = retrying_client.patch(
                detail_url,
                {"transition_code": "retry"},
                format="json",
            )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert response.data["new_state"]["code"] == "queued"
        delayed_queue_item.refresh_from_db()
        assert delayed_queue_item.workflow_state.code == "queued"
        send_message.assert_called_once()


@pytest.mark.django_db
def test_send_queue_viewset_excludes_done_states(client_with_permissions, sender, receiver):
    active = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    active.fast_transition("send")

    finished = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    finished.fast_transition("send")
    finished.fast_transition("await")
    finished.fast_transition("succeed")

    api_client = client_with_permissions("vueda_vdq.list_queueitem", "vueda_vdq.read_queueitem")

    list_url = reverse("vueda_vdq.queueitem-list")
    response = api_client.get(list_url, format="json")

    assert response.status_code == HTTPStatus.OK, response_body(response)
    result_ids = {item["id"] for item in response.data["results"]}
    assert active.pk in result_ids
    assert finished.pk not in result_ids

    detail_url = reverse("vueda_vdq.queueitem-detail", kwargs={"pk": finished.pk})
    detail_response = api_client.get(detail_url, format="json")

    assert detail_response.status_code == HTTPStatus.OK, response_body(detail_response)
    assert detail_response.data["id"] == finished.pk


@pytest.mark.django_db
def test_sent_item_viewset_resend_single(monkeypatch, api_client, sender, receiver):
    queue_item = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    queue_item.fast_transition("send")
    queue_item.fast_transition("await")
    queue_item.fast_transition("succeed")

    sent_item = SentItem.objects.get(pk=queue_item.pk)

    user = get_user_model().objects.create_user(email="resender@domain.invalid", password="password123")
    permission = Permission.objects.get(codename="can_resend", content_type__app_label="vueda_vdq")
    user.user_permissions.add(permission)
    api_client.force_authenticate(user=user)

    scheduled = []

    def fake_schedule(queue_item):
        scheduled.append(queue_item)

    monkeypatch.setattr("vueda.vdq.viewsets.schedule_queue_item", fake_schedule)

    url = reverse("sentitem-resend", kwargs={"pk": sent_item.pk})
    response = api_client.post(url, format="json")

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert response.data == {"message": "Successfully Queued."}
    assert len(scheduled) == 1

    new_queue_item = scheduled[0]
    assert new_queue_item.pk != sent_item.pk
    assert new_queue_item.sender == sent_item.sender
    assert new_queue_item.receiver == sent_item.receiver


@pytest.mark.django_db
def test_sent_item_viewset_resend_bulk(monkeypatch, api_client, sender, receiver):
    sent_items = []
    for _ in range(2):
        queue_item = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
        queue_item.fast_transition("send")
        queue_item.fast_transition("await")
        queue_item.fast_transition("succeed")
        sent_items.append(SentItem.objects.get(pk=queue_item.pk))

    user = get_user_model().objects.create_user(email="bulk-resender@domain.invalid", password="password123")
    permission = Permission.objects.get(codename="can_resend", content_type__app_label="vueda_vdq")
    user.user_permissions.add(permission)
    api_client.force_authenticate(user=user)

    scheduled = []

    def fake_schedule(queue_item):
        scheduled.append(queue_item)

    monkeypatch.setattr("vueda.vdq.viewsets.schedule_queue_item", fake_schedule)

    url = reverse("sentitem-resend")
    response = api_client.post(url, {"pks": [item.pk for item in sent_items]}, format="json")

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert len(scheduled) == len(sent_items)
    original_ids = {item.pk for item in sent_items}
    for queue_item in scheduled:
        assert queue_item.pk not in original_ids


@pytest.fixture
def queued_items(sender, receiver):
    """Three queue items, oldest first. `queued` is `auto_now_add`, so creation order is queued order."""
    return [QueueItem.objects.create(sender=sender, receiver=receiver, method="email") for _ in range(3)]


@pytest.fixture
def sent_items(sender, receiver):
    """Three sent items, oldest first. Each is transitioned to a done state so the SentItem manager
    includes it."""
    items = []
    for _ in range(3):
        queue_item = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
        queue_item.fast_transition("send")
        queue_item.fast_transition("await")
        queue_item.fast_transition("succeed")
        items.append(SentItem.objects.get(pk=queue_item.pk))

    return items


@pytest.mark.django_db
class TestSendQueueOrdering:
    """DefaultSendQueueViewSet declares `ordering = ["queued"]`, against
    QueueItem.Meta.ordering = ("-queued", "-last_updated").

    The viewset's declaration is what DRF applies and what `model_ordering.default` reports, so the
    rows arrive oldest first — the order a send queue is worked in — rather than in the model's
    newest-first order.
    """

    @pytest.fixture
    def queue_ordering_client(self, client_with_permissions):
        return client_with_permissions("vueda_vdq.list_queueitem")

    def test_list_without_an_ordering_param_arrives_oldest_first(self, queued_items, queue_ordering_client):
        response = queue_ordering_client.get(reverse("vueda_vdq.queueitem-list"), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [item["id"] for item in response.data["results"]] == [item.pk for item in queued_items]

    def test_list_with_the_reported_default_ordering_param_arrives_the_same_way(
        self, queued_items, queue_ordering_client, settings
    ):
        """The request a metadata-driven client generates from `model_ordering.default`. It has to
        return what the client would have got by sending nothing at all, which is the whole point of
        declaring the ordering where DRF reads it."""
        response = queue_ordering_client.get(
            reverse("vueda_vdq.queueitem-list"),
            data={settings.REST_FRAMEWORK["ORDERING_PARAM"]: "queued"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [item["id"] for item in response.data["results"]] == [item.pk for item in queued_items]

    def test_explicit_descending_ordering_param_reverses_the_list(self, queued_items, queue_ordering_client, settings):
        """`queued` is offered through `ordering_fields` as well, so a client can still ask for
        newest first."""
        response = queue_ordering_client.get(
            reverse("vueda_vdq.queueitem-list"),
            data={settings.REST_FRAMEWORK["ORDERING_PARAM"]: "-queued"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [item["id"] for item in response.data["results"]] == [item.pk for item in reversed(queued_items)]


@pytest.mark.django_db
class TestSentItemOrdering:
    """DefaultSentItemViewSet declares the same `ordering = ["queued"]` as the queue this list is the
    tail of, against the same model-level ordering."""

    @pytest.fixture
    def queue_ordering_client(self, client_with_permissions):
        return client_with_permissions("vueda_vdq.list_sentitem")

    def test_list_without_an_ordering_param_arrives_oldest_first(self, sent_items, queue_ordering_client):
        response = queue_ordering_client.get(reverse("sentitem-list"), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [item["id"] for item in response.data["results"]] == [item.pk for item in sent_items]

    def test_list_with_the_reported_default_ordering_param_arrives_the_same_way(
        self, sent_items, queue_ordering_client, settings
    ):
        response = queue_ordering_client.get(
            reverse("sentitem-list"),
            data={settings.REST_FRAMEWORK["ORDERING_PARAM"]: "queued"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert [item["id"] for item in response.data["results"]] == [item.pk for item in sent_items]


@pytest.mark.django_db
class TestQueueOrderingMetadata:
    """`model_ordering.default` for both queue endpoints, which has to name the ordering their lists
    actually apply rather than the model's `Meta.ordering`."""

    @pytest.fixture
    def queue_ordering_client(self, client_with_permissions, model_name):
        return client_with_permissions(f"vueda_vdq.read_{model_name}")

    @pytest.fixture(autouse=True)
    def register_queue_viewsets(self):
        info.registration.get_empty_registry()
        info.register(QueueItemSerializer, SendQueueViewSet)
        info.register(SentItemSerializer, SentItemViewSet)
        yield
        info.registration.get_empty_registry()

    @pytest.mark.parametrize("model_name", ["queueitem", "sentitem"])
    def test_default_ordering_is_the_one_the_list_applies(self, model_name, queue_ordering_client, settings):
        response = queue_ordering_client.get(
            reverse("info.model_info-detail", args=("vueda_vdq", model_name)),
            data={settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_ordering"},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        assert model_ordering["default"] == ["queued"], response_body(response)
        fields = {field["name"]: field for field in model_ordering["fields"]}
        assert fields["queued"]["ascending"] is True, response_body(response)
        # `last_updated` is offered through `ordering_fields` without being part of the default
        # ordering, so it carries no direction.
        assert "ascending" not in fields["last_updated"], response_body(response)


@pytest.mark.django_db
def test_send_queue_viewset_returns_items_by_pk(client_with_permissions, sender, receiver):
    queued = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    finished = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    finished.fast_transition("send")
    finished.fast_transition("await")
    finished.fast_transition("succeed")

    api_client = client_with_permissions("vueda_vdq.read_queueitem")

    queued_response = api_client.get(reverse("vueda_vdq.queueitem-detail", kwargs={"pk": queued.pk}), format="json")
    finished_response = api_client.get(
        reverse("vueda_vdq.queueitem-detail", kwargs={"pk": finished.pk}),
        format="json",
    )

    assert queued_response.status_code == HTTPStatus.OK, response_body(queued_response)
    assert queued_response.data["id"] == queued.pk
    assert finished_response.status_code == HTTPStatus.OK, response_body(finished_response)
    assert finished_response.data["id"] == finished.pk


@pytest.mark.django_db
def test_send_queue_detail_shows_a_done_item_under_a_renamed_url_keyword(user_with_permissions, sender, receiver):
    class RenamedKeywordSendQueueViewSet(DefaultSendQueueViewSet):
        lookup_url_kwarg = "queue_item_id"

    finished = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    finished.fast_transition("send")
    finished.fast_transition("await")
    finished.fast_transition("succeed")
    user = user_with_permissions("vueda_vdq.read_queueitem")
    request = APIRequestFactory().get("/")
    force_authenticate(request, user=user)

    response = RenamedKeywordSendQueueViewSet.as_view({"get": "retrieve"})(request, queue_item_id=finished.pk)

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert response.data["id"] == finished.pk


@pytest.mark.django_db
def test_sent_item_resend_reads_a_renamed_url_keyword(monkeypatch, user_with_permissions, sender, receiver):
    class RenamedKeywordSentItemViewSet(DefaultSentItemViewSet):
        lookup_url_kwarg = "sent_item_id"

    queue_item = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    queue_item.fast_transition("send")
    queue_item.fast_transition("await")
    queue_item.fast_transition("succeed")
    user = user_with_permissions("vueda_vdq.can_resend")
    scheduled = []
    monkeypatch.setattr("vueda.vdq.viewsets.schedule_queue_item", scheduled.append)
    request = APIRequestFactory().post("/")
    force_authenticate(request, user=user)

    # A router passes the action's name to as_view. QueueItemObjectPermission reads that name to
    # require can_resend for a resend, so the view here gets it too.
    response = RenamedKeywordSentItemViewSet.as_view({"post": "resend"}, detail=True, name="Resend")(
        request, sent_item_id=queue_item.pk
    )

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert len(scheduled) == 1


def _email_item(sender, receiver, *, sent):
    queue_item = QueueItem.objects.create(sender=sender, receiver=receiver, method="email")
    AnyMailQueueItem.objects.create(queue_item=queue_item, subject="Subject", text="Body", html="")
    if sent:
        _mark_sent(queue_item)
    return queue_item


def _sms_item(sender, receiver, *, sent):
    queue_item = QueueItem.objects.create(sender=sender, receiver=receiver, method="sms")
    SMSQueueItem.objects.create(queue_item=queue_item, body="Text", media_url=None, message_sid="SM948")
    if sent:
        _mark_sent(queue_item)
    return queue_item


def _mark_sent(queue_item):
    queue_item.fast_transition("send")
    queue_item.fast_transition("await")
    queue_item.fast_transition("succeed")


# The queue item and sent item serializers expand `anymail` and `sms`, whose models are plain Django
# models, and `sender` and `receiver`.
FIELD_LIMITED_LISTS = [
    pytest.param("vueda_vdq.queueitem-list", "vueda_vdq.list_queueitem", False, id="queueitem"),
    pytest.param("sentitem-list", "vueda_vdq.list_sentitem", True, id="sentitem"),
]


@pytest.mark.django_db
@pytest.mark.parametrize(("route", "permission", "sent"), FIELD_LIMITED_LISTS)
def test_field_limited_list_returns_fields_of_an_expanded_plain_model(
    client_with_permissions, sender, receiver, route, permission, sent
):
    queue_item = _email_item(sender, receiver, sent=sent)
    api_client = client_with_permissions(permission, "vueda_vdq.list_anymailqueueitem")

    response = api_client.get(reverse(route), {"f": "id,formatted_name,anymail.subject", "e": "anymail"})

    assert response.status_code == HTTPStatus.OK, response_body(response)
    [result] = response.data["results"]
    assert result["id"] == queue_item.pk
    assert result["formatted_name"]
    assert result["anymail"] == {"subject": "Subject"}


@pytest.mark.django_db
@pytest.mark.parametrize(("route", "permission", "sent"), FIELD_LIMITED_LISTS)
def test_field_limited_list_limits_the_fields_of_each_expanded_detail(
    client_with_permissions, sms_sender, sms_receiver, route, permission, sent
):
    _sms_item(sms_sender, sms_receiver, sent=sent)
    api_client = client_with_permissions(
        permission,
        "vueda_vdq.list_smsqueueitem",
        "vueda_vdq.list_sender",
        "vueda_vdq.list_receiver",
        "vueda_vdq.read_security_content",
    )

    response = api_client.get(
        reverse(route), {"f": "id,sms.body,sender.name,receiver.name", "e": "sms,sender,receiver"}
    )

    assert response.status_code == HTTPStatus.OK, response_body(response)
    [result] = response.data["results"]
    assert result["sms"] == {"body": "Text"}
    assert result["sender"] == {"name": "SMS Sender"}
    assert result["receiver"] == {"name": "SMS Receiver"}


@pytest.mark.django_db
@pytest.mark.parametrize(("route", "permission", "sent"), FIELD_LIMITED_LISTS)
def test_field_limited_list_rejects_formatted_name_of_an_expanded_plain_model(
    client_with_permissions, sender, receiver, route, permission, sent
):
    _email_item(sender, receiver, sent=sent)
    api_client = client_with_permissions(permission)

    response = api_client.get(reverse(route), {"f": "id,anymail.formatted_name", "e": "anymail"})

    assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
    assert "anymail.formatted_name" in response.data, response_body(response)
