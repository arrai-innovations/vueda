"""
The nested-write parameter (``settings.NESTED_WRITE_PARAM``, ``nw`` by default).

``nw`` names the relations whose body value holds nested objects on a write. It accepts first-level names from
``Meta.expandable_fields``. When the action has a permit list, the list must hold a path that starts with the name.
``retrieve`` and ``list`` reject ``nw`` as an unknown query parameter. The OpenAPI schema describes ``nw`` on each
write operation whose serializer has expandable relations.

``TimesheetWildcardWriteViewSet`` sets no write permit list. ``TimesheetPermittedWildcardWriteViewSet`` permits only
``employee`` and the ``manager`` alias on ``PUT`` and ``PATCH``. ``tests/unit/core/test_wildcard_write_expand.py``
covers how ``nw`` and ``e`` read the body and shape the response.
"""

import datetime
from http import HTTPStatus
from typing import ClassVar

import pytest
from django.conf import settings
from django.urls import reverse
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.settings import spectacular_settings

from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.employee.models import Employee
from tests.timesheet import viewsets as timesheet_viewsets
from tests.timesheet.models import Timesheet


EXPAND_PARAM = settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]
NESTED_WRITE_PARAM = settings.NESTED_WRITE_PARAM


@pytest.mark.django_db
class TestNestedWriteParam(BaseTestUserMixin):
    users_to_create: ClassVar[dict] = {
        "test_user@domain.invalid": {
            "name": "Test User",
            "password": "testpass",
            "groups": [],
            # The tests link employees to timesheets.
            "permissions": ["employee.list_employee"],
        },
    }

    @pytest.fixture
    def authenticated_client(self, api_client):
        api_client.force_authenticate(user=self.users["test_user@domain.invalid"])
        return api_client

    @pytest.fixture
    def original_employee(self):
        return Employee.objects.create(user=self.users["test_user@domain.invalid"], employee_number="original")

    @pytest.fixture
    def other_employee(self):
        return Employee.objects.create(user=self.users["test_user@domain.invalid"], employee_number="other")

    @pytest.fixture
    def timesheet(self, original_employee):
        return Timesheet.objects.create(
            period_start=datetime.date(2024, 2, 1),
            period_end=datetime.date(2024, 2, 15),
            employee=original_employee,
            supervisor=original_employee,
        )

    def patch(self, client, timesheet, query, data, route="timesheet.timesheetwildcardwrite"):
        return client.patch(
            reverse(f"{route}-detail", kwargs={"pk": timesheet.pk}, query=query), data=data, format="json"
        )

    @pytest.mark.parametrize("name", ["*", "~all", "supervisor.user", "supervisor.*", "nope"])
    def test_name_that_is_not_a_first_level_expandable_relation_answers_400(
        self, authenticated_client, timesheet, original_employee, other_employee, name
    ):
        response = self.patch(
            authenticated_client, timesheet, {NESTED_WRITE_PARAM: name}, {"supervisor": other_employee.pk}
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {name}
        message = str(response.data[name][0])
        assert message.startswith("Invalid nested write.")
        assert f"`{NESTED_WRITE_PARAM}`" in message
        assert "supervisor" in message
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    def test_name_outside_the_permit_list_answers_400_listing_the_permitted_names(
        self, authenticated_client, timesheet, original_employee, other_employee
    ):
        response = self.patch(
            authenticated_client,
            timesheet,
            {NESTED_WRITE_PARAM: "supervisor"},
            {"supervisor": {"id": other_employee.pk}},
            route="timesheet.timesheetpermittedwildcardwrite",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {"supervisor"}
        assert str(response.data["supervisor"][0]) == (
            f"Invalid nested write. The `{NESTED_WRITE_PARAM}` parameter accepts these relation names: "
            "employee, manager."
        )
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    def test_empty_permit_list_accepts_no_name(self, authenticated_client, timesheet, other_employee, monkeypatch):
        monkeypatch.setattr(
            timesheet_viewsets.TimesheetWildcardWriteViewSet, "permit_partial_update_expands", [], raising=False
        )
        response = self.patch(
            authenticated_client,
            timesheet,
            {NESTED_WRITE_PARAM: "supervisor"},
            {"supervisor": {"id": other_employee.pk}},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert str(response.data["supervisor"][0]) == (
            f"Invalid nested write. The `{NESTED_WRITE_PARAM}` parameter accepts no relation names here."
        )

    def test_comma_separated_names_each_read_a_nested_object(self, authenticated_client, timesheet, other_employee):
        response = self.patch(
            authenticated_client,
            timesheet,
            {NESTED_WRITE_PARAM: "employee,supervisor"},
            {"employee": {"id": other_employee.pk}, "supervisor": {"id": other_employee.pk}},
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.employee_id == other_employee.pk
        assert timesheet.supervisor_id == other_employee.pk

    @pytest.mark.parametrize(
        ("query", "expanded"),
        [
            ({NESTED_WRITE_PARAM: "supervisor,manager"}, False),
            ({NESTED_WRITE_PARAM: "supervisor,manager", EXPAND_PARAM: "supervisor,manager"}, True),
        ],
    )
    def test_only_e_decides_whether_the_response_expands_a_nw_relation(
        self, authenticated_client, timesheet, other_employee, query, expanded
    ):
        response = self.patch(
            authenticated_client,
            timesheet,
            query,
            {"supervisor": {"id": other_employee.pk}, "manager": {"id": other_employee.pk}},
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        if expanded:
            assert response.data["supervisor"]["id"] == other_employee.pk
            assert response.data["manager"]["id"] == other_employee.pk
        else:
            assert response.data["supervisor"] == other_employee.pk
            # `manager` is an expand of `supervisor` with no plain field, so the response leaves it out.
            assert "manager" not in response.data

    def test_empty_value_names_nothing(self, authenticated_client, timesheet, other_employee):
        response = self.patch(
            authenticated_client, timesheet, {NESTED_WRITE_PARAM: ""}, {"supervisor": other_employee.pk}
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk

    def test_retrieve_rejects_nw(self, authenticated_client, timesheet):
        response = authenticated_client.get(
            reverse("timesheet.timesheetwildcardwrite-detail", kwargs={"pk": timesheet.pk}),
            data={NESTED_WRITE_PARAM: "supervisor"},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {NESTED_WRITE_PARAM}

    def test_list_rejects_nw(self, authenticated_client, timesheet):
        response = authenticated_client.get(
            reverse("timesheet.timesheetwildcardwrite-list"), data={NESTED_WRITE_PARAM: "supervisor"}
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {NESTED_WRITE_PARAM}


def build_operation(monkeypatch, viewset, method, action):
    """The generated operation for one synthetic endpoint, with no other path in the schema."""
    path = "/routes/tests/timesheet/timesheets/{id}/"
    callback = viewset.as_view({method.lower(): action})
    endpoint = (path, path.lstrip("/"), method, callback)
    monkeypatch.setattr(spectacular_settings, "PREPROCESSING_HOOKS", [lambda endpoints: [endpoint]])

    schema = SchemaGenerator().get_schema(request=None, public=True)
    return schema["paths"][path][method.lower()]


@pytest.mark.django_db
class TestNestedWriteParamSchema:
    @pytest.mark.parametrize(("method", "action"), [("PUT", "update"), ("PATCH", "partial_update")])
    def test_write_operation_documents_each_expandable_relation(self, monkeypatch, method, action):
        operation = build_operation(monkeypatch, timesheet_viewsets.TimesheetWildcardWriteViewSet, method, action)

        parameter = next(p for p in operation["parameters"] if p["name"] == NESTED_WRITE_PARAM)

        assert parameter["in"] == "query"
        assert parameter["style"] == "form"
        assert parameter["explode"] is False
        assert "required" not in parameter
        assert parameter["schema"]["type"] == "array"
        assert set(parameter["schema"]["items"]["enum"]) == {"employee", "supervisor", "manager", "timesheet_entries"}
        assert "NESTED_WRITE_PARAM" in parameter["description"]

    def test_permit_list_narrows_the_documented_names(self, monkeypatch):
        operation = build_operation(
            monkeypatch, timesheet_viewsets.TimesheetPermittedWildcardWriteViewSet, "PATCH", "partial_update"
        )

        parameter = next(p for p in operation["parameters"] if p["name"] == NESTED_WRITE_PARAM)

        assert sorted(parameter["schema"]["items"]["enum"]) == ["employee", "manager"]

    def test_read_operation_documents_no_nw(self, monkeypatch):
        operation = build_operation(monkeypatch, timesheet_viewsets.TimesheetWildcardWriteViewSet, "GET", "retrieve")

        assert NESTED_WRITE_PARAM not in {p["name"] for p in operation["parameters"]}
