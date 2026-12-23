"""
A write links, and the field choices endpoint offers, the related rows that the user may list.

Those rows are the related viewset's ``get_queryset()`` for a ``list`` request, narrowed by the related model's row
rules, within the field's own queryset. A plain relation field, a many-to-many field, and a pk-only nested entry
all accept the same rows. A row outside them fails like an unknown key. A value that the saved row already holds
always passes. A field that declares ``links_any_row=True`` lets a write link any row of its queryset.
"""

from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.db import connection
from django.db import transaction
from django.db.models import Q
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import serializers
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory
from rest_framework.test import force_authenticate

from tests.conftest import TEST_PASSWORD
from tests.inline import models as inline_models
from tests.store import models
from vueda.core.permissions import BaseRowLevelPermissions
from vueda.core.serializers import VuedaPrimaryKeyRelatedField
from vueda.core.serializers import VuedaSerializer
from vueda.core.serializers import VuedaSlugRelatedField
from vueda.core.serializers.fields import VuedaRelatedFieldMixin
from vueda.core.viewsets import VuedaViewSet
from vueda.info import registration


pytestmark = pytest.mark.django_db
User = get_user_model()
UNKNOWN_PK = 99999999
CHANGED_QUANTITY = 2


class CustomerSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.Customer
        fields = ["id", "user"]


class SpecialCareSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.SpecialCare
        fields = ["id", "code"]


class CartItemSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.CartItem
        fields = ["id", "product_option", "quantity"]


class CartSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.Cart
        fields = ["id", "customer", "reserved_until"]
        expandable_fields = {
            "customer": CustomerSerializer,
            "cart_items": (CartItemSerializer, {"many": True}),
        }


class ProductSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = models.Product
        fields = ["id", "name", "distributor", "tangible_type", "order_between", "special_care"]
        expandable_fields = {"special_care": (SpecialCareSerializer, {"many": True})}


def view_for(serializer, hidden=None):
    """Return a viewset for ``serializer`` whose ``get_queryset()`` leaves out ``hidden``."""

    class ViewSet(VuedaViewSet):
        queryset = serializer.Meta.model.objects.all()
        serializer_class = serializer

        def get_queryset(self):
            queryset = super().get_queryset()
            return queryset if hidden is None else queryset.exclude(pk=hidden.pk)

    return ViewSet


def register(monkeypatch, serializer, view):
    monkeypatch.setitem(
        registration._registry,
        serializer.Meta.model._meta.label_lower,
        {"serializer": serializer, "viewset": view},
    )


def hide_by_row_rule(monkeypatch, model, hidden):
    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_queryset(cls, queryset, perm, user, perm_type):
            return ~Q(pk=hidden.pk)

    monkeypatch.setattr(model, "RowLevelPermissions", RowLevelPermissions, raising=False)


def make_customer(name):
    return models.Customer.objects.create(
        user=User.objects.create_user(email=f"{name}@domain.invalid", name=name, password=TEST_PASSWORD)
    )


def make_product(name, distributor=None):
    return models.Product.objects.create(
        distributor=distributor or models.Distributor.objects.create(name=f"{name} distributor", description=""),
        tangible_type=models.TangibleType.objects.first(),
        name=name,
        order_between=(1, 10),
    )


