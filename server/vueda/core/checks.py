"""System checks validating VUEDA serializer configuration, model feature policy, and cache setup."""

import ast
import inspect

import rest_flex_fields2.serializers as flex_serializers
from django.conf import settings
from django.core.checks import Error
from django.core.checks import Warning as CheckWarning
from rest_framework.fields import Field
from rest_framework.serializers import BaseSerializer
from rest_framework.serializers import ListSerializer

from vueda.core.utils import unwrap_expandable_field


def _resolve_lazy_serializer_string(lazy_path):
    """Resolve a flex-fields lazy serializer string, using flex-fields' own resolver.

    Returns ``(resolved_class, None)`` on success, or ``(None, error_message)`` if the
    string does not resolve to an importable class.
    """
    resolver = flex_serializers.FlexFieldsSerializerMixin.__new__(flex_serializers.FlexFieldsSerializerMixin)
    try:
        return resolver._get_serializer_class_from_lazy_string(lazy_path), None
    except Exception as exc:  # flex-fields raises a bare Exception on failed resolution
        return None, str(exc)


def _validate_expandable_field(serializer_class, field_name, field_data):
    """Validate a single ``expandable_fields`` entry.

    Returns ``(errors, resolved_serializer)``. ``resolved_serializer`` is the class the
    entry ultimately points at (after unwrapping any tuple/lazy string), so the caller
    can recurse into it, or ``None`` if the entry is invalid.
    """
    errors = []

    if isinstance(field_data, list):
        errors.append(
            Error(
                f"{serializer_class.__name__}.Meta.expandable_fields[{field_name!r}] is a list.",
                hint="flex-fields only supports tuples for expandable_fields values, not lists.",
                obj=serializer_class,
                id="vueda_core.E001",
            )
        )
        return errors, None

    if isinstance(field_data, tuple) and len(field_data) != 2:  # noqa: PLR2004
        errors.append(
            Error(
                f"{serializer_class.__name__}.Meta.expandable_fields[{field_name!r}] is a {len(field_data)}-tuple.",
                hint="A tuple value must be exactly (Serializer/Field class or lazy string, options dict).",
                obj=serializer_class,
                id="vueda_core.E002",
            )
        )
        return errors, None

    field_serializer, expand_options = unwrap_expandable_field(field_data)

    if isinstance(field_data, tuple) and not isinstance(expand_options, dict):
        errors.append(
            Error(
                f"{serializer_class.__name__}.Meta.expandable_fields[{field_name!r}] has a "
                f"{type(expand_options).__name__} options value.",
                hint="A tuple value's second element must be a dict of flex-fields expand options.",
                obj=serializer_class,
                id="vueda_core.E005",
            )
        )
        return errors, None

    if isinstance(field_serializer, str):
        resolved, error = _resolve_lazy_serializer_string(field_serializer)
        if error:
            errors.append(
                Error(
                    f"{serializer_class.__name__}.Meta.expandable_fields[{field_name!r}] has an unresolvable "
                    f"serializer string {field_serializer!r}.",
                    hint=error,
                    obj=serializer_class,
                    id="vueda_core.E003",
                )
            )
            return errors, None
        field_serializer = resolved

    if not inspect.isclass(field_serializer):
        errors.append(
            Error(
                f"{serializer_class.__name__}.Meta.expandable_fields[{field_name!r}] is not a Serializer/Field "
                "class, tuple, or serializer string.",
                hint=(
                    "It must be a tuple of (Serializer/Field class or lazy string, options dict), or simply a "
                    "Serializer/Field class or lazy string."
                ),
                obj=serializer_class,
                id="vueda_core.E004",
            )
        )
        return errors, None

    if not issubclass(field_serializer, Field):
        errors.append(
            Error(
                f"{serializer_class.__name__}.Meta.expandable_fields[{field_name!r}] resolves to "
                f"{field_serializer.__name__!r}, which is not a Serializer/Field subclass.",
                hint=("The class must subclass rest_framework.serializers.Serializer or rest_framework.fields.Field."),
                obj=serializer_class,
                id="vueda_core.E006",
            )
        )
        return errors, None

    return errors, field_serializer


# First path segments that the VUEDA client reads from a row's related or calculated object instead of the row.
# The client's `unifiedGet` and `storeModelConfig` hold the same pair.
CLIENT_PATH_NAMESPACES = ("related", "calculated")


