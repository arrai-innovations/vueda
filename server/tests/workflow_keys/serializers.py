from tests.workflow_keys import models
from vueda.core.serializers import VuedaSerializer


class IntegerKeyTicketSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.IntegerKeyTicket
        fields = ["number", "name"] + VuedaSerializer.Meta.fields


class TextKeyTicketSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.TextKeyTicket
        fields = ["code", "name"] + VuedaSerializer.Meta.fields


class UUIDKeyTicketSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.UUIDKeyTicket
        fields = ["id", "name"] + VuedaSerializer.Meta.fields


class CompositeKeyTicketSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.CompositeKeyTicket
        fields = ["pk", "batch", "number", "name"] + VuedaSerializer.Meta.fields
