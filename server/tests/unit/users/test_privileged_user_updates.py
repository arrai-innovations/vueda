"""
``UserSerializer`` refuses an update of another user who is a superuser or holds a permission that the requesting
user lacks.
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from rest_framework import status

from tests.unit.users.test_group_assignment import GROUP_PERMISSION
from tests.unit.users.test_group_assignment import USER_PERMISSIONS
from tests.unit.users.test_group_assignment import registered  # noqa: F401
from tests.unit.users.test_group_assignment import send
from vueda.workflow.models import State
from vueda.workflow.models import StatePermission
from vueda.workflow.models import Workflow


pytestmark = pytest.mark.django_db
User = get_user_model()
NEW_PASSWORD = "Taken-over-password-77"
CHANGES = {
    "password": {"password": NEW_PASSWORD, "password_confirm": NEW_PASSWORD},
    "email": {"email": "attacker@domain.invalid"},
    "is_active": {"is_active": False},
    "name": {"name": "Renamed"},
}


def snapshot(user):
    user = User.objects.get(pk=user.pk)
    return (user.password, user.email, user.is_active, user.name)


@pytest.fixture
def superuser():
    return User.objects.create_superuser(email="root@domain.invalid", name="Root", password="original-password-1")


@pytest.mark.parametrize("change", CHANGES, ids=list(CHANGES))
def test_refuses_to_update_a_superuser(user_with_permissions, superuser, change):
    actor = user_with_permissions(*USER_PERMISSIONS)
    before = snapshot(superuser)

    response = send(actor, "patch", CHANGES[change], pk=superuser.pk)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert snapshot(superuser) == before


@pytest.mark.parametrize("change", CHANGES, ids=list(CHANGES))
def test_refuses_to_update_a_user_with_a_permission_the_actor_lacks(user_with_permissions, change):
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    before = snapshot(target)

    response = send(actor, "patch", CHANGES[change], pk=target.pk)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert snapshot(target) == before


def test_counts_the_permissions_of_an_inactive_user(user_with_permissions):
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target.is_active = False
    target.save()

    response = send(actor, "patch", {"is_active": True}, pk=target.pk)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert not User.objects.get(pk=target.pk).is_active


def test_counts_a_workflow_state_rule_of_the_target_users_group(user_with_permissions):
    group = Group.objects.create(name="Stateful")
    workflow = Workflow.objects.create(
        code="privileged-updates",
        name="Privileged updates",
        content_type=ContentType.objects.get_for_model(ContentType),
    )
    StatePermission.objects.create(
        state=State.objects.create(workflow=workflow, code="draft", name="Draft"),
        permission=Permission.objects.get(content_type__app_label="auth", codename="delete_group"),
        group=group,
        grant_or_deny=True,
    )
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(groups=[group.name])

    response = send(actor, "patch", {"name": "Renamed"}, pk=target.pk)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data


@pytest.mark.parametrize("change", CHANGES, ids=list(CHANGES))
def test_updates_a_user_whose_permissions_the_actor_holds(user_with_permissions, change):
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions(GROUP_PERMISSION)
    before = snapshot(target)

    response = send(actor, "patch", CHANGES[change], pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert snapshot(target) != before


def test_a_user_may_update_their_own_account(user_with_permissions):
    actor = user_with_permissions(*USER_PERMISSIONS)

    response = send(actor, "patch", CHANGES["password"], pk=actor.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=actor.pk).check_password(NEW_PASSWORD)


def test_a_superuser_may_update_another_superuser(superuser):
    other = User.objects.create_superuser(email="other@domain.invalid", name="Other", password="original-password-2")

    response = send(superuser, "patch", CHANGES["password"], pk=other.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=other.pk).check_password(NEW_PASSWORD)
