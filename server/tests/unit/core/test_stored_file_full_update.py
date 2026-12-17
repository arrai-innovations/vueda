"""
A full update (``PUT``) that leaves a required file out of the body keeps the file that the saved row holds.

A JSON body cannot send a stored file back, so the client's update form leaves an unchanged file out. These tests send
each request through a ``tests.inline`` route: the attachment's own route, and the parent's route with
``?nw=attachments`` for nested rows.
"""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework import status

from tests.conftest import response_body
from tests.inline import models


REQUIRED = "No file was submitted."
NULL = "This field may not be null."
STORED = "inline/attachments/stored.pdf"


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)


@pytest.fixture
def parent(db):
    return models.InlineParent.objects.create(name="Order 1")


def attachment_url(attachment=None):
    if attachment is None:
        return reverse("inline.inlineattachment-list")
    return reverse("inline.inlineattachment-detail", kwargs={"pk": attachment.pk})


def parent_url(parent):
    return reverse("inline.parent-attachments-detail", kwargs={"pk": parent.pk}) + "?nw=attachments"


def stored_file(attachment):
    return models.InlineAttachment.objects.values_list("file", flat=True).get(pk=attachment.pk)


@pytest.mark.django_db
class TestAttachmentRoute:
    """The attachment's own route, where the attachment is the row that the request addresses."""

    def test_put_omitting_file_keeps_stored_file(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineattachment")

        response = client.put(attachment_url(attachment), {"name": "Proof 2", "parent": parent.pk}, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert stored_file(attachment) == STORED
        assert models.InlineAttachment.objects.get(pk=attachment.pk).name == "Proof 2"

    def test_put_omitting_file_fails_without_stored_file(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file="")
        client = client_with_permissions("inline.update_inlineattachment")

        response = client.put(attachment_url(attachment), {"name": "Proof", "parent": parent.pk}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        # The missing file is the only reason that the save fails. The test settings add serverStack to each error.
        assert set(response.data) - {"serverStack"} == {"file"}, response_body(response)
        assert response.data["file"] == [REQUIRED]

    def test_put_with_null_fails(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineattachment")

        response = client.put(
            attachment_url(attachment), {"name": "Proof", "parent": parent.pk, "file": None}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        # The null file is the only reason that the save fails. The test settings add serverStack to each error.
        assert set(response.data) - {"serverStack"} == {"file"}, response_body(response)
        assert response.data["file"] == [NULL]
        assert stored_file(attachment) == STORED

    def test_patch_omitting_file_keeps_stored_file(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineattachment")

        response = client.patch(attachment_url(attachment), {"name": "Proof 2"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert stored_file(attachment) == STORED

    def test_create_without_file_fails(self, client_with_permissions, parent):
        client = client_with_permissions("inline.create_inlineattachment", "inline.list_inlineparent")

        response = client.post(attachment_url(), {"name": "Proof", "parent": parent.pk}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        # The missing file is the only reason that the save fails. The test settings add serverStack to each error.
        assert set(response.data) - {"serverStack"} == {"file"}, response_body(response)
        assert response.data["file"] == [REQUIRED]
        assert not models.InlineAttachment.objects.exists()

    def test_create_with_file_saves_it(self, client_with_permissions, parent):
        client = client_with_permissions("inline.create_inlineattachment", "inline.list_inlineparent")
        upload = SimpleUploadedFile("proof.pdf", b"proof bytes", "application/pdf")

        response = client.post(attachment_url(), {"name": "Proof", "parent": parent.pk, "file": upload})

        assert response.status_code == status.HTTP_201_CREATED, response_body(response)
        attachment = models.InlineAttachment.objects.get()
        assert attachment.file.read() == b"proof bytes"


@pytest.mark.django_db
class TestParentRouteNestedRows:
    """The parent's route with ``?nw=attachments``, where each attachment is a nested row."""

    def test_put_saved_row_omitting_file_keeps_stored_file(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineparent", "inline.list_inlineattachment")

        response = client.put(
            parent_url(parent),
            {"name": "Order 1", "attachments": [{"id": attachment.pk, "name": "Proof 2"}]},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert stored_file(attachment) == STORED
        assert models.InlineAttachment.objects.get(pk=attachment.pk).name == "Proof 2"

    def test_patch_saved_row_omitting_file_keeps_stored_file(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineparent", "inline.list_inlineattachment")

        response = client.patch(
            parent_url(parent), {"attachments": [{"id": attachment.pk, "name": "Proof 2"}]}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert stored_file(attachment) == STORED

    def test_put_new_row_without_file_fails(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineparent", "inline.list_inlineattachment")

        response = client.put(
            parent_url(parent),
            {"name": "Order 1", "attachments": [{"id": attachment.pk, "name": "Proof"}, {"name": "New"}]},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["attachments"] == {1: {"file": [REQUIRED]}}
        assert list(parent.attachments.values_list("name", flat=True)) == ["Proof"]

    def test_put_saved_row_without_stored_file_fails(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file="")
        client = client_with_permissions("inline.update_inlineparent", "inline.list_inlineattachment")

        response = client.put(
            parent_url(parent),
            {"name": "Order 2", "attachments": [{"id": attachment.pk, "name": "Proof 2"}]},
            format="json",
        )

        # The parent's validation defers a row that names a primary key, so the save-time check reports it.
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["attachments"] == [{"file": [REQUIRED]}]
        assert models.InlineParent.objects.get(pk=parent.pk).name == "Order 1"

    def test_put_row_of_another_parent_fails(self, client_with_permissions, parent):
        other = models.InlineParent.objects.create(name="Order 2")
        attachment = models.InlineAttachment.objects.create(parent=other, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineparent", "inline.list_inlineattachment")

        response = client.put(
            parent_url(parent),
            {"name": "Order 1", "attachments": [{"id": attachment.pk, "name": "Taken"}]},
            format="json",
        )

        # A primary key outside the parent's rows fails like an unknown key.
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["attachments"] == [{"id": [f"Object with pk={attachment.pk} does not exist."]}]
        assert models.InlineAttachment.objects.get(pk=attachment.pk).parent == other

    def test_put_saved_row_with_null_fails(self, client_with_permissions, parent):
        attachment = models.InlineAttachment.objects.create(parent=parent, name="Proof", file=STORED)
        client = client_with_permissions("inline.update_inlineparent", "inline.list_inlineattachment")

        response = client.put(
            parent_url(parent),
            {"name": "Order 1", "attachments": [{"id": attachment.pk, "name": "Proof", "file": None}]},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["attachments"] == {0: {"file": [NULL]}}
        assert stored_file(attachment) == STORED
