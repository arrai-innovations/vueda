import logging
import sys
from http import HTTPStatus
from types import ModuleType
from types import SimpleNamespace

import pytest
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from tests.conftest import response_body
from vueda.core.permissions import BaseRowLevelPermissions
from vueda.core.permissions import ObjectPermissions
from vueda.vdq.models import AnyMailQueueItemAttachment
from vueda.vdq.models import QueueItem
from vueda.vdq.models import SMSQueueItem
from vueda.vdq.viewsets import DefaultSendQueueViewSet
from vueda.vdq.viewsets import DefaultSentItemViewSet
from vueda.workflow.models import StatePermission


@pytest.mark.django_db
def test_twilio_webhook_updates_existing_queue_item(monkeypatch, api_client, sms_sender, sms_receiver):
    _install_fake_twilio_validator(monkeypatch, return_value=True)

    queue_item = QueueItem.objects.create(sender=sms_sender, receiver=sms_receiver, method="sms")
    SMSQueueItem.objects.create(queue_item=queue_item, body="hello", media_url=None, message_sid="abc123")

    handler_calls = []

    class HandlerSpy:
        def update_sms_qi(self, queue_item, message_status, **kwargs):
            handler_calls.append((queue_item, message_status, kwargs))

    handler_spy = HandlerSpy()
    monkeypatch.setattr("vueda.vdq.views.TwilioQueueItemHandler", lambda: handler_spy)

    delay_calls = []
    monkeypatch.setattr(
        "vueda.vdq.views.check_previously_received_message_sid",
        SimpleNamespace(delay=lambda *args: delay_calls.append(args)),
    )

    response = api_client.post(
        reverse("twilio_sms_webhook"),
        {"MessageSid": "abc123", "MessageStatus": "delivered"},
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE="valid",
    )

    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    assert len(handler_calls) == 1
    handler_queue_item, status_arg, kwargs = handler_calls[0]
    assert isinstance(handler_queue_item, QueueItem)
    assert handler_queue_item.pk == queue_item.pk
    assert status_arg == "delivered"
    assert kwargs["webhook"] is True
    assert delay_calls == []


@pytest.mark.django_db
def test_twilio_webhook_queues_lookup_when_missing(monkeypatch, api_client):
    _install_fake_twilio_validator(monkeypatch, return_value=True)

    handler_created = False

    class FailingHandler:
        def __init__(self):
            nonlocal handler_created
            handler_created = True

        def update_sms_qi(self, *args, **kwargs):
            raise AssertionError("Handler should not be used when queue item is missing")

    monkeypatch.setattr("vueda.vdq.views.TwilioQueueItemHandler", FailingHandler)

    delay_calls = []
    monkeypatch.setattr(
        "vueda.vdq.views.check_previously_received_message_sid",
        SimpleNamespace(delay=lambda *args: delay_calls.append(args)),
    )

    response = api_client.post(
        reverse("twilio_sms_webhook"),
        {"MessageSid": "missing", "MessageStatus": "failed"},
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE="valid",
    )

    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    assert handler_created is False
    assert delay_calls == [("missing", "failed")]


def _install_fake_twilio_validator(monkeypatch, return_value):
    calls = []

    class DummyValidator:
        def __init__(self, token):
            self.token = token

        def validate(self, uri, data, signature):
            calls.append((uri, data, signature))
            return return_value

    fake_twilio = ModuleType("twilio")
    fake_request_validator = ModuleType("twilio.request_validator")
    fake_request_validator.RequestValidator = DummyValidator
    fake_twilio.request_validator = fake_request_validator
    monkeypatch.setitem(sys.modules, "twilio", fake_twilio)
    monkeypatch.setitem(sys.modules, "twilio.request_validator", fake_request_validator)

    return calls


@pytest.mark.django_db
def test_twilio_webhook_rejects_invalid_signature(monkeypatch, api_client):
    calls = _install_fake_twilio_validator(monkeypatch, return_value=False)

    response = api_client.post(
        reverse("twilio_sms_webhook"),
        {"MessageSid": "abc123", "MessageStatus": "delivered"},
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE="bad-signature",
    )

    assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
    assert calls
    uri, data, signature = calls[0]
    assert signature == "bad-signature"
    assert data["MessageSid"] == "abc123"
    assert uri.endswith("/twilio-status-callback/")


