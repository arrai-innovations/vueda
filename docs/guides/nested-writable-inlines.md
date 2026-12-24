---
title: Build Nested/Inlined Writes
type: how-to
audience: integrator
status: draft
---

# Build Nested/Inlined Writes

A {@term Nested Write} saves a parent object and its related objects in one create or update request. This guide sets up the serializers and the request, then customizes the {@term Inline} rows that edit the related objects on the client. [Nested Write Compatibility](../core-concepts/nested-write-compatibility.md) describes how the serializer processes the nested body. [Render a Relation as an Inline](./render-relations-as-inlines.md) describes the model config that makes a form render each inline.

## Before You Begin

- The parent serializer and each child serializer inherit {@api py:class:vueda.core.serializers.VuedaSerializer}, which includes {@api py:class:vueda.core.serializers.FlexFieldsWriteableNestedSerializerMixin}.
- A {@api py:class:vueda.core.viewsets.VuedaViewSet} serves the parent model. Nested writes go through its `create`, `update`, and `partial_update` actions.

## Declare the Nested Serializer

List each relation in the parent's `Meta.expandable_fields`, with the child serializer and its options:

```python
from vueda.core.serializers import VuedaSerializer


class OrderItemSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = OrderItem
        # No `order` field: the parent sets it when it saves each item.
        fields = ["id", "product", "quantity"] + VuedaSerializer.Meta.fields


class OrderSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = Order
        fields = ["id", "customer", "status", "items"] + VuedaSerializer.Meta.fields
        expandable_fields = {
            "customer": (CustomerSerializer, {}),
            "items": (OrderItemSerializer, {"many": True}),
        }
```

1. Subclass `VuedaSerializer.Meta` and append `VuedaSerializer.Meta.fields`. The subclass keeps [`VuedaListSerializer`]{@api py:class:vueda.core.serializers.VuedaListSerializer} as the list serializer. The appended list keeps `formatted_name`, `available_actions`, and `object_revision`.
2. Set `"many": True` for a collection, such as a reverse foreign key or a many-to-many relation. Leave it out for a single object.
3. Leave the parent's foreign key out of the child's `fields`, or make it optional. The parent supplies it when it saves each child.

A relation in `expandable_fields` reads as a primary key until a request names it in `nw`. To accept nested objects on every request, declare the child serializer as a field instead:

```python
class OrderSerializer(VuedaSerializer):
    items = OrderItemSerializer(many=True, required=False)
```

The rest of this guide uses `expandable_fields`.

## Name Each Nested Relation in `nw`

Add every relation that the body sends as an object to the `nw` query parameter. A relation that `nw` names accepts an object. With `"many": True`, it accepts a list of objects. A relation left out of `nw` accepts a primary key, and an object for it returns a `400`:

```text
POST /routes/shop/order/?nw=items
Content-Type: application/json

{
  "customer": 7,
  "status": "draft",
  "items": [
    {"product": 42, "quantity": 3},
    {"product": 17, "quantity": 1}
  ]
}
```

Repeat the parameter (`?nw=items&nw=customer`) or separate names with commas (`?nw=items,customer`). `nw` takes top-level relation names only. A wildcard or a dotted name returns a `400`.

`nw` changes only how the server reads the body. The response expands only the relations that the {@term Expand} parameter, `e`, names. A write that sends `nw=items` and no `e` returns `items` as primary keys.

