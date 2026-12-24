from datetime import timedelta
from http import HTTPStatus

import pytest
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone

from tests.conftest import response_body
from vueda.user.adapters import DefaultUserAdapter
from vueda.vdq import registry
from vueda.vdq.checks import check_email_registry
from vueda.vdq.content import SENDING_GRACE
from vueda.vdq.content import delete_expired_queue_item_content
from vueda.vdq.models import AnyMailQueueItem
from vueda.vdq.models import AnyMailQueueItemAttachment
from vueda.vdq.models import QueueItem
from vueda.vdq.models import SentItem
from vueda.vdq.models import SMSQueueItem
from vueda.vdq.schedulers import add_abstract_email
from vueda.vdq.tasks import send_message


QUEUE_LIST_PERMISSIONS = ("vueda_vdq.list_queueitem", "vueda_vdq.list_anymailqueueitem", "vueda_vdq.list_smsqueueitem")


class AdapterThatAddsACodeInInit(DefaultUserAdapter):
    def __init__(self):
        super().__init__()
        self.template_prefix_mapping = {**self.template_prefix_mapping, "invoice_reminder": "email/invoice_reminder"}


@pytest.fixture
def isolated_registry(monkeypatch):
    """Let a test register categories, emails, and overrides without changing them for other tests."""
    monkeypatch.setattr(registry, "_categories", dict(registry._categories))
    monkeypatch.setattr(registry, "_emails", dict(registry._emails))
    monkeypatch.setattr(registry, "_overrides", dict(registry._overrides))


def queue_email(sender, receiver, email_code, text="Reset link: https://example.com/reset/secret"):
    [queue_item] = add_abstract_email(
        sender, [receiver], "Reset your password", text, html=f"<p>{text}</p>", email_code=email_code
    )
    return queue_item


def queue_sms(sender, receiver, email_code, body="Your code is 123456"):
    queue_item = QueueItem.objects.create(
        sender=sender,
        receiver=receiver,
        method="sms",
        email_code=email_code,
        category=registry.email_category_name(email_code),
        content_expires_at=registry.content_expires_at(email_code),
    )
    SMSQueueItem.objects.create(queue_item=queue_item, body=body, media_url=None, message_sid="SM1")
    return queue_item


def list_queue(client, expand):
    response = client.get(reverse("vueda_vdq.queueitem-list"), {"e": expand})
    assert response.status_code == HTTPStatus.OK, response_body(response)
    [result] = response.data["results"]
    return result


class TestVuedaRegistrations:
    def test_vueda_emails_that_carry_a_secret_are_security_emails(self):
        for code in ("forgot_password", "password_reset", "welcome_user", "totp_code"):
            assert registry.email_category_name(code) == registry.SECURITY_CATEGORY

    def test_an_unregistered_or_empty_email_code_is_a_security_email(self):
        assert registry.email_category_name("monthly_report") == registry.SECURITY_CATEGORY
        assert registry.email_category_name("") == registry.SECURITY_CATEGORY
        assert registry.content_expires_at("monthly_report") is None

    def test_reset_and_welcome_content_expires_with_the_reset_link(self, settings):
        settings.PASSWORD_RESET_TIMEOUT = 600
        queued = timezone.now()

        for code in ("forgot_password", "password_reset", "welcome_user"):
            assert registry.content_expires_at(code, queued) == queued + timedelta(seconds=600)

    def test_sign_in_code_content_expires_with_the_code(self, settings):
        settings.VUEDA_MFA_SENT_CODE_TIMEOUT = 120
        queued = timezone.now()

        assert registry.content_expires_at("totp_code", queued) == queued + timedelta(seconds=120)

    def test_vueda_registrations_pass_the_system_checks(self):
        assert check_email_registry(None) == []