@pytest.mark.django_db
def test_twilio_webhook_fetches_twilio_message_for_error_code(monkeypatch, api_client, sms_sender, sms_receiver):
    calls = _install_fake_twilio_validator(monkeypatch, return_value=True)

    queue_item = QueueItem.objects.create(sender=sms_sender, receiver=sms_receiver, method="sms")
    SMSQueueItem.objects.create(queue_item=queue_item, body="hello", media_url=None, message_sid="sid-123")

    from vueda.vdq.handlers import TwilioQueueItemHandler

    fetched_messages = []
    update_calls = []
    handler_instance = None

    message_object = SimpleNamespace(
        error_code="30005",
        error_message="Carrier rejected the message",
        status="failed",
    )

    class DummyMessages:
        def __init__(self, sid):
            self.sid = sid

        def fetch(self):
            fetched_messages.append(self.sid)
            return message_object

    class FakeHandler:
        def __init__(self):
            self.twilio_client = SimpleNamespace(messages=lambda sid: DummyMessages(sid))

        def update_sms_qi(self, qi, message_status, *, message=None, webhook=False, error_code=""):
            update_calls.append((qi.pk, message_status, message, webhook, error_code))
            return TwilioQueueItemHandler.update_sms_qi(
                self,
                qi,
                message_status,
                message=message,
                webhook=webhook,
                error_code=error_code,
            )

    def handler_factory():
        return handler_instance

    handler_instance = FakeHandler()

    monkeypatch.setattr("vueda.vdq.views.TwilioQueueItemHandler", handler_factory)

    delay_calls = []

    class DummyTask:
        def delay(self, *args):
            delay_calls.append(args)

    monkeypatch.setattr("vueda.vdq.views.check_previously_received_message_sid", DummyTask())

    response = api_client.post(
        reverse("twilio_sms_webhook"),
        {"MessageSid": "sid-123", "MessageStatus": "failed", "ErrorCode": "30005"},
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE="valid",
    )

    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    assert calls
    assert fetched_messages == ["sid-123"]
    assert delay_calls == []
    assert update_calls == [(queue_item.pk, "failed", message_object, True, "30005")]
    queue_item.refresh_from_db()
    assert "30005 - Carrier rejected the message" in queue_item.result


@pytest.fixture
def attachment(settings, queued_email_with_detail, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    attachment = AnyMailQueueItemAttachment.objects.create(
        attachment=ContentFile(b"attachment-data", name="doc.txt"),
        filename="doc.txt",
        mimetype="text/plain",
        content_id_string="cid",
    )
    queued_email_with_detail.anymail.attachments.add(attachment)
    return attachment


@pytest.fixture
def attachment_url(attachment):
    return reverse("private_attachment", kwargs={"pk": attachment.pk})


@pytest.mark.parametrize(
    ("permission", "done"),
    [("read_queueitem", False), ("read_queueitem", True), ("read_sentitem", True)],
)
def test_private_attachment_view_returns_file(
    client_with_permissions, attachment_url, queued_email_with_detail, permission, done
):
    if done:
        queued_email_with_detail.fast_transition("cancel")
    client = client_with_permissions(f"vueda_vdq.{permission}", "vueda_vdq.read_security_content")

    response = client.get(attachment_url)

    assert response.status_code == HTTPStatus.OK, response_body(response)
    assert response["Content-Type"] == "text/plain"
    content = b"".join(response.streaming_content)
    assert content == b"attachment-data"


@pytest.mark.django_db
def test_private_attachment_view_requires_authentication(api_client):
    response = api_client.get(reverse("private_attachment", kwargs={"pk": 123}))

    assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)


