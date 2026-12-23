---
title: Arrange the Fields of a Form
type: how-to
audience: integrator
status: draft
---

# Arrange the Fields of a Form

A create, update, or read view shows one field per line at full width. VUEDA uses that arrangement for any model, because it does not know which fields belong together. Arranging a form for the people who use it is your project's job. This guide groups fields into sections and sets their widths, first for one form and then for every model.

[Configure CRUD Views](./configure-crud-views.md#choose-each-view-s-field-lists) covers which fields a form shows. A layout places only those fields.

## Choose Between Model Config and a View Component

Model config sets which fields a form shows and in what order. For sections and field widths, write a view component.

| What you want to change                      | Where to change it                                                                                                                                                         |
| -------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Which fields the form shows, and their order | [`displayFields`]{@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.displayFields} in model config                                   |
| A class on one field                         | [`fieldProps`]{@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.fieldProps} in model config, such as `{ notes: { class: "mt-4" } }` |
| The element that contains the fields         | The {@api theme-key:FormModel.fields} theme key                                                                                                                            |
| Field widths and fields that share a line    | A view component                                                                                                                                                           |
| Sections, headings, and other markup         | A view component                                                                                                                                                           |
| The same arrangement rules for every model   | [Two view components and a layout map](#arrange-every-model-s-form)                                                                                                        |

A span class, such as `form-col-4`, sets a field's width in grid columns. It has no effect in `fieldProps` on its own, because the default container is not a grid. To make the container a grid from model config, set a [`themeOverride`]{@api vue:component:FormModel:prop:themeOverride} for `FormModel.fields` in [`formProps`]{@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.formProps}. To share one grid between several models, override the theme key with a function that reads the form's [`variant`]{@api vue:component:FormModel:prop:variant}, and set `variant` in each model's `formProps`. [Customize VUEDA Appearance](./customize-vueda-appearance.md) describes theme overrides. In both cases, your project keeps its own copy of the grid's classes, and model config still cannot add a section.

## Arrange One Form

Fill the [`fields`]{@api vue:component:FormModel:slot:fields} slot of a view to replace its list of fields. This update view arranges the fields of a shop order in two sections. Save it as `src/views/vueda/ViewUpdateShopOrder.vue`, and the update route of `shop.order` renders it. [View Component Resolution Order](../core-concepts/routing-and-view-resolution-model.md#view-component-resolution-order) describes the file names.

```vue
<script setup>
import FormModelField from "@vueda/form/form-model/FormModelField.vue";
import FormGrid from "@vueda/form/layout/FormGrid.vue";
import FormSection from "@vueda/form/layout/FormSection.vue";
import FormSectionTitle from "@vueda/form/layout/FormSectionTitle.vue";
import ViewUpdate from "@vueda/views/ViewUpdate.vue";
</script>

<template>
    <ViewUpdate>
        <template #fields="{ formModel }">
            <FormSection class="max-w-5xl">
                <template #title><FormSectionTitle>Order</FormSectionTitle></template>
                <FormGrid>
                    <FormModelField :form-model="formModel" form-model-name="reference" class="form-col-4" />
                    <FormModelField :form-model="formModel" form-model-name="supplier" class="form-col-8" />
                    <FormModelField :form-model="formModel" form-model-name="notes" />
                </FormGrid>
            </FormSection>
            <FormSection class="max-w-5xl">
                <template #title><FormSectionTitle>Record</FormSectionTitle></template>
                <template #aside>set by the server</template>
                <FormGrid>
                    <FormModelField :form-model="formModel" form-model-name="total" class="form-col-6" />
                    <FormModelField :form-model="formModel" form-model-name="created_at" class="form-col-6" />
                </FormGrid>
            </FormSection>
        </template>
    </ViewUpdate>
</template>
```

The example expects a form that shows all five fields. Replace the names with your model's fields, and place every field that the form shows. The form does not show a field that the layout leaves out. A name that the form does not have shows an error in place of the field, so leave `total` and `created_at` out of a create view.

- {@api vue:component:FormSection} groups fields under a heading. Its [`title`]{@api vue:component:FormSection:slot:title} slot takes a {@api vue:component:FormSectionTitle}. Its [`aside`]{@api vue:component:FormSection:slot:aside} slot shows a short note at the other end of the heading line.
- {@api vue:component:FormGrid} is a grid of twelve columns. A field without a span class takes the full width.
- {@api vue:component:FormModelField} renders one field of the form. It applies its `class` to the field's root element, so the field needs no wrapper element.

The span classes are `form-col-3`, `form-col-4`, `form-col-6`, `form-col-8`, `form-col-9`, and `form-col-12`. A class with any other number, such as `form-col-5`, generates no CSS, and the field takes the full width.

`FormGrid` also reads a `data-col` attribute, such as `data-col="6"`, on markup that you write by hand. Do not use it on `FormModelField`, because the attribute does not reach the root element of a regular field.

### Keep the Per-Field Slots

`FormModelField` receives the per-field slots, such as `widget(reference)`, that you pass to the view or to `FormModel`. A slot that you pass directly to `FormModelField` wins over the form's slot with the same name. [Replace One Field with a Slot](./custom-field-widget-rendering.md#replace-one-field-with-a-slot) lists the slot names.

A `field(<name>)` slot replaces the element that carries the span class. Bind the slot's `fieldClass` to your own root element to keep the field's width.

A plain {@api vue:component:FieldRenderer} does not receive the form's per-field slots. When a `fields` layout renders no `FormModelField` and the form has per-field slots, `FormModel` throws in development and logs a console warning in production. To use a plain `FieldRenderer`, declare the per-field slots on it instead of on the form.

`FormModelField` accepts every `FieldRenderer` prop, and it already applies the form's merged field and widget props. The `fields` slot binds those merged props as `allFieldProps` and `allWidgetProps`. Do not pass an `allFieldProps` entry to the `fieldProps` prop, because `fieldProps` wins over the merged entry and would apply the same props a second time.

## Choose Sections and Widths

- **Match the width to the content.** Give three or four columns to a code, a date, or a number. Give six or eight columns to a name or an email address. Leave long text and [inlines]{@term Inline} at the full width.
- **Fill each line.** Fields fill a line from left to right, so choose spans that add up to twelve. A field that does not fit starts the next line and leaves a gap.
- **Follow the task.** When people fill in several fields together, put those fields in one section, in the order in which people fill them in.
- **Separate what people cannot edit.** On an update form, put read-only fields that the server sets in their own section at the end. A create form leaves read-only fields out by default.

## Keep the Layout Readable at Every Width

`FormGrid` applies its spans when the grid itself is at least 768 px wide. Below that width, each field takes a full line. Because the grid measures itself, a form in a narrow dialog or panel keeps one column even in a wide window.

Set a maximum width, as `max-w-5xl` does in the example. Without one, a third-width field can be more than 700 px wide in a 2560 px window.

Resize the window slowly from a phone's width to your widest screen, and watch the whole range. A layout can look right at the few widths of a mockup and still break between them.

## Use Your Own Responsive Classes

To choose your own columns and the widths at which they change, replace `FormGrid` with an element that has your classes. This slot goes inside the view component from [Arrange One Form](#arrange-one-form) and needs the same `FormModelField` import:

```vue
<template #fields="{ formModel }">
    <div class="grid max-w-5xl grid-cols-1 gap-3 sm:grid-cols-2">
        <FormModelField :form-model="formModel" form-model-name="reference" />
        <FormModelField :form-model="formModel" form-model-name="supplier" />
        <FormModelField :form-model="formModel" form-model-name="notes" class="sm:col-span-2" />
    </div>
</template>
```

`sm:` measures the window. In a 700 px container inside a wide window, this grid shows two columns while `FormGrid` shows one. For a form that also renders in a narrow container, use Tailwind's container query classes. The `form-col-*` classes have no effect in this grid, because they follow the width of a `FormGrid`.

Your classes can also go on the layout components. `FormSection`, `FormSectionTitle`, and `FormGrid` add their `class` prop after their theme classes. A class there adds to the theme and does not reliably replace a theme class that sets the same property. To replace one, use a [theme override](./customize-vueda-appearance.md).

## Arrange Every Model's Form

To give many models a layout without a view file for each one, keep the layouts in one map. One component renders a layout from the map, and the project's create and update views use that component.

::: warning
Write each span class in full, as in `"form-col-4"`. Tailwind generates CSS only for class names that appear whole in your source files. It cannot see a name that code builds, such as `` `form-col-${columns}` ``. The field then takes the full width, and nothing reports an error.
:::

1. List the layouts in `src/form/formLayouts.js`, keyed by app and model:

    ```js
    export const formLayouts = {
        "shop.order": [
            {
                title: "Order",
                fields: {
                    reference: "form-col-4",
                    supplier: "form-col-8",
                    notes: "form-col-12",
                },
            },
            {
                title: "Record",
                aside: "set by the server",
                fields: { total: "form-col-6", created_at: "form-col-6" },
            },
        ],
    };
    ```

2. Render a layout in `src/form/SectionedFields.vue`:

    ```vue
    <script setup>
    import FormModelField from "@vueda/form/form-model/FormModelField.vue";
    import FormGrid from "@vueda/form/layout/FormGrid.vue";
    import FormSection from "@vueda/form/layout/FormSection.vue";
    import FormSectionTitle from "@vueda/form/layout/FormSectionTitle.vue";
    import { computed } from "vue";

    const props = defineProps({
        formModel: { type: Object, required: true },
        fieldNames: { type: [Array, Set], required: true },
        sections: { type: Array, required: true },
    });

    const visibleSections = computed(() => {
        const unplaced = new Set(props.fieldNames);
        const sections = props.sections.map((section) => ({
            ...section,
            // `delete` returns false for a field that this form does not show.
            fields: Object.entries(section.fields).filter(([name]) => unplaced.delete(name)),
        }));
        sections.push({ title: "Other", fields: [...unplaced].map((name) => [name, "form-col-12"]) });
        return sections.filter((section) => section.fields.length);
    });
    </script>

    <template>
        <FormSection v-for="section in visibleSections" :key="section.title" class="max-w-5xl">
            <template #title>
                <FormSectionTitle>{{ section.title }}</FormSectionTitle>
            </template>
            <template v-if="section.aside" #aside>{{ section.aside }}</template>
            <FormGrid>
                <FormModelField
                    v-for="[name, span] in section.fields"
                    :key="name"
                    :form-model="formModel"
                    :form-model-name="name"
                    :class="span"
                />
            </FormGrid>
        </FormSection>
    </template>
    ```

3. Use the component in `src/views/vueda/ViewCreate.vue`:

    ```vue
    <script setup>
    import ViewCreate from "@vueda/views/ViewCreate.vue";
    import { computed } from "vue";

    import SectionedFields from "@/form/SectionedFields.vue";
    import { formLayouts } from "@/form/formLayouts.js";

    defineOptions({ inheritAttrs: false });
    const props = defineProps({
        app: { type: String, required: true },
        model: { type: String, required: true },
    });
    const sections = computed(() => formLayouts[`${props.app}.${props.model}`]);
    </script>

    <template>
        <ViewCreate v-bind="{ ...$props, ...$attrs }">
            <template v-if="sections" #fields="{ formModel, fieldNames }">
                <SectionedFields :form-model="formModel" :field-names="fieldNames" :sections="sections" />
            </template>
        </ViewCreate>
    </template>
    ```

4. Create `src/views/vueda/ViewUpdate.vue` in the same way, with `ViewUpdate` in place of `ViewCreate`. {@api vue:component:ViewRead} takes the same slot, so a `ViewRead.vue` can use the layouts too.

The views and the component handle these cases:

- A model without an entry in the map keeps one field per line.
- A field that the map does not name appears in a last section titled "Other". When the view uses its default `displayFields`, a field that the server adds later therefore still appears. When model config lists `displayFields`, add the new field to that list.
- The component skips a field that the form does not show, and it leaves out a section without fields. One layout then serves both the update form and the create form, which leaves out read-only fields by default.

A view file for one model, such as `ViewUpdateShopOrder.vue`, wins over `ViewUpdate.vue`. Delete that file when the model's layout moves into the map.

## Arrange the Rows of an Inline

An inline is one field of the form, so a layout places it whole. To arrange the fields inside each row of a stacked or singular inline, see [Arrange the Fields in Each Row](./render-relations-as-inlines.md#arrange-the-fields-in-each-row). One view file can fill both the `fields` slot and an inline's row slot.

## Verify the Result

1. Open the create and update forms, and check that every field that you expect appears.
2. Resize the window across its whole range. Check that fields share a line only when the grid is at least 768 px wide.
3. If the form also renders in a dialog or beside a sidebar, open it there in a wide window. Check that its fields stay readable.
4. Submit the form with an invalid value, and check that the error appears beside its field.

## Troubleshooting

**Every field takes the full width.** The grid is narrower than 768 px, or the fields are not direct children of a `FormGrid`. Measure the grid element itself.

**One field takes the full width although it has a span class.** The span is not one of the supported numbers, or code builds the class name. Write a supported class in full.

**A field is missing from the form.** A `fields` layout shows only the fields that it places. Add a `FormModelField` for the field.

**`There was an error while rendering the "total" field.`** The layout places a field that the form does not have. Add the field to the view's `displayFields`, or remove it from the layout. A create form leaves out read-only fields by default.

**A form with a `fields` slot throws `renders no FormModelField`.** The layout renders a plain `FieldRenderer`, so the form's per-field slots cannot reach the fields. Render each field with `FormModelField`.
