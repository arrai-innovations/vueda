"""Serializers for VDQ queue items, sent items, and related email and SMS details."""

__all__ = (
    "QUEUE_ITEM_CONTENT_RULE_FIELDS",
    "AnyMailQueueItemAttachmentSerializer",
    "AnyMailQueueItemSerializer",
    "ContentReadableMixin",
    "DefaultQueueItemSerializer",
    "DefaultSentItemSerializer",
    "QueueItemSerializer",
    "ReceiverSerializer",
    "SMSQueueItemSerializer",
    "SenderSerializer",
    "SentItemSerializer",
)

import swapper
from django.conf import settings
from rest_framework import serializers

from vueda.core.serializers import VuedaReadonlySerializer
from vueda.core.serializers import VuedaSerializer
from vueda.core.serializers.fields import FormattedNameField
from vueda.vdq.models import AnyMailQueueItem
from vueda.vdq.models import AnyMailQueueItemAttachment
from vueda.vdq.models import QueueItem
from vueda.vdq.models import SentItem
from vueda.vdq.models import SMSQueueItem
from vueda.vdq.registry import may_read_content


def _request_user(serializer):
    request = serializer.context.get("request")
    return getattr(request, "user", None)


def _hide_content(data, names, empty=None):
    for name in names:
        if name in data:
            data[name] = empty


class AnyMailQueueItemSerializer(VuedaReadonlySerializer):
    """
    The email detail of a queue item.

    ``text``, ``html``, and ``anymail_attachments`` are the email's content. They are ``null`` and an empty list
    unless the user may read the content, as ``vueda.vdq.registry.may_read_content`` decides.
    """

    text = serializers.CharField(read_only=True, allow_null=True)
    html = serializers.CharField(read_only=True, allow_null=True)
    anymail_attachments = serializers.SerializerMethodField()

    class Meta(VuedaReadonlySerializer.Meta):
        model = AnyMailQueueItem
        fields = [
            "queue_item",
            "subject",
            "text",
            "html",
            "message_id",
            "anymail_attachments",
        ]
        read_only_fields = fields

    def get_anymail_attachments(self, obj):
        qs = obj.attachments.all()
        return AnyMailQueueItemAttachmentSerializer(qs, many=True, context=self.context).data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not may_read_content(_request_user(self), instance.queue_item):
            _hide_content(data, ("text", "html"))
            _hide_content(data, ("anymail_attachments",), empty=[])
        return data


class AnyMailQueueItemAttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = AnyMailQueueItemAttachment
        fields = [
            "filename",
            "url",
        ]
        read_only_fields = fields

    def get_url(self, obj):
        request = self.context.get("request")
        return request.build_absolute_uri(f"{settings.VDQ_URL}/attachments/{obj.pk}/")


class SMSQueueItemSerializer(VuedaReadonlySerializer):
    """
    The SMS detail of a queue item.

    ``body`` is the message's content. It is ``null`` unless the user may read the content, as
    ``vueda.vdq.registry.may_read_content`` decides.
    """

    body = serializers.CharField(read_only=True, allow_null=True)

    class Meta(VuedaReadonlySerializer.Meta):
        model = SMSQueueItem
        fields = [
            "id",
            "body",
        ]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not may_read_content(_request_user(self), instance.queue_item):
            _hide_content(data, ("body",))
        return data


class SenderSerializer(VuedaReadonlySerializer):
    class Meta(VuedaReadonlySerializer.Meta):
        model = swapper.load_model("vueda_vdq", "Sender")
        fields = ["id", "email", "name", "cell"]
        read_only_fields = fields


class ReceiverSerializer(VuedaReadonlySerializer):
    class Meta(VuedaReadonlySerializer.Meta):
        model = swapper.load_model("vueda_vdq", "Receiver")
        fields = ["id", "email", "name", "cell"]
        read_only_fields = fields


class ContentReadableMixin(serializers.Serializer):
    """Adds ``content_readable``, which says whether the requesting user may read the item's content now."""

    content_readable = serializers.SerializerMethodField()

    def get_content_readable(self, obj) -> bool:
        return may_read_content(_request_user(self), obj)


QUEUE_ITEM_CONTENT_RULE_FIELDS = [
    "email_code",
    "category",
    "content_expires_at",
    "initiated_by",
    "content_readable",
]


class DefaultQueueItemSerializer(ContentReadableMixin, VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = QueueItem
        fields = (
            [
                "id",
                "sender",
                "receiver",
                "method",
                "result",
                "queued",
                "last_updated",
                "done_since",
                "anymail",
                "sms",
                "retry_delay",
                "formatted_name",
            ]
            + QUEUE_ITEM_CONTENT_RULE_FIELDS
            + VuedaSerializer.Meta.fields
        )
        read_only_fields = fields

        expandable_fields = {
            "anymail": (AnyMailQueueItemSerializer, {}),
            "sender": (SenderSerializer, {}),
            "receiver": (ReceiverSerializer, {}),
            "sms": (SMSQueueItemSerializer, {}),
        }

    def get_attachments(self, obj):
        if not hasattr(obj, "anymail"):
            return []
        qs = AnyMailQueueItemAttachment.objects.filter(anymail_queue_items=obj.anymail)
        return AnyMailQueueItemAttachmentSerializer(qs, many=True, context=self.context).data


QueueItemSerializer = getattr(settings, "QUEUE_ITEM_SERIALIZER", DefaultQueueItemSerializer)


class DefaultSentItemSerializer(QueueItemSerializer):
    # QueueItemSerializer comes from the QUEUE_ITEM_SERIALIZER setting, so a project's serializer
    # may declare its own formatted_name for QueueItem. SentItem names its rows itself, so this
    # declaration keeps that field from being inherited. Keep it even though VuedaSerializer builds
    # the same field for an undeclared formatted_name.
    formatted_name = FormattedNameField()
    # Declared here too, because a project's QUEUE_ITEM_SERIALIZER may not include ContentReadableMixin.
    content_readable = serializers.SerializerMethodField()

    def get_content_readable(self, obj) -> bool:
        return may_read_content(_request_user(self), obj)

    class Meta(VuedaSerializer.Meta):
        model = SentItem
        fields = (
            [
                "id",
                "sender",
                "receiver",
                "method",
                "result",
                "queued",
                "last_updated",
                "done_since",
                "anymail",
                "sms",
                "formatted_name",
            ]
            + QUEUE_ITEM_CONTENT_RULE_FIELDS
            + VuedaSerializer.Meta.fields
        )
        read_only_fields = fields

        expandable_fields = {
            "anymail": (AnyMailQueueItemSerializer, {}),
            "sender": (SenderSerializer, {}),
            "receiver": (ReceiverSerializer, {}),
            "sms": (SMSQueueItemSerializer, {}),
        }


SentItemSerializer = getattr(settings, "SENT_ITEM_SERIALIZER", DefaultSentItemSerializer)
