"""
A write points a generic foreign key only at a row that the user may list.

The rule is the one that ``test_linkable_rows.py`` covers for other relations. A target that the user may not list, a
target that does not exist, and an object id that the target model's key cannot hold fail with the same error. A
pair that the saved row already holds passes. A content type field that declares ``links_any_row=True`` lets a write
point at any row.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from rest_framework import serializers
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.inline import models as inline_models
from tests.store import models
from tests.store.serializers import DistributorSerializer
from tests.store.serializers import NoteSerializer
from tests.store.viewsets import DistributorViewSet
from tests.unit.core.test_linkable_rows import hide_by_row_rule
from tests.unit.core.test_linkable_rows import register
from tests.unit.core.test_linkable_rows import view_for
from tests.unit.core.test_linkable_rows import without_pks
from vueda.core.fields.serializers import ContentTypeField
from vueda.core.serializers import VuedaSerializer


pytestmark = pytest.mark.django_db
UNKNOWN_PK = 99999999
NOTE_PERMISSIONS = (
    "store.create_note",
    "store.read_note",
    "store.update_note",
    "store.list_note",
    "contenttypes.list_contenttype",
)


def send(serializer, method, user, data, pk=None, path="/notes/"):
    """Send ``data`` to a viewset for ``serializer`` and return the response."""
    request = getattr(APIRequestFactory(), method)(path, data, format="json")
    force_authenticate(request, user=user)
    action = {"post": "create", "put": "update", "patch": "partial_update", "get": "retrieve"}[method]
    with transaction.atomic():
        response = view_for(serializer).as_view({method: action})(request, **({"pk": pk} if pk is not None else {}))
    response.render()
    return response


@pytest.fixture
def world(monkeypatch, user_with_permissions):
    """Two distributors, one of which a row rule hides, and a user who may list distributors."""
    register(monkeypatch, DistributorSerializer, DistributorViewSet)
    visible = models.Distributor.objects.create(name="visible", description="")
    hidden = models.Distributor.objects.create(name="hidden", description="")
    hide_by_row_rule(monkeypatch, models.Distributor, hidden)

    class World:
        content_type = ContentType.objects.get_for_model(models.Distributor)
        user = user_with_permissions(*NOTE_PERMISSIONS, "store.list_distributor")
        make_user = staticmethod(user_with_permissions)

    World.visible, World.hidden = visible, hidden
    return World


def error_keys(data):
    """Return the field keys of a ``400`` body, without the stack trace that debug settings add."""
    return sorted(key for key in data if key != "serverStack")


def note_body(world, object_id, content_type=None):
    return {
        "content_type": (content_type or world.content_type).pk,
        "object_id": object_id,
        "subject": "subject",
        "text": "text",
    }


def make_note(world, target):
    return models.Note.objects.create(
        content_type=world.content_type, object_id=target.pk, subject="subject", text="text"
    )


def test_links_a_target_that_the_user_may_list(world):
    created = send(NoteSerializer, "post", world.user, note_body(world, world.visible.pk))
    assert created.status_code == status.HTTP_201_CREATED, created.data

    response = send(NoteSerializer, "get", world.user, None, pk=created.data["id"], path="/notes/?e=content_object")
    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data["content_object"]["name"] == "visible"


def test_refuses_a_target_model_that_the_user_may_not_list(world):
    user = world.make_user(*NOTE_PERMISSIONS)

    response = send(NoteSerializer, "post", user, note_body(world, world.visible.pk))

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert error_keys(response.data) == ["object_id"]
    assert not models.Note.objects.exists()


@pytest.mark.parametrize("target", ["hidden", "missing"])
def test_a_hidden_or_missing_target_fails_like_an_unknown_key(world, target):
    object_id = world.hidden.pk if target == "hidden" else UNKNOWN_PK

    refused = send(NoteSerializer, "post", world.user, note_body(world, object_id))
    unknown = send(NoteSerializer, "post", world.user, note_body(world, UNKNOWN_PK + 1))

    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert without_pks(refused.data["object_id"], object_id) == without_pks(unknown.data["object_id"], UNKNOWN_PK + 1)
    assert not models.Note.objects.exists()


class TextObjectIdNoteSerializer(NoteSerializer):
    object_id = serializers.CharField()


def test_an_object_id_that_the_target_key_cannot_hold_fails_like_an_unknown_key(world):
    refused = send(TextObjectIdNoteSerializer, "post", world.user, note_body(world, "abc"))
    unknown = send(TextObjectIdNoteSerializer, "post", world.user, note_body(world, str(UNKNOWN_PK)))

    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert without_pks(refused.data["object_id"], "abc") == without_pks(unknown.data["object_id"], UNKNOWN_PK)


def test_a_content_type_without_a_model_fails_under_the_content_type_field(world):
    stale = ContentType.objects.create(app_label="removed_app", model="removedmodel")

    response = send(NoteSerializer, "post", world.user, note_body(world, world.visible.pk, content_type=stale))

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert error_keys(response.data) == ["content_type"]


@pytest.mark.parametrize("method", ["put", "patch"])
def test_resending_the_saved_pair_passes_after_the_user_loses_access(world, method):
    note = make_note(world, world.hidden)
    data = note_body(world, world.hidden.pk) if method == "put" else {"subject": "changed"}

    response = send(NoteSerializer, method, world.user, data, pk=note.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    note.refresh_from_db()
    assert note.object_id == world.hidden.pk


def test_a_patch_of_the_object_id_alone_checks_the_new_pair(world):
    note = make_note(world, world.visible)

    response = send(NoteSerializer, "patch", world.user, {"object_id": world.hidden.pk}, pk=note.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert error_keys(response.data) == ["object_id"]


class ReadOnlyContentTypeNoteSerializer(NoteSerializer):
    class Meta(NoteSerializer.Meta):
        read_only_fields = ["content_type"]


class ReadOnlyObjectIdNoteSerializer(NoteSerializer):
    class Meta(NoteSerializer.Meta):
        read_only_fields = ["object_id"]


def test_a_serializer_that_writes_only_the_object_id_checks_the_pair(world):
    note = make_note(world, world.visible)

    response = send(ReadOnlyContentTypeNoteSerializer, "patch", world.user, {"object_id": world.hidden.pk}, pk=note.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert error_keys(response.data) == ["object_id"]
    note.refresh_from_db()
    assert note.object_id == world.visible.pk


def test_a_serializer_that_writes_only_the_content_type_checks_the_pair(world):
    note = make_note(world, world.visible)
    other = ContentType.objects.get_for_model(models.SpecialCare)
    assert not models.SpecialCare.objects.filter(pk=world.visible.pk).exists()

    response = send(ReadOnlyObjectIdNoteSerializer, "patch", world.user, {"content_type": other.pk}, pk=note.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert error_keys(response.data) == ["content_type"]


class LinksAnyRowNoteSerializer(NoteSerializer):
    class Meta(NoteSerializer.Meta):
        extra_kwargs = {"content_type": {"links_any_row": True}}


class ContentTypeFieldNoteSerializer(NoteSerializer):
    content_type = ContentTypeField(queryset=ContentType.objects.all())


class LinksAnyRowContentTypeFieldNoteSerializer(NoteSerializer):
    content_type = ContentTypeField(queryset=ContentType.objects.all(), links_any_row=True)


def test_links_any_row_lets_a_write_point_at_a_hidden_row(world):
    response = send(LinksAnyRowNoteSerializer, "post", world.user, note_body(world, world.hidden.pk))

    assert response.status_code == status.HTTP_201_CREATED, response.data


@pytest.mark.parametrize(
    ("serializer", "expected"),
    [
        pytest.param(ContentTypeFieldNoteSerializer, status.HTTP_400_BAD_REQUEST, id="rule"),
        pytest.param(LinksAnyRowContentTypeFieldNoteSerializer, status.HTTP_201_CREATED, id="links-any-row"),
    ],
)
def test_a_declared_content_type_field_gets_the_rule(world, serializer, expected):
    data = {**note_body(world, world.hidden.pk), "content_type": "store/distributor"}

    response = send(serializer, "post", world.user, data)

    assert response.status_code == expected, response.data


def test_a_serializer_without_a_request_applies_no_rule(world):
    serializer = NoteSerializer(data=note_body(world, UNKNOWN_PK))

    assert serializer.is_valid(), serializer.errors


class InlineRemarkSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = inline_models.InlineRemark
        fields = ["id", "target_type", "target_key", "name"]


class InlineParentRemarksSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = inline_models.InlineParent
        fields = ["id", "name", "remarks"]
        expandable_fields = {"remarks": (InlineRemarkSerializer, {"many": True})}


@pytest.fixture
def remark_world(world, user_with_permissions):
    world.parent = inline_models.InlineParent.objects.create(name="parent")
    world.remark_user = user_with_permissions(
        "inline.update_inlineparent",
        "inline.read_inlineparent",
        "inline.list_inlineparent",
        "inline.create_inlineremark",
        "inline.list_inlineremark",
        "contenttypes.list_contenttype",
        "store.list_distributor",
    )
    return world


def remark(world, target, pk=None):
    entry = {"target_type": world.content_type.pk, "target_key": target.pk, "name": "remark"}
    return entry if pk is None else {"id": pk, **entry}


def test_the_rule_follows_the_field_names_that_the_generic_foreign_key_declares(remark_world):
    world = remark_world
    data = {"parent": world.parent.pk, **remark(world, world.hidden)}

    class TopLevelRemarkSerializer(InlineRemarkSerializer):
        class Meta(InlineRemarkSerializer.Meta):
            fields = [*InlineRemarkSerializer.Meta.fields, "parent"]

    request = Request(APIRequestFactory().post("/remarks/", data, format="json"), parsers=[JSONParser()])
    request.user = world.remark_user
    serializer = TopLevelRemarkSerializer(data=data, context={"request": request})

    assert not serializer.is_valid()
    assert list(serializer.errors) == ["target_key"]


def test_a_new_nested_row_that_points_at_a_hidden_row_fails(remark_world):
    world = remark_world

    response = send(
        InlineParentRemarksSerializer,
        "patch",
        world.remark_user,
        {"remarks": [remark(world, world.hidden)]},
        pk=world.parent.pk,
        path="/parents/?nw=remarks",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert list(response.data["remarks"][0]) == ["target_key"]
    assert not world.parent.remarks.exists()


def test_a_saved_nested_row_that_resends_its_pair_passes(remark_world):
    world = remark_world
    saved = inline_models.InlineRemark.objects.create(
        parent=world.parent, target_type=world.content_type, target_key=world.hidden.pk, name="remark"
    )

    response = send(
        InlineParentRemarksSerializer,
        "patch",
        world.remark_user,
        {"remarks": [{**remark(world, world.hidden, pk=saved.pk), "name": "renamed"}]},
        pk=world.parent.pk,
        path="/parents/?nw=remarks",
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    saved.refresh_from_db()
    assert (saved.name, saved.target_key) == ("renamed", world.hidden.pk)
