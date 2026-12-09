<script setup>
import StarterKit from "@tiptap/starter-kit";
import { EditorContent, useEditor } from "@tiptap/vue-3";
import "@vueda/theme/vueda-tailwind/widgets/WidgetHtml.theme.js";
import { THEME_OVERRIDE_PROPS } from "@vueda/use/useTheme.js";
import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
import { useWidgetTheme } from "@vueda/use/useWidgetTheme.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { computed, inject, watch } from "vue";

/**
 * A rich-text editor widget backed by Tiptap. Stores and emits HTML string
 * content, and accepts an optional `editorHeight` prop to control the editor's visible area.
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
});
const emit = defineEmits([...WIDGET_EMITS]);
const widgetContext = useWidget(props, emit);
/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldContext = inject(FieldContextSymbol, null);
const theme = useWidgetTheme("WidgetHtml", props, widgetContext.state);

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
    extensions: [StarterKit],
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

watch(
    () => widgetContext.state.disabled,
    (disabled) => {
        editor.value?.setEditable(!disabled, false);
    },
);

/**
 * @param {string} name
 * @param {object} [attrs]
 * @returns {boolean}
 */
const isActive = (name, attrs) => editor.value?.isActive(name, attrs) ?? false;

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
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('bold') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('bold')"
                    title="Bold"
                    @click="editor.chain().focus().toggleBold().run()"
                >
                    <strong>B</strong>
                </button>
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('italic') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('italic')"
                    title="Italic"
                    @click="editor.chain().focus().toggleItalic().run()"
                >
                    <em>I</em>
                </button>
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('underline') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('underline')"
                    title="Underline"
                    @click="editor.chain().focus().toggleUnderline().run()"
                >
                    <u>U</u>
                </button>
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('strike') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('strike')"
                    title="Strikethrough"
                    @click="editor.chain().focus().toggleStrike().run()"
                >
                    <s>S</s>
                </button>
                <span :class="theme('toolbarSeparator')" role="separator" aria-orientation="vertical" />
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('heading', { level: 1 }) && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('heading', { level: 1 })"
                    title="Heading 1"
                    @click="editor.chain().focus().toggleHeading({ level: 1 }).run()"
                >
                    H1
                </button>
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('heading', { level: 2 }) && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('heading', { level: 2 })"
                    title="Heading 2"
                    @click="editor.chain().focus().toggleHeading({ level: 2 }).run()"
                >
                    H2
                </button>
                <span :class="theme('toolbarSeparator')" role="separator" aria-orientation="vertical" />
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('bulletList') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('bulletList')"
                    title="Bullet list"
                    @click="editor.chain().focus().toggleBulletList().run()"
                >
                    &bull;
                </button>
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('orderedList') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('orderedList')"
                    title="Ordered list"
                    @click="editor.chain().focus().toggleOrderedList().run()"
                >
                    1.
                </button>
                <span :class="theme('toolbarSeparator')" role="separator" aria-orientation="vertical" />
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('blockquote') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('blockquote')"
                    title="Blockquote"
                    @click="editor.chain().focus().toggleBlockquote().run()"
                >
                    &ldquo;
                </button>
                <button
                    type="button"
                    :disabled="widgetContext.state.disabled"
                    :class="[theme('toolbarButton'), isActive('codeBlock') && theme('toolbarButtonActive')]"
                    :aria-pressed="isActive('codeBlock')"
                    title="Code block"
                    @click="editor.chain().focus().toggleCodeBlock().run()"
                >
                    &lt;/&gt;
                </button>
            </div>
            <EditorContent
                :editor="editor"
                :style="{ height: editorHeight }"
                data-qa="widget-html-editor"
                v-bind="$attrs"
            />
        </div>
    </div>
</template>
