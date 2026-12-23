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

from tests.conftest import TEST_PASSWORD
from tests.conftest import generated_password
from tests.unit.users.test_group_assignment import GROUP_PERMISSION
from tests.unit.users.test_group_assignment import USER_PERMISSIONS
from tests.unit.users.test_group_assignment import recently_reauthenticated  # noqa: F401
from tests.unit.users.test_group_assignment import registered  # noqa: F401
from tests.unit.users.test_group_assignment import send
from vueda.workflow.models import State
from vueda.workflow.models import StatePermission
from vueda.workflow.models import Workflow


pytestmark = pytest.mark.django_db
User = get_user_model()
NEW_PASSWORD = generated_password()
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
    return User.objects.create_superuser(email="root@domain.invalid", name="Root", password=TEST_PASSWORD)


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
    other = User.objects.create_superuser(email="other@domain.invalid", name="Other", password=TEST_PASSWORD)

    response = send(superuser, "patch", CHANGES["password"], pk=other.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=other.pk).check_password(NEW_PASSWORD)


def test_two_members_of_a_group_with_a_state_grant_may_update_each_other(user_with_permissions):
    from tests.unit.users.test_group_assignment import state_group

    group = state_group("Managers", grant_or_deny=True, permissions=USER_PERMISSIONS)
    actor = user_with_permissions(groups=[group.name])
    target = user_with_permissions(groups=[group.name])

    response = send(actor, "patch", {"name": "Renamed"}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert User.objects.get(pk=target.pk).name == "Renamed"


def test_a_model_permission_covers_the_targets_state_grant(user_with_permissions):
    from tests.unit.users.test_group_assignment import state_group

    group = state_group("Stateful", grant_or_deny=True)
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION)
    target = user_with_permissions(groups=[group.name])

    response = send(actor, "patch", {"name": "Renamed"}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data


def test_a_targets_deny_rule_does_not_count_as_a_permission(user_with_permissions):
    from tests.unit.users.test_group_assignment import state_group

    group = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(groups=[group.name])

    response = send(actor, "patch", {"name": "Renamed"}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data


def test_a_user_under_a_denial_may_not_update_a_user_without_it(user_with_permissions):
    from tests.unit.users.test_group_assignment import state_group

    denying = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION, groups=[denying.name])
    target = user_with_permissions(GROUP_PERMISSION)
    before = snapshot(target)

    response = send(actor, "patch", CHANGES["password"], pk=target.pk)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert snapshot(target) == before


def test_a_user_under_a_denial_may_update_a_user_under_the_same_denial(user_with_permissions):
    from tests.unit.users.test_group_assignment import state_group

    denying = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS, GROUP_PERMISSION, groups=[denying.name])
    target = user_with_permissions(GROUP_PERMISSION, groups=[denying.name])

    response = send(actor, "patch", {"name": "Renamed"}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data


def test_refuses_to_update_the_system_user(user_with_permissions):
    actor = user_with_permissions(*USER_PERMISSIONS)
    system_user = User.objects.get(is_system=True)
    system_user.is_superuser = False
    system_user.save()
    before = snapshot(system_user)

    response = send(actor, "patch", CHANGES["password"], pk=system_user.pk)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert snapshot(system_user) == before


class NamedUserBackend:
    """An authentication backend that grants `auth.delete_group` to each active user named "Backend granted"."""

    def authenticate(self, request, **credentials):
        return None

    def get_all_permissions(self, user_obj, obj=None):
        return {GROUP_PERMISSION} if user_obj.is_active and user_obj.name == "Backend granted" else set()

    def has_perm(self, user_obj, perm, obj=None):
        return perm in self.get_all_permissions(user_obj, obj)


def test_counts_a_permission_from_an_authentication_backend(user_with_permissions, settings):
    settings.AUTHENTICATION_BACKENDS = [
        *settings.AUTHENTICATION_BACKENDS,
        "tests.unit.users.test_privileged_user_updates.NamedUserBackend",
    ]
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(name="Backend granted")

    response = send(actor, "patch", {"name": "Renamed"}, pk=target.pk)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data


def test_a_targets_state_grant_that_its_own_denial_cancels_does_not_count(user_with_permissions):
    from tests.unit.users.test_group_assignment import state_group

    granting = state_group("Stateful", grant_or_deny=True)
    denying = state_group("Restricting", grant_or_deny=False)
    actor = user_with_permissions(*USER_PERMISSIONS)
    target = user_with_permissions(groups=[granting.name, denying.name])

    response = send(actor, "patch", {"name": "Renamed"}, pk=target.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
