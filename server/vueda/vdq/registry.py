"""
Email categories and registered emails, which decide who may read the content of a VDQ queue item and for how long.

A queue item's content is the email's ``text`` and ``html``, an SMS's ``body``, and the email's attachments. Listing or
reading a queue item shows its sender, receiver, subject, category, state, and times. The content is shown only to a
user who holds the permission of the item's category and passes the category's policy, and only until the item's
content expires.

VUEDA registers two categories and the emails that it sends itself, in ``VdqConfig.ready()``:

- ``standard``: ordinary emails. Its content permission is ``vueda_vdq.read_standard_content``. A project registers
  each ordinary email's code in this category, so that the permission shows it.
- ``security``: emails that carry a secret, such as a password reset link or a sign-in code. Its content permission
  is ``vueda_vdq.read_security_content``. A user with that permission can read another user's reset link, so it
  equals the ability to take over any account. Grant it only to roles that may already change any user's password.

A project registers its own categories and emails with the same functions, from its own ``AppConfig.ready()``. To
move one of VUEDA's emails into a project category, call ``override_email_category``. A message with a code that is not
registered, or with no code, is in the ``security`` category: a missing registration then hides an ordinary message
instead of exposing a secret.
"""

from __future__ import annotations


__all__ = (
    "SECURITY_CATEGORY",
    "STANDARD_CATEGORY",
    "EmailCategory",
    "RegisteredEmail",
    "content_expires_at",
    "email_category_name",
    "email_category_overrides",
    "get_email_category",
    "get_registered_email",
    "may_read_content",
    "override_email_category",
    "register_email",
    "register_email_category",
    "registered_email_categories",
    "registered_emails",
)

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta
from typing import TYPE_CHECKING
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone


if TYPE_CHECKING:
    from vueda.vdq.models import QueueItem


STANDARD_CATEGORY = "standard"
SECURITY_CATEGORY = "security"

ContentPolicy = Callable[[Any, "QueueItem"], bool]
ExpiresAfter = timedelta | Callable[[], timedelta] | None


@dataclass(frozen=True)
class EmailCategory:
    """
    A category of emails and the rule for reading their content.

    ``content_permission`` is a Django permission name such as ``"vueda_vdq.read_standard_content"``. A user must hold
    it to read the content of an item in this category. ``content_policy``, when set, is a callable that takes the
    user and the queue item. It returns whether that user may read that item's content, on top of the permission.
    """

    name: str
    content_permission: str
    content_policy: ContentPolicy | None = None


@dataclass(frozen=True)
class RegisteredEmail:
    """
    An email that is registered under its ``code``.

    ``category`` names the email's category as registered. An override from ``override_email_category`` is not
    applied here: ``email_category_name`` applies it. ``content_expires_after`` is how long the content stays
    readable after the email is queued. It is a ``timedelta``, or a callable that returns one, so that the value can
    follow a setting. ``None`` means that the content does not expire.
    """

    code: str
    category: str
    content_expires_after: ExpiresAfter = None


_categories: dict[str, EmailCategory] = {}
_emails: dict[str, RegisteredEmail] = {}
_overrides: dict[str, str] = {}


def register_email_category(name: str, *, content_permission: str, content_policy: ContentPolicy | None = None):
    """
    Register an email category.

    Raises ``ImproperlyConfigured`` when ``name`` is already registered with a different permission or policy.
    VUEDA registers ``standard`` and ``security`` itself, so a project cannot change either one. Registering the same
    category again with the same values does nothing, because Django runs ``AppConfig.ready()`` again when it reloads
    its app registry. Pass a module-level function as ``content_policy``, so that the values compare equal.
    """
    category = EmailCategory(name, content_permission, content_policy)
    if name in _categories and _categories[name] != category:
        raise ImproperlyConfigured(f"The VDQ email category {name!r} is already registered with other values.")
    _categories[name] = category


