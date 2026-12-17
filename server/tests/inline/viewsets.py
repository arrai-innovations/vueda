from rest_framework.response import Response

from tests.inline import models
from tests.inline import serializers
from vueda.core.decorators import action
from vueda.core.viewsets import VuedaViewSet


class InlineContactViewSet(VuedaViewSet):
    queryset = models.InlineContact.objects.all()
    serializer_class = serializers.InlineContactSerializer


class InlineAddressViewSet(VuedaViewSet):
    queryset = models.InlineAddress.objects.all()
    serializer_class = serializers.InlineAddressSerializer


class InlineTagViewSet(VuedaViewSet):
    queryset = models.InlineTag.objects.all()
    serializer_class = serializers.InlineTagSerializer


class InlineAttachmentViewSet(VuedaViewSet):
    queryset = models.InlineAttachment.objects.all()
    serializer_class = serializers.InlineAttachmentSerializer


class InlineParentAttachmentsViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentAttachmentsSerializer


class InlineParentLinesViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentLinesSerializer


class InlineParentTagsViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentTagsSerializer


class InlineParentNoteViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentNoteSerializer


class InlineParentNoteDefaultViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentNoteDefaultSerializer


class InlineParentNoteNullableViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentNoteNullableSerializer


class InlineParentMemoViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentMemoSerializer


class InlineParentBadgeViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentBadgeSerializer


class InlineParentContactViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentContactSerializer


class InlineParentAddressViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentAddressSerializer


class InlineParentDeclaredContactViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentDeclaredContactSerializer


class InlineParentNotNullContactViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentNotNullContactSerializer


class InlineParentBulkViewSet(VuedaViewSet):
    queryset = models.InlineParent.objects.all()
    serializer_class = serializers.InlineParentBulkSerializer

    @action(detail=False, methods=["post"])
    def create_many(self, request):
        """Create a list of parents with ``many=True``, as an integrator's own bulk endpoint would."""
        serializer = self.get_serializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=201)


class InlineLineParentViewSet(VuedaViewSet):
    queryset = models.InlineLine.objects.all()
    serializer_class = serializers.InlineLineParentSerializer
