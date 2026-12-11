"""
Each per-action setting applies only to its own action, so ``partial_update`` has its own settings (#685).

``TimesheetSplitWriteLocksSerializer`` locks ``employee`` on an ``update`` (``PUT``) and ``supervisor`` on a
``partial_update`` (``PATCH``). Each request links a different employee by primary key, so the test shows
whether the write set the relation.

The ``vueda_core.W002`` system check warns about an ``update`` setting without its ``partial_update`` setting.
"""

import datetime
from http import HTTPStatus
from typing import ClassVar

import pytest
from django.conf import settings
from django.urls import reverse

from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.employee.models import Employee
from tests.timesheet.models import Timesheet
from tests.timesheet.serializers import TimesheetSerializer
from vueda.core.checks import check_partial_update_settings
from vueda.core.serializers import ExcludeFieldsSerializerMixin
from vueda.core.serializers import VuedaSerializer
from vueda.core.utils import EXCLUDE_FIELDS_SETTING
from vueda.core.utils import PERMIT_EXPANDS_SETTING
from vueda.core.utils import SERIALIZER_CLASS_SETTING
from vueda.core.utils import action_setting_name
from vueda.core.viewsets import PerActionSerializerMixin
from vueda.core.viewsets import VuedaReadOnlyViewSet
from vueda.core.viewsets import VuedaViewSet


EXPAND_PARAM = settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]


@pytest.mark.django_db
class TestSplitWriteLocks(BaseTestUserMixin):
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

    @staticmethod
    def detail_url(timesheet, query=None):
        return reverse("timesheet.timesheetsplitwritelocks-detail", kwargs={"pk": timesheet.pk}, query=query)

    def test_put_does_not_set_a_field_that_exclude_update_fields_lists(
        self, authenticated_client, timesheet, original_employee, other_employee
    ):
        response = authenticated_client.put(
            self.detail_url(timesheet),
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
        assert timesheet.employee_id == original_employee.pk
        assert timesheet.supervisor_id == other_employee.pk

    def test_patch_does_not_set_a_field_that_exclude_partial_update_fields_lists(
        self, authenticated_client, timesheet, original_employee, other_employee
    ):
        response = authenticated_client.patch(
            self.detail_url(timesheet),
            data={"supervisor": other_employee.pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk

    def test_patch_sets_a_field_that_only_exclude_update_fields_lists(
        self, authenticated_client, timesheet, other_employee
    ):
        response = authenticated_client.patch(
            self.detail_url(timesheet),
            data={"employee": other_employee.pk},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.employee_id == other_employee.pk

    def test_patch_expand_does_not_set_a_field_that_exclude_partial_update_fields_lists(
        self, authenticated_client, timesheet, original_employee, other_employee
    ):
        response = authenticated_client.patch(
            self.detail_url(timesheet, query={EXPAND_PARAM: "supervisor"}),
            data={"supervisor": {"id": other_employee.pk}},
            format="json",
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        timesheet.refresh_from_db()
        assert timesheet.supervisor_id == original_employee.pk


def _warnings_for(owner_class):
    return [message for message in check_partial_update_settings(app_configs=None) if message.obj is owner_class]


def _serializer_with(**meta_attributes):
    meta = type("Meta", (VuedaSerializer.Meta,), {"model": Timesheet, "fields": ["id"], **meta_attributes})
    return type("CheckedSerializer", (ExcludeFieldsSerializerMixin, VuedaSerializer), {"Meta": meta})


def _viewset_with(**attributes):
    return type(
        "CheckedViewSet",
        (PerActionSerializerMixin, VuedaViewSet),
        {"queryset": Timesheet.objects.all(), "serializer_class": TimesheetSerializer, **attributes},
    )


class TestPartialUpdateSettingsCheck:
    @pytest.mark.parametrize(
        ("template", "make_owner", "value"),
        [
            (EXCLUDE_FIELDS_SETTING, _serializer_with, ["id"]),
            (PERMIT_EXPANDS_SETTING, _viewset_with, ["employee"]),
            (SERIALIZER_CLASS_SETTING, _viewset_with, TimesheetSerializer),
        ],
    )
    def test_update_setting_without_partial_update_setting_warns(self, template, make_owner, value):
        update_name = action_setting_name(template, "update")
        partial_update_name = action_setting_name(template, "partial_update")
        owner = make_owner(**{update_name: value})

        warnings = _warnings_for(owner)

        assert [warning.id for warning in warnings] == ["vueda_core.W002"]
        assert update_name in warnings[0].msg
        assert partial_update_name in warnings[0].msg
        assert f"{partial_update_name} to the value of" in warnings[0].hint

    @pytest.mark.parametrize(
        ("template", "make_owner", "value", "partial_update_value"),
        [
            (EXCLUDE_FIELDS_SETTING, _serializer_with, ["id"], ["id"]),
            (EXCLUDE_FIELDS_SETTING, _serializer_with, ["id"], []),
            (PERMIT_EXPANDS_SETTING, _viewset_with, ["employee"], ["employee"]),
            (PERMIT_EXPANDS_SETTING, _viewset_with, ["employee"], []),
            (SERIALIZER_CLASS_SETTING, _viewset_with, TimesheetSerializer, TimesheetSerializer),
        ],
    )
    def test_both_settings_pass(self, template, make_owner, value, partial_update_value):
        owner = make_owner(
            **{
                action_setting_name(template, "update"): value,
                action_setting_name(template, "partial_update"): partial_update_value,
            }
        )

        assert _warnings_for(owner) == []

    def test_serializer_without_a_model_passes(self):
        meta = type("Meta", (), {"exclude_update_fields": ["id"]})
        serializer_class = type("AbstractSerializer", (ExcludeFieldsSerializerMixin, VuedaSerializer), {"Meta": meta})

        assert _warnings_for(serializer_class) == []

    def test_viewset_without_partial_update_passes(self):
        viewset_class = type(
            "ReadOnlyCheckedViewSet",
            (VuedaReadOnlyViewSet,),
            {"queryset": Timesheet.objects.all(), "permit_update_expands": ["employee"]},
        )

        assert _warnings_for(viewset_class) == []
