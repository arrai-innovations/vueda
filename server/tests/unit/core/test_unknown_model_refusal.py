"""
An endpoint that names its model by ``app_label`` and ``model`` answers an unknown model the way it answers an
existing model that the requester may not use.

Each test compares the status and the body of the two responses. ``production_error_bodies`` turns off the
traceback in ``serverStack``, so the bodies are the ones that a deployment sends.
"""

from http import HTTPStatus

import pytest
from django.urls import include
from django.urls import path

from tests.conftest import TEST_PASSWORD
from tests.conftest import response_body
from tests.root_urls import urlpatterns as root_urlpatterns
from tests.unit.info.test_model_info import register_all_models
from vueda import info


urlpatterns = [*root_urlpatterns, path("routes/", include("vueda.history.urls"))]

INFO = "/routes/vueda.info"
WORKFLOW = "/routes/vueda.workflow/workflows"
HISTORY = "/routes/vueda.history/workflow-state-history"

UNKNOWN = "store/notarealmodel"
# A registered model with a workflow, and an installed model that VUEDA does not register.
REFUSED_MODELS = ("store/customerorder", "auth/permission")

TRANSITION_BODY = {"transition_code": "pack_order"}
BULK_TRANSITION_BODY = {"transition_code": "pack_order", "object_ids": [1]}

# (method, path after the model, body)
WORKFLOW_ENDPOINTS = (
    ("GET", "permitted_transitions/", None),
    ("GET", "object-state/1/", None),
    ("GET", "object-transitions/1/", None),
    ("PATCH", "execute-transition/1/", TRANSITION_BODY),
    ("PATCH", "execute-transition/", BULK_TRANSITION_BODY),
)

REQUESTERS = ("anonymous", "no_permissions", "workflow_reader")


@pytest.fixture(autouse=True)
def routes(settings):
    settings.ROOT_URLCONF = __name__
    register_all_models()
    yield
    info.registration.get_empty_registry()


@pytest.fixture
def requester(request, user_with_permissions):
    """Return the user that the parameter names. ``None`` is a requester with no credentials."""
    name = request.param
    if name == "anonymous":
        return None
    if name == "no_permissions":
        return user_with_permissions()
    return user_with_permissions("vueda_workflow.read_workflow")


def send(client, user, method, url, body=None):
    client.force_authenticate(user=user)
    if method == "GET":
        return client.get(url, format="json")
    return client.patch(url, body, format="json")


def assert_same_answer(unknown, refused):
    assert unknown.status_code == refused.status_code, response_body(unknown)
    assert unknown.status_code in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}, response_body(unknown)
    assert unknown.json() == refused.json()


@pytest.mark.django_db(databases=("default", "db_logging"))
@pytest.mark.usefixtures("production_error_bodies")
class TestUnknownModelAnswersLikeARefusedOne:
    @pytest.mark.parametrize("requester", REQUESTERS, indirect=True)
    @pytest.mark.parametrize("refused_model", REFUSED_MODELS)
    @pytest.mark.parametrize(("method", "suffix", "body"), WORKFLOW_ENDPOINTS)
    def test_workflow_endpoint(self, api_client, requester, refused_model, method, suffix, body):
        unknown = send(api_client, requester, method, f"{WORKFLOW}/{UNKNOWN}/{suffix}", body)
        refused = send(api_client, requester, method, f"{WORKFLOW}/{refused_model}/{suffix}", body)

        assert_same_answer(unknown, refused)

    @pytest.mark.parametrize("requester", REQUESTERS, indirect=True)
    @pytest.mark.parametrize("model_without_workflow", ("store/product", "auth/permission"))
    def test_workflow_detail(self, api_client, requester, model_without_workflow):
        # The detail route checks no permission on the named model. A read_workflow holder gets the
        # 404 of a model without a workflow, and the body must not say whether the model exists.
        unknown = send(api_client, requester, "GET", f"{WORKFLOW}/{UNKNOWN}/")
        without_workflow = send(api_client, requester, "GET", f"{WORKFLOW}/{model_without_workflow}/")

        assert unknown.status_code == without_workflow.status_code, response_body(unknown)
        assert unknown.json() == without_workflow.json()

    @pytest.mark.parametrize("requester", REQUESTERS, indirect=True)
    @pytest.mark.parametrize("refused_model", REFUSED_MODELS)
    def test_workflow_state_history(self, api_client, requester, refused_model):
        unknown = send(api_client, requester, "GET", f"{HISTORY}/{UNKNOWN}/1/")
        refused = send(api_client, requester, "GET", f"{HISTORY}/{refused_model}/1/")

        assert_same_answer(unknown, refused)

    @pytest.mark.parametrize("requester", REQUESTERS, indirect=True)
    @pytest.mark.parametrize("refused_model", ("store/product", "auth/permission"))
    def test_model_info(self, api_client, requester, refused_model):
        unknown = send(api_client, requester, "GET", f"{INFO}/model_info/{UNKNOWN}/")
        refused = send(api_client, requester, "GET", f"{INFO}/model_info/{refused_model}/")

        assert_same_answer(unknown, refused)

    @pytest.mark.parametrize("requester", REQUESTERS, indirect=True)
    @pytest.mark.parametrize("endpoint", ("model_info_choices", "model_info_filter_choices"))
    @pytest.mark.parametrize("unknown_path", (f"{UNKNOWN}/tangible_type", "store/product/zzbogus"))
    def test_choices(self, api_client, requester, endpoint, unknown_path):
        unknown = send(api_client, requester, "GET", f"{INFO}/{endpoint}/{unknown_path}/")
        refused = send(api_client, requester, "GET", f"{INFO}/{endpoint}/store/product/tangible_type/")

        assert_same_answer(unknown, refused)


@pytest.mark.django_db(databases=("default", "db_logging"))
class TestAPermissionHolderGets404:
    @pytest.mark.parametrize(
        ("endpoint", "detail"),
        (
            (
                "model_info_choices",
                "Invalid field 'zzbogus'. Valid fields with choices are distributor, special_care, tangible_type.",
            ),
            (
                "model_info_filter_choices",
                "Invalid filter 'zzbogus'. Valid filters are condition, disabled, distributor, id, last_ordered, "
                "lookup, name, name_icontains, quantity, special_care, tangible_type.",
            ),
        ),
    )
    def test_a_reader_gets_the_valid_names_for_an_unknown_name(
        self, api_client, user_with_permissions, endpoint, detail
    ):
        response = send(
            api_client, user_with_permissions("store.read_product"), "GET", f"{INFO}/{endpoint}/store/product/zzbogus/"
        )

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
        assert response.data["detail"] == detail

    @pytest.fixture
    def superuser(self, django_user_model):
        return django_user_model.objects.create_superuser(
            email="superuser@domain.invalid", name="Superuser", password=TEST_PASSWORD
        )

    def test_a_superuser_gets_404_from_model_info(self, api_client, superuser):
        response = send(api_client, superuser, "GET", f"{INFO}/model_info/{UNKNOWN}/")

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)

    @pytest.mark.parametrize(("method", "suffix", "body"), WORKFLOW_ENDPOINTS)
    def test_a_superuser_gets_404_from_a_workflow_endpoint(self, api_client, superuser, method, suffix, body):
        response = send(api_client, superuser, method, f"{WORKFLOW}/{UNKNOWN}/{suffix}", body)

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)

    def test_a_superuser_gets_404_from_workflow_state_history(self, api_client, superuser):
        response = send(api_client, superuser, "GET", f"{HISTORY}/{UNKNOWN}/1/")

        assert response.status_code == HTTPStatus.NOT_FOUND, response_body(response)
