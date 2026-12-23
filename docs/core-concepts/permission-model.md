---
title: Permission Model (CRUD + Object + State)
type: explanation
audience: integrator
status: draft
---

# Permission Model (CRUD + Object + State)

VUEDA authorizes every API request on the server. A DRF permission class turns the request into a {@term CRUD} codename, and the user model decides that codename through four ordered {@term Permission Layers}. List and bulk delete requests also filter rows. This page describes the layer order, the codename mapping, where model scope and object scope apply, and why a refused request fails the way it does.

## Permission Authority Layers

[`VUEDAPermissionsMixin.has_perm`]{@api py:function:vueda.user.mixins.VUEDAPermissionsMixin.has_perm} decides one codename in four layers, in a fixed order. A check without an object runs only layer 1. A check with an object runs every layer that applies to it. Each layer that returns an answer replaces the decision so far, with one exception in layer 3.

**Layer 1: Baseline model permission.** The mixin calls [Django's `has_perm`]{@api ext:django:django.contrib.auth.models.PermissionsMixin.has_perm} without the object. Django's `ModelBackend` answers `False` to any check that passes an object, so VUEDA handles the object in the later layers. The result is the {@term Baseline Permission}, and it becomes the starting decision.

**Layer 2: Workflow state overlay.** When the object belongs to a {@term Workflow-Enabled Model}, [`check_state_permission`]{@api py:function:vueda.workflow.models.WorkflowModelMethods.check_state_permission} evaluates the {@term State Permission} rules that match the object's current state, the user's groups, and the codename. A grant replaces a baseline denial, a deny replaces a baseline grant, and no matching rule keeps the baseline decision. [Workflow as a Permission Overlay](./workflow-permission-overlay#state-permission-data-model) describes how matching rules combine.

**Layer 3: Row-level instance check.** When the model defines an inner `RowLevelPermissions` class, [`check_instance`]{@api py:function:vueda.core.permissions.BaseRowLevelPermissions.check_instance} evaluates the object against project rules. A `True` or `False` result replaces the decision from layers 1 and 2; `None` keeps it. Layer 3 is skipped when layer 2 returned a deny. `check_instance` does not see workflow state, so it cannot undo a state deny.

**Layer 4: Workflow-aware row-level check.** When the object belongs to a workflow-enabled model and the model defines `RowLevelPermissions`, [`check_instance_workflow`]{@api py:function:vueda.core.permissions.BaseRowLevelPermissions.check_instance_workflow} runs last. It runs regardless of the result of layer 2, and it receives that result as its `grant_or_deny` argument. Project logic here can therefore override a state deny. A `True` or `False` result is the final decision.

The same codename can therefore produce opposite decisions for two objects of one model. Two objects in different workflow states, or two objects that project row rules treat differently, can differ even though the user's baseline permission is the same for both.

## CRUD Codename and Action Mapping

VUEDA models declare `create`, `read`, `update`, `delete`, and `list` as their [`default_permissions`]{@api py:property:vueda.core.models.BaseModelMeta.default_permissions}. The [`patch_django`]{@api py:module:vueda.core.patch_django} module renames Django's `add`, `change`, and `view` codenames through {@term Permission Mapping}. It also adds `list` to every model that does not declare its own default permissions. The `auth_permission` rows therefore carry CRUD names from the first migration. [Map Django and VUEDA Permission Names](../guides/permission-name-mapping) describes how to choose a mapping, why it must be settled before the first migration, and how to check the generated codenames.

With the default mapping, [`ObjectPermissions`]{@api py:class:vueda.core.permissions.ObjectPermissions} maps each HTTP method to a codename through its [`perms_map`]{@api py:property:vueda.core.permissions.ObjectPermissions.perms_map}. `POST` requires `create`, `PUT` and `PATCH` require `update`, and `DELETE` requires `delete`. A `GET` for the `list` action requires `list`; every other `GET` action, such as retrieve or a detail extra action, requires `read`. List access and read access are separate decisions, so a user can hold either one without the other.

Codenames take the form `<app_label>.<action>_<model_name>`. For a model `myapp.Widget`, the five codenames are `myapp.create_widget`, `myapp.read_widget`, `myapp.update_widget`, `myapp.delete_widget`, and `myapp.list_widget`.

## Model Scope and Object Scope

DRF checks a request in two phases. The {@term Model-Scope Check} runs [`has_permission`]{@api py:function:vueda.core.permissions.ObjectPermissions.has_permission} before any object is fetched. It passes no object to `has_perm`, so only layer 1 applies. The {@term Object-Scope Check} runs [`has_object_permission`]{@api py:function:vueda.core.permissions.ObjectPermissions.has_object_permission} on the fetched object and passes it to `has_perm`, so all four layers apply. A `list` request has no object check; row filtering decides which rows it returns.

On a workflow-enabled model, `ObjectPermissions` can defer its own model-scope denial when a state rule grants the codename to one of the user's groups ({@term Model-Scope Deferral}). The request then reaches a later state-aware decision: the object check for object actions, or state filtering for `list`. Every other permission class on the viewset still has to pass, so authentication and application permission classes keep their authority. [Workflow as a Permission Overlay](./workflow-permission-overlay) describes which actions defer.

## Row-Level Permissions

{@term Row-Level Permissions} are opt-in project rules in a model's `RowLevelPermissions` class, built on [`BaseRowLevelPermissions`]{@api py:class:vueda.core.permissions.BaseRowLevelPermissions}. [`check_queryset`]{@api py:function:vueda.core.permissions.BaseRowLevelPermissions.check_queryset} filters the rows of `list` and bulk delete requests in the database, and `check_instance` joins every object check as layer 3. Retrieve, update, and single-object delete do not filter rows; their object check decides. The two hooks are independent, so a project can list a row that an object check refuses, or the reverse. [Row-Level Permission Filtering](./row-level-permission-filtering) describes both hooks, how filtering interacts with pagination and totals, and which rows bulk delete accepts.

## Workflow Overlay and Transition Gates

{@term State Permission} rules grant or deny the same CRUD codenames that baseline permissions use, so the {@term Workflow Overlay} adds no separate permission namespace. They form layer 2 of an object check, and [`filter_rows_for_user`]{@api py:function:vueda.core.permissions.filter_rows_for_user} applies them to `list` rows even when the model defines no `RowLevelPermissions`. Executing a transition is a separate check: the user needs every {@term Workflow Permission} and {@term Transition Permission} that the permission rows name, and the transition must leave the object's current state. A workflow or transition with no permission rows denies every user. [Workflow as a Permission Overlay](./workflow-permission-overlay) describes state rule evaluation, the transition gates, and the gate that each workflow endpoint applies.

## Related Rows That a Write Links {#related-rows-that-a-write-links}

A write that sets a relation links the parent to existing rows of the related model, such as a cart to a customer. The user may link only the rows that they may list on the related model. Linking a row needs no `update` permission on that row, and it leaves the row unchanged.

[`linkable_rows`]{@api py:function:vueda.core.permissions.linkable_rows} decides those rows from the relation field's own queryset:

- When the related model has a registered viewset, the user must pass that viewset's model-scope check for `list`. A workflow state grant of `list` passes it, as {@term Model-Scope Deferral} describes. The rows are the viewset's `get_queryset()` for a `list` request with no query parameters, filtered by the related model's row-level and state rules for `list`.
- When the related model has no registered viewset, the user must hold the related model's `list` codename. The rows are the field's queryset, filtered by the related model's row-level and state rules for `list`.

A row also has to be in the relation field's queryset. That queryset includes the model field's `limit_choices_to`, and a queryset that the serializer declares on the field. When a field class overrides `get_queryset()`, the rule narrows the rows that the override returns.

A VUEDA relation field applies the rule. Its class uses [`VuedaRelatedFieldMixin`]{@api py:class:vueda.core.serializers.fields.VuedaRelatedFieldMixin}, as `VuedaPrimaryKeyRelatedField` and `VuedaSlugRelatedField` do. `VuedaSerializer` builds each relation field that it derives from the model with one of these two classes. A plain DRF relation field, such as a `PrimaryKeyRelatedField` that a serializer declares, applies no rule and links any row of its queryset. The [`check_relation_field_classes`]{@api py:function:vueda.info.checks.check_relation_field_classes} system check reports each such field on a registered serializer as `vueda_info.E020`. It reports each `Meta.expandable_fields` entry that names a plain DRF relation field class too, such as `(serializers.PrimaryKeyRelatedField, {"queryset": Customer.objects.all()})`. A write that names the entry in `nw` replaces the relation field with that class, so the write links any row of its queryset.

A VUEDA relation field declared with `links_any_row=True` links any row of its queryset, including a row that the user may not list. Use it for a field whose rows a user links without seeing them. An example is a referral code on a public sign-up form, which links the customer who referred the visitor. `vueda_info.E020` does not report such a field. A pk-only nested entry that resolves through the field accepts the same rows. Pass the setting as a keyword argument when declaring the field, or through `Meta.extra_kwargs` for a field that `VuedaSerializer` builds from the model:

```python
class SignUpSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = Customer
        fields = ["id", "name", "referred_by"]
        extra_kwargs = {"referred_by": {"links_any_row": True}}
```

Through a field declared with `links_any_row=True`, a user can learn which rows exist, including rows that they may not list. A write that names a hidden row succeeds, while a key that names no row fails with a `400`, so the response tells the user which keys exist. The response does not describe the linked row. A request that expands the relation returns the row's primary key, because [an expand returns only rows that the user may list](./field-and-expand-semantics#related-rows-that-an-expand-returns).

`VuedaSerializer` also applies the rule to a nested entry that names an existing row by its primary key, which links that row. The entry can hold only the key, or the key and changes to the row. A change to the row also needs `update` on the related model, as [Related-Row Authorization](./nested-write-compatibility#related-row-authorization) describes. The rule has these effects and limits:

- A key that names a row outside these rows fails with the same `400` as a key that names no row. The response does not reveal whether the row exists.
- A value that the saved parent already holds always passes, even when the user may no longer list that row. An update form sends every value with each save, so an unchanged value never blocks the save. [Rows That the User May Not List](./nested-write-compatibility#rows-that-the-user-may-not-list) describes which links a write may remove.
- A nested row, such as an item of an order, is checked during the parent's validation. Its unchanged values pass when they match the saved row that the nested row updates. The parent finds that saved row by the nested row's primary key, as the save pass does. A nested row without a primary key is a new row, so every value that it sets is checked.
- An anonymous request applies the rule too. An anonymous user holds no codename and belongs to no group, so they may link only the rows of a related model whose registered viewset lets anonymous users list. A public form that links other rows declares its field with `links_any_row=True`.
- A serializer that runs without a request, or with a request that has no user, applies no rule. Code that saves through a serializer outside a request, such as a management command, links any row of the field's queryset.

The field choices endpoint offers the same rows for the same user and field, so a form's options match what a save accepts. It answers `403` to a user who fails the `list` check. For a field declared with `links_any_row=True`, the endpoint still offers only the rows that the user may list. The setting changes which rows a write accepts, not which rows a user may see, so a form for that field offers fewer rows than a save accepts. [Choice-Backed Fields and Lookup Models](../guides/choices-and-lookups) describes the endpoint.

A {@api ext:django:django.contrib.contenttypes.fields.GenericForeignKey} points at a row through two model fields: a content type and an object id. `VuedaSerializer` applies the rule to the row that the pair names, whenever the serializer writes either field. When the serializer does not write a field, or the body leaves it out, the check takes that field's value from the saved row. A `PATCH` of the object id alone therefore checks the new target. The target must be among the rows that `linkable_rows` keeps for the target model. The check has these effects and limits:

- Each of these fails with the same `400`, so the response does not reveal whether a row exists:
    - A target that the user may not list.
    - A target that does not exist.
    - An object id that the target model's primary key cannot hold.
- The error is under the object id field. When the serializer writes only the content type, the error is under the content type field.
- A content type that names no installed model fails with a `400` under the content type field.
- A pair that the saved row already holds passes, as an unchanged value of any relation does. A nested row's pair passes when it matches the saved row that the nested row updates.
- The check follows the field names that the `GenericForeignKey` declares, whatever field class the serializer uses for them. That includes a declared {@api py:class:vueda.core.fields.serializers.ContentTypeField}.
- A content type field declared with `links_any_row=True` lets a write point at any row of the target model. `ContentTypeField` takes the setting too.
- On a create, a view can supply the field that the serializer does not write when it saves the row, such as in `perform_create`. Validation cannot see that value, so the rule does not check that create.

When `VuedaSerializer` builds the content type field from the model, the field is a VUEDA relation field. A write that sets the content type then also needs `list` on `contenttypes.ContentType`.

## Recent Reauthentication for User Accounts {#recent-reauthentication}

Permission to create or update users does not cover every write on its own. A write through {@api py:class:vueda.user.serializers.UserSerializer} that creates a user, sets a password, or changes an existing user's email address also needs a recent {@term Reauthentication} from the requesting user. The rule applies to a user who signed in through a session, on their own account and on other users' accounts. Without a recent reauthentication, the server answers `401` with `Reauthentication required` and saves nothing. The permission checks still run, so a reauthentication never grants a change that the user may not make.

[Build a Re-Authentication View](../guides/build-auth-views.md#build-a-re-authentication-view) lists the other requests that need a reauthentication, and the writes that this rule leaves out.

## Model Info Access

[`ModelInfoViewSet`]{@api py:class:vueda.info.viewsets.ModelInfoViewSet} answers a signed-in user who may act on the model that the {@term Model Info} describes. The user must pass at least one action of the model's viewset, so that its `model_actions` is not empty. An action counts when it is one of these:

- each built-in action that the user passes through the permission classes of the model's own viewset, including a workflow state grant;
- each extra action that the viewset allows the user.

A model registered with `register_serializer` has no viewset and no actions. Its model info answers a user who holds one of the model's CRUD codenames, or whom a workflow state grants one. When the canonical serializer is a `VuedaReadonlySerializer`, only the `read` and `list` codenames count. `PERMISSION_NAMES_MAPPING` renames each codename.

Any other user gets `403`. A model that VUEDA does not register, or that does not exist, answers with the same `403`. A user who holds one of its CRUD codenames gets `404` for it instead. A superuser holds every codename. The list of registered models holds only the models whose model info the user may read. It is empty for a user who may act on no model. Model info needs no `contenttypes` permission.

A state rule that denies an action does not count against the user here. A deny applies to an object in that state, and model info describes the model rather than any one object.

The client loads model info before it opens a model's route, so a user whom model info refuses can open no route of the model. Model info gives access to metadata only. Each request to the model's own endpoints still runs the model's own permission checks.

## Server Authority and UI Visibility

Every decision on this page is server enforcement. The client reads permission results to choose which routes, buttons, and actions to show, and that choice is UI behavior only. An object's {@term Available Actions} are the actions that the server allows on it; [Action Contract and Availability](./action-contract-and-availability) describes how the server computes them. [Authorization vs UI Semantics](./authorization-vs-ui-semantics) describes where server enforcement ends and UI visibility begins.

## Why Refused Requests Fail Differently

The layer that refuses a request decides how the refusal looks. The [Permissions reference](../reference/permissions) lists the status code for each case.

**A model-scope denial stops the request before VUEDA fetches any object.** The response reveals nothing about any row.

**An object-scope denial hides an object the user cannot read.** VUEDA keeps the behavior of DRF's [`DjangoObjectPermissions`]{@api ext:drf:rest_framework.permissions.DjangoObjectPermissions}. A refused read answers as if the object did not exist. A refused write answers the same way when the user also lacks `read` on the object, and as a denial when the user can read it. On retrieve, the refusal comes from layers 2 to 4: a state deny, `check_instance`, or `check_instance_workflow`.

**An unknown model answers like a refused one.** Model info, the choices endpoints, the workflow endpoints, and workflow state history name their model in the URL. When that model does not exist, each endpoint answers with the status and body that it gives a user who may not use an existing model. A user who holds the permission that the endpoint checks on the named model gets `404` instead. A superuser holds every permission. The workflow detail route checks no permission on the model, and it answers an unknown model with the `404` that a model without a workflow gets. The choices endpoints check `read` on the model before they look up the field or filter, so only a user with `read` sees the model's field and filter names.

**A list never fails because of row rules.** Filtering removes rows before pagination, so a user with `list` permission receives the rows they may see, possibly none.

**Bulk delete refuses the whole batch.** When any requested pk is missing, filtered out, or refused by its object check, [`destroy`]{@api py:function:vueda.core.viewsets.VuedaViewSet.destroy} deletes nothing. It reports each such pk with the message `"Object with pk=... does not exist."`. Missing and refused rows get the same message, so the response does not reveal which rows exist.

**Workflow endpoints check `vueda_workflow.read_workflow` first.** [`WorkflowViewSet.check_permissions`]{@api py:function:vueda.workflow.viewsets.WorkflowViewSet.check_permissions} applies this gate before any object check, so it refuses a user who lacks that permission even when the user's object permissions would allow the request. Current object state and workflow state history do not require it; they follow the object's own `read` permission. For [`permitted_transitions`]{@api rest:endpoint:GET:/vueda.workflow/workflows/{app_label}/{model}/permitted_transitions/}, a model that does not enable `class Vueda.Workflow` answers an empty list to any user who can read the model. An enabled model with no workflow definition raises `WorkflowNotConfiguredError`.

**Transition refusals are validation errors.** After the object's own `read` check passes, a missing workflow or transition permission is reported as a validation error. So is an unknown transition code, or a transition that does not leave the current state. A row that another request holds locked is reported the same way, with the message `"This object cannot be updated right now. Please try again."`.

**A state grant can move a denial from model scope to object scope.** Only a grant that matches the user's groups, the action's codename, the model's content type, and its workflow defers a model-scope denial. Unrelated rules and state denies leave that denial in place. After deferral, the object check decides each object through all four layers, and a list returns only the rows that a state rule grants.
