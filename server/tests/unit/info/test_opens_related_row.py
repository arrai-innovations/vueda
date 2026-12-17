"""
The ``opens_related_row`` value in model info, which reports whether the related model's routes can open a row by
the value of a relation field.
"""

from http import HTTPStatus

import pytest
from django.conf import settings
from rest_framework import serializers
from rest_framework.mixins import ListModelMixin
from rest_framework.reverse import reverse
from rest_framework.viewsets import GenericViewSet

from tests.conftest import response_body
from tests.store import models as store_models
from tests.store.serializers import DistributorSerializer
from tests.store.serializers import SpecialCareSerializer
from vueda import info
from vueda.core.serializers import VuedaPrimaryKeyRelatedField
from vueda.core.serializers import VuedaSerializer
from vueda.core.serializers import VuedaSlugRelatedField
from vueda.core.viewsets import VuedaViewSet


class PrimaryKeyProductSerializer(VuedaSerializer):
    """``distributor`` is a foreign key and ``special_care`` is a many-to-many field. Both hold primary keys."""

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "distributor", "special_care"]


class SlugProductSerializer(VuedaSerializer):
    """``distributor`` holds a distributor's name, and ``special_care`` holds the codes of special cares."""

    distributor = VuedaSlugRelatedField(slug_field="name", queryset=store_models.Distributor.objects.all())
    special_care = VuedaSlugRelatedField(slug_field="code", queryset=store_models.SpecialCare.objects.all(), many=True)

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "distributor", "special_care"]


class FormattedKeyProductSerializer(VuedaSerializer):
    """``distributor`` and ``special_care`` hold primary keys in the form that a ``pk_field`` gives them."""

    distributor = VuedaPrimaryKeyRelatedField(
        pk_field=serializers.CharField(), queryset=store_models.Distributor.objects.all()
    )
    special_care = VuedaPrimaryKeyRelatedField(
        pk_field=serializers.CharField(), queryset=store_models.SpecialCare.objects.all(), many=True
    )

    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name", "distributor", "special_care"]


class DistributorViewSet(VuedaViewSet):
    queryset = store_models.Distributor.objects.all()
    serializer_class = DistributorSerializer


class DistributorByIdViewSet(DistributorViewSet):
    lookup_field = "id"


class DistributorByNameViewSet(DistributorViewSet):
    lookup_field = "name"


class DistributorListOnlyViewSet(ListModelMixin, GenericViewSet):
    queryset = store_models.Distributor.objects.all()
    serializer_class = DistributorSerializer


class SpecialCareViewSet(VuedaViewSet):
    queryset = store_models.SpecialCare.objects.all()
    serializer_class = SpecialCareSerializer


class SpecialCareByIdViewSet(SpecialCareViewSet):
    lookup_field = "id"


class SpecialCareByCodeViewSet(SpecialCareViewSet):
    lookup_field = "code"


class SpecialCareListOnlyViewSet(ListModelMixin, GenericViewSet):
    queryset = store_models.SpecialCare.objects.all()
    serializer_class = SpecialCareSerializer


@pytest.fixture(autouse=True)
def empty_registry():
    info.registration.get_empty_registry()
    yield
    info.registration.get_empty_registry()


@pytest.fixture
def product_fields(client_with_permissions):
    def get_product_fields(serializer_class):
        """Return the product's ``model_fields``, read by a user with no permission on the related models."""
        info.register_serializer(serializer_class)
        response = client_with_permissions("store.read_product").get(
            reverse("info.model_info-detail", args=("store", "product")),
            {settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_fields"},
            format="json",
        )
        assert response.status_code == HTTPStatus.OK, response_body(response)
        return response.data["model_fields"]

    return get_product_fields


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("distributor_viewset", "special_care_viewset", "opens_related_row"),
    [
        pytest.param(DistributorViewSet, SpecialCareViewSet, True, id="default_lookup"),
        pytest.param(DistributorByIdViewSet, SpecialCareByIdViewSet, True, id="primary_key_field_lookup"),
        pytest.param(DistributorByNameViewSet, SpecialCareByCodeViewSet, False, id="custom_lookup"),
        pytest.param(DistributorListOnlyViewSet, SpecialCareListOnlyViewSet, False, id="no_retrieve"),
    ],
)
def test_a_primary_key_relation_follows_the_related_viewset(
    product_fields, distributor_viewset, special_care_viewset, opens_related_row
):
    info.register(DistributorSerializer, distributor_viewset)
    info.register(SpecialCareSerializer, special_care_viewset)

    fields = product_fields(PrimaryKeyProductSerializer)

    assert fields["distributor"]["opens_related_row"] is opens_related_row
    assert fields["special_care"]["many"] is True
    assert fields["special_care"]["opens_related_row"] is opens_related_row


@pytest.mark.django_db
def test_a_related_model_without_a_viewset_opens_no_row(product_fields):
    info.register_serializer(DistributorSerializer)
    info.register_serializer(SpecialCareSerializer)

    fields = product_fields(PrimaryKeyProductSerializer)

    assert fields["distributor"]["opens_related_row"] is False
    assert fields["special_care"]["opens_related_row"] is False
    # The related model is still named, as it was before this value existed.
    assert (fields["distributor"]["app_label"], fields["distributor"]["model"]) == ("store", "distributor")
    assert (fields["special_care"]["app_label"], fields["special_care"]["model"]) == ("store", "specialcare")


@pytest.mark.django_db
def test_an_unregistered_related_model_opens_no_row(product_fields):
    fields = product_fields(PrimaryKeyProductSerializer)

    assert fields["distributor"]["opens_related_row"] is False
    assert fields["special_care"]["opens_related_row"] is False


@pytest.mark.django_db
def test_a_slug_relation_opens_no_row(product_fields):
    info.register(DistributorSerializer, DistributorViewSet)
    info.register(SpecialCareSerializer, SpecialCareViewSet)

    fields = product_fields(SlugProductSerializer)

    assert fields["distributor"]["opens_related_row"] is False
    assert fields["special_care"]["type_serializer"] == "ManyRelatedField"
    assert fields["special_care"]["opens_related_row"] is False


@pytest.mark.django_db
def test_a_primary_key_relation_with_a_pk_field_opens_no_row(product_fields):
    info.register(DistributorSerializer, DistributorViewSet)
    info.register(SpecialCareSerializer, SpecialCareViewSet)

    fields = product_fields(FormattedKeyProductSerializer)

    assert fields["distributor"]["opens_related_row"] is False
    assert fields["special_care"]["opens_related_row"] is False


@pytest.mark.django_db
def test_only_a_field_with_queryset_choices_reports_the_value(product_fields):
    fields = product_fields(PrimaryKeyProductSerializer)

    assert "opens_related_row" not in fields["name"]