def _validate_expandable_field_name(serializer_class, field_name):
    """Report an expand named after a client path namespace, whose fields the client reads from another object."""
    if field_name not in CLIENT_PATH_NAMESPACES:
        return []
    return [
        Error(
            f"{serializer_class.__name__}.Meta.expandable_fields[{field_name!r}] uses a name that the VUEDA client "
            "reserves.",
            hint=(
                'The VUEDA client reads a path that starts with "related." or "calculated." from the row\'s related '
                "or calculated object, so the fields of this expand render blank. Rename the expand and the "
                "serializer field that it replaces. Set source= on the renamed field to keep reading the model field."
            ),
            obj=serializer_class,
            id="vueda_core.E022",
        )
    ]


def _iter_expandable_fields(serializer_class):
    """Yield ``(field_name, field_data)`` for each ``Meta.expandable_fields`` entry of ``serializer_class``."""
    meta = getattr(serializer_class, "Meta", None)
    expandable_fields = getattr(meta, "expandable_fields", {}) if meta else {}
    yield from expandable_fields.items()


def _iter_nested_serializer_fields(serializer_class):
    """Yield ``(field_name, child_serializer_class)`` for each declared field of ``serializer_class`` that is
    (or, for a ``many=True`` declaration, wraps via ``ListSerializer.child``) another serializer.

    Uses the class-level ``_declared_fields`` collected by ``SerializerMetaclass``, so nothing needs to be
    instantiated (and therefore no view needs to be in context) to inspect it.
    """
    for field_name, field in getattr(serializer_class, "_declared_fields", {}).items():
        target = field.child if isinstance(field, ListSerializer) else field
        if isinstance(target, BaseSerializer):
            yield field_name, type(target)


def _resolve_expandable_field_serializer_class(field_data):
    """Best-effort resolve an ``expandable_fields`` entry to its serializer class.

    Structural validity (tuple shape, resolvable strings, etc.) is ``check_expandable_fields_configuration``'s
    job; this simply returns ``None`` when the entry can't be resolved to a class, so the caller can skip it.
    """
    field_serializer, _expand_options = unwrap_expandable_field(field_data)

    if isinstance(field_serializer, str):
        field_serializer, _error = _resolve_lazy_serializer_string(field_serializer)

    if not inspect.isclass(field_serializer):
        return None

    return field_serializer


def _iter_routed_views():
    """Yield a ``(view_class, initkwargs, route)`` triple for each DRF view route in the URL conf.

    DRF's ``as_view()`` sets ``cls`` and ``initkwargs`` on the view function it returns, so this finds
    ViewSets registered with a router and DRF views such as ``UpdateAPIView`` routed with ``path()``. A
    plain Django view has no ``cls`` and is skipped. ``initkwargs`` holds the class attributes that
    ``as_view()`` overrides for the route. ``route`` joins the patterns that lead to the view, such as
    ``"erring/timesheets/<int:pk>/"``. A view routed more than once appears once per route.
    """
    from django.urls import URLPattern
    from django.urls import URLResolver
    from django.urls import get_resolver

    def walk(patterns, prefix):
        for pattern in patterns:
            route = prefix + str(pattern.pattern)
            if isinstance(pattern, URLPattern):
                view_class = getattr(pattern.callback, "cls", None)
                if view_class is not None:
                    yield view_class, getattr(pattern.callback, "initkwargs", None) or {}, route
            elif isinstance(pattern, URLResolver):
                yield from walk(pattern.url_patterns, route)

    yield from walk(get_resolver().url_patterns, "")


def _get_routed_view_serializers():
    """Return a ``(view_class, serializer_class, route)`` triple for each DRF view route in the URL conf.

    The serializer is the ``serializer_class`` passed to ``as_view()``. When none was passed, it is the
    view class's own ``serializer_class`` attribute. A route whose serializer is missing, or is not a
    class, such as a property, is skipped. ``_iter_routed_views`` describes which routes count.
    """
    triples = []
    for view_class, initkwargs, route in _iter_routed_views():
        serializer_class = initkwargs.get("serializer_class", getattr(view_class, "serializer_class", None))
        if inspect.isclass(serializer_class):
            triples.append((view_class, serializer_class, route))
    return triples


def _get_routed_serializer_classes():
    """Return the serializer class of each DRF view routed anywhere in the URL conf.

    Walking the resolved URL conf (rather than vueda.info's registry) means this covers any routed DRF
    view, not just ones registered with VUEDA's meta-info system -- the expandable_fields format being
    validated comes from rest_flex_fields2, not VUEDA. That includes a serializer passed to ``as_view()``,
    such as one that ``@action(serializer_class=...)`` sets for an extra action's route. A serializer appears
    once per route, and ``_get_seed_serializer_classes`` drops the repeats.
    """
    return [serializer_class for _view, serializer_class, _route in _get_routed_view_serializers()]


