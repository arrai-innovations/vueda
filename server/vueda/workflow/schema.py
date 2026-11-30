"""OpenAPI schema descriptions for the workflow endpoints.

The serializers here describe the JSON the ``WorkflowViewSet`` actions return. They never serialize data;
schema generation reads them, so each response shape becomes a named component.
"""

__all__ = (
    "BulkExecuteTransitionRequestSerializer",
    "ExecuteTransitionRequestSerializer",
    "ObjectStateSerializer",
    "TransitionResultSerializer",
    "TransitionResultStateSerializer",
    "WorkflowErrorSerializer",
)

from django.conf import settings
from django.http import Http404
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from vueda.core.open_api import conditional_open_api_example
from vueda.core.open_api import conditional_open_api_request
from vueda.core.open_api import conditional_open_api_response
from vueda.core.open_api import conditional_open_api_types
from vueda.core.open_api import error_example_description
from vueda.core.open_api import error_example_value
from vueda.workflow.serializers import StateSerializer
from vueda.workflow.serializers import TransitionSerializer


EXPAND_PARAM = settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]


class WorkflowErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()
    serverStack = serializers.CharField(help_text="The exception, with its traceback when `DEBUG` is on.")  # noqa: N815


class ObjectStateSerializer(serializers.Serializer):
    state = StateSerializer()
    object_state_revision = serializers.CharField(
        required=False, help_text="Present when the object has workflow history."
    )


class TransitionResultStateSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    object_state_revision = serializers.CharField(
        required=False, help_text="Present when the transition recorded workflow history."
    )


class TransitionResultSerializer(serializers.Serializer):
    new_state = TransitionResultStateSerializer(help_text="The state the object moved to.")
    new_transitions = TransitionSerializer(many=True, help_text="Transitions available from the new state.")


class ExecuteTransitionRequestSerializer(serializers.Serializer):
    transition_code = serializers.CharField(help_text="Code of the transition to apply.")


class BulkExecuteTransitionRequestSerializer(ExecuteTransitionRequestSerializer):
    object_ids = serializers.ListField(
        child=serializers.JSONField(), help_text="Primary keys of the objects to transition."
    )


EXECUTE_TRANSITION_REQUEST_EXAMPLES = [
    conditional_open_api_example(
        "ExecuteTransitionRequestExample",
        summary="Execute Transition",
        description="uri: /routes"
        + "/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/execute-transition/1/",
        value={"transition_code": "pack_order"},
    ),
]

BULK_EXECUTE_TRANSITION_REQUEST_EXAMPLES = [
    conditional_open_api_example(
        "ExecuteTransitionBulkRequestExample",
        summary="Bulk Execute Transition",
        description="uri: "
        + "/routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/execute-transition/",
        value={"transition_code": "pack_order", "object_ids": ["1", "2"]},
    ),
]

LIST_EXAMPLES = [
    # A list example is one item; drf-spectacular wraps it in the pagination envelope.
    conditional_open_api_example(
        "ListWorkflowsExample",
        summary="Workflows exist",
        description="uri: /routes/vueda.workflow/workflows/",
        value={
            "code": "order_fulfillment",
            "name": "Order Fulfillment",
            "app_label": "store",
            "model": "customerorder",
        },
    ),
]

LIST_403_EXAMPLES = [
    conditional_open_api_example(
        "ListWorkflowPermissionDeniedExample",
        summary="Permission denied",
        description=error_example_description("/routes/vueda.workflow/workflows/"),
        value=error_example_value(PermissionDenied()),
    ),
]

RETRIEVE_EXAMPLES = [
    conditional_open_api_example(
        "GetWorkflowExample",
        summary="Get Customer Order",
        description="uri: /routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/",
        value={
            "code": "order_fulfillment",
            "name": "Order Fulfillment",
            "app_label": "store",
            "model": "customerorder",
        },
    ),
    conditional_open_api_example(
        "GetWorkflowWithExpandableStateAndTransitionExample",
        summary="Get Customer Order (Expanded)",
        description=(
            "uri: /routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/?&ZeroWidthSpace;"
            f"{EXPAND_PARAM}=states&amp;{EXPAND_PARAM}=transitions"
        ),
        value={
            "code": "order_fulfillment",
            "name": "Order Fulfillment",
            "app_label": "store",
            "model": "customerorder",
            "states": [
                {"code": "new", "name": "New"},
                {"code": "packed", "name": "Packed"},
                {"code": "returned", "name": "Returned"},
                {"code": "shipped", "name": "Shipped"},
                {"code": "on_hold", "name": "On Hold"},
                {"code": "cancelled", "name": "Cancelled"},
            ],
            "transitions": [
                {"code": "cancel_order", "name": "Cancel Order"},
                {"code": "hold_order", "name": "Hold Order"},
                {"code": "pack_order", "name": "Pack Order"},
                {"code": "return_order", "name": "Return Order"},
                {"code": "ship_order", "name": "Ship Order"},
            ],
        },
    ),
]

