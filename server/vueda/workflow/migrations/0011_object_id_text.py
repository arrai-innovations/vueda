"""Store the key of a workflow object as text, so models with text, UUID, and composite primary keys can use workflow.

``object_id`` holds the text that ``vueda.core.utils.serialized_pk`` returns. An integer key keeps its digits,
so every existing row and event keeps its value. The reverse step casts the text back to an integer, so it
runs only while every key is an integer.

PostgreSQL does not change the type of a column that a view reads, so the ``vueda_workflow_objectstateproxy``
view and its rules are dropped first and created again afterwards.
"""

import os

from django.db import migrations
from django.db import models


sql_location = os.path.join(
    os.path.abspath(os.path.dirname(__file__)),
    "..",
    "sql",
    "view-vueda_workflow_objectstateproxy.sql",
)

with open(sql_location) as f:
    view_sql = f.read()

drop_view_sql = "DROP VIEW vueda_workflow_objectstateproxy;"


class Migration(migrations.Migration):
    dependencies = [
        ("vueda_workflow", "0010_loosen_event_columns"),
    ]

    operations = [
        migrations.RunSQL(sql=drop_view_sql, reverse_sql=view_sql),
        migrations.AlterField(
            model_name="objectstate",
            name="object_id",
            field=models.TextField(),
        ),
        migrations.AlterField(
            model_name="objectstateevent",
            name="object_id",
            field=models.TextField(null=True),
        ),
        migrations.AlterField(
            model_name="objectstateproxy",
            name="object_id",
            field=models.TextField(),
        ),
        migrations.RunSQL(sql=view_sql, reverse_sql=drop_view_sql),
    ]