def _get_registered_serializer_classes():
    """Return the canonical serializer classes held in vueda.info's registry.

    Covers registrations made through both ``register()`` and ``register_serializer()``. A serializer
    registered for metadata alone has no route of its own, so walking the URL conf never reaches it.
    """
    from vueda.info.registration import get_all_registrations

    return [registration["serializer"] for registration in get_all_registrations().values()]


def _get_seed_serializer_classes():
    """Return the serializer classes graph traversal starts from.

    The seed is the union of routed DRF view serializers and vueda.info registrations, routed ones first,
    with duplicates dropped. A serializer that is both routed and registered appears once.
    """
    return list(dict.fromkeys([*_get_routed_serializer_classes(), *_get_registered_serializer_classes()]))


def _iter_serializer_graph(extra_seed=()):
    """Yield every serializer class reachable from the seed, and from ``extra_seed``, once each.

    Traversal follows declared nested serializer fields and ``Meta.expandable_fields`` entries. Both
    serializer system checks walk this one graph, so they cover the same serializers and cannot drift
    apart on discovery.
    """
    seen = set()
    pending = [*_get_seed_serializer_classes(), *extra_seed]

    while pending:
        serializer_class = pending.pop()
        if serializer_class in seen:
            continue
        seen.add(serializer_class)

        yield serializer_class

        for _field_name, child_serializer_class in _iter_nested_serializer_fields(serializer_class):
            if child_serializer_class not in seen:
                pending.append(child_serializer_class)

        for _field_name, field_data in _iter_expandable_fields(serializer_class):
            child_serializer_class = _resolve_expandable_field_serializer_class(field_data)
            if child_serializer_class is not None and child_serializer_class not in seen:
                pending.append(child_serializer_class)


_NO_PARENT_VALIDATE = object()
_CONTINUE = object()
_STOP = object()


def _is_super_call(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super"


def _reads_of_parent_validate(tree):
    """Yield each ``super(...)`` call whose ``validate`` the outermost function in ``tree`` reads.

    A read is ``<super call>.validate``, called or not, or ``getattr(<super call>, "validate")``. Calls inside a
    nested function, lambda, or class do not run as part of the override, so they are left out.
    """
    function_node = next(node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
    pending = list(ast.iter_child_nodes(function_node))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, ast.Attribute) and node.attr == "validate" and _is_super_call(node.value):
            yield node.value
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and len(node.args) >= 2  # noqa: PLR2004 - getattr(object, name)
            and _is_super_call(node.args[0])
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "validate"
        ):
            yield node.args[0]
        pending.extend(ast.iter_child_nodes(node))


def _final_name(node):
    """Return the last part of the name or dotted name ``node``, such as ``Parent`` for ``module.Parent``."""
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


_UNRESOLVED = object()


def _look_up(node, function):
    """Return the object that the name or dotted name ``node`` refers to inside ``function``.

    A plain name is looked up among the function's closure variables, then its module's globals. A dotted name
    looks up its first part the same way, then reads each attribute. The result is ``_UNRESOLVED`` when a part
    cannot be found. Reading an attribute can run code, so the caller catches any error.
    """
    if isinstance(node, ast.Attribute):
        owner = _look_up(node.value, function)
        return _UNRESOLVED if owner is _UNRESOLVED else getattr(owner, node.attr, _UNRESOLVED)
    if not isinstance(node, ast.Name):
        return _UNRESOLVED
    nonlocals = inspect.getclosurevars(function).nonlocals
    if node.id in nonlocals:
        return nonlocals[node.id]
    return function.__globals__.get(node.id, _UNRESOLVED)


def _names_class(node, function, cls):
    """Return whether the name or dotted name ``node`` in ``function`` refers to ``cls``.

    The name is looked up as an object first, so an import alias and a same-named class from another module are
    told apart. When the lookup fails, the last part of the name is compared with ``cls.__name__``.
    """
    found = _look_up(node, function)
    if found is _UNRESOLVED:
        return _final_name(node) == cls.__name__
    return found is cls


