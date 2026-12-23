---
title: Customize Field and Widget Rendering
type: how-to
audience: integrator
status: draft
---

# Customize Field and Widget Rendering

This guide shows how to replace the component that VUEDA renders for a form or filter field, change the props that it receives, or write your own. Fields that you leave alone keep their defaults.

[Configuration Precedence](../core-concepts/contract-first-dynamic-ui#configuration-precedence) describes how view props, model config, and the defaults combine, and the cases that do not follow that order.

## Before You Start

- The model has a {@term Canonical Registration} with working CRUD views. Check that its default forms render and submit before you add overrides.
- Each form field renders a {@term Form Field} that wraps a {@term Widget}. Replacing the field component replaces the label, help text, and messages around the input. Replacing the widget replaces only the input.

## Choose Where to Override

| To change                                          | Use                                              |
| -------------------------------------------------- | ------------------------------------------------ |
| One field in every view of a model, or in one view | [Model config](#set-an-override-in-model-config) |
| One field in a view or form you render yourself    | [View or form props](#pass-overrides-as-props)   |
| The markup around one field in one rendered form   | [A slot](#replace-one-field-with-a-slot)         |
| The layout of all fields in one rendered form      | [A `fields` slot](#lay-out-the-fields-yourself)  |
| Every field of one type, in every model            | [A type mapping](#map-a-field-type-to-a-widget)  |
| The rich text editor's extensions and toolbar      | [Editor config](#configure-the-rich-text-editor) |

## Set an Override in Model Config

1. Get the store with {@api js:function:@arrai-innovations/vueda/stores/storeModelConfig#storeModelConfig}.
2. Call [`setConfig`]{@api js:method:@arrai-innovations/vueda/stores/storeModelConfig#storeModelConfig.setConfig} with the model, a generic layer for every view, and optional per-view layers keyed by view name.
3. Key each override by the field name. Use {@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.fieldComponents} and {@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.widgetComponents} to replace components, and {@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.fieldProps} and {@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.widgetProps} to add props.

```js
import StatusWidget from "./StatusWidget.vue";
import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";

const modelConfigStore = storeModelConfig();

modelConfigStore.setConfig(
    { app: "myapp", model: "order" },
    {
        widgetProps: { phone: { mask: "###-###-####" } },
    },
    {
        create: { widgetComponents: { status: () => StatusWidget } },
        update: { widgetComponents: { status: "WidgetSelectDropdown" } },
    },
);
```

A component entry takes one of three values:

- **A function that returns a component**, such as `() => StatusWidget`. The store keeps its values in reactive state, and the function keeps the component out of it. VUEDA calls the function with no arguments, so it can read reactive state but receives no field or view context.
- **The name of a built-in component** in {@api js:property:@arrai-innovations/vueda/utils/formLookups#availableFields} or {@api js:property:@arrai-innovations/vueda/utils/formLookups#availableWidgets}, such as `"WidgetSelectDropdown"` for {@api vue:component:WidgetSelectDropdown}.
- **A component object.**

A name that is not in the registry makes that field render an error in place of its input: `No widget component named "X" for field "f" in app "a" model "m"`. The rest of the form still renders.

Filter forms on the list view read `fieldComponents` and `widgetComponents` from the `list` view's model config, keyed by filter name. A generic-layer entry therefore also replaces the filter input of the same name. Put form-only component overrides in the `create` and `update` layers.

## Pass Overrides as Props

When you render a form yourself, pass the same four maps as props. {@api vue:component:FormModel}, {@api vue:component:ViewCreate}, {@api vue:component:ViewUpdate}, and {@api vue:component:DetailView} accept [`fieldComponents`]{@api vue:component:FormModel:prop:fieldComponents}, [`widgetComponents`]{@api vue:component:FormModel:prop:widgetComponents}, [`fieldProps`]{@api vue:component:FormModel:prop:fieldProps}, and [`widgetProps`]{@api vue:component:FormModel:prop:widgetProps}.

```vue
<template>
    <ViewCreate app="myapp" model="order" :widget-components="{ status: 'WidgetSelectDropdown' }" />
</template>
```

For the same field, a prop wins over model config. A prop entry wins even when it is an unknown name: the field renders the error, although model config has a valid entry for it.

{@api vue:component:ViewRead} takes none of these props. Set the `read` layer in model config for the read view.

Model config {@api js:property:@arrai-innovations/vueda/stores/storeModelConfig#OverridingModelConfig.formProps} can also carry these keys. When it and a view prop set the same key, the view prop wins and replaces the configured map whole. [Configuration Precedence](../core-concepts/contract-first-dynamic-ui#configuration-precedence) describes the full order.

## Target Expanded Fields

An [expanded]{@term Expand} relation renders as an {@term Inline}, and its subfields render inside it. Key overrides for a subfield by its dotted name, `<expand>.<field>`:

```js
modelConfigStore.setConfig(
    { app: "myapp", model: "order" },
    {
        fieldComponents: { line_items: "FieldSetTabularInline" },
        widgetComponents: { "line_items.status": "WidgetSelectDropdown" },
        widgetProps: { "line_items.amount": { step: 0.01 } },
    },
    {
        update: {
            expand: ["line_items"],
            displayFields: ["line_items", "line_items.status", "line_items.amount"],
        },
    },
);
```

The expanded field itself has a field component ({@api vue:component:FieldSetTabularInline} here) and no widget, so a `widgetComponents` entry for `line_items` has no effect. [Render a Relation as an Inline](./render-relations-as-inlines) describes the inline setup. [Build Nested/Inlined Writes](./nested-writable-inlines) describes how the rows save.

## Replace One Field with a Slot

Use a slot when one rendered form needs different markup for one field. Pass the slot to `FormModel`, or to a view, which forwards its slots to the form. Each field renders through {@api vue:component:FieldRenderer}, which offers four slots per field:

- [`field(<name>)`]{@api vue:component:FieldRenderer:slot:field(fieldName)} replaces the field component and everything in it.
- [`field(<name>)default`]{@api vue:component:FieldRenderer:slot:field(fieldName)default} replaces the content inside the field component, which holds the widget.
- [`widget(<name>)`]{@api vue:component:FieldRenderer:slot:widget(fieldName)} replaces the widget.
- [`widget(<name>)default`]{@api vue:component:FieldRenderer:slot:widget(fieldName)default} fills the widget's default slot.

Filter forms use the same names with a `filter-` prefix, such as `filter-widget(status)`. {@api vue:component:ViewList} forwards them to its filter forms.

To change only the label, help text, or messages of a {@api vue:component:FormField}, fill its [`field(<name>)label`]{@api vue:component:FormField:slot:field(fieldName)label}, [`field(<name>)help`]{@api vue:component:FormField:slot:field(fieldName)help}, [`field(<name>)errors`]{@api vue:component:FormField:slot:field(fieldName)errors}, or [`field(<name>)warnings`]{@api vue:component:FormField:slot:field(fieldName)warnings} slot.

This slot wraps the default widget in extra markup:

```vue
<template #widget(line_items.status)="slotProps">
    <div class="status-cell">
        <component :is="slotProps.widgetComponent" v-bind="slotProps.widgetProps">
            <template v-for="[slotName, slotRenderer] of slotProps.slots" #[slotName]="innerProps" :key="slotName">
                <component :is="slotRenderer" v-bind="innerProps" />
            </template>
        </component>
    </div>
</template>
```

`slotProps.slots` holds the other slots that you passed to the form, as `[name, renderer]` pairs. Pass them through, as above, when you render the default component yourself. Without the passthrough, your label, help, message, and named widget slots do not reach the component.

A slot name must match exactly, including the dotted name and the `filter-` prefix. `FormModel` checks the first segment of each `field(<path>)` and `widget(<path>)` slot against its fields. A slot whose path starts with no field of the form throws in development and logs a console warning in production. The form ignores any other misspelling, such as a misspelled `label` suffix or a wrong subfield inside a fieldset. The field then renders its default.

## Lay Out the Fields Yourself

`FormModel`'s [`fields`]{@api vue:component:FormModel:slot:fields} slot replaces the loop that renders each field. Render each field in it with {@api vue:component:FormModelField}, which receives the per-field slots that you pass to `FormModel` or to a view. [Arrange the Fields of a Form](./arrange-form-fields.md) shows how to group fields into sections and set their widths.

## Write a Custom Widget

A widget spreads {@api js:property:@arrai-innovations/vueda/use/useWidget#WIDGET_PROPS}, declares {@api js:property:@arrai-innovations/vueda/use/useWidget#WIDGET_EMITS}, and calls {@api js:function:@arrai-innovations/vueda/use/useWidget#useWidget}. `useWidget` returns a {@api js:interface:@arrai-innovations/vueda/use/useWidget#WidgetContext} that connects the widget to the field around it: the value, touched and focus state, and validation flags.

```vue
<script setup>
import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { inject } from "vue";

defineOptions({ inheritAttrs: false });
const props = defineProps({
    ...WIDGET_PROPS,
    placeholder: { type: String, default: "" },
});
const emit = defineEmits([...WIDGET_EMITS]);
const fieldContext = inject(FieldContextSymbol, null);
const widget = useWidget(props, emit);
</script>

<template>
    <input
        :id="fieldContext?.state.fieldId"
        v-model="widget.state.adaptedValue"
        :name="widget.state.combinedName"
        :placeholder="placeholder"
        :disabled="widget.state.disabled"
        :aria-invalid="widget.state.validationState.invalid || undefined"
        :aria-required="widget.state.required || undefined"
        v-bind="$attrs"
        @blur="widget.blur"
        @focus="widget.focus"
    />
</template>
```

- Bind the value through `widget.state.adaptedValue` or `widget.state.combinedValue`. Writing to either updates the form value.
- Call `widget.blur` and `widget.focus` from the control. Blur marks the field touched.
- Use {@api js:property:@arrai-innovations/vueda/utils/symbols#FieldContextSymbol} for the field's `fieldId`, so the field's label points at your control.
- A `<label for>` works only with a form control, such as an input. When your control is a contenteditable element, set `aria-labelledby` to the field context's [`labelId`]{@api js:property:@arrai-innovations/vueda/use/useField#FieldContextRawState.labelId}. When `labelId` is `null`, the field shows no label, so set `aria-label` to the field's `label` instead. `FormField` focuses a contenteditable control when the user clicks its label.

Assign the widget through model config, props, or a type mapping. Your own props, such as `placeholder` here, come from `widgetProps`.

## Write a Custom Field

A field component spreads {@api js:property:@arrai-innovations/vueda/use/useField#FIELD_PROPS}, declares {@api js:property:@arrai-innovations/vueda/use/useField#FIELD_EMITS}, and calls {@api js:function:@arrai-innovations/vueda/use/useField#useField}. `useField` registers the field with the form and returns the {@api js:interface:@arrai-innovations/vueda/use/useField#FieldContext} that the widget reads. `FieldRenderer` puts the widget in the field's default slot.

```vue
<script setup>
import { FIELD_EMITS, FIELD_PROPS, useField } from "@vueda/use/useField.js";

defineOptions({ inheritAttrs: false });
const props = defineProps({
    ...FIELD_PROPS,
    hidden: { type: Boolean, default: false },
});
const emit = defineEmits([...FIELD_EMITS]);
const field = useField(props, emit, {
    showsErrors: () => !props.hidden,
    hasLabel: () => !props.hidden,
});
</script>

<template>
    <slot v-if="hidden" />
    <div v-else class="my-field">
        <label :id="field.state.labelId" :for="field.state.fieldId">{{ field.state.label }}</label>
        <slot />
        <p v-for="(message, code) in field.state.errors" :key="code">{{ message }}</p>
    </div>
</template>
```

`FieldRenderer` passes `hidden` as `true` for fields inside an inline, which render their widget alone. Declare `hidden`, and any other `FormField` prop that your field needs, such as `validation` or `orientation`. An undeclared prop falls through as an HTML attribute. The `showsErrors` option tells the form whether this field shows its own errors; a hidden field leaves them to the form-level summary. The `hasLabel` option tells the field context that the component renders a label with the id in `labelId`. A widget whose control cannot take `<label for>` uses that id to name its control.

## Map a Field Type to a Widget

The default widget for a field comes from type mapping tables keyed by the field's [`typeSerializer`]{@api js:property:@arrai-innovations/vueda/stores/storeModelInfo#FieldInfo.typeSerializer}, then its [`typeModel`]{@api js:property:@arrai-innovations/vueda/stores/storeModelInfo#FieldInfo.typeModel}. [Field and Widget Resolution](../core-concepts/contract-first-dynamic-ui#field-and-widget-resolution) describes the lookup.

An editable field whose type has no mapping has no widget. That field renders an error in place of its input, `No widget component found for field "f" in app "a" model "m"`, and the rest of the form still renders. Some types map to {@api vue:component:WidgetUnmapped}, which renders a notice in place of an input. By default these are IP address fields.

To give a type a widget in every model, call {@api js:function:@arrai-innovations/vueda/utils/fieldMappings#mergeDefaultFieldMappings} in your client entry, before the app mounts:

```js
import { mergeDefaultFieldMappings } from "@vueda/utils/fieldMappings.js";
import WidgetTextInput from "@vueda/widgets/WidgetTextInput.vue";

mergeDefaultFieldMappings({
    IPAddressField: {
        IPAddressField: { widget: WidgetTextInput, default: true },
        GenericIPAddressField: { widget: WidgetTextInput },
    },
});
```

The outer key is the `typeSerializer`, and the inner key is the `typeModel`. An entry keyed by a subclass's own serializer type wins over the entry of the stock type that it inherits from. The entry marked [`default`]{@api js:property:@arrai-innovations/vueda/utils/fieldMappings#FieldMappingEntry.default} applies when `typeModel` is empty. An entry can also set [`readOnlyWidget`]{@api js:property:@arrai-innovations/vueda/utils/fieldMappings#FieldMappingEntry.readOnlyWidget} for read-only rendering, and [`widgetProps`]{@api js:property:@arrai-innovations/vueda/utils/fieldMappings#FieldMappingEntry.widgetProps} or [`fieldProps`]{@api js:property:@arrai-innovations/vueda/utils/fieldMappings#FieldMappingEntry.fieldProps}.

## Configure the Rich Text Editor

{@api vue:component:WidgetHtml} edits rich text with [Tiptap](https://tiptap.dev/docs). Its config holds the Tiptap extensions, the toolbar items, and the tags and attributes that {@api vue:component:WidgetPreviewableTemplate} keeps in its preview. {@api js:interface:@arrai-innovations/vueda/widgets/widgetHtmlConfig#WidgetHtmlConfig} lists the four arrays.

Tiptap drops markup that no loaded extension recognizes. When a user edits a field that holds such markup, the save removes it. Add the extension before you move existing content into the field.

You state a change as a function. It receives the config so far and returns the full config, so spread the config that it receives and replace the arrays that you change.

### Change Every Editor

This example adds text alignment, a third heading level, and the built-in Link item:

1. Install the extension at the same version as the `@tiptap/core` package that VUEDA installs. Tiptap extensions require a matching core version.
2. Call {@api js:function:@arrai-innovations/vueda/widgets/widgetHtmlConfig#overrideWidgetHtmlConfig} in your client entry, before the app mounts.

```js
import TextAlign from "@tiptap/extension-text-align";
import { linkToolbarItem, overrideWidgetHtmlConfig } from "@vueda/widgets/widgetHtmlConfig.js";

const alignItem = (alignment, label) => ({
    key: `align-${alignment}`,
    title: `Align ${alignment}`,
    label: () => label,
    isActive: (editor) => editor.isActive({ textAlign: alignment }),
    command: (editor) => editor.chain().focus().setTextAlign(alignment).run(),
});

overrideWidgetHtmlConfig((config) => ({
    ...config,
    extensions: [
        ...config.extensions.map((extension) =>
            extension.name === "starterKit" ? extension.configure({ heading: { levels: [1, 2, 3] } }) : extension,
        ),
        TextAlign.configure({ types: ["heading", "paragraph"] }),
    ],
    toolbar: [
        ...config.toolbar,
        "separator",
        alignItem("left", "Left"),
        alignItem("center", "Center"),
        "separator",
        linkToolbarItem,
    ],
    allowedAttributes: [...config.allowedAttributes, "style"],
}));
```

- Call `configure` on the StarterKit entry that the function receives, as the example does. A new `StarterKit.configure(...)` loses VUEDA's own settings, such as the one that keeps a clicked link from opening.
- Add each tag and attribute that a new extension writes to `allowedTags` and `allowedAttributes`, or the preview drops them. TextAlign writes a `style` attribute, so the example allows it.
- StarterKit already loads the Link and Underline extensions. Do not add them again.
- {@api js:property:@arrai-innovations/vueda/widgets/widgetHtmlConfig#linkToolbarItem} adds, edits, and removes links. It accepts a `$name` template tag as an address, and it adds `https://` to an address such as `example.com`. The Link extension's `isAllowedUri` option decides which addresses the item accepts.
- {@api js:interface:@arrai-innovations/vueda/widgets/widgetHtmlConfig#WidgetHtmlToolbarItem} describes the properties of a toolbar item.

### Change One Field

Pass a function as the [`editorConfig`]{@api vue:component:WidgetHtml:prop:editorConfig} prop through `widgetProps`. This example removes one button from one field:

```js
modelConfigStore.setConfig(
    { app: "faq", model: "entry" },
    {
        widgetComponents: { answer: "WidgetHtml" },
        widgetProps: {
            answer: {
                editorConfig: (config) => ({
                    ...config,
                    toolbar: config.toolbar.filter((item) => item.key !== "heading1"),
                }),
            },
        },
    },
);
```

`WidgetPreviewableTemplate` takes the same [`editorConfig`]{@api vue:component:WidgetPreviewableTemplate:prop:editorConfig} prop. It applies the function to its rich text editor and to its preview.

Return Tiptap extensions from the function. Do not store an extension in `widgetProps` itself, because the model config store copies its values and keeps them in reactive state.

### Order of the Layers

VUEDA applies the layers in this order:

1. The defaults.
2. The functions that you passed to `overrideWidgetHtmlConfig`, in the order of the calls.
3. The field's `editorConfig`. A function from view props replaces the one from model config.

The widget resolves the config once, when it mounts. A function that you register later applies only to editors that mount after it. In a test, call {@api js:function:@arrai-innovations/vueda/widgets/widgetHtmlConfig#clearWidgetHtmlConfigOverrides} to remove the registered functions.

## Check the Result

- The field renders as intended in the create, update, and read views.
- A submit sends the field's value.
- Server errors for the field appear beside it.
- Leaving the field marks it touched.
- In an inline, every row's copy of the field renders and saves.
- The list view's filter of the same name renders the input that you intend.

## Troubleshooting

**The override has no effect.** Check that the key matches the field name exactly, with the dotted name for an expanded subfield. A field that renders read-only ignores `widgetComponents`, and a {@term Computed Field} ignores `fieldComponents`; [Exceptions](../core-concepts/contract-first-dynamic-ui#exceptions) describes both and what works instead. A view prop for the same field wins over model config.

**The field shows `No widget component named "X"` or `No field component named "X"`.** The name is not in `availableWidgets` or `availableFields`. Check the spelling, or pass the component through a function.

**The field shows `No widget component found`.** The field's type has no mapping. Add one with `mergeDefaultFieldMappings`, or set a `widgetComponents` entry for the field.

**`WidgetUnmapped` renders for a field.** The field's type maps to it. Map the type to a widget, as in [Map a Field Type to a Widget](#map-a-field-type-to-a-widget).

**A slot override loses your label, help, or message slots.** The slot renders the default component without passing `slotProps.slots` through. Add the passthrough shown in [Replace One Field with a Slot](#replace-one-field-with-a-slot).

**A form with a `fields` slot throws `renders no FormModelField`.** The layout renders a plain `FieldRenderer`, so the form's per-field slots cannot reach the fields. Render each field with `FormModelField`, as in [Arrange One Form](./arrange-form-fields.md#arrange-one-form).

**A form throws `is not a field of the form`.** A `field(<path>)` or `widget(<path>)` slot names a field that the form does not render. Check the slot name against the form's `fields`.

**The override works in the update view but not the read view.** The read view renders every field read-only, and a read-only field uses the read-only widget. Replace the field component, fill the `widget(<name>)` slot, or give the type a `readOnlyWidget`.
