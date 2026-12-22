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
)

from http import HTTPStatus

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import models
from django.http import Http404
from rest_flex_fields2.config import WILDCARD_VALUES
from rest_framework import exceptions
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.utils.field_mapping import ClassLookupDict
from rest_framework.views import APIView

from vueda.core.exceptions import exception_summary
from vueda.core.models import BaseModelMeta
from vueda.core.utils import unwrap_expandable_field
from vueda.info.registration import viewset_lookup_url_kwarg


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


@conditional_extend_schema_field_decorator(conditional_open_api_types().PASSWORD)
class PasswordInputField(serializers.CharField):
    """A string with the OpenAPI ``password`` format, so a documentation page can mask the value."""


# The serializer field that documents each kind of form field on an allauth input class. The lookup follows the form
# field's base classes, so a field that is not listed is documented as a string.
INPUT_FIELD_SERIALIZER_FIELDS = ClassLookupDict(
    {
        forms.Field: serializers.CharField,
        forms.BooleanField: serializers.BooleanField,
        forms.EmailField: serializers.EmailField,
        forms.IntegerField: serializers.IntegerField,
        forms.FloatField: serializers.FloatField,
        forms.DecimalField: serializers.DecimalField,
        forms.JSONField: serializers.JSONField,
    }
)


# Descriptions for the credentials that allauth's input classes accept. The form fields' own help text is HTML for
# allauth's web forms, so the document does not use it.
INPUT_FIELD_DESCRIPTIONS = {
    "code": "The code that confirms the second factor.",
    "email": "The email address that the user signs in with.",
    "password": "The user's password.",
    "phone": "The phone number that the user signs in with, in E.164 format.",
    "username": "The username that the user signs in with.",
}


def input_class_fields(input_class):
    """
    Return the form fields that an allauth headless ``input_class`` accepts, keyed by name.

    Some input classes change their fields when they are created. ``LoginInput`` keeps only the login methods that
    ``ACCOUNT_LOGIN_METHODS`` names, for example. This function therefore creates the form and reads its fields. An
    input class that needs a user gets an unsaved one, because no request exists when the document is built. When the
    form cannot be created that way, the function returns the fields that the class declares.
    """
    for kwargs in ({}, {"user": get_user_model()()}):
        try:
            return input_class(**kwargs).fields
        except Exception:  # An input class can need arguments that only a request supplies.
            continue
    return input_class.base_fields