def _named_parent_classes(tree, function, mro):
    """Yield each class in ``mro`` that the outermost function in ``tree`` calls as ``SomeClass.validate(self, ...)``.

    ``SomeClass`` counts only when it refers to a class in ``mro``, so a call such as
    ``self.rules.validate(self, attrs)`` does not count. ``_names_class`` describes how the name is compared.
    """
    function_node = next(node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
    pending = list(ast.iter_child_nodes(function_node))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "validate"
            and isinstance(node.func.value, (ast.Name, ast.Attribute))
            and node.args
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id == "self"
        ):
            yield from (cls for cls in mro if _names_class(node.func.value, function, cls))
        pending.extend(ast.iter_child_nodes(node))


def _defining_class(cls):
    """Return the class whose ``validate`` ``cls.validate`` runs: the first class in ``cls``'s MRO that defines it."""
    return next((candidate for candidate in cls.__mro__ if "validate" in vars(candidate)), None)


def _parent_validate_step(function, owner, mro, next_definer):
    """Return how the ``validate`` override ``function`` reaches its parent.

    The result is ``_CONTINUE`` for a plain ``super().validate``, which continues the chain at the next class.
    ``super(OwnClass, self).validate``, which names the override's own class, is the same call.

    The result is ``_STOP`` when the override names a class that skips part of the chain, with
    ``super(SomeClass, self).validate`` or ``SomeClass.validate(self, ...)``, where ``SomeClass`` names a class in
    ``mro``. Such a skip is on purpose, so the check trusts it and reads no further. ``SomeClass.validate(self, ...)``
    or ``super(SomeClass, self).validate`` that runs ``next_definer``'s override, the one that the chain reaches
    next anyway, skips nothing, so it is ``_CONTINUE``.

    The result is ``_NO_PARENT_VALIDATE`` when the override reaches no parent. Reads of an unrelated ``validate``,
    such as ``jsonschema.validate``, count as neither.

    It is also ``_STOP`` when the check cannot tell what the override does: its source cannot be read or parsed,
    or the source is not the override itself, such as a wrapper from a decorator that does not use
    ``functools.wraps``. A check must never stop the server, so no error here escapes.
    """
    try:
        function = inspect.unwrap(function)
        if function.__name__ != "validate":
            return _STOP
        source = inspect.getsource(function)
        # Source from a class body keeps its indentation. Parsing it as the body of an `if` block accepts that
        # indentation, including a line at column 0 inside a multi-line string, which textwrap.dedent would not
        # remove.
        tree = ast.parse("if True:\n" + source if source[:1].isspace() else source)
        super_calls = list(_reads_of_parent_validate(tree))
        # super(OwnClass, self) is the old spelling of a plain super(): it skips nothing.
        if any(not call.args or _names_class(call.args[0], function, owner) for call in super_calls):
            return _CONTINUE
        named = list(_named_parent_classes(tree, function, mro))
        # Parent.validate(self, ...) that runs the very override that the chain reaches next skips nothing.
        if any(_defining_class(cls) is next_definer for cls in named):
            return _CONTINUE
        # So does super(Parent, self).validate when no class between the override and Parent defines validate.
        for call in super_calls:
            if call.args and (named_class := _look_up(call.args[0], function)) in mro:
                after = mro[mro.index(named_class) + 1 :]
                if next((cls for cls in after if "validate" in vars(cls)), None) is next_definer:
                    return _CONTINUE
        if super_calls or named:
            return _STOP
    except Exception:  # A system check must not stop the server.
        return _STOP
    return _NO_PARENT_VALIDATE


def _validate_override_that_skips_parent(serializer_class, stop_class):
    """Return the class on the ``validate`` chain of ``serializer_class`` whose override reaches no parent.

    The chain starts at the first class in the MRO that defines ``validate`` and follows each plain
    ``super().validate`` call to the next class that defines it, until it gets to ``stop_class``. It ends without
    a result at ``stop_class``, and at an override that names the class to continue from. The walk only moves
    forward through the MRO, so it always ends.
    """
    mro = serializer_class.__mro__
    if stop_class not in mro:
        return None
    stop_index = mro.index(stop_class)
    # The next definer can sit past stop_class, such as the mixin that defines VuedaSerializer's validate.
    definers = [cls for cls in mro if "validate" in vars(cls)]
    for position, owner in enumerate(definers):
        if mro.index(owner) >= stop_index:
            return None
        next_definer = definers[position + 1] if position + 1 < len(definers) else None
        step = _parent_validate_step(vars(owner)["validate"], owner, mro, next_definer)
        if step is _NO_PARENT_VALIDATE:
            return owner
        if step is _STOP:
            return None
    return None


