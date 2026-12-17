---
title: Nested Write Compatibility
type: explanation
audience: integrator
status: draft
---

# Nested Write Compatibility

A {@term Nested Write} saves related objects from the parent's request body in the same request. {@api py:class:vueda.core.serializers.VuedaSerializer} inherits this from {@api py:class:vueda.core.serializers.FlexFieldsWriteableNestedSerializerMixin}, which combines drf-flex-fields2 with drf-writable-nested in one serializer. This page describes how that mixin reads a nested body, the order in which it writes rows, and when each validation runs. [Build Nested/Inlined Writes](../guides/nested-writable-inlines) gives the steps to set up a nested form.

## How the Mixin Is Composed

The mixin's bases, in order, are [drf-writable-nested: `UniqueFieldsMixin`]{@api ext:drf-writable-nested:drf_writable_nested.UniqueFieldsMixin}, [drf-flex-fields2: `FlexFieldsSerializerMixin`]{@api ext:drf-flex-fields2:rest_flex_fields2.serializers.FlexFieldsSerializerMixin}, [drf-writable-nested: `NestedCreateMixin`]{@api ext:drf-writable-nested:drf_writable_nested.NestedCreateMixin}, and [drf-writable-nested: `NestedUpdateMixin`]{@api ext:drf-writable-nested:drf_writable_nested.NestedUpdateMixin}. Any serializer built on `VuedaSerializer` accepts nested writes.

The mixin changes four things in these packages. [`to_internal_value`]{@api py:function:vueda.core.serializers.FlexFieldsWriteableNestedSerializerMixin.to_internal_value} prepares nested fields before the body is read. [`update`]{@api py:function:vueda.core.serializers.FlexFieldsWriteableNestedSerializerMixin.update} replaces the library's update sequence. [`update_or_create_direct_relations`]{@api py:function:vueda.core.serializers.FlexFieldsWriteableNestedSerializerMixin.update_or_create_direct_relations} and [`update_or_create_reverse_relations`]{@api py:function:vueda.core.serializers.FlexFieldsWriteableNestedSerializerMixin.update_or_create_reverse_relations} replace the library's methods that save related rows. The mixin also drops read-only relations, forward and reverse, from the rows that it writes.

A create keeps the library's `create` sequence, which calls the mixin's two relation methods. A create therefore applies the same permission checks, primary-key-only linking, and parent-limited primary key matching as an update.

Two kinds of relation take part in a nested write. A direct relation is a foreign key or one-to-one field on the parent model. A reverse relation holds rows that point at the parent: child rows with a foreign key to it, many-to-many links, and reverse one-to-one relations.

## Which Relations Accept Nested Data

A relation accepts a nested object when its serializer field is a nested serializer. The field is either declared that way on the serializer, or the request names the relation in the `nw` query parameter. For each name in `nw`, `to_internal_value` swaps the primary key field for the relation's nested serializer before it reads the body. `nw` takes first-level names only, so in `nw=customer`, the relations inside `customer`, such as `user`, stay primary keys. [Field and Expand Semantics](./field-and-expand-semantics#sparse-fields-and-expand-on-writes) describes how `f`, `om`, `e`, and `nw` apply to a write, including the checks that reject an invalid name before the body is validated.

The swap runs only on a serializer that is an instance of the view's serializer class. Query parameters reach only the root serializer. While the body is validated, a swapped child gets no expands of its own, so the relations inside it accept primary keys. Before the write returns its response, the serializer puts each relation's plain field back, so `e` alone decides whether the response expands the relation.

