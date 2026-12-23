<script setup>
import Button from "@vueda/controls/button/Button.vue";
import Input from "@vueda/controls/input/Input.vue";
import "@vueda/theme/vueda-tailwind/widgets/WidgetHtmlLinkPanel.theme.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { computed, onMounted, ref, useId, watch } from "vue";

/**
 * The panel that the Link toolbar item of `WidgetHtml` opens. It adds a link to the selected text, and it edits or
 * removes the link at the cursor. With no text selected, it inserts the address as linked text.
 */
defineOptions({});

const props = defineProps({
    ...THEME_OVERRIDE_PROPS,
    /** The Tiptap editor that the panel changes. */
    editor: { type: Object, required: true },
});
const emit = defineEmits({
    /** Emitted when the panel has finished and should close. */
    close: null,
});

const theme = useTheme("WidgetHtmlLinkPanel", props);
const errorId = useId();
const input = ref(null);
const error = ref("");

const isEditing = computed(() => props.editor.isActive("link"));
const currentHref = computed(() => props.editor.getAttributes("link").href ?? "");
const href = ref(currentHref.value);

// The user can move the cursor to another link while the panel is open.
watch(currentHref, (value) => {
    href.value = value;
});
watch(href, () => {
    error.value = "";
});

onMounted(() => input.value.$el.focus());

/**
 * Complete an address that has no scheme, which a browser would read as a path on the current site. A path, a
 * fragment, and a `$name` template tag stay as typed.
 *
 * @param {string} value
 * @returns {string}
 */
const completeAddress = (value) => {
    if (/^(?:[a-z][a-z0-9+.-]*:|[/#$])/i.test(value)) {
        return value;
    }
    return /^[^\s/@]+@[^\s/@]+$/.test(value) ? `mailto:${value}` : `https://${value}`;
};

const close = () => {
    // Move focus before the panel goes away, so that the field never loses it.
    props.editor.view.focus();
    emit("close");
};

const apply = () => {
    const typed = href.value.trim();
    if (!typed) {
        error.value = "Address is empty. Enter a web or email address.";
        return;
    }
    const address = completeAddress(typed);
    const { editor } = props;
    if (!editor.can().setMark("link", { href: address })) {
        error.value = "Links are not available here. Select other text.";
        return;
    }
    // Link's `isAllowedUri` option decides whether `setLink` accepts the address.
    if (!editor.can().setLink({ href: address })) {
        error.value = "Address is not allowed. Enter a web or email address.";
        return;
    }
    const chain = editor.chain().focus();
    if (editor.state.selection.empty && !isEditing.value) {
        chain
            .insertContent({ type: "text", text: typed, marks: [{ type: "link", attrs: { href: address } }] })
            // Text that the user types next is not part of the link.
            .unsetMark("link")
            .run();
    } else {
        chain.extendMarkRange("link").setLink({ href: address }).run();
    }
    close();
};

const remove = () => {
    props.editor.chain().focus().extendMarkRange("link").unsetLink().run();
    close();
};
</script>
<template>
    <div
        :class="theme('root')"
        data-qa="widget-html-link-panel"
        role="group"
        aria-label="Link"
        @keydown.esc.stop.prevent="close"
    >
        <Input
            ref="input"
            v-model="href"
            :class="theme('input')"
            type="text"
            inputmode="url"
            aria-label="Link address"
            placeholder="https://"
            :aria-invalid="error ? 'true' : undefined"
            :aria-describedby="error ? errorId : undefined"
            data-qa="widget-html-link-panel-input"
            @keydown.enter.stop.prevent="apply"
        />
        <Button type="button" size="sm" emphasis="outline" data-qa="widget-html-link-panel-apply" @click="apply">
            Apply
        </Button>
        <Button
            v-if="isEditing"
            type="button"
            size="sm"
            emphasis="ghost"
            data-qa="widget-html-link-panel-remove"
            @click="remove"
        >
            Remove link
        </Button>
        <p v-if="error" :id="errorId" :class="theme('error')" role="alert" data-qa="widget-html-link-panel-error">
            {{ error }}
        </p>
    </div>
</template>
