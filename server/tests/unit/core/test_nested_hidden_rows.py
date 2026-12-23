"""
A nested write changes, unlinks, or removes only the related rows that the user may list.

Each test hides one related row of a ``tests.inline`` parent with a row rule. Whatever the body sends, the hidden row
keeps its data and its link to the parent. A body that names the hidden row gets the response that an unknown key gets.
"""

import pytest
from django.db.models import Prefetch
from django.db.models import Q
from django.db.models.signals import post_save
from django.urls import reverse
from rest_framework import serializers
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.bulk_actions.models import UUIDKeyGadget
from tests.bulk_actions.serializers import UUIDKeyGadgetSerializer
from tests.conftest import response_body
from tests.inline import models
from tests.inline import viewsets
from tests.inline.serializers import InlineContactSerializer
from tests.inline.serializers import InlineLineSerializer
from tests.inline.serializers import InlineParentLinesSerializer
from tests.inline.serializers import InlineParentTagsSerializer
from tests.inline.serializers import InlineTagSerializer
from tests.store.models import OrderConfirmation
from vueda.core.permissions import BaseRowLevelPermissions
from vueda.core.serializers import VuedaPrimaryKeyRelatedField
from vueda.core.serializers import VuedaSerializer
from vueda.core.viewsets import VuedaViewSet
from vueda.info import registration
from vueda.vdq.models import QueueItem
from vueda.vdq.models import Receiver
from vueda.vdq.models import Sender


pytestmark = pytest.mark.django_db
UNKNOWN_PK = 99999999
UPDATE_PARENT = "inline.update_inlineparent"


class OriginQueueItemSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = QueueItem
        fields = ["id", "method"]


class OriginSerializer(VuedaSerializer):
    """Writes the queue items of an origin, which point at it through a generic foreign key."""

    class Meta(VuedaSerializer.Meta):
        model = OrderConfirmation
        fields = ["id", "subject"]
        expandable_fields = {"queue_item": (OriginQueueItemSerializer, {"many": True})}


class OriginViewSet(VuedaViewSet):
    queryset = OrderConfirmation.objects.all()
    serializer_class = OriginSerializer
    permission_classes = [IsAuthenticated]


@pytest.fixture(autouse=True)
def registered_tags(monkeypatch):
    """A change to a many-to-many row needs the related model's registered viewset."""
    monkeypatch.setattr(
        registration,
        "_registry",
        {
            models.InlineTag._meta.label_lower: {
                "serializer": InlineTagSerializer,
                "viewset": viewsets.InlineTagViewSet,
            }
        },
    )


@pytest.fixture
def parent():
    return models.InlineParent.objects.create(name="Parent")


def hide(monkeypatch, *rows):
    """Hide ``rows``, which belong to one model, from ``list`` through a row rule."""

    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_queryset(cls, queryset, perm, user, perm_type):
            return ~Q(pk__in=[row.pk for row in rows]) if perm_type == "list" else None

    monkeypatch.setattr(type(rows[0]), "RowLevelPermissions", RowLevelPermissions, raising=False)


def patch_parent(client, parent, relation, value, nested=True):
    url = reverse(f"inline.parent-{relation}-detail", kwargs={"pk": parent.pk})
    return client.patch(f"{url}?nw={relation}" if nested else url, {relation: value}, format="json")


def error_without_key(response, relation, pk):
    """Return the relation's error with ``pk`` taken out, so the errors for two keys can be compared."""
    return str(response.data[relation]).replace(str(pk), "<pk>")