RETRIEVE_403_EXAMPLES = [
    conditional_open_api_example(
        "GetWorkflowPermissionDeniedExample",
        summary="Permission denied",
        description=error_example_description("/routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customer/"),
        value=error_example_value(PermissionDenied()),
    ),
]

RETRIEVE_404_EXAMPLES = [
    conditional_open_api_example(
        "InvalidWorkflowExample",
        summary="Invalid workflow",
        description=error_example_description("/routes/vueda.workflow/workflows&ZeroWidthSpace;/store/invalidmodel/"),
        value=error_example_value(Http404("No ContentType matches the given query.")),
    ),
]

OBJECT_STATE_EXAMPLES = [
    conditional_open_api_example(
        "GetObjectStateHistoryExample",
        summary="Object With History",
        description="uri: /routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/",
        value={
            "state": {"code": "order_packed", "name": "Order Packed"},
            "object_state_revision": "vueda_workflow.ObjectState:1234",
        },
    ),
    conditional_open_api_example(
        "GetObjectStateExample",
        summary="Object Without History",
        description="uri: /routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/",
        value={"state": {"code": "order_shipped", "name": "Order Shipped"}},
    ),
]

OBJECT_STATE_403_EXAMPLES = [
    conditional_open_api_example(
        "GetObjectStateInvalidExample",
        summary="Permission Denied",
        description=error_example_description(
            "/routes" + "/vueda.workflow/workflows&ZeroWidthSpace;/store/customer/object-state/1/"
        ),
        value=error_example_value(PermissionDenied()),
    ),
]

OBJECT_STATE_404_EXAMPLES = [
    conditional_open_api_example(
        "GetObjectStateInvalidWorkflowExample",
        summary="Invalid workflow",
        description=error_example_description(
            "/routes/vueda.workflow" + "/workflows&ZeroWidthSpace;/store/invalidmodel/object-state/1/"
        ),
        value=error_example_value(Http404("No ContentType matches the given query.")),
    ),
    conditional_open_api_example(
        "GetObjectStateInvalidCustomerOrderExample",
        summary="invalid object pk",
        description=error_example_description(
            "/routes/vueda.workflow" + "/workflows&ZeroWidthSpace;/store/customerorder/object-state/1/"
        ),
        value=error_example_value(Http404("No CustomerOrder matches the given query.")),
    ),
]

OBJECT_TRANSITIONS_EXAMPLES = [
    # A list example is one item; drf-spectacular wraps it in a list.
    conditional_open_api_example(
        "ListObjectTransitionsExample",
        summary="Object Transitions",
        description="uri: /routes"
        + "/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/object-transitions/1/",
        value={"code": "pack_order", "name": "Pack Order"},
    ),
]

OBJECT_TRANSITIONS_403_EXAMPLES = [
    conditional_open_api_example(
        "ListObjectTransitionsDeniedExample",
        summary="Permission denied",
        description=error_example_description(
            "/routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customer/object-transitions/1/"
        ),
        value=error_example_value(PermissionDenied()),
    ),
]

OBJECT_TRANSITIONS_404_EXAMPLES = [
    conditional_open_api_example(
        "ListObjectTransitionsInvalidWorkflowExample",
        summary="Invalid workflow",
        description=error_example_description(
            "/routes/vueda.workflow" + "/workflows&ZeroWidthSpace;/store/invalidmodel/object-transitions/1/"
        ),
        value=error_example_value(Http404("No ContentType matches the given query.")),
    ),
    conditional_open_api_example(
        "ListObjectTransitionsInvalidCustomerOrderExample",
        summary="Invalid object pk",
        description=error_example_description(
            "/routes/vueda.workflow" + "/workflows&ZeroWidthSpace;/store/customerorder/object-transitions/1/"
        ),
        value=error_example_value(Http404("No CustomerOrder matches the given query.")),
    ),
]

EXECUTE_TRANSITION_EXAMPLES = [
    conditional_open_api_example(
        "ExecuteTransitionResponseExample",
        summary="Execute Transition",
        description="uri: /routes"
        + "/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/execute-transition/1/",
        value={
            "new_state": {"code": "packed", "name": "Packed", "object_state_revision": "vueda_workflow.ObjectState:2"},
            "new_transitions": [
                {"code": "cancel_order", "name": "Cancel Order"},
                {"code": "ship_order", "name": "Ship Order"},
            ],
        },
    ),
]

