<script setup>
import FieldPickerMenuList from "@vueda/display/field-picker/FieldPickerMenuList.vue";
import ResponsiveMenu from "@vueda/display/responsive-menu/ResponsiveMenu.vue";
import "@vueda/theme/vueda-tailwind/display/BulkActionsMenu.theme.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { computed, ref, useTemplateRef, watch } from "vue";

/**
 * Toolbar menu of the actions that apply to selected rows. The trigger opens a
 * menu, presented by {@api vue:component:ResponsiveMenu} (a popover on desktop,
 * a full-screen dialog on mobile), that lists the bulk actions under one heading
 * and the workflow transitions under another. Each piece of text in the menu
 * comes from a prop that has an English default.
 *
 * The menu lists the actions before any row is selected. While no rows are
 * selected, a line at the top asks the reader to select some, and every item
 * is unavailable: it stays focusable and is announced as unavailable. Once rows
 * are selected, the trigger shows their number in place of its caret, the line
 * gives the same number, and choosing an item closes the menu and emits `pick`
 * with the action's name. The host decides what the action does.
 *
 * The items stay as they were when the menu opened until it closes, so the
 * list does not shift while the reader is choosing.
 */
defineOptions({});

const props = defineProps({
    ...THEME_OVERRIDE_PROPS,
    /**
     * Bulk actions, as `{ value, label }`, listed under the
     * {@api vue:component:BulkActionsMenu:prop:bulkActionsHeading} heading.
     */
    bulkActions: {
        type: Array,
        default: () => [],
    },
    /**
     * Workflow transitions, as `{ value, label }`, listed under the
     * {@api vue:component:BulkActionsMenu:prop:workflowHeading} heading.
     */
    transitions: {
        type: Array,
        default: () => [],
    },
    /** Number of selected rows. The items are available while it is above zero. */
    selectedCount: {
        type: Number,
        default: 0,
    },
    /** Trigger label text. */
    label: {
        type: String,
        default: "Actions",
    },
    /** Heading above the bulk actions. */
    bulkActionsHeading: {
        type: String,
        default: "Bulk actions",
    },
    /** Heading above the workflow transitions. */
    workflowHeading: {
        type: String,
        default: "Workflow",
    },
    /** Line at the top of the menu while no rows are selected. */
    emptySelectionText: {
        type: String,
        default: "Select rows to use these actions.",
    },
    /**
     * Word that follows the selected-row count. On the trigger it is visible only to screen readers, so the trigger's
     * accessible name reads "Actions 3 selected". At the top of the open menu it follows the count on screen.
     */
    countLabel: {
        type: String,
        default: "selected",
    },
});
const emit = defineEmits([
    /** Emitted with the chosen action's `value` when the reader chooses an available item. */
    "pick",
]);

const theme = useTheme("BulkActionsMenu", props);

const open = ref(false);
const items = computed(() => {
    const disabled = props.selectedCount === 0;
    const item = (action, group) => ({ value: action.value, label: action.label, group, disabled });
    return [
        ...props.bulkActions.map((action) => item(action, props.bulkActionsHeading)),
        ...props.transitions.map((action) => item(action, props.workflowHeading)),
    ];
});
const heldItems = ref(null);
watch(open, (isOpen) => {
    heldItems.value = isOpen ? items.value : null;
});

const status = computed(() =>
    props.selectedCount === 0 ? props.emptySelectionText : `${props.selectedCount} ${props.countLabel}`,
);

const pick = (value) => {
    open.value = false;
    emit("pick", value);
};

const menu = useTemplateRef("menu");
const body = useTemplateRef("body");
defineExpose({
    /** Moves focus to the trigger button. */
    focus: () => menu.value?.triggerElement()?.focus(),
    /** Whether focus is on the trigger button or inside the open menu. */
    hasFocus: () => {
        const focused = document.activeElement;
        return Boolean(focused) && (focused === menu.value?.triggerElement() || Boolean(body.value?.contains(focused)));
    },
});
</script>

<template>
    <ResponsiveMenu
        ref="menu"
        v-model:open="open"
        :label="label"
        align="start"
        trigger-qa="bulk-actions-menu-trigger"
        content-qa="bulk-actions-menu-content"
    >
        <template v-if="selectedCount > 0" #indicator>
            <span :class="theme('count')" data-qa="bulk-actions-menu-count">
                {{ selectedCount }}<span :class="theme('countLabel')">{{ ` ${countLabel}` }}</span>
            </span>
        </template>
        <div ref="body">
            <p :class="theme('status')" data-qa="bulk-actions-menu-status">{{ status }}</p>
            <FieldPickerMenuList :items="heldItems ?? items" qa="bulk-actions-menu" @pick="pick" />
        </div>
    </ResponsiveMenu>
</template>