class TestOmittedRows:
    def test_a_hidden_child_stays_and_a_visible_one_is_removed(self, client_with_permissions, monkeypatch, parent):
        kept, removed, hidden = (
            models.InlineLine.objects.create(parent=parent, name=name) for name in ("kept", "removed", "hidden")
        )
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

        response = patch_parent(client, parent, "lines", [{"id": kept.pk, "name": "changed"}])

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert sorted(parent.lines.values_list("pk", "name")) == [(kept.pk, "changed"), (hidden.pk, "hidden")]
        assert not models.InlineLine.objects.filter(pk=removed.pk).exists()

    @pytest.mark.parametrize("nested", [True, False], ids=["nested-rows", "plain-keys"])
    def test_a_hidden_many_to_many_row_stays_linked(self, client_with_permissions, monkeypatch, parent, nested):
        kept, removed, hidden = (models.InlineTag.objects.create(name=name) for name in ("kept", "removed", "hidden"))
        parent.tags.set([kept, removed, hidden])
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag")

        response = patch_parent(client, parent, "tags", [{"id": kept.pk}] if nested else [kept.pk], nested=nested)

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert set(parent.tags.all()) == {kept, hidden}

    @pytest.mark.parametrize(
        "make_field",
        [
            lambda: VuedaPrimaryKeyRelatedField(many=True, queryset=models.InlineTag.objects.all(), links_any_row=True),
            lambda: serializers.PrimaryKeyRelatedField(many=True, queryset=models.InlineTag.objects.all()),
        ],
        ids=["links-any-row", "plain-drf-field"],
    )
    def test_a_field_that_links_any_row_unlinks_any_row(self, client_with_permissions, monkeypatch, parent, make_field):
        """The field lets the user add a hidden row, so it lets the user remove one. ``groups`` of a user is one."""

        class AnyTagSerializer(InlineParentTagsSerializer):
            tags = make_field()

        monkeypatch.setattr(viewsets.InlineParentTagsViewSet, "serializer_class", AnyTagSerializer)
        hidden = models.InlineTag.objects.create(name="hidden")
        parent.tags.set([hidden])
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag")

        response = patch_parent(client, parent, "tags", [], nested=False)

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert not parent.tags.exists()

    def test_a_hidden_generic_relation_row_stays(self, user_with_permissions, monkeypatch):
        origin = OrderConfirmation.objects.create(subject="Confirmed")
        hidden = QueueItem.objects.create(
            sender=Sender.objects.create(name="Sender"),
            receiver=Receiver.objects.create(name="Receiver"),
            content_object=origin,
            method="email",
        )
        hide(monkeypatch, hidden)
        request = APIRequestFactory().patch("/origins/?nw=queue_item", {"queue_item": []}, format="json")
        force_authenticate(request, user=user_with_permissions("vueda_vdq.list_queueitem"))

        response = OriginViewSet.as_view({"patch": "partial_update"})(request, pk=origin.pk)

        assert response.status_code == status.HTTP_200_OK, response.data
        assert list(origin.queue_item.all()) == [hidden]

    @pytest.mark.parametrize(
        ("relation", "model"), [("note", models.InlineNote), ("memo", models.InlineMemo)], ids=["cascade", "set-null"]
    )
    def test_null_leaves_a_hidden_single_child_in_place(
        self, client_with_permissions, monkeypatch, parent, relation, model
    ):
        hidden = model.objects.create(parent=parent, name="hidden")
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, f"inline.list_{model._meta.model_name}")

        response = patch_parent(client, parent, relation, None)

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        hidden.refresh_from_db()
        assert (hidden.parent_id, hidden.name) == (parent.pk, "hidden")


