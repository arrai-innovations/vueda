"""
The field choices endpoint labels the values of a relation field marked ``read_only=True``.

Such a field has no queryset. Its labels come from the rows of the related model that the user may list, keyed by
the field's ``slug_field`` or the primary key. The endpoint answers it only for requests with ``value``.
"""

from http import HTTPStatus

import pytest
from rest_framework import serializers
from rest_framework.reverse import reverse

from tests.conftest import response_body
from tests.store import models as store_models
from tests.store import serializers as store_serializers
from tests.store import viewsets as store_viewsets
from vueda import info
from vueda.core.formatted_name import formatted_name_of


HIDDEN_DISTRIBUTOR_NAME = "Hidden Distributor"


class _DistributorNameField(serializers.RelatedField):
    """Shows the related distributor's name, which names no row."""

    def to_representation(self, value):
        return value.name


class _ProductReadOnlyRelationsSerializer(store_serializers.ProductSerializer):
    """Declares one read-only relation for each way that the endpoint keys a label.

    ``distributor`` is a read-only primary key relation on ``ProductSerializer``.
    """

    distributor_name = serializers.SlugRelatedField(source="distributor", slug_field="name", read_only=True)
    special_care_codes = serializers.SlugRelatedField(
        source="special_care", slug_field="code", many=True, read_only=True
    )
    special_care_pks = serializers.PrimaryKeyRelatedField(source="special_care", many=True, read_only=True)
    distributor_text = _DistributorNameField(source="distributor", read_only=True)

    class Meta(store_serializers.ProductSerializer.Meta):
        fields = [
            *store_serializers.ProductSerializer.Meta.fields,
            "distributor_name",
            "special_care_codes",
            "special_care_pks",
            "distributor_text",
        ]


class _ProductReadOnlyRelationsViewSet(store_viewsets.ProductViewSet):
    serializer_class = _ProductReadOnlyRelationsSerializer


class _DistributorHidingViewSet(store_viewsets.DistributorViewSet):
    """Lists every distributor except the hidden one, so a label never shows that row."""

    def get_queryset(self):
        return super().get_queryset().exclude(name=HIDDEN_DISTRIBUTOR_NAME)


def choices_url(field_name, *values):
    url = reverse("info.model_info_choices-list", args=("store", "product", field_name))
    if values:
        url += "?" + "&".join(f"value={value}" for value in values)
    return url


@pytest.mark.django_db
class TestReadOnlyRelationChoices:
    # Distributor has a registered viewset that hides one row. SpecialCare has none, so its own row rules decide
    # which rows a label may show.
    @pytest.fixture(autouse=True)
    def registration(self):
        info.registration.get_empty_registry()
        info.register(_ProductReadOnlyRelationsSerializer, _ProductReadOnlyRelationsViewSet)
        info.register(store_serializers.DistributorSerializer, _DistributorHidingViewSet)
        yield
        info.registration.get_empty_registry()

    @pytest.fixture
    def api_client(self, client_with_permissions):
        return client_with_permissions("store.read_product", "store.list_distributor", "store.list_specialcare")

    @pytest.fixture
    def distributors(self):
        return {
            name: store_models.Distributor.objects.create(name=name, description="")
            for name in ("Acme", "Globex", HIDDEN_DISTRIBUTOR_NAME)
        }

    @pytest.fixture
    def special_cares(self):
        return {
            code: store_models.SpecialCare.objects.create(code=code, field_that_contains_the_name=name)
            for code, name in (("CT", "Connecticut"), ("ON", "Ontario"), ("BC", "British Columbia"))
        }

    def test_a_primary_key_relation_labels_each_requested_value(self, api_client, distributors):
        acme, globex = distributors["Acme"], distributors["Globex"]

        response = api_client.get(choices_url("distributor", acme.pk, globex.pk))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert sorted(response.data["results"], key=lambda option: option["value"]) == sorted(
            [
                {"label": formatted_name_of(acme), "value": str(acme.pk)},
                {"label": formatted_name_of(globex), "value": str(globex.pk)},
            ],
            key=lambda option: option["value"],
        )

    def test_a_slug_relation_is_keyed_by_its_slug(self, api_client, distributors):
        response = api_client.get(choices_url("distributor_name", "Acme"))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": formatted_name_of(distributors["Acme"]), "value": "Acme"}]

    def test_a_to_many_slug_relation_labels_every_value_in_one_request(self, api_client, special_cares):
        response = api_client.get(choices_url("special_care_codes", "ON", "CT"))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [
            {"label": "Connecticut", "value": "CT"},
            {"label": "Ontario", "value": "ON"},
        ]

    def test_a_to_many_primary_key_relation_is_keyed_by_primary_key(self, api_client, special_cares):
        pk = special_cares["BC"].pk

        response = api_client.get(choices_url("special_care_pks", pk))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == [{"label": "British Columbia", "value": str(pk)}]

    @pytest.mark.parametrize("field_name", ["distributor", "distributor_name", "special_care_codes"])
    def test_a_request_without_value_lists_no_options(self, api_client, distributors, special_cares, field_name):
        response = api_client.get(choices_url(field_name))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    def test_a_relation_whose_values_are_not_keys_gets_no_label(self, api_client, distributors):
        # A distributor named after another distributor's primary key would otherwise get that row's label.
        globex = distributors["Globex"]
        named_like_globex = store_models.Distributor.objects.create(name=str(globex.pk), description="")

        response = api_client.get(choices_url("distributor_text", named_like_globex.name))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    def test_a_row_that_the_related_viewset_hides_gets_no_label(self, api_client, distributors):
        hidden = distributors[HIDDEN_DISTRIBUTOR_NAME]

        response = api_client.get(choices_url("distributor", hidden.pk))

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data["results"] == []

    @pytest.mark.parametrize(
        ("field_name", "permissions"),
        [
            pytest.param("distributor", ["store.read_product", "store.list_specialcare"], id="primary-key"),
            pytest.param("special_care_codes", ["store.read_product", "store.list_distributor"], id="to-many-slug"),
        ],
    )
    def test_without_list_on_the_related_model_is_refused(
        self, client_with_permissions, distributors, special_cares, field_name, permissions
    ):
        api_client = client_with_permissions(*permissions)

        response = api_client.get(choices_url(field_name, "1"))

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

    def test_without_read_on_the_model_is_refused(self, client_with_permissions, distributors):
        api_client = client_with_permissions("store.list_distributor", "store.list_specialcare")

        response = api_client.get(choices_url("distributor", distributors["Acme"].pk))

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