@pytest.mark.usefixtures("isolated_registry")
class TestRegistry:
    def test_a_project_cannot_change_a_vueda_category(self):
        with pytest.raises(ImproperlyConfigured, match="'security' is already registered"):
            registry.register_email_category("security", content_permission="vueda_vdq.read_standard_content")

    def test_registering_the_same_values_again_does_nothing(self):
        registry.register_email_category("security", content_permission="vueda_vdq.read_security_content")
        totp_code = registry.get_registered_email("totp_code")
        registry.register_email("totp_code", category="security", content_expires_after=totp_code.content_expires_after)
        registry.override_email_category("totp_code", "security")
        registry.override_email_category("totp_code", "security")

        assert registry.email_category_name("totp_code") == "security"

    def test_an_email_code_cannot_be_registered_twice_with_other_values(self):
        with pytest.raises(ImproperlyConfigured, match="override_email_category"):
            registry.register_email("forgot_password", category="standard")

    def test_an_override_moves_a_vueda_email_into_a_project_category_and_keeps_its_expiry(self, settings):
        settings.PASSWORD_RESET_TIMEOUT = 600
        registry.register_email_category("support_security", content_permission="vueda_vdq.read_security_content")
        queued = timezone.now()

        registry.override_email_category("forgot_password", "support_security")

        assert registry.email_category_name("forgot_password") == "support_security"
        assert registry.content_expires_at("forgot_password", queued) == queued + timedelta(seconds=600)

    def test_an_email_cannot_be_overridden_into_two_categories(self):
        registry.override_email_category("forgot_password", "security")

        with pytest.raises(ImproperlyConfigured, match="already has its category overridden"):
            registry.override_email_category("forgot_password", "standard")


@pytest.mark.usefixtures("isolated_registry")
class TestRegistryChecks:
    def check_ids(self):
        return [message.id for message in check_email_registry(None)]

    def test_reports_an_email_in_an_unregistered_category(self):
        registry.register_email("monthly_report", category="reports")

        assert self.check_ids() == ["vueda_vdq.E001"]

    def test_reports_an_override_of_an_unregistered_email(self):
        registry.override_email_category("monthly_report", "standard")

        assert self.check_ids() == ["vueda_vdq.E002"]

    def test_reports_an_override_into_an_unregistered_category(self):
        registry.override_email_category("forgot_password", "support_security")

        assert self.check_ids() == ["vueda_vdq.E003"]

    def test_reports_a_content_permission_that_no_model_declares(self):
        registry.register_email_category("reports", content_permission="vueda_vdq.read_report_content")

        assert self.check_ids() == ["vueda_vdq.E004"]

    def test_warns_about_an_adapter_email_that_is_not_registered(self, monkeypatch):
        monkeypatch.delitem(registry._emails, "welcome_user")

        assert self.check_ids() == ["vueda_vdq.W001"]

    def test_warns_about_an_email_code_that_the_adapter_adds_in_init(self, settings):
        settings.VUEDA_USER_ADAPTER = f"{__name__}.AdapterThatAddsACodeInInit"

        messages = check_email_registry(None)

        assert [(message.id, "'invoice_reminder'" in message.msg) for message in messages] == [("vueda_vdq.W001", True)]