@pytest.mark.parametrize(
    ("permission", "done"),
    [(None, False), ("list_queueitem", False), ("read_sentitem", False), ("list_sentitem", True), ("can_resend", True)],
)
def test_private_attachment_view_hides_denied_attachments(
    client_with_permissions, attachment_url, attachment, queued_email_with_detail, permission, done
):
    if done:
        queued_email_with_detail.fast_transition("cancel")
    client = client_with_permissions(f"vueda_vdq.{permission}") if permission else client_with_permissions()
    missing = client.get(reverse("private_attachment", kwargs={"pk": attachment.pk + 1}))

    response = client.get(attachment_url)

    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
    assert missing.status_code == HTTPStatus.NOT_FOUND, response_body(missing)
    assert response.data == missing.data


def test_private_attachment_view_requires_a_link(client_with_permissions, attachment_url, attachment):
    attachment.anymail_queue_items.clear()
    client = client_with_permissions("vueda_vdq.read_queueitem")
    response = client.get(attachment_url)
    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)


def test_private_attachment_view_after_cleanup(
    settings, client_with_permissions, attachment_url, queued_email_with_detail
):
    settings.VDQ_MAX_FILES_AGE_IN_SECONDS = 0
    queued_email_with_detail.fast_transition("cancel")
    client = client_with_permissions("vueda_vdq.read_queueitem")
    response = client.get(attachment_url)
    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)


def test_private_attachment_view_requires_read_access_to_a_linked_row(
    monkeypatch, client_with_permissions, attachment_url, queued_email_with_detail, sender, other_receiver
):
    other = QueueItem.objects.create(sender=sender, receiver=other_receiver, method="email")

    class OnlyOtherItem(BaseRowLevelPermissions):
        @classmethod
        def check_instance(cls, model, obj, perm, user, perm_type):
            return obj.pk == other.pk

    monkeypatch.setattr(QueueItem, "RowLevelPermissions", OnlyOtherItem, raising=False)
    client = client_with_permissions("vueda_vdq.read_queueitem", "vueda_vdq.read_security_content")
    response = client.get(attachment_url)
    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)

    queued_email_with_detail.anymail.clone(other)
    without_model_permission = client_with_permissions().get(attachment_url)
    assert without_model_permission.status_code == HTTPStatus.NOT_FOUND, response_body(without_model_permission)
    response = client.get(attachment_url)
    assert response.status_code == HTTPStatus.OK, response_body(response)
    response.close()


def test_private_attachment_view_skips_linked_rows_on_model_denial(
    monkeypatch, client_with_permissions, attachment_url, queued_email_with_detail, sender, other_receiver
):
    other = QueueItem.objects.create(sender=sender, receiver=other_receiver, method="email")
    queued_email_with_detail.anymail.clone(other)
    queued_email_with_detail.fast_transition("cancel")
    other.fast_transition("cancel")
    checks = []
    has_permission = ObjectPermissions.has_permission

    def track_check(self, request, view):
        checks.append(type(view))
        return has_permission(self, request, view)

    monkeypatch.setattr(ObjectPermissions, "has_permission", track_check)
    client = client_with_permissions()
    with CaptureQueriesContext(connection) as queries:
        response = client.get(attachment_url)

    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
    assert checks == [DefaultSendQueueViewSet, DefaultSentItemViewSet]
    link_table = AnyMailQueueItemAttachment.anymail_queue_items.through._meta.db_table
    assert all(link_table not in query["sql"] for query in queries)


def test_private_attachment_view_checks_custom_permissions_for_each_lookup(
    monkeypatch, client_with_permissions, attachment_url, queued_email_with_detail, sender, other_receiver
):
    other = QueueItem.objects.create(sender=sender, receiver=other_receiver, method="email")
    queued_email_with_detail.anymail.clone(other)
    checked = set()

    class RestrictedQueue(DefaultSendQueueViewSet):
        def check_permissions(self, request):
            super().check_permissions(request)
            checked.add(self.get_lookup_value())
            if self.get_lookup_value() == other.pk:
                raise PermissionDenied

        def get_queryset(self):
            return super().get_queryset().filter(pk=other.pk)

    monkeypatch.setattr("vueda.vdq.views.SendQueueViewSet", RestrictedQueue)
    client = client_with_permissions("vueda_vdq.read_queueitem")
    response = client.get(attachment_url)

    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
    assert checked == {queued_email_with_detail.pk, other.pk}


