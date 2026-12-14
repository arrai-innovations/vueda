---
title: Lock Fields to Specific Write Actions
type: how-to
audience: integrator
status: draft
---

# Lock Fields to Specific Write Actions

{@api py:class:vueda.core.serializers.ExcludeFieldsSerializerMixin} makes named fields read-only for `create`, `update`, or `partial_update` on one serializer. Use it when the read and write field sets differ by only a few fields. For example, a timesheet's `supervisor` is set only after creation, and its `employee` cannot change once the timesheet exists.

When the write field set differs enough that you want separate serializer classes, follow [Split Read/Write Serializers Safely](split-read-write-serializers) instead.

## Declare the Exclusions

Put the mixin before {@api py:class:vueda.core.serializers.VuedaSerializer} in the class bases. List field names in `Meta.exclude_create_fields`, `Meta.exclude_update_fields`, and `Meta.exclude_partial_update_fields`:

```python
from vueda.core.serializers import ExcludeFieldsSerializerMixin
from vueda.core.serializers import VuedaSerializer


class TimesheetSerializer(ExcludeFieldsSerializerMixin, VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = Timesheet
        fields = ["id", "period_start", "period_end", "employee", "supervisor"] + VuedaSerializer.Meta.fields
        exclude_create_fields = ["supervisor"]
        exclude_update_fields = ["employee"]
        exclude_partial_update_fields = ["employee"]
```

The mixin marks each field in the list for the view's action read-only:

- `exclude_create_fields` applies when the action is `create`, which a `POST` runs.
- `exclude_update_fields` applies when the action is `update`, which a `PUT` runs.
- `exclude_partial_update_fields` applies when the action is `partial_update`, which a `PATCH` runs.