class TestNamedRows:
    def test_a_hidden_child_fails_like_an_unknown_key(self, client_with_permissions, monkeypatch, parent):
        hidden = models.InlineLine.objects.create(parent=parent, name="hidden")
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

        refused = patch_parent(client, parent, "lines", [{"id": hidden.pk, "name": "changed"}])
        unknown = patch_parent(client, parent, "lines", [{"id": UNKNOWN_PK, "name": "changed"}])

        assert refused.status_code == unknown.status_code == status.HTTP_400_BAD_REQUEST, response_body(refused)
        assert error_without_key(refused, "lines", hidden.pk) == error_without_key(unknown, "lines", UNKNOWN_PK)
        assert list(parent.lines.values_list("pk", "name")) == [(hidden.pk, "hidden")]

    def test_a_user_who_may_not_list_the_children_never_duplicates_them(self, client_with_permissions, parent):
        """Without ``list``, every key in the form is unknown. The save fails instead of creating each row again."""
        lines = [models.InlineLine.objects.create(parent=parent, name=name) for name in ("first", "second")]
        client = client_with_permissions(UPDATE_PARENT)

        response = patch_parent(client, parent, "lines", [{"id": line.pk, "name": line.name} for line in lines])

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert sorted(parent.lines.values_list("pk", flat=True)) == [line.pk for line in lines]

    def test_a_row_without_a_key_is_created_beside_a_hidden_one(self, client_with_permissions, monkeypatch, parent):
        hidden = models.InlineLine.objects.create(parent=parent, name="hidden")
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

        response = patch_parent(client, parent, "lines", [{"name": "new"}])

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert sorted(parent.lines.values_list("name", flat=True)) == ["hidden", "new"]

    def test_a_linked_hidden_shared_row_may_stay_but_not_change(self, client_with_permissions, monkeypatch, parent):
        hidden = models.InlineTag.objects.create(name="hidden")
        parent.tags.set([hidden])
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag", "inline.update_inlinetag")

        linked = patch_parent(client, parent, "tags", [{"id": hidden.pk}])
        refused = patch_parent(client, parent, "tags", [{"id": hidden.pk, "name": "changed"}])
        unknown = patch_parent(client, parent, "tags", [{"id": UNKNOWN_PK, "name": "changed"}])

        assert linked.status_code == status.HTTP_200_OK, response_body(linked)
        assert refused.status_code == unknown.status_code == status.HTTP_400_BAD_REQUEST, response_body(refused)
        assert error_without_key(refused, "tags", hidden.pk) == error_without_key(unknown, "tags", UNKNOWN_PK)
        hidden.refresh_from_db()
        assert hidden.name == "hidden"
        assert list(parent.tags.all()) == [hidden]

    def test_a_hidden_single_child_is_neither_changed_nor_replaced(self, client_with_permissions, monkeypatch, parent):
        hidden = models.InlineNote.objects.create(parent=parent, name="hidden")
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinenote")

        refused = patch_parent(client, parent, "note", {"id": hidden.pk, "name": "changed"})
        unknown = patch_parent(client, parent, "note", {"id": UNKNOWN_PK, "name": "changed"})
        without_key = patch_parent(client, parent, "note", {"name": "replacement"})

        assert refused.status_code == unknown.status_code == status.HTTP_400_BAD_REQUEST, response_body(refused)
        assert error_without_key(refused, "note", hidden.pk) == error_without_key(unknown, "note", UNKNOWN_PK)
        assert without_key.status_code == status.HTTP_400_BAD_REQUEST, response_body(without_key)
        assert without_key.data["note"] == ["This related object cannot be saved."]
        assert list(models.InlineNote.objects.values_list("pk", "name")) == [(hidden.pk, "hidden")]

    def test_a_client_may_choose_an_unused_key_but_not_a_hidden_one(self, client_with_permissions, monkeypatch, parent):
        class KeyedLineSerializer(InlineLineSerializer):
            id = serializers.IntegerField(required=False)

        class KeyedLinesSerializer(InlineParentLinesSerializer):
            class Meta(InlineParentLinesSerializer.Meta):
                expandable_fields = {"lines": (KeyedLineSerializer, {"many": True})}

        monkeypatch.setattr(viewsets.InlineParentLinesViewSet, "serializer_class", KeyedLinesSerializer)
        hidden = models.InlineLine.objects.create(parent=parent, name="hidden")
        hide(monkeypatch, hidden)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

        refused = patch_parent(client, parent, "lines", [{"id": hidden.pk, "name": "changed"}])
        created = patch_parent(client, parent, "lines", [{"id": UNKNOWN_PK, "name": "chosen"}])

        assert refused.status_code == status.HTTP_400_BAD_REQUEST, response_body(refused)
        assert refused.data["lines"] == [{"id": [f"Object with pk={hidden.pk} does not exist."]}]
        assert created.status_code == status.HTTP_200_OK, response_body(created)
        assert sorted(parent.lines.values_list("pk", "name")) == [(hidden.pk, "hidden"), (UNKNOWN_PK, "chosen")]

    def test_a_key_sent_under_the_name_pk_may_be_chosen_too(self, client_with_permissions, monkeypatch, parent):
        class PkLineSerializer(InlineLineSerializer):
            pk = serializers.IntegerField(required=False)

            class Meta(InlineLineSerializer.Meta):
                fields = ["pk", "name"]

        class PkLinesSerializer(InlineParentLinesSerializer):
            class Meta(InlineParentLinesSerializer.Meta):
                expandable_fields = {"lines": (PkLineSerializer, {"many": True})}

        monkeypatch.setattr(viewsets.InlineParentLinesViewSet, "serializer_class", PkLinesSerializer)
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

        response = patch_parent(client, parent, "lines", [{"pk": UNKNOWN_PK, "name": "chosen"}])

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert list(parent.lines.values_list("pk", "name")) == [(UNKNOWN_PK, "chosen")]


