import importlib
from http import HTTPStatus

import pytest
from rest_framework.permissions import AllowAny

from tests.conftest import BaseTestUserMixin
from vueda.info import urls as info_urls


SCHEMA_URL = "/vueda.info/schema/"

pytest.importorskip("drf_spectacular")


@pytest.fixture
def info_urlconf(settings):
    """
    Return a function that rebuilds ``vueda.info.urls`` under a ``DEBUG`` value and serves it as the
    root urlconf. The module reads ``DEBUG`` when it loads, so ``override_settings`` alone does not add
    or remove the debug routes.
    """

    def build(*, debug):
        settings.DEBUG = debug
        importlib.reload(info_urls)
        settings.ROOT_URLCONF = info_urls

    original_debug = settings.DEBUG
    yield build
    settings.DEBUG = original_debug
    importlib.reload(info_urls)


@pytest.mark.django_db
class TestSchemaRoute(BaseTestUserMixin):
    users_to_create = {
        "schema_reader@domain.invalid": {
            "name": "Schema Reader",
            "password": "testpass",
            "permissions": ["auth.list_permission"],
        },
        "no_permission@domain.invalid": {
            "name": "No Permission",
            "password": "testpass",
        },
    }

    def test_a_user_with_list_permission_gets_the_schema(self, info_urlconf, api_client):
        info_urlconf(debug=True)
        api_client.force_login(self.users["schema_reader@domain.invalid"])

        response = api_client.get(SCHEMA_URL, {"format": "json"})

        assert response.status_code == HTTPStatus.OK
        assert "openapi" in response.json()

    def test_a_signed_in_user_without_list_permission_is_refused(self, info_urlconf, api_client):
        info_urlconf(debug=True)
        api_client.force_login(self.users["no_permission@domain.invalid"])

        response = api_client.get(SCHEMA_URL)

        assert response.status_code == HTTPStatus.FORBIDDEN

    def test_a_requester_with_no_credentials_is_refused(self, info_urlconf, api_client):
        info_urlconf(debug=True)

        response = api_client.get(SCHEMA_URL)

        assert response.status_code == HTTPStatus.FORBIDDEN

    def test_a_public_schema_view_setting_leaves_the_route_restricted(self, info_urlconf, api_client, monkeypatch):
        # drf-spectacular copies SERVE_PERMISSIONS onto the view class when it is imported, so the test
        # patches the class attribute that a project's AllowAny setting would produce.
        from drf_spectacular.views import SpectacularAPIView

        monkeypatch.setattr(SpectacularAPIView, "permission_classes", [AllowAny])
        info_urlconf(debug=True)

        response = api_client.get(SCHEMA_URL)

        assert response.status_code == HTTPStatus.FORBIDDEN

    def test_the_route_does_not_exist_without_debug(self, info_urlconf, api_client):
        info_urlconf(debug=False)
        api_client.force_login(self.users["schema_reader@domain.invalid"])

        response = api_client.get(SCHEMA_URL)

        assert response.status_code == HTTPStatus.NOT_FOUND
