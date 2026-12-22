---
title: Choice-Backed Fields and Lookup Models
type: how-to
audience: integrator
status: draft
---

# Choice-Backed Fields and Lookup Models

This guide shows how to give a field a set of options, how to build a widget that loads those options, and how to declare a {@term Lookup} model for a table of codes and names.

A {@term Choice-Backed Field} carries `choices` in its {@term Model Info} entry. The value is either the full list of `{label, value}` pairs, or `true` when the options are another model's rows. Choice values are always strings. A value that a user picks from a relation field's options is stored as that string, such as `"7"` for primary key `7`. A saved value keeps the form that it loaded with. [Primary Key and Identifier Discipline](../core-concepts/pk-and-identifier-discipline.md#choice-identifier-value-semantics) explains why.

## Make a Field Choice-Backed

1. Declare the options on the server.
    - For a fixed set, give the model field Django's [`choices`]{@api ext:django:django.db.models.Field.choices}. For a filter, use a [`ChoiceFilter`]{@api ext:django-filter:django_filters.filters.ChoiceFilter}.
    - For another model's rows, add a [`ForeignKey`]{@api ext:django:django.db.models.ForeignKey} or [`ManyToManyField`]{@api ext:django:django.db.models.ManyToManyField} to that model. For a filter, use a [`ModelChoiceFilter`]{@api ext:django-filter:django_filters.filters.ModelChoiceFilter}. To offer the values that a column already holds, use an [`AllValuesFilter`]{@api ext:django-filter:django_filters.filters.AllValuesFilter}.

2. Give the related model a label. Each option shows the related row's {@term Formatted Name}. [Create a CRUD Surface](./create-crud-surface.md#the-formatted-name-contract) describes how to set it.

3. Make the options reachable. The source that the default UI loads options from depends on how you declare the field:

    | Model info `choices` | Declared as                                                      | Default UI loads options from                                                                                                                                   |
    | -------------------- | ---------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
    | A list               | Fixed choices on a field or filter                               | The list itself, with no request                                                                                                                                |
    | `true`               | A form field with a primary key or slug relation                 | {@api rest:endpoint:GET:/vueda.info/model_info_choices/{app_label}/{model}/{field}/}, searched as the user types                                                |
    | `true`               | A form field that sets `relatedModelRoutes` in its `widgetProps` | The related model's list endpoint, searched as the user types                                                                                                   |
    | `true`               | A filter                                                         | {@api rest:endpoint:GET:/vueda.info/model_info_filter_choices/{app_label}/{model}/{field}/}, when the filter form opens or the URL holds a value for the filter |

    A form's relation field reads the field choices endpoint by default. Its options are the rows of the field's own queryset that the user may link, so they match the rows that a save accepts. [Related Rows That a Write Links](../core-concepts/permission-model.md#related-rows-that-a-write-links) describes those rows. The related model needs no viewset. A field that needs columns of the related model, such as grouped options, opts into the related model's list endpoint instead. Its options then follow that viewset's queryset and rules, not the field's. Without the opt-in, `modelFields`, `modelExpandFields`, `modelOrdering`, `grouped`, and `groupBy` do nothing, and the combobox logs a console warning that names the field. Set the opt-in through model config:

    ```js
    storeModelConfig().setConfig("store", "product", {
        widgetProps: {
            category: { relatedModelRoutes: true, grouped: true, groupBy: "parent" },
        },
    });
    ```

    Set `relatedModelRoutes` only for a primary key relation. The options of the list endpoint hold primary keys, so a slug relation cannot save them.

    For the list endpoint, register and route the related model like any other model, as [Create a CRUD Surface](./create-crud-surface.md) describes. Users who fill the field need `read` and `list` on the related model.

    For the choice endpoints, users need `read` on the source model. This applies to create forms too: a user who holds `create` on the source model but not `read` gets no options for its relation fields. Give each role that creates or updates the source model `read` on it. When the options are another model's rows, each endpoint also checks `list` on that model. The field choices endpoint runs the same `list` check that a write runs before it links a row. [Related Rows That a Write Links](../core-concepts/permission-model.md#related-rows-that-a-write-links) describes that check. The filter choices endpoint checks that the user holds the `list` codename of that model, such as `shop.list_customer`. The filter choices endpoint builds its options only from the rows that the registered viewset's `list` view reads. For another model's rows, the user must also be able to list each related row. [Filter Choices and Permission Surfaces](../core-concepts/filtering-and-ordering-semantics.md#filter-choices-and-permission-surfaces) describes that rule. [`ModelInfoChoicesViewSet`]{@api py:class:vueda.info.viewsets.ModelInfoChoicesViewSet} and [`ModelInfoFilterSetChoicesViewSet`]{@api py:class:vueda.info.viewsets.ModelInfoFilterSetChoicesViewSet} describe each endpoint's checks, errors, ordering, and filter narrowing.

4. Check the model info. Request `GET /routes/vueda.info/model_info/<app_label>/<model>/` ({@api rest:endpoint:GET:/vueda.info/model_info/{app_label}/{model}/}). Find the field under `model_fields` or the filter under `model_filtering`. Fixed choices appear as a list. Another model's rows appear as `"choices": true`, with `app_label` and `model` naming the related model. A form field's entry also has `searchable`, which is `true` when the field choices endpoint searches the field's options, and `opens_related_row`, which [Show a Choice-Backed Value Read-Only](#show-a-choice-backed-value-read-only) describes.

## Search a Relation Field's Options

The field choices endpoint, `GET /routes/vueda.info/model_info_choices/<app_label>/<model>/<field>/`, takes the search parameter `s` for a form field whose options are another model's rows. It searches only the field's options, which are the rows of the field's queryset that the user may link. The related model needs no viewset. The `search_fields` prefixes `^`, `=`, `#`, `~`, and `V:` work as [Search Contract Surface](../core-concepts/filtering-and-ordering-semantics.md#search-contract-surface) describes.

The endpoint sorts the options by label, and the primary key breaks ties. When the related model's formatted name comes from `get_formatted_name()`, the options follow the order of the field's queryset instead, which is the model's `Meta.ordering` unless the queryset sets its own order. A ranked search sorts by rank. `ModelInfoChoicesViewSet` describes the endpoint's pages and its `value` filter.

1. Choose what a search matches. By default, a search matches the related row's formatted name, which is the label that each option shows. To match other columns, give the field `search_fields`:

    ```python
    from vueda.core.serializers import VuedaPrimaryKeyRelatedField
    from vueda.core.serializers import VuedaSerializer


    class ProductSerializer(VuedaSerializer):
        special_care = VuedaPrimaryKeyRelatedField(
            queryset=SpecialCare.objects.filter(active=True),
            many=True,
            search_fields=["name", "code"],
        )

        class Meta(VuedaSerializer.Meta):
            model = Product
            fields = ["id", "name", "special_care", "category"]
            extra_kwargs = {
                "category": {"search_fields": ["name", "code"]},
            }
    ```

    - Declare a relation field with [`VuedaPrimaryKeyRelatedField`]{@api py:class:vueda.core.serializers.VuedaPrimaryKeyRelatedField} or [`VuedaSlugRelatedField`]{@api py:class:vueda.core.serializers.VuedaSlugRelatedField}, and pass `search_fields` as an argument. DRF's own `PrimaryKeyRelatedField` and `SlugRelatedField` do not accept `search_fields`.
    - `VuedaSerializer` builds the relation fields that you do not declare with these classes, so `Meta.extra_kwargs` can set `search_fields` on them, as for `category` above. DRF ignores `extra_kwargs` for a field that the serializer declares.
    - With `many=True`, DRF passes `search_fields` to the field that handles each related row.
    - An entry can follow relations, including a reverse foreign key and a many-to-many relation. An option whose related rows match more than once still appears once. An entry can also name a column that the field's queryset annotates. The `vueda_info.E021` system check reports an entry that names neither a column nor an annotation of the field's queryset, such as a misspelled column. It also reports an entry that ends on a relation, such as `product`, because a search compares text with a column. Name a column of the related model instead, such as `product__name`.
    - PostgreSQL cannot run a "contains" search on a column with a case-insensitive collation. Name a column with the default collation instead.

2. Handle a related model whose formatted name comes from `get_formatted_name()`. The database has no column to match against that label, so the field is not searchable by default. The endpoint ignores `s` for it, and the `vueda_info.W003` system check warns about the field. Fix the warning in one of three ways:
    - Give the field `search_fields` that name database columns.
    - Set `formatted_name_lookup_expression` on the related model, as [Create a CRUD Surface](./create-crud-surface.md#the-formatted-name-contract) describes.
    - Pass `used_without_search=True` to the field when its options need no search, such as a short list. Only the value `True` counts.

    The `vueda_info.W004` system check warns about `used_without_search=True` on a field whose related model has a database label, because the endpoint could search that field. An empty `search_fields` raises `ValueError` when the field is created, so `used_without_search` is the one setting that turns search off.

3. Check the field. A field that model info reports as not searchable shows no search box in its combobox. Run `python manage.py check`. [`check_relation_search_configuration`]{@api py:function:vueda.info.checks.check_relation_search_configuration} reports `vueda_info.W003`, `vueda_info.W004`, and `vueda_info.E021`. Then request the field's options with a search term, such as `GET /routes/vueda.info/model_info_choices/store/product/special_care/?s=fragile`, as a user who has `read` on the source model and `list` on the related model.

## Narrow a Relation Field's Options by Another Value

A dependent field offers only the rows that match a value chosen elsewhere on the form, such as the cities of the selected country. The field's own `get_queryset()` applies that rule. VUEDA then keeps only the rows that the user may link, as [Related Rows That a Write Links](../core-concepts/permission-model.md#related-rows-that-a-write-links) describes. The field choices endpoint builds the field with the request in its context, so `get_queryset()` can read the value from the query parameters.

1. Write the field. Read the value from the submitted data when the serializer validates a save, and from the query parameters otherwise:

    ```python
    from vueda.core.serializers import VuedaPrimaryKeyRelatedField


    class CountryCityField(VuedaPrimaryKeyRelatedField):
        def get_queryset(self):
            queryset = City.objects.all()
            country = self.selected_country()
            if country:
                queryset = queryset.filter(country=country)
            return queryset

        def selected_country(self):
            data = getattr(self.root, "initial_data", None)
            if data is not None:
                return data.get("country")
            request = self.context.get("request")
            if request is None:
                return None
            return request.query_params.get("country")
    ```

    A save sends the country in the request body, not in the query parameters. Reading it from `initial_data` applies the same rule when the form is saved, so the field rejects a city of another country.

2. Declare the field on the serializer, such as `city = CountryCityField()`.
3. Send the value from the form. In model config, give the field's widget `displayDependencies`, which names the fields whose values it reads, and a `getExtraParams` function. The combobox calls the function with those values, and sends what it returns to the field choices endpoint. When the values change, the combobox drops its loaded options and loads new ones:

    ```js
    storeModelConfig().setConfig("geo", "address", {
        widgetProps: {
            city: {
                displayDependencies: ["country"],
                getExtraParams: ({ country }) => ({ country }),
            },
        },
    });
    ```

4. Check the options. Request `GET /routes/vueda.info/model_info_choices/<app_label>/<model>/city/?country=5`. The response lists only the cities of country `5`. The request can also carry `s` to search those cities.

## Build a Widget That Loads Choices

The default widgets cover most choice-backed fields. Write a custom widget when a field needs a presentation that they do not offer. The widget below shows the options as radio buttons.

1. Write the widget. For a field whose `choices` is `true`, the form passes the widget `fieldApp`, `fieldModel`, and `fieldName`, which name the source model and the field. [`useModelChoices`]{@api js:function:@arrai-innovations/vueda/use/useModelChoices#useModelChoices} loads the options from the field choices endpoint:

    ```vue
    <script setup>
    import { useModelChoices } from "@vueda/use/useModelChoices.js";
    import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
    import { computed, ref, toRef } from "vue";

    const props = defineProps({
        ...WIDGET_PROPS,
        fieldApp: { type: String, required: true },
        fieldModel: { type: String, required: true },
        fieldName: { type: String, required: true },
    });
    const emit = defineEmits([...WIDGET_EMITS]);
    const widget = useWidget(props, emit);

    // Load the options once the field holds a value or gets focus.
    const hasBeenFocused = ref(false);
    const modelChoices = useModelChoices({
        [props.fieldName]: {
            app: toRef(props, "fieldApp"),
            model: toRef(props, "fieldModel"),
            intendToFetch: computed(() => widget.state.combinedValue != null || hasBeenFocused.value),
            isFilter: false,
        },
    });
    const options = computed(() => modelChoices.choices[props.fieldName]?.results ?? []);

    // Choice values are strings, so compare the field's value as a string.
    const selected = computed({
        get: () => (widget.state.combinedValue == null ? null : String(widget.state.combinedValue)),
        set: (value) => {
            widget.state.combinedValue = value;
        },
    });
    </script>

    <template>
        <fieldset @focusin.once="hasBeenFocused = true">
            <label v-for="option in options" :key="option.value">
                <input v-model="selected" type="radio" :value="option.value" :disabled="props.readOnly" />
                {{ option.label }}
            </label>
        </fieldset>
    </template>
    ```

    [`WIDGET_PROPS`]{@api js:property:@arrai-innovations/vueda/use/useWidget#WIDGET_PROPS} and [`useWidget`]{@api js:function:@arrai-innovations/vueda/use/useWidget#useWidget} connect the widget to the form. Set `isFilter: true` to load from the filter choices endpoint instead.

2. Assign the widget to the field with [`setConfig`]{@api js:method:@arrai-innovations/vueda/stores/storeModelConfig#storeModelConfig.setConfig}:

    ```js
    import OrderStateRadios from "./OrderStateRadios.vue";
    import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";

    storeModelConfig().setConfig(
        { app: "store", model: "customerorder" },
        { widgetComponents: { order_state: OrderStateRadios } },
    );
    ```

    [Customize Field and Widget Rendering](./custom-field-widget-rendering.md) describes the widget contract and the other ways to assign a widget.

3. Check the result. Open the create view and focus the field. The browser sends one request to `/routes/vueda.info/model_info_choices/<app_label>/<model>/<field>/`.

The client asks for one page of 200 options per field. Issue [#381](https://github.com/arrai-innovations/vueda/issues/381) tracks reaching rows past the first 200. Each new fetch sends a new request, and components that ask at the same time share one. [Reactive Data Flow](../core-concepts/reactive-data-flow.md#cached-results) describes the choice store.

## Show a Choice-Backed Value Read-Only

A field that renders read-only shows the label of its value. A field renders read-only on a read view and on an action or transition page. It also renders read-only on a create or update form when field props or model config set `readOnly: true`, and when the form lists the field as a computed field. The field's type mapping picks the read-only widget, and the widget decides where the label comes from:

- **A relation field**, primary key or slug, writable or marked `read_only=True`, renders with {@api vue:component:WidgetModelReadOnly}. It reads the label from the field choices endpoint, the same source as the edit options, so a read view and a form show the same label. It requests only the values that it shows, with a `value` filter such as `?value=CT&value=ON`. The related model needs no viewset.
- **A to-many relation field** also renders with `WidgetModelReadOnly`. It shows one label for each value, separated by commas, and loads the labels together, page by page when the server's `MAX_PAGE_SIZE` splits them. An empty relation shows an empty value. An expanded value holds the related rows, so it needs no request.
- **A relation field that sets `relatedModelRoutes`** in its `widgetProps` reads its label from the related model's routes, as its combobox does. The label links to its related row. The related model needs a registered viewset, and the user needs `read` or `list` on the related model.

For a field that reads the field choices endpoint, a label links to its related row when model info reports `"opens_related_row": true` for the field. The server reports `true` when all three conditions hold:

- The relation's values are primary keys. A slug relation never links, and neither does a primary key relation with a `pk_field`, which can change the form of each key.
- The related model has a registered viewset that implements `retrieve`.
- That viewset looks rows up by primary key, so its `lookup_field` is `pk` or the name of the primary key field.

The link also needs a viewer who can open the read view. For any other viewer, the label is plain text. The client decides only what the viewer sees, and the `retrieve` route still checks the permission.

The label needs the permissions that the field choices endpoint checks: `read` on the form's model and `list` on the related model. A user without them sees the raw value. A user who holds only `read` on the related model sees the raw value too. So does a user whose row rules hide the related row from the `list` route.

A relation field inside an inline row reads the field choices endpoint of the inline's model. For example, the `product` field of an order's `lines` reads the endpoint of the order line model. Register a serializer for that model, include the field on it, and give the user `read` on that model. Otherwise, the field shows the raw value.

A relation field of an expanded relation reads the field choices endpoint of the expanded model in the same way. For example, the `country` field shown as `order.country` reads the endpoint of the order model. The same registration, field, and `read` permission apply.

A relation field that the serializer marks `read_only=True` follows the same rules: the same label source, link condition, and permissions. DRF allows no `queryset` on such a field, so model info reports `"choices": false`, names the related model with `app_label` and `model`, and reports `"labels_from_choices": true` for a primary key or slug relation. The field choices endpoint labels the field's values from the related model's rows that the user may list, keyed by the field's `slug_field` or the primary key. It answers such a field only for requests with `value`, and returns no rows without it, because a field that never edits has no options to offer. A read-only relation that no model relation backs, such as one whose `source` reads a property, names no related model and shows its raw value. A read-only relation whose values are not keys, such as a `StringRelatedField` or a `HyperlinkedRelatedField`, reports `"labels_from_choices": false` and shows its value as it is.

Read-only widgets on one page that show values of the same field share one choices request. When the field's complete list of edit options is already loaded, a value in that list needs no request. When no option matches a value, the field shows the raw value.

A `widgetComponents` entry changes only the edit widget. A field whose edit widget is overridden to `WidgetModel` keeps the read-only widget of its type mapping.

## Declare a Lookup Model

[`Lookup`]{@api py:class:vueda.core.models.Lookup} is an abstract base for tables of codes and names, such as order states. It subclasses [`FormattedNameBaseModel`]{@api py:class:vueda.core.models.FormattedNameBaseModel}, the base that it shares with `VuedaModel`. It adds a unique `code`, a `name`, and a `formatted_name` column that copies `name`.

1. Declare the model, and point a relation at it:

    ```python
    from django.db import models

    from vueda.core.models import BaseModelMeta, Lookup, VuedaModel


    class OrderState(Lookup):
        class Meta(BaseModelMeta):
            ordering = ["name"]


    class CustomerOrder(VuedaModel):
        name = models.CharField(max_length=255)
        order_state = models.ForeignKey(OrderState, on_delete=models.PROTECT)

        class Meta(BaseModelMeta):
            pass
    ```

    Base each `Meta` on [`BaseModelMeta`]{@api py:class:vueda.core.models.BaseModelMeta}, which gives the model VUEDA's `create`, `read`, `update`, `delete`, and `list` permissions.

2. Add a serializer, filterset, and viewset:

    ```python
    from vueda.core.filters import VuedaFilterSet
    from vueda.core.serializers import VuedaLookupSerializer
    from vueda.core.viewsets import VuedaViewSet


    class OrderStateSerializer(VuedaLookupSerializer):
        class Meta(VuedaLookupSerializer.Meta):
            model = OrderState


    class OrderStateFilterSet(VuedaFilterSet):
        class Meta:
            model = OrderState
            fields = ["id", "code", "name"]


    class OrderStateViewSet(VuedaViewSet):
        queryset = OrderState.objects.all()
        serializer_class = OrderStateSerializer
        filterset_class = OrderStateFilterSet
        search_fields = ["name", "code"]
    ```

    [`VuedaLookupSerializer`]{@api py:class:vueda.core.serializers.VuedaLookupSerializer} lists `id`, `code`, `name`, and `formatted_name`. The form's relation widget sends typed text to `search_fields`. It loads several selected rows at once through the `id` filter.

3. Route the viewset under the model name, and register it in your app's [`ready()`]{@api ext:django:django.apps.AppConfig.ready}:

    ```python
    router.register(r"orderstate", OrderStateViewSet)
    ```

    ```python
    def ready(self):
        from vueda.info import register

        from .serializers import OrderStateSerializer
        from .viewsets import OrderStateViewSet

        register(OrderStateSerializer, OrderStateViewSet)
    ```

    [Create a CRUD Surface](./create-crud-surface.md#router-and-url-wiring) describes the router prefix and [model-info registration](./create-crud-surface.md#model-info-registration).

4. Create and apply the migration. Add the rows through a data migration or the model's CRUD views.

5. Grant permissions. Users who set `order_state` need `read` and `list` on the lookup model, for example `store.read_orderstate` and `store.list_orderstate`. Users who maintain the table also need `create`, `update`, and `delete`.

The model info for `customerorder` now shows `"choices": true` on `order_state`, with `model` set to `orderstate`. The create and update forms search `OrderState` rows and show each row's `formatted_name`.