class TestARuleThatReadsTheParent:
    """Saving the parent can change which rows the user may list. The rows that the form could show decide."""

    @pytest.fixture(autouse=True)
    def list_lines_of_open_parents(self, monkeypatch):
        class RowLevelPermissions(BaseRowLevelPermissions):
            @classmethod
            def check_queryset(cls, queryset, perm, user, perm_type):
                return Q(parent__name="open") | Q(name="public") if perm_type == "list" else None

        monkeypatch.setattr(models.InlineLine, "RowLevelPermissions", RowLevelPermissions, raising=False)

    def patch(self, client, parent, name, lines):
        url = reverse("inline.parent-lines-detail", kwargs={"pk": parent.pk}) + "?nw=lines"
        return client.patch(url, {"name": name, "lines": lines}, format="json")

    def test_a_save_that_hides_the_rows_still_changes_them(self, client_with_permissions):
        parent = models.InlineParent.objects.create(name="open")
        line = models.InlineLine.objects.create(parent=parent, name="line")
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

        response = self.patch(client, parent, "closed", [{"id": line.pk, "name": "changed"}])

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        line.refresh_from_db()
        assert line.name == "changed"

    def test_a_save_that_reveals_a_row_does_not_remove_it(self, client_with_permissions):
        parent = models.InlineParent.objects.create(name="closed")
        public, hidden = (models.InlineLine.objects.create(parent=parent, name=name) for name in ("public", "hidden"))
        client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

        response = self.patch(client, parent, "open", [{"id": public.pk, "name": "public"}])

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert set(parent.lines.all()) == {public, hidden}


def test_a_create_updates_the_single_child_that_saving_the_parent_made(client_with_permissions):
    def add_note(sender, instance, created, **kwargs):
        if created:
            models.InlineNote.objects.create(parent=instance, name="default")

    post_save.connect(add_note, sender=models.InlineParent)
    try:
        response = client_with_permissions("inline.create_inlineparent").post(
            reverse("inline.parent-note-list") + "?nw=note", {"name": "New", "note": {"name": "sent"}}, format="json"
        )
    finally:
        post_save.disconnect(add_note, sender=models.InlineParent)

    assert response.status_code == status.HTTP_201_CREATED, response_body(response)
    assert list(models.InlineNote.objects.values_list("parent_id", "name")) == [(response.data["id"], "sent")]


def test_a_list_that_server_code_passes_to_save_is_saved_as_it_is(client_with_permissions, monkeypatch, parent):
    hidden, added = (models.InlineTag.objects.create(name=name) for name in ("hidden", "added"))
    parent.tags.set([hidden])
    hide(monkeypatch, hidden)
    monkeypatch.setattr(
        viewsets.InlineParentTagsViewSet, "perform_update", lambda view, serializer: serializer.save(tags=[added.pk])
    )
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag")

    response = patch_parent(client, parent, "tags", [], nested=False)

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert list(parent.tags.all()) == [added]


