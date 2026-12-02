from http import HTTPStatus
from typing import ClassVar

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from tests.conftest import BaseTestUserMixin


@pytest.mark.django_db
class TestUserWithPermissions:
    def test_user_holds_only_the_named_permissions(self, user_with_permissions):
        user = user_with_permissions("store.list_distributor", "store.read_distributor")

        assert user.is_active
        assert not user.is_superuser
        assert user.get_all_permissions() == {"store.list_distributor", "store.read_distributor"}

    def test_each_call_creates_a_new_user(self, user_with_permissions):
        assert user_with_permissions().pk != user_with_permissions().pk

    def test_unknown_permission_name_fails(self, user_with_permissions):
        with pytest.raises(Permission.DoesNotExist, match=r"store\.list_distributorr, store\.nope"):
            user_with_permissions("store.list_distributor", "store.list_distributorr", "store.nope")

    def test_name_without_app_label_fails(self, user_with_permissions):
        with pytest.raises(ValueError, match="list_distributor"):
            user_with_permissions("list_distributor")


@pytest.mark.django_db
class TestClientWithPermissions:
    def test_client_requests_as_a_user_with_the_named_permissions(self, client_with_permissions):
        url = reverse("store.distributor-list")

        assert client_with_permissions("store.list_distributor").get(url).status_code == HTTPStatus.OK
        assert client_with_permissions().get(url).status_code == HTTPStatus.FORBIDDEN


@pytest.mark.django_db
class TestBaseTestUserMixinPermissions:
    def test_user_holds_the_named_permissions(self):
        class Users(BaseTestUserMixin):
            users_to_create: ClassVar[dict] = {
                "reader@domain.invalid": {
                    "name": "Reader",
                    "password": "testpass",
                    "permissions": ["store.list_distributor"],
                },
            }

        user = Users().users["reader@domain.invalid"]

        assert user.get_all_permissions() == {"store.list_distributor"}

    def test_unknown_permission_name_fails(self):
        class Users(BaseTestUserMixin):
            users_to_create: ClassVar[dict] = {
                "reader@domain.invalid": {
                    "name": "Reader",
                    "password": "testpass",
                    "permissions": ["store.list_distributorr"],
                },
            }

        with pytest.raises(Permission.DoesNotExist, match=r"store\.list_distributorr"):
            Users().users  # noqa: B018
