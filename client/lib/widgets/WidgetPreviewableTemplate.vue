<script setup>
import "@vueda/theme/vueda-tailwind/widgets/WidgetPreviewableTemplate.theme.js";
import { THEME_OVERRIDE_PROPS } from "@vueda/use/useTheme.js";
import { WIDGET_EMITS, useWidget } from "@vueda/use/useWidget.js";
import { useWidgetTheme } from "@vueda/use/useWidgetTheme.js";
import { sanitizeHtml } from "@vueda/utils/html.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import WidgetHtml from "@vueda/widgets/WidgetHtml.vue";
import WidgetTextInput from "@vueda/widgets/WidgetTextInput.vue";
import WidgetTextTextarea from "@vueda/widgets/WidgetTextTextarea.vue";
import { resolveWidgetHtmlConfig } from "@vueda/widgets/widgetHtmlConfig.js";
import get from "lodash-es/get.js";
import isObject from "lodash-es/isObject.js";
import isPlainObject from "lodash-es/isPlainObject.js";
import omit from "lodash-es/omit.js";
import { computed, inject } from "vue";

/**
 * A widget that combines an editable input (HTML editor, plain input, or textarea) with a live
 * preview pane that substitutes `$variable` placeholders using dependency data. The preview shows each
 * tag's sample value, and it shows no text for a tag that has no sample value. It keeps the HTML tags and
 * attributes that the `WidgetHtml` config allows.
 */
defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    ...THEME_OVERRIDE_PROPS,
    /** The editor variant to render: `"editor"` (rich HTML), `"input"` (single-line), or `"textarea"`. */
    type: {
        type: String,
        default: "editor",
    },
    /** The current value of the template text. */
    modelValue: {
        type: [String, Number, Array],
        default: undefined,
    },
    /** Additional widget dependency keys whose values are made available for placeholder substitution. */
    displayDependencies: {
        type: Array,
        default: () => [],
    },
    /**
     * The dependency key whose value supplies the tag substitution data for the preview. That value is an object
     * keyed by tag name, such as `name` for the tag `$name`. Each entry is an object with a `description` and a
     * `value`, or a plain value such as `"Ana"`. The preview inserts the entry's `value`, or the plain value itself.
     */
    tagsKey: {
        type: String,
        default: "preview_tag_data",
    },
    /**
     * Changes the rich text editor and the tags and attributes that the preview keeps. The function receives the
     * site-wide `WidgetHtml` config and returns the full config. The widget calls it when it mounts.
     * @type {import('@vueda/widgets/widgetHtmlConfig.js').WidgetHtmlConfigFunction}
     */
    editorConfig: {
        type: Function,
        default: undefined,
    },
});
const { allowedTags, allowedAttributes } = resolveWidgetHtmlConfig(props.editorConfig);
const computeddisplayDependencies = computed(() => {
    const deps = props.displayDependencies;
    return deps.includes(props.tagsKey) ? deps : [...deps, props.tagsKey];
});
const emit = defineEmits([...WIDGET_EMITS]);
/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldContext = inject(FieldContextSymbol, null);
const widgetContext = useWidget(props, emit);
const tagsData = computed(() => {
    return widgetContext.state.dependencyValues[props.tagsKey];
});
/**
 * @param {*} value - A tag's sample value.
 * @returns {string} The text that the preview inserts. An object has no text form, so it gives empty text.
 */
const sampleText = (value) => {
    if (Array.isArray(value)) {
        return value.map(sampleText).join(",");
    }
    return value == null || isObject(value) ? "" : String(value);
};
const renderedContent = computed(() => {
    const value = widgetContext.state.combinedValue;
    // A field with no value previews as empty text. A number or array value previews as its string form.
    let text = value == null ? "" : String(value);
    if (tagsData.value) {
        text = text.replace(/\$(\w+)/g, (match, varName) => {
            const entry = get(tagsData.value, varName);
            return sampleText(isPlainObject(entry) ? entry.value : entry);
        });
    }
    return sanitizeHtml(text, { tags: allowedTags, attributes: allowedAttributes });
});
const inputComponent = computed(
    () =>
        ({
            editor: WidgetHtml,
            input: WidgetTextInput,
            textarea: WidgetTextTextarea,
        })[props.type] || WidgetHtml,
);
// The plain inputs would render the function as an unknown attribute.
const editorProps = computed(() =>
    inputComponent.value === WidgetHtml ? { editorConfig: props.editorConfig } : undefined,
);

const theme = useWidgetTheme("WidgetPreviewableTemplate", props);
</script>
<template>
    <div :class="theme('root')" data-qa="widget-previewable-template-root">
        <div :class="theme('inner')" data-qa="widget-previewable-template-inner">
            <div :class="theme('editorWrapper')" data-qa="widget-previewable-template-editor">
                <component
                    :is="inputComponent"
                    :display-dependencies="computeddisplayDependencies"
                    :model-value="modelValue"
                    v-bind="{ ...omit($attrs, 'value'), ...editorProps }"
                    @update:model-value="emit('update:modelValue', $event)"
                />
                <!-- Additional content rendered below the editor, receiving the current dependency values as `displayDependencies`. -->
                <slot name="extra-legend" :display-dependencies="widgetContext.state.dependencyValues" />
            </div>
            <div :class="theme('previewWrapper')">
                <span :class="theme('label')">Preview: </span>
                <!-- eslint-disable vue/no-v-html -->
                <div
                    :class="theme('preview')"
                    :aria-labelledby="fieldContext?.state.fieldId"
                    data-qa="widget-previewable-template-preview"
                    v-html="renderedContent"
                />
                <!-- eslint-enable vue/no-v-html -->
            </div>
        </div>
    </div>
</template>
