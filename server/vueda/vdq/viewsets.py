"""ViewSets for the VDQ send queue and sent items."""

__all__ = (
    "DefaultSendQueueViewSet",
    "DefaultSentItemViewSet",
    "SendQueueViewSet",
    "SentItemViewSet",
)

from django.conf import settings
from django.db import transaction
from django.db.transaction import atomic
from rest_framework import status as drf_status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from vueda.core.decorators import action
from vueda.core.open_api import conditional_extend_schema_decorator
from vueda.core.permissions import ObjectPermissions
from vueda.core.serializers import PrimaryKeyListSerializer
from vueda.core.viewsets import VuedaReadOnlyViewSet
from vueda.vdq.constants import QUEUE_ITEM_DONE_STATES
from vueda.vdq.filtersets import SendQueueFilterSet
from vueda.vdq.filtersets import SentQueueFilterSet
from vueda.vdq.models import QueueItem
from vueda.vdq.models import SentItem
from vueda.vdq.permissions import QueueItemObjectPermission
from vueda.vdq.schedulers import schedule_queue_item
from vueda.vdq.serializers import QueueItemSerializer
from vueda.vdq.serializers import SentItemSerializer


class DefaultSendQueueViewSet(VuedaReadOnlyViewSet):
    queryset = QueueItem.objects.select_related("receiver")
    serializer_class = QueueItemSerializer
    permission_classes = [ObjectPermissions]
    search_fields = ["receiver__name", "receiver__email", "result"]
    # Oldest first: a send queue is worked from the front, so the item waiting longest reads first.
    # Declared here rather than as an `order_by()` on the queryset above, because DRF's ordering
    # backend reads a view's `ordering` and nothing else — an ordering carried only by the queryset
    # still reaches the response, but `model_ordering.default` would report QueueItem.Meta.ordering
    # ("-queued", "-last_updated") instead, which no list request here applies.
    ordering = ["queued"]
    ordering_fields = ["queued", "last_updated"]
    filterset_class = SendQueueFilterSet
    permit_list_expands = ["anymail", "sender", "receiver", "sms"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if not hasattr(self, "request"):
            return queryset

        # A detail route shows any queue item, including a done one. Only the list leaves done items out.
        if self.get_lookup_value() is not None:
            return queryset
        return queryset.exclude(object_states_proxy__state__code__in=QUEUE_ITEM_DONE_STATES)


SendQueueViewSet = getattr(settings, "SEND_QUEUE_VIEWSET", DefaultSendQueueViewSet)


class DefaultSentItemViewSet(VuedaReadOnlyViewSet):
    queryset = SentItem.objects.select_related("receiver")
    serializer_class = SentItemSerializer
    permission_classes = [QueueItemObjectPermission]
    search_fields = ["receiver__name", "receiver__email", "result"]
    # Same order, and declared the same way, as the send queue this list is the tail of. See
    # DefaultSendQueueViewSet.ordering.
    ordering = ["queued"]
    ordering_fields = ["queued", "last_updated"]
    filterset_class = SentQueueFilterSet
    permit_list_expands = ["anymail", "sender", "receiver", "sms"]

    @conditional_extend_schema_decorator(summary="Resend sent item(s)")
    @atomic
    @action(detail=True, bulk=True, methods=["post"])
    def resend(self, request, **kwargs):
        """
        Queue a copy of each sent item to be sent again.

        An item whose content has expired, such as a password reset email whose link has expired, cannot be sent
        again. The request then answers ``400`` and queues nothing.
        """
        if self.get_lookup_value() is not None:
            queue_items = [self.get_object()]
        else:
            serializer = PrimaryKeyListSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            queue_items = [get_object_or_404(self.queryset, pk=pk) for pk in serializer.validated_data["pks"]]

        expired = [queue_item.pk for queue_item in queue_items if queue_item.content_expired()]
        if expired:
            raise ValidationError(
                {"pks": [f"The content of sent item {pk} has expired, so it cannot be sent again." for pk in expired]}
            )
        with transaction.atomic():
            for queue_item in queue_items:
                schedule_queue_item(queue_item.clone())

        return Response(status=drf_status.HTTP_200_OK, data={"message": "Successfully Queued."})


SentItemViewSet = getattr(settings, "SENT_ITEM_VIEWSET", DefaultSentItemViewSet)
