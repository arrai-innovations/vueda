"""Shared utilities for template rendering, system user lookup, primary key text, and fake requests and views."""

__all__ = (
    "EXCLUDE_FIELDS_SETTING",
    "PERMIT_EXPANDS_SETTING",
    "SERIALIZER_CLASS_SETTING",
    "ActionView",
    "AvailableActionsRequest",
    "action_setting_name",
    "get_system_user",
    "implemented_builtin_actions",
    "render_template",
    "serialized_pk",
)

from string import Template
from typing import TYPE_CHECKING

import sentry_sdk
from rest_flex_fields2.config import WILDCARD_VALUES


if TYPE_CHECKING:
    from django.contrib.auth import get_user_model

    User = get_user_model()


def get_system_user() -> "User":
    """
    Return the user with ``is_system=True``. Workflow transitions fall back to this user when no acting
    user is known.

    Raises ``DoesNotExist`` when no system user exists.
    """
    from django.contrib.auth import get_user_model

    user_model = get_user_model()
    return user_model.objects.get(is_system=True)


BUILTIN_ACTIONS = ("list", "retrieve", "create", "update", "partial_update", "destroy")


PERMIT_EXPANDS_SETTING = "permit_{action}_expands"
"""The viewset attribute that lists the fields an action may expand, such as ``permit_retrieve_expands``."""

SERIALIZER_CLASS_SETTING = "{action}_serializer_class"
"""The viewset attribute that names an action's serializer class, such as ``update_serializer_class``."""

EXCLUDE_FIELDS_SETTING = "exclude_{action}_fields"
"""The serializer ``Meta`` attribute that lists the fields an action cannot set, such as ``exclude_create_fields``."""


def action_setting_name(template: str, action: str) -> str:
    """
    Return the name of the setting that ``template`` describes for ``action``.

    ``template`` is ``PERMIT_EXPANDS_SETTING``, ``SERIALIZER_CLASS_SETTING``, or ``EXCLUDE_FIELDS_SETTING``. Each
    action reads only the setting with its own name. A ``partial_update`` does not read the ``update`` setting.
    For example, ``action_setting_name(EXCLUDE_FIELDS_SETTING, "partial_update")`` returns
    ``"exclude_partial_update_fields"``.
    """
    return template.format(action=action)


def serialized_pk(instance) -> str:
    """
    Return the primary key of ``instance`` as the text that a serialized row holds.

    The client names each object by this text in a bulk request's ``pks`` body. Errors and warnings
    that name an object use it too, so the client can show each message beside its object. A
    composite primary key is its JSON array string, such as ``'["1", "42"]'``. Any other primary
    key is its string form, such as ``"4"``.
    """
    return instance._meta.pk.value_to_string(instance)


def implemented_builtin_actions(viewset) -> tuple[str, ...]:
    """
    The built-in CRUD actions ``viewset`` (a class or an instance) implements, in
    ``BUILTIN_ACTIONS`` order.

    Uses the test DRF's router applies when it routes a viewset (``hasattr(viewset, action)``),
    so action discovery offers exactly the built-in actions that have a route. A
    ``VuedaReadOnlyViewSet`` yields ``list`` and ``retrieve`` only.
    """
    return tuple(action for action in BUILTIN_ACTIONS if hasattr(viewset, action))


def render_template(text: str, tags: dict) -> str:
    """
    Replace tags in the body with their corresponding values from the tags dictionary.
    """
    template = Template(text)
    try:
        return template.substitute(**tags)
    except ValueError as exc:
        sentry_sdk.capture_exception(exc)
        return template.safe_substitute(**tags)


class AvailableActionsRequest:
    def __init__(self, *, method="GET", user=None, authenticators=(), successful_authenticator=()):
        self.authenticators = authenticators
        self.method = method
        self.successful_authenticator = successful_authenticator
        self.user = user


class ActionView:
    """
    Presents a fixed ``action`` to a permission check, delegating every other attribute
    (``get_queryset()`` included) to the wrapped view unchanged.

    A permission class reads ``view.action`` to decide which named permission a request needs --
    for example ``list`` versus ``read`` for two actions that both use ``GET``. Wrapping the view
    this way lets a caller check authorization for one specific action, independently of whatever
    action the surrounding response is actually for, without mutating the wrapped view's own
    ``action`` attribute. ``get_queryset()``, reached through this wrapper, still runs as a bound
    method of the wrapped view and reads that view's real ``action``, so it keeps building
    whatever queryset the actual request would have built.

    The wrapper presents the view that the router builds for ``action``. The router sets the
    ``@action`` init kwargs of an extra action, such as ``name`` and ``permission_classes``, as
    attributes of the view that serves it. ``attributes`` are those init kwargs for the action
    under test, and the check sees them in place of the wrapped view's own. When the wrapped view
    serves an extra action itself, the init kwargs of that action belong to its own route. The
    check reads each of them that ``attributes`` does not set from the wrapped view's class.

    :meth:`get_permissions` runs against this wrapper. It therefore reads ``permission_classes``
    and ``action`` as the routed view for ``action`` holds them.

    ``__class__`` reports the wrapped view's own class rather than ``ActionView`` itself, so
    ``isinstance(action_view, ViewSet)`` is true and a viewset method invoked unbound with this
    wrapper standing in for ``self`` can still reach its own base implementation through a bare,
    zero-argument ``super()`` call -- that call requires ``self`` to appear as an instance of the
    class defining the method, which this wrapper otherwise would not.
    :meth:`get_permissions` binds the class's ``get_permissions`` to this wrapper in that way, and
    :mod:`vueda.core.permissions` binds ``check_object_permissions`` to it. Delegation through
    ``__getattr__`` is what keeps that safe: a method reached that way still runs bound to the
    real view, so this spoof only ever affects the one direct ``isinstance`` check, never which
    object a nested call like ``get_queryset()`` actually runs against.
    """

    def __init__(self, view, action, **attributes):
        self._view = view
        self._class_attribute_names = frozenset(_served_action_init_kwargs(view)) - attributes.keys()
        self.action = action
        self.__dict__.update(attributes)

    def __getattr__(self, name):
        if name in self._class_attribute_names:
            return getattr(type(self._view), name)
        return getattr(self._view, name)

    @property
    def __class__(self):
        return type(self._view)

    def get_permissions(self):
        """Return the permission classes that the wrapped view's class selects for this wrapper's action."""
        return type(self._view).get_permissions(self)


