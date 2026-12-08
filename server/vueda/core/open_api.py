"""Conditional drf-spectacular wrappers for OpenAPI schema generation."""

__all__ = (
    "AlwaysGetNone",
    "OpenApiDocsGenerationObjectIdModel",
    "VuedaBaseAutoSchema",
    "conditional_extend_schema_decorator",
    "conditional_extend_schema_field_decorator",
    "conditional_extend_schema_field_func",
    "conditional_extend_schema_func",
    "conditional_extend_schema_serializer_decorator",
    "conditional_extend_schema_serializer_func",
    "conditional_extend_schema_view_decorator",
    "conditional_extend_schema_view_func",
    "conditional_inline_serializer",
    "conditional_open_api_callback",
    "conditional_open_api_example",
    "conditional_open_api_parameter",
    "conditional_open_api_request",
    "conditional_open_api_response",
    "conditional_open_api_types",
    "conditional_open_api_webhook",
    "error_example_description",
    "error_example_value",
    "get_components_by_ref",
    "recursive_replace_refs",
    "replace_refs_with_schema",
)

import copy
from http.client import responses

from django.conf import settings
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import models
from django.http import Http404
from rest_flex_fields2.config import WILDCARD_VALUES
from rest_framework import exceptions
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.views import APIView

from vueda.core.exceptions import exception_summary
from vueda.core.models import BaseModelMeta
from vueda.core.utils import unwrap_expandable_field


# These decorators and functions exist, so drf-spectacular can remain a
# dev package, but we can still decorate things for open api generation.
# But, if we can, we should do everything we can by using VuedaAutoSchema.


# Decorators
def conditional_extend_schema_decorator(*args, **kwargs):
    """
    Return a decorator that applies drf-spectacular's ``extend_schema``, or returns the decorated
    function unchanged when drf-spectacular is not installed.
    """

    def wrapper(func):
        try:
            from drf_spectacular.utils import extend_schema

            imported = True
        except ImportError:
            imported = False

        if imported:
            return extend_schema(*args, **kwargs)(func)

        return func

    return wrapper


def conditional_extend_schema_field_decorator(*args, **kwargs):
    """
    Return a decorator that applies drf-spectacular's ``extend_schema_field``, or returns the decorated
    function unchanged when drf-spectacular is not installed.
    """

    def wrapper(func):
        try:
            from drf_spectacular.utils import extend_schema_field

            imported = True
        except ImportError:
            imported = False

        if imported:
            return extend_schema_field(*args, **kwargs)(func)

        return func

    return wrapper


def conditional_extend_schema_serializer_decorator(*args, **kwargs):
    """
    Return a decorator that applies drf-spectacular's ``extend_schema_serializer``, or returns the
    decorated class unchanged when drf-spectacular is not installed.
    """

    def wrapper(func):
        try:
            from drf_spectacular.utils import extend_schema_serializer

            imported = True
        except ImportError:
            imported = False

        if imported:
            return extend_schema_serializer(*args, **kwargs)(func)

        return func

    return wrapper


def conditional_extend_schema_view_decorator(*args, **kwargs):
    """
    Return a decorator that applies drf-spectacular's ``extend_schema_view``, or returns the decorated
    view unchanged when drf-spectacular is not installed.
    """

    def wrapper(func):
        try:
            from drf_spectacular.utils import extend_schema_view

            imported = True
        except ImportError:
            imported = False

        if imported:
            return extend_schema_view(*args, **kwargs)(func)

        return func

    return wrapper


# Functions
def conditional_extend_schema_func(*args, **kwargs):
    """
    Return drf-spectacular's ``extend_schema`` decorator built from the arguments, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import extend_schema
    except ImportError:
        return

    return extend_schema(*args, **kwargs)


def conditional_extend_schema_field_func(*args, **kwargs):
    """
    Return drf-spectacular's ``extend_schema_field`` decorator built from the arguments, or ``None``
    when drf-spectacular is not installed.
    """
    try:
        from drf_spectacular.utils import extend_schema_field
    except ImportError:
        return

    return extend_schema_field(*args, **kwargs)


def conditional_extend_schema_serializer_func(*args, **kwargs):
    """
    Return drf-spectacular's ``extend_schema_serializer`` decorator built from the arguments, or
    ``None`` when drf-spectacular is not installed.
    """
    try:
        from drf_spectacular.utils import extend_schema_serializer
    except ImportError:
        return

    return extend_schema_serializer(*args, **kwargs)


def conditional_extend_schema_view_func(*args, **kwargs):
    """
    Return drf-spectacular's ``extend_schema_view`` decorator built from the arguments, or ``None`` when
    drf-spectacular is not installed.
    """
    try:
        from drf_spectacular.utils import extend_schema_view
    except ImportError:
        return

    return extend_schema_view(*args, **kwargs)


def conditional_open_api_example(*args, **kwargs):
    """
    Return a drf-spectacular ``OpenApiExample`` built from the arguments, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import OpenApiExample
    except ImportError:
        return

    return OpenApiExample(*args, **kwargs)


