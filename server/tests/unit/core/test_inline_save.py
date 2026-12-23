"""
Inline saves, sent through a viewset route in the shape that the client sends them.

Each scenario in ``tests/fixtures/inline-save.json`` names an inline action, the rows saved before it, the request that
the client sends for it, and the rows that the save leaves. The client spec
``client/tests/unit/lib/form/field-set/inlineSaveRequest.integration.spec.js`` proves that the real form and inlines
send each request. These tests send the same request, with the same ``nw`` and ``f`` parameters, through the
``tests.inline`` route for its relation. A change on either side that breaks the other fails one of the two suites.

The request goes through a route, not a serializer call, because ``nw`` is what swaps a relation for its nested
serializer (``FlexFieldsWriteableNestedSerializerMixin._expand_fields_for_write``).
"""

import json
from pathlib import Path
from urllib.parse import urlencode

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from rest_framework import status

from tests.conftest import TEST_PASSWORD
from tests.conftest import response_body
from tests.inline import models
from tests.inline import serializers
from tests.inline import viewsets
from vueda.info import registration


FIXTURE = json.loads((Path(__file__).parents[2] / "fixtures" / "inline-save.json").read_text())
PARENT_PK = FIXTURE["parent_pk"]

RELATED_MODELS = {
    "lines": models.InlineLine,
    "tags": models.InlineTag,
    "note": models.InlineNote,
    "contact": models.InlineContact,
    "address": models.InlineAddress,
}

# A nested write checks the related model's canonical viewset before it saves a shared row (forward and
# many-to-many relations), so those models need a registration.
SHARED_ROW_REGISTRATIONS = (
    (serializers.InlineContactSerializer, viewsets.InlineContactViewSet),
    (serializers.InlineAddressSerializer, viewsets.InlineAddressViewSet),
    (serializers.InlineTagSerializer, viewsets.InlineTagViewSet),
)


SHARED_ROW_RELATIONS = frozenset({"contact", "address", "tags"})

UPDATE_PARENT = "inline.update_inlineparent"


@pytest.fixture
def client_with_inline_permissions(client_with_permissions, monkeypatch):
    """Register the shared-row models, and return ``client_with_permissions``."""
    for serializer, viewset in SHARED_ROW_REGISTRATIONS:
        monkeypatch.setitem(
            registration._registry,
            serializer.Meta.model._meta.label_lower,
            {"serializer": serializer, "viewset": viewset},
        )
    return client_with_permissions


def scenario_permissions(scenario):
    """
    Return the permissions that the scenario's request needs.

    The request needs the scenario's view permission on the parent. A forward or many-to-many row in the body also
    needs a permission on the related model. A row without a primary key needs create, and a row with a primary key
    and other fields needs update. A row that holds only its primary key links a saved row and needs no such
    permission. Reverse relation rows get no create or update check of their own. An update changes or removes only
    the saved related rows that the user may list, so it needs list on the related model.
    """
    permissions = [f"inline.{scenario['view']}_inlineparent"]
    relation = scenario["relation"]
    if scenario["view"] == "update":
        permissions.append(f"inline.list_{RELATED_MODELS[relation]._meta.model_name}")
    if relation not in SHARED_ROW_RELATIONS:
        return permissions
    value = scenario["request"]["body"][relation]
    rows = value if isinstance(value, list) else [value] if value else []
    model_name = RELATED_MODELS[relation]._meta.model_name
    for row in rows:
        if set(row) - {"id"}:
            permission = f"inline.{'update' if 'id' in row else 'create'}_{model_name}"
            if permission not in permissions:
                permissions.append(permission)
    return permissions


def save_parent_and_related(relation, saved):
    """Create the parent and the related rows that ``saved`` describes, with the primary keys that it gives.

    A ``None`` value for the relation saves the parent without a related row.
    """
    parent = models.InlineParent.objects.create(id=PARENT_PK, name=saved["name"])
    value = saved[relation]
    if value is None:
        return parent
    if relation == "lines":
        for row in value:
            models.InlineLine.objects.create(parent=parent, **row)
    elif relation == "tags":
        parent.tags.add(*(models.InlineTag.objects.create(**row) for row in value))
    elif relation == "note":
        models.InlineNote.objects.create(parent=parent, **value)
    else:
        setattr(parent, relation, RELATED_MODELS[relation].objects.create(**value))
        parent.save()
    return parent


