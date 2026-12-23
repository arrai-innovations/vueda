import re
from http import HTTPStatus

import pytest

import doc_settings
from tests.conftest import TEST_PASSWORD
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


def test_list_examples_carry_the_envelope_that_their_items_get(openapi_document):
    """Each paginated list example counts its own items, as the response to a request without query parameters.

    Every example's ``perPage`` is the page size that the docs build's settings give a request without the page
    size parameter. ``test_example_response_is_the_body_of_a_list_request`` checks the whole body against a real
    response.
    """
    failures = []
    page_sizes = set()
    expected_page_size = min(doc_settings.REST_FRAMEWORK["PAGE_SIZE"], doc_settings.MAX_PAGE_SIZE)
    checked = 0
    for path, operations in openapi_document["paths"].items():
        for method, operation in operations.items():
            if not isinstance(operation, dict):
                continue
            for status, body in operation.get("responses", {}).items():
                examples = body.get("content", {}).get("application/json", {}).get("examples", {})
                for name, example in examples.items():
                    value = example["value"]
                    if not (isinstance(value, dict) and "totalRecords" in value):
                        continue
                    checked += 1
                    page_sizes.add(value["perPage"])
                    envelope = {key: item for key, item in value.items() if key not in ("results", "perPage")}
                    expected = {"columnTotals": {}, "totalPages": 1, "totalRecords": len(value["results"])}
                    if envelope != expected:
                        failures.append(f"{method.upper()} {path} {status} {name}: {envelope} is not {expected}")
    assert checked, "The document has no paginated list examples."
    assert not failures, "\n".join(failures)
    assert page_sizes == {expected_page_size}, f"The list examples' perPage values are {sorted(page_sizes)}."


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
def test_error_examples_match_the_responses(openapi_document, api_client, django_user_model, settings):
    """Each error example is the body that its uri answers with when DEBUG is off.

    A 403 example is requested as a user with no permissions. Any other error example is requested as a
    superuser. An endpoint that names its model in the URL answers an unknown model, an unknown field,
    and a missing object with a 404 only to a user who holds the permission that it checks on that model.
    Every other user gets a 403.
    """
    settings.DEBUG = False
    settings.IN_TESTS = False
    no_permissions_user = django_user_model.objects.create_user(
        email="no-permissions@domain.invalid", name="No Permissions", password=TEST_PASSWORD
    )
    superuser = django_user_model.objects.create_superuser(
        email="superuser@domain.invalid", name="Superuser", password=TEST_PASSWORD
    )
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
                    api_client.force_authenticate(no_permissions_user if status == "403" else superuser)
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
