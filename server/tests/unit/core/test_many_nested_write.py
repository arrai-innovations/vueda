"""
A ``many=True`` write saves the nested data of each row, as a single write saves it.

``InlineParentBulkViewSet.create_many`` builds its serializer with ``many=True``, as an integrator's own bulk endpoint
would. Its serializer writes ``contact`` (a direct relation), ``lines`` (a reverse relation), and ``tags`` (a
many-to-many relation). ``nw`` names the relations whose body value holds nested objects in every row.
"""

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from tests.conftest import TEST_PASSWORD
from tests.conftest import response_body
from tests.inline import models
from tests.inline import serializers
from tests.inline import viewsets
from vueda.info import registration


NESTED_WRITE_PARAM = settings.NESTED_WRITE_PARAM
ALL_RELATIONS = "contact,lines,tags"

# A nested write checks the related model's canonical viewset before it saves a shared row (direct and many-to-many
# relations), so those models need a registration.
SHARED_ROW_REGISTRATIONS = (
    (serializers.InlineContactSerializer, viewsets.InlineContactViewSet),
    (serializers.InlineTagSerializer, viewsets.InlineTagViewSet),
)


@pytest.fixture
def superuser(monkeypatch):
    for serializer, viewset in SHARED_ROW_REGISTRATIONS:
        monkeypatch.setitem(
            registration._registry,
            serializer.Meta.model._meta.label_lower,
            {"serializer": serializer, "viewset": viewset},
        )
    return get_user_model().objects.create_superuser(
        email="bulk_admin@domain.invalid", name="Bulk Admin", password=TEST_PASSWORD
    )


@pytest.fixture
def superuser_client(api_client, superuser):
    api_client.force_authenticate(user=superuser)
    return api_client


def create_many(client, rows, nested_write=ALL_RELATIONS):
    query = {NESTED_WRITE_PARAM: nested_write} if nested_write else None
    return client.post(reverse("inline.parent-bulk-create-many", query=query), data=rows, format="json")


def saved_parent(name):
    parent = models.InlineParent.objects.get(name=name)
    return {
        "contact": parent.contact.name if parent.contact else None,
        "lines": sorted(parent.lines.values_list("name", flat=True)),
        "tags": sorted(parent.tags.values_list("name", flat=True)),
    }


@pytest.mark.django_db
class TestManyNestedWrite:
    def test_each_row_saves_its_own_nested_data(self, superuser_client):
        response = create_many(
            superuser_client,
            [
                {"name": "a", "contact": {"name": "contact a"}, "lines": [{"name": "line a"}], "tags": [{"name": "x"}]},
                {
                    "name": "b",
                    "contact": {"name": "contact b"},
                    "lines": [{"name": "line b1"}, {"name": "line b2"}],
                    "tags": [{"name": "y"}, {"name": "z"}],
                },
            ],
        )

        assert response.status_code == status.HTTP_201_CREATED, response_body(response)
        assert saved_parent("a") == {"contact": "contact a", "lines": ["line a"], "tags": ["x"]}
        assert saved_parent("b") == {"contact": "contact b", "lines": ["line b1", "line b2"], "tags": ["y", "z"]}

    def test_a_row_without_nested_data_saves_none_from_another_row(self, superuser_client):
        response = create_many(
            superuser_client,
            [
                {"name": "a", "contact": {"name": "contact a"}, "lines": [{"name": "line a"}], "tags": [{"name": "x"}]},
                {"name": "b", "contact": None, "lines": [], "tags": []},
            ],
        )

        assert response.status_code == status.HTTP_201_CREATED, response_body(response)
        assert saved_parent("a") == {"contact": "contact a", "lines": ["line a"], "tags": ["x"]}
        assert saved_parent("b") == {"contact": None, "lines": [], "tags": []}

    def test_a_row_links_existing_rows_by_primary_key(self, superuser_client):
        contact = models.InlineContact.objects.create(name="existing contact")
        tag = models.InlineTag.objects.create(name="existing tag")

        response = create_many(
            superuser_client,
            [
                {"name": "a", "contact": {"id": contact.pk}, "lines": [], "tags": [{"id": tag.pk}]},
                {"name": "b", "contact": {"name": "contact b"}, "lines": [], "tags": [{"id": tag.pk}]},
            ],
        )

        assert response.status_code == status.HTTP_201_CREATED, response_body(response)
        assert models.InlineParent.objects.get(name="a").contact_id == contact.pk
        assert saved_parent("a")["tags"] == ["existing tag"]
        assert saved_parent("b") == {"contact": "contact b", "lines": [], "tags": ["existing tag"]}

    def test_an_invalid_nested_row_answers_400_at_its_index_and_saves_nothing(self, superuser_client):
        response = create_many(
            superuser_client,
            [
                {"name": "a", "contact": {"name": "contact a"}, "lines": [{"name": "line a"}], "tags": []},
                {"name": "b", "contact": {"name": "contact b"}, "lines": [{}], "tags": []},
            ],
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        # Only the second row's nested line is invalid, so the errors name that row alone.
        assert set(response.data) - {"serverStack"} == {1}
        assert "name" in response.data[1]["lines"][0]
        assert not models.InlineParent.objects.exists()
        assert not models.InlineContact.objects.exists()

    def test_a_failure_in_a_later_row_rolls_back_the_earlier_rows(self, superuser, monkeypatch):
        # VUEDA sets `ATOMIC_REQUESTS`, which would roll back a request through a route on its own. The list's own
        # `save()` must also roll back for a caller outside a request, so this test calls it directly.
        request = Request(
            APIRequestFactory().post("/", [], format="json", QUERY_STRING=f"{NESTED_WRITE_PARAM}={ALL_RELATIONS}")
        )
        request.user = superuser
        view = viewsets.InlineParentBulkViewSet(request=request, action="create_many", format_kwarg=None, kwargs={})
        serializer = view.get_serializer(
            data=[
                {"name": "a", "contact": {"name": "contact a"}, "lines": [{"name": "line a"}], "tags": []},
                {"name": "b", "contact": {"name": "contact b"}, "lines": [{"name": "fails"}], "tags": []},
            ],
            many=True,
        )
        serializer.is_valid(raise_exception=True)
        save_line = models.InlineLine.save

        def fail_one_line(line, *args, **kwargs):
            if line.name == "fails":
                raise RuntimeError("line failed")
            return save_line(line, *args, **kwargs)

        monkeypatch.setattr(models.InlineLine, "save", fail_one_line)

        with pytest.raises(RuntimeError, match="line failed"):
            serializer.save()

        assert not models.InlineParent.objects.exists()
        assert not models.InlineContact.objects.exists()
        assert not models.InlineLine.objects.exists()