@pytest.mark.django_db
class TestReadingContent:
    def test_queue_permissions_alone_show_who_and_what_but_not_the_content(
        self, client_with_permissions, sender, receiver
    ):
        queue_item = queue_email(sender, receiver, "forgot_password")
        client = client_with_permissions(*QUEUE_LIST_PERMISSIONS)

        result = list_queue(client, "anymail")

        assert result["id"] == queue_item.pk
        assert result["category"] == "security"
        assert result["email_code"] == "forgot_password"
        assert result["content_readable"] is False
        assert result["anymail"]["subject"] == "Reset your password"
        assert result["anymail"]["text"] is None
        assert result["anymail"]["html"] is None
        assert result["anymail"]["anymail_attachments"] == []

    def test_the_standard_content_permission_does_not_read_a_security_email(
        self, client_with_permissions, sender, receiver
    ):
        queue_email(sender, receiver, "forgot_password")
        client = client_with_permissions(*QUEUE_LIST_PERMISSIONS, "vueda_vdq.read_standard_content")

        result = list_queue(client, "anymail")

        assert result["content_readable"] is False
        assert result["anymail"]["text"] is None

    @pytest.mark.parametrize("email_code", [None, ""])
    def test_a_message_queued_without_a_code_is_hidden_from_the_standard_permission(
        self, client_with_permissions, sender, receiver, email_code
    ):
        # An adapter that overrides send_mail and calls add_email without email_code queues messages like this one,
        # including the reset email from forgot-password/.
        [queue_item] = add_abstract_email(sender, [receiver], "Reset your password", "Link", email_code=email_code)
        client = client_with_permissions(*QUEUE_LIST_PERMISSIONS, "vueda_vdq.read_standard_content")

        result = list_queue(client, "anymail")

        queue_item.refresh_from_db()
        assert (queue_item.email_code, queue_item.category) == ("", "security")
        assert result["anymail"]["text"] is None

    @pytest.mark.usefixtures("isolated_registry")
    def test_the_standard_content_permission_reads_a_registered_standard_email(
        self, client_with_permissions, sender, receiver
    ):
        registry.register_email("monthly_report", category="standard")
        queue_email(sender, receiver, "monthly_report", text="Your monthly report")
        client = client_with_permissions(*QUEUE_LIST_PERMISSIONS, "vueda_vdq.read_standard_content")

        result = list_queue(client, "anymail")

        assert result["content_readable"] is True
        assert result["anymail"]["text"] == "Your monthly report"
        assert result["anymail"]["html"] == "<p>Your monthly report</p>"

    def test_the_security_content_permission_reads_a_security_email_until_it_expires(
        self, client_with_permissions, sender, receiver
    ):
        queue_item = queue_email(sender, receiver, "forgot_password")
        client = client_with_permissions(*QUEUE_LIST_PERMISSIONS, "vueda_vdq.read_security_content")

        before_expiry = list_queue(client, "anymail")
        QueueItem.objects.filter(pk=queue_item.pk).update(content_expires_at=timezone.now() - timedelta(seconds=1))
        after_expiry = list_queue(client, "anymail")

        assert before_expiry["anymail"]["text"] == "Reset link: https://example.com/reset/secret"
        assert after_expiry["content_readable"] is False
        assert after_expiry["anymail"]["text"] is None

    def test_an_sms_body_follows_the_same_rule(self, client_with_permissions, sms_sender, sms_receiver):
        queue_sms(sms_sender, sms_receiver, "totp_code")
        without_permission = client_with_permissions(*QUEUE_LIST_PERMISSIONS, "vueda_vdq.read_standard_content")
        with_permission = client_with_permissions(*QUEUE_LIST_PERMISSIONS, "vueda_vdq.read_security_content")

        assert list_queue(without_permission, "sms")["sms"]["body"] is None
        assert list_queue(with_permission, "sms")["sms"]["body"] == "Your code is 123456"

    def test_a_sent_item_hides_the_content_the_same_way(self, client_with_permissions, sender, receiver):
        queue_item = queue_email(sender, receiver, "forgot_password")
        queue_item.fast_transition("cancel")
        client = client_with_permissions(
            "vueda_vdq.list_sentitem", "vueda_vdq.list_anymailqueueitem", "vueda_vdq.read_standard_content"
        )

        response = client.get(reverse("sentitem-list"), {"e": "anymail"})

        assert response.status_code == HTTPStatus.OK, response_body(response)
        [result] = response.data["results"]
        assert result["content_readable"] is False
        assert result["anymail"]["text"] is None

    def test_an_item_in_an_unregistered_category_shows_no_content_even_to_a_superuser(
        self, api_client, sender, receiver, django_user_model
    ):
        queue_item = queue_email(sender, receiver, "monthly_report")
        QueueItem.objects.filter(pk=queue_item.pk).update(category="removed_category")
        superuser = django_user_model.objects.create_superuser(email="admin@domain.invalid", password="test-pass")
        api_client.force_authenticate(superuser)

        result = list_queue(api_client, "anymail")

        assert result["content_readable"] is False
        assert result["anymail"]["text"] is None

    @pytest.mark.usefixtures("isolated_registry")
    def test_a_category_policy_can_refuse_a_user_who_holds_the_permission(
        self, client_with_permissions, sender, receiver
    ):
        registry.register_email_category(
            "initiator_only",
            content_permission="vueda_vdq.read_standard_content",
            content_policy=lambda user, queue_item: queue_item.initiated_by_id == user.pk,
        )
        registry.register_email("payslip", category="initiator_only")
        queue_email(sender, receiver, "payslip", text="Your payslip")
        client = client_with_permissions(*QUEUE_LIST_PERMISSIONS, "vueda_vdq.read_standard_content")

        result = list_queue(client, "anymail")

        assert result["content_readable"] is False
        assert result["anymail"]["text"] is None


