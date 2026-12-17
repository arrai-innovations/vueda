"""
Model info puts the field and filter labels that it generates in sentence case: the first letter is a capital, and the
words that come from code names are lower case. A verbose name keeps its own casing after the first letter, and a label
that a serializer field or a filter declares is reported as written.
"""

import pytest
from django.contrib.auth import get_user_model
from django_filters import rest_framework
from rest_framework import serializers

from tests.store import models as store_models
from vueda.info.serializers import ModelInfoSerializer


class UserLabelsSerializer(serializers.ModelSerializer):
    contact_email = serializers.ReadOnlyField(source="email")
    joined = serializers.ReadOnlyField(source="date_joined", label="Joined On")

    class Meta:
        model = get_user_model()
        fields = ["id", "email", "last_login", "contact_email", "joined"]


@pytest.fixture
def labels():
    fields = ModelInfoSerializer().get_model_fields_data(UserLabelsSerializer)
    return {name: data["label"] for name, data in fields.items()}


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field_name", "expected"),
    [
        pytest.param("last_login", "Last login", id="default-verbose-name"),
        pytest.param("contact_email", "Contact email", id="declared-field-without-label"),
        pytest.param("id", "ID", id="acronym-verbose-name"),
        pytest.param("email", "Email address", id="custom-verbose-name"),
        pytest.param("joined", "Joined On", id="declared-label-as-written"),
    ],
)
def test_field_label(labels, field_name, expected):
    assert labels[field_name] == expected


@pytest.mark.parametrize(
    ("model", "filter_", "expected"),
    [
        pytest.param(
            store_models.Product,
            rest_framework.NumberFilter(field_name="id", lookup_expr="in"),
            "ID is in",
            id="acronym-verbose-name",
        ),
        pytest.param(
            store_models.Product,
            rest_framework.CharFilter(field_name="tangible_type__code", lookup_expr="icontains"),
            "Tangible type code contains",
            id="default-verbose-names",
        ),
        pytest.param(
            store_models.CustomerOrder,
            rest_framework.DateTimeFilter(field_name="when", lookup_expr="gte", exclude=True),
            "Exclude Date / Time is greater than or equal to",
            id="verbose-name-casing-kept",
        ),
    ],
)
def test_generated_filter_label(model, filter_, expected):
    filter_.model = model

    assert ModelInfoSerializer.get_model_filtering_label(filter_, model) == expected
