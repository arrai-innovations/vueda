"""
A write reads ``e`` for the response and ``nw`` for the body.

On a write, ``e`` shapes only the response. It accepts wildcards and dotted names as a read does, and it swaps no
relation for its nested serializer. ``nw`` names the relations whose body value holds nested objects. A relation that
``nw`` does not name reads a primary key, and a nested object for it answers ``400``.

``TimesheetWildcardWriteViewSet`` sets no write permit list. ``TimesheetPermittedWildcardWriteViewSet`` permits
only ``employee`` and the ``manager`` alias on ``PUT`` and ``PATCH``. One test writes through
``TimesheetLockedExpandsViewSet`` from #678, whose serializer locks ``employee`` on a ``PUT`` and a ``PATCH``. A
nested object that holds only a primary key links the existing row without saving it.
"""

import datetime
from http import HTTPStatus
from typing import ClassVar

import pytest
from django.conf import settings
from django.urls import reverse
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.employee.models import Employee
from tests.timesheet.models import Timesheet
from tests.timesheet.serializers import TimesheetWildcardWriteSerializer
from tests.timesheet.viewsets import TimesheetWildcardWriteViewSet


EXPAND_PARAM = settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]
NESTED_WRITE_PARAM = settings.NESTED_WRITE_PARAM


def assert_names_nested_write_param(errors):
    """Assert that ``errors`` holds one message, and that the message names the nested-write parameter."""
    assert len(errors) == 1
    assert f"`{NESTED_WRITE_PARAM}`" in str(errors[0])