@pytest.fixture
def attachment_on_a_security_email(settings, tmp_path, sender, receiver):
    settings.MEDIA_ROOT = tmp_path
    queue_item = queue_email(sender, receiver, "forgot_password")
    attachment = AnyMailQueueItemAttachment.objects.create(
        attachment=ContentFile(b"attachment-data", name="doc.txt"),
        filename="doc.txt",
        mimetype="text/plain",
        content_id_string="cid",
    )
    queue_item.anymail.attachments.add(attachment)
    return attachment


@pytest.mark.django_db
def test_an_attachment_downloads_only_for_a_user_who_may_read_the_content(
    client_with_permissions, attachment_on_a_security_email
):
    url = reverse("private_attachment", kwargs={"pk": attachment_on_a_security_email.pk})

    without_content_permission = client_with_permissions(
        "vueda_vdq.read_queueitem", "vueda_vdq.read_standard_content"
    ).get(url)
    with_content_permission = client_with_permissions(
        "vueda_vdq.read_queueitem", "vueda_vdq.read_security_content"
    ).get(url)

    assert without_content_permission.status_code == HTTPStatus.NOT_FOUND, response_body(without_content_permission)
    assert with_content_permission.status_code == HTTPStatus.OK, response_body(with_content_permission)
    with_content_permission.close()


@pytest.mark.django_db
class TestExpiredContentIsNotSent:
    def test_resend_refuses_a_sent_item_whose_content_has_expired(
        self, monkeypatch, client_with_permissions, sender, receiver
    ):
        queue_item = queue_email(sender, receiver, "forgot_password")
        queue_item.fast_transition("cancel")
        QueueItem.objects.filter(pk=queue_item.pk).update(content_expires_at=timezone.now() - timedelta(seconds=1))
        scheduled = []
        monkeypatch.setattr("vueda.vdq.viewsets.schedule_queue_item", scheduled.append)
        client = client_with_permissions("vueda_vdq.can_resend")

        response = client.post(reverse("sentitem-resend", kwargs={"pk": queue_item.pk}), format="json")

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert scheduled == []
        assert QueueItem.objects.count() == 1

    def test_resend_keeps_the_original_expiry(self, monkeypatch, client_with_permissions, sender, receiver):
        queue_item = queue_email(sender, receiver, "forgot_password")
        queue_item.fast_transition("cancel")
        scheduled = []
        monkeypatch.setattr("vueda.vdq.viewsets.schedule_queue_item", scheduled.append)
        client = client_with_permissions("vueda_vdq.can_resend")

        response = client.post(reverse("sentitem-resend", kwargs={"pk": queue_item.pk}), format="json")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        [copy] = scheduled
        assert copy.category == "security"
        assert copy.email_code == "forgot_password"
        assert copy.content_expires_at == SentItem.objects.get(pk=queue_item.pk).content_expires_at

    def test_the_send_task_refuses_an_item_whose_content_has_expired(self, monkeypatch, sender, receiver):
        queue_item = queue_email(sender, receiver, "forgot_password")
        QueueItem.objects.filter(pk=queue_item.pk).update(content_expires_at=timezone.now() - timedelta(seconds=1))
        queue_item.refresh_from_db()
        monkeypatch.setattr("vueda.vdq.tasks.with_locked_queue_item", lambda pk, operation: operation(queue_item))
        monkeypatch.setattr("vueda.vdq.tasks.send_email", lambda qi: pytest.fail("send_email should not be called"))

        with pytest.raises(ValueError, match="expired before it was sent"):
            send_message(queue_item.pk, "email")

        assert queue_item.workflow_state.code == "queued"


