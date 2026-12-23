<script setup>
import { EditorContent, useEditor } from "@tiptap/vue-3";
import "@vueda/theme/vueda-tailwind/widgets/WidgetHtml.theme.js";
import { THEME_OVERRIDE_PROPS } from "@vueda/use/useTheme.js";
import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
import { useWidgetTheme } from "@vueda/use/useWidgetTheme.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { resolveWidgetHtmlConfig } from "@vueda/widgets/widgetHtmlConfig.js";
import { computed, inject, ref, watch } from "vue";

/**
 * A rich-text editor widget backed by Tiptap. Stores and emits HTML string
 * content, and accepts an optional `editorHeight` prop to control the editor's visible area.
 * `overrideWidgetHtmlConfig` changes the extensions and the toolbar of every instance, and the
 * `editorConfig` prop changes them for one instance.
 */
defineOptions({
    inheritAttrs: false,
});

const props = defineProps({
    ...WIDGET_PROPS,
    ...THEME_OVERRIDE_PROPS,
    /** CSS height value applied to the editor's content area (e.g. `"320px"`). */
    editorHeight: {
        type: String,
        default: "auto",
    },
    /**
     * Changes the Tiptap extensions, the toolbar, and the preview allowlist for this editor. The function receives
     * the site-wide config and returns the full config. The widget calls it once, when it creates the editor.
     * @type {import('@vueda/widgets/widgetHtmlConfig.js').WidgetHtmlConfigFunction}
     */
    editorConfig: {
        type: Function,
        default: undefined,
    },
});
const emit = defineEmits([...WIDGET_EMITS]);
const widgetContext = useWidget(props, emit);
/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldContext = inject(FieldContextSymbol, null);
const theme = useWidgetTheme("WidgetHtml", props, widgetContext.state);
// Stays a plain object, so that no Tiptap extension enters reactive state.
const config = resolveWidgetHtmlConfig(props.editorConfig);

/**
 * An empty Tiptap document still holds one blank paragraph, so report it as `""` rather than `<p></p>`.
 *
 * @param {import('@tiptap/vue-3').Editor} ed
 * @returns {string}
 */
const editorValue = (ed) => (ed.isEmpty ? "" : ed.getHTML());

/**
 * Attributes for ProseMirror's contenteditable element, which is the control that the field label names. The
 * `EditorContent` wrapper is not focusable, so the field id and ARIA state go on the editable element instead.
 */
const editorAttributes = computed(() => {
    /** @type {Record<string, string>} */
    const attributes = { role: "textbox", "aria-multiline": "true" };
    if (fieldContext?.state.fieldId) {
        attributes.id = fieldContext.state.fieldId;
    }
    if (fieldContext?.state.labelId) {
        attributes["aria-labelledby"] = fieldContext.state.labelId;
    } else if (fieldContext?.state.label) {
        attributes["aria-label"] = fieldContext.state.label;
    }
    if (widgetContext.state.required) {
        attributes["aria-required"] = "true";
    }
    if (widgetContext.state.validationState.invalid) {
        attributes["aria-invalid"] = "true";
    }
    return attributes;
});

const editor = useEditor({
    extensions: config.extensions,
    editorProps: { attributes: editorAttributes.value },
    content: widgetContext.state.combinedValue || "",
    editable: !widgetContext.state.disabled,
    onUpdate: ({ editor: ed }) => {
        widgetContext.state.combinedValue = editorValue(ed);
    },
});

// `useEditor` creates the editor in `onMounted` from the setup-time content. Watching `editor` too loads a value
// that changed between setup and mount.
watch([() => widgetContext.state.combinedValue, editor], ([value, ed]) => {
    if (ed && editorValue(ed) !== (value || "")) {
        ed.commands.setContent(value || "", { emitUpdate: false });
    }
});

// ProseMirror reads the attributes only when the editor updates, so pass it each change. Watching `editor` too applies
// a change made between setup and mount.
watch([editorAttributes, editor], ([attributes, ed]) => {
    ed?.setOptions({ editorProps: { ...ed.options.editorProps, attributes } });
});

/** The key of the toolbar item whose panel is open. */
const openPanelKey = ref(null);

watch(
    () => widgetContext.state.disabled,
    (disabled) => {
        editor.value?.setEditable(!disabled, false);
        if (disabled) {
            openPanelKey.value = null;
        }
    },
);

const openPanel = computed(() => config.toolbar.find((item) => item.key && item.key === openPanelKey.value)?.panel);

/**
 * @param {import('@vueda/widgets/widgetHtmlConfig.js').WidgetHtmlToolbarItem} item
 * @returns {void}
 */
const onToolbarClick = (item) => {
    if (item.panel) {
        openPanelKey.value = openPanelKey.value === item.key ? null : item.key;
    } else {
        item.command(editor.value);
    }
};

/**
 * The editor and its toolbar form one control, so the field stays focused while focus moves between them. Moving focus
 * out of the widget blurs the field, which also marks it touched.
 *
 * @param {FocusEvent} event
 * @returns {void}
 */
const onFocusOut = (event) => {
    if (!(event.relatedTarget instanceof Node && event.currentTarget.contains(event.relatedTarget))) {
        widgetContext.blur();
    }
};
</script>
<template>
    <div :class="theme('root')" @focusin="widgetContext.focus()" @focusout="onFocusOut">
        <div
            :class="theme('inner')"
            :data-invalid="widgetContext.state.validationState.invalid || undefined"
            :data-disabled="widgetContext.state.disabled || undefined"
            data-qa="widget-html-inner"
        >
            <div
                v-if="editor"
                :class="theme('toolbar')"
                data-qa="widget-html-toolbar"
                role="toolbar"
                aria-label="Text formatting"
            >
                <template
                    v-for="(item, index) in config.toolbar"
                    :key="item === 'separator' ? `separator-${index}` : item.key"
                >
                    <span
                        v-if="item === 'separator'"
                        :class="theme('toolbarSeparator')"
                        role="separator"
                        aria-orientation="vertical"
                    />
                    <button
                        v-else
                        type="button"
                        :disabled="widgetContext.state.disabled"
                        :class="[theme('toolbarButton'), item.isActive?.(editor) && theme('toolbarButtonActive')]"
                        :aria-pressed="item.isActive?.(editor)"
                        :aria-expanded="item.panel ? item.key === openPanelKey : undefined"
                        :title="item.title"
                        @click="onToolbarClick(item)"
                    >
                        <component :is="item.label" />
                    </button>
                </template>
            </div>
            <component :is="openPanel" v-if="editor && openPanel" :editor="editor" @close="openPanelKey = null" />
            <EditorContent
                :editor="editor"
                :style="{ height: editorHeight }"
                data-qa="widget-html-editor"
                v-bind="$attrs"
            />
        </div>
    </div>
</template>
