"""Custom exception handler and validation error classes."""

__all__ = (
    "ACKNOWLEDGE_WARNINGS_HEADER",
    "BadRequestException",
    "ConfirmationRequired",
    "ReauthenticationRequired",
    "VuedaValidationError",
    "compute_warnings_digest",
    "debug_stack_exception_handler",
    "exception_summary",
    "gate_warnings",
    "page_not_found",
)

import hashlib
import json
import logging
from http import HTTPStatus
from traceback import format_exception
from traceback import format_exception_only
from traceback import format_tb

import sentry_sdk
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import JsonResponse
from django.utils.encoding import force_str
from rest_framework.exceptions import APIException
from rest_framework.exceptions import ErrorDetail
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.status import HTTP_400_BAD_REQUEST
from rest_framework.status import HTTP_404_NOT_FOUND
from rest_framework.status import HTTP_409_CONFLICT
from rest_framework.utils.serializer_helpers import ReturnDict
from rest_framework.utils.serializer_helpers import ReturnList
from rest_framework.views import exception_handler
from rest_framework.views import set_rollback
from sentry_sdk.utils import event_from_exception


logger = logging.getLogger(__name__)
django_requests_logger = logging.getLogger("django.request")

ACKNOWLEDGE_WARNINGS_HEADER = "Acknowledge-Warnings"
"""Request header carrying the warnings digest the client acknowledges."""


def exception_summary(exc):
    """
    Return the ``serverStack`` value that an error response carries when ``DEBUG`` is off.

    The value is the exception's class path and message on one line, followed by a newline. It
    holds no traceback frames. When ``DEBUG`` or the ``IN_TESTS`` setting is on, the response
    carries the full traceback instead. The exception need not have been raised.
    """
    return "".join(format_exception_only(type(exc), exc))


def debug_stack_exception_handler(exc, context):
    """
    Custom exception handler which adds the exception class name to the response.

    An exception that DRF's ``exception_handler`` does not handle becomes a 500 response. The
    handler sends Sentry each exception that gets a 5xx response, which includes an ``APIException``
    whose status is 500 or higher. Because the handler answers it, the exception never
    reaches Django's ``got_request_exception`` signal, which is what Sentry's Django integration
    reports from. The event uses the same mechanism as that integration, so Sentry shows it as
    unhandled, as it shows a 500 from a plain Django view. The handler sends no event for an
    exception that DRF answers with a 4xx response.

    Every response built here is an error or a withheld write, so the request's atomic block is
    marked for rollback first. DRF's own handler does this only for the exceptions it handles;
    without it, ``ATOMIC_REQUESTS`` would commit writes made before an unhandled exception or a
    ``ConfirmationRequired``.
    """
    set_rollback()

    if isinstance(exc, ConfirmationRequired):
        # An expected control-flow response, not an error: the request is valid but carries
        # unacknowledged advisory warnings. Return it directly so it skips the logging and the
        # serverStack augmentation below.
        # The gate's own keys come last, so an extra key cannot replace them.
        return Response(
            {**exc.extra, "confirmation_required": True, "digest": exc.digest, "warnings": exc.warnings},
            status=exc.status_code,
        )

    if isinstance(exc, ReauthenticationRequired):
        # Expected control flow, as above: the user must confirm their identity, then send the request again.
        # The body matches the response of ``recent_auth_required``, so the client reads both the same way.
        return Response({"detail": exc.detail}, status=exc.status_code)

    # switched to ValidationError, because rest flex fields raises ValidationError("Expansion depth exceeded")
    if isinstance(exc, ValidationError) and isinstance(exc.detail, list):
        # VuedaValidationErrors raise as a list are non-field errors
        exc.detail = {api_settings.NON_FIELD_ERRORS_KEY: exc.detail}

    response = exception_handler(exc, context)
    if response is None:
        # the exception was not handled by the default exception handler
        response = Response(
            {"detail": "Internal server error."},
            status=HTTPStatus.INTERNAL_SERVER_ERROR,
        )
    if response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
        # DRF answers a bare APIException with a 500 itself, so check the status, not the None result.
        _capture_unhandled_exception(exc)

    # The rest frameworks exception_handler doesn't handle ImpropertyConfigured errors, even though they
    # raise them internally in a number of places, so this adds them to the response as the client expects.
    if isinstance(exc, ImproperlyConfigured):
        message = exc.args[0]
        if not isinstance(message, list):
            message = [message]
        response.data = {"detail": message}

    if hasattr(exc, "__traceback__") and format_tb(exc.__traceback__):
        # Calling logging.exception() when there is no traceback, is what causes None in the logs.
        django_requests_logger.exception("Exception in DRF view", extra={"request": context["request"]})
    else:
        django_requests_logger.error("Exception in DRF view", extra={"request": context["request"]})

    if settings.DEBUG or getattr(settings, "IN_TESTS", False):
        response.data["serverStack"] = "".join(format_exception(type(exc), exc, exc.__traceback__))
    else:
        response.data["serverStack"] = exception_summary(exc)
    return response


def _capture_unhandled_exception(exc):
    """Send ``exc`` to Sentry as an unhandled exception. Does nothing when no Sentry client is active."""
    client = sentry_sdk.get_client()
    if not client.is_active():
        return
    event, hint = event_from_exception(
        exc, client_options=client.options, mechanism={"type": "django", "handled": False}
    )
    sentry_sdk.capture_event(event, hint=hint)