@pytest.mark.django_db
class TestWildcardWriteExpand(BaseTestUserMixin):
    users_to_create: ClassVar[dict] = {
        "test_user@domain.invalid": {
            "name": "Test User",
            "password": "testpass",
            "groups": [],
            # The tests link employees to timesheets, and expand them and their users.
            "permissions": ["employee.list_employee", "employee.list_user"],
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

    @pytest.mark.parametrize("wildcard", ["*", "~all"])
    def test_wildcard_expands_the_response_and_reads_relations_as_primary_keys(
        self, authenticated_client, timesheet, original_employee, other_employee, wildcard
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-detail", kwargs={"pk": timesheet.pk}, query={EXPAND_PARAM: wildcard}
            ),
            data={"supervisor": other_employee.pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk
        assert response.data["supervisor"]["id"] == other_employee.pk
        assert response.data["manager"]["id"] == other_employee.pk
        assert response.data["employee"]["id"] == original_employee.pk

    def test_named_expand_shapes_the_response_and_reads_its_relation_as_a_primary_key(
        self, authenticated_client, timesheet, other_employee
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-detail",
                kwargs={"pk": timesheet.pk},
                query={EXPAND_PARAM: "supervisor"},
            ),
            data={"supervisor": other_employee.pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk
        assert response.data["supervisor"]["id"] == other_employee.pk

    @pytest.mark.parametrize("expand", ["*", "supervisor", "supervisor.user"])
    def test_nested_object_without_nw_answers_400_naming_nw(
        self, authenticated_client, timesheet, original_employee, other_employee, expand
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-detail", kwargs={"pk": timesheet.pk}, query={EXPAND_PARAM: expand}
            ),
            data={"supervisor": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert_names_nested_write_param(response.data["supervisor"])
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    def test_rows_for_a_read_only_relation_without_nw_answer_400_naming_nw(self, authenticated_client, timesheet):
        # `timesheet_entries` is read-only without its own swap. A body that sends its rows without `nw` would
        # otherwise lose them without an error.
        response = authenticated_client.patch(
            reverse("timesheet.timesheetwildcardwrite-detail", kwargs={"pk": timesheet.pk}, query={EXPAND_PARAM: "*"}),
            data={"period_end": "2024-02-20", "timesheet_entries": [{"date": "2024-02-02", "hours": "7.50"}]},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert_names_nested_write_param(response.data["timesheet_entries"])
        timesheet.refresh_from_db()
        assert timesheet.period_end == datetime.date(2024, 2, 15)
        assert not timesheet.timesheet_entries.exists()

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_wildcard_with_a_permit_list_expands_only_the_permitted_names_in_the_response(
        self, authenticated_client, timesheet, other_employee, method
    ):
        response = getattr(authenticated_client, method)(
            reverse(
                "timesheet.timesheetpermittedwildcardwrite-detail",
                kwargs={"pk": timesheet.pk},
                query={EXPAND_PARAM: "*"},
            ),
            data={
                "period_start": "2024-02-01",
                "period_end": "2024-02-15",
                "employee": other_employee.pk,
                "supervisor": other_employee.pk,
            },
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.employee_id == other_employee.pk
        assert timesheet.supervisor_id == other_employee.pk
        assert response.data["employee"]["id"] == other_employee.pk
        assert response.data["manager"]["id"] == other_employee.pk
        assert response.data["supervisor"] == other_employee.pk

    def test_expand_only_name_without_nw_answers_400_naming_nw(
        self, authenticated_client, timesheet, original_employee, other_employee
    ):
        # `manager` is an alias of `supervisor` and has no plain field. Without `nw`, an object for it fails.
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetpermittedwildcardwrite-detail",
                kwargs={"pk": timesheet.pk},
                query={EXPAND_PARAM: "*"},
            ),
            data={"manager": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert_names_nested_write_param(response.data["manager"])
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    def test_permitted_expand_only_name_in_nw_writes_through_its_source(
        self, authenticated_client, timesheet, other_employee
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetpermittedwildcardwrite-detail",
                kwargs={"pk": timesheet.pk},
                query={NESTED_WRITE_PARAM: "manager"},
            ),
            data={"manager": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk

    def test_wildcard_create_requires_no_relation_beyond_the_plain_fields(
        self, authenticated_client, original_employee
    ):
        # A wildcard that swapped every expand would require `supervisor`, its alias `manager`, and
        # `timesheet_entries` as nested data, although the body sends none of them.
        response = authenticated_client.post(
            reverse("timesheet.timesheetwildcardwrite-list", query={EXPAND_PARAM: "*"}),
            data={"period_start": "2024-03-01", "period_end": "2024-03-15", "employee": original_employee.pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.CREATED, response_body(response)
        created = Timesheet.objects.get(pk=response.data["id"])
        assert created.employee_id == original_employee.pk
        assert created.supervisor_id is None
        assert response.data["employee"]["id"] == original_employee.pk

    @pytest.mark.parametrize("expand", [None, "*", "employee"])
    def test_nw_reads_a_nested_object_whatever_e_names(self, authenticated_client, timesheet, other_employee, expand):
        query = {NESTED_WRITE_PARAM: "supervisor"}
        if expand:
            query[EXPAND_PARAM] = expand
        response = authenticated_client.patch(
            reverse("timesheet.timesheetwildcardwrite-detail", kwargs={"pk": timesheet.pk}, query=query),
            data={"supervisor": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk

    def test_nw_name_is_required_on_a_create(self, authenticated_client, original_employee):
        response = authenticated_client.post(
            reverse(
                "timesheet.timesheetwildcardwrite-list", query={EXPAND_PARAM: "*", NESTED_WRITE_PARAM: "supervisor"}
            ),
            data={"period_start": "2024-03-01", "period_end": "2024-03-15", "employee": original_employee.pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {"supervisor"}

    def test_wildcard_with_an_undeclared_name_rejects_that_name_and_saves_nothing(
        self, authenticated_client, timesheet, original_employee, other_employee
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-detail", kwargs={"pk": timesheet.pk}, query={EXPAND_PARAM: "*,nope"}
            ),
            data={"supervisor": other_employee.pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {"nope"}
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    @pytest.mark.parametrize("expand", ["supervisor.*", "supervisor.user"])
    def test_dotted_expand_expands_the_response_of_a_nested_write(
        self, authenticated_client, timesheet, other_employee, expand
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-detail",
                kwargs={"pk": timesheet.pk},
                query={EXPAND_PARAM: expand, NESTED_WRITE_PARAM: "supervisor"},
            ),
            data={"supervisor": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk
        assert response.data["supervisor"]["user"]["id"] == other_employee.user_id

    @pytest.mark.parametrize("permitted", ["supervisor", "supervisor.*", "supervisor.user"])
    def test_permit_list_path_permits_the_nw_name_of_its_first_level(
        self, authenticated_client, timesheet, other_employee, monkeypatch, permitted
    ):
        monkeypatch.setattr(TimesheetWildcardWriteViewSet, "permit_partial_update_expands", [permitted], raising=False)
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-detail",
                kwargs={"pk": timesheet.pk},
                query={NESTED_WRITE_PARAM: "supervisor"},
            ),
            data={"supervisor": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk

    @pytest.mark.parametrize("expand", ["*.*", "supervisor.nope"])
    def test_invalid_nested_name_is_rejected_and_saves_nothing(
        self, authenticated_client, timesheet, original_employee, other_employee, expand
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-detail",
                kwargs={"pk": timesheet.pk},
                query={EXPAND_PARAM: expand, NESTED_WRITE_PARAM: "supervisor"},
            ),
            data={"supervisor": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {expand}
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    @pytest.mark.parametrize(
        "query, supervisor",
        [
            ({EXPAND_PARAM: "*"}, "pk"),
            ({EXPAND_PARAM: "supervisor.user", NESTED_WRITE_PARAM: "supervisor"}, "object"),
        ],
    )
    def test_action_that_runs_no_viewset_check_accepts_valid_names(
        self, authenticated_client, timesheet, other_employee, query, supervisor
    ):
        body = other_employee.pk if supervisor == "pk" else {"id": other_employee.pk}
        response = authenticated_client.patch(
            reverse("timesheet.timesheetwildcardwrite-save-through-action", kwargs={"pk": timesheet.pk}, query=query),
            data={"supervisor": body},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk

    def build_serializer_with_expand_argument(self, timesheet, query_string, data):
        """Build the view's serializer for a `PATCH` whose request sends `query_string`, with `expand=supervisor`."""
        request = Request(APIRequestFactory().patch("/", {}, format="json", QUERY_STRING=query_string))
        request.user = self.users["test_user@domain.invalid"]
        view = TimesheetWildcardWriteViewSet(
            request=request, action="partial_update", format_kwarg=None, kwargs={"pk": timesheet.pk}
        )
        return TimesheetWildcardWriteSerializer(
            timesheet,
            data=data,
            partial=True,
            **{EXPAND_PARAM: ["supervisor"]},
            context={"request": request, "view": view},
        )

    def test_expand_argument_replaces_the_request_e_in_the_e_check(self, timesheet, other_employee):
        # The request's `e=nope` would fail the `e` check. The `expand` argument replaces it, so the check
        # sees only `supervisor`, and `supervisor` reads a nested object.
        serializer = self.build_serializer_with_expand_argument(
            timesheet, f"{EXPAND_PARAM}=nope", {"supervisor": {"id": other_employee.pk}}
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == other_employee.pk

    def test_request_nw_swaps_beside_the_expand_argument(self, timesheet, other_employee):
        # The `expand` argument swaps `supervisor`, and the request's `nw=employee` swaps `employee`.
        serializer = self.build_serializer_with_expand_argument(
            timesheet,
            f"{NESTED_WRITE_PARAM}=employee",
            {"employee": {"id": other_employee.pk}, "supervisor": {"id": other_employee.pk}},
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        timesheet.refresh_from_db()
        assert timesheet.employee_id == other_employee.pk
        assert timesheet.supervisor_id == other_employee.pk

    @pytest.mark.parametrize("expand", ["nope", "supervisor.nope", "*.*"])
    def test_action_that_runs_no_viewset_check_rejects_invalid_names_like_a_read(
        self, authenticated_client, timesheet, original_employee, other_employee, expand
    ):
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetwildcardwrite-save-through-action",
                kwargs={"pk": timesheet.pk},
                query={EXPAND_PARAM: expand},
            ),
            # The `e` check runs before the body is read, so the response names the invalid expand, not the
            # nested object that `supervisor` may not accept.
            data={"supervisor": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert set(response.data) - {"serverStack"} == {expand}
        assert str(response.data[expand][0]).startswith("Invalid expands. Permitted expands are ")
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    @pytest.mark.parametrize(
        "query, supervisor, status",
        [
            # Each row reads the request's `nw`, so `supervisor` takes a nested object in every row.
            ({NESTED_WRITE_PARAM: "supervisor"}, "object", HTTPStatus.NO_CONTENT),
            # A wildcard in `e` reads no relation as a nested object in a bulk write either.
            ({EXPAND_PARAM: "*"}, "object", HTTPStatus.BAD_REQUEST),
            ({EXPAND_PARAM: "*"}, "pk", HTTPStatus.NO_CONTENT),
        ],
    )
    def test_bulk_write_reads_nw_in_every_row(
        self, authenticated_client, original_employee, other_employee, query, supervisor, status
    ):
        value = other_employee.pk if supervisor == "pk" else {"id": other_employee.pk}
        row = {"period_start": "2024-03-01", "period_end": "2024-03-15", "employee": original_employee.pk}
        response = authenticated_client.post(
            reverse("timesheet.timesheetwildcardwrite-validate-many-through-action", query=query),
            data=[{**row, "supervisor": value}, {**row, "supervisor": value}],
            format="json",
        )

        assert response.status_code == status, response_body(response)

    @pytest.mark.parametrize("param", [EXPAND_PARAM, NESTED_WRITE_PARAM])
    def test_bulk_write_rejects_an_invalid_name(self, authenticated_client, original_employee, param):
        row = {"period_start": "2024-03-01", "period_end": "2024-03-15", "employee": original_employee.pk}
        response = authenticated_client.post(
            reverse("timesheet.timesheetwildcardwrite-validate-many-through-action", query={param: "nope"}),
            data=[row],
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert "nope" in str(response.data)

    def test_bulk_write_reports_an_unknown_key_in_a_row(self, authenticated_client, original_employee):
        # Each row's extra-field check reads that row. It used to read the whole list and fail with a 500.
        row = {"period_start": "2024-03-01", "period_end": "2024-03-15", "employee": original_employee.pk}
        response = authenticated_client.post(
            reverse("timesheet.timesheetwildcardwrite-validate-many-through-action"),
            data=[row, {**row, "bogus": 1}],
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert "bogus" in str(response.data), response_body(response)
        assert "Invalid field." in str(response.data), response_body(response)

    def test_bulk_write_saves_rows_that_send_primary_keys(
        self, authenticated_client, original_employee, other_employee
    ):
        row = {"period_start": "2024-03-01", "period_end": "2024-03-15", "employee": original_employee.pk}
        response = authenticated_client.post(
            reverse("timesheet.timesheetwildcardwrite-create-many-through-action", query={EXPAND_PARAM: "*"}),
            data=[{**row, "supervisor": other_employee.pk}, {**row, "supervisor": original_employee.pk}],
            format="json",
        )

        assert response.status_code == HTTPStatus.CREATED, response_body(response)
        assert sorted(Timesheet.objects.values_list("supervisor_id", flat=True)) == sorted(
            [other_employee.pk, original_employee.pk]
        )

    def test_wildcard_with_a_body_that_is_not_an_object_answers_400(self, authenticated_client, timesheet):
        response = authenticated_client.patch(
            reverse("timesheet.timesheetwildcardwrite-detail", kwargs={"pk": timesheet.pk}, query={EXPAND_PARAM: "*"}),
            data=[{"id": timesheet.pk}],
            format="json",
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)

    def test_locked_nw_name_leaves_its_relation_unchanged_beside_a_wildcard_expand(
        self, authenticated_client, timesheet, original_employee, other_employee
    ):
        # `nw=employee` swaps `employee` for a nested serializer, and the lock from #678 makes it read-only,
        # because `TimesheetLockedExpandsSerializer` lists `employee` in `exclude_partial_update_fields`. The write
        # ignores the object, and `e=*` still expands `employee` and the other relations in the response.
        response = authenticated_client.patch(
            reverse(
                "timesheet.timesheetlockedexpands-detail",
                kwargs={"pk": timesheet.pk},
                query={EXPAND_PARAM: "*", NESTED_WRITE_PARAM: "employee"},
            ),
            data={"employee": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.employee_id == original_employee.pk
        assert response.data["employee"]["id"] == original_employee.pk
        assert response.data["manager"]["id"] == original_employee.pk