def test_a_row_that_only_the_default_manager_hides_may_change(client_with_permissions, monkeypatch, parent):
    """The relation's own queryset finds the row, and the related viewset lists it, so the user may change it."""
    tag = models.InlineTag.objects.create(name="archived")

    class HidingManager(models.InlineTag._default_manager.__class__):
        def get_queryset(self):
            return super().get_queryset().exclude(pk=tag.pk)

    class AllTagsSerializer(InlineParentTagsSerializer):
        tags = VuedaPrimaryKeyRelatedField(many=True, queryset=models.InlineTag._base_manager.all())

    monkeypatch.setattr(viewsets.InlineParentTagsViewSet, "serializer_class", AllTagsSerializer)
    monkeypatch.setattr(viewsets.InlineTagViewSet, "queryset", models.InlineTag._base_manager.all())
    manager = HidingManager()
    manager.name, manager.model = "objects", models.InlineTag
    monkeypatch.setitem(models.InlineTag._meta.__dict__, "default_manager", manager)
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag", "inline.update_inlinetag")

    response = patch_parent(client, parent, "tags", [{"id": tag.pk, "name": "changed"}])

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    tag.refresh_from_db()
    assert tag.name == "changed"


@pytest.mark.parametrize("nested", [True, False], ids=["nested-rows", "plain-keys"])
def test_a_hidden_link_stays_when_the_viewset_prefetches_only_some_rows(
    client_with_permissions, monkeypatch, parent, nested
):
    shown, hidden = (models.InlineTag.objects.create(name=name) for name in ("shown", "hidden"))
    parent.tags.set([shown, hidden])
    hide(monkeypatch, hidden)
    prefetch = Prefetch("tags", queryset=models.InlineTag.objects.filter(name="shown"))
    monkeypatch.setattr(
        viewsets.InlineParentTagsViewSet, "queryset", models.InlineParent.objects.prefetch_related(prefetch)
    )
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag")

    response = patch_parent(client, parent, "tags", [], nested=nested)

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert list(models.InlineParent.objects.get(pk=parent.pk).tags.all()) == [hidden]


def test_an_update_keeps_a_row_that_saving_the_parent_made(client_with_permissions, parent):
    def add_line(sender, instance, **kwargs):
        models.InlineLine.objects.create(parent=instance, name="made by the save")

    line = models.InlineLine.objects.create(parent=parent, name="line")
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")
    post_save.connect(add_line, sender=models.InlineParent)
    try:
        response = patch_parent(client, parent, "lines", [{"id": line.pk, "name": "line"}])
    finally:
        post_save.disconnect(add_line, sender=models.InlineParent)

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert sorted(parent.lines.values_list("name", flat=True)) == ["line", "made by the save"]


def test_a_plain_list_reads_the_hidden_rows_before_a_direct_relation_saves(
    client_with_permissions, monkeypatch, parent
):
    """The tag rule reads the parent's contact, which the same request renames."""

    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_queryset(cls, queryset, perm, user, perm_type):
            return Q(parents__contact__name="open") if perm_type == "list" else None

    class ContactAndTagsSerializer(InlineParentTagsSerializer):
        class Meta(InlineParentTagsSerializer.Meta):
            fields = [*InlineParentTagsSerializer.Meta.fields, "contact"]
            expandable_fields = {"contact": (InlineContactSerializer, {})}

    monkeypatch.setattr(models.InlineTag, "RowLevelPermissions", RowLevelPermissions, raising=False)
    monkeypatch.setattr(viewsets.InlineParentTagsViewSet, "serializer_class", ContactAndTagsSerializer)
    monkeypatch.setitem(
        registration._registry,
        models.InlineContact._meta.label_lower,
        {"serializer": InlineContactSerializer, "viewset": viewsets.InlineContactViewSet},
    )
    tag = models.InlineTag.objects.create(name="tag")
    parent.tags.set([tag])
    parent.contact = models.InlineContact.objects.create(name="closed")
    parent.save()
    client = client_with_permissions(
        UPDATE_PARENT, "inline.list_inlinetag", "inline.list_inlinecontact", "inline.update_inlinecontact"
    )
    url = reverse("inline.parent-tags-detail", kwargs={"pk": parent.pk}) + "?nw=contact"

    response = client.patch(url, {"contact": {"id": parent.contact_id, "name": "open"}, "tags": []}, format="json")

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert list(parent.tags.all()) == [tag]