def _per_action_serializer_classes():
    """Return each ``<action>_serializer_class`` of a routed view, such as ``create_serializer_class``.

    A value passed to ``as_view()`` for the route wins over the view class's attribute. Values that are not
    classes are skipped.
    """
    classes = []
    for view_class, initkwargs, _route in _iter_routed_views():
        names = {name for name in [*dir(view_class), *initkwargs] if name.endswith("_serializer_class")}
        names.discard("serializer_class")
        for name in sorted(names):
            value = initkwargs.get(name, getattr(view_class, name, None))
            if inspect.isclass(value):
                classes.append(value)
    return classes


def check_validate_calls_super(app_configs, **kwargs):
    """
    Warn about each ``validate`` override in a ``VuedaSerializer`` subclass that never calls ``super().validate``
    (``vueda_core.W003``).

    ``VuedaSerializer.validate`` refuses write body fields that the serializer does not declare, and a parent
    serializer can run more checks in its own ``validate``. An override that never calls ``super().validate``
    skips them all, and nothing else reports it. The check covers the serializers that the other serializer checks
    discover, and each ``<action>_serializer_class`` of a routed view, such as ``create_serializer_class``. For each
    of them, it follows plain ``super().validate`` calls from the serializer's own override towards
    ``VuedaSerializer``, so a class in the middle of the chain that drops the call is reported too. Each class is
    reported once.

    An override that names the class to continue from, with ``super(SomeClass, self).validate`` or
    ``SomeClass.validate(self, ...)``, skips classes on purpose, often to work around a parent from another
    package. The check trusts it and reads no further along that chain. A read of an unrelated ``validate``, such
    as ``jsonschema.validate``, does not count as reaching the parent, and neither does a call inside a nested
    function. The check skips an override whose source it cannot read, or whose source is not the override
    itself. An override that reaches its parent only through a helper method is reported, and
    ``SILENCED_SYSTEM_CHECKS`` silences the warning for a project that accepts that.
    """
    from vueda.core.serializers import VuedaSerializer

    warnings = []
    reported = set()
    for serializer_class in _iter_serializer_graph(extra_seed=_per_action_serializer_classes()):
        if not issubclass(serializer_class, VuedaSerializer):
            continue
        owner = _validate_override_that_skips_parent(serializer_class, VuedaSerializer)
        if owner is not None and owner not in reported:
            reported.add(owner)
            warnings.append(
                CheckWarning(
                    f"{owner.__qualname__}.validate does not call super().validate().",
                    hint=(
                        "VuedaSerializer.validate refuses write body fields that the serializer does not "
                        "declare, and a parent serializer can run more checks there. Call it in the "
                        "override, usually first: attrs = super().validate(attrs). If the override reaches "
                        "it through a helper method, add 'vueda_core.W003' to SILENCED_SYSTEM_CHECKS."
                    ),
                    obj=owner,
                    id="vueda_core.W003",
                )
            )
    return warnings


def check_expandable_fields_configuration(app_configs, **kwargs):
    """Validate every ``Meta.expandable_fields`` entry in the discovered serializer graph.

    Each entry must have a valid shape and resolve to a serializer or field class. Its name must not be
    ``related`` or ``calculated``, because the VUEDA client reads a path that starts with either name from the
    row's related or calculated object.
    """
    errors = []

    for serializer_class in _iter_serializer_graph():
        for field_name, field_data in _iter_expandable_fields(serializer_class):
            errors.extend(_validate_expandable_field_name(serializer_class, field_name))
            field_errors, _resolved_serializer = _validate_expandable_field(serializer_class, field_name, field_data)
            errors.extend(field_errors)

    return errors


