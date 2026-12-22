"""
Model info reports the write actions that lock a field or an expand, in ``read_only_actions``.

``tests/fixtures/write-locks-model-info.json`` holds the model info for ``TimesheetLockedExpandsSerializer``,
trimmed to the keys that the client's default forms read. The client form tests import that file, so
``test_model_info_matches_fixture`` keeps it matched to the server's real response.

``exclude_update_fields`` and ``exclude_partial_update_fields`` lock ``employee``. ``exclude_create_fields`` locks
``supervisor`` and ``timesheet_entries``. ``manager`` expands ``supervisor`` under another name, so it shares the
create lock. ``approved_by`` and ``reviewers`` are ``editable=False``, so they are read-only for every write and
get no key. ``approver`` unlocks ``approved_by`` with ``read_only: False``, and no exclusion names it.
"""

import json
from http import HTTPStatus
from pathlib import Path
from unittest.mock import patch

import pytest
from django.urls import reverse

from tests.conftest import response_body
from tests.timesheet.serializers import TimesheetLockedExpandsSerializer
from tests.timesheet.serializers import TimesheetSerializer
from tests.timesheet.serializers import TimesheetSplitWriteLocksSerializer
from tests.timesheet.viewsets import TimesheetLockedExpandsViewSet
from tests.timesheet.viewsets import TimesheetSplitWriteLocksViewSet
from tests.timesheet.viewsets import TimesheetViewSet
from vueda import info
from vueda.core.serializers import WRITE_ACTIONS


FIXTURE = json.loads((Path(__file__).parents[2] / "fixtures" / "write-locks-model-info.json").read_text())

# The model info keys that the client reads to build its default forms. A key that the server leaves out of an
# entry is left out of the fixture too.
FIELD_KEYS = (
    "label",
    "type_serializer",
    "type_model",
    "many",
    "read_only",
    "read_only_actions",
    "required",
    "hidden",
    "choices",
    "app_label",
    "model",
    "searchable",
    "opens_related_row",
    "labels_from_choices",
    "type_serializer_ancestors",
    "pk",
)
EXPAND_KEYS = ("name", "read_only", "read_only_actions", "many", "app_label", "model")


class TimesheetLockOverrideSerializer(TimesheetLockedExpandsSerializer):
    """Removes the lock from ``employee`` and its expand in the model info hooks."""

    def get_field_model_info(self, fields):
        fields = super().get_field_model_info(fields)
        fields["employee"].pop("read_only_actions")
        return fields

    def get_expand_model_info(self, expands):
        expands = super().get_expand_model_info(expands)
        for expand in expands:
            if expand["name"] == "employee":
                expand.pop("read_only_actions")
        return expands


class TimesheetLockOverrideViewSet(TimesheetLockedExpandsViewSet):
    serializer_class = TimesheetLockOverrideSerializer


@pytest.mark.django_db
class TestWriteLocksModelInfo:
    @pytest.fixture(autouse=True)
    def empty_registry(self):
        info.registration.get_empty_registry()
        yield
        info.registration.get_empty_registry()

    @pytest.fixture
    def client(self, client_with_permissions):
        # TimesheetLockedExpandsViewSet and its subclass check only that the user is signed in, so a user who holds
        # no permission may run their actions and read their model info.
        return client_with_permissions()

    def get_model_info(self, client, settings):
        response = client.get(
            reverse("info.model_info-detail", args=("timesheet", "timesheet")),
            data={settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_fields,model_expands"},
            format="json",
        )
        assert response.status_code == HTTPStatus.OK, response_body(response)
        return json.loads(response.content)

    def test_model_info_matches_fixture(self, client, settings):
        info.register(TimesheetLockedExpandsSerializer, TimesheetLockedExpandsViewSet)

        data = self.get_model_info(client, settings)

        fields = {
            name: {key: entry[key] for key in FIELD_KEYS if key in entry}
            for name, entry in data["model_fields"].items()
        }
        expands = [{key: entry[key] for key in EXPAND_KEYS if key in entry} for entry in data["model_expands"]]
        assert (data["app_label"], data["model"]) == (FIXTURE["app_label"], FIXTURE["model"])
        assert fields == FIXTURE["model_fields"]
        assert expands == FIXTURE["model_expands"]

    def test_serializer_registered_without_a_viewset_reports_no_locks(self, client_with_permissions, settings):
        # Without a ViewSet, the serializer never receives a create or update request.
        info.register_serializer(TimesheetLockedExpandsSerializer)
        # Without a ViewSet, model info answers a user who holds one of the model's CRUD permissions.
        client = client_with_permissions("timesheet.read_timesheet")

        data = self.get_model_info(client, settings)

        assert [name for name, entry in data["model_fields"].items() if "read_only_actions" in entry] == []
        assert [entry["name"] for entry in data["model_expands"] if "read_only_actions" in entry] == []
        # The exclusions do not make the entries read-only either.
        assert data["model_fields"]["employee"]["read_only"] is False
        assert data["model_fields"]["supervisor"]["read_only"] is False

    def test_serializer_without_exclusions_reports_no_locks(self, client_with_permissions, settings):
        info.register(TimesheetSerializer, TimesheetViewSet)
        # TimesheetViewSet checks the model permission of each action, so the user needs one to read the model info.
        client = client_with_permissions("timesheet.read_timesheet")

        data = self.get_model_info(client, settings)

        assert [name for name, entry in data["model_fields"].items() if "read_only_actions" in entry] == []
        assert [entry["name"] for entry in data["model_expands"] if "read_only_actions" in entry] == []

    def test_update_and_partial_update_report_their_own_locks(self, client, settings):
        # exclude_update_fields locks employee and exclude_partial_update_fields locks supervisor.
        info.register(TimesheetSplitWriteLocksSerializer, TimesheetSplitWriteLocksViewSet)

        data = self.get_model_info(client, settings)

        expands = {entry["name"]: entry for entry in data["model_expands"]}
        assert data["model_fields"]["employee"]["read_only_actions"] == ["update"]
        assert data["model_fields"]["supervisor"]["read_only_actions"] == ["partial_update"]
        assert expands["employee"]["read_only_actions"] == ["update"]
        assert expands["supervisor"]["read_only_actions"] == ["partial_update"]

    def test_model_info_hooks_receive_the_locks(self, client, settings):
        info.register(TimesheetLockOverrideSerializer, TimesheetLockOverrideViewSet)

        data = self.get_model_info(client, settings)

        expands = {entry["name"]: entry for entry in data["model_expands"]}
        assert "read_only_actions" not in data["model_fields"]["employee"]
        assert "read_only_actions" not in expands["employee"]
        # The hooks removed only the employee locks.
        assert data["model_fields"]["supervisor"]["read_only_actions"] == ["create"]
        assert expands["supervisor"]["read_only_actions"] == ["create"]

    def test_model_info_builds_the_write_exclusions_once(self, client, settings):
        # model_fields and model_expands both read the exclusions. One response asks each write action once.
        # Building the serializer for the request's own retrieve view also calls the method, so that call is
        # left out of the count.
        info.register(TimesheetLockedExpandsSerializer, TimesheetLockedExpandsViewSet)
        original = TimesheetLockedExpandsSerializer.excluded_fields_for_action
        actions = []

        def record_action(serializer):
            actions.append(serializer.context["view"].action)
            return original(serializer)

        with patch.object(TimesheetLockedExpandsSerializer, "excluded_fields_for_action", record_action):
            self.get_model_info(client, settings)

        assert [action for action in actions if action in WRITE_ACTIONS] == list(WRITE_ACTIONS)