def test_a_serializer_that_sets_plain_keys_in_validate_saves(client_with_permissions, monkeypatch, parent):
    tag = models.InlineTag.objects.create(name="tag")

    class DefaultTagSerializer(InlineParentTagsSerializer):
        def validate(self, attrs):
            return {**super().validate(attrs), "tags": [tag.pk]}

    monkeypatch.setattr(viewsets.InlineParentTagsViewSet, "serializer_class", DefaultTagSerializer)

    response = patch_parent(client_with_permissions(UPDATE_PARENT), parent, "tags", [], nested=False)

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert list(parent.tags.all()) == [tag]


def test_a_view_may_save_the_serializer_twice(client_with_permissions, monkeypatch):
    """The second save updates the rows that the first one created, although the user may not list them."""

    def perform_create(view, serializer):
        serializer.save()
        serializer.save(name="Renamed")

    monkeypatch.setattr(viewsets.InlineParentLinesViewSet, "perform_create", perform_create)
    client = client_with_permissions("inline.create_inlineparent")

    response = client.post(
        reverse("inline.parent-lines-list") + "?nw=lines", {"name": "New", "lines": [{"name": "line"}]}, format="json"
    )

    assert response.status_code == status.HTTP_201_CREATED, response_body(response)
    assert list(models.InlineLine.objects.values_list("parent__name", "name")) == [("Renamed", "line")]


def test_a_hidden_link_stays_when_the_view_passes_values_for_the_relation(client_with_permissions, monkeypatch, parent):
    hidden = models.InlineTag.objects.create(name="hidden")
    parent.tags.set([hidden])
    hide(monkeypatch, hidden)
    monkeypatch.setattr(
        viewsets.InlineParentTagsViewSet,
        "perform_update",
        lambda view, serializer: serializer.save(tags={"name": "set by the view"}),
    )
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag", "inline.update_inlinetag")

    response = patch_parent(client, parent, "tags", [{"id": hidden.pk}])

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    hidden.refresh_from_db()
    assert (hidden.name, list(parent.tags.all())) == ("hidden", [hidden])


def test_another_spelling_of_a_key_finds_its_row():
    gadget = UUIDKeyGadget.objects.create(name="gadget")
    key = str(gadget.pk).upper()

    found = InlineParentTagsSerializer()._saved_rows_by_pk(
        UUIDKeyGadget.objects.all(), UUIDKeyGadgetSerializer(), [{"id": key}]
    )

    assert found == {key: gadget}


def test_a_row_that_names_two_keys_is_refused(client_with_permissions, monkeypatch, parent):
    """A body could otherwise choose one row with ``pk`` and save over another through a writable ``id``."""

    class KeyedLineSerializer(InlineLineSerializer):
        id = serializers.IntegerField(required=False)

    class KeyedLinesSerializer(InlineParentLinesSerializer):
        class Meta(InlineParentLinesSerializer.Meta):
            expandable_fields = {"lines": (KeyedLineSerializer, {"many": True})}

    monkeypatch.setattr(viewsets.InlineParentLinesViewSet, "serializer_class", KeyedLinesSerializer)
    visible = models.InlineLine.objects.create(parent=parent, name="visible")
    other = models.InlineLine.objects.create(parent=models.InlineParent.objects.create(name="other"), name="other")
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")

    response = patch_parent(client, parent, "lines", [{"pk": visible.pk, "id": other.pk, "name": "taken"}])

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
    assert sorted(models.InlineLine.objects.values_list("pk", "parent_id", "name")) == [
        (visible.pk, parent.pk, "visible"),
        (other.pk, other.parent_id, "other"),
    ]


