import tests.workflow_keys.models as my_models
import tests.workflow_keys.serializers as my_serializers
from vueda.core.filters import VuedaCompositePrimaryKeyFilterSet
from vueda.core.filters import VuedaFilterSet
from vueda.core.viewsets import VuedaViewSet


# Each model enables workflow, so each filterset receives the workflow_state filter.


class IntegerKeyTicketFilterSet(VuedaFilterSet):
    class Meta:
        model = my_models.IntegerKeyTicket
        fields = ["name"]


class IntegerKeyTicketViewSet(VuedaViewSet):
    queryset = my_models.IntegerKeyTicket.objects.all()
    serializer_class = my_serializers.IntegerKeyTicketSerializer
    filterset_class = IntegerKeyTicketFilterSet


class TextKeyTicketFilterSet(VuedaFilterSet):
    class Meta:
        model = my_models.TextKeyTicket
        fields = ["name"]


class TextKeyTicketViewSet(VuedaViewSet):
    queryset = my_models.TextKeyTicket.objects.all()
    serializer_class = my_serializers.TextKeyTicketSerializer
    filterset_class = TextKeyTicketFilterSet


class UUIDKeyTicketFilterSet(VuedaFilterSet):
    class Meta:
        model = my_models.UUIDKeyTicket
        fields = ["name"]


class UUIDKeyTicketViewSet(VuedaViewSet):
    queryset = my_models.UUIDKeyTicket.objects.all()
    serializer_class = my_serializers.UUIDKeyTicketSerializer
    filterset_class = UUIDKeyTicketFilterSet


class CompositeKeyTicketFilterSet(VuedaCompositePrimaryKeyFilterSet):
    class Meta:
        model = my_models.CompositeKeyTicket
        fields = ["name"]


class CompositeKeyTicketViewSet(VuedaViewSet):
    queryset = my_models.CompositeKeyTicket.objects.all()
    serializer_class = my_serializers.CompositeKeyTicketSerializer
    filterset_class = CompositeKeyTicketFilterSet