def check_exclude_fields_serializer_usage(app_configs, **kwargs):
    """
    Report ``ExcludeFieldsSerializerMixin`` serializers used as a nested field or an ``expandable_fields``
    entry (``vueda_core.E007``, ``E008``), or as the ``serializer_class`` of a routed DRF view that is not
    a ViewSet (``vueda_core.E021``).

    ``ExcludeFieldsSerializerMixin.excluded_fields_for_action()`` picks its exclusions from the action of the view
    in the serializer's context. ``get_extra_kwargs()`` and the expand lock both use it. A nested serializer shares
    its root serializer's context, so a nested copy of the mixin would apply its exclusions for the parent view's
    action. That behavior is not supported, so these uses are rejected. Only a ViewSet has an action, so the mixin
    raises ``ImproperlyConfigured`` whenever any other DRF view builds its fields. A serializer registered with
    ``register_serializer()`` is not reported for having no ViewSet of its own. Without a view in context, the
    mixin excludes no fields.
    """
    from rest_framework.viewsets import ViewSetMixin

    from vueda.core.serializers import ExcludeFieldsSerializerMixin

    errors = []

    for serializer_class in _iter_serializer_graph():
        for field_name, child_serializer_class in _iter_nested_serializer_fields(serializer_class):
            if issubclass(child_serializer_class, ExcludeFieldsSerializerMixin):
                errors.append(
                    Error(
                        f"{child_serializer_class.__name__} is used as {serializer_class.__name__}'s "
                        f"{field_name!r} field, but inherits ExcludeFieldsSerializerMixin.",
                        hint=(
                            "A nested serializer shares its parent's context, so ExcludeFieldsSerializerMixin "
                            "would apply its exclusions for the parent view's action. That is not supported. "
                            "Remove the mixin from the nested serializer."
                        ),
                        obj=child_serializer_class,
                        id="vueda_core.E007",
                    )
                )

        for field_name, field_data in _iter_expandable_fields(serializer_class):
            child_serializer_class = _resolve_expandable_field_serializer_class(field_data)
            if child_serializer_class is None:
                continue

            if issubclass(child_serializer_class, ExcludeFieldsSerializerMixin):
                errors.append(
                    Error(
                        f"{child_serializer_class.__name__} is used as an expandable field "
                        f"({serializer_class.__name__}.Meta.expandable_fields[{field_name!r}]), but inherits "
                        "ExcludeFieldsSerializerMixin.",
                        hint=(
                            "An expanded serializer shares its parent's context, so ExcludeFieldsSerializerMixin "
                            "would apply its exclusions for the parent view's action. That is not supported. "
                            "Remove the mixin from the expanded serializer."
                        ),
                        obj=child_serializer_class,
                        id="vueda_core.E008",
                    )
                )

    # Only a ViewSet has an action. The mixin raises ImproperlyConfigured whenever any other DRF view builds
    # the serializer's fields, reads included, so report the view here first. One error covers every route
    # of the same view and serializer, and names each route. A view that picks its serializer in
    # get_serializer_class() is not visible here, and the runtime error covers it.
    routes_by_view = {}
    for view_class, serializer_class, route in _get_routed_view_serializers():
        if issubclass(serializer_class, ExcludeFieldsSerializerMixin) and not issubclass(view_class, ViewSetMixin):
            key = (view_class, serializer_class)
            if key not in routes_by_view:
                routes_by_view[key] = []
            routes_by_view[key].append(route)

    for (view_class, serializer_class), routes in routes_by_view.items():
        errors.append(
            Error(
                f"{view_class.__name__} uses {serializer_class.__name__}, which inherits "
                f"ExcludeFieldsSerializerMixin, but {view_class.__name__} is not a ViewSet. It is routed at "
                f"{', '.join(repr(route) for route in routes)}.",
                hint=(
                    "ExcludeFieldsSerializerMixin picks its exclusions by the ViewSet's action, which tells a "
                    "create from an update. Only a ViewSet has an action. Without one, a write through this view "
                    "could set every field that exclude_create_fields, exclude_update_fields, or "
                    "exclude_partial_update_fields locks, so the serializer raises ImproperlyConfigured whenever "
                    "this view builds its fields. Route the serializer through a ViewSet. If the view must stay as "
                    "it is, give it a serializer without the mixin, and lock fields there with read_only=True."
                ),
                obj=view_class,
                id="vueda_core.E021",
            )
        )

    return errors


def _iter_subclasses(base):
    """Yield every loaded subclass of ``base``, at any depth, once each, in a stable order."""
    seen = set()
    pending = [base]
    while pending:
        for subclass in pending.pop(0).__subclasses__():
            if subclass not in seen:
                seen.add(subclass)
                yield subclass
                pending.append(subclass)


def _partial_update_setting_warning(owner_class, update_name, partial_update_name, patch_outcome):
    """Return the ``vueda_core.W002`` warning for one ``update`` setting without its ``partial_update`` setting."""
    return CheckWarning(
        f"{owner_class.__name__} sets {update_name} but not {partial_update_name}.",
        hint=(
            f"A PUT runs the update action and reads {update_name}. A PATCH runs the partial_update action and "
            f"reads only {partial_update_name}, so without it {patch_outcome}. To keep a PATCH the same as a "
            f"PUT, set {partial_update_name} to the value of {update_name}. Otherwise, set {partial_update_name} "
            "to the value that a PATCH should have. An empty list counts as set."
        ),
        obj=owner_class,
        id="vueda_core.W002",
    )