def error_example_description(uri):
    """
    Return the description for an error example that ``uri`` answers with.

    The first line is ``uri:`` followed by ``uri``. A test requests that uri and compares the
    response with the example's value. The second paragraph tells the reader that this response
    carries ``serverStack``, that its value depends on ``DEBUG``, and that the example shows the
    value with ``DEBUG`` off. It speaks only for this response: a ``409`` confirmation body on the
    same endpoint carries no ``serverStack``.
    """
    return (
        f"uri: {uri}\n\n"
        "This response carries `serverStack`, and its value depends on `DEBUG`. This example "
        "shows it with `DEBUG` off: the exception class and message on one line. With `DEBUG` on, or "
        "with the `IN_TESTS` setting on, it holds the full traceback instead."
    )


def error_example_value(exc):
    """
    Return the error body that a server with ``DEBUG`` off sends for ``exc``, for an OpenAPI example.

    ``detail`` is the message that DRF's exception handler sends for the exception. ``serverStack``
    is the value that :func:`vueda.core.exceptions.exception_summary` returns. The body is built
    from the exception each time this function runs, so it follows any change to the exception's
    class or message. Pass an ``APIException`` with a string ``detail``, a Django ``Http404``, or a Django
    ``PermissionDenied``.
    """
    # Convert the Django exceptions the way rest_framework.views.exception_handler does. Calling the
    # handler itself would run its set_rollback(), which marks any open atomic block for rollback
    # while the schema module is imported.
    if isinstance(exc, Http404):
        api_exc = exceptions.NotFound(*exc.args)
    elif isinstance(exc, DjangoPermissionDenied):
        api_exc = exceptions.PermissionDenied(*exc.args)
    else:
        api_exc = exc
    return {"detail": str(api_exc.detail), "serverStack": exception_summary(exc)}


def conditional_open_api_parameter(*args, **kwargs):
    """
    Return a drf-spectacular ``OpenApiParameter`` built from the arguments, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import OpenApiParameter
    except ImportError:
        return

    return OpenApiParameter(*args, **kwargs)


def conditional_open_api_response(*args, **kwargs):
    """
    Return a drf-spectacular ``OpenApiResponse`` built from the arguments, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import OpenApiResponse
    except ImportError:
        return

    return OpenApiResponse(*args, **kwargs)


def conditional_open_api_request(*args, **kwargs):
    """
    Return a drf-spectacular ``OpenApiRequest`` built from the arguments, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import OpenApiRequest
    except ImportError:
        return

    return OpenApiRequest(*args, **kwargs)


def conditional_open_api_callback(*args, **kwargs):
    """
    Return a drf-spectacular ``OpenApiCallback`` built from the arguments, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import OpenApiCallback
    except ImportError:
        return

    return OpenApiCallback(*args, **kwargs)