def _served_action_init_kwargs(view):
    """
    Return the ``@action`` init kwargs of the extra action that ``view`` serves.

    The dict is empty when ``view`` serves a built-in action or no action.
    """
    get_extra_actions = getattr(type(view), "get_extra_actions", None)
    served_action = getattr(view, "action", None)
    if get_extra_actions is None or served_action is None:
        return {}
    for extra_action in get_extra_actions():
        if served_action in extra_action.mapping.values():
            return extra_action.kwargs
    return {}


def sort_by_dot_count_alphabetically(value):
    return value.count("."), value


def unwrap_expandable_field(field_data):
    """
    Split one ``Meta.expandable_fields`` value into ``(field_serializer, expand_options)``.

    A value that is a tuple holds the serializer first and its options second. A tuple without options
    gets an empty dict. An empty tuple holds no serializer, so the serializer is ``None``. Any other value
    is the serializer itself, with an empty dict of options.
    """
    if isinstance(field_data, tuple):
        return (
            field_data[0] if field_data else None,
            field_data[1] if len(field_data) > 1 else {},
        )
    return field_data, {}


def names_in_expand_list(own_fields):
    """
    Return the first-level names in an expand's own field list, or ``None`` when the list allows every name.

    ``own_fields`` is the ``f`` list in the expand's ``Meta.expandable_fields`` options. An expand without a list,
    or with a wildcard in it, allows every name. A dotted name, such as ``group.name``, counts as ``group``.
    """
    wildcards = WILDCARD_VALUES or ()
    if not own_fields or any(value in wildcards for value in own_fields):
        return None
    return {value.split(".", 1)[0] for value in own_fields}


def expands_within_expand_list(own_fields, requested_expands, expandable_names):
    """
    Return the nested expands of an expanded object: the request's ``e`` names, kept within the expand's own field list.

    ``own_fields`` is the ``f`` list in the expand's ``Meta.expandable_fields`` options. ``requested_expands`` holds
    the request's names one level down, such as ``group`` for ``e=owner.group``. ``expandable_names`` holds the
    relations that the expanded object's serializer can expand.

    When the list allows every name, the request's names are returned unchanged. Otherwise, a wildcard means every
    expandable relation in the list, and a relation outside the list is left out.
    """
    listed_names = names_in_expand_list(own_fields)
    if listed_names is None:
        return requested_expands
    wildcards = WILDCARD_VALUES or ()
    expands = [value for value in requested_expands if value.split(".", 1)[0] in listed_names]
    if any(value in wildcards for value in requested_expands):
        expands.extend(name for name in expandable_names if name in listed_names and name not in expands)
    return expands


def fields_within_expand_list(own_fields, requested_fields):
    """
    Return the fields of an expanded object: the request's ``f`` names, kept within the expand's own field list.

    ``own_fields`` is the ``f`` list in the expand's ``Meta.expandable_fields`` options. ``requested_fields`` holds
    the request's names one level down, such as ``name`` for ``f=owner.name``. A dotted name, such as
    ``group.name``, belongs to the list when its first part does.

    The rules, in order:

    - Without request names, the whole list is returned. The result is empty when there is no own list.
    - Without an own list, or with a wildcard in it, the request's names are returned unchanged.
    - A wildcard in the request means the whole list. The request's other names that the list holds are kept
      with it, such as ``group.name`` for an expand of ``group``.
    - Named fields narrow the object within the list. A name outside the list is left out.
    - When the request names no field in the list, the whole list is returned. An empty field list would mean
      every field.
    """
    if not requested_fields:
        return list(own_fields or [])
    listed_names = names_in_expand_list(own_fields)
    if listed_names is None:
        return requested_fields
    wildcards = WILDCARD_VALUES or ()
    named_fields = [
        value for value in requested_fields if value not in wildcards and value.split(".", 1)[0] in listed_names
    ]
    if any(value in wildcards for value in requested_fields):
        return [*own_fields, *named_fields]
    return named_fields or list(own_fields)