def test_a_second_save_does_not_change_a_hidden_row_that_the_first_one_kept(
    client_with_permissions, monkeypatch, parent
):
    hidden = models.InlineTag.objects.create(name="hidden")
    parent.tags.set([hidden])
    hide(monkeypatch, hidden)

    def perform_update(view, serializer):
        serializer.save()
        serializer.save(tags={"name": "set by the view"})

    monkeypatch.setattr(viewsets.InlineParentTagsViewSet, "perform_update", perform_update)
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlinetag", "inline.update_inlinetag")

    response = patch_parent(client, parent, "tags", [{"id": hidden.pk}])

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    hidden.refresh_from_db()
    assert hidden.name == "hidden"


def test_a_form_body_saved_twice_creates_each_row_once(client_with_permissions, monkeypatch):
    """A form body builds its nested rows again on each read, so the saved keys come from the database."""

    def perform_create(view, serializer):
        serializer.save()
        serializer.save(name="Renamed")

    monkeypatch.setattr(viewsets.InlineParentLinesViewSet, "perform_create", perform_create)
    client = client_with_permissions("inline.create_inlineparent")

    response = client.post(
        reverse("inline.parent-lines-list") + "?nw=lines",
        {"name": "New", "lines[0]name": "line"},
        format="multipart",
    )

    assert response.status_code == status.HTTP_201_CREATED, response_body(response)
    assert list(models.InlineLine.objects.values_list("parent__name", "name")) == [("Renamed", "line")]


def test_a_second_save_keeps_a_hidden_row_that_a_receiver_made(client_with_permissions, monkeypatch, parent):
    """The first save's receiver makes a row that the user may not list. Only rows that the serializer saved count."""

    def add_hidden_line(sender, instance, **kwargs):
        if not instance.lines.filter(name="audit").exists():
            models.InlineLine.objects.create(parent=instance, name="audit")

    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_queryset(cls, queryset, perm, user, perm_type):
            return ~Q(name="audit") if perm_type == "list" else None

    def perform_update(view, serializer):
        serializer.save()
        serializer.save(name="Renamed")

    monkeypatch.setattr(models.InlineLine, "RowLevelPermissions", RowLevelPermissions, raising=False)
    monkeypatch.setattr(viewsets.InlineParentLinesViewSet, "perform_update", perform_update)
    line = models.InlineLine.objects.create(parent=parent, name="line")
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")
    post_save.connect(add_hidden_line, sender=models.InlineParent)
    try:
        response = patch_parent(client, parent, "lines", [{"id": line.pk, "name": "line"}])
    finally:
        post_save.disconnect(add_hidden_line, sender=models.InlineParent)

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert sorted(parent.lines.values_list("name", flat=True)) == ["audit", "line"]


def test_a_change_that_saving_the_parent_makes_to_a_child_stays(client_with_permissions, parent):
    """The plan keeps the keys, and each row is read after the parent saved, as drf-writable-nested reads it."""

    def mark_lines(sender, instance, **kwargs):
        models.InlineLine.objects.filter(parent=instance).update(name="marked by the save")

    line = models.InlineLine.objects.create(parent=parent, name="line")
    client = client_with_permissions(UPDATE_PARENT, "inline.list_inlineline")
    post_save.connect(mark_lines, sender=models.InlineParent)
    try:
        response = patch_parent(client, parent, "lines", [{"id": line.pk}])
    finally:
        post_save.disconnect(mark_lines, sender=models.InlineParent)

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    line.refresh_from_db()
    assert line.name == "marked by the save"