class ReauthenticationRequired(APIException):
    """
    Raised when a request needs a recent reauthentication that the user has not done.

    ``debug_stack_exception_handler`` answers it with ``401`` and ``{"detail": "Reauthentication required"}``,
    the response of ``vueda.core.decorators.recent_auth_required``. ``WhoIsSerializer`` reports the flow that the
    user owes as ``auth_pending_flow``, so the client can ask for it and send the request again. The handler marks
    the request's atomic block for rollback, so nothing that the request wrote before it is kept.
    """

    status_code = HTTPStatus.UNAUTHORIZED
    default_detail = "Reauthentication required"
    default_code = "reauthentication_required"


class BadRequestException(APIException):
    status_code = HTTP_400_BAD_REQUEST
    default_detail = "There was a problem with your request."
    default_code = "bad_request"


def compute_warnings_digest(warnings):
    """
    Return a short, stable digest of a warnings mapping.

    The digest is order-independent (keys are sorted) so that the same set of warnings always hashes
    to the same value. The client echoes this digest back in the acknowledgement header; the gate is
    only bypassed on an exact match, so a changed warning set produces a different digest and the
    user is re-prompted instead of silently committing past warnings they never saw.
    """
    canonical = json.dumps(warnings, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


class ConfirmationRequired(APIException):
    """
    Raised when a create/update is valid but produced advisory warnings that have not yet been
    acknowledged. Withholds the write and asks the client to confirm. See ``WarningConfirmationMixin``.
    """

    status_code = HTTP_409_CONFLICT
    default_detail = "This change has warnings that require confirmation."
    default_code = "confirmation_required"

    def __init__(self, warnings, digest, detail=None, code=None, extra=None):
        super().__init__(detail=detail, code=code)
        self.warnings = warnings
        self.digest = digest
        self.extra = extra or {}


def gate_warnings(request, warnings, extra=None):
    """
    Withhold a write behind an explicit confirmation when ``warnings`` is non-empty.

    ``warnings`` must be one of two shapes, chosen by the request path: the aggregate
    ``{field: [messages]}`` mapping for a single-object (detail) request, or no natural object to
    attribute a warning to at all, or the per-object ``{object_id: {field: [messages]}}`` mapping,
    one entry per warned object keyed by :func:`~vueda.core.utils.serialized_pk`, for a bulk request. Use
    ``"non_field_errors"`` for a warning not tied to a field.

    This gate only checks ``warnings`` for truthiness and digests it as opaque JSON — it does not
    itself validate the shape — but a custom caller that returns the aggregate shape for a bulk
    request breaks ``ModelActionForm``'s client-side object attribution: it groups a bulk action's
    warnings into one display group per object id, and only falls back to a single unkeyed group
    for a single-object action.

    When ``warnings`` is falsy this returns immediately. Otherwise the digest from
    ``compute_warnings_digest`` is compared against the request's ``Acknowledge-Warnings`` header:
    a match means the client has already shown these exact warnings to the user and they
    confirmed, so the caller may proceed; anything else raises ``ConfirmationRequired`` (HTTP 409
    with the warnings and digest), and the client re-submits with the digest once the user
    confirms.

    ``extra`` holds more keys for the 409 body, such as the context that a confirmation page shows
    beside the warnings. The digest covers only ``warnings``. An extra key cannot replace
    ``confirmation_required``, ``digest``, or ``warnings``.

    Call this from a custom action body after ``serializer.is_valid(raise_exception=True)`` (so
    blocking validation errors surface as a 400 before the 409) and before any write or side
    effect. ``WarningConfirmationMixin`` and the ``@action(confirm=True)`` mode route through this
    same gate.
    """
    if not warnings:
        return
    digest = compute_warnings_digest(warnings)
    if request.headers.get(ACKNOWLEDGE_WARNINGS_HEADER, "") != digest:
        raise ConfirmationRequired(warnings, digest, extra=extra)


def page_not_found(request, exception, *args, **kwargs):
    """
    Return a JSON 404 response with ``{"detail": "Not found."}``. Set it as ``handler404`` in the root
    URLconf.
    """
    return JsonResponse({"detail": "Not found."}, status=HTTP_404_NOT_FOUND)


def _get_error_details(data, default_code=None):
    """
    Descend into a nested data structure, forcing any
    lazy translation strings or strings into `ErrorDetail`.
    """
    if isinstance(data, VuedaValidationError):
        detail = data.detail
        # Don't double up lists
        if not isinstance(detail, list):
            return force_str([detail])
        return force_str(detail)

    if isinstance(data, (list, tuple)):
        ret = []
        for item in data:
            if isinstance(item, VuedaValidationError):
                ret.append(_get_error_details(item, item.code))
            else:
                ret.append(_get_error_details(item, default_code))
        if isinstance(data, ReturnList):
            return ReturnList(ret, serializer=data.serializer)

        return ret

    elif isinstance(data, dict):
        ret = {key: _get_error_details(value, default_code) for key, value in data.items()}
        if isinstance(data, ReturnDict):
            return ReturnDict(ret, serializer=data.serializer)

        return ret

    text = force_str(data)
    code = getattr(data, "code", default_code)
    return ErrorDetail(text, code)


class VuedaValidationError(ValidationError):
    default_type = "error"

    def __init__(self, detail=None, code=None):
        if detail is None:
            detail = self.default_detail

        if code is None:
            code = self.default_code

        self.code = code
        error_details = _get_error_details(detail, code)

        # If the value is a list, tuple or dict, we don't want another list.
        if not isinstance(error_details, (list, tuple, dict)):
            self.detail = [error_details]
        else:
            self.detail = error_details
