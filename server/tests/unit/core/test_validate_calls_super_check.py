"""
``vueda_core.W003`` warns about each ``validate`` override in a ``VuedaSerializer`` subclass that never calls
``super().validate``, because such an override skips the checks that ``VuedaSerializer.validate`` and any parent
serializer run there.
"""

import functools
import types

import pytest
from rest_framework import serializers

from tests.store import models as store_models
from vueda import info
from vueda.core import checks
from vueda.core.checks import check_validate_calls_super
from vueda.core.serializers import VuedaSerializer


class CartSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.Cart
        fields = ["id", "customer"]


class SkipsSuperCartSerializer(CartSerializer):
    def validate(self, attrs):
        return attrs


class CallsSuperCartSerializer(CartSerializer):
    def validate(self, attrs):
        attrs = super().validate(attrs)
        return attrs


class LeafAboveSkippingParentCartSerializer(SkipsSuperCartSerializer):
    def validate(self, attrs):
        return super().validate(attrs)


class SkipsOneParentCartSerializer(SkipsSuperCartSerializer):
    # Naming a class skips that class's override on purpose, and still runs the ones above it.
    def validate(self, attrs):
        return super(SkipsSuperCartSerializer, self).validate(attrs)


class NormalParentCartSerializer(CartSerializer):
    def validate(self, attrs):
        return super().validate(attrs)


class SkipsNormalParentCartSerializer(NormalParentCartSerializer):
    def validate(self, attrs):
        return super(NormalParentCartSerializer, self).validate(attrs)


class NamesVuedaSerializerCartSerializer(CartSerializer):
    def validate(self, attrs):
        return super(VuedaSerializer, self).validate(attrs)


class ExplicitParentCallCartSerializer(CartSerializer):
    def validate(self, attrs):
        return CartSerializer.validate(self, attrs)


class BoundSuperCartSerializer(CartSerializer):
    def validate(self, attrs):
        parent_validate = super().validate
        return parent_validate(attrs)


class ColumnZeroCallsSuperCartSerializer(CartSerializer):
    def validate(self, attrs):
        # The formatter re-indents a docstring, but never the inside of a string.
        self.note = """
A line at column 0 inside a string.
"""
        return super().validate(attrs)


class ColumnZeroSkipsSuperCartSerializer(CartSerializer):
    def validate(self, attrs):
        # The formatter re-indents a docstring, but never the inside of a string.
        self.note = """
A line at column 0 inside a string.
"""
        return attrs


class HelperCallsSuperCartSerializer(CartSerializer):
    def validate(self, attrs):
        return self._validate_with_parent(attrs)

    def _validate_with_parent(self, attrs):
        return super().validate(attrs)


def keep_signature(function):
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        return function(*args, **kwargs)

    return wrapper


class DecoratedCallsSuperCartSerializer(CartSerializer):
    @keep_signature
    def validate(self, attrs):
        return super().validate(attrs)


@pytest.fixture(autouse=True)
def empty_registry():
    info.registration.get_empty_registry()
    yield
    info.registration.get_empty_registry()


def warned_classes():
    return [warning.obj for warning in check_validate_calls_super(None) if warning.id == "vueda_core.W003"]


def test_warns_about_an_override_that_skips_super():
    info.register_serializer(SkipsSuperCartSerializer)

    warnings = [warning for warning in check_validate_calls_super(None) if warning.obj is SkipsSuperCartSerializer]

    assert [warning.id for warning in warnings] == ["vueda_core.W003"]
    assert warnings[0].msg == "SkipsSuperCartSerializer.validate does not call super().validate()."
    assert "SILENCED_SYSTEM_CHECKS" in warnings[0].hint


@pytest.mark.parametrize(
    "serializer_class",
    [
        pytest.param(CartSerializer, id="no-override"),
        pytest.param(CallsSuperCartSerializer, id="calls-super"),
        pytest.param(DecoratedCallsSuperCartSerializer, id="decorated"),
        pytest.param(SkipsNormalParentCartSerializer, id="names-a-class-to-skip"),
        pytest.param(NamesVuedaSerializerCartSerializer, id="names-vueda-serializer"),
        pytest.param(ExplicitParentCallCartSerializer, id="explicit-parent-call"),
        pytest.param(BoundSuperCartSerializer, id="bound-super"),
    ],
)
def test_passes_a_serializer_whose_validate_reaches_super(serializer_class):
    info.register_serializer(serializer_class)

    assert warned_classes() == []


def test_warns_about_a_parent_override_that_drops_super_below_a_leaf_that_calls_it():
    info.register_serializer(LeafAboveSkippingParentCartSerializer)

    assert warned_classes() == [SkipsSuperCartSerializer]


def test_warns_about_an_override_that_reaches_super_only_through_a_helper():
    # Only the override's own source is read, so the documented answer is SILENCED_SYSTEM_CHECKS.
    info.register_serializer(HelperCallsSuperCartSerializer)

    assert warned_classes() == [HelperCallsSuperCartSerializer]