@pytest.fixture(params=["foreign-key", "many-to-many"])
def world(request, monkeypatch, user_with_permissions):
    """
    A parent row and four related rows: one that the user may link, one that the related viewset hides, one that
    a row rule hides, and one that the parent links already.
    """
    if request.param == "foreign-key":
        related_model, related_serializer, parent_serializer = models.Customer, CustomerSerializer, CartSerializer
        current, allowed, view_hidden, rule_hidden = (
            make_customer(name) for name in ("current", "allowed", "view-hidden", "rule-hidden")
        )
        parent = models.Cart.objects.create(customer=current)
        field = "customer"
        permissions = ["store.update_cart", "store.read_cart", "store.list_customer"]
        invalid = {"reserved_until": "not a time"}
    else:
        related_model, related_serializer, parent_serializer = (
            models.SpecialCare,
            SpecialCareSerializer,
            ProductSerializer,
        )
        current, allowed, view_hidden, rule_hidden = (
            models.SpecialCare.objects.create(code=code)
            for code in ("current", "allowed", "view-hidden", "rule-hidden")
        )
        parent = make_product("Parent")
        parent.special_care.add(current)
        field = "special_care"
        permissions = ["store.update_product", "store.read_product", "store.list_specialcare"]
        invalid = {"name": None}

    related_view = view_for(related_serializer, hidden=view_hidden)
    register(monkeypatch, related_serializer, related_view)
    hide_by_row_rule(monkeypatch, related_model, rule_hidden)
    parent_view = view_for(parent_serializer)
    register(monkeypatch, parent_serializer, parent_view)
    return SimpleNamespace(
        kind=request.param,
        many=request.param == "many-to-many",
        user_with_permissions=user_with_permissions,
        user=user_with_permissions(*permissions),
        permissions=permissions,
        parent=parent,
        parent_serializer=parent_serializer,
        parent_view=parent_view,
        related_model=related_model,
        related_serializer=related_serializer,
        field=field,
        invalid=invalid,
        current=current,
        allowed=allowed,
        view_hidden=view_hidden,
        rule_hidden=rule_hidden,
    )


def submit(world, value, pk_only=False, method="patch", data=None, user=None):
    """Send ``value`` for the world's relation field, as a key or as a pk-only nested entry."""
    entry = {"id": value} if pk_only else value
    payload = {**(data or {}), world.field: [entry] if world.many else entry}
    path = f"/linkable/?nw={world.field}" if pk_only else "/linkable/"
    request = getattr(APIRequestFactory(), method)(path, payload, format="json")
    force_authenticate(request, user=user or world.user)
    action = {"put": "update", "patch": "partial_update"}[method]
    with transaction.atomic():
        return world.parent_view.as_view({method: action})(request, pk=world.parent.pk)


def linked_pks(world):
    world.parent.refresh_from_db()
    if world.many:
        return set(world.parent.special_care.values_list("pk", flat=True))
    return {world.parent.customer_id}


@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
def test_links_a_row_that_the_user_may_list(world, pk_only):
    response = submit(world, world.allowed.pk, pk_only=pk_only)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert world.allowed.pk in linked_pks(world)


@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
@pytest.mark.parametrize("hidden", ["view_hidden", "rule_hidden"])
def test_refuses_a_hidden_row_with_the_error_of_an_unknown_key(world, pk_only, hidden):
    row = getattr(world, hidden)
    before = linked_pks(world)

    refused = submit(world, row.pk, pk_only=pk_only)
    unknown = submit(world, UNKNOWN_PK, pk_only=pk_only)

    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert unknown.status_code == status.HTTP_400_BAD_REQUEST, unknown.data
    assert str(refused.data[world.field]).replace(str(row.pk), "<pk>") == str(unknown.data[world.field]).replace(
        str(UNKNOWN_PK), "<pk>"
    )
    assert linked_pks(world) == before


def without_pks(detail, *pks):
    """Return ``detail`` as text, with each of ``pks`` replaced by a placeholder."""
    text = str(detail)
    for pk in pks:
        text = text.replace(str(pk), "<pk>")
    return text


@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
@pytest.mark.parametrize("hidden", ["view_hidden", "rule_hidden"])
def test_a_hidden_row_next_to_another_error_fails_like_an_unknown_key(world, pk_only, hidden):
    row = getattr(world, hidden)

    refused = submit(world, row.pk, pk_only=pk_only, data=world.invalid)
    unknown = submit(world, UNKNOWN_PK, pk_only=pk_only, data=world.invalid)

    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert world.field in refused.data
    for name in (world.field, *world.invalid):
        assert without_pks(refused.data[name], row.pk) == without_pks(unknown.data[name], UNKNOWN_PK)


