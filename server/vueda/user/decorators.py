"""View decorators for user authentication concerns."""

__all__ = ("ensure_csrf_token",)

from functools import wraps

from django.conf import settings
from django.middleware.csrf import get_token


def ensure_csrf_token(view_or_class):
    """
    Wrap a view function or class-based view so that a GET request sets the CSRF cookie.

    The cookie is set for anonymous visitors too. The sign-in routes check the CSRF token, so a visitor who has
    not signed in needs the cookie before their first sign-in request.
    """

    def _add_csrf_token(request):
        if "django.middleware.csrf.CsrfViewMiddleware" in settings.MIDDLEWARE and request.method == "GET":
            get_token(request)

    if isinstance(view_or_class, type):
        original_dispatch = view_or_class.dispatch

        @wraps(original_dispatch)
        def new_dispatch(self, request, *args, **kwargs):
            _add_csrf_token(request)
            return original_dispatch(self, request, *args, **kwargs)

        view_or_class.dispatch = new_dispatch
        return view_or_class

    @wraps(view_or_class)
    def wrapped_view(request, *args, **kwargs):
        _add_csrf_token(request)
        return view_or_class(request, *args, **kwargs)

    return wrapped_view
