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
CREATE_PERMISSION = f"{User._meta.app_label}.create_{User._meta.model_name}"
NEW_USER = {"email": "new@domain.invalid", "name": "New", "password": "a-Long-password-91"}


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


def send(actor, method, data, pk=None, query=""):
    path = f"/users/{query}"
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

    response = send(actor, "patch", {"groups": [privileged_group.pk]}, pk=target.pk)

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


def test_a_user_under_a_denial_may_not_remove_its_group_from_their_own_account(user_with_permissions, denying_group):
    actor = user_with_permissions(*USER_PERMISSIONS, groups=[denying_group.name])

    response = send(actor, "patch", {"groups": []}, pk=actor.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "Restricted" in str(response.data["groups"])
    assert group_names(actor) == {"Restricted"}


def test_adds_and_removes_a_group_whose_permissions_the_actor_holds(user_with_permissions, privileged_group):
    # The actor does not hold auth.list_group. The groups field links any group, so validate_groups alone decides.
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions()

    added = send(actor, "patch", {"groups": [privileged_group.pk]}, pk=target.pk)
    assert added.status_code == status.HTTP_200_OK, added.data
    assert group_names(target) == {"Privileged"}

    removed = send(actor, "patch", {"groups": []}, pk=target.pk)
    assert removed.status_code == status.HTTP_200_OK, removed.data
    assert group_names(target) == set()


def test_resending_current_groups_succeeds_when_the_actor_may_not_change_them(user_with_permissions, denying_group):
    actor = user_with_permissions(*USER_PERMISSIONS, groups=[denying_group.name])

    response = send(actor, "patch", {"name": "Renamed", "groups": [denying_group.pk]}, pk=actor.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=actor.pk).name == "Renamed"
    assert group_names(actor) == {"Restricted"}


def test_a_superuser_may_change_any_group(privileged_group):
    actor = User.objects.create_superuser(email="root@domain.invalid", name="Root", password="unused-password")
    target = User.objects.create_user(email="target@domain.invalid", name="Target")

    response = send(actor, "patch", {"groups": [privileged_group.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert group_names(target) == {"Privileged"}


def test_refuses_a_new_user_in_a_group_that_names_a_permission_the_actor_lacks(user_with_permissions, privileged_group):
    actor = user_with_permissions(CREATE_PERMISSION, *USER_PERMISSIONS)

    response = send(actor, "post", {**NEW_USER, "groups": [privileged_group.pk]})

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "groups" in response.data
    assert not User.objects.filter(email="new@domain.invalid").exists()


def test_creates_a_user_in_the_groups_that_the_actor_may_assign(user_with_permissions, privileged_group):
    Group.objects.create(name="Unrequested")
    actor = user_with_permissions(CREATE_PERMISSION, *USER_PERMISSIONS, GROUP_PERMISSION)

    response = send(actor, "post", {**NEW_USER, "groups": [privileged_group.pk]})

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert group_names(User.objects.get(email="new@domain.invalid")) == {"Privileged"}


def test_creates_a_user_in_no_group_from_an_empty_list(user_with_permissions):
    actor = user_with_permissions(CREATE_PERMISSION, *USER_PERMISSIONS)

    response = send(actor, "post", {**NEW_USER, "groups": []})

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert group_names(User.objects.get(email="new@domain.invalid")) == set()


def test_creates_a_user_without_groups_in_the_body(user_with_permissions):
    actor = user_with_permissions(CREATE_PERMISSION, *USER_PERMISSIONS)

    response = send(actor, "post", NEW_USER)

    assert response.status_code == status.HTTP_201_CREATED, response.data
    assert group_names(User.objects.get(email="new@domain.invalid")) == set()


def state_group(name, grant_or_deny, permissions=()):
    """
    Return a group whose workflow state rule grants or denies `auth.delete_group` in one state.

    `permissions` adds model permissions, in the form `<app_label>.<codename>`, to the group.
    """
    group = Group.objects.create(name=name)
    for permission in permissions:
        app_label, codename = permission.split(".")
        group.permissions.add(Permission.objects.get(content_type__app_label=app_label, codename=codename))
    workflow, _ = Workflow.objects.get_or_create(
        content_type=ContentType.objects.get_for_model(ContentType),
        defaults={"code": "group-assignment", "name": "Group assignment"},
    )
    state, _ = State.objects.get_or_create(workflow=workflow, code="draft", defaults={"name": "Draft"})
    StatePermission.objects.create(
        state=state,
        permission=Permission.objects.get(content_type__app_label="auth", codename="delete_group"),
        group=group,
        grant_or_deny=grant_or_deny,
    )
    return group


def test_refuses_to_add_a_group_whose_state_rule_grants_a_permission_the_actor_lacks(user_with_permissions):
    group = state_group("Stateful", grant_or_deny=True)
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [group.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert group_names(target) == set()


def test_adds_a_group_whose_state_rule_only_denies(user_with_permissions):
    group = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [group.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert group_names(target) == {"Restricting"}


def test_a_member_of_a_group_with_a_state_grant_may_add_another_user_to_it(user_with_permissions):
    group = state_group("Managers", grant_or_deny=True, permissions=USER_PERMISSIONS)
    actor = user_with_permissions(groups=[group.name])
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [group.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert group_names(target) == {"Managers"}


def test_a_model_permission_covers_a_state_grant_of_the_same_permission(user_with_permissions):
    group = state_group("Stateful", grant_or_deny=True)
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [group.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data


def test_a_user_who_holds_a_denied_permission_without_the_denial_may_remove_the_group(user_with_permissions):
    group = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions(GROUP_PERMISSION, groups=[group.name])

    response = send(actor, "patch", {"groups": []}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert group_names(target) == set()


def test_a_user_who_lacks_a_denied_permission_may_not_remove_the_group(user_with_permissions):
    group = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(groups=[group.name])

    response = send(actor, "patch", {"groups": []}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert group_names(target) == {"Restricting"}


def test_a_user_under_a_denial_may_not_add_a_group_that_grants_the_denied_permission(user_with_permissions):
    denying = state_group("Restricting", grant_or_deny=False)
    granting = state_group("Stateful", grant_or_deny=True)
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION, groups=[denying.name])
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [granting.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert group_names(target) == set()


def test_a_user_whose_grant_and_denial_share_a_state_may_not_add_the_granting_group(user_with_permissions):
    denying = state_group("Restricting", grant_or_deny=False)
    granting = state_group("Stateful", grant_or_deny=True)
    actor = user_with_permissions(*USER_PERMISSIONS, groups=[denying.name, granting.name])
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [granting.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert group_names(target) == set()


def test_a_user_under_a_denial_who_holds_the_permission_may_not_remove_the_group_from_their_own_account(
    user_with_permissions,
):
    group = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION, groups=[group.name])

    response = send(actor, "patch", {"groups": []}, pk=actor.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert group_names(actor) == {"Restricting"}


def test_removing_one_of_two_groups_with_the_same_denial_lifts_nothing(user_with_permissions):
    first = state_group("Restricting", grant_or_deny=False)
    second = state_group("Also restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(groups=[first.name, second.name])

    response = send(actor, "patch", {"groups": [second.pk]}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert group_names(target) == {"Also restricting"}


def test_refuses_to_add_a_group_by_a_nested_key_that_names_a_permission_the_actor_lacks(
    user_with_permissions, privileged_group
):
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [{"id": privileged_group.pk}]}, pk=target.pk, query="?nw=groups")

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "Privileged" in str(response.data["groups"])
    assert group_names(target) == set()


def test_refuses_to_remove_a_group_through_a_nested_write_when_the_actor_lacks_the_denied_permission(
    user_with_permissions,
):
    group = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(groups=[group.name])

    response = send(actor, "patch", {"groups": []}, pk=target.pk, query="?nw=groups")

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "Restricting" in str(response.data["groups"])
    assert group_names(target) == {"Restricting"}


def test_adds_a_group_by_a_nested_key_whose_permissions_the_actor_holds(user_with_permissions, privileged_group):
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [{"id": privileged_group.pk}]}, pk=target.pk, query="?nw=groups")

    assert response.status_code == status.HTTP_200_OK, response.data
    assert group_names(target) == {"Privileged"}


@pytest.mark.parametrize(
    ("groups", "query", "message"),
    [
        pytest.param([999999], "", 'Invalid pk "999999" - object does not exist.', id="primary-key"),
        # A nonzero key, so the row reads as naming a group rather than as a new row without a key.
        pytest.param([{"id": 999999}], "?nw=groups", "Object with pk=999999 does not exist.", id="nested-key"),
    ],
)
def test_a_key_that_names_no_group_answers_400(user_with_permissions, groups, query, message):
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions()
    assert not Group.objects.filter(pk=999999).exists()

    response = send(actor, "patch", {"groups": groups}, pk=target.pk, query=query)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert message in str(response.data["groups"])
    assert group_names(target) == set()


def test_a_nested_row_that_creates_a_group_needs_a_registered_group_viewset(user_with_permissions):
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions()

    response = send(actor, "patch", {"groups": [{"name": "Created inline"}]}, pk=target.pk, query="?nw=groups")

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert not Group.objects.filter(name="Created inline").exists()
    assert group_names(target) == set()


def test_a_nested_row_that_renames_a_group_needs_a_registered_group_viewset(user_with_permissions, privileged_group):
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions()

    response = send(
        actor,
        "patch",
        {"groups": [{"id": privileged_group.pk, "name": "Renamed inline"}]},
        pk=target.pk,
        query="?nw=groups",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert Group.objects.get(pk=privileged_group.pk).name == "Privileged"
    assert group_names(target) == set()