def linked_names(parent, relation):
    """Return the sorted names of the rows that the parent's relation holds."""
    if relation in {"lines", "tags"}:
        return sorted(getattr(parent, relation).values_list("name", flat=True))
    related = RELATED_MODELS[relation].objects.filter(
        **({"parent": parent} if relation == "note" else {"inlineparent": parent})
    )
    return sorted(related.values_list("name", flat=True))


def query_string(request):
    """Encode ``nw`` and ``f`` the way the client's CRUD adapter does: comma-joined, and left out when empty."""
    params = {key: ",".join(request[key]) for key in ("nw", "f") if request[key]}
    return f"?{urlencode(params)}" if params else ""


def assert_scenario_saves(client, scenario, route):
    """Send the scenario's request through the parent route ``route`` and check the rows that the save leaves."""
    relation, request = scenario["relation"], scenario["request"]
    if scenario["view"] == "update":
        save_parent_and_related(relation, scenario["saved"])
        url = reverse(f"{route}-detail", kwargs={"pk": PARENT_PK}) + query_string(request)
        response = client.put(url, data=request["body"], format="json")
        expected_status = status.HTTP_200_OK
    else:
        url = reverse(f"{route}-list") + query_string(request)
        response = client.post(url, data=request["body"], format="json")
        expected_status = status.HTTP_201_CREATED

    assert response.status_code == expected_status, response_body(response)
    parent = models.InlineParent.objects.get(pk=response.data["id"])
    assert {
        "name": parent.name,
        "linked": linked_names(parent, relation),
        "rows": sorted(RELATED_MODELS[relation].objects.values_list("name", flat=True)),
    } == scenario["result"]

    # A row sent with its primary key is updated in place. A row sent without one would be created again, and the
    # saved row that it replaces deleted, which the names above cannot tell apart.
    sent = request["body"].get(relation)
    for row in sent if isinstance(sent, list) else [sent] if sent else []:
        if "id" in row:
            assert RELATED_MODELS[relation].objects.get(pk=row["id"]).name == row["name"]


@pytest.mark.django_db
@pytest.mark.parametrize("scenario", FIXTURE["scenarios"], ids=lambda scenario: scenario["name"])
def test_inline_save_request(client_with_inline_permissions, scenario):
    client = client_with_inline_permissions(*scenario_permissions(scenario))
    assert_scenario_saves(client, scenario, f"inline.parent-{scenario['relation']}")


@pytest.mark.django_db
@pytest.mark.parametrize("route", ["inline.parent-note-default", "inline.parent-note-nullable"])
@pytest.mark.parametrize(
    "scenario",
    [scenario for scenario in FIXTURE["scenarios"] if scenario["relation"] == "note"],
    ids=lambda scenario: scenario["name"],
)
def test_reverse_one_to_one_request_saves_for_each_plain_field(client_with_inline_permissions, scenario, route):
    """
    Each reverse one-to-one request saves whichever way the serializer declares the relation's plain field.

    ``test_inline_save_request`` sends these requests through a serializer that lists ``note`` in
    ``Meta.read_only_fields``. This test sends them through DRF's default field, which is required and rejects
    ``null``, and through a field that ``Meta.extra_kwargs`` makes optional and nullable. Each request that holds
    ``note`` names it in ``nw``, so the nested serializer reads it and the plain field never does.
    """
    client = client_with_inline_permissions(*scenario_permissions(scenario))
    assert_scenario_saves(client, scenario, route)


@pytest.mark.django_db
def test_a_new_reverse_one_to_one_object_replaces_the_saved_child(client_with_inline_permissions):
    """
    A reverse one-to-one body without a primary key replaces the parent's saved child: the update deletes the saved
    child and creates a new one.

    drf-writable-nested would copy the saved child's primary key into the body and update that child
    (``update_or_create_reverse_relations``). VUEDA's ``update`` deletes the rows that the body leaves out first
    (``delete_reverse_relations_if_need``), and a body without a primary key keeps none, so the saved child is gone
    before the copy could find it. A singular inline's Create button shows only while the relation is empty. A model
    config whose ``submitFields`` narrows the relation to dotted entries without its primary key, such as
    ``note.name``, still sends this body on every save. So can another client, so the test records what it does.
    """
    saved_note_pk = 9101
    save_parent_and_related("note", {"name": "Parent", "note": {"id": saved_note_pk, "name": "Saved"}})
    url = reverse("inline.parent-note-detail", kwargs={"pk": PARENT_PK}) + "?nw=note"

    client = client_with_inline_permissions(UPDATE_PARENT, "inline.list_inlinenote")
    response = client.put(url, data={"name": "Parent", "note": {"name": "Replacement"}}, format="json")

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    [(note_pk, note_name)] = models.InlineNote.objects.filter(parent_id=PARENT_PK).values_list("id", "name")
    assert note_name == "Replacement"
    assert note_pk != saved_note_pk
    assert not models.InlineNote.objects.filter(pk=saved_note_pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["post", "put"])
