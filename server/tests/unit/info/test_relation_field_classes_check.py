"""
``vueda_info.E020`` reports each writable relation field on a registered ``VuedaSerializer`` that is not a VUEDA
relation field, because such a field links any row of its queryset. The check covers the relation fields that
``Meta.expandable_fields`` entries declare too.
"""

import pytest
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from rest_framework import serializers

from tests.store import models as store_models
from vueda import info
from vueda.core.fields.serializers import ContentTypeField
from vueda.core.serializers import VuedaPrimaryKeyRelatedField
from vueda.core.serializers import VuedaSerializer
from vueda.core.serializers.fields import VuedaRelatedFieldMixin
from vueda.info.checks import check_relation_field_classes
from vueda.user.serializers import UserSerializer


class CartSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.Cart
        fields = ["id", "customer"]


class PlainKeyCartSerializer(CartSerializer):
    customer = serializers.PrimaryKeyRelatedField(queryset=store_models.Customer.objects.all())


class PlainSlugCartSerializer(CartSerializer):
    customer = serializers.SlugRelatedField(slug_field="user__email", queryset=store_models.Customer.objects.all())


class ReadOnlyPlainCartSerializer(CartSerializer):
    customer = serializers.PrimaryKeyRelatedField(read_only=True)


class VuedaKeyCartSerializer(CartSerializer):
    customer = VuedaPrimaryKeyRelatedField(queryset=store_models.Customer.objects.all())


class AnyRowCartSerializer(CartSerializer):
    customer = VuedaPrimaryKeyRelatedField(queryset=store_models.Customer.objects.all(), links_any_row=True)


class ProductSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "special_care"]


class PlainManyProductSerializer(ProductSerializer):
    special_care = serializers.PrimaryKeyRelatedField(many=True, queryset=store_models.SpecialCare.objects.all())


class LinkedCustomerField(VuedaRelatedFieldMixin, serializers.HyperlinkedRelatedField):
    pass


class MixinCartSerializer(CartSerializer):
    customer = LinkedCustomerField(view_name="customer-detail", queryset=store_models.Customer.objects.all())


class NoteSerializer(VuedaSerializer):
    content_type = ContentTypeField(queryset=ContentType.objects.all())

    class Meta(VuedaSerializer.Meta):
        model = store_models.Note
        fields = ["id", "content_type", "object_id", "subject", "text"]


class CustomerSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.Customer
        fields = ["id"]


class PlainKeyExpandCartSerializer(CartSerializer):
    class Meta(CartSerializer.Meta):
        expandable_fields = {
            "customer": (serializers.PrimaryKeyRelatedField, {"queryset": store_models.Customer.objects.all()}),
        }


class PlainManyExpandProductSerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        expandable_fields = {
            "special_care": (
                serializers.PrimaryKeyRelatedField,
                {"many": True, "queryset": store_models.SpecialCare.objects.all()},
            ),
        }


class ReadOnlyPlainExpandCartSerializer(CartSerializer):
    class Meta(CartSerializer.Meta):
        expandable_fields = {"customer": (serializers.PrimaryKeyRelatedField, {"read_only": True})}


class VuedaKeyExpandCartSerializer(CartSerializer):
    class Meta(CartSerializer.Meta):
        expandable_fields = {
            "customer": (VuedaPrimaryKeyRelatedField, {"queryset": store_models.Customer.objects.all()}),
        }


class SerializerExpandCartSerializer(CartSerializer):
    class Meta(CartSerializer.Meta):
        expandable_fields = {"customer": CustomerSerializer}


class PlainGroupsUserSerializer(UserSerializer):
    groups = serializers.SlugRelatedField(many=True, queryset=Group.objects.all(), slug_field="name")


@pytest.fixture(autouse=True)
def empty_registry():
    info.registration.get_empty_registry()
    yield
    info.registration.get_empty_registry()


@pytest.mark.parametrize(
    ("serializer_class", "field_class"),
    [
        pytest.param(PlainKeyCartSerializer, "PrimaryKeyRelatedField", id="primary-key"),
        pytest.param(PlainSlugCartSerializer, "SlugRelatedField", id="slug"),
        pytest.param(PlainManyProductSerializer, "PrimaryKeyRelatedField", id="many"),
    ],
)
def test_reports_a_writable_plain_relation_field(serializer_class, field_class):
    info.register_serializer(serializer_class)

    errors = check_relation_field_classes(None)

    assert [error.id for error in errors] == ["vueda_info.E020"]
    assert errors[0].obj is serializer_class
    assert field_class in errors[0].msg
    assert f"{serializer_class.__name__}." in errors[0].msg


@pytest.mark.parametrize(
    "serializer_class",
    [
        pytest.param(CartSerializer, id="built-from-the-model"),
        pytest.param(ProductSerializer, id="many-built-from-the-model"),
        pytest.param(VuedaKeyCartSerializer, id="declared-vueda-field"),
        pytest.param(AnyRowCartSerializer, id="links-any-row"),
        pytest.param(MixinCartSerializer, id="subclass-with-the-mixin"),
        pytest.param(ReadOnlyPlainCartSerializer, id="read-only"),
        pytest.param(NoteSerializer, id="content-type-field"),
    ],
)
def test_passes_a_vueda_relation_field(serializer_class):
    info.register_serializer(serializer_class)

    assert check_relation_field_classes(None) == []


@pytest.mark.parametrize(
    ("serializer_class", "entry"),
    [
        pytest.param(PlainKeyExpandCartSerializer, "customer", id="primary-key"),
        pytest.param(PlainManyExpandProductSerializer, "special_care", id="many"),
    ],
)
def test_reports_a_writable_plain_relation_field_expand(serializer_class, entry):
    info.register_serializer(serializer_class)

    errors = check_relation_field_classes(None)

    assert [error.id for error in errors] == ["vueda_info.E020"]
    assert errors[0].obj is serializer_class
    assert errors[0].msg.startswith(
        f"{serializer_class.__name__}.Meta.expandable_fields[{entry!r}] is a PrimaryKeyRelatedField,"
    )


@pytest.mark.parametrize(
    "serializer_class",
    [
        pytest.param(ReadOnlyPlainExpandCartSerializer, id="read-only"),
        pytest.param(VuedaKeyExpandCartSerializer, id="vueda-field"),
        pytest.param(SerializerExpandCartSerializer, id="serializer"),
    ],
)
def test_passes_an_expand_that_links_only_listable_rows(serializer_class):
    info.register_serializer(serializer_class)

    assert check_relation_field_classes(None) == []


def test_passes_the_groups_of_user_serializer():
    # The test settings do not register UserSerializer, so manage.py check never inspects it in this suite.
    info.register_serializer(UserSerializer)

    assert check_relation_field_classes(None) == []


def test_reports_plain_groups_on_a_user_serializer_subclass():
    # The check builds UserSerializer outside a request, so the test above passes because groups is a VUEDA field,
    # not because the check skipped the serializer.
    info.register_serializer(PlainGroupsUserSerializer)

    errors = check_relation_field_classes(None)

    assert [error.id for error in errors] == ["vueda_info.E020"]
    assert errors[0].msg.startswith("PlainGroupsUserSerializer.groups is a ")
