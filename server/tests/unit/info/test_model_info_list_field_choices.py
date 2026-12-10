"""
Model-info `model_fields` reports the choices of a `ListField` whose child is a `ChoiceField`, because the field's
value is a list of those choices. A client then renders it with the multi-select widget of `ChoiceField`.
"""

import pytest
from rest_framework import serializers

from tests.store.serializers import ProductSerializer
from vueda.info.serializers import ModelInfoSerializer


CHOICES = [("a", "A"), ("b", "B")]


class ListFieldSerializer(ProductSerializer):
    tags = serializers.ListField(child=serializers.ChoiceField(choices=CHOICES), source="reviews", required=False)
    picks = serializers.ListField(child=serializers.ChoiceField(choices=CHOICES), write_only=True, required=False)
    notes = serializers.ListField(child=serializers.CharField(), write_only=True, required=False)

    class Meta(ProductSerializer.Meta):
        fields = [*ProductSerializer.Meta.fields, "tags", "picks", "notes"]


@pytest.fixture
def fields():
    return ModelInfoSerializer().get_model_fields_data(ListFieldSerializer)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field_name", "expected_type_model"),
    [
        pytest.param("tags", "CharField", id="array-field-reports-its-base-field"),
        pytest.param("picks", None, id="no-model-field"),
    ],
)
def test_list_field_of_choice_field_reports_child_choices(fields, field_name, expected_type_model):
    field = fields[field_name]
    assert field["many"] is True, field
    assert field["type_model"] == expected_type_model, field
    assert field["type_serializer"] == "ChoiceField", field
    assert field["choices"] == [{"label": "A", "value": "a"}, {"label": "B", "value": "b"}], field


@pytest.mark.django_db
def test_list_field_without_child_choices_reports_no_choices(fields):
    field = fields["notes"]
    assert field["many"] is True, field
    assert field["type_serializer"] == "CharField", field
    assert field["choices"] is False, field