def test_a_row_key_that_the_model_cannot_hold_returns_400(client_with_inline_permissions, method):
    """
    A nested row's primary key names the saved row that the row updates. A key that the row's model cannot hold, such
    as ``"abc"`` for an integer key, fails validation under the row's primary key name, and the write saves no row.
    """
    if method == "put":
        save_parent_and_related("lines", {"name": "Parent", "lines": [{"id": 9101, "name": "Saved"}]})
        url = reverse("inline.parent-lines-detail", kwargs={"pk": PARENT_PK})
        permission = UPDATE_PARENT
    else:
        url = reverse("inline.parent-lines-list")
        permission = "inline.create_inlineparent"
    parents_before = list(models.InlineParent.objects.values_list("id", "name"))
    lines_before = list(models.InlineLine.objects.values_list("id", "parent_id", "name"))

    client = client_with_inline_permissions(permission, "inline.create_inlineline")
    response = getattr(client, method)(
        f"{url}?nw=lines", data={"name": "Changed", "lines": [{"id": "abc", "name": "Line"}]}, format="json"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
    assert "id" in response.data["lines"][0], response_body(response)
    assert list(models.InlineParent.objects.values_list("id", "name")) == parents_before
    assert list(models.InlineLine.objects.values_list("id", "parent_id", "name")) == lines_before


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("relation", "child_model", "parent_pk_after"),
    [
        ("memo", models.InlineMemo, None),
        ("badge", models.InlineBadge, models.SPARE_PARENT_PK),
    ],
    ids=["set-null", "set-default"],
)
def test_null_keeps_a_reverse_one_to_one_child_whose_field_sets_null_or_default(
    client_with_inline_permissions, relation, child_model, parent_pk_after
):
    """
    ``null`` through the expand removes the parent's reverse one-to-one child. ``InlineMemo`` uses ``SET_NULL``, so
    its ``parent`` becomes null. ``InlineBadge`` uses ``SET_DEFAULT``, so its ``parent`` becomes the spare parent. In
    both cases the child stays, and the parent no longer has it.
    """
    parent = models.InlineParent.objects.create(id=PARENT_PK, name="Parent")
    models.InlineParent.objects.create(id=models.SPARE_PARENT_PK, name="Spare")
    child_model.objects.create(id=9101, parent=parent, name="Saved")
    url = reverse(f"inline.parent-{relation}-detail", kwargs={"pk": PARENT_PK}) + f"?nw={relation}"

    client = client_with_inline_permissions(UPDATE_PARENT, f"inline.list_{child_model._meta.model_name}")
    response = client.put(url, data={"name": "Parent", relation: None}, format="json")

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert response.data[relation] is None
    assert child_model.objects.get(pk=9101).parent_id == parent_pk_after


@pytest.mark.django_db
def test_null_deletes_a_reverse_one_to_one_child_without_the_child_delete_permission(api_client):
    """
    A user who may update the parent can delete its reverse one-to-one child by sending ``null`` through the expand.
    The user holds ``update_inlineparent`` and may only list ``InlineNote`` rows. Reverse relation rows get no create,
    update, or delete check of their own, as the nested writable inlines guide says. Only forward and many-to-many rows
    do.
    """
    user = get_user_model().objects.create_user(
        email="inline_editor@domain.invalid", name="Inline Editor", password=TEST_PASSWORD
    )
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="inline", codename="update_inlineparent"),
        Permission.objects.get(content_type__app_label="inline", codename="list_inlinenote"),
    )
    api_client.force_authenticate(user=user)
    save_parent_and_related("note", {"name": "Parent", "note": {"id": 9101, "name": "Saved"}})
    url = reverse("inline.parent-note-detail", kwargs={"pk": PARENT_PK}) + "?nw=note"

    response = api_client.put(url, data={"name": "Parent", "note": None}, format="json")

    assert response.status_code == status.HTTP_200_OK, response_body(response)
    assert not user.has_perm("inline.delete_inlinenote")
    assert not models.InlineNote.objects.filter(pk=9101).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("expand", ["contact", "contact_detail"])