def test_private_attachment_view_respects_the_detail_queryset(monkeypatch, client_with_permissions, attachment_url):
    class RestrictedQueue(DefaultSendQueueViewSet):
        lookup_url_kwarg = "item_id"

        def get_queryset(self):
            assert self.action == "retrieve" and self.detail
            assert self.get_lookup_value() is not None
            assert not self.request.query_params
            return super().get_queryset().none()

    monkeypatch.setattr("vueda.vdq.views.SendQueueViewSet", RestrictedQueue)
    client = client_with_permissions("vueda_vdq.read_queueitem")
    response = client.get(attachment_url, {"e": "anymail"})
    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)


def test_private_attachment_view_requires_a_detail_action(monkeypatch, client_with_permissions, attachment_url):
    class ListOnlyQueue(DefaultSendQueueViewSet):
        retrieve = None

    monkeypatch.setattr("vueda.vdq.views.SendQueueViewSet", ListOnlyQueue)
    client = client_with_permissions("vueda_vdq.read_queueitem")
    response = client.get(attachment_url)
    assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)


@pytest.mark.parametrize("grant", [True, False])
def test_private_attachment_view_applies_state_permissions(
    client_with_permissions, attachment_url, queued_email_with_detail, grant
):
    group = Group.objects.create(name="Queue readers")
    StatePermission.objects.create(
        state=queued_email_with_detail.workflow_state,
        permission=Permission.objects.get(
            content_type=queued_email_with_detail.get_content_type(), codename="read_queueitem"
        ),
        group=group,
        grant_or_deny=grant,
    )
    permissions = [] if grant else ["vueda_vdq.read_queueitem"]
    client = client_with_permissions(*permissions, "vueda_vdq.read_security_content", groups=[group.name])
    response = client.get(attachment_url)
    expected = HTTPStatus.OK if grant else HTTPStatus.NOT_FOUND
    assert response.status_code == expected, response_body(response)
    response.close()


def _sending_sms_item(sms_sender, sms_receiver, message_sid=""):
    queue_item = QueueItem.objects.create(sender=sms_sender, receiver=sms_receiver, method="sms")
    SMSQueueItem.objects.create(queue_item=queue_item, body="hello", media_url=None, message_sid=message_sid)
    queue_item.fast_transition("send")
    return queue_item


def _ignore_deferred_lookup(monkeypatch):
    delay_calls = []
    monkeypatch.setattr(
        "vueda.vdq.views.check_previously_received_message_sid",
        SimpleNamespace(delay=lambda *args: delay_calls.append(args)),
    )
    return delay_calls


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("message_status", "expected_state"),
    [("delivered", "succeeded"), ("failed", "errored"), ("sent", "awaiting")],
)
def test_twilio_webhook_finds_the_queue_item_by_its_key_and_stores_the_sid(
    monkeypatch, api_client, sms_sender, sms_receiver, message_status, expected_state
):
    _install_fake_twilio_validator(monkeypatch, return_value=True)
    delay_calls = _ignore_deferred_lookup(monkeypatch)
    queue_item = _sending_sms_item(sms_sender, sms_receiver)

    response = api_client.post(
        f"{reverse('twilio_sms_webhook')}?queue_item={queue_item.pk}",
        {"MessageSid": "SM900", "MessageStatus": message_status},
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE="valid",
    )

    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    assert delay_calls == []
    queue_item.refresh_from_db()
    assert queue_item.sms.message_sid == "SM900"
    assert queue_item.workflow_state.code == expected_state


