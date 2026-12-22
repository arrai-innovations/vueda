"""
The save-time unique check of ``VuedaSerializer``, for a unique field that is optional and nullable.

``InlineParent.address`` is a nullable one-to-one field, so DRF gives its serializer field a ``UniqueValidator``.
``FlexFieldsWriteableNestedSerializerMixin`` runs that validator when the serializer saves. The check skips a value
that the body omits or sends as ``null``, as DRF field validation does, and still rejects a value that another row
holds.
"""

import pytest
from django.urls import reverse
from rest_framework import serializers
from rest_framework import status
from rest_framework.validators import UniqueValidator

from tests.conftest import response_body
from tests.inline import models
from tests.inline import serializers as inline_serializers
from tests.inline import viewsets as inline_viewsets
from vueda.core.serializers import VuedaSerializer
from vueda.info import registration


pytestmark = pytest.mark.django_db

CREATE_PARENT = "inline.create_inlineparent"
UPDATE_PARENT = "inline.update_inlineparent"
LIST_URL = reverse("inline.parent-address-list")


def detail_url(parent):
    return reverse("inline.parent-address-detail", kwargs={"pk": parent.pk})


@pytest.fixture
def address():
    return models.InlineAddress.objects.create(name="Head office")


def test_create_that_omits_the_field_saves_null(client_with_permissions):
    client = client_with_permissions(CREATE_PARENT)

    response = client.post(LIST_URL, {"name": "New"}, format="json")

    assert response.status_code == status.HTTP_201_CREATED, response_body(response)
    assert models.InlineParent.objects.get(pk=response.data["id"]).address is None


def test_put_that_omits_the_field_saves(client_with_permissions):
    parent = models.InlineParent.objects.create(name="Old")
    client = client_with_permissions(UPDATE_PARENT)

    response = client.put(detail_url(parent), {"name": "New"}, format="json")

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    parent.refresh_from_db()
    assert parent.name == "New"


def test_patch_that_omits_the_field_saves(client_with_permissions, address):
    parent = models.InlineParent.objects.create(name="Old", address=address)
    client = client_with_permissions(UPDATE_PARENT)

    response = client.patch(detail_url(parent), {"name": "New"}, format="json")

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    parent.refresh_from_db()
    assert (parent.name, parent.address) == ("New", address)


def test_create_that_sends_null_saves_while_another_row_holds_null(client_with_permissions):
    models.InlineParent.objects.create(name="Existing")
    client = client_with_permissions(CREATE_PARENT)

    response = client.post(LIST_URL, {"name": "New", "address": None}, format="json")

    assert response.status_code == status.HTTP_201_CREATED, response_body(response)
    assert models.InlineParent.objects.filter(address__isnull=True).count() == 2  # noqa: PLR2004


def test_create_with_a_value_that_another_row_holds_answers_400(client_with_permissions, address):
    models.InlineParent.objects.create(name="Existing", address=address)
    client = client_with_permissions(CREATE_PARENT, "inline.list_inlineaddress")

    response = client.post(LIST_URL, {"name": "New", "address": address.pk}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
    assert [error.code for error in response.data["address"]] == ["unique"]
    assert not models.InlineParent.objects.filter(name="New").exists()


def test_update_with_a_value_that_another_row_holds_answers_400(client_with_permissions, address):
    models.InlineParent.objects.create(name="Existing", address=address)
    parent = models.InlineParent.objects.create(name="Old")
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineaddress")

    response = client.put(detail_url(parent), {"name": "New", "address": address.pk}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
    assert [error.code for error in response.data["address"]] == ["unique"]
    parent.refresh_from_db()
    assert (parent.name, parent.address) == ("Old", None)


def test_nested_row_that_omits_the_field_saves(client_with_permissions, monkeypatch):
    # A forward nested row is checked against its model's registered viewset before it saves.
    monkeypatch.setitem(
        registration._registry,
        models.InlineParent._meta.label_lower,
        {
            "serializer": inline_serializers.InlineParentAddressSerializer,
            "viewset": inline_viewsets.InlineParentAddressViewSet,
        },
    )
    client = client_with_permissions("inline.create_inlineline", CREATE_PARENT)

    response = client.post(
        reverse("inline.line-parent-list") + "?nw=parent",
        {"name": "Line", "parent": {"name": "Nested parent"}},
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED, response_body(response)
    line = models.InlineLine.objects.get(pk=response.data["id"])
    assert (line.parent.name, line.parent.address) == ("Nested parent", None)


class MemoTitleSerializer(VuedaSerializer):
    """Exposes the memo's ``name`` as ``title``, with a unique check that the serializer declares."""

    title = serializers.CharField(source="name", validators=[UniqueValidator(queryset=models.InlineMemo.objects.all())])

    class Meta(VuedaSerializer.Meta):
        model = models.InlineMemo
        fields = ["id", "title"]


def test_unique_field_whose_source_differs_from_its_name_is_checked():
    models.InlineMemo.objects.create(name="Taken")

    saved = MemoTitleSerializer(data={"title": "Free"})
    assert saved.is_valid(), saved.errors
    assert saved.save().name == "Free"

    clash = MemoTitleSerializer(data={"title": "Taken"})
    assert clash.is_valid(), clash.errors
    with pytest.raises(serializers.ValidationError) as raised:
        clash.save()
    assert [error.code for error in raised.value.detail["title"]] == ["unique"]