def test_an_expand_keeps_a_declared_field_that_rejects_null(client_with_inline_permissions, expand):
    """
    The serializer declares ``contact_ref`` for ``contact`` with ``allow_null=False``, although the model field allows
    null. Naming an expand of ``contact`` in ``nw`` keeps that rule, so ``null`` cannot clear the link through the
    expand. The declared field's name differs from its ``source``, so the rule finds it through ``source``.
    ``contact`` reaches the field by its own name, and ``contact_detail`` reaches it through its own ``source``.
    """
    save_parent_and_related("contact", {"name": "Parent", "contact": {"id": 9101, "name": "Saved"}})
    url = reverse("inline.parent-declared-contact-detail", kwargs={"pk": PARENT_PK}) + f"?nw={expand}"

    client = client_with_inline_permissions(UPDATE_PARENT)
    response = client.put(url, data={"name": "Parent", expand: None}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data[expand] == ["This field may not be null."]
    assert models.InlineParent.objects.get(pk=PARENT_PK).contact.name == "Saved"


@pytest.mark.django_db
def test_an_expand_keeps_an_extra_kwargs_rule_that_rejects_null(client_with_inline_permissions):
    """
    ``Meta.extra_kwargs`` gives ``contact`` ``allow_null=False``, although the model field allows null. Naming it in
    ``nw`` keeps that rule, so ``null`` cannot clear the link through the expand.
    """
    save_parent_and_related("contact", {"name": "Parent", "contact": {"id": 9101, "name": "Saved"}})
    url = reverse("inline.parent-not-null-contact-detail", kwargs={"pk": PARENT_PK}) + "?nw=contact"

    client = client_with_inline_permissions(UPDATE_PARENT)
    response = client.put(url, data={"name": "Parent", "contact": None}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["contact"] == ["This field may not be null."]
    assert models.InlineParent.objects.get(pk=PARENT_PK).contact.name == "Saved"


@pytest.mark.django_db
def test_a_second_expand_of_the_same_field_keeps_the_extra_kwargs_rule(client_with_inline_permissions):
    """
    ``nw=contact,contact_detail`` swaps ``contact`` for its nested serializer before ``contact_detail`` is built. The
    ``contact_detail`` expand still reads the plain ``contact`` field's ``allow_null=False``, so ``null`` through it
    cannot clear the link.
    """
    save_parent_and_related("contact", {"name": "Parent", "contact": {"id": 9101, "name": "Saved"}})
    url = reverse("inline.parent-not-null-contact-detail", kwargs={"pk": PARENT_PK}) + "?nw=contact,contact_detail"

    client = client_with_inline_permissions(UPDATE_PARENT, "inline.list_inlinecontact")
    response = client.put(
        url,
        data={"name": "Parent", "contact": {"id": 9101, "name": "Saved"}, "contact_detail": None},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["contact_detail"] == ["This field may not be null."]
    assert models.InlineParent.objects.get(pk=PARENT_PK).contact.name == "Saved"


@pytest.mark.django_db
def test_null_for_a_restricted_reverse_one_to_one_child_returns_400(client_with_inline_permissions):
    """
    Another row holds the saved note with ``on_delete=RESTRICT``, so the note cannot be deleted. ``null`` through the
    expand returns a ``400``, as a ``PROTECT`` hold does, and the note stays. The message names the holding row,
    as drf-writable-nested's message for a ``PROTECT`` hold does.
    """
    parent = save_parent_and_related("note", {"name": "Parent", "note": {"id": 9101, "name": "Saved"}})
    models.InlineNoteHold.objects.create(note=parent.note, name="Hold")
    url = reverse("inline.parent-note-detail", kwargs={"pk": PARENT_PK}) + "?nw=note"

    client = client_with_inline_permissions(UPDATE_PARENT, "inline.list_inlinenote")
    response = client.put(url, data={"name": "Parent", "note": None}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
    assert response.data["non_field_errors"] == ["Cannot delete Hold because protected relation exists"], response_body(
        response
    )
    assert models.InlineNote.objects.filter(pk=9101).exists()
