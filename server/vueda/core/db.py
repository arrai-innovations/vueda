"""PostgreSQL helpers: an array expression for ORM annotations, and a test for retryable database errors."""

__all__ = ("Array",)

from django.db import OperationalError
from django.db.models import Func
from psycopg import errors


# The errors that come from other transactions rather than from the failed transaction's own statements.
_RETRYABLE_ERRORS = (errors.SerializationFailure, errors.LockNotAvailable, errors.DeadlockDetected)


class Array(Func):
    template = "%(function)s[%(expressions)s]"
    function = "ARRAY"


def _is_retryable_database_error(exc):
    """
    Return whether a new transaction can succeed where the transaction that raised ``exc`` failed.

    That holds for a serialization failure, a lock timeout, and a deadlock. Each one comes from other transactions,
    and a new transaction takes a fresh snapshot.
    """
    return isinstance(exc, OperationalError) and isinstance(exc.__cause__, _RETRYABLE_ERRORS)