class VuedaBaseAutoSchema:
    def get_request_serializer(self):
        """
        Describe the request body of an allauth headless view from its ``input_class``.

        allauth validates the body with that form and the view has no serializer, so drf-spectacular finds no body to
        document. The component takes its name from the view, such as ``AllAuthLoginRequest`` for
        ``AllAuthLoginView``, because allauth reuses input class names. A view that declares ``request`` through
        ``extend_schema`` keeps that declaration, and any other view keeps drf-spectacular's behavior.
        """
        input_class = getattr(self.view, "input_class", None)
        if isinstance(input_class, dict):
            input_class = input_class.get(self.method)
            if input_class is None:
                return None
        if not (isinstance(input_class, type) and issubclass(input_class, forms.BaseForm)):
            return super().get_request_serializer()

        fields = {}
        for name, form_field in input_class_fields(input_class).items():
            field_class = PasswordInputField if name == "password" else INPUT_FIELD_SERIALIZER_FIELDS[form_field]
            kwargs = {"required": form_field.required}
            if form_field.label:
                kwargs["label"] = form_field.label
            if name in INPUT_FIELD_DESCRIPTIONS:
                kwargs["help_text"] = INPUT_FIELD_DESCRIPTIONS[name]
            if issubclass(field_class, serializers.DecimalField):
                kwargs |= {"max_digits": form_field.max_digits, "decimal_places": form_field.decimal_places}
            fields[name] = field_class(**kwargs)
        if not fields:
            return None
        name = f"{self.view.__class__.__name__.removesuffix('View')}Request"
        return conditional_inline_serializer(name, fields=fields)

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

        # drf-spectacular reads the type of a lookup value from the model only when the route uses DRF's
        # default pattern. ObjectLookupViewSetMixin's default also accepts any value, so describe it as
        # DRF's. Otherwise an integer or UUID key would be documented as a string.
        lookup_group = f"(?P<{viewset_lookup_url_kwarg(self.view)}>"
        self.path_regex = self.path_regex.replace(f"{lookup_group}[^/]+)", f"{lookup_group}[^/.]+)")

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

    def _get_examples(self, serializer, direction, media_type, status_code=None, extras=None):
        """
        Give each example of a paginated list response the envelope that the paginator sends.

        The example's value is the list of items, as in ``value=[first, second]`` or ``value=[]``. A value
        that is not a list counts as one item. That is the form of an example that a serializer or a whole
        viewset declares, which drf-spectacular reuses for both the list and the retrieve action. An item
        that is itself a list needs the list-of-items form, as in ``value=[[1, 2]]``, because a bare list
        is read as several items.

        drf-spectacular wraps the value in an envelope built from fixed sample numbers. When the view's
        paginator has ``get_example_response``, this method replaces that envelope with the one that the
        paginator sends for those items, so the counts match the items. Any other paginator keeps
        drf-spectacular's envelope, and its ``results`` holds the items. A view without a paginator gets
        the list of items itself.
        """
        examples = super()._get_examples(serializer, direction, media_type, status_code, extras)

        if not (
            direction == "response"
            and status_code
            and "200" <= status_code < "300"
            and self._is_list_view(serializer)
            and get_override(serializer, "many") is not False
        ):
            return examples

        paginator = self._get_paginator()
        # drf-spectacular's build_listed_example_value puts the value, as written, into a list as its only item
        # when the view has no paginator, or when the paginator's schema method returns the schema it is given.
        sentinel = object()
        wrapped_in_list = paginator is None or paginator.get_paginated_response_schema(sentinel) is sentinel
        envelope_keys = set()
        builds_body = False
        if not wrapped_in_list:
            envelope_keys = set(paginator.get_paginated_response_schema({}).get("properties", {}))
            # A paginator whose get_example_response keys differ from its schema's keeps drf-spectacular's
            # envelope. That covers a paginator without get_example_response, and a subclass that changes the
            # envelope's keys in its schema without overriding get_example_response.
            builds_body = (
                hasattr(paginator, "get_example_response") and set(paginator.get_example_response([])) == envelope_keys
            )

        for example in examples.values():
            # An example that points to an external value has no value of its own to rewrite. OpenAPI does not
            # allow both, and drf-spectacular can leave out the value key.
            if "value" not in example or "externalValue" in example:
                continue
            wrapped = example["value"]

            # A list of items then sits inside drf-spectacular's list. A value that is not a list is one item already.
            if wrapped_in_list:
                if isinstance(wrapped, list) and len(wrapped) == 1 and isinstance(wrapped[0], list):
                    example["value"] = wrapped[0]
                continue

            # Otherwise drf-spectacular put the value, as written, into results as its only item. When the
            # paginator's schema lacks an example value for one of its keys, drf-spectacular leaves the value
            # unwrapped, so there is nothing to replace. An unwrapped value can have a results key of its own, so
            # the check compares the keys with the envelope's.
            if not (
                isinstance(wrapped, dict)
                and set(wrapped) == envelope_keys
                and isinstance(wrapped.get("results"), list)
                and len(wrapped["results"]) == 1
            ):
                continue
            value = wrapped["results"][0]
            items = value if isinstance(value, list) else [value]
            example["value"] = paginator.get_example_response(items) if builds_body else {**wrapped, "results": items}

        return examples

    def _get_response_bodies(self, direction="response"):
        bodies = super()._get_response_bodies(direction)

        # Start every response description with the status phrase, such as "Not Found", so a reader who does not
        # know the code can see what it means. A description that the action declares follows as its own paragraph.
        for status_code, body in bodies.items():
            try:
                phrase = HTTPStatus(int(status_code)).phrase
            except ValueError:  # A status code that HTTPStatus does not name, such as 499, keeps its description.
                continue
            body["description"] = f"{phrase}\n\n{body['description']}" if body.get("description") else phrase

        return bodies


try:
    from drf_spectacular.drainage import get_override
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

            A to-one entry of a ``VuedaSerializer`` is either the related object or its primary key, because the
            response holds the key when the user may not list the row.
            """
            # vueda.core.serializers imports this module.
            from vueda.core.serializers import FlexFieldsWriteableNestedSerializerMixin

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
                description = f"Present when the `{expand_param}` query parameter names it."
                if (
                    isinstance(serializer, FlexFieldsWriteableNestedSerializerMixin)
                    and issubclass(field_class, serializers.BaseSerializer)
                    and not options.get("many", False)
                ):
                    # A VuedaSerializer's to-one expand returns the key of a row that the user may not list.
                    # `readOnly` and `nullable` describe the property, so they stay beside `oneOf`.
                    property_keys = {
                        key: field_schema.pop(key) for key in ("readOnly", "nullable") if key in field_schema
                    }
                    field_schema = {"oneOf": [field_schema, {"type": "integer"}, {"type": "string"}], **property_keys}
                    description += " Holds the row's primary key when the user may not list the row."
                field_schema.setdefault("description", description)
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