@pytest.mark.parametrize("world", ["many-to-many"], indirect=True)
def test_several_hidden_rows_fail_like_several_unknown_keys(world):
    hidden = (world.view_hidden.pk, world.rule_hidden.pk)
    unknown = (UNKNOWN_PK, UNKNOWN_PK + 1)

    responses = []
    for pks in (hidden, unknown):
        request = APIRequestFactory().patch("/linkable/", {world.field: list(pks)}, format="json")
        force_authenticate(request, user=world.user)
        with transaction.atomic():
            responses.append(world.parent_view.as_view({"patch": "partial_update"})(request, pk=world.parent.pk))

    refused, missing = responses
    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert without_pks(refused.data[world.field], *hidden) == without_pks(missing.data[world.field], *unknown)


def test_choices_offer_exactly_the_rows_that_a_write_accepts(world, api_client):
    parent_meta = world.parent._meta
    api_client.force_authenticate(user=world.user)
    response = api_client.get(
        reverse("info.model_info_choices-list", args=(parent_meta.app_label, parent_meta.model_name, world.field)),
        {"page_size": 100},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK, response.data
    offered = {int(option["value"]) for option in response.data["results"]}

    accepted = set()
    for row in world.related_model.objects.exclude(pk=world.current.pk):
        with transaction.atomic():
            if submit(world, row.pk).status_code == status.HTTP_200_OK:
                accepted.add(row.pk)
            transaction.set_rollback(True)

    assert world.allowed.pk in accepted
    assert not accepted & {world.view_hidden.pk, world.rule_hidden.pk}
    assert offered - {world.current.pk} == accepted


class SearchProductSerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        # product__name is multi-valued, so the search matches it inside a subquery of the field's options.
        extra_kwargs = {"special_care": {"search_fields": ["code", "product__name"]}}


@pytest.mark.parametrize("world", ["many-to-many"], indirect=True)
@pytest.mark.parametrize(
    ("search", "expected"),
    [
        pytest.param("hidden", set(), id="code"),
        pytest.param("Parent", {"current", "allowed"}, id="multi-valued-path"),
    ],
)
def test_a_choices_search_offers_only_the_rows_that_a_write_accepts(world, monkeypatch, api_client, search, expected):
    # Every row is linked to the product named "Parent", so a search for that name matches each of them.
    world.parent.special_care.add(world.allowed, world.view_hidden, world.rule_hidden)
    register(monkeypatch, SearchProductSerializer, view_for(SearchProductSerializer))
    api_client.force_authenticate(user=world.user)

    response = api_client.get(
        reverse("info.model_info_choices-list", args=("store", "product", world.field)),
        {"s": search, "page_size": 100},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    offered = {int(option["value"]) for option in response.data["results"]}
    assert offered == {getattr(world, name).pk for name in expected}


@pytest.mark.parametrize("world", ["foreign-key"], indirect=True)
def test_the_related_viewset_lists_rows_for_a_request_without_query_parameters(world, monkeypatch, api_client):
    """The related viewset's rows do not depend on the query parameters of the write or the choices request."""

    class ParameterScopedViewSet(view_for(world.related_serializer)):
        def get_queryset(self):
            queryset = super().get_queryset()
            return queryset.none() if self.request.query_params else queryset

    register(monkeypatch, world.related_serializer, ParameterScopedViewSet)

    response = submit(world, world.allowed.pk, pk_only=True)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert linked_pks(world) == {world.allowed.pk}
    parent_meta = world.parent._meta
    api_client.force_authenticate(user=world.user)
    choices = api_client.get(
        reverse("info.model_info_choices-list", args=(parent_meta.app_label, parent_meta.model_name, world.field)),
        {"page_size": 100},
    )
    assert choices.status_code == status.HTTP_200_OK, choices.data
    assert str(world.allowed.pk) in {option["value"] for option in choices.data["results"]}


@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
def test_without_a_registered_viewset_only_row_rules_narrow_the_rows(world, monkeypatch, pk_only):
    monkeypatch.delitem(registration._registry, world.related_model._meta.label_lower)

    assert submit(world, world.view_hidden.pk, pk_only=pk_only).status_code == status.HTTP_200_OK
    assert submit(world, world.rule_hidden.pk, pk_only=pk_only).status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.parametrize("registered", [True, False], ids=["viewset", "no-viewset"])
@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
def test_a_user_without_list_cannot_link_a_new_row(world, monkeypatch, api_client, registered, pk_only):
    if not registered:
        monkeypatch.delitem(registration._registry, world.related_model._meta.label_lower)
    user = world.user_with_permissions(*(name for name in world.permissions if ".list_" not in name))

    response = submit(world, world.allowed.pk, pk_only=pk_only, user=user)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert world.field in response.data
    api_client.force_authenticate(user=user)
    parent_meta = world.parent._meta
    choices = api_client.get(
        reverse("info.model_info_choices-list", args=(parent_meta.app_label, parent_meta.model_name, world.field))
    )
    assert choices.status_code == status.HTTP_403_FORBIDDEN, choices.data


def test_pk_only_entry_refuses_a_row_that_limit_choices_to_excludes(monkeypatch, user_with_permissions):
    current, allowed, excluded = (make_customer(name) for name in ("current", "allowed", "excluded"))
    cart = models.Cart.objects.create(customer=current)
    register(monkeypatch, CustomerSerializer, view_for(CustomerSerializer))
    monkeypatch.setattr(models.Cart._meta.get_field("customer").remote_field, "limit_choices_to", ~Q(pk=excluded.pk))
    world = SimpleNamespace(
        many=False,
        field="customer",
        parent=cart,
        parent_view=view_for(CartSerializer),
        user=user_with_permissions("store.update_cart", "store.list_customer"),
    )

    assert submit(world, excluded.pk, pk_only=True).status_code == status.HTTP_400_BAD_REQUEST
    assert submit(world, allowed.pk, pk_only=True).status_code == status.HTTP_200_OK


@pytest.mark.parametrize("hidden", ["view_hidden", "rule_hidden"])
@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
def test_put_resubmits_an_unchanged_value_after_the_user_loses_access(world, hidden, pk_only):
    row = getattr(world, hidden)
    if world.many:
        world.parent.special_care.set([row])
        data = {
            "name": world.parent.name,
            "distributor": world.parent.distributor_id,
            "tangible_type": world.parent.tangible_type_id,
            "order_between": [1, 10],
        }
    else:
        world.parent.customer = row
        world.parent.save()
        data = {}

    response = submit(world, row.pk, pk_only=pk_only, method="put", data=data)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert linked_pks(world) == {row.pk}


@pytest.fixture
def cart_with_item(monkeypatch, user_with_permissions):
    """A cart whose item links a product option that the product option viewset hides."""
    product = make_product("Product")
    allowed_option, hidden_option = (
        models.ProductOption.objects.create(product=product, name=name, sku=name, gtin=name)
        for name in ("allowed", "hidden")
    )
    customer = make_customer("owner")
    cart = models.Cart.objects.create(customer=customer)
    item = models.CartItem.objects.create(cart=cart, product_option=hidden_option, quantity=1)

    class ProductOptionSerializer(VuedaSerializer):
        class Meta(VuedaSerializer.Meta):
            model = models.ProductOption
            fields = ["id", "name"]

    register(monkeypatch, ProductOptionSerializer, view_for(ProductOptionSerializer, hidden=hidden_option))
    register(monkeypatch, CustomerSerializer, view_for(CustomerSerializer))
    return SimpleNamespace(
        cart=cart,
        item=item,
        allowed_option=allowed_option,
        hidden_option=hidden_option,
        user=user_with_permissions(
            "store.update_cart",
            "store.list_customer",
            "store.list_productoption",
            "store.create_cartitem",
            "store.update_cartitem",
            "store.list_cartitem",
        ),
    )


def put_cart_items(cart_with_item, items):
    request = APIRequestFactory().put(
        "/linkable/?nw=cart_items",
        {"customer": cart_with_item.cart.customer_id, "cart_items": items},
        format="json",
    )
    force_authenticate(request, user=cart_with_item.user)
    with transaction.atomic():
        return view_for(CartSerializer).as_view({"put": "update"})(request, pk=cart_with_item.cart.pk)


def test_nested_child_row_resubmits_an_unchanged_value_after_the_user_loses_access(cart_with_item):
    response = put_cart_items(
        cart_with_item,
        [
            {
                "id": cart_with_item.item.pk,
                "product_option": cart_with_item.hidden_option.pk,
                "quantity": CHANGED_QUANTITY,
            }
        ],
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    cart_with_item.item.refresh_from_db()
    assert cart_with_item.item.quantity == CHANGED_QUANTITY
    assert cart_with_item.item.product_option_id == cart_with_item.hidden_option.pk


def nested_validation_queries(cart_with_item, items):
    """Return the number of queries that validating a ``PATCH`` of the cart's ``items`` runs."""
    payload = {"cart_items": [{"id": item.pk, "quantity": CHANGED_QUANTITY} for item in items]}
    request = Request(
        APIRequestFactory().patch("/linkable/?nw=cart_items", payload, format="json"), parsers=[JSONParser()]
    )
    request.user = cart_with_item.user
    view = view_for(CartSerializer)(request=request, args=(), kwargs={"pk": cart_with_item.cart.pk}, format_kwarg=None)
    view.action = "partial_update"
    serializer = view.get_serializer(cart_with_item.cart, data=payload, partial=True)
    with CaptureQueriesContext(connection) as queries:
        assert serializer.is_valid(), serializer.errors
    return len(queries)


def test_nested_child_rows_find_their_saved_rows_in_one_query(cart_with_item):
    items = [cart_with_item.item] + [
        models.CartItem.objects.create(
            cart=cart_with_item.cart, product_option=cart_with_item.allowed_option, quantity=1
        )
        for _ in range(2)
    ]
    # Django loads the user's permissions at the first check and keeps them, so load them before counting.
    cart_with_item.user.get_all_permissions()

    assert nested_validation_queries(cart_with_item, items) == nested_validation_queries(cart_with_item, items[:1])


@pytest.mark.parametrize("existing", [False, True], ids=["new-row", "existing-row"])
def test_nested_child_row_refuses_a_hidden_row(cart_with_item, existing):
    entry = {"product_option": cart_with_item.hidden_option.pk, "quantity": CHANGED_QUANTITY}
    if existing:
        # The saved item links the allowed option, so the hidden option is a new link for it.
        cart_with_item.item.product_option = cart_with_item.allowed_option
        cart_with_item.item.save()
        entry["id"] = cart_with_item.item.pk
    items_before = list(models.CartItem.objects.values("pk", "product_option_id", "quantity"))

    response = put_cart_items(cart_with_item, [entry])

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert "cart_items" in response.data
    assert list(models.CartItem.objects.values("pk", "product_option_id", "quantity")) == items_before


@pytest.fixture
def order_world(monkeypatch, user_with_permissions):
    """An order item, and an order whose workflow state grants a group ``list`` on orders."""
    from vueda.workflow.models import State
    from vueda.workflow.models import StatePermission

    customer = make_customer("owner")
    order_state = models.OrderState.objects.get(code="new")
    current, granted = (
        models.CustomerOrder.objects.create(
            customer=customer, order_state=order_state, order_number=number, shipping_method="free"
        )
        for number in (4661, 4662)
    )
    option = models.ProductOption.objects.create(product=make_product("Product"), name="Option", sku="o", gtin="o")
    item = models.OrderItem.objects.create(customer_order=current, product_option=option, quantity=1)
    group = Group.objects.create(name="Order listers by state")
    StatePermission.objects.filter(state__workflow=granted.workflow).delete()
    StatePermission.objects.create(
        state=State.objects.get(workflow=granted.workflow, code="new"),
        permission=Permission.objects.get(content_type=granted.get_content_type(), codename="list_customerorder"),
        group=group,
        grant_or_deny=True,
    )

    class OrderSerializer(VuedaSerializer):
        class Meta(VuedaSerializer.Meta):
            model = models.CustomerOrder
            fields = ["id", "shipping_method"]

    class ItemSerializer(VuedaSerializer):
        class Meta(VuedaSerializer.Meta):
            model = models.OrderItem
            fields = ["id", "customer_order", "quantity"]

    register(monkeypatch, OrderSerializer, view_for(OrderSerializer))
    item_view = view_for(ItemSerializer)
    register(monkeypatch, ItemSerializer, item_view)
    return SimpleNamespace(
        item=item, granted=granted, item_view=item_view, group=group, user_with_permissions=user_with_permissions
    )


@pytest.mark.parametrize("in_group", [True, False], ids=["state-grant", "no-grant"])
def test_a_workflow_state_grant_of_list_lets_a_user_link_a_row(order_world, api_client, in_group):
    groups = [order_world.group.name] if in_group else []
    user = order_world.user_with_permissions("store.update_orderitem", "store.read_orderitem", groups=groups)
    request = APIRequestFactory().patch("/linkable/", {"customer_order": order_world.granted.pk}, format="json")
    force_authenticate(request, user=user)
    with transaction.atomic():
        response = order_world.item_view.as_view({"patch": "partial_update"})(request, pk=order_world.item.pk)

    assert response.status_code == (status.HTTP_200_OK if in_group else status.HTTP_400_BAD_REQUEST), response.data
    api_client.force_authenticate(user=user)
    choices = api_client.get(reverse("info.model_info_choices-list", args=("store", "orderitem", "customer_order")))
    assert choices.status_code == (status.HTTP_200_OK if in_group else status.HTTP_403_FORBIDDEN), choices.data
    if in_group:
        assert str(order_world.granted.pk) in {option["value"] for option in choices.data["results"]}


@pytest.mark.parametrize("existing", [False, True], ids=["new-row", "existing-row"])
def test_nested_child_row_refuses_a_hidden_row_next_to_another_error_like_an_unknown_key(cart_with_item, existing):
    cart_with_item.item.product_option = cart_with_item.allowed_option
    cart_with_item.item.save()

    def entry(product_option):
        item = {"product_option": product_option, "quantity": "not a number"}
        if existing:
            item["id"] = cart_with_item.item.pk
        return item

    refused = put_cart_items(cart_with_item, [entry(cart_with_item.hidden_option.pk)])
    unknown = put_cart_items(cart_with_item, [entry(UNKNOWN_PK)])

    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert "product_option" in refused.data["cart_items"][0]
    assert without_pks(refused.data["cart_items"], cart_with_item.hidden_option.pk) == without_pks(
        unknown.data["cart_items"], UNKNOWN_PK
    )


class InlineNoteSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = inline_models.InlineNote
        fields = ["id", "name", "parent"]


class InlineParentSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = inline_models.InlineParent
        fields = ["id", "name"]
        expandable_fields = {"note": InlineNoteSerializer}


@pytest.mark.parametrize("with_key", [True, False], ids=["with-key", "without-key"])
def test_reverse_one_to_one_row_without_a_key_is_validated_as_a_new_row(monkeypatch, user_with_permissions, with_key):
    """
    A reverse one-to-one row without a primary key replaces the saved child, so validation applies the rule to each
    value that the row sets. A row with the saved child's key keeps the child's unchanged values.
    """
    parent = inline_models.InlineParent.objects.create(name="Parent")
    note = inline_models.InlineNote.objects.create(parent=parent, name="Note")
    # The note links its parent, which the parent viewset does not list.
    register(monkeypatch, InlineParentSerializer, view_for(InlineParentSerializer, hidden=parent))
    entry = {"name": "Changed", "parent": parent.pk}
    if with_key:
        entry["id"] = note.pk
    payload = {"name": parent.name, "note": entry}
    request = Request(APIRequestFactory().put("/linkable/?nw=note", payload, format="json"), parsers=[JSONParser()])
    request.user = user_with_permissions(
        "inline.update_inlineparent", "inline.list_inlineparent", "inline.list_inlinenote"
    )
    view = view_for(InlineParentSerializer)(request=request, args=(), kwargs={"pk": parent.pk}, format_kwarg=None)
    view.action = "update"
    serializer = view.get_serializer(parent, data=payload)

    if with_key:
        assert serializer.is_valid(), serializer.errors
    else:
        assert not serializer.is_valid()
        assert "parent" in serializer.errors["note"]


class SlugCartSerializer(CartSerializer):
    customer = VuedaSlugRelatedField(slug_field="user__email", queryset=models.Customer.objects.all())


class PlainCartSerializer(CartSerializer):
    customer = serializers.PrimaryKeyRelatedField(queryset=models.Customer.objects.all())


class OwnRowsField(VuedaPrimaryKeyRelatedField):
    """A field that builds its rows in ``get_queryset()`` without calling ``super()``."""

    def get_queryset(self):
        return models.Customer.objects.all()


class SuperRowsField(VuedaPrimaryKeyRelatedField):
    """A field that narrows the rows of ``super().get_queryset()``."""

    def get_queryset(self):
        return super().get_queryset().order_by("pk")


class MixinLastField(serializers.PrimaryKeyRelatedField, VuedaRelatedFieldMixin):
    """A field whose bases put DRF's ``get_queryset()`` before the mixin's."""


class OwnRowsCartSerializer(CartSerializer):
    customer = OwnRowsField()


class SuperRowsCartSerializer(CartSerializer):
    customer = SuperRowsField(queryset=models.Customer.objects.all())


class MixinLastCartSerializer(CartSerializer):
    customer = MixinLastField(queryset=models.Customer.objects.all())


def patch_cart(world, serializer, value):
    request = APIRequestFactory().patch("/linkable/", {"customer": value}, format="json")
    force_authenticate(request, user=world.user)
    with transaction.atomic():
        return view_for(serializer).as_view({"patch": "partial_update"})(request, pk=world.parent.pk)


@pytest.mark.parametrize("world", ["foreign-key"], indirect=True)
def test_a_slug_relation_field_links_only_rows_that_the_user_may_list(world):
    refused = patch_cart(world, SlugCartSerializer, world.view_hidden.user.email)
    unknown = patch_cart(world, SlugCartSerializer, "unknown@domain.invalid")

    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert without_pks(refused.data["customer"], world.view_hidden.user.email) == without_pks(
        unknown.data["customer"], "unknown@domain.invalid"
    )
    assert patch_cart(world, SlugCartSerializer, world.allowed.user.email).status_code == status.HTTP_200_OK


@pytest.mark.parametrize("world", ["foreign-key"], indirect=True)
@pytest.mark.parametrize(
    "serializer",
    [OwnRowsCartSerializer, SuperRowsCartSerializer, MixinLastCartSerializer],
    ids=["own-rows", "super-rows", "mixin-last"],
)
def test_a_field_that_overrides_get_queryset_links_only_rows_that_the_user_may_list(world, serializer):
    for hidden in (world.view_hidden, world.rule_hidden):
        response = patch_cart(world, serializer, hidden.pk)
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "customer" in response.data
    assert patch_cart(world, serializer, world.allowed.pk).status_code == status.HTTP_200_OK
    assert linked_pks(world) == {world.allowed.pk}


@pytest.mark.parametrize("world", ["foreign-key"], indirect=True)
def test_a_plain_drf_relation_field_links_any_row_of_its_queryset(world):
    response = patch_cart(world, PlainCartSerializer, world.view_hidden.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert linked_pks(world) == {world.view_hidden.pk}


class AnyRowCartSerializer(CartSerializer):
    class Meta(CartSerializer.Meta):
        extra_kwargs = {"customer": {"links_any_row": True}}


class AnyRowProductSerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        extra_kwargs = {"special_care": {"links_any_row": True}}


class DeclaredAnyRowCartSerializer(CartSerializer):
    customer = VuedaPrimaryKeyRelatedField(queryset=models.Customer.objects.all(), links_any_row=True)


def links_any_row_world(world, monkeypatch):
    """Register the world's parent serializer with ``links_any_row=True`` on its relation field."""
    serializer = AnyRowProductSerializer if world.many else AnyRowCartSerializer
    world.parent_view = view_for(serializer)
    register(monkeypatch, serializer, world.parent_view)
    return world


@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
@pytest.mark.parametrize("hidden", ["view_hidden", "rule_hidden"])
def test_a_field_that_links_any_row_links_a_hidden_row(world, monkeypatch, pk_only, hidden):
    row = getattr(world, hidden)
    links_any_row_world(world, monkeypatch)

    response = submit(world, row.pk, pk_only=pk_only)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert row.pk in linked_pks(world)


@pytest.mark.parametrize("world", ["foreign-key"], indirect=True)
def test_a_declared_field_that_links_any_row_links_a_hidden_row(world):
    response = patch_cart(world, DeclaredAnyRowCartSerializer, world.view_hidden.pk)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert linked_pks(world) == {world.view_hidden.pk}


@pytest.mark.parametrize("world", ["foreign-key"], indirect=True)
@pytest.mark.parametrize("value", [False, 1, "true"])
def test_only_true_lets_a_field_link_any_row(world, value):
    class SettingCartSerializer(CartSerializer):
        customer = VuedaPrimaryKeyRelatedField(queryset=models.Customer.objects.all(), links_any_row=value)

    response = patch_cart(world, SettingCartSerializer, world.view_hidden.pk)

    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data


@pytest.mark.parametrize("world", ["foreign-key"], indirect=True)
@pytest.mark.parametrize(
    ("serializer", "status_code"),
    [
        pytest.param(CartSerializer, status.HTTP_400_BAD_REQUEST, id="rule"),
        pytest.param(AnyRowCartSerializer, status.HTTP_200_OK, id="links-any-row"),
    ],
)
def test_an_anonymous_user_links_a_row_of_a_private_related_viewset_only_through_a_field_that_links_any_row(
    world, serializer, status_code
):
    class PublicViewSet(view_for(serializer)):
        permission_classes = [AllowAny]

    request = APIRequestFactory().patch("/linkable/", {"customer": world.allowed.pk}, format="json")
    force_authenticate(request, user=AnonymousUser())
    with transaction.atomic():
        response = PublicViewSet.as_view({"patch": "partial_update"})(request, pk=world.parent.pk)

    assert response.status_code == status_code, response.data
    expected = world.allowed.pk if status_code == status.HTTP_200_OK else world.current.pk
    assert linked_pks(world) == {expected}


@pytest.mark.parametrize("pk_only", [False, True], ids=["key", "pk-only"])
def test_an_anonymous_user_links_the_rows_that_a_public_related_viewset_lists(world, monkeypatch, pk_only):
    class PublicParentViewSet(world.parent_view):
        permission_classes = [AllowAny]

    class PublicRelatedViewSet(view_for(world.related_serializer, hidden=world.view_hidden)):
        permission_classes = [AllowAny]

    register(monkeypatch, world.related_serializer, PublicRelatedViewSet)
    world.parent_view = PublicParentViewSet
    anonymous = AnonymousUser()

    for hidden in (world.view_hidden, world.rule_hidden):
        response = submit(world, hidden.pk, pk_only=pk_only, user=anonymous)
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert linked_pks(world) == {world.current.pk}

    response = submit(world, world.allowed.pk, pk_only=pk_only, user=anonymous)

    assert response.status_code == status.HTTP_200_OK, response.data
    assert linked_pks(world) == {world.allowed.pk}


def test_choices_for_a_field_that_links_any_row_offer_only_the_rows_that_the_user_may_list(
    world, monkeypatch, api_client
):
    parent_meta = world.parent._meta
    url = reverse("info.model_info_choices-list", args=(parent_meta.app_label, parent_meta.model_name, world.field))
    api_client.force_authenticate(user=world.user)

    def offered():
        response = api_client.get(url, {"page_size": 100}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        return {int(option["value"]) for option in response.data["results"]}

    listable = offered()
    links_any_row_world(world, monkeypatch)

    assert offered() == listable
    assert {world.current.pk, world.allowed.pk} <= listable
    assert not listable & {world.view_hidden.pk, world.rule_hidden.pk}

    list_permission = f"{world.related_model._meta.app_label}.list_{world.related_model._meta.model_name}"
    without_list = [name for name in world.permissions if name != list_permission]
    api_client.force_authenticate(user=world.user_with_permissions(*without_list))
    assert api_client.get(url, format="json").status_code == status.HTTP_403_FORBIDDEN
