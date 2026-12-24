"""Migrations of ``vueda_vdq`` keep the rows that a project already holds."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from vueda.vdq.models import QueueItem
from vueda.vdq.models import Sender


BEFORE_WIDENING = ("vueda_vdq", "0007_queueitemevent_receiverevent_senderevent_and_more")
SMALLINT_MAX = 32767


@pytest.mark.lean_database
@pytest.mark.django_db(transaction=True)
def test_widening_object_id_keeps_existing_origin_links():
    """
    A queue item that links to an origin before ``object_id`` widens still links to it afterwards, and so does the
    history event that recorded it.
    """
    call_command("migrate", *BEFORE_WIDENING, verbosity=0)
    old_apps = MigrationExecutor(connection).loader.project_state(BEFORE_WIDENING).apps
    old_sender = old_apps.get_model("vueda_vdq", "Sender").objects.create(email="sender@domain.invalid")
    old_receiver = old_apps.get_model("vueda_vdq", "Receiver").objects.create(email="receiver@domain.invalid")
    origin_type = ContentType.objects.get_for_model(Sender)
    queue_item_pk = (
        old_apps.get_model("vueda_vdq", "QueueItem")
        .objects.create(
            sender_id=old_sender.pk,
            receiver_id=old_receiver.pk,
            method="email",
            content_type_id=origin_type.pk,
            object_id=SMALLINT_MAX,
        )
        .pk
    )

    call_command("migrate", "vueda_vdq", verbosity=0)

    queue_item = QueueItem.objects.get(pk=queue_item_pk)
    assert (queue_item.content_type, queue_item.object_id) == (origin_type, SMALLINT_MAX)
    assert list(queue_item.events.values_list("content_type", "object_id")) == [(origin_type.pk, SMALLINT_MAX)]


BEFORE_CONTENT_RULES = ("vueda_vdq", "0008_alter_queueitem_object_id_and_more")


@pytest.mark.lean_database
@pytest.mark.django_db(transaction=True)
def test_queue_items_from_before_content_rules_are_security_items():
    """
    VDQ did not record which email a queue item held before the content rules existed, so an old item could hold a
    password reset link. Each old item gets the ``security`` category. So does a new item that is created without a
    category, because nothing classified it.
    """
    call_command("migrate", *BEFORE_CONTENT_RULES, verbosity=0)
    old_apps = MigrationExecutor(connection).loader.project_state(BEFORE_CONTENT_RULES).apps
    old_sender = old_apps.get_model("vueda_vdq", "Sender").objects.create(email="sender@domain.invalid")
    old_receiver = old_apps.get_model("vueda_vdq", "Receiver").objects.create(email="receiver@domain.invalid")
    old_queue_item_pk = (
        old_apps.get_model("vueda_vdq", "QueueItem")
        .objects.create(sender_id=old_sender.pk, receiver_id=old_receiver.pk, method="email")
        .pk
    )

    call_command("migrate", "vueda_vdq", verbosity=0)

    old_queue_item = QueueItem.objects.get(pk=old_queue_item_pk)
    new_queue_item = QueueItem.objects.create(sender_id=old_sender.pk, receiver_id=old_receiver.pk, method="email")
    assert (old_queue_item.category, old_queue_item.content_expires_at) == ("security", None)
    new_queue_item.refresh_from_db()
    assert new_queue_item.category == "security"