def register_email(code: str, *, category: str, content_expires_after: ExpiresAfter = None):
    """
    Register the email that ``code`` names, in ``category``.

    ``code`` is the value that ``add_email`` and ``add_sms`` receive as ``email_code``. VUEDA's own emails use the
    codes of ``DefaultUserAdapter.template_prefix_mapping``. An email that carries a secret, such as a link or a code,
    should set ``content_expires_after`` to the secret's lifetime, so that its content is not readable once the
    secret has expired.

    Raises ``ImproperlyConfigured`` when ``code`` is already registered with different values. To move a registered
    email into another category, call ``override_email_category``. Registering the same email again with the same
    values does nothing. Pass a ``timedelta`` or a module-level function as ``content_expires_after``, so that the
    values compare equal. The ``check`` command reports a category that is not registered.
    """
    email = RegisteredEmail(code, category, content_expires_after)
    if code in _emails and _emails[code] != email:
        raise ImproperlyConfigured(
            f"The VDQ email {code!r} is already registered with other values. "
            "Call override_email_category() to change its category."
        )
    _emails[code] = email


def override_email_category(code: str, category: str):
    """
    Move the registered email that ``code`` names into ``category``.

    The override changes only the category. The email keeps the ``content_expires_after`` that it was registered with.
    It applies whichever app registers the email or calls this function first.

    Raises ``ImproperlyConfigured`` when ``code`` already has an override to a different category. Overriding it to
    the same category again does nothing. The ``check`` command reports an override for an email code or a category
    that is not registered.
    """
    if code in _overrides and _overrides[code] != category:
        raise ImproperlyConfigured(
            f"The VDQ email {code!r} already has its category overridden to {_overrides[code]!r}."
        )
    _overrides[code] = category


def registered_email_categories() -> dict[str, EmailCategory]:
    """Return a copy of the registered categories, keyed by name."""
    return dict(_categories)


def registered_emails() -> dict[str, RegisteredEmail]:
    """Return a copy of the registered emails, keyed by code, with the categories that they were registered with."""
    return dict(_emails)


def email_category_overrides() -> dict[str, str]:
    """Return a copy of the category overrides, keyed by email code."""
    return dict(_overrides)


def get_email_category(name: str) -> EmailCategory | None:
    """Return the category registered as ``name``. Returns ``None`` when no category has that name."""
    return _categories.get(name)


def get_registered_email(code: str) -> RegisteredEmail | None:
    """Return the email registered as ``code``. Returns ``None`` when no email has that code."""
    return _emails.get(code)


def email_category_name(code: str) -> str:
    """
    Return the name of the category for the email that ``code`` names.

    An override wins over the registered category. An email code that is not registered, including an empty code, is
    in the ``security`` category, because VDQ cannot tell whether the message carries a secret.
    """
    if code in _overrides:
        return _overrides[code]
    email = _emails.get(code)
    if email is None:
        return SECURITY_CATEGORY
    return email.category


def content_expires_at(code: str, queued: datetime | None = None) -> datetime | None:
    """
    Return when the content of an email that ``code`` names, queued at ``queued``, stops being readable.

    ``queued`` defaults to now. Returns ``None`` when the email is not registered, or is registered without
    ``content_expires_after``.
    """
    email = _emails.get(code)
    if email is None or email.content_expires_after is None:
        return None
    expires_after = email.content_expires_after
    if callable(expires_after):
        expires_after = expires_after()
    if queued is None:
        queued = timezone.now()
    return queued + expires_after


def may_read_content(user, queue_item: QueueItem) -> bool:
    """
    Return whether ``user`` may read the content of ``queue_item``.

    The content is readable when all of these hold:

    - the item's category is registered;
    - the item's content has not expired;
    - ``user`` holds the category's content permission; and
    - the category has no policy, or its policy allows ``user``.

    An item whose category is not registered shows no content to anyone.
    """
    category = _categories.get(queue_item.category)
    if category is None:
        return False
    if queue_item.content_expired():
        return False
    if user is None or not user.has_perm(category.content_permission):
        return False
    return category.content_policy is None or bool(category.content_policy(user, queue_item))
