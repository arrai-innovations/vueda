from http import HTTPStatus
from typing import ClassVar

import pytest
from django.db import models
from django.db.models.functions import Lower
from django.test.utils import isolate_apps
from django.urls import reverse

from tests.conftest import BaseTestGroupMixin
from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.conftest import use_plain_base_manager
from tests.product.models import ProductCascadeOrderedByFormattedName
from tests.product.models import ProductCascadeOwner
from tests.product.models import ProductModelOrderingFormattedName
from tests.product.models import ProductModelOrderingLookupFormattedName
from tests.product.serializers import ProductModelOrderingFormattedNameSerializer
from tests.product.serializers import ProductModelOrderingLookupFormattedNameSerializer
from tests.product.viewsets import ProductModelOrderingFormattedNameViewSet
from tests.product.viewsets import ProductModelOrderingLookupFormattedNameViewSet
from tests.store.models import Cart
from tests.store.models import CartItem
from tests.store.models import Customer
from tests.store.models import InventoryRecord
from tests.store.serializers import CartItemSerializer
from tests.store.serializers import CartSerializer
from tests.store.serializers import CustomerSerializer
from tests.store.viewsets import CartItemOrderingRelatedFormattedNameViewSet
from tests.store.viewsets import CartOrderingFormattedNameViewSet
from tests.store.viewsets import CartOrderingMultiValuedFormattedNameViewSet
from tests.store.viewsets import CartOrderingRelatedFormattedNameViewSet
from tests.store.viewsets import CustomerOrderingFormattedNameViewSet
from tests.store.viewsets import CustomerViewSet
from vueda import info
from vueda.core.formatted_name import FORMATTED_NAME
from vueda.core.models import FormattedNameManager
from vueda.core.models import VuedaModel
from vueda.core.serializers import VuedaSerializer
from vueda.info.checks import check_formatted_name_configuration


class ModelOrderingFormattedNameTestData(BaseTestUserMixin, BaseTestGroupMixin):
    groups_to_create: ClassVar[dict] = {}

    # One user for each model that the tests read. Reading a model's info needs one permission that
    # gives the user an action on the model, so each user holds at most the list permission on its
    # model. CartViewSet offers extra actions that set no permission classes. Those actions give
    # every signed-in user an action on the model, so the cart user holds no permission.
    users_to_create: ClassVar[dict] = {
        f"{model_name}_user@domain.invalid": {
            "name": f"{model_name} user",
            "password": "testpass",
            "permissions": permissions,
            "groups": [],
        }
        for model_name, permissions in (
            ("productmodelorderingformattedname", ["product.list_productmodelorderingformattedname"]),
            ("productmodelorderinglookupformattedname", ["product.list_productmodelorderinglookupformattedname"]),
            ("cart", []),
            ("cartitem", ["store.list_cartitem"]),
            ("customer", ["store.list_customer"]),
        )
    }


