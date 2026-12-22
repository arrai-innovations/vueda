"""
``UserSerializer`` reads ``groups`` as group primary keys, expands them to objects, and offers them as field choices.
"""

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from vueda.core.viewsets import VuedaViewSet
from vueda.info import registration
from vueda.user.serializers import UserSerializer


pytestmark = pytest.mark.django_db
User = get_user_model()
READ_PERMISSION = f"{User._meta.app_label}.read_{User._meta.model_name}"


class UserViewSet(VuedaViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer


@pytest.fixture(autouse=True)
def registered(monkeypatch):
    monkeypatch.setitem(
        registration._registry, User._meta.label_lower, {"serializer": UserSerializer, "viewset": UserViewSet}
    )


@pytest.fixture
def editors():
    return Group.objects.create(name="Editors")


def retrieve(actor, target, query):
    request = APIRequestFactory().get(f"/users/{target.pk}/{query}")
    force_authenticate(request, user=actor)
    return UserViewSet.as_view({"get": "retrieve"})(request, pk=target.pk)


def test_a_read_returns_groups_as_primary_keys(user_with_permissions, editors):
    actor = user_with_permissions(READ_PERMISSION, groups=[editors.name])

    response = retrieve(actor, actor, "")

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data["groups"] == [editors.pk]


def test_a_read_that_selects_other_fields_leaves_groups_out(user_with_permissions, editors):
    actor = user_with_permissions(READ_PERMISSION, groups=[editors.name])

    response = retrieve(actor, actor, "?f=id")

    assert response.status_code == status.HTTP_200_OK, response.data
    assert "groups" not in response.data


def test_expanding_groups_returns_each_group_id_and_name(user_with_permissions, editors):
    actor = user_with_permissions(READ_PERMISSION, groups=[editors.name])

    response = retrieve(actor, actor, "?f=id,groups&e=groups")

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data == {"id": actor.pk, "groups": [{"id": editors.pk, "name": "Editors"}]}


def test_field_choices_list_the_groups_for_a_user_who_may_list_them(client_with_permissions, editors):
    Group.objects.create(name="Reviewers")
    client = client_with_permissions(READ_PERMISSION, "auth.list_group")

    response = client.get(
        reverse("info.model_info_choices-list", args=(User._meta.app_label, User._meta.model_name, "groups"))
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert {(str(row["value"]), row["label"]) for row in response.data["results"]} == {
        (str(group.pk), group.name) for group in Group.objects.all()
    }


def test_field_choices_refuse_a_user_who_may_not_list_groups(client_with_permissions, editors):
    client = client_with_permissions(READ_PERMISSION)

    response = client.get(
        reverse("info.model_info_choices-list", args=(User._meta.app_label, User._meta.model_name, "groups"))
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data


def test_model_info_describes_groups_as_a_many_to_many_field_with_choices(client_with_permissions):
    client = client_with_permissions(READ_PERMISSION)

    response = client.get(
        reverse("info.model_info-detail", args=(User._meta.app_label, User._meta.model_name)),
        data={settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_fields"},
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    groups = response.data["model_fields"]["groups"]
    assert {key: groups[key] for key in ("app_label", "model", "many", "choices", "read_only", "type_serializer")} == {
        "app_label": "auth",
        "model": "group",
        "many": True,
        "choices": True,
        "read_only": False,
        "type_serializer": "ManyRelatedField",
    }