BULK_EXECUTE_TRANSITION_EXAMPLES = [
    conditional_open_api_example(
        "ExecuteTransitionBulkResponseExample",
        summary="Execute Bulk Transition",
        description="uri: /routes"
        + "/vueda.workflow/workflows&ZeroWidthSpace;/store/customerorder/execute-transition/",
        value={
            "1": {
                "new_state": {
                    "code": "packed",
                    "name": "Packed",
                    "object_state_revision": "vueda_workflow.ObjectState:3",
                },
                "new_transitions": [
                    {"code": "cancel_order", "name": "Cancel Order"},
                    {"code": "ship_order", "name": "Ship Order"},
                ],
            },
            "2": {
                "new_state": {
                    "code": "packed",
                    "name": "Packed",
                    "object_state_revision": "vueda_workflow.ObjectState:4",
                },
                "new_transitions": [
                    {"code": "cancel_order", "name": "Cancel Order"},
                    {"code": "ship_order", "name": "Ship Order"},
                ],
            },
        },
    ),
]

EXECUTE_TRANSITION_403_EXAMPLES = [
    conditional_open_api_example(
        "ExecuteTransitionWorkflowPermissionDeniedExample",
        summary="Permission denied",
        description=error_example_description(
            "/routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customer/execute-transition/1/"
        ),
        value=error_example_value(PermissionDenied()),
    ),
]

EXECUTE_TRANSITION_404_EXAMPLES = [
    conditional_open_api_example(
        "ExecuteTransitionInvalidWorkflowExample",
        summary="Invalid workflow",
        description=error_example_description(
            "/routes/vueda.workflow" + "/workflows&ZeroWidthSpace;/store/invalidmodel/execute-transition/1/"
        ),
        value=error_example_value(Http404("No ContentType matches the given query.")),
    ),
    conditional_open_api_example(
        "ExecuteTransitionInvalidCustomerOrderExample",
        summary="Invalid object pk",
        description=error_example_description(
            "/routes/vueda.workflow" + "/workflows&ZeroWidthSpace;/store/customerorder/execute-transition/1/"
        ),
        value=error_example_value(Http404("No CustomerOrder matches the given query.")),
    ),
]

BULK_EXECUTE_TRANSITION_403_EXAMPLES = [
    conditional_open_api_example(
        "BulkExecuteTransitionWorkflowPermissionDeniedExample",
        summary="Permission denied",
        description=error_example_description(
            "/routes/vueda.workflow/workflows&ZeroWidthSpace;/store/customer/execute-transition/"
        ),
        value=error_example_value(PermissionDenied()),
    ),
]

BULK_EXECUTE_TRANSITION_404_EXAMPLES = [
    conditional_open_api_example(
        "BulkExecuteTransitionInvalidWorkflowExample",
        summary="Invalid workflow",
        description=error_example_description(
            "/routes/vueda.workflow/workflows&ZeroWidthSpace;/store/invalidmodel/execute-transition/"
        ),
        value=error_example_value(Http404("No ContentType matches the given query.")),
    ),
]

try:
    from vueda.core.open_api import VuedaAutoSchema
except ImportError:  # drf-spectacular is not installed.
    EXECUTE_TRANSITION_ACTION_KWARGS = {}
else:

    class ExecuteTransitionAutoSchema(VuedaAutoSchema):
        """
        Schema for ``WorkflowViewSet.execute_transition``, which serves two routes.

        With an ``object_id`` the action transitions one object and returns its result. Without one it
        transitions ``object_ids`` and returns each result keyed by object id. One ``extend_schema`` cannot
        describe both, since it applies to the action rather than the route.
        """

        def _is_bulk_route(self):
            return "{object_id}" not in self.path

        def get_request_serializer(self):
            if self._is_bulk_route():
                return conditional_open_api_request(
                    BulkExecuteTransitionRequestSerializer, examples=BULK_EXECUTE_TRANSITION_REQUEST_EXAMPLES
                )
            return conditional_open_api_request(
                ExecuteTransitionRequestSerializer, examples=EXECUTE_TRANSITION_REQUEST_EXAMPLES
            )

        def get_response_serializers(self):
            if self._is_bulk_route():
                result = self.resolve_serializer(TransitionResultSerializer, "response")
                ok = conditional_open_api_response(
                    {"type": "object", "additionalProperties": result.ref},
                    description="Each object's result, keyed by object id.",
                    examples=BULK_EXECUTE_TRANSITION_EXAMPLES,
                )
                examples_403 = BULK_EXECUTE_TRANSITION_403_EXAMPLES
                examples_404 = BULK_EXECUTE_TRANSITION_404_EXAMPLES
            else:
                ok = conditional_open_api_response(TransitionResultSerializer, examples=EXECUTE_TRANSITION_EXAMPLES)
                examples_403 = EXECUTE_TRANSITION_403_EXAMPLES
                examples_404 = EXECUTE_TRANSITION_404_EXAMPLES
            return {
                200: ok,
                # A validation error: a missing transition_code, or per-object errors keyed by object id.
                400: conditional_open_api_types().OBJECT,
                403: conditional_open_api_response(WorkflowErrorSerializer, examples=examples_403),
                404: conditional_open_api_response(WorkflowErrorSerializer, examples=examples_404),
            }

    EXECUTE_TRANSITION_ACTION_KWARGS = {"schema": ExecuteTransitionAutoSchema}