@pytest.mark.django_db
class TestDeletingExpiredContent:
    def test_deletes_the_content_and_unshared_attachments_of_expired_items_only(
        self, settings, tmp_path, sender, receiver, sms_sender, sms_receiver
    ):
        settings.MEDIA_ROOT = tmp_path
        expired_email = queue_email(sender, receiver, "forgot_password")
        expired_sms = queue_sms(sms_sender, sms_receiver, "totp_code")
        current_email = queue_email(sender, receiver, "monthly_report", text="Your monthly report")
        only_expired = AnyMailQueueItemAttachment.objects.create(
            attachment=ContentFile(b"one", name="one.txt"), filename="one.txt", mimetype="text/plain"
        )
        shared = AnyMailQueueItemAttachment.objects.create(
            attachment=ContentFile(b"two", name="two.txt"), filename="two.txt", mimetype="text/plain"
        )
        expired_email.anymail.attachments.add(only_expired, shared)
        current_email.anymail.attachments.add(shared)
        only_expired_path = only_expired.attachment.path
        now = timezone.now()
        QueueItem.objects.filter(pk__in=(expired_email.pk, expired_sms.pk)).update(
            content_expires_at=now - timedelta(seconds=1)
        )

        deleted = delete_expired_queue_item_content(now)

        assert deleted == 2  # noqa: PLR2004
        expired_detail = AnyMailQueueItem.objects.get(queue_item=expired_email)
        assert (expired_detail.subject, expired_detail.text, expired_detail.html) == ("Reset your password", "", "")
        assert list(expired_detail.attachments.all()) == []
        assert SMSQueueItem.objects.get(queue_item=expired_sms).body == ""
        assert not AnyMailQueueItemAttachment.objects.filter(pk=only_expired.pk).exists()
        assert not (tmp_path / only_expired_path).exists()
        assert list(current_email.anymail.attachments.all()) == [shared]
        assert AnyMailQueueItem.objects.get(queue_item=current_email).text == "Your monthly report"
        assert QueueItem.objects.get(pk=expired_email.pk).content_deleted_at == now
        assert QueueItem.objects.get(pk=current_email.pk).content_deleted_at is None

    def test_keeps_the_content_of_an_item_that_is_being_sent_until_the_grace_has_passed(self, sender, receiver):
        sending = queue_email(sender, receiver, "forgot_password")
        stuck = queue_email(sender, receiver, "forgot_password")
        for queue_item in (sending, stuck):
            queue_item.fast_transition("send")
        now = timezone.now()
        QueueItem.objects.filter(pk=sending.pk).update(content_expires_at=now - timedelta(seconds=1))
        QueueItem.objects.filter(pk=stuck.pk).update(content_expires_at=now - SENDING_GRACE - timedelta(seconds=1))

        deleted = delete_expired_queue_item_content(now)

        assert deleted == 1
        assert AnyMailQueueItem.objects.get(queue_item=sending).text != ""
        assert AnyMailQueueItem.objects.get(queue_item=stuck).text == ""

    def test_a_second_run_finds_nothing_to_delete(self, sender, receiver):
        queue_item = queue_email(sender, receiver, "forgot_password")
        now = timezone.now()
        QueueItem.objects.filter(pk=queue_item.pk).update(content_expires_at=now - timedelta(seconds=1))

        assert delete_expired_queue_item_content(now) == 1
        assert delete_expired_queue_item_content(now) == 0


def test_no_history_table_stores_email_or_sms_content():
    content_models = {AnyMailQueueItem, SMSQueueItem}
    event_models = [
        model
        for model in apps.get_app_config("vueda_vdq").get_models()
        if any(field.name == "pgh_obj" for field in model._meta.get_fields())
    ]

    assert event_models, "the queue item history tables were not found"
    for event_model in event_models:
        tracked = event_model._meta.get_field("pgh_obj").related_model
        assert tracked not in content_models
        assert not {"text", "html", "body"} & {field.name for field in event_model._meta.get_fields()}