Each action reads only its own list. A `PATCH` does not read `exclude_update_fields`, so set both update lists to lock a field for both methods. An empty list counts as set. Any other action, including an {@term Extra Action}, gets no exclusions. [Per-Action Settings](../core-concepts/field-and-expand-semantics.md#per-action-settings) lists every setting that applies to one action, and the default for each action.

The mixin only adds read-only markings. A field that is read-only through `read_only_fields` or `extra_kwargs` stays read-only for every action. Excluded fields stay in `Meta.fields` and in every response.

An expand cannot unlock an excluded field. When a write names the field in the `e` parameter, the field gets a read-only nested serializer, and the write ignores the field's data. An expand whose `source` names the excluded field is locked in the same way. Responses still expand the field. The lock matches the field by name, so it also applies to the expand of a field that the serializer class declares, although that field's plain form stays writable. A `read_only: False` option on the expand does not unlock an excluded field.

The markings go through DRF's `extra_kwargs`, which reach only the fields that the serializer builds from the model. A field declared on the serializer class ignores every exclusion list and stays writable. List only generated fields.

Exclude only fields that the database can leave empty: nullable columns, or columns with a default. A `create` that leaves a required column unset raises {@api ext:django:django.db.IntegrityError} on insert, and the client gets a `500`.

Use a serializer with this mixin only on a ViewSet, because only a ViewSet has an action. Any other DRF view is rejected by a system check and at request time. [Attach the Serializer to Its Viewset](#attach-the-serializer-to-its-viewset) explains why.

## Attach the Serializer to Its Viewset

The mixin reads the action from the view in the serializer context. Make the serializer the {@api ext:drf:rest_framework.generics.GenericAPIView.serializer_class} of the routed viewset that handles the request:

```python
from vueda.core.viewsets import VuedaViewSet


class TimesheetViewSet(VuedaViewSet):
    queryset = Timesheet.objects.all()
    serializer_class = TimesheetSerializer
```

Registering the pair with {@api py:function:vueda.info.registration.register} works the same way. That is the {@term Canonical Registration} that most models use.

When the context has no view, the mixin excludes no fields. Every field keeps its declared writability. This covers code that builds the serializer without a context.

A {@term Serializer-Only Registration} made with {@api py:function:vueda.info.registration.register_serializer} is also allowed. The serializer has no ViewSet of its own, so it receives no `create` or `update` request for the exclusions to restrict. Model info builds it either without a view or with the model info endpoint's own ViewSet in context. That ViewSet's `retrieve` action reads no exclusion list, so neither way locks a field. Model info reports no `read_only_actions` for the serializer's fields or expands.

### Views That Are Not ViewSets

Only a ViewSet has an action. A DRF generic view, such as `CreateAPIView` or `UpdateAPIView`, handles `create` and `update` requests without one, so the mixin cannot tell which exclusions apply. A write through such a view could set every field that the exclusions lock. So VUEDA does not allow the mixin on any view that is not a ViewSet:

- The mixin raises `ImproperlyConfigured` when it builds its fields with such a view in context. That happens on every request that builds the serializer, reads included. A request that never builds it, such as a `DELETE`, does not raise.
- The `vueda_core.E021` system check reports a routed view whose serializer uses the mixin, before any request reaches it. The error names each route of that view. [Run the System Check](#run-the-system-check) lists the uses that the check cannot see.

The rule also covers read-only views such as `RetrieveAPIView`. They cannot write, but one rule for every view that is not a ViewSet is simpler to follow than a rule that depends on which methods a view handles. For a generic view, use a serializer without the mixin. To lock a field there, pass `read_only=True` to the field, or give that view its own serializer class that lists the field in `Meta.read_only_fields`.

VUEDA's own `WhoIsView` is a `RetrieveAPIView`. It uses the serializer named by `REST_AUTH["USER_DETAILS_SERIALIZER"]`. If `E021` names `WhoIsView`, point that setting at a serializer without the mixin.

### Nested and Expanded Serializers

Do not nest this serializer as a declared field on another serializer, and do not name it in another serializer's `Meta.expandable_fields`. A nested or expanded serializer shares its parent's context, so its exclusions would follow the parent view's action rather than an action of its own. VUEDA does not support that behavior, and the system check rejects both placements. Put the exclusions on the routed serializer, and nest or expand a serializer without the mixin.

The parent's own exclusions cannot lock fields inside a nested serializer either. A nested serializer is a declared field, and declared fields ignore every exclusion list. To lock a nested serializer's fields for one action, give that action its own serializer classes. Subclass the nested serializer and mark the fields read-only in its `Meta`. Then subclass the parent to nest that version, and select the parent subclass for the action with {@api py:class:vueda.core.viewsets.PerActionSerializerMixin}:

```python
from vueda.core.serializers import VuedaSerializer
from vueda.core.viewsets import PerActionSerializerMixin
from vueda.core.viewsets import VuedaViewSet


class InvoiceLineSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = InvoiceLine
        fields = ["id", "product", "quantity"] + VuedaSerializer.Meta.fields


class InvoiceLineUpdateSerializer(InvoiceLineSerializer):
    class Meta(InvoiceLineSerializer.Meta):
        read_only_fields = ["product"]


class InvoiceSerializer(VuedaSerializer):
    lines = InvoiceLineSerializer(many=True)

    class Meta(VuedaSerializer.Meta):
        model = Invoice
        fields = ["id", "customer", "lines"] + VuedaSerializer.Meta.fields


class InvoiceUpdateSerializer(InvoiceSerializer):
    lines = InvoiceLineUpdateSerializer(many=True)


class InvoiceViewSet(PerActionSerializerMixin, VuedaViewSet):
    queryset = Invoice.objects.all()
    serializer_class = InvoiceSerializer
    update_serializer_class = InvoiceUpdateSerializer
    partial_update_serializer_class = InvoiceUpdateSerializer
```

A `create` request can set each line's `product`. An `update` or `partial_update` request can change a line's `quantity` but not its `product`.

The read-only `product` also applies to a line that an update request adds. That line is saved without a `product`, which fails when the foreign key is required. If an update request can add lines, keep `product` writable and reject a changed `product` on an existing line in `validate()` instead. [Split Read/Write Serializers Safely](split-read-write-serializers) covers per-action serializer classes in more detail.

## Run the System Check

Run `manage.py check` after you add the mixin or move a serializer that uses it. {@api py:function:vueda.core.checks.check_exclude_fields_serializer_usage} starts from every routed DRF view and every registered serializer. From each serializer, it follows nested fields and `Meta.expandable_fields`. It reports:

- `vueda_core.E007` for a serializer with the mixin used as a nested field.
- `vueda_core.E008` for a serializer with the mixin named in any `Meta.expandable_fields` entry, even when it is also routed.
- `vueda_core.E021` for a routed DRF view that is not a ViewSet and whose serializer uses the mixin.

Each error names the serializer. `E007` and `E008` also name the parent serializer and field, and `E021` names the view and each of its routes.

`E021` reads the `serializer_class` passed to `as_view()`. When none was passed, it reads the view's `serializer_class` attribute. It cannot see a serializer that a view picks in `get_serializer_class()`.

It also cannot see a serializer that another serializer builds while it renders a response. A {@api py:class:vueda.core.serializers.GenericForeignKeySerializer} field builds the {@term Canonical Serializer} of the object that it points to, with the parent's context. When that canonical serializer uses the mixin and the parent's view is not a ViewSet, the response fails with `ImproperlyConfigured`.

In both cases, the mixin's `ImproperlyConfigured` error is the only report, and it comes when a request builds that serializer.

## Upgrade a Serializer That Sets Only `exclude_update_fields`

Before `exclude_partial_update_fields` existed, `exclude_update_fields` locked its fields for both `update` and `partial_update`. It now applies only to `update`. A serializer that sets `exclude_update_fields` without `exclude_partial_update_fields` therefore lets a `PATCH` set the fields that it locks for a `PUT`.

The `vueda_core.W002` system check warns about each such serializer. To keep `PATCH` the same as `PUT`, add one line to the serializer's `Meta`:

```python
exclude_partial_update_fields = exclude_update_fields
```

To give `PATCH` its own rules, list the fields that a `PATCH` cannot set instead. An empty list counts as set, so `exclude_partial_update_fields = []` lets a `PATCH` set every field and stops the warning.

The same check warns about a viewset that sets `permit_update_expands` without `permit_partial_update_expands`, or `update_serializer_class` without `partial_update_serializer_class`. It checks every loaded serializer with the mixin whose `Meta` names a model, and every loaded viewset with a `partial_update` action, including those that pick their serializer in `get_serializer_class()`.

A project can silence the warning with `SILENCED_SYSTEM_CHECKS`. The server still answers a `PATCH` from any caller that has permission, so silencing the warning accepts that a `PATCH` excludes no fields. The bundled client saves an update view with `PUT`, so its default forms do not send a `PATCH`.

## Reject Submitted Values Explicitly (Optional)

A request that sends a value for an excluded field still succeeds. DRF skips read-only fields when it reads the body, so no `400` is returned:

- On `create`, the new row stores the field's model default, for example `None` for a nullable foreign key.
- On `update` and `partial_update`, the field keeps its stored value.

To answer with a `400` instead, check the raw body in `validate()` and raise {@api py:class:vueda.core.exceptions.VuedaValidationError}:

```python
from vueda.core.exceptions import VuedaValidationError


class TimesheetSerializer(ExcludeFieldsSerializerMixin, VuedaSerializer):
    # Meta as above

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.context["view"].action == "create" and "supervisor" in self.initial_data:
            raise VuedaValidationError({"supervisor": ["Set the supervisor after the timesheet exists."]})
        return attrs
```

`validate()` runs only after every field passes field validation, so a request with other field errors reports those first.

## Excluded Fields in Client Forms

{@term Model Info} reports each excluded field with `read_only_actions`, which lists the write actions that cannot set the field. It reports the same key on the `model_expands` entry of each expand that the exclusions lock. [Server-Client Metadata Contract](../core-concepts/server-client-metadata-contract.md#metadata-sections) describes the key.

The default create and update forms read `read_only_actions`:

- The create form leaves out each `exclude_create_fields` entry. It does not show the field or submit it.
- The update form shows each `exclude_update_fields` entry with its read-only widget. It does not submit the field.
- When a form's `expand` names an expand that its action locks, the form renders the expand's inline and the inline's rows read-only.

The list and read views show these fields as they show any other field. The forms only change what the user sees and what the client sends. The server enforces the exclusions on every write, whatever the request body holds.

To leave an `exclude_update_fields` entry out of the update form entirely, set that view's `displayFields` with {@api js:method:@arrai-innovations/vueda/stores/storeModelConfig#storeModelConfig.setConfig}:

```js
storeModelConfig().setConfig({ app: "timesheet", model: "timesheet" }, null, {
    update: {
        displayFields: ["period_start", "period_end", "supervisor"],
    },
});
```

Field lists, `fieldDetails`, and `expandDetails` that you set with `setConfig` take precedence over these defaults. A field list that you set can name a locked field. The form still shows that field read-only, because the view's default `fieldDetails` marks it `readOnly`. [Configure `list`/`read`/`create`/`update` Views](configure-crud-views.md#choose-each-views-field-lists) describes the {@term View Field Lists} and how each view uses them.

## Test Checklist

- A `create` that sends a value for each `exclude_create_fields` entry succeeds and saves the model default.
- An `update` that sends a value for each `exclude_update_fields` entry succeeds and keeps the stored value.
- A `partial_update` that sends a value for each `exclude_partial_update_fields` entry succeeds and keeps the stored value.
- The model info response lists `read_only_actions` on each excluded field, and on each expand of an excluded field.
- The default create form leaves out each `exclude_create_fields` entry. The default update form shows each `exclude_update_fields` entry read-only.
- `manage.py check` reports no `vueda_core.E007`, `E008`, or `E021` errors, and no `vueda_core.W002` warning.
- `manage.py spectacular`, or your schema generation step, succeeds.

## Troubleshooting

**`manage.py check` reports `vueda_core.E007` or `vueda_core.E008`.** The serializer is nested or expanded somewhere. The error names the parent serializer and field. Remove the mixin from the nested serializer. To lock its fields for one action, follow the example in [Nested and Expanded Serializers](#nested-and-expanded-serializers).

**`manage.py check` reports `vueda_core.E021`, or a request raises `ImproperlyConfigured`.** A DRF view that is not a ViewSet uses a serializer with the mixin. The view has no action, so the mixin cannot tell a `create` from an `update`, and a write could set the fields that the exclusions lock. Route the serializer through a ViewSet, or follow [Views That Are Not ViewSets](#views-that-are-not-viewsets) for other ways to lock the fields.

**`manage.py check` reports `vueda_core.W002`.** The serializer sets `exclude_update_fields` without `exclude_partial_update_fields`, so a `PATCH` can set the fields that a `PUT` cannot. Follow [Upgrade a Serializer That Sets Only `exclude_update_fields`](#upgrade-a-serializer-that-sets-only-exclude-update-fields).

**A `PATCH` sets a field that `exclude_update_fields` lists.** This is expected. A `PATCH` reads only `exclude_partial_update_fields`. Add the field to that list.

**An excluded field is writable outside a request.** This is expected. Without a view in context, the mixin excludes no fields. The exclusions apply only to `create`, `update`, and `partial_update` requests handled by a ViewSet.

**`IntegrityError` on create.** A field in `exclude_create_fields` has a required database column. Give the column a default, make it nullable, or remove the field from the list.

**The OpenAPI schema marks the wrong fields read-only.** drf-spectacular describes the `create`, `update`, and `partial_update` request bodies with one shared component named after the serializer. Its read-only markings match only one of those actions.