def get_model_ordering_response(api_client, settings, app_label, model_name):
    """The model-info response for a registered model, expanded onto `model_ordering`."""
    test_data = ModelOrderingFormattedNameTestData()
    user = test_data.users[f"{model_name}_user@domain.invalid"]
    api_client.force_authenticate(user=user)

    return api_client.get(
        reverse("info.model_info-detail", args=(app_label, model_name)),
        data={settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_ordering"},
        format="json",
    )


def e015_errors_with_ordering(model, ordering, monkeypatch):
    """The `models.E015` errors a model's checks report for a given `Meta.ordering`.

    Patched rather than declared so one shared model can stand in for several declarations. What the
    check reads is `_meta.ordering`, the same attribute a declared `Meta.ordering` populates, so a
    patched value exercises the same code path.
    """
    monkeypatch.setattr(model._meta, "ordering", ordering)

    return [error for error in model.check() if error.id == "models.E015"]


def use_default_manager(model, manager, monkeypatch):
    """Stand a different default manager in front of ``model`` for the duration of one test.

    ``_check_ordering`` reads ``_meta.default_manager`` to decide whether the `formatted_name`
    annotation will be there, which is the same attribute `Meta.default_manager_name` resolves to.
    Patched rather than declared because the models that reach a formatted name through a lookup
    expression are shared with the rest of the suite, and a model whose real default manager didn't
    annotate would report `models.E015` for every `manage.py check` the project runs.
    """
    manager.model = model
    monkeypatch.setattr(model._meta, "default_manager", manager)


def clear_own_base_manager_name(model, monkeypatch):
    """Take away the model's own ``Meta.base_manager_name``, leaving Django to resolve one up the MRO.

    What a model inheriting the option from an abstract base looks like from below: nothing on this
    ``_meta`` names a manager, so whatever comes back was found by the walk Django does instead.
    """
    # Cached first so the patch has the real value to put back. Django caches `_meta.base_manager` on
    # first access, and a test that got there first would otherwise leave its own behind.
    assert model._base_manager is not None

    monkeypatch.setattr(model._meta, "base_manager_name", None)
    monkeypatch.delitem(model._meta.__dict__, "base_manager")


def use_base_manager(model, manager, monkeypatch):
    """Select ``manager`` as ``model``'s base manager for the duration of one test.

    Named "objects" because that is what a model selecting one writes, and the reported message reads
    the name back.
    """
    manager.name = "objects"
    manager.model = model

    monkeypatch.setitem(model._meta.__dict__, "base_manager", manager)


def e017_errors_with_ordering(model, ordering, monkeypatch):
    """The `vueda_core.E017` errors a model's checks report for a given `Meta.ordering`."""
    monkeypatch.setattr(model._meta, "ordering", ordering)

    return [error for error in model.check() if error.id == "vueda_core.E017"]


@pytest.mark.django_db
class TestModelOrderingLookupExpressionFormattedName:
    """CustomerOrderingFormattedNameViewSet declares `ordering = ["formatted_name"]` on a model with
    no formatted_name column of its own. Customer reaches its formatted name through
    `formatted_name_lookup_expression = "data__formatted_name"`, which `VuedaViewSet.get_queryset`
    annotates onto the queryset under the name `formatted_name`, so the database can sort by it.

    The metadata should follow that lookup expression to describe the field, while still reporting it
    to the client as "formatted_name" — the name the client sends back in `?o=`.
    """

    @pytest.fixture(autouse=True)
    def register_customer(self):
        info.registration.get_empty_registry()
        info.register(CustomerSerializer, CustomerOrderingFormattedNameViewSet)
        yield
        info.registration.get_empty_registry()

    def test_default_names_formatted_name(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "customer")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        # Not "data__formatted_name": the lookup expression is how the server reaches the value, not
        # something the client knows about or could send back.
        assert model_ordering["default"] == ["formatted_name"], response_body(response)

    def test_fields_carries_formatted_name_with_the_looked_up_type(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "customer")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        # The type comes from the field the lookup expression lands on (CustomerData.formatted_name,
        # a CharField), and `ascending` from its place in the default ordering.
        assert "data__formatted_name" not in fields_by_name, response_body(response)
        assert fields_by_name["formatted_name"] == {
            "name": "formatted_name",
            "type": "alpha",
            "ascending": True,
        }, response_body(response)

    def test_ordering_fields_entry_is_unaffected(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "customer")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        # "user.email" is only in `ordering_fields`, so it keeps the plain name/type shape.
        assert fields_by_name["user.email"] == {"name": "user.email", "type": "alpha"}, response_body(response)


@pytest.mark.django_db
class TestModelOrderingMethodBackedFormattedName:
    """CartOrderingFormattedNameViewSet orders by formatted_name on a model that computes it with a
    `get_formatted_name()` method. There is no column and no annotation for the database to sort by,
    and sorting in Python would mean loading every row, so the field isn't orderable at all.

    The metadata must not advertise it, nor report a default ordering built on it. This is an invalid
    configuration by design — the `vueda_info.E005` system check is what tells the developer.
    """

    @pytest.fixture(autouse=True)
    def register_cart(self):
        info.registration.get_empty_registry()
        info.register(CartSerializer, CartOrderingFormattedNameViewSet)
        yield
        info.registration.get_empty_registry()

    def test_default_is_dropped(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "cart")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        assert model_ordering["default"] == [], response_body(response)

    def test_formatted_name_is_not_advertised_as_orderable(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "cart")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        names = [field["name"] for field in model_ordering["fields"]]

        # `ordering_fields` names it, but it can't be ordered by, so it isn't reported.
        assert "formatted_name" not in names, response_body(response)

        # The rest of `ordering_fields` is still reported, so one unorderable entry doesn't cost the
        # client the fields it can use.
        assert "customer.user.email" in names, response_body(response)
        assert "last_modified" in names, response_body(response)


@pytest.mark.django_db
class TestModelOrderingDeclaredModelFormattedName:
    """ProductModelOrderingFormattedName declares `ordering = ["formatted_name"]` in its own `Meta`,
    and ProductModelOrderingFormattedNameViewSet declares no `ordering`, so the model's is what DRF
    applies.

    The value lives in a generated-field column, so Django resolves the term like any other field.
    TestModelOrderingDeclaredModelLookupExpressionFormattedName covers the same declaration over an
    annotation instead of a column; the metadata is expected to come out identical either way.
    """

    @pytest.fixture(autouse=True)
    def register_product(self):
        info.registration.get_empty_registry()
        info.register(ProductModelOrderingFormattedNameSerializer, ProductModelOrderingFormattedNameViewSet)
        yield
        info.registration.get_empty_registry()

    def test_default_names_formatted_name(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "product", "productmodelorderingformattedname")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        assert model_ordering["default"] == ["formatted_name"], response_body(response)

    def test_fields_carries_formatted_name_with_the_generated_column_type(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "product", "productmodelorderingformattedname")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        # A GeneratedField reports the internal type of its `output_field`, a CharField here.
        assert fields_by_name["formatted_name"] == {
            "name": "formatted_name",
            "type": "alpha",
            "ascending": True,
        }, response_body(response)

    def test_the_declaration_passes_djangos_own_checks(self):
        """A real column needs no help from `FormattedNameBaseModel._check_ordering`: this model has
        no `formatted_name_lookup_expression`, so nothing is withheld from `models.E015` and it passes
        on its own."""
        assert ProductModelOrderingFormattedName.check() == []


@pytest.mark.django_db
class TestModelOrderingModelFormattedNameLookupExpression:
    """A model-level ordering on a formatted_name reached through
    `formatted_name_lookup_expression`. Customer has no formatted_name column of its own, so
    `VuedaViewSet.get_queryset` annotates the lookup expression ("data__formatted_name") under that
    name and the database sorts by the annotation. CustomerViewSet declares no `ordering`, so the
    model's `Meta.ordering` is what DRF applies.

    `Meta.ordering` is patched rather than declared only to keep Customer's real default ordering out
    of it — the model is shared with the rest of the store tests. The declared form is covered on a
    dedicated model by TestModelOrderingDeclaredModelLookupExpressionFormattedName. What this class
    adds is a lookup expression that reaches through a relation into JSON ("data__formatted_name")
    rather than a plain local column, and the descending direction.
    """

    @pytest.fixture(autouse=True)
    def register_customer(self):
        info.registration.get_empty_registry()
        info.register(CustomerSerializer, CustomerViewSet)
        yield
        info.registration.get_empty_registry()

    def test_default_follows_the_lookup_expression(self, api_client, settings, monkeypatch):
        monkeypatch.setattr(Customer._meta, "ordering", ["formatted_name"])

        response = get_model_ordering_response(api_client, settings, "store", "customer")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        # Reported as "formatted_name", the name the annotation carries and the client sends back in
        # `?o=`, not as the "data__formatted_name" path behind it.
        assert model_ordering["default"] == ["formatted_name"], response_body(response)

    def test_fields_carries_formatted_name_with_the_looked_up_type(self, api_client, settings, monkeypatch):
        monkeypatch.setattr(Customer._meta, "ordering", ["formatted_name"])

        response = get_model_ordering_response(api_client, settings, "store", "customer")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        assert "data__formatted_name" not in fields_by_name, response_body(response)
        assert fields_by_name["formatted_name"] == {
            "name": "formatted_name",
            "type": "alpha",
            "ascending": True,
        }, response_body(response)

    def test_descending_keeps_its_direction(self, api_client, settings, monkeypatch):
        monkeypatch.setattr(Customer._meta, "ordering", ["-formatted_name"])

        response = get_model_ordering_response(api_client, settings, "store", "customer")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        assert model_ordering["default"] == ["formatted_name"], response_body(response)
        assert fields_by_name["formatted_name"]["ascending"] is False, response_body(response)


@pytest.mark.django_db
class TestModelOrderingDeclaredModelLookupExpressionFormattedName:
    """ProductModelOrderingLookupFormattedName declares its own default ordering on a formatted_name
    it reaches through `formatted_name_lookup_expression = "label"`, and
    ProductModelOrderingLookupFormattedNameViewSet declares no `ordering`, so the model's is what DRF
    applies. `VuedaViewSet.get_queryset` annotates the lookup expression under the name
    `formatted_name`, so that annotation is what the database sorts by.

    The declaration is the plain string "formatted_name", the same thing a model with a real
    formatted_name column would write. `models.E015` would reject it — the annotation isn't a field on
    the model — but `FormattedNameBaseModel._check_ordering` withholds that one term from Django on a
    model that has a lookup expression to reach it through. See
    TestDeclaredFormattedNameOrderingSystemChecks for what that override does and does not swallow.
    """

    @pytest.fixture(autouse=True)
    def register_product(self):
        info.registration.get_empty_registry()
        info.register(
            ProductModelOrderingLookupFormattedNameSerializer,
            ProductModelOrderingLookupFormattedNameViewSet,
        )
        yield
        info.registration.get_empty_registry()

    def test_default_names_formatted_name(self, api_client, settings):
        response = get_model_ordering_response(
            api_client, settings, "product", "productmodelorderinglookupformattedname"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        # Not "label": the lookup expression is how the server reaches the value, not a name the
        # client knows or could send back in `?o=`.
        assert model_ordering["default"] == ["formatted_name"], response_body(response)

    def test_fields_carries_formatted_name_with_the_looked_up_type(self, api_client, settings):
        response = get_model_ordering_response(
            api_client, settings, "product", "productmodelorderinglookupformattedname"
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        # The type comes from the column the lookup expression lands on (label, a CharField), and
        # `ascending` from the direction of the term in the model's Meta.
        assert "label" not in fields_by_name, response_body(response)
        assert fields_by_name["formatted_name"] == {
            "name": "formatted_name",
            "type": "alpha",
            "ascending": True,
        }, response_body(response)

    def test_the_declaration_passes_djangos_own_checks(self):
        """The model has no formatted_name column, so this passing is `_check_ordering` doing its
        job — see TestDeclaredFormattedNameOrderingSystemChecks for the rest of that behaviour."""
        assert ProductModelOrderingLookupFormattedName.check() == []


@pytest.mark.django_db
class TestDeclaredFormattedNameOrderingSystemChecks:
    """`FormattedNameBaseModel._check_ordering` withholds one term from Django's `models.E015`: a
    `formatted_name` on a model that reaches the value through `formatted_name_lookup_expression`
    *and* whose default manager annotates it. Such a model has no formatted_name column, so the check
    would reject an ordering the database sorts perfectly well once the annotation is there.

    Everything else stays Django's to report. These pin down the edges of that, because a check that
    swallows more than the one term it means to would let real stale orderings through — the drift
    `models.E015` exists to catch.
    """

    def test_lookup_expression_formatted_name_is_accepted_descending(self, monkeypatch):
        """The `-` prefix is part of the term, not a different term, so a descending declaration has to
        be accepted the same way the ascending one the model declares for itself is."""
        errors = e015_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["-formatted_name"], monkeypatch)

        assert errors == []

    def test_a_stale_term_beside_it_is_still_reported(self, monkeypatch):
        """The term is withheld, not the whole declaration: a real field name and a nonexistent one in
        the same `Meta.ordering` are each judged on their own."""
        errors = e015_errors_with_ordering(
            ProductModelOrderingLookupFormattedName,
            ["formatted_name", "label", "no_such_field"],
            monkeypatch,
        )

        assert [error.msg for error in errors] == [
            "'ordering' refers to the nonexistent field, related field, or lookup 'no_such_field'."
        ]

    @pytest.mark.parametrize(
        ("model", "term"),
        [
            # Cart computes its formatted name with `get_formatted_name()` and has no lookup
            # expression, so nothing annotates a column for the database to sort. `models.E015` is
            # right to reject it and the override leaves it alone; `vueda_info.E005` explains the fix.
            pytest.param(Cart, "formatted_name", id="method-backed"),
            # CartItem has a lookup expression of its own, but `cart__formatted_name` reaches Cart's
            # formatted_name, which a `get_formatted_name()` method computes in Python. Nothing can
            # reach it from a query at any number of hops, so it is broken wherever it is declared.
            pytest.param(CartItem, "cart__formatted_name", id="related-method-backed"),
            # The harder case, and the one that pins the override's edge: InventoryRecord has a lookup
            # expression of its own, so `_check_ordering` does enter the branch that withholds a term —
            # and must still not withhold this one. `order_item__formatted_name` reaches OrderItem,
            # which *also* has a lookup expression, so `VuedaOrderingFilter` and
            # `FormattedNamePathFilterSetMixin` rewrite it to `order_item__data__formatted_name` and it
            # works for a viewset's `ordering`, for `?o=`, and for a filter. A model's `Meta.ordering`
            # reaches none of those: it applies to every queryset, including the plain
            # `InventoryRecord.objects.all()` no backend ever touches.
            pytest.param(InventoryRecord, "order_item__formatted_name", id="related-lookup-expression"),
        ],
    )
    def test_a_term_the_override_must_not_withhold_is_still_reported(self, model, term, monkeypatch):
        """The override withholds only a model's own un-prefixed `formatted_name`, and only when a
        lookup expression and an annotating default manager can reach it. Each term below fails one of
        those conditions, so `models.E015` has to report it exactly as Django would."""
        errors = e015_errors_with_ordering(model, [term], monkeypatch)

        assert [error.msg for error in errors] == [
            f"'ordering' refers to the nonexistent field, related field, or lookup '{term}'."
        ]

    def test_the_term_is_reported_when_the_default_manager_does_not_annotate(self, monkeypatch):
        """The suppression's own precondition. `FormattedNameManager` is what puts `formatted_name` on
        every queryset the model builds, so a model whose default manager doesn't inherit it has no
        annotation to sort by and `models.E015` is right about the term. Withholding it there would
        trade a startup error for a `FieldError` on every query — including in a management command,
        a data migration, or the admin, none of which go near `VuedaViewSet.get_queryset`.

        `vueda_core.E019` reports the manager too. The term is still Django's to report, because the
        two errors name different things to fix.
        """
        use_default_manager(ProductModelOrderingLookupFormattedName, models.Manager(), monkeypatch)

        errors = e015_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert [error.msg for error in errors] == [
            "'ordering' refers to the nonexistent field, related field, or lookup 'formatted_name'."
        ]

    def test_the_term_is_withheld_for_a_manager_that_inherits_the_annotating_one(self, monkeypatch):
        """The requirement is the annotation, not one exact manager class. A model is expected to
        subclass `FormattedNameManager` when it needs a manager of its own, so subclassing has to keep
        the suppression — otherwise the documented way to add a manager would break every
        `Meta.ordering` that names `formatted_name`."""

        class ArchivedAwareManager(FormattedNameManager):
            pass

        use_default_manager(ProductModelOrderingLookupFormattedName, ArchivedAwareManager(), monkeypatch)

        errors = e015_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []

    def test_the_term_is_withheld_for_a_manager_that_annotates_without_inheriting(self, monkeypatch):
        """The requirement is the annotation, not the class. A manager of the project's own that
        annotates the path builds querysets the term resolves on, so reporting the term would send a
        developer to fix working code."""

        class IndependentlyAnnotatingManager(models.Manager):
            def get_queryset(self):
                return super().get_queryset().annotate(**{FORMATTED_NAME: models.F("label")})

        use_default_manager(ProductModelOrderingLookupFormattedName, IndependentlyAnnotatingManager(), monkeypatch)

        errors = e015_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []

    def test_the_term_is_withheld_for_a_subclass_whose_queryset_needs_a_request(self, monkeypatch):
        """A manager that narrows `super()`'s queryset by request state can't build one at startup,
        so its queryset has no answer to give. Its class still says it annotates, and reporting the
        term would block `migrate` over an ordering that works on every request."""

        class RequestScopedManager(FormattedNameManager):
            def get_queryset(self):
                raise RuntimeError("no request outside a request cycle")

        use_default_manager(ProductModelOrderingLookupFormattedName, RequestScopedManager(), monkeypatch)

        errors = e015_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []

    def test_the_term_is_reported_for_a_plain_manager_whose_queryset_needs_a_request(self, monkeypatch):
        """With no queryset to read, the class is the only evidence, and a plain `models.Manager`
        subclass gives no reason to think the term resolves."""

        class RequestScopedManager(models.Manager):
            def get_queryset(self):
                raise RuntimeError("no request outside a request cycle")

        use_default_manager(ProductModelOrderingLookupFormattedName, RequestScopedManager(), monkeypatch)

        errors = e015_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert [error.msg for error in errors] == [
            "'ordering' refers to the nonexistent field, related field, or lookup 'formatted_name'."
        ]

    def test_a_stale_term_is_still_reported_when_the_default_manager_does_not_annotate(self, monkeypatch):
        """Nothing is withheld in this state, so the rest of the declaration is judged exactly as
        Django would judge it — one error per broken term, not one for the whole ordering."""
        use_default_manager(ProductModelOrderingLookupFormattedName, models.Manager(), monkeypatch)

        errors = e015_errors_with_ordering(
            ProductModelOrderingLookupFormattedName,
            ["formatted_name", "label", "no_such_field"],
            monkeypatch,
        )

        assert frozenset(error.msg for error in errors) == {
            "'ordering' refers to the nonexistent field, related field, or lookup 'formatted_name'.",
            "'ordering' refers to the nonexistent field, related field, or lookup 'no_such_field'.",
        }

    def test_the_declared_ordering_survives_the_check(self, monkeypatch):
        """The override withholds the term by editing `_meta.ordering` for the duration of the call, so
        what everything downstream reads afterwards — the metadata, DRF's own default ordering — has to
        be the declaration as written."""
        declared = ["formatted_name", "label"]

        e015_errors_with_ordering(ProductModelOrderingLookupFormattedName, declared, monkeypatch)

        assert ProductModelOrderingLookupFormattedName._meta.ordering == declared


class TestFormattedNameBaseManagerSystemChecks:
    """`vueda_core.E017` covers the one queryset `FormattedNameManager` never reaches.

    Withholding a `formatted_name` term from `models.E015` says the annotation will be there, and on
    every queryset the model itself builds it is. `Model._base_manager` is the exception: Django
    builds that one as a plain `models.Manager` unless `Meta.base_manager_name` names another, so a
    base-manager queryset carries the ordering with nothing to sort and raises `FieldError` as soon
    as it compiles. A cascade delete that can't take Django's fast-delete path evaluates exactly such
    a queryset, so the failure lands on a delete rather than anywhere near the declaration.

    These pin the check to that configuration and to the two fixes for it.
    """

    def test_a_model_whose_base_manager_cannot_annotate_is_reported(self, monkeypatch):
        use_plain_base_manager(ProductModelOrderingLookupFormattedName, monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert [error.msg for error in errors] == [
            "ProductModelOrderingLookupFormattedName.Meta.ordering needs the formatted_name annotation to "
            "compile, but the model names no Meta.base_manager_name, so Django builds a plain models.Manager "
            "that adds none."
        ]

    def test_the_hint_names_both_fixes(self, monkeypatch):
        """A developer reading this has to be able to act on it without going to the source. Both
        accepted answers are named, because neither is right for every model: selecting the annotating
        manager keeps the ordering, and ordering by the lookup expression's own path keeps the base
        manager Django built."""
        use_plain_base_manager(ProductModelOrderingLookupFormattedName, monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert "Meta.base_manager_name" in errors[0].hint
        assert "formatted_name_lookup_expression" in errors[0].hint

    def test_a_selected_base_manager_passes(self):
        """The fix the fixture model declares. Nothing is patched here: this is the model as the rest
        of the suite uses it, so a regression that broke the accepted configuration would show up as
        this test failing rather than as noise everywhere."""
        assert ProductModelOrderingLookupFormattedName.check() == []

    def test_an_inherited_base_manager_passes(self, monkeypatch):
        """`Meta.base_manager_name` is an ordinary Meta option, so a model inheriting it from an
        abstract base has selected a manager as surely as one that wrote the line. Reading
        `Model._base_manager` is what makes that work: Django resolves the name up the MRO before
        falling back to a manager of its own."""
        clear_own_base_manager_name(ProductCascadeOrderedByFormattedName, monkeypatch)

        assert ProductCascadeOrderedByFormattedName._meta.base_manager_name is None
        assert isinstance(ProductCascadeOrderedByFormattedName._base_manager, FormattedNameManager)
        assert ProductCascadeOrderedByFormattedName.check() == []

    def test_a_base_manager_subclass_passes(self, monkeypatch):
        """A project that needs a base manager of its own is told to subclass `FormattedNameManager`,
        so subclassing has to pass."""

        class ArchivedAwareManager(FormattedNameManager):
            pass

        use_base_manager(ProductModelOrderingLookupFormattedName, ArchivedAwareManager(), monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []

    def test_a_manager_that_annotates_without_inheriting_passes(self, monkeypatch):
        """The requirement is the annotation, not one class. A manager that reaches the same result
        its own way builds a queryset the ordering compiles against, so the model is not in the
        state this reports, and saying otherwise would send a developer to fix working code."""

        class IndependentlyAnnotatingManager(models.Manager):
            def get_queryset(self):
                return super().get_queryset().annotate(**{FORMATTED_NAME: models.F("label")})

        use_base_manager(ProductModelOrderingLookupFormattedName, IndependentlyAnnotatingManager(), monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []

    def test_a_subclass_that_drops_the_annotation_is_reported(self, monkeypatch):
        """The other half of the same rule, and the one that would let the failure through. Inheriting
        `FormattedNameManager` proves nothing on its own: a `get_queryset` that builds a fresh queryset
        rather than narrowing `super()`'s loses the annotation, and the cascade delete fails exactly as
        it does with the manager Django builds."""

        class LosesTheAnnotationManager(FormattedNameManager):
            def get_queryset(self):
                return models.Manager.get_queryset(self)

        use_base_manager(ProductModelOrderingLookupFormattedName, LosesTheAnnotationManager(), monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert len(errors) == 1

    def test_ordering_by_the_lookup_expression_path_passes(self, monkeypatch):
        """The other fix. `label` is a real column, so the base manager Django built resolves the
        ordering without help and there is nothing to report."""
        use_plain_base_manager(ProductModelOrderingLookupFormattedName, monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["label"], monkeypatch)

        assert errors == []

    def test_an_unregistered_model_is_reported(self, monkeypatch):
        """Why this lives on the model rather than among the registry checks in `vueda.info.checks`.
        `Meta.ordering` applies to every queryset of a model whether or not anything registered it,
        and a cascade delete reaches a model no serializer or viewset has ever named.
        `ProductCascadeOrderedByFormattedName` is one of those.
        """
        from vueda.info.registration import get_all_registrations

        registered_models = {registration["serializer"].Meta.model for registration in get_all_registrations().values()}
        assert ProductCascadeOrderedByFormattedName not in registered_models

        use_plain_base_manager(ProductCascadeOrderedByFormattedName, monkeypatch)

        errors = [error for error in ProductCascadeOrderedByFormattedName.check() if error.id == "vueda_core.E017"]

        assert len(errors) == 1
        assert errors[0].obj is ProductCascadeOrderedByFormattedName

    @pytest.mark.parametrize(
        "term",
        [
            pytest.param("formatted_name", id="plain-name"),
            pytest.param("-formatted_name", id="descending"),
            pytest.param(models.F("formatted_name").asc(), id="ordering-expression"),
            pytest.param(Lower("formatted_name"), id="scalar-function"),
            pytest.param(
                models.Case(models.When(formatted_name="Apple", then=models.Value(0)), default=models.Value(1)),
                id="conditional-expression",
            ),
        ],
    )
    def test_every_term_shape_that_names_formatted_name_is_reported(self, term, monkeypatch):
        """`order_by()` takes more than a string, and `Meta.ordering` is handed to `order_by()`. Each
        of these compiles the same unresolvable sort into a base-manager queryset, so each has to be
        reported.

        Django's own `models.E015` reads only the plain strings — it skips every non-string term — so
        the three expression shapes are reported by nothing else at all. The conditional is why this
        check compiles the ordering rather than reading its terms: `formatted_name` appears only
        inside a `When` condition, which no walk of the term's field references reports.
        """
        use_plain_base_manager(ProductModelOrderingLookupFormattedName, monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, [term], monkeypatch)

        assert len(errors) == 1

    def test_a_term_django_already_rejects_is_left_at_one_message(self, monkeypatch):
        """`order_item__formatted_name` reaches OrderItem, which has no such column, so `models.E015`
        reports the term. The base-manager queryset does fail on it, but pointing at the base manager
        would send a developer to fix a manager when the term itself is what is wrong."""
        use_plain_base_manager(InventoryRecord, monkeypatch)
        monkeypatch.setattr(InventoryRecord._meta, "ordering", ["order_item__formatted_name"])

        errors = InventoryRecord.check()

        assert [error.id for error in errors] == ["models.E015"]

    def test_a_model_whose_default_manager_does_not_annotate_is_left_to_django(self, monkeypatch):
        """Nothing is withheld from `models.E015` in this state, so the ordering is already reported
        with an answer of its own. Adding a base-manager error on top would name a second manager to
        fix while the first one is still the reason nothing resolves."""
        use_default_manager(ProductModelOrderingLookupFormattedName, models.Manager(), monkeypatch)
        use_plain_base_manager(ProductModelOrderingLookupFormattedName, monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []

    def test_a_model_with_a_formatted_name_column_is_not_reported(self, monkeypatch):
        """A `GeneratedField` column is a real field on the table, so every manager resolves it and
        there is no annotation for a base manager to be missing."""
        use_plain_base_manager(ProductModelOrderingFormattedName, monkeypatch)

        errors = e017_errors_with_ordering(ProductModelOrderingFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []

    def test_a_base_manager_name_that_names_nothing_is_not_reported_here(self, monkeypatch):
        """Django raises `ValueError` for a `Meta.base_manager_name` no manager answers to. That
        declaration is broken whatever the ordering says, and reporting it as an ordering problem
        would point at the wrong line."""
        assert ProductModelOrderingLookupFormattedName._base_manager is not None
        monkeypatch.setattr(ProductModelOrderingLookupFormattedName._meta, "base_manager_name", "no_such_manager")
        monkeypatch.delitem(ProductModelOrderingLookupFormattedName._meta.__dict__, "base_manager")

        errors = e017_errors_with_ordering(ProductModelOrderingLookupFormattedName, ["formatted_name"], monkeypatch)

        assert errors == []


class TestFormattedNameDefaultManagerSystemChecks:
    """`vueda_core.E019` reports a model that reaches `formatted_name` through
    `formatted_name_lookup_expression` while its default manager does not annotate it.

    Nothing fails at import time in that state. `formatted_name` resolves only on the querysets
    `VuedaViewSet.get_queryset` builds, so filtering or ordering by it anywhere else raises
    `FieldError`. The check is a model check, so Django runs it once on every installed model whether
    or not a serializer or viewset names it.

    The models declared here live under `isolate_apps`, so a manager is declared the way a project
    would declare it, and no model in the installed apps reports the error on every `manage.py check`.
    """

    @pytest.fixture(autouse=True)
    def empty_registry(self):
        info.registration.get_empty_registry()
        yield
        info.registration.get_empty_registry()

    def test_a_declared_plain_manager_is_reported(self):
        """Declaring `objects` shadows the `FormattedNameManager` that `FormattedNameBaseModel`
        provides. Nothing registers this model, so the error has to come from the model check."""
        with isolate_apps("tests.features"):

            class PlainManagerLookupExpression(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = models.Manager()

                class Meta:
                    app_label = "features"

            errors = PlainManagerLookupExpression.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert errors[0].msg == (
            "PlainManagerLookupExpression reaches formatted_name through formatted_name_lookup_expression, "
            "but its default manager (objects, a Manager) does not annotate it."
        )
        assert "Subclass it instead of `models.Manager`" in errors[0].hint
        assert "as_manager()" not in errors[0].hint
        assert "Meta.default_manager_name" in errors[0].hint
        assert errors[0].obj is PlainManagerLookupExpression

    def test_formatted_name_none_inherited_from_an_abstract_base_is_reported(self):
        """`vueda_info.E009` only inspected a model that set `formatted_name = None` on its own class,
        so a model that inherited it was never checked. The model check reads the model's fields, so
        where the declaration lives makes no difference."""
        with isolate_apps("tests.features"):

            class NamedByLabel(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                class Meta:
                    abstract = True

            class InheritsLookupExpression(NamedByLabel):
                objects = models.Manager()

                class Meta:
                    app_label = "features"

            errors = InheritsLookupExpression.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert errors[0].obj is InheritsLookupExpression

    @pytest.mark.parametrize(
        ("ordering", "expected_ids"),
        [
            # Ordinary queries work. Filtering or ordering by formatted_name raises.
            pytest.param(["label"], ["vueda_core.E019"], id="ordering-names-something-else"),
            # Every query raises, and Django's own check skips a non-string term.
            pytest.param([models.F("formatted_name").asc()], ["vueda_core.E019"], id="ordering-expression"),
            # Django reports the term. The manager is a separate fault, so it is reported as well.
            pytest.param(["formatted_name"], ["models.E015", "vueda_core.E019"], id="plain-string-term"),
        ],
    )
    def test_every_ordering_is_reported(self, ordering, expected_ids, monkeypatch):
        use_default_manager(ProductModelOrderingLookupFormattedName, models.Manager(), monkeypatch)
        monkeypatch.setattr(ProductModelOrderingLookupFormattedName._meta, "ordering", ordering)

        errors = ProductModelOrderingLookupFormattedName.check()

        assert [error.id for error in errors] == expected_ids

    def test_a_model_registered_with_a_serializer_alone_is_reported_once(self, monkeypatch):
        """The registry checks used to report this model as `vueda_info.E009` too. The model check is
        now the only report, so the registry check has to stay quiet about the manager."""
        use_default_manager(ProductModelOrderingLookupFormattedName, models.Manager(), monkeypatch)
        monkeypatch.setattr(ProductModelOrderingLookupFormattedName._meta, "ordering", ["label"])
        info.register_serializer(ProductModelOrderingLookupFormattedNameSerializer)

        errors = ProductModelOrderingLookupFormattedName.check() + check_formatted_name_configuration(None)

        assert [error.id for error in errors] == ["vueda_core.E019"]

    def test_a_model_reached_as_an_expandable_child_is_reported_once(self, monkeypatch):
        """The registry checks also walked each `expandable_fields` child of a registered serializer,
        which was the second way the same model could be reported twice."""

        class OwnerExpandsLookupSerializer(VuedaSerializer):
            class Meta(VuedaSerializer.Meta):
                model = ProductCascadeOwner
                fields = ["id", *VuedaSerializer.Meta.fields]
                expandable_fields = {"lookup_row": (ProductModelOrderingLookupFormattedNameSerializer, {})}

        use_default_manager(ProductModelOrderingLookupFormattedName, models.Manager(), monkeypatch)
        monkeypatch.setattr(ProductModelOrderingLookupFormattedName._meta, "ordering", ["label"])
        info.register_serializer(OwnerExpandsLookupSerializer)

        errors = ProductModelOrderingLookupFormattedName.check() + check_formatted_name_configuration(None)

        assert [error.id for error in errors] == ["vueda_core.E019"]

    def test_a_manager_subclass_passes(self, monkeypatch):
        """The documented way to add manager behaviour of a project's own."""

        class ArchivedAwareManager(FormattedNameManager):
            pass

        use_default_manager(ProductModelOrderingLookupFormattedName, ArchivedAwareManager(), monkeypatch)

        assert ProductModelOrderingLookupFormattedName.check() == []

    def test_a_manager_that_annotates_without_inheriting_passes(self, monkeypatch):
        """The requirement is the annotation, not the class. `vueda_info.E009` reported this manager
        because it read the class."""

        class IndependentlyAnnotatingManager(models.Manager):
            def get_queryset(self):
                return super().get_queryset().annotate(**{FORMATTED_NAME: models.F("label")})

        use_default_manager(ProductModelOrderingLookupFormattedName, IndependentlyAnnotatingManager(), monkeypatch)

        assert ProductModelOrderingLookupFormattedName.check() == []

    def test_a_subclass_that_drops_the_annotation_is_reported(self, monkeypatch):
        """Inheriting `FormattedNameManager` proves nothing on its own. A `get_queryset` that builds a
        fresh queryset rather than narrowing `super()`'s loses the annotation."""

        class LosesTheAnnotationManager(FormattedNameManager):
            def get_queryset(self):
                return models.Manager.get_queryset(self)

        use_default_manager(ProductModelOrderingLookupFormattedName, LosesTheAnnotationManager(), monkeypatch)
        monkeypatch.setattr(ProductModelOrderingLookupFormattedName._meta, "ordering", ["label"])

        errors = ProductModelOrderingLookupFormattedName.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert "LosesTheAnnotationManager already subclasses FormattedNameManager" in errors[0].hint
        assert "Build on `super().get_queryset()`" in errors[0].hint
        assert "Subclass it instead of `models.Manager`" not in errors[0].hint

    def test_default_manager_name_moves_the_check_to_the_manager_it_replaced(self):
        """The model declares a plain `objects`, which would be its default without
        `Meta.default_manager_name`. Pointing that option at an annotating manager fixes the default
        manager, which the hint names. `objects` still builds querysets of its own, so it is then
        reported as a second manager, and that hint does not suggest `Meta.default_manager_name`
        again."""
        with isolate_apps("tests.features"):

            class SelectsAnnotatingManager(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = models.Manager()
                annotating = FormattedNameManager()

                class Meta:
                    app_label = "features"
                    default_manager_name = "annotating"

            errors = SelectsAnnotatingManager.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert errors[0].msg == (
            "SelectsAnnotatingManager reaches formatted_name through formatted_name_lookup_expression, "
            "but its manager objects (a Manager) does not annotate it."
        )
        assert "Meta.default_manager_name" not in errors[0].hint

    def test_default_manager_name_selecting_an_annotating_manager_passes(self):
        """With the replaced manager opted out, nothing is left to report."""
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class SelectsAnnotatingManagerWithExport(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = ExportManager()
                annotating = FormattedNameManager()

                class Meta:
                    app_label = "features"
                    default_manager_name = "annotating"

            errors = SelectsAnnotatingManagerWithExport.check()

        assert errors == []

    def test_a_plain_manager_whose_queryset_needs_a_request_is_reported(self, monkeypatch):
        """A queryset that can't be built at startup has no annotations to read, so the class answers.
        A plain `models.Manager` subclass gives no reason to think `formatted_name` resolves, and
        filtering by it raises on every request."""

        class RequestScopedManager(models.Manager):
            def get_queryset(self):
                raise RuntimeError("no request outside a request cycle")

        use_default_manager(ProductModelOrderingLookupFormattedName, RequestScopedManager(), monkeypatch)
        monkeypatch.setattr(ProductModelOrderingLookupFormattedName._meta, "ordering", ["label"])

        errors = ProductModelOrderingLookupFormattedName.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]

    def test_a_subclass_whose_queryset_needs_a_request_passes(self, monkeypatch):
        """The same unanswerable queryset on a `FormattedNameManager` subclass. Its class says it
        annotates, so the model is not reported."""

        class RequestScopedManager(FormattedNameManager):
            def get_queryset(self):
                raise RuntimeError("no request outside a request cycle")

        use_default_manager(ProductModelOrderingLookupFormattedName, RequestScopedManager(), monkeypatch)
        monkeypatch.setattr(ProductModelOrderingLookupFormattedName._meta, "ordering", ["label"])

        assert ProductModelOrderingLookupFormattedName.check() == []

    def test_a_misspelled_default_manager_name_does_not_crash_the_check(self):
        """`_meta.default_manager` raises `ValueError` when `Meta.default_manager_name` names a manager
        the model doesn't have. Model checks run on every installed model, so letting it escape would
        stop `manage.py check` with a traceback instead of a message."""
        with isolate_apps("tests.features"):

            class MisspelledDefaultManager(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                class Meta:
                    app_label = "features"
                    default_manager_name = "objcts"
                    ordering = ["formatted_name"]

            errors = MisspelledDefaultManager.check()

        assert "vueda_core.E019" not in [error.id for error in errors]

    def test_a_misspelled_default_manager_name_does_not_crash_the_base_manager_check(self):
        """Django's `models.E015` skips an expression term, so this ordering reaches the base-manager
        check, which compiles the ordering on the default manager too. With no default manager to
        read, it blames nothing on the base manager."""
        with isolate_apps("tests.features"):

            class MisspelledDefaultManagerExpressionOrdering(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                class Meta:
                    app_label = "features"
                    default_manager_name = "objcts"
                    ordering = [models.F("formatted_name").asc()]

            errors = MisspelledDefaultManagerExpressionOrdering.check()

        assert "vueda_core.E017" not in [error.id for error in errors]

    def test_a_model_with_a_formatted_name_column_is_not_reported(self, monkeypatch):
        """A `GeneratedField` column is a real field, so there is no annotation for a manager to be
        missing."""
        use_default_manager(ProductModelOrderingFormattedName, models.Manager(), monkeypatch)

        assert ProductModelOrderingFormattedName.check() == []


class TestFormattedNameOtherManagerSystemChecks:
    """`vueda_core.E019` reports every manager of a model that drops the `formatted_name`
    annotation, not only the default one.

    A second manager builds querysets of its own, so ordering or filtering them by `formatted_name`
    raises `FieldError` unless that manager annotates it too. Each model here declares `objects`
    first, because Django makes the first manager the model itself declares its default.
    """

    def test_a_plain_second_manager_is_reported_by_name(self):
        with isolate_apps("tests.features"):

            class PlainSecondManager(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                unfulfilled = models.Manager()

                class Meta:
                    app_label = "features"

            errors = PlainSecondManager.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert errors[0].msg == (
            "PlainSecondManager reaches formatted_name through formatted_name_lookup_expression, "
            "but its manager unfulfilled (a Manager) does not annotate it."
        )
        assert "`PlainSecondManager.unfulfilled`" in errors[0].hint
        assert "set `used_without_formatted_name = True`" in errors[0].hint
        # Pointing the option elsewhere does not fix a second manager.
        assert "Meta.default_manager_name" not in errors[0].hint
        assert errors[0].obj is PlainSecondManager

    def test_two_failing_managers_are_reported_once_each(self):
        """One `manage.py check` run lists every manager to fix."""
        with isolate_apps("tests.features"):

            class TwoPlainManagers(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = models.Manager()
                archived = models.Manager()

                class Meta:
                    app_label = "features"

            errors = TwoPlainManagers.check()

        assert [error.id for error in errors] == ["vueda_core.E019", "vueda_core.E019"]
        assert "its default manager (objects, a Manager)" in errors[0].msg
        assert "its manager archived (a Manager)" in errors[1].msg

    def test_managers_that_all_inherit_formatted_name_manager_pass(self):
        """A subclass and a manager built with `FormattedNameManager.from_queryset()` both annotate."""
        with isolate_apps("tests.features"):

            class LabelQuerySet(models.QuerySet):
                pass

            class ActiveManager(FormattedNameManager):
                pass

            class AllManagersAnnotate(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = ActiveManager()
                by_queryset = FormattedNameManager.from_queryset(LabelQuerySet)()

                class Meta:
                    app_label = "features"

            errors = AllManagersAnnotate.check()

        assert errors == []

    def test_a_manager_built_with_as_manager_gets_the_from_queryset_replacement(self):
        """`as_manager()` has no base to pass, so the hint names the replacement, built from the
        model's own queryset class."""
        with isolate_apps("tests.features"):

            class LabelQuerySet(models.QuerySet):
                pass

            class AsManagerSecond(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                labelled = LabelQuerySet.as_manager()

                class Meta:
                    app_label = "features"

            errors = AsManagerSecond.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert "its manager labelled" in errors[0].msg
        assert "`LabelQuerySet.as_manager()` has no base to pass" in errors[0].hint
        assert "`FormattedNameManager.from_queryset(LabelQuerySet)()`" in errors[0].hint
        assert "Subclass it instead of `models.Manager`" not in errors[0].hint

    def test_an_opted_out_second_manager_passes(self):
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class OptedOutSecond(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                export = ExportManager()

                class Meta:
                    app_label = "features"
                    ordering = ["label"]

            errors = OptedOutSecond.check()

        assert errors == []

    def test_a_subclass_that_sets_the_attribute_back_to_false_is_checked_again(self):
        """The attribute is inherited, so the parent stays opted out while the subclass is reported."""
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class ReportManager(ExportManager):
                used_without_formatted_name = False

            class ResetsTheOptOut(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                export = ExportManager()
                report = ReportManager()

                class Meta:
                    app_label = "features"

            errors = ResetsTheOptOut.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert "its manager report (a ReportManager)" in errors[0].msg

    @pytest.mark.parametrize("value", [1, "yes"])
    def test_a_value_other_than_true_does_not_opt_out(self, value):
        """A typo must not switch the check off, so only `True` counts."""
        with isolate_apps("tests.features"):

            class AlmostOptedOutManager(models.Manager):
                used_without_formatted_name = value

            class AlmostOptedOut(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                export = AlmostOptedOutManager()

                class Meta:
                    app_label = "features"

            errors = AlmostOptedOut.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert "its manager export" in errors[0].msg

    def test_the_default_manager_cannot_opt_out(self):
        """Related managers, the admin, and `dumpdata` build querysets from the default manager, so
        the attribute changes nothing there. The message says so."""
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class OptedOutDefault(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = ExportManager()

                class Meta:
                    app_label = "features"

            errors = OptedOutDefault.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert errors[0].msg == (
            "OptedOutDefault reaches formatted_name through formatted_name_lookup_expression, but its "
            "default manager (objects, an ExportManager) does not annotate it. used_without_formatted_name "
            "does not apply to a default manager."
        )
        # A second `objects` declared above this one would replace it, so the manager needs a new name.
        assert "Rename the opted-out manager" in errors[0].hint

    def test_an_opted_out_manager_declared_first_is_told_to_move_below_objects(self):
        """Django makes the first manager a model declares its default, ahead of the `objects` that
        `VuedaModel` provides."""
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class ExportDeclaredFirst(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                export = ExportManager()

                class Meta:
                    app_label = "features"

            errors = ExportDeclaredFirst.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert "its default manager (export, an ExportManager)" in errors[0].msg
        assert "Declare `objects = FormattedNameManager()` above export" in errors[0].hint

    def test_an_opted_out_manager_selected_by_default_manager_name_is_told_to_change_the_option(self):
        """`Meta.default_manager_name` overrides declaration order, so moving `objects` above the
        opted-out manager would change nothing."""
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class ExportSelectedByName(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                export = ExportManager()

                class Meta:
                    app_label = "features"
                    default_manager_name = "export"

            errors = ExportSelectedByName.check()

        assert [error.id for error in errors] == ["vueda_core.E019"]
        assert "its default manager (export, an ExportManager)" in errors[0].msg
        assert "`Meta.default_manager_name` selects export" in errors[0].hint
        assert "Declare `objects = FormattedNameManager()`" not in errors[0].hint


class TestFormattedNameOptedOutManagerOrderingSystemChecks:
    """`vueda_core.E020` reports an opted-out manager whose querysets cannot compile the model's
    `Meta.ordering`.

    Django applies `Meta.ordering` to the querysets of every manager. When it names `formatted_name`,
    every query from a manager that adds no annotation raises `FieldError`, even a plain `all()`.

    Each model selects `objects` as its base manager, so `vueda_core.E017` stays quiet about the same
    ordering.
    """

    @pytest.mark.parametrize(
        "ordering",
        [
            pytest.param(["formatted_name"], id="plain-string-term"),
            pytest.param([models.F("formatted_name").desc()], id="ordering-expression"),
        ],
    )
    def test_an_opted_out_manager_that_keeps_the_ordering_is_reported(self, ordering):
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class OrderedByFormattedName(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                export = ExportManager()

                class Meta:
                    app_label = "features"
                    base_manager_name = "objects"

            OrderedByFormattedName._meta.ordering = ordering

            errors = OrderedByFormattedName.check()

        assert [error.id for error in errors] == ["vueda_core.E020"]
        assert errors[0].msg == (
            "OrderedByFormattedName.Meta.ordering needs the formatted_name annotation to compile, but its "
            "manager export (an ExportManager) sets used_without_formatted_name and adds none."
        )
        assert "`OrderedByFormattedName.export`" in errors[0].hint
        assert errors[0].obj is OrderedByFormattedName

    def test_an_opted_out_manager_with_its_own_order_by_passes(self):
        """An `order_by()` in the manager replaces `Meta.ordering` on its querysets."""
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

                def get_queryset(self):
                    return super().get_queryset().order_by("pk")

            class ExportOrdersItself(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                export = ExportManager()

                class Meta:
                    app_label = "features"
                    base_manager_name = "objects"
                    ordering = ["formatted_name"]

            errors = ExportOrdersItself.check()

        assert errors == []

    def test_an_opted_out_manager_that_annotates_anyway_passes(self):
        """The attribute says the annotation is not needed. A manager that adds it regardless still
        compiles the ordering."""
        with isolate_apps("tests.features"):

            class AnnotatingExportManager(FormattedNameManager):
                used_without_formatted_name = True

            class ExportAnnotates(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = FormattedNameManager()
                export = AnnotatingExportManager()

                class Meta:
                    app_label = "features"
                    base_manager_name = "objects"
                    ordering = ["formatted_name"]

            errors = ExportAnnotates.check()

        assert errors == []

    def test_an_ordering_the_default_manager_cannot_compile_is_left_to_the_other_checks(self):
        """With a plain default manager, the ordering fails for every manager. `models.E015` reports
        the term and `vueda_core.E019` reports the default manager. Naming the opted-out manager too
        would send a developer to the wrong place first."""
        with isolate_apps("tests.features"):

            class ExportManager(models.Manager):
                used_without_formatted_name = True

            class NothingAnnotates(VuedaModel):
                label = models.CharField(max_length=255)

                formatted_name = None
                formatted_name_lookup_expression = "label"

                objects = models.Manager()
                export = ExportManager()

                class Meta:
                    app_label = "features"
                    ordering = ["formatted_name"]

            errors = NothingAnnotates.check()

        assert [error.id for error in errors] == ["models.E015", "vueda_core.E019"]


@pytest.mark.django_db
class TestModelOrderingRelatedFormattedName:
    """CartOrderingRelatedFormattedNameViewSet orders by `Lower("customer__formatted_name")`: the
    formatted name of a related model rather than of the model being listed, read by a scalar function
    rather than named outright.

    Customer reaches its formatted name through `formatted_name_lookup_expression`, and
    `VuedaOrderingFilter` rewrites the path to the column behind it before the query runs, so the
    ordering is real and the metadata should advertise it — under the name the client sends, not the
    path the server resolves it to.

    The term is one Django accepts in `order_by()` but that carries neither a "-" prefix nor an
    `.asc()`/`.desc()` of its own, so the metadata has to read the field name out of the expression and
    treat the term as ascending, which is how such a term sorts.
    """

    @pytest.fixture(autouse=True)
    def register_cart(self):
        info.registration.get_empty_registry()
        info.register(CartSerializer, CartOrderingRelatedFormattedNameViewSet)
        yield
        info.registration.get_empty_registry()

    def test_default_names_the_related_formatted_name(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "cart")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        # Not "customer.data.formatted_name": the lookup expression is how the server reaches the
        # value, not something the client knows about or could send back.
        assert model_ordering["default"] == ["customer.formatted_name"], response_body(response)

    def test_fields_carries_it_with_the_looked_up_type(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "cart")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        # The type comes from the column the lookup expression lands on (CustomerData.formatted_name,
        # a CharField), and `ascending` from its place in the default ordering — true here because a
        # bare expression sorts ascending. The entry exists at all only because the default ordering
        # names the field; `ordering_fields` doesn't list it.
        assert "customer.data.formatted_name" not in fields_by_name, response_body(response)
        assert fields_by_name["customer.formatted_name"] == {
            "name": "customer.formatted_name",
            "type": "alpha",
            "ascending": True,
        }, response_body(response)


@pytest.mark.django_db
class TestModelOrderingRelatedFormattedNameThatCannotBeFollowed:
    """CartItemOrderingRelatedFormattedNameViewSet offers formatted_name across two relations.

    `cart__customer__formatted_name` reaches Customer, which has a lookup expression, so the path is
    followed over both hops and advertised. `cart__formatted_name` reaches Cart, which computes its
    formatted name with a `get_formatted_name()` method — nothing for a query to reach at any number
    of hops, so it is left out and reported by `vueda_info.E006` instead.
    """

    @pytest.fixture(autouse=True)
    def register_cart_item(self):
        info.registration.get_empty_registry()
        info.register(CartItemSerializer, CartItemOrderingRelatedFormattedNameViewSet)
        yield
        info.registration.get_empty_registry()

    def test_a_multi_hop_path_is_advertised(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "cartitem")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        fields_by_name = {field["name"]: field for field in model_ordering["fields"]}

        # No `ascending`: the viewset declares no `ordering`, so this is offered for explicit `?o=`
        # requests without being part of any default ordering.
        assert fields_by_name["cart.customer.formatted_name"] == {
            "name": "cart.customer.formatted_name",
            "type": "alpha",
        }, response_body(response)

    def test_a_method_backed_related_formatted_name_is_not_advertised(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "cartitem")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        names = [field["name"] for field in model_ordering["fields"]]

        assert "cart.formatted_name" not in names, response_body(response)

        # The rest of `ordering_fields` survives, so one unusable entry doesn't cost the client the
        # fields it can use.
        assert "quantity" in names, response_body(response)


@pytest.mark.django_db
class TestModelOrderingMultiValuedRelatedFormattedName:
    """CartOrderingMultiValuedFormattedNameViewSet offers `cart_items__formatted_name`, which reaches
    CartItem across a reverse foreign key.

    CartItem has a lookup expression, so the path could be rewritten — but the join would produce a row
    per cart item and multiply the rows the list returns. The path is refused for that reason rather
    than followed, so the metadata leaves it out and `vueda_info.E006` reports it.
    """

    @pytest.fixture(autouse=True)
    def register_cart(self):
        info.registration.get_empty_registry()
        info.register(CartSerializer, CartOrderingMultiValuedFormattedNameViewSet)
        yield
        info.registration.get_empty_registry()

    def test_multi_valued_related_formatted_name_is_not_advertised(self, api_client, settings):
        response = get_model_ordering_response(api_client, settings, "store", "cart")

        assert response.status_code == HTTPStatus.OK, response_body(response)
        model_ordering = response.data["model_ordering"]

        names = [field["name"] for field in model_ordering["fields"]]

        assert "cart_items.formatted_name" not in names, response_body(response)
        assert "last_modified" in names, response_body(response)
