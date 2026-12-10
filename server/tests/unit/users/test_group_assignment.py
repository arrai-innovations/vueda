"""
``UserSerializer`` lets a user add or remove a group only when they hold every permission that the group names.
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from rest_framework import status
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from vueda.core.viewsets import VuedaViewSet
from vueda.info import registration
from vueda.user.serializers import UserSerializer
from vueda.workflow.models import State
from vueda.workflow.models import StatePermission
from vueda.workflow.models import Workflow


pytestmark = pytest.mark.django_db
User = get_user_model()
USER_PERMISSIONS = (
    f"{User._meta.app_label}.update_{User._meta.model_name}",
    f"{User._meta.app_label}.read_{User._meta.model_name}",
)
GROUP_PERMISSION = "auth.delete_group"


class UserViewSet(VuedaViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer


@pytest.fixture(autouse=True)
def registered(monkeypatch):
    monkeypatch.setitem(
        registration._registry, User._meta.label_lower, {"serializer": UserSerializer, "viewset": UserViewSet}
    )


@pytest.fixture
def privileged_group():
    group = Group.objects.create(name="Privileged")
    group.permissions.add(Permission.objects.get(content_type__app_label="auth", codename="delete_group"))
    return group


def send(actor, method, data, pk=None):
    path = "/users/?e=groups"
    request = getattr(APIRequestFactory(), method)(path, data, format="json")
    force_authenticate(request, user=actor)
    action = {"post": "create", "put": "update", "patch": "partial_update"}[method]
    with transaction.atomic():
        if pk is None:
            return UserViewSet.as_view({method: action})(request)
        return UserViewSet.as_view({method: action})(request, pk=pk)


def group_names(user):
    return set(User.objects.get(pk=user.pk).groups.values_list("name", flat=True))


@pytest.mark.parametrize("target_is_actor", [False, True], ids=["another-user", "own-account"])
def test_refuses_to_add_a_group_that_names_a_permission_the_actor_lacks(
    user_with_permissions, privileged_group, target_is_actor
):
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = actor if target_is_actor else user_with_permissions()

    response = send(actor, "patch", {"groups": [privileged_group.name]}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "Privileged" in str(response.data["groups"])
    assert group_names(target) == set()


@pytest.fixture
def denying_group():
    """A group whose only rule denies `auth.delete_group` in a workflow state, which the actor does not hold."""
    group = Group.objects.create(name="Restricted")
    workflow = Workflow.objects.create(
        code="group-removal", name="Group removal", content_type=ContentType.objects.get_for_model(ContentType)
    )
    StatePermission.objects.create(
        state=State.objects.create(workflow=workflow, code="draft", name="Draft"),
        permission=Permission.objects.get(content_type__app_label="auth", codename="delete_group"),
        group=group,
        grant_or_deny=False,
    )
    return group


def test_refuses_to_remove_a_group_that_names_a_permission_the_actor_lacks(user_with_permissions, denying_group):
    # Another user in such a group holds a permission that the actor lacks, so the update of that user fails
    # before the group rule runs. The actor's own account isolates the group rule: leaving the group lifts its
    # denial.
    actor = user_with_permissions(*USER_PERMISSIONS, groups=[denying_group.name])

    response = send(actor, "patch", {"groups": []}, pk=actor.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "Restricted" in str(response.data["groups"])
    assert group_names(actor) == {"Restricted"}


def test_adds_and_removes_a_group_whose_permissions_the_actor_holds(user_with_permissions, privileged_group):
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions()

    added = send(actor, "patch", {"groups": [privileged_group.name]}, pk=target.pk)
    assert added.status_code == status.HTTP_200_OK, added.data
    assert group_names(target) == {"Privileged"}

    removed = send(actor, "patch", {"groups": []}, pk=target.pk)
    assert removed.status_code == status.HTTP_200_OK, removed.data
    assert group_names(target) == set()


def test_resending_current_groups_succeeds_when_the_actor_may_not_change_them(user_with_permissions, denying_group):
    actor = user_with_permissions(*USER_PERMISSIONS, groups=[denying_group.name])

    response = send(actor, "patch", {"name": "Renamed", "groups": [denying_group.name]}, pk=actor.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=actor.pk).name == "Renamed"
    assert group_names(actor) == {"Restricted"}


def test_a_superuser_may_change_any_group(privileged_group):
    actor = User.objects.create_superuser(email="root@domain.invalid", name="Root", password="unused-password")
    target = User.objects.create_user(email="target@domain.invalid", name="Target")

    response = send(actor, "patch", {"groups": [privileged_group.name]}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert group_names(target) == {"Privileged"}


def test_refuses_a_new_user_in_a_group_that_names_a_permission_the_actor_lacks(user_with_permissions, privileged_group):
    actor = user_with_permissions(f"{User._meta.app_label}.create_{User._meta.model_name}", *USER_PERMISSIONS)

    response = send(
        actor,
        "post",
        {"email": "new@domain.invalid", "name": "New", "password": "a-Long-password-91", "groups": ["Privileged"]},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "groups" in response.data
    assert not User.objects.filter(email="new@domain.invalid").exists()


@pytest.mark.parametrize("grant_or_deny", [True, False], ids=["grant", "deny"])
def test_a_workflow_state_rule_counts_as_a_permission_that_the_group_names(user_with_permissions, grant_or_deny):
    group = Group.objects.create(name="Stateful")
    workflow = Workflow.objects.create(
        code="group-assignment", name="Group assignment", content_type=ContentType.objects.get_for_model(ContentType)
    )
    state = State.objects.create(workflow=workflow, code="draft", name="Draft")
    StatePermission.objects.create(
        state=state,
        permission=Permission.objects.get(content_type__app_label="auth", codename="delete_group"),
        group=group,
        grant_or_deny=grant_or_deny,
    )
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [group.name]}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert group_names(target) == set()
