"""AppConfig for the vueda.workflow application, and its ``class Vueda`` feature section."""

__all__ = (
    "OBJECT_STATES_PROXY_FIELD",
    "WORKFLOW_SECTION",
    "WorkflowConfig",
)

from django.apps import AppConfig
from django.db import models
from django.db.models.fields.related import lazy_related_operation

from vueda.core.features import FeatureOption
from vueda.core.features import FeatureSection
from vueda.core.features import register_feature_section


# The generic relation to ``ObjectStateProxy`` that ``_contribute_workflow`` adds under this name.
OBJECT_STATES_PROXY_FIELD = "object_states_proxy"


def _workflow_attribute_names():
    """Return every attribute name that an enabled model receives from the workflow app."""
    from vueda.workflow.models import WorkflowModelMethods

    names = {name for name in dir(WorkflowModelMethods) if not name.startswith("__")}
    return names - set(dir(object)) | {OBJECT_STATES_PROXY_FIELD}


# The primary key field types whose text in SQL, (key)::text, is the text that serialized_pk returns. A composite key
# is the JSON array of its fields' text, which PostgreSQL's json_build_array writes the same way as Django.
WORKFLOW_KEY_FIELD_TYPES = frozenset(
    {
        "AutoField",
        "BigAutoField",
        "BigIntegerField",
        "CharField",
        "IntegerField",
        "PositiveBigIntegerField",
        "PositiveIntegerField",
        "PositiveSmallIntegerField",
        "SlugField",
        "SmallAutoField",
        "SmallIntegerField",
        "TextField",
        "UUIDField",
    }
)


def _key_type_message(model, key_field, field_type):
    return (
        f"{model.__name__} has a primary key field {key_field.name!r} of type {field_type}. Workflow supports "
        "primary key fields that store an integer, text, or a UUID. Change the field's type, or set "
        "enabled = False."
    )


def _judge_key_field(model, key_field, field, report):
    """Call ``report`` with a message when the key field ``key_field`` of ``model`` stores an unsupported type.

    ``field`` is the field to judge: ``key_field`` itself, or a field that it points to. A relation, such as the
    parent link of a child model, is judged by the field that it points to. When Django has not loaded that
    field's model yet, the judgement waits until it does. The problem then joins the model's feature policy
    problems, which the ``vueda_core.E013`` system check reports.
    """
    stored = field
    while stored.is_relation:
        if isinstance(stored.remote_field.model, str):
            lazy_related_operation(
                lambda _model, _related, relation=stored: _judge_key_field(
                    model, key_field, relation, _report_later(model)
                ),
                stored.model,
                stored.remote_field.model,
            )
            return
        stored = stored.target_field
    if stored.get_internal_type() not in WORKFLOW_KEY_FIELD_TYPES:
        report(_key_type_message(model, key_field, stored.get_internal_type()))


def _report_later(model):
    """Return a function that adds a message to the feature policy problems that ``model`` already resolved."""
    from vueda.core.options import DeclarationProblem
    from vueda.core.options import get_vueda_options

    def report(message):
        get_vueda_options(model).problems.append(
            DeclarationProblem(
                message=f"{model.__name__}.Vueda.{WORKFLOW_SECTION.name} is not valid for this model.",
                hint=message,
                check_id="vueda_core.E013",
                section=WORKFLOW_SECTION.name,
            )
        )

    return report


def _validate_workflow_section(model, options):
    """Report what keeps an enabled model from using workflow.

    A field whose name would hide a workflow attribute is reported. A method the model defines is an
    intentional override and stays allowed. A field is not: a ``workflow`` foreign key, for example,
    would replace the property that workflow permission checks read.

    A primary key field of a type other than an integer, text, or a UUID is reported too. An object
    state holds the object's key as text, and a query finds the state by casting the model's key to
    text in SQL. For other types, such as a date, PostgreSQL writes different text than Django does,
    so the query would miss the object's state.

    A model that already inherits the workflow methods from an enabled concrete parent received its
    generic relation from that parent, so it is not checked again.
    """
    if not options["enabled"]:
        return []

    from vueda.workflow.models import WorkflowModelMethods

    if issubclass(model, WorkflowModelMethods):
        return []

    meta = model._meta
    field_names = {field.name for field in (*meta.fields, *meta.many_to_many, *meta.private_fields)}
    return [
        *(
            f"{model.__name__} declares a field named {name!r}, which workflow needs for itself. Rename the field."
            for name in sorted(field_names & _workflow_attribute_names())
        ),
        *_key_type_messages(model),
    ]


def _key_type_messages(model):
    messages = []
    pk = model._meta.pk
    for key_field in pk.fields if isinstance(pk, models.CompositePrimaryKey) else (pk,):
        _judge_key_field(model, key_field, key_field, messages.append)
    return messages


def _contribute_workflow(model, options):
    """Give a model whose ``class Vueda.Workflow`` policy enables workflow its workflow behaviour.

    ``WorkflowModelMethods`` goes last in the bases, so the model's own definitions and those of
    its other bases take precedence, and an override reaches the default through ``super()``. A
    child of an enabled concrete parent already inherits both the methods and the relation.
    """
    if not options["Workflow"]["enabled"]:
        return

    from vueda.workflow.models import ObjectStateProxy
    from vueda.workflow.models import WorkflowModelMethods
    from vueda.workflow.relations import ObjectStatesRelation

    if not issubclass(model, WorkflowModelMethods):
        model.__bases__ = (*model.__bases__, WorkflowModelMethods)

    if not any(field.name == OBJECT_STATES_PROXY_FIELD for field in model._meta.private_fields):
        # There is no generic one to one, so this is plural although each object has one state.
        model.add_to_class(OBJECT_STATES_PROXY_FIELD, ObjectStatesRelation(ObjectStateProxy))


WORKFLOW_SECTION = register_feature_section(
    FeatureSection(
        name="Workflow",
        app_label="vueda_workflow",
        options={"enabled": FeatureOption(default=False, types=(bool,))},
        validate=_validate_workflow_section,
        contribute=_contribute_workflow,
    )
)
"""The ``Workflow`` section of ``class Vueda``, which attaches workflow behaviour to a model.

Its one option is ``enabled`` (default ``False``). An enabled model gets the workflow methods and
object state that workflow permission checks and transitions read. The model may override those
methods, but no field of the model may reuse their names.
"""


class WorkflowConfig(AppConfig):
    name = "vueda.workflow"
    label = "vueda_workflow"
    verbose_name = "VUEDA Workflow"
    # The makevuedamigrations tools that this app adds. Read through ``get_migration_tools``.
    _vueda_migration_tools = ("vueda.workflow.migration_generation.tools.WorkflowChangeTool",)

    def ready(self):
        from django.core.checks import Tags
        from django.core.checks import register
        from django.db.models.signals import post_save

        from vueda.history.sources import register_state_events
        from vueda.workflow.checks import check_workflow_definitions
        from vueda.workflow.models import ensure_object_state
        from vueda.workflow.models import object_state_events

        register(check_workflow_definitions, Tags.database)
        register_state_events(object_state_events)

        # Connected once for every sender rather than per model, because saving a proxy sends the
        # proxy class, which never passes through the feature-policy contributor.
        post_save.connect(ensure_object_state, dispatch_uid="vueda.workflow.ensure_object_state")