def check_partial_update_settings(app_configs, **kwargs):
    """
    Warn about each per-action setting that names ``update`` without a ``partial_update`` setting
    (``vueda_core.W002``).

    Each action reads only its own setting. A ``PUT`` runs ``update`` and a ``PATCH`` runs ``partial_update``.
    The check covers three settings:

    - ``Meta.exclude_update_fields`` on a serializer that uses ``ExcludeFieldsSerializerMixin`` and whose
      ``Meta`` names a model. Without ``Meta.exclude_partial_update_fields``, a ``PATCH`` can set the fields
      that the list excludes from a ``PUT``.
    - ``permit_update_expands`` on a viewset that uses ``FlexFieldsMixin`` and has a ``partial_update``
      method. Without ``permit_partial_update_expands``, a ``PATCH`` may expand every expandable field.
    - ``update_serializer_class`` on a viewset that uses ``PerActionSerializerMixin`` and has a
      ``partial_update`` method. Without ``partial_update_serializer_class``, a ``PATCH`` uses the viewset's
      default serializer class.

    The check finds every loaded subclass of these mixins, so it also reports a viewset that picks its
    serializer in ``get_serializer_class()``. It loads the URL conf first, so the classes that the routes
    import are loaded. A ``partial_update`` setting that is an empty list counts as set. The finding is a
    warning, so it does not stop the project from starting. ``SILENCED_SYSTEM_CHECKS`` can silence it.
    """
    from django.urls import get_resolver

    from vueda.core.serializers import ExcludeFieldsSerializerMixin
    from vueda.core.utils import EXCLUDE_FIELDS_SETTING
    from vueda.core.utils import PERMIT_EXPANDS_SETTING
    from vueda.core.utils import SERIALIZER_CLASS_SETTING
    from vueda.core.utils import action_setting_name
    from vueda.core.viewsets import FlexFieldsMixin
    from vueda.core.viewsets import PerActionSerializerMixin

    # Loading the URL conf imports the viewsets and serializers that the routes use.
    get_resolver().url_patterns  # noqa: B018

    warnings = []

    update_name = action_setting_name(EXCLUDE_FIELDS_SETTING, "update")
    partial_update_name = action_setting_name(EXCLUDE_FIELDS_SETTING, "partial_update")
    for serializer_class in _iter_subclasses(ExcludeFieldsSerializerMixin):
        meta = getattr(serializer_class, "Meta", None)
        if getattr(meta, "model", None) is None:
            continue
        if hasattr(meta, update_name) and not hasattr(meta, partial_update_name):
            warnings.append(
                _partial_update_setting_warning(
                    serializer_class,
                    f"Meta.{update_name}",
                    f"Meta.{partial_update_name}",
                    f"a PATCH can set the fields that Meta.{update_name} excludes from a PUT",
                )
            )

    viewset_settings = (
        (FlexFieldsMixin, PERMIT_EXPANDS_SETTING, "a PATCH may expand every expandable field"),
        (PerActionSerializerMixin, SERIALIZER_CLASS_SETTING, "a PATCH uses the viewset's default serializer class"),
    )
    for mixin, template, patch_outcome in viewset_settings:
        update_name = action_setting_name(template, "update")
        partial_update_name = action_setting_name(template, "partial_update")
        for viewset_class in _iter_subclasses(mixin):
            if not hasattr(viewset_class, "partial_update"):
                continue
            if hasattr(viewset_class, update_name) and not hasattr(viewset_class, partial_update_name):
                warnings.append(
                    _partial_update_setting_warning(viewset_class, update_name, partial_update_name, patch_outcome)
                )

    return warnings


def check_model_feature_declaration(model):
    """Validate one model's ``class Vueda`` declaration and its resolved values."""
    from vueda.core.models import supports_vueda_feature_policy
    from vueda.core.options import DECLARATION_ATTRIBUTE
    from vueda.core.options import get_vueda_options

    if not supports_vueda_feature_policy(model):
        if DECLARATION_ATTRIBUTE in model.__dict__:
            return [
                Error(
                    f"{model.__name__} declares class Vueda but is not a VUEDA model.",
                    hint=(
                        "VUEDA reads feature policy from models built on a VUEDA base such as VuedaModel or "
                        "Lookup. Subclass one of those, or remove the declaration."
                    ),
                    obj=model,
                    id="vueda_core.E016",
                )
            ]
        return []

    options = get_vueda_options(model)
    return [Error(problem.message, hint=problem.hint, obj=model, id=problem.check_id) for problem in options.problems]