def test_skips_an_override_whose_source_cannot_be_read():
    namespace = {"CartSerializer": CartSerializer}
    exec(
        "class UnreadableCartSerializer(CartSerializer):\n    def validate(self, attrs):\n        return attrs\n",
        namespace,
    )
    info.register_serializer(namespace["UnreadableCartSerializer"])

    assert warned_classes() == []


class SkipsSuperMixin:
    def validate(self, attrs):
        return attrs


class SharedSkipCartSerializer(SkipsSuperMixin, CartSerializer):
    pass


class SharedSkipProductSerializer(SkipsSuperMixin, VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.Product
        fields = ["id", "name"]


def test_reports_an_override_that_two_serializers_share_once():
    # The registry keeps one serializer for each model, so the two serializers use two models.
    info.register_serializer(SharedSkipCartSerializer)
    info.register_serializer(SharedSkipProductSerializer)

    assert warned_classes() == [SkipsSuperMixin]


def test_does_not_read_a_parent_that_a_child_skips_on_purpose():
    # The parent drops the call, but the child jumps past it, as a project does around a parent from another
    # package, so the parent's validate never runs for this serializer.
    info.register_serializer(SkipsOneParentCartSerializer)

    assert warned_classes() == []


Parents = types.SimpleNamespace(skipped=SkipsSuperCartSerializer)


class SkipsParentByDottedNameCartSerializer(SkipsSuperCartSerializer):
    def validate(self, attrs):
        return super(Parents.skipped, self).validate(attrs)


def test_resolves_a_dotted_class_name():
    info.register_serializer(SkipsParentByDottedNameCartSerializer)

    assert warned_classes() == []


def test_resolves_a_class_name_from_an_enclosing_function():
    class LocalSkipsSuperCartSerializer(CartSerializer):
        def validate(self, attrs):
            return attrs

    class LocalLeafCartSerializer(LocalSkipsSuperCartSerializer):
        def validate(self, attrs):
            return super(LocalSkipsSuperCartSerializer, self).validate(attrs)

    info.register_serializer(LocalLeafCartSerializer)

    assert warned_classes() == []


class LoopBaseCartSerializer(CartSerializer):
    def validate(self, attrs):
        # Names a subclass, which sends the chain backwards.
        return super(LoopChildCartSerializer, self).validate(attrs)


class LoopChildCartSerializer(LoopBaseCartSerializer):
    def validate(self, attrs):
        return super().validate(attrs)


def test_ends_a_chain_that_would_go_backwards():
    info.register_serializer(LoopChildCartSerializer)

    assert warned_classes() == []


class NamesModelSerializerCartSerializer(CartSerializer):
    def validate(self, attrs):
        return super(serializers.ModelSerializer, self).validate(attrs)


def test_does_not_warn_about_drf_classes_past_vueda_serializer():
    info.register_serializer(NamesModelSerializerCartSerializer)

    assert warned_classes() == []


@pytest.mark.parametrize(
    ("serializer_class", "warned"),
    [
        pytest.param(ColumnZeroCallsSuperCartSerializer, [], id="calls-super"),
        pytest.param(ColumnZeroSkipsSuperCartSerializer, [ColumnZeroSkipsSuperCartSerializer], id="skips-super"),
    ],
)
def test_reads_an_override_with_a_line_at_column_zero(serializer_class, warned):
    info.register_serializer(serializer_class)

    assert warned_classes() == warned


class UnrelatedValidateCallCartSerializer(CartSerializer):
    def validate(self, attrs):
        self.schema.validate(attrs)
        return attrs


class UnrelatedValidateOverSkippingParentCartSerializer(SkipsSuperCartSerializer):
    def validate(self, attrs):
        attrs = super().validate(attrs)
        self.schema.validate(attrs)
        return attrs


class NestedSuperOnlyCartSerializer(CartSerializer):
    def validate(self, attrs):
        def unused():
            return super(NestedSuperOnlyCartSerializer, self).validate(attrs)

        return attrs


@pytest.mark.parametrize(
    ("serializer_class", "warned"),
    [
        pytest.param(UnrelatedValidateCallCartSerializer, "UnrelatedValidateCallCartSerializer", id="unrelated-call"),
        pytest.param(UnrelatedValidateOverSkippingParentCartSerializer, "SkipsSuperCartSerializer", id="beside-super"),
        pytest.param(NestedSuperOnlyCartSerializer, "NestedSuperOnlyCartSerializer", id="nested-function"),
    ],
)
def test_a_call_that_does_not_reach_the_parent_does_not_count(serializer_class, warned):
    info.register_serializer(serializer_class)

    assert [cls.__name__ for cls in warned_classes()] == [warned]


class GetattrSuperCartSerializer(CartSerializer):
    def validate(self, attrs):
        return getattr(super(), "validate")(attrs)  # noqa: B009 - the form under test.


def without_wraps(function):
    def wrapper(self, attrs):
        return function(self, attrs)

    return wrapper


class DecoratedWithoutWrapsCartSerializer(CartSerializer):
    @without_wraps
    def validate(self, attrs):
        return super().validate(attrs)


@pytest.mark.parametrize(
    "serializer_class",
    [
        pytest.param(GetattrSuperCartSerializer, id="getattr-super"),
        # The wrapper's source is not the override, so the check skips it rather than misread it.
        pytest.param(DecoratedWithoutWrapsCartSerializer, id="decorator-without-wraps"),
    ],
)
def test_passes_other_forms_that_reach_or_hide_the_parent(serializer_class):
    info.register_serializer(serializer_class)

    assert warned_classes() == []


class OwnClassSuperCartSerializer(SkipsSuperCartSerializer):
    def validate(self, attrs):
        # The old spelling of a plain super(), which skips nothing.
        return super(OwnClassSuperCartSerializer, self).validate(attrs)  # noqa: UP008 - the form under test.


def test_follows_super_that_names_the_override_s_own_class():
    info.register_serializer(OwnClassSuperCartSerializer)

    assert warned_classes() == [SkipsSuperCartSerializer]


class PassesSelfToUnrelatedValidateCartSerializer(CartSerializer):
    def validate(self, attrs):
        self.rules.validate(self, attrs)
        return attrs


def test_a_call_that_passes_self_to_an_unrelated_validate_does_not_count():
    info.register_serializer(PassesSelfToUnrelatedValidateCartSerializer)

    assert warned_classes() == [PassesSelfToUnrelatedValidateCartSerializer]


class SkipsSuperCustomerSerializer(VuedaSerializer):
    def validate(self, attrs):
        return attrs

    class Meta(VuedaSerializer.Meta):
        model = store_models.Customer
        fields = ["id"]


class NestsSkippingCustomerCartSerializer(CartSerializer):
    customer = SkipsSuperCustomerSerializer()


class WriteViewSet:
    serializer_class = CartSerializer
    create_serializer_class = NestsSkippingCustomerCartSerializer


class PerActionOnlyViewSet:
    update_serializer_class = SkipsSuperCartSerializer


@pytest.mark.parametrize(
    ("view_class", "initkwargs", "warned"),
    [
        pytest.param(WriteViewSet, {}, [SkipsSuperCustomerSerializer], id="nested-in-a-per-action-serializer"),
        pytest.param(PerActionOnlyViewSet, {}, [SkipsSuperCartSerializer], id="view-without-serializer-class"),
        pytest.param(
            WriteViewSet,
            {"create_serializer_class": SkipsSuperCartSerializer},
            [SkipsSuperCartSerializer],
            id="passed-to-as-view",
        ),
    ],
)
def test_covers_the_per_action_serializers_of_a_routed_view(monkeypatch, view_class, initkwargs, warned):
    monkeypatch.setattr(checks, "_iter_routed_views", lambda: iter([(view_class, initkwargs, "carts/")]))

    assert warned_classes() == warned


def test_trusts_a_skip_of_a_same_named_parent_from_another_module():
    # A package's CartSerializer that drops super, and a project's CartSerializer that skips it on purpose.
    class CartSerializer(SkipsSuperCartSerializer):
        def validate(self, attrs):
            return attrs

    package = types.SimpleNamespace(CartSerializer=CartSerializer)

    class CartSerializer(package.CartSerializer):
        def validate(self, attrs):
            return super(package.CartSerializer, self).validate(attrs)

    info.register_serializer(CartSerializer)

    assert warned_classes() == []


Base = VuedaSerializer


class AliasParentCallCartSerializer(CartSerializer):
    def validate(self, attrs):
        return Base.validate(self, attrs)


def test_passes_an_explicit_parent_call_through_an_import_alias():
    info.register_serializer(AliasParentCallCartSerializer)

    assert warned_classes() == []


class ExplicitDirectParentCallCartSerializer(SkipsSuperCartSerializer):
    def validate(self, attrs):
        # Runs the parent's own validate, which the chain reaches next anyway, so it skips nothing.
        return SkipsSuperCartSerializer.validate(self, attrs)


def test_follows_an_explicit_call_to_the_parent_that_comes_next():
    info.register_serializer(ExplicitDirectParentCallCartSerializer)

    assert warned_classes() == [SkipsSuperCartSerializer]


class InheritsValidateCartSerializer(SkipsSuperCartSerializer):
    pass


class NamesParentWithoutValidateCartSerializer(InheritsValidateCartSerializer):
    def validate(self, attrs):
        # The named class has no validate of its own, so the call reaches the next override and skips nothing.
        return super(InheritsValidateCartSerializer, self).validate(attrs)


def test_follows_super_that_names_a_parent_without_its_own_validate():
    info.register_serializer(NamesParentWithoutValidateCartSerializer)

    assert warned_classes() == [SkipsSuperCartSerializer]
