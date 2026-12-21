"""``vueda_workflow`` migration ``0011_object_id_text``, which turns ``object_id`` from an integer into text.

The test unapplies and applies the one migration with a schema editor, so the migrations of the apps that
depend on it stay applied. The test's transaction rolls the schema changes back afterwards.
"""

import pytest
from django.db import connection
from django.db.migrations.loader import MigrationLoader

from tests.workflow_keys.models import IntegerKeyTicket
from vueda.workflow.models import State


MIGRATION = ("vueda_workflow", "0011_object_id_text")
PREVIOUS_MIGRATION = ("vueda_workflow", "0010_loosen_event_columns")


def object_ids_with_their_types(object_state_pk):
    """Return the ``object_id`` of the object state and of each of its events, each with its PostgreSQL type."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT object_id, pg_typeof(object_id)::text FROM vueda_workflow_objectstate WHERE id = %s",
            [object_state_pk],
        )
        rows = cursor.fetchall()
        cursor.execute(
            "SELECT object_id, pg_typeof(object_id)::text, state_id FROM vueda_workflow_objectstateevent"
            " WHERE pgh_obj_id = %s ORDER BY pgh_id",
            [object_state_pk],
        )
        return rows, cursor.fetchall()


@pytest.mark.django_db
def test_the_migration_keeps_each_state_and_its_history_and_reverses_while_every_key_is_an_integer():
    ticket = IntegerKeyTicket.objects.create(name="Kept")
    ticket.fast_transition("integerkeyticket_close")
    object_state = ticket.object_state
    key = str(ticket.pk)
    # The insert records the initial state, and the update records the transition.
    events = [
        (key, "text", State.objects.get(code=code).pk) for code in ("integerkeyticket_open", "integerkeyticket_closed")
    ]
    assert object_ids_with_their_types(object_state.pk) == ([(key, "text")], events)
    loader = MigrationLoader(connection)
    migration = loader.get_migration(*MIGRATION)

    # The foreign keys of an object state are deferred, so the insert above queued their checks until commit.
    # PostgreSQL refuses to alter a table with queued checks, so run them now.
    connection.check_constraints()

    # Both steps take the project state from before the migration, as Django's executor passes it.
    with connection.schema_editor() as editor:
        migration.unapply(loader.project_state(PREVIOUS_MIGRATION), editor)

    assert object_ids_with_their_types(object_state.pk) == (
        [(ticket.pk, "integer")],
        [(ticket.pk, "integer", state_id) for _key, _type, state_id in events],
    )

    with connection.schema_editor() as editor:
        migration.apply(loader.project_state(PREVIOUS_MIGRATION), editor)

    assert object_ids_with_their_types(object_state.pk) == ([(key, "text")], events)
    # The view and its rules are back, so the object finds its state through it.
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_rules WHERE tablename = 'vueda_workflow_objectstateproxy'")
        assert cursor.fetchone() == (3,)
    assert ticket.object_states_proxy.get().state_id == object_state.state_id
