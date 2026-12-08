import re
from http import HTTPStatus

import pytest

from tests.store import serializers as store_serializers
from tests.store import viewsets as store_viewsets
from tests.unit.conftest import schema_errors
from vueda import info


# The store models that the error examples name. The docs build has no store app, so the published
# examples describe the test project, and these tests register the models they reach.
ERROR_EXAMPLE_REGISTRATIONS = (
    (store_serializers.CustomerSerializer, store_viewsets.CustomerViewSet),
    (store_serializers.CustomerOrderSerializer, store_viewsets.CustomerOrderViewSet),
    (store_serializers.ProductSerializer, store_viewsets.ProductViewSet),
)

# Error examples that the replay below cannot reproduce. The checks for the serverStack note and the uri
# still apply to them.
UNREPLAYABLE_ERROR_EXAMPLES = (
    # Needs customer orders in the new, shipped, and packed states, and a request for three of them.
    "ExecuteTransitionBulkRefusedExample",
    # Needs another request to hold an order's row lock while the transition runs.
    "ExecuteTransitionBulkLockedExample",
)


def test_examples_match_their_schema(openapi_document):
    failures = []
    for path, operations in openapi_document["paths"].items():
        if not path.startswith(("/vueda.info/", "/vueda.workflow/")):
            continue
        for method, operation in operations.items():
            if not isinstance(operation, dict):
                continue
            bodies = [("request", operation.get("requestBody", {}))]
            bodies += list(operation.get("responses", {}).items())
            for where, body in bodies:
                content = body.get("content", {}).get("application/json", {})
                for name, example in content.get("examples", {}).items():
                    for error in schema_errors(openapi_document, example["value"], content["schema"]):
                        failures.append(f"{method.upper()} {path} {where} {name} {error}")
    assert not failures, "\n".join(failures[:20])


@pytest.fixture
def error_example_registry():
    """Register the store models that the error examples name, and leave an empty registry behind."""
    info.registration.get_empty_registry()
    for serializer, viewset in ERROR_EXAMPLE_REGISTRATIONS:
        info.register(serializer, viewset)
    yield
    info.registration.get_empty_registry()


@pytest.mark.django_db
@pytest.mark.usefixtures("error_example_registry")
def test_error_examples_match_the_responses(
    openapi_document, api_client, django_user_model, user_with_permissions, settings
):
    """Each error example is the body that its uri answers with when DEBUG is off.

    A 403 example is requested as a user with no permissions. Any other error example is requested as a
    user who may read workflows and customer orders. The workflow endpoints check the workflow read
    permission before they resolve the model. The examples for a missing customer order need read
    permission on customer orders, so that the response is a 404 and not a 403.
    """
    settings.DEBUG = False
    settings.IN_TESTS = False
    no_permissions_user = django_user_model.objects.create_user(
        email="no-permissions@domain.invalid", name="No Permissions", password="password"
    )
    order_workflow_reader = user_with_permissions("vueda_workflow.read_workflow", "store.read_customerorder")
    checked = 0
    failures = []
    for path, operations in openapi_document["paths"].items():
        for method, operation in operations.items():
            if not isinstance(operation, dict):
                continue
            for status, body in operation.get("responses", {}).items():
                if int(status) < HTTPStatus.BAD_REQUEST:
                    continue
                examples = body.get("content", {}).get("application/json", {}).get("examples", {})
                for name, example in examples.items():
                    if (
                        "This response carries `serverStack`, and its value depends on `DEBUG`."
                        not in (example["description"])
                    ):
                        failures.append(f"{method.upper()} {path} {status} {name}: no serverStack note.")
                    uri_line = example["description"].splitlines()[0]
                    uri = uri_line.removeprefix("uri: ").replace("&ZeroWidthSpace;", "")
                    path_pattern = "/routes" + re.sub(r"\\\{[^}]+\\\}", "[^/]+", re.escape(path))
                    if not re.fullmatch(path_pattern, uri):
                        failures.append(f"{method.upper()} {path} {status} {name}: uri {uri} is not this path.")
                        continue
                    if name in UNREPLAYABLE_ERROR_EXAMPLES:
                        continue
                    api_client.force_authenticate(no_permissions_user if status == "403" else order_workflow_reader)
                    request_examples = operation.get("requestBody", {}).get("content", {})
                    request_examples = request_examples.get("application/json", {}).get("examples", {})
                    request_body = next(iter(request_examples.values()), {}).get("value")
                    response = getattr(api_client, method)(uri, request_body, format="json")
                    checked += 1
                    if (response.status_code, response.json()) != (int(status), example["value"]):
                        failures.append(
                            f"{method.upper()} {path} {status} {name} at {uri}: "
                            f"got {response.status_code} {response.json()!r}, example {example['value']!r}"
                        )
    assert checked, "The document has no error examples."
    assert not failures, "\n".join(failures)