A swapped relation is required on a `create` or a full `update`. An expand whose options set `required: False` is optional. A single-object relation that can be empty accepts `null`. A reverse one-to-one relation can always be empty, and a forward relation can be empty when its model field has `null=True`. [Write Order](#write-order) lists what `null` removes and which settings change the rule. Any other nested serializer rejects `null`. An expand whose options set `allow_null: True` accepts it.

DRF does not give nested serializer fields their part of the submitted body. `to_internal_value` sets `initial_data` on each nested serializer field whose name appears in the body, so a nested serializer can read its raw input while it validates. A read-only field, a relation left as a primary key, and a relation that the body omits get no `initial_data`.

## Read-Only Relations

When the mixin collects relations to write, it drops each one whose serializer is a {@api py:class:vueda.core.serializers.VuedaReadonlySerializer} or {@api py:class:vueda.core.serializers.VuedaReadonlyListSerializer}. This applies to forward relations (a foreign key or one-to-one on the parent) and to reverse relations. These serializers mark a relation as display only. The mixin discards the data that the body sends for such a relation, without an error. The request succeeds and the parent saves, but the related rows do not change, and the parent keeps its stored foreign key.

The mixin also discards the data of an expand that the write may not set. Such an expand gets a read-only nested serializer. That happens when the `exclude_<action>_fields` list for the current write's action names the field, as [Lock Fields to Specific Write Actions](../guides/hide-fields-per-write-action.md) describes. It also happens when the model field has `editable=False` and the expand's options set no `read_only`. A reverse relation follows the forward field that declares it. Its rows can be written unless that field has `editable=False`. `Meta.read_only_fields` does not lock an expand. It locks only the plain field, which stops a list of primary keys from being written.

## Write Order

A nested write follows the order of Django's admin, which saves a parent with its inline rows. It decides everything first, and saves afterwards. Before it writes any row, the server plans each relation:

- It reads the parent's saved rows of each reverse and many-to-many relation, and the rows that the user may list among them.
- It matches each row in the body to one of those rows, or marks it as a new row.
- It works out which saved rows the write removes.
- It reads which rows that the body names in a direct or many-to-many relation the user may list.

An entry that the plan refuses fails before anything is saved. The later steps follow the plan. The plan keeps the keys of the rows that each entry updates, and each row is read when it saves, so a change that saving the parent makes to its children stays.

The mixin runs these steps itself, so drf-writable-nested's `update_or_create_reverse_relations` and `delete_reverse_relations_if_need` no longer run for a `VuedaSerializer`. To change how the write removes a row, such as to deactivate it instead, override [`perform_nested_delete_or_update`]{@api py:function:vueda.core.serializers.FlexFieldsWriteableNestedSerializerMixin.perform_nested_delete_or_update}, which receives the keys that the plan removes.

A create then writes rows in this order:

1. Each direct relation in the body is linked, created, or updated, so that the parent can store the related row's key.
2. The parent row is created.
3. Each reverse relation row in the body is created, updated, or linked, with its foreign key set to the new parent.

An update writes rows in this order:

1. Unique fields are checked, as [Unique Field Checks](#unique-field-checks) describes.
2. Each direct relation in the body is linked, created, or updated.
3. The parent row is saved.
4. Reverse relation rows that the plan removes are removed.
5. Each reverse relation row in the body is updated, created, or linked.
6. The parent is reloaded with {@api ext:django:django.db.models.Model.refresh_from_db}.

A row in the body updates the existing row whose primary key it carries, under `pk` or the model's primary key name. For a reverse foreign key, reverse one-to-one, or generic relation, the server looks for that row only among the parent's own rows that the user may list. An entry can carry the key under `pk`, the key's own field or column name, or the root model's key name for a multi-table inheritance child, such as `id`. An entry that carries two different keys is a `400`. A row whose primary key matches none of them is a `400` under the row's primary key name, with the message "Object with pk=... does not exist." The message is the same for a hidden row, a row of another parent, and a key that no row has. A row without a primary key creates a new row. When the child serializer has a writable primary key field, a key that no row has creates a new row with that key. A primary key that the related model cannot hold, such as `"abc"` for an integer key, is a `400` under the row's primary key name, and the write saves no row. For a direct relation or a many-to-many relation, the server looks for the row among the related rows that the user may link. Those are the rows that the user may list on the related model, plus the rows that the parent already links, as [Related Rows That a Write Links](./permission-model#related-rows-that-a-write-links) describes. A primary key that matches none of these rows is a `400` error. A row without a primary key creates a new row. [Related-Row Authorization](#related-row-authorization) describes the permission check for these rows.

Removal applies only to a reverse relation whose key is in the body, and only to the rows that the user may list. [Rows That the User May Not List](#rows-that-the-user-may-not-list) describes what happens to the others. A body that omits the key leaves every row of that relation in place. A `PATCH` that sends the key must send the relation's full set of rows. What removal does depends on the relation:

- A many-to-many relation loses its link to the row. The row stays.
- A foreign key with {@api ext:django:django.db.models.SET_NULL} or `SET_DEFAULT` is set to null or to its default.
- Any other foreign key has its row deleted. When another row holds that row with {@api ext:django:django.db.models.PROTECT} or `RESTRICT`, the delete fails. The response is a `400` with "Cannot delete ... because protected relation exists" under `non_field_errors`.

A single-object relation, such as a reverse one-to-one or a forward foreign key, takes one object or `null`, not a list. A body that omits its key leaves its object in place. To remove the object, send `null` for it and name it in `nw`:

- A reverse one-to-one child is deleted. When the child's one-to-one field uses `SET_NULL` or `SET_DEFAULT`, that field is set to null or its default instead, and the child stays. When another row holds the child with `PROTECT` or `RESTRICT`, the delete fails and the response is a `400`.
- A forward foreign key or one-to-one field with `null=True` is cleared. The related row stays.
- Any other forward relation rejects `null` with "This field may not be null.".

The rule applies to the relations that `nw` names on the view's serializer. A relation inside a swapped child, such as an expanded `profile` in an `items` row, still rejects `null`. drf-writable-nested saves each nested row through a new serializer without that row's expands, so it could not save the `null`. For a forward relation, the writable plain field that the serializer exposes for the relation passes its own `allow_null` instead. DRF builds that field from the model field's `null` and any `allow_null` entry in `Meta.extra_kwargs`. A field that the serializer declares, such as a `VuedaPrimaryKeyRelatedField(allow_null=False)`, sets its own. For a reverse relation, only a writable field that the serializer declares passes its `allow_null`. A plain field counts when its `source` names the relation. An `allow_null` option in the relation's `Meta.expandable_fields` entry replaces all of these. A reverse one-to-one object without a primary key replaces the saved child. The update removes the saved child first, then creates the new one.

The update removes rows before it writes the body's rows, which is the reverse of drf-writable-nested's order. When the body is HTML form data, DRF rebuilds the nested row list each time the serializer reads its submitted data. Form data is a form-encoded body or a multipart body without the manifest that [CRUD Adapter Layer](./crud-adapter-layer#multipart-saves) describes. The library records a new row's primary key in one copy of that list, and its removal step reads a fresh copy without it. Run in the library's order, the removal step would delete the rows that the request had just created.

After a create or an update, `VuedaSerializer` reads the saved row again when its model keeps {@term Model History}, so the response carries the row's [`object_revision`]{@api py:property:vueda.core.serializers.VuedaSerializer.object_revision}. A nested row saved by a `VuedaSerializer` child is read again the same way.

Each request runs in one database transaction ([Configuration Surface and Defaults](./configuration-surface-and-defaults#request-transactions)), and the serializer's `save()` runs in its own, as [Related-Row Authorization](#related-row-authorization) describes. A validation error raised partway through either sequence rolls back the rows written before it.

## Rows That the User May Not List {#rows-that-the-user-may-not-list}

A nested write changes, unlinks, or removes only the related rows that the user may list on the related model. Those are the rows that [Related Rows That a Write Links](./permission-model#related-rows-that-a-write-links) describes. The user must pass the related model's model-scope check for `list`, so a role that edits child rows needs `list` on the child model. Every other related row keeps its data and its link to the parent, whatever the body sends:

- **A list relation that leaves out a hidden row.** The row stays. This covers a reverse foreign key, a generic relation, and a many-to-many relation.
- **`null` for a reverse one-to-one relation.** A hidden child stays, and the request succeeds.
- **A row that names a hidden row.** The response is the `400` that an unknown key gets. A many-to-many or forward row that the parent links already may be sent with its key alone, which keeps the link. Sent with any other field, even an unchanged one, it gets the same `400`.
- **A new reverse one-to-one object while the parent holds a hidden child.** The parent can hold only one child, so the response is a `400` with "This related object cannot be saved." under the relation's key. The message does not say why.

An update decides by the rows that the user may list before it saves anything, as [Write Order](#write-order) describes. A rule for a child row can read the parent, or a row that the same request saves, so the save itself can hide or reveal rows. A row that the save hides can still change, and a row that the save reveals is not removed. A row that the save itself creates, such as one from a `post_save` receiver, is not removed either. This holds for the relations of the serializer that the request addresses. A relation inside a nested row is checked when that row saves, which is after the parent.

A plain list of primary keys, sent without `nw`, follows the rule that its field uses for links. A VUEDA relation field keeps the links to hidden rows. A plain DRF relation field, and a field declared with `links_any_row=True`, can link a row that the user may not list, so they can unlink one too. The `groups` field of VUEDA's user serializer is a plain DRF field with a rule of its own. A list that a view passes to `serializer.save()` comes from server code, so it is saved as it is.

A parent's forward foreign key is a value of the parent itself. A user who may update the parent may point it at another row or clear it, even when they may not list the row that it held.

A child serializer with a writable primary key field lets a client choose the key of a new row. The response then tells which keys exist: a key that no row has creates a row, and a key that any row has, hidden or not, answers `400`. A direct create through the child's own route tells the same through its unique error.

Removing a row that the user may list follows the row's own `on_delete` rules, as Django's admin does when an inline row is deleted. A cascade can delete rows that the user may not list, and no permission check runs on them. A row that `PROTECT` or `RESTRICT` holds stops the delete with a `400`, and the message names the rows that hold it, whether or not the user may list them.

A serializer that runs without a request, or with a request that has no user, applies no rule.

## Writes of Many Rows

A view or a custom action can validate and save a list of rows by building its serializer with `many=True`. Each row reads `nw` from the request, and each row saves its nested data with the same write order and checks as a single write. A `PATCH` or `PUT` of many rows is not supported, because DRF's list serializer does not implement `update`.

DRF validates and saves every row through one child serializer, and builds that child with the whole list as its `initial_data`. {@api py:class:vueda.core.serializers.VuedaListSerializer} sets the child's `initial_data` to each row before the child validates or saves it, so the mixin reads that row's nested data. Its `save()` runs in one transaction, so an error in a later row rolls back the rows saved before it. A to-many relation inside a row keeps drf-writable-nested's own handling, which saves each of its rows through a new serializer.

## Related-Row Authorization

A direct relation or a many-to-many relation can name a row that other parents also use, such as a customer that many invoices share. Before the mixin creates or updates such a row, it checks the related model's permissions. Rows of a reverse foreign key, reverse one-to-one, or generic relation belong to the parent. The mixin checks no `create`, `update`, or `delete` permission for them. It limits a write to the rows that the user may list, as [Rows That the User May Not List](#rows-that-the-user-may-not-list) describes.

The check uses the related model's viewset from the model registry, which {@api py:function:vueda.info.register} fills. The action is `create` for a row without a primary key and `update` for a row with one. The viewset receives a copy of the request with the method `POST` or `PUT` and the nested row as its data. It runs `check_permissions`.

For an update, the viewset then runs `get_object`, which finds the row through the viewset's queryset and runs `check_object_permissions`. Permission classes for each action, object rules, and workflow-state grants and denials therefore apply as they do for a direct request. The viewset's own `create` or `update` method does not run. The nested serializer validates and saves the row.

The mixin refuses the write in three cases: the serializer context has no request, the registry has no viewset for the related model, or that viewset has no method for the action. A model registered with only a serializer has no viewset. A refusal, including a row that the viewset's queryset leaves out, is a `400` under the relation's key. The message is "You do not have permission to update app_label.Model." or "Cannot establish update permission for app_label.Model." A new row gets `create` in place of `update`. A many-to-many relation holds one entry per row in body order.

A row that carries only its primary key, under `pk` or the model's primary key name, links an existing row and leaves it unchanged. The mixin skips the child serializer's validation and `save()`, and it runs no `create` or `update` check. The row therefore needs none of the child's required fields, and no save hooks of the child serializer run. The user may link only the rows that they may list on the related model, as [Related Rows That a Write Links](./permission-model#related-rows-that-a-write-links) describes. A primary key outside those rows, or one that matches no row, is a `400` under the relation's key.

The serializer's `save()` runs inside {@api ext:django:django.db.transaction.atomic}. A refusal or validation error partway through the write rolls back every row saved before it. This includes the parent and its reverse relation rows. A save hook that calls an outside service is not undone by the rollback. Such a hook can defer the call with Django's `transaction.on_commit`.

[Build Nested/Inlined Writes](../guides/nested-writable-inlines#permissions-for-related-rows) shows the registration and a link payload.

## Save-Time Child Validation

Each nested row is validated twice. The first pass runs inside the parent's `is_valid()`, with the nested serializer field that the parent holds. The second pass runs during `save()`. For each row, the parent serializer builds a new instance of the child serializer class, validates that row's submitted data, and saves it.

The new instance receives the request context, the matched existing row, and the data. It also receives the `fields`, `omit`, and `expand` options of the parent's nested serializer field. The field list of an `expandable_fields` entry therefore applies to both passes.

On a `PATCH`, an existing row is validated as a partial update, and a new row is validated in full. A direct or many-to-many row that carries only its primary key skips both passes, as [Related-Row Authorization](#related-row-authorization) describes. Both passes apply the rule for linked rows to every nested row. The first pass finds the saved row that a nested row updates by the nested row's primary key, so an unchanged value passes in both. [Related Rows That a Write Links](./permission-model#related-rows-that-a-write-links) describes the rule.

A JSON body cannot send a stored file back, so a client that saves with `PUT` leaves an unchanged file out of each row. On a `PUT`, a required {@api py:class:vueda.core.fields.serializers.FileField} or {@api py:class:vueda.core.fields.serializers.ImageField} that a row leaves out passes the first pass when the row names a primary key. The second pass keeps the matched row's stored file. It fails with "No file was submitted." when the matched row holds no file, or when the primary key matches no saved row of the relation. A new row without the file fails in the first pass. An explicit `null` does not count as leaving the file out, so a required file column rejects it. The serializer that the request addresses gets the same rule: a `PUT` that leaves out a required file keeps the file that the row holds. A plain DRF `FileField` declared on a serializer does not get this rule, so it fails as required whenever a `PUT` leaves it out.

The second pass explains a failure that appears after `is_valid()` has passed. The parent's foreign key reaches the child through `save()`, after validation. A child serializer that lists that foreign key as a required writable field fails with "This field is required." on each new row, and on every row of a `PUT`.

The error is a `400` under the relation's key. A list relation holds one entry per row in body order, with an empty object for each row that passed, for example `{"invoice_lines": [{}, {"invoice": ["This field is required."]}]}`. [Error and Validation Contract](./error-and-validation-contract#non-field-and-nested-path-semantics) describes how the client turns these into field paths.

## Unique Field Checks

`UniqueFieldsMixin` removes each field's {@api ext:drf:rest_framework.validators.UniqueValidator} from field validation and runs it when the serializer saves. drf-writable-nested defers the check because a nested child has no row to compare against during the parent's validation, so an unchanged unique value would count as a duplicate.

For the parent, the check runs before any row is written. A create runs it through `UniqueFieldsMixin`. The mixin's `update` runs it as its first step, because it replaces the library's update. A duplicate value returns a `400` keyed by the field name.

A child serializer built on `VuedaSerializer` checks its unique fields when its own row saves. By then the parent and earlier rows in the body are written, and on an update the omitted rows are removed. A new row can therefore take a unique value that a removed row held in the same request.

The check reads each field's value at the field's `source`, for the parent and for each child row. It skips a field that the body omits, and a field whose value is `null`. DRF field validation runs no validators on those values either. A `null` value cannot clash, because the database accepts any number of `NULL` values in a unique column.

The mixin moves only single-field unique validators. DRF's {@api ext:drf:rest_framework.validators.UniqueTogetherValidator} stays in validation and runs during `is_valid()`.