def check_model_feature_policy(app_configs, **kwargs):
    """Report every fault in the ``class Vueda`` feature policy of the installed models.

    Resolution itself never raises, so an unknown section, an unknown option, an invalid value, a
    section whose feature app is absent, or a declaration on a proxy surfaces here rather than as an
    import error while Django loads models.
    """
    from django.apps import apps

    models = apps.get_models() if app_configs is None else [m for c in app_configs for m in c.get_models()]

    errors = []
    for model in models:
        errors.extend(check_model_feature_declaration(model))
    return errors


# Every process gets its own copy of these, so what one worker writes the next never reads.
# DummyCache keeps nothing at all, which loses a session immediately rather than between workers.
_PER_PROCESS_CACHE_BACKENDS = frozenset(
    {
        "django.core.cache.backends.locmem.LocMemCache",
        "django.core.cache.backends.dummy.DummyCache",
    }
)


def check_session_cache_is_shared(app_configs, **kwargs):
    """Report sessions stored in a cache that worker processes cannot share.

    ``get_defaults`` requires ``CACHE_URL``, so the backend is a deliberate choice rather than a
    silent default. ``locmem://`` and ``dummy://`` still satisfy that key. Behind more than one
    worker process, a session written by one worker is missing from the next request another
    serves, and the user loses the session at an unpredictable point.

    Only ``django.contrib.sessions.backends.cache`` is reported. ``cached_db`` writes through to
    the database, so a per-process cache costs it reads rather than sessions.

    This is a deploy check, and it returns early while ``DEBUG`` is on, because a single-process
    development server shares its cache with itself.
    """
    if settings.DEBUG:
        return []
    if getattr(settings, "SESSION_ENGINE", "") != "django.contrib.sessions.backends.cache":
        return []

    alias = getattr(settings, "SESSION_CACHE_ALIAS", "default")
    backend = (getattr(settings, "CACHES", {}).get(alias) or {}).get("BACKEND", "")
    if backend not in _PER_PROCESS_CACHE_BACKENDS:
        return []

    return [
        CheckWarning(
            f"SESSION_ENGINE stores sessions in the {alias!r} cache, which uses {backend}.",
            hint=(
                "Point CACHE_URL at a cache every worker process shares, such as "
                "'redis://host:6379/0?key_prefix=app-' or 'db://cache_table'. Keep the per-process "
                "backend only where one process serves every request, or set SESSION_ENGINE to "
                "'django.contrib.sessions.backends.db'."
            ),
            id="vueda_core.W001",
        )
    ]


# The two PERMISSION_NAMES_MAPPING values whose permission rows VUEDA's viewsets check. See
# check_permission_names_mapping.
_DEFAULT_PERMISSION_NAMES_MAPPING = {"add": "create", "change": "update", "view": "read"}
_DJANGO_PERMISSION_NAMES_MAPPING = {"create": "add", "update": "change", "read": "view", "list": "view"}


def check_permission_names_mapping(app_configs, **kwargs):
    """Report a ``PERMISSION_NAMES_MAPPING`` whose codenames ``ObjectPermissions`` does not check.

    The mapping names the codenames Django writes when it creates permission rows. The
    ``ObjectPermissions`` codenames follow it in two cases only: the default mapping, and the
    full mapping to Django's own names, which ``vueda.core.patch_django`` rewrites
    ``ObjectPermissions.perms_map`` for at import. Any other mapping creates rows that the
    viewsets never check, so a grant of the renamed permission has no effect. A mapping to
    Django's names that leaves out ``list`` also splits a list between two codenames: the
    viewset checks ``view_``, and row-level list filtering checks ``list_``.
    """
    mapping = getattr(settings, "PERMISSION_NAMES_MAPPING", None)
    if mapping in (_DEFAULT_PERMISSION_NAMES_MAPPING, _DJANGO_PERMISSION_NAMES_MAPPING):
        return []
    return [
        Error(
            f"PERMISSION_NAMES_MAPPING is {mapping!r}, which VUEDA's viewsets do not check.",
            hint=(
                f"Use the default mapping from get_defaults, {_DEFAULT_PERMISSION_NAMES_MAPPING!r}, or "
                f"the mapping to Django's names, {_DJANGO_PERMISSION_NAMES_MAPPING!r}."
            ),
            id="vueda_core.E018",
        )
    ]