def conditional_open_api_webhook(*args, **kwargs):
    """
    Return a drf-spectacular ``OpenApiWebhook`` built from the arguments, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import OpenApiWebhook
    except ImportError:
        return

    return OpenApiWebhook(*args, **kwargs)


class AlwaysGetNone:
    def __getattribute__(self, name):
        return


def conditional_open_api_types():
    """
    Return drf-spectacular's ``OpenApiTypes`` enum, or an ``AlwaysGetNone`` object whose attributes are
    all ``None`` when drf-spectacular is not installed.
    """
    try:
        from drf_spectacular.utils import OpenApiTypes
    except ImportError:
        return AlwaysGetNone()

    return OpenApiTypes


def conditional_inline_serializer(*args, **kwargs):
    """
    Return a serializer built by drf-spectacular's ``inline_serializer``, or ``None`` when drf-spectacular
    is not installed.
    """
    try:
        from drf_spectacular.utils import inline_serializer
    except ImportError:
        return

    return inline_serializer(*args, **kwargs)


OpenApiDocsGenerationObjectIdModel = None  # For flake8.


class VuedaBaseAutoSchema:
    def _get_vueda_serializer(self):
        """
        Code taken from drf_spectacular/openapi.py _get_serializer, without the errors.
        """
        view = self.view
        context = build_serializer_context(view)
        try:
            if isinstance(view, GenericAPIView):
                # try to circumvent queryset issues with calling get_serializer. if view has NOT
                # overridden get_serializer, its safe to use get_serializer_class.
                if view.__class__.get_serializer == GenericAPIView.get_serializer:
                    return view.get_serializer_class()(context=context)
                return view.get_serializer(context=context)
            elif isinstance(view, APIView):
                # APIView does not implement the required interface, but be lenient and make
                # good guesses before giving up and emitting a warning.
                if callable(getattr(view, "get_serializer", None)):
                    return view.get_serializer(context=context)
                elif callable(getattr(view, "get_serializer_class", None)):
                    return view.get_serializer_class()(context=context)
                elif hasattr(view, "serializer_class"):
                    return view.serializer_class
        except Exception:
            return

    def _resolve_path_parameters(self, variables):
        """
        Add a description and example for each of the path parameters.
        """
        # Workflow doesn't have an 'object_id' field, so use a model during api docs generation that has it.
        match route_path(self.path):
            case (
                "/vueda.workflow/workflows/{app_label}/{model}/object-state/{object_id}/"
                | "/vueda.workflow/workflows/{app_label}/{model}/object-transitions/{object_id}/"
                | "/vueda.workflow/workflows/{app_label}/{model}/execute-transition/{object_id}/"
            ):
                self.view.queryset_model = OpenApiDocsGenerationObjectIdModel

        parameters = super()._resolve_path_parameters(variables)

        if route_path(self.path).startswith(("/vueda.info/", "/vueda.workflow/")):
            for parameter in parameters:
                match (parameter["name"], parameter["in"]):
                    case ("app_label", "path"):
                        parameter["schema"]["example"] = "store"
                        parameter["schema"]["maxLength"] = 100
                        parameter["schema"]["pattern"] = "^[a-zA-Z0-9_]+$"
                        parameter["schema"]["title"] = "django app name"

                    case ("model", "path"):
                        parameter["schema"]["example"] = "product"
                        parameter["schema"]["maxLength"] = 100
                        parameter["schema"]["pattern"] = "^[a-zA-Z0-9_]+$"
                        parameter["schema"]["title"] = "model class name"

                    case ("field", "path"):
                        parameter["schema"]["example"] = "product_type"
                        if "model_info_choices" in self.path:
                            parameter["schema"]["title"] = "serializer field name"
                        elif "model_info_filter_choices" in self.path:
                            parameter["schema"]["title"] = "filterset field name"

        return parameters

    def _get_pagination_parameters(self):
        """
        Add a description, example, and default for each of the pagination parameters.
        """
        parameters = super()._get_pagination_parameters()

        if route_path(self.path).startswith(("/vueda.info/", "/vueda.workflow/")):
            for parameter in parameters:
                match parameter["name"]:
                    case settings.PAGE_QUERY_PARAM:
                        parameter["schema"]["default"] = 1
                        parameter["schema"]["example"] = 2
                        parameter["schema"]["title"] = "page"

                    case settings.PAGE_SIZE_QUERY_PARAM:
                        parameter["schema"]["default"] = settings.MAX_PAGE_SIZE
                        parameter["schema"]["example"] = 50
                        parameter["schema"]["title"] = "page size"

        return parameters

    def _get_filter_parameters(self):
        """
        Add a description, example, and default for each of the filtering parameters.
        """
        parameters = super()._get_filter_parameters()

        if route_path(self.path).startswith(("/vueda.info/", "/vueda.workflow/")):

            class MatchFilterParameters:
                SEARCH_PARAM = settings.REST_FRAMEWORK["SEARCH_PARAM"]
                ORDERING_PARAM = settings.REST_FRAMEWORK["ORDERING_PARAM"]

            for parameter in parameters:
                match parameter["name"]:
                    case MatchFilterParameters.SEARCH_PARAM:
                        parameter["schema"]["example"] = "Paint"
                        parameter["schema"]["title"] = "search term"

                    case MatchFilterParameters.ORDERING_PARAM:
                        parameter["schema"]["example"] = "-quantity"
                        parameter["schema"]["title"] = "ordering"

        return parameters

    def _get_declared_column_totals(self):
        """
        The ``column_totals`` mapping of the viewset behind this operation, when the operation is
        the one that accepts them.

        Empty for anything but ``list``: the totals parameter is a ``list`` concept, and
        ``NoExtraFieldsForViewSetMixin.retrieve`` rejects it outright. Empty too for a view that
        declares no totals, so the parameter is documented only where sending it could do something.
        """
        if self.method != "GET" or getattr(self.view, "action", None) != "list":
            return {}

        # Duck-typed rather than imported: `vueda.core.viewsets` is a heavier import than this module
        # needs, and a project's own mixin providing the same hook is documented the same way.
        get_declared_column_totals = getattr(self.view, "get_declared_column_totals", None)
        if get_declared_column_totals is None:
            return {}

        return get_declared_column_totals()

    def _get_nested_write_names(self):
        """
        The relation names that the nested-write parameter accepts on this operation.

        The list is empty for an operation that is not a ``POST``, ``PUT``, or ``PATCH``. It is also empty when the
        operation's serializer declares no ``Meta.expandable_fields``. When the viewset sets a permit list for the
        action, the names are the ones whose first level that list holds.
        """
        if self.method not in ("POST", "PUT", "PATCH"):
            return []
        serializer = self._get_vueda_serializer()
        expandable_fields = getattr(serializer, "_expandable_fields", None)
        if not expandable_fields or not hasattr(serializer, "_requested_nested_writes"):
            return []
        # Local import: vueda.core.serializers imports this module.
        from vueda.core.serializers import invalid_nested_write_errors

        invalid = invalid_nested_write_errors(serializer, list(expandable_fields))
        return [name for name in expandable_fields if name not in invalid]

    def get_override_parameters(self):
        """
        Document the column totals parameter on every ``list`` operation that declares totals, and the
        nested-write parameter on every write operation whose serializer has expandable relations.

        Nothing else discovers it: it is neither a pagination parameter nor a filter backend's, so
        ``_get_pagination_parameters`` and ``_get_filter_parameters`` never see it, and a schema
        built without this would describe a response key (``columnTotals``) that no documented
        request could ever populate.

        The values are enumerated per operation, so the schema names the totals *this* endpoint
        declares rather than describing the feature in the abstract.
        """
        parameters = super().get_override_parameters()

        from drf_spectacular.utils import OpenApiParameter

        nested_write_names = self._get_nested_write_names()
        if nested_write_names:
            parameters = [
                *parameters,
                OpenApiParameter(
                    name=settings.NESTED_WRITE_PARAM,
                    type=str,
                    many=True,
                    enum=nested_write_names,
                    location=OpenApiParameter.QUERY,
                    required=False,
                    style="form",
                    explode=False,
                    description=(
                        "The relations whose request body value holds nested objects, from the "
                        "`NESTED_WRITE_PARAM` setting. Each named relation accepts an object, or a list of "
                        "objects, in the shape of its expanded serializer. Every other relation accepts primary "
                        "keys, and a request that sends an object for one answers `400`. The expand parameter "
                        "does not change how the body is read. It shapes only the response."
                    ),
                ),
            ]

        column_totals = self._get_declared_column_totals()
        if not column_totals:
            return parameters

        return [
            *parameters,
            OpenApiParameter(
                name=settings.COLUMN_TOTALS_PARAM,
                type=str,
                many=True,
                # `build_parameter_type` puts an enum on an array schema's `items`, which is where it
                # belongs: each comma-separated value is one of these, not the list as a whole.
                enum=[*column_totals, *WILDCARD_VALUES],
                location=OpenApiParameter.QUERY,
                required=False,
                # `style="form"` with `explode=False` is the comma-separated spelling
                # (`?ct=hours,product_price`). Repeating the parameter means the same thing to the
                # server, but OpenAPI can only describe one serialization, and comma-separated is
                # what VUEDA's own client sends.
                style="form",
                explode=False,
                description=(
                    "The column totals to aggregate for this list, from the `COLUMN_TOTALS_PARAM` "
                    "setting. Totals are opt-in: omit this and `columnTotals` comes back empty, "
                    "costing no aggregation query. Each requested total adds one `SUM` over the "
                    "same filtered, permission-limited set the rows come from, and comes back under "
                    "the name given here. A wildcard value (`*` or `~all`) requests every declared "
                    "total. `model_column_totals` in the model info metadata advertises these names, "
                    "so a client discovers which totals a model offers; this parameter's name is a "
                    "constant a client holds itself, as for every other wire parameter."
                ),
            ),
        ]

    def _process_override_parameters(self, direction="request"):
        """
        Add a description and example for the custom workflow actions.
        """
        parameters = super()._process_override_parameters(direction=direction)

        if route_path(self.path).startswith("/vueda.workflow/"):
            for parameter_key, parameter in parameters.items():
                match parameter_key:
                    case ("object_id", "path"):
                        parameter["schema"]["example"] = "1234"
                        parameter["schema"]["title"] = "object pk"
                        parameter["schema"]["type"] = "string"

        return parameters

    def _get_request_body(self, direction="request"):
        body = super()._get_request_body(direction)

        # Body can be None, so we need to make it an empty dictionary, so you can make changes to it.
        if body is None:
            body = {
                "content": {
                    "application/json": {},
                }
            }

        request_serializer = self.get_request_serializer()

        # There is a lot of testing if is_serializer() in drf_spectacular.
        # So, make sure this is a serializer, before assuming we can customize the request.
        if isinstance(request_serializer, serializers.BaseSerializer) and hasattr(
            request_serializer, "customize_schema_request_data"
        ):
            request_serializer.customize_schema_request_data(body)

        # If the body is an empty dictionary after customization, then return None, like body would have been.
        if not body:
            return None

        return body

    def _get_response_bodies(self, direction="response"):
        bodies = super()._get_response_bodies(direction)

        response_serializer = self.get_response_serializers()  # This returns a single serializer.

        # There is a lot of testing if is_serializer() in drf_spectacular.
        # So, make sure this is a serializer, before assuming we can customize the response.
        if isinstance(response_serializer, serializers.BaseSerializer) and hasattr(
            response_serializer, "customize_schema_response_data"
        ):
            response_serializer.customize_schema_response_data(self, bodies)

        # For consistency, add the status code description (from http.client.responses) on all responses.
        for status_code, body in bodies.items():
            body["description"] = responses[int(status_code)]

        return bodies


try:
    from drf_spectacular.openapi import AutoSchema as SpectacularAutoSchema
    from drf_spectacular.plumbing import ComponentRegistry
    from drf_spectacular.plumbing import ResolvedComponent
    from drf_spectacular.plumbing import build_serializer_context
    from drf_spectacular.plumbing import force_instance
    from drf_spectacular.plumbing import safe_ref
    from drf_spectacular.utils import Direction
    from drf_spectacular.utils import _SchemaType
    from drf_spectacular.utils import _SerializerType

except ImportError:
    pass
else:

    class OpenApiDocsGenerationObjectIdModel(models.Model):
        object_id = models.CharField()

        formatted_name = None

        class Meta(BaseModelMeta):
            app_label = "vueda_core"
            managed = False
            verbose_name = "Object"

        def __str__(self):
            return str(self.object_id)

    class VuedaAutoSchema(VuedaBaseAutoSchema, SpectacularAutoSchema):
        def get_operation(
            self, path: str, path_regex: str, path_prefix: str, method: str, registry: ComponentRegistry
        ) -> _SchemaType | None:
            operation = super().get_operation(path, path_regex, path_prefix, method, registry)

            try:
                serializer = self._get_vueda_serializer()
            except Exception:
                pass
            else:
                if hasattr(serializer, "get_schema_operation_parameters"):
                    operation["parameters"] = serializer.get_schema_operation_parameters(
                        operation["operationId"], operation.get("parameters", [])
                    )

            return operation

        def _get_parameters(self) -> list[_SchemaType]:
            parameters = super()._get_parameters()

            # Sort all parameters alphabetically, except path parameters.
            parameters = sorted(parameters, key=lambda x: x["in"] if x["in"] == "path" else f"{x['in']}_{x['name']}")

            return parameters

        def _map_basic_serializer(self, serializer, direction):
            schema = super()._map_basic_serializer(serializer, direction)
            if direction == "response":
                self._add_expandable_fields(force_instance(serializer), schema)
            return schema

        def _add_expandable_fields(self, serializer, schema):
            """
            Add each ``Meta.expandable_fields`` entry that has no declared field as an optional property.

            drf-spectacular reads only declared fields, and flex-fields adds an expandable field only when a
            request names it in the expand parameter. A ``SerializerMethodField`` entry takes its type from the
            method, through ``extend_schema_field`` or its return annotation. A serializer entry references that
            serializer's component, as a list when its options set ``many``.

            An entry that shares its name with a declared field replaces that field's value when expanded, such
            as a primary key becoming the related object. The declared field documents the unexpanded value, and
            this leaves it as it is.
            """
            expandable_fields = getattr(getattr(serializer, "Meta", None), "expandable_fields", None) or {}
            properties = schema.setdefault("properties", {})
            expand_param = settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]
            for name, definition in expandable_fields.items():
                if name in properties:
                    continue
                field_class, options = unwrap_expandable_field(definition)
                if isinstance(field_class, str):
                    field_class = serializer._get_serializer_class_from_lazy_string(field_class)
                if not isinstance(field_class, type):
                    continue
                if issubclass(field_class, serializers.SerializerMethodField):
                    field = field_class()
                elif issubclass(field_class, serializers.BaseSerializer):
                    field = field_class(many=options.get("many", False), read_only=True)
                else:
                    continue
                field.bind(name, serializer)
                field_schema = self._map_serializer_field(field, "response")
                if field_schema is None:
                    continue
                field_schema = safe_ref(field_schema)
                field_schema.setdefault("description", f"Present when the `{expand_param}` query parameter names it.")
                properties[name] = field_schema

        def resolve_serializer(
            self, serializer: _SerializerType, direction: Direction, bypass_extensions=False
        ) -> ResolvedComponent:
            resolved_serializer = super().resolve_serializer(serializer, direction, bypass_extensions=bypass_extensions)

            # Make app_label and model consistent in all cases.  Some components display things differently than others.
            if getattr(resolved_serializer, "schema", None) and "properties" in resolved_serializer.schema:
                for name, prop in resolved_serializer.schema["properties"].items():
                    match name:
                        case "app_label":
                            prop["example"] = "store"
                            prop["maxLength"] = 100
                            prop["pattern"] = "^[a-zA-Z0-9_]+$"
                            prop["title"] = "django app name"

                        case "model":
                            prop["example"] = "product"
                            prop["maxLength"] = 100
                            prop["pattern"] = "^[a-zA-Z0-9_]+$"
                            prop["title"] = "model class name"

            return resolved_serializer


def route_path(path):
    """
    Return ``path`` from its VUEDA app segment on, such as ``/vueda.info/model_info/``.

    Schema customizations match on this form, so they apply under whatever prefix the project mounts
    the API at (``/routes/`` by convention, nothing in the docs build).
    """
    index = path.find("/vueda.")
    return path[index:] if index != -1 else path


def get_components_by_ref(components, ref_strings):
    """
    Return a deep copy of each component schema in ``components`` named by ``ref_strings``, keyed by ref
    string.

    Each ref string ends in ``/<component type>/<component name>``, as in ``#/components/schemas/Cart``.
    """
    results = {}

    for ref_string in ref_strings:
        _, ref_type, ref_name = ref_string.rsplit("/", 2)

        for component in components.values():
            if component.type == ref_type and component.name == ref_name:
                results[ref_string] = copy.deepcopy(component.schema)

    return results


def recursive_replace_refs(data, refs_schema):
    """
    Replace each ``$ref`` in ``data`` that names a schema in ``refs_schema`` with that schema's keys, in
    place, descending into nested dicts but not lists.
    """
    for key, value in tuple(data.items()):
        if key == "$ref" and value in refs_schema:
            schema = refs_schema[value]
            data.update(schema)
            data.pop(key)

        if isinstance(value, dict):
            # Make sure we pass the non tupled data value, so it replaces in the data.
            recursive_replace_refs(data[key], refs_schema)


def replace_refs_with_schema(components, data, component_ref_strings):
    """
    Inline the component schemas named by ``component_ref_strings`` wherever ``data`` refers to them by
    ``$ref``, editing ``data`` in place.

    Refs between those components are inlined first, so the copied schemas are self-contained.
    """
    refs_schema = get_components_by_ref(components, component_ref_strings)

    for item in refs_schema.values():
        recursive_replace_refs(item, refs_schema)

    recursive_replace_refs(data, refs_schema)