@pytest.mark.django_db
def test_twilio_webhook_ignores_a_key_whose_item_stores_another_sid(
    monkeypatch, api_client, caplog, sms_sender, sms_receiver
):
    _install_fake_twilio_validator(monkeypatch, return_value=True)
    delay_calls = _ignore_deferred_lookup(monkeypatch)
    queue_item = _sending_sms_item(sms_sender, sms_receiver, message_sid="SMOLD")
    queue_item.fast_transition("await")

    with caplog.at_level(logging.WARNING):
        response = api_client.post(
            f"{reverse('twilio_sms_webhook')}?queue_item={queue_item.pk}",
            {"MessageSid": "SMNEW", "MessageStatus": "delivered"},
            format="multipart",
            HTTP_X_TWILIO_SIGNATURE="valid",
        )

    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    assert "which stores MessageSid SMOLD" in caplog.text
    assert delay_calls == []
    queue_item.refresh_from_db()
    assert queue_item.sms.message_sid == "SMOLD"
    assert queue_item.workflow_state.code == "awaiting"


@pytest.mark.django_db
def test_twilio_webhook_queues_lookup_when_the_key_finds_no_item(monkeypatch, api_client, sms_sender, sms_receiver):
    _install_fake_twilio_validator(monkeypatch, return_value=True)
    delay_calls = _ignore_deferred_lookup(monkeypatch)
    queue_item = _sending_sms_item(sms_sender, sms_receiver)

    response = api_client.post(
        f"{reverse('twilio_sms_webhook')}?queue_item={queue_item.pk + 1000}",
        {"MessageSid": "SM901", "MessageStatus": "delivered"},
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE="valid",
    )

    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    assert delay_calls == [("SM901", "delivered")]
    queue_item.refresh_from_db()
    assert queue_item.sms.message_sid == ""
    assert queue_item.workflow_state.code == "sending"


@pytest.mark.django_db
def test_twilio_webhook_matches_by_sid_before_the_key(monkeypatch, api_client, sms_sender, sms_receiver):
    _install_fake_twilio_validator(monkeypatch, return_value=True)
    delay_calls = _ignore_deferred_lookup(monkeypatch)
    by_sid = _sending_sms_item(sms_sender, sms_receiver, message_sid="SM902")
    by_sid.fast_transition("await")
    by_key = _sending_sms_item(sms_sender, sms_receiver)

    response = api_client.post(
        f"{reverse('twilio_sms_webhook')}?queue_item={by_key.pk}",
        {"MessageSid": "SM902", "MessageStatus": "delivered"},
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE="valid",
    )

    assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
    assert delay_calls == []
    by_sid.refresh_from_db()
    by_key.refresh_from_db()
    assert by_sid.workflow_state.code == "succeeded"
    assert by_key.workflow_state.code == "sending"
    assert by_key.sms.message_sid == ""


@pytest.mark.django_db
def test_twilio_webhook_rejects_an_altered_key(settings, monkeypatch, api_client, sms_sender, sms_receiver):
    """Twilio signs the full callback URL, so a changed key fails validation while the signed URL passes."""
    from twilio.request_validator import RequestValidator

    settings.TWILIO_AUTH_TOKEN = "test-auth-token"
    delay_calls = _ignore_deferred_lookup(monkeypatch)
    queue_item = _sending_sms_item(sms_sender, sms_receiver)
    other_item = _sending_sms_item(sms_sender, sms_receiver)
    params = {"MessageSid": "SM903", "MessageStatus": "delivered"}
    signed_path = f"{reverse('twilio_sms_webhook')}?queue_item={queue_item.pk}"
    signature = RequestValidator(settings.TWILIO_AUTH_TOKEN).compute_signature(
        f"http://testserver{signed_path}", params
    )

    altered = api_client.post(
        f"{reverse('twilio_sms_webhook')}?queue_item={other_item.pk}",
        params,
        format="multipart",
        HTTP_X_TWILIO_SIGNATURE=signature,
    )

    assert altered.status_code == HTTPStatus.FORBIDDEN, response_body(altered)
    other_item.refresh_from_db()
    assert other_item.sms.message_sid == ""
    assert other_item.workflow_state.code == "sending"

    signed = api_client.post(signed_path, params, format="multipart", HTTP_X_TWILIO_SIGNATURE=signature)

    assert signed.status_code == HTTPStatus.NO_CONTENT, response_body(signed)
    assert delay_calls == []
    queue_item.refresh_from_db()
    assert queue_item.sms.message_sid == "SM903"
    assert queue_item.workflow_state.code == "succeeded"