The viewset may set an {@term Action-Scoped Expand} list for the write action: `permit_create_expands`, `permit_update_expands`, or `permit_partial_update_expands`. If it does, the list must hold the relation, or a dotted path that starts with it. Each action reads only its own list, so a `PATCH` does not read `permit_update_expands`. [Per-Action Settings](../core-concepts/field-and-expand-semantics.md#per-action-settings) lists the default for each action. The server checks `nw` before it validates the body. [Field and Expand Semantics](../core-concepts/field-and-expand-semantics.md#sparse-fields-and-expand-on-writes) describes that check and how `f`, `om`, and `e` affect a write.

The default create and update views send each name in the model config's [`expand`]{@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#ModelConfig.expand} as `nw` when the form holds a value for it. They send no `e` on a save. The update view retrieves the object again after the save.

## Set Up Permissions for Related Rows {#permissions-for-related-rows}

A nested write can create or update a row through a direct relation, such as `customer`, or through a many-to-many relation. For each such row, the server checks the related model's viewset permissions. Rows of a reverse relation, such as `items`, need no create or update check of their own. The user needs `list` on the child model to change or remove them, as [Send the Full Set of Children on Update](#send-the-full-set-of-children-on-update) describes. [Related-Row Authorization](../core-concepts/nested-write-compatibility.md#related-row-authorization) describes the check, its errors, and the rollback.

1. Register each related model that nested writes create or update with its serializer and its viewset, as [Model-Info Registration](./create-crud-surface.md#model-info-registration) shows. A registration with only a serializer fails the check.
2. Give the user the create or update permission that the related viewset requires, such as `shop.update_customer`. [Grant Permissions](./create-crud-surface.md#grant-permissions) describes the grants.

To link an existing row without changing it, send only its primary key in the nested object:

```text
POST /routes/shop/order/?nw=customer,items
Content-Type: application/json

{
  "customer": {"id": 7},
  "status": "draft",
  "items": [{"product": 42, "quantity": 3}]
}
```

The server links customer 7 when the user may list it, which needs `list` on the customer model, such as `shop.list_customer`. A link needs no `update` permission. The server does not validate the customer's other fields or run the customer serializer's save. A primary key that the user may not list, or one that matches no row, returns a `400`. [Related Rows That a Write Links](../core-concepts/permission-model.md#related-rows-that-a-write-links) describes which rows a user may link.

## Send the Full Set of Children on Update

On an update, the server matches each child object to one of the parent's existing rows by its `pk` or primary key field, such as `id`:

- A child whose primary key matches one of the parent's rows updates that row.
- A child with no primary key creates a row.
- A child whose primary key matches none of the parent's rows returns a `400`.
- An existing row missing from the list is removed.

Each of these applies only to the rows that the user may list on the child model. A row that the user may not list stays as it is, and a child that names it returns the same `400`. Give `list` on the child model to each role that edits the children, such as `shop.list_orderitem`. Without it, the user can add children but cannot change or remove any. [Rows That the User May Not List](../core-concepts/nested-write-compatibility.md#rows-that-the-user-may-not-list) describes the rule.

A many-to-many child can match any row of the related model that the user may list, not only the parent's. A row that the parent links already may also be sent with its primary key alone, even when the user may not list it. Any other primary key returns a `400`.

Removal depends on the relation. The server deletes a reverse foreign key row and unlinks a many-to-many row. It sets a `SET_NULL` or `SET_DEFAULT` foreign key to null or its default. When another row holds a removed row with `PROTECT` or `RESTRICT`, the request fails with a `400`.

To keep a child, send it with its primary key. To leave every child unchanged, leave the relation's key out of the body. A create never removes rows.

A single-object relation, such as a reverse one-to-one, holds one child instead of a list. To remove that child, send `null` in place of an empty list. [Nested Write Compatibility](../core-concepts/nested-write-compatibility.md#write-order) describes the order of these steps, which relations accept `null`, and what `null` removes.

## Start a Singular Inline With or Without an Object

{@api vue:component:FieldSetSingularStackedInline} edits a single-object relation. When the relation holds no object, the inline starts in one of two ways. This applies to a create form, and to an update form for a parent without a related object.

- **Optional relation:** the inline starts empty. It shows its empty state and a Create button. Clicking Create adds an object that holds the related fields' initial values. When the user saves without clicking Create, the form sends the relation as `null`, and the parent saves without a related object.
- **Required relation:** the inline starts with an object that holds the related fields' initial values, because the relation must hold one. The form saves that object even when the user leaves it unchanged.

The relation's `required` value in model info decides between the two. Model info reports the `required` value of the parent serializer's plain field for the relation, not of its expand. DRF's default plain field for a reverse one-to-one is required, so its inline starts with an object. To make the relation optional, set `"required": False` and `"allow_null": True` for it in `Meta.extra_kwargs`:

```python
class OwnerSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = Owner
        fields = ["id", "name", "profile"] + VuedaSerializer.Meta.fields
        extra_kwargs = {"profile": {"required": False, "allow_null": True}}
        expandable_fields = {"profile": (ProfileSerializer, {})}
```

On the client, a `required` or `shouldRequireFn` entry in the relation's [`fieldProps`]{@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.fieldProps} replaces the model info value. A read-only inline never counts as required, so it starts empty.

To start an optional inline with an object, set `autoCreateWhenEmpty: true` in its `fieldProps`, such as `fieldProps: { profile: { autoCreateWhenEmpty: true } }`. The form then saves that object even when the user leaves it unchanged. The user can still click the row's Delete button to remove it before saving.

## Keep a Relation Read-Only

Use {@api py:class:vueda.core.serializers.VuedaReadonlySerializer} for a relation that reads as nested objects but never takes writes. With `"many": True`, it uses {@api py:class:vueda.core.serializers.VuedaReadonlyListSerializer}.

```python
class OrderSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = Order
        fields = ["id", "customer", "status", "items", "audit_log"] + VuedaSerializer.Meta.fields
        expandable_fields = {
            "items": (OrderItemSerializer, {"many": True}),
            "audit_log": (AuditLogReadonlySerializer, {"many": True}),
        }
```

The server discards `audit_log` data in a write body and returns no error for it.

## Remove Saved Inline Rows

{@api vue:component:FieldSetStackedInline} and {@api vue:component:FieldSetTabularInline} add a destroy action to each writable inline. Model info does not need to list one. The action puts a "Delete?" checkbox on each saved row:

1. Check the box. The row stays visible, marked for removal, and becomes an {@term Ignored Field}, so the submitted list leaves it out.
2. Clear the box to include the row again.
3. Save the parent. The update removes each row missing from the list, as [Send the Full Set of Children on Update](#send-the-full-set-of-children-on-update) describes. Marking every row sends an empty list.

An unsaved row has a Delete button, which removes the row from the form at once. A read-only inline, or any inline on a read view, has no destroy action.

Removal runs through the parent's update. The child needs no destroy route or destroy permission, and the server still checks the parent's update permission.

### Remove the Row of a Singular Inline

{@api vue:component:FieldSetSingularStackedInline} also adds a destroy action to a writable inline. It offers removal only when the relation's field is not required, because a required relation must always hold an object. A required singular inline shows no Delete button and no destroy toggle.

When the field is not required, the row offers removal in one of two ways:

- **Unsaved row:** a Delete button clears the field at once. The inline then shows its Create button.
- **Saved row:** a "Delete on save" toggle button marks the row. The row stays visible, and the form submits the field as `null` (see [Ignored Fields and Submitting Values](../core-concepts/form-state-and-validation-lifecycle.md#ignored-fields-and-submitting-values)). Press the toggle again to submit the row's values instead. Saving the parent removes the related object.

A singular inline can also hold no object, after the user deletes its unsaved row or before the user adds one. The form then submits the field as `null` and names the relation in `nw`. On create, the parent saves without a related object. On update, the parent had no related object, because a saved one shows its row with the toggle, so the parent keeps none. The nested serializer reads the `null`, and the relation's plain field does not. The save works with DRF's default field, with a field that `Meta.extra_kwargs` makes optional and nullable, and with a read-only field.

A singular inline has no "Delete?" checkbox. To replace its toggle, fill the [`destroy-toggle`]{@api vue:component:FieldSetStackedInlineRow:slot:destroy-toggle} slot. The slot props include `action`, `pressed`, and an `onUpdate:pressed` handler that marks or clears the row.

To replace the checkbox, fill the `destroy-checkbox` slot of either layout ([stacked]{@api vue:component:FieldSetStackedInlineRow:slot:destroy-checkbox}, [tabular]{@api vue:component:FieldSetTabularInline:slot:destroy-checkbox}). The slot props include `action`, `rowIndex`, `modelValue`, and an `onUpdate:modelValue` handler that marks or clears the row.

To change the action's label or value, add your own entry with `fieldName: "destroy"` and `action: true` to the inline's `fieldObjects`, as the next section shows. The inline keeps your entry and adds no second destroy action.

## Add a Custom Row Action

An inline shows a button for each entry in its [`fieldObjects`]{@api js:property:@arrai-innovations/vueda/use/useFieldSetInline#FIELD_SET_INLINE_PROPS} that has an `action` function. `fieldObjects` replaces the inline's field list, so list the row's fields too. Pass it through the form's [`fieldProps`]{@api vue:component:FormModel:prop:fieldProps} entry for the relation:

```js
const fieldProps = {
    items: {
        fieldObjects: [
            { name: "items.product", fieldName: "product" },
            { name: "items.quantity", fieldName: "quantity" },
            { fieldName: "inspect", label: "Inspect", action: inspectRow },
        ],
    },
};

function inspectRow({ rowValueName, fieldSetContextState, event }) {
    // rowValueName is the row's path, such as "items[1]".
}
```

{@api vue:component:FieldSetInlineActionButton} draws the button in both layouts. It calls the function without submitting the parent form, and passes one object:

- `action`: the entry itself.
- `event`: the click event.
- `rowValueName`: the row's path, such as `items[1]`. A singular stacked inline passes its field name with no index.
- `fieldSetContextState`: the stacked layout passes the inline's state, which holds the field objects, the actions, and the marked rows. The tabular layout passes the field context state, which includes the field value.
- `objectGridFieldSlotProps` and `doCreate`: the tabular layout only.

The two `fieldSetContextState` objects have different shapes, so check the layout before you read one.

To replace the button, fill the `item-action-button` slot ([stacked]{@api vue:component:FieldSetStackedInlineRow:slot:item-action-button}, [tabular]{@api vue:component:FieldSetTabularInline:slot:item-action-button}). The slot receives the same context but does not call the function for you, so handle the click in your replacement.

## Customize the Built-In Row Buttons

The Delete button on an unsaved row is a {@api vue:component:Button} with a trash icon and the visible label "Delete". The label gives the button its accessible name, and the icon is decorative. Pick the customization point by what you change:

- **Layout or extra classes on Delete:** override the [theme slot]{@term Theme Slot} {@api theme-key:FieldSetStackedInlineRow.destroyButton} or {@api theme-key:FieldSetTabularInline.destroyButton}. Singular stacked inlines use the stacked row's slot.
- **Layout or extra classes on the "Delete on save" toggle:** override {@api theme-key:FieldSetStackedInlineRow.destroyToggle}. The toggle is a {@api vue:component:Toggle}, so {@api theme-key:Toggle.root} sets its appearance.
- **Button appearance:** override {@api theme-key:Button.root} or its composition primitives. A {@term Theme Override} on the inline applies to that inline and its descendants, so it also changes Create and the other buttons inside it.
- **The trash icon:** pass an [`iconOverride`]{@api js:property:@arrai-innovations/vueda/use/useIcons#ICON_OVERRIDE_PROPS} with a `typeDeleted` entry under `FieldSetStackedInlineRow` or `FieldSetTabularInline`. A `typeDeleted` entry under `Default` changes the icon for every component without its own entry.
- **Button props or content:** fill the `destroy-button` slot ([stacked]{@api vue:component:FieldSetStackedInlineRow:slot:destroy-button}, [tabular]{@api vue:component:FieldSetTabularInline:slot:destroy-button}). Bind the slot's `onClick` handler to your button so that the button still removes the row. Theme overrides change classes only, never component props.

## Show Nested Errors on Inline Fields

A nested validation error arrives under the relation and the row's index:

```json
{
    "items": [{}, { "quantity": ["A valid integer is required."] }]
}
```

The client keys it by the full {@term Field Path}, here `items[1].quantity`, which matches the inline field for that row. [Error and Validation Contract](../core-concepts/error-and-validation-contract.md#non-field-and-nested-path-semantics) lists the key that each body shape produces.

To clear a sibling field's server error when the user changes a row field and leaves it, follow [Clear Related Server Errors on Blur](./form-validation-and-errors.md#clear-related-server-errors-on-blur). [Form State and Validation Lifecycle](../core-concepts/form-state-and-validation-lifecycle.md#object-form-submission) describes how a failed save scrolls to the first error.

## Verify

- A create with nested children and a matching `nw` saves the parent and every child.
- An update with changed, new, and missing children applies all three.
- An update without the relation's key leaves every child unchanged.
- An object sent for a relation missing from `nw` returns a `400` whose message names `nw`.
- A relation missing from the action's `permit_<action>_expands` returns an `Invalid nested write.` error.
- A nested create or update of a related row fails for a user without the related viewset's permission, and no row changes.
- A link that sends only the related row's primary key succeeds for a user without the related update permission.
- The server discards data sent for a read-only relation and returns no error.
- A nested validation error shows on the matching row field.

## Troubleshooting

**`400` that names `nw` on a relation field.** The body sends an object for a relation that `nw` does not name. Add the relation to `nw`. A client written for an earlier release may name the relation in `e`. On a write, `e` shapes only the response.

**`400` with `Invalid nested write.` on a write.** The name in `nw` is a wildcard or a dotted name, the relation is not in `expandable_fields`, or the write action's permit list leaves it out. Name the top-level relation, and add it to `expandable_fields` and the permit list. [Field and Expand Semantics](../core-concepts/field-and-expand-semantics.md#action-scoped-expands) describes the permit lists.

**`{"items": [{"order": ["This field is required."]}]}`.** The child serializer lists the parent's foreign key. Remove it from the child's `fields`, or make it optional. [Nested Write Compatibility](../core-concepts/nested-write-compatibility.md#save-time-child-validation) describes how the server validates each child when it saves.

**Nested children are not created or updated.** The relation uses `VuedaReadonlySerializer` or `VuedaReadonlyListSerializer`, so the server discards its data. Use a writable serializer. The server also discards the data when the write may not set the relation: the `exclude_<action>_fields` list for the write's action names it, or its model field has `editable=False`. For inline children, the relation is a reverse one. It is locked when the child model's foreign key to the parent has `editable=False`. [Read-Only Relations](../core-concepts/nested-write-compatibility.md#read-only-relations) lists these cases.

**Children disappear after an update.** The body sent the relation's key without them. Send every child that you keep, with its primary key, or leave the key out.

**`Cannot delete ... because protected relation exists`.** A `PROTECT` or `RESTRICT` foreign key points at a child missing from the list. Send that child, or remove the protecting rows first.

**`TypeError: Cannot encode multipart value at ...` on save.** The save holds a file, so the client sends multipart, and the value at the named path has no JSON form. Examples are `undefined`, a `Date`, and a class instance. Convert the value before the save. [CRUD Adapter Layer](../core-concepts/crud-adapter-layer.md#multipart-saves) lists the values that a multipart save accepts.

**`Cannot establish create permission for ...` or `... update permission for ...` under a relation.** The related model has no registered viewset, or the viewset has no method for the action. Register the model with its viewset.

**`You do not have permission to create ...` or `... to update ...` under a relation.** The user lacks the related viewset's permission for that row. Grant the permission. To link the row without changing it, send only its primary key.

**A nested error does not show on its field.** The error's key must equal the field's path, such as `items[1].quantity`. Compare the path that the inline renders with the key in the response.
