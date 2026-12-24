"""Deletion of the content of VDQ queue items whose content has expired."""

__all__ = (
    "SENDING_GRACE",
    "delete_expired_queue_item_content",
)

from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from vueda.vdq.models import AnyMailQueueItem
from vueda.vdq.models import AnyMailQueueItemAttachment
from vueda.vdq.models import QueueItem
from vueda.vdq.models import SMSQueueItem


# How long after its content expires an item in ``sending`` keeps that content, so that a send in progress can read it.
SENDING_GRACE = timedelta(hours=1)


def delete_expired_queue_item_content(now=None) -> int:
    """
    Delete the content of the queue items whose content expired at or before ``now``, and return how many there were.

    ``now`` defaults to the current time. The content is the email's ``text`` and ``html``, the SMS's ``body``, and the
    email's links to attachments. An attachment that no queue item links any more is deleted, file included. Each
    item gets ``content_deleted_at``, so a later run skips it. An item that another transaction holds locked is left
    for a later run.

    An item in ``sending`` keeps its content until ``SENDING_GRACE`` after it expired. The send task releases the
    item's row lock before it reads the content, so a cleanup in that gap would send an empty email. An item that a
    stopped worker left in ``sending`` still loses its content once the grace has passed.
    """
    if now is None:
        now = timezone.now()
    sending = QueueItem.objects.filter(object_states_proxy__state__code="sending").values("pk")
    with transaction.atomic():
        pks = list(
            QueueItem.objects.select_for_update(skip_locked=True, of=("self",))
            .filter(content_deleted_at__isnull=True, content_expires_at__lte=now)
            .exclude(Q(pk__in=sending) & Q(content_expires_at__gt=now - SENDING_GRACE))
            .values_list("pk", flat=True)
        )
        if not pks:
            return 0

        AnyMailQueueItem.objects.filter(queue_item_id__in=pks).update(text="", html="")
        SMSQueueItem.objects.filter(queue_item_id__in=pks).update(body="")

        links = AnyMailQueueItemAttachment.anymail_queue_items.through.objects.filter(
            anymailqueueitem__queue_item_id__in=pks
        )
        attachment_pks = set(links.values_list("anymailqueueitemattachment_id", flat=True))
        links.delete()
        for attachment in AnyMailQueueItemAttachment.objects.filter(
            pk__in=attachment_pks, anymail_queue_items__isnull=True
        ):
            if attachment.attachment:
                attachment.attachment.delete(save=False)
            attachment.delete()

        QueueItem.objects.filter(pk__in=pks).update(content_deleted_at=now)
    return len(pks)
