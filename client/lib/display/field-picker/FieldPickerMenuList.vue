<script setup>
import ScrollArea from "@vueda/shell/scroll-area/ScrollArea.vue";
import "@vueda/theme/vueda-tailwind/display/FieldPickerMenuList.theme.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { computed, useId } from "vue";

/**
 * The list step shared by the sort and filter add-menus, the card layout's Actions menu, and the list view's column
 * menu: an eyebrow, a scrollable list of pickable rows, and an empty state. Rows that name a `group` render under a
 * heading per group. Rows that carry `checked` render as checkboxes. Picking a row emits `pick` with its value; the
 * host decides what happens next (the sort menu appends the field, the filter menu drills into that field's form, the
 * column menu shows or hides the column). Centralizes the row styling so the menus cannot drift.
 */
defineOptions({});

const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    /**
     * Pickable options: `{ value, label, group?, disabled?, checked? }`. Rows sharing a `group` render together under a
     * heading with that text, in the order each group first appears. Each group is a `role="group"` element named by
     * its heading, so a screen reader announces the group name. A `disabled` row stays focusable, is marked
     * `aria-disabled="true"` so a screen reader announces it as unavailable, and emits no `pick`. A row whose
     * `checked` is `true` or `false` is a `role="checkbox"` element that exposes the value as `aria-checked`, and it
     * starts with a check icon while `checked` is `true`. The host updates `checked` when it handles `pick`.
     */
    items: {
        type: Array,
        default: () => [],
    },
    /** Eyebrow heading above the list. Omitted while empty. */
    eyebrow: {
        type: String,
        default: "",
    },
    /** Message shown when there are no pickable fields left. */
    emptyText: {
        type: String,
        default: "",
    },
    /** Optional trailing icon-registry key per row (e.g. `"chevronRight"` to signal a drill-in). */
    itemIcon: {
        type: String,
        default: null,
    },
    /** `data-qa` base; rows get `${qa}-item`, group headings `${qa}-group`, the empty state `${qa}-empty`. */
    qa: {
        type: String,
        default: "field-picker",
    },
});
const emit = defineEmits([
    /** Emitted with the picked row's value when an available row is clicked. */
    "pick",
]);

// Rows bucketed by `group` in first-seen order. Rows without a group form one unheaded section.
const sections = computed(() => {
    const byGroup = new Map();
    for (const item of props.items) {
        const group = item.group ?? null;
        if (!byGroup.has(group)) {
            byGroup.set(group, []);
        }
        byGroup.get(group).push(item);
    }
    return [...byGroup].map(([group, items]) => ({ group, items }));
});

const headingIdBase = useId();

const isCheckable = (item) => typeof item.checked === "boolean";

const pick = (item) => {
    if (!item.disabled) {
        emit("pick", item.value);
    }
};

const theme = useTheme("FieldPickerMenuList", props);
const icon = useIcons("FieldPickerMenuList", props);
</script>

<template>
    <div v-if="eyebrow" :class="theme('eyebrow')">{{ eyebrow }}</div>
    <ScrollArea type="auto" :theme-override="{ ScrollArea: { viewport: { class: theme('list') } } }">
        <div
            v-for="(section, sectionIndex) in sections"
            :key="section.group ?? ''"
            :role="section.group != null ? 'group' : undefined"
            :aria-labelledby="section.group != null ? `${headingIdBase}-${sectionIndex}` : undefined"
        >
            <div
                v-if="section.group != null"
                :id="`${headingIdBase}-${sectionIndex}`"
                :class="theme('groupHeading')"
                :data-qa="`${qa}-group`"
            >
                {{ section.group }}
            </div>
            <button
                v-for="opt in section.items"
                :key="opt.value"
                type="button"
                :role="isCheckable(opt) ? 'checkbox' : undefined"
                :aria-checked="isCheckable(opt) ? opt.checked : undefined"
                :class="theme('item')"
                :aria-disabled="opt.disabled ? 'true' : undefined"
                :data-qa="`${qa}-item`"
                @click="pick(opt)"
            >
                <span v-if="isCheckable(opt)" :class="theme('itemCheck')">
                    <component
                        :is="icon('check').component"
                        v-if="opt.checked && icon('check')"
                        v-bind="icon('check').props"
                        aria-hidden="true"
                    />
                </span>
                {{ opt.label }}
                <component
                    :is="icon(itemIcon).component"
                    v-if="itemIcon && icon(itemIcon)"
                    v-bind="icon(itemIcon).props"
                    class="ml-auto"
                    aria-hidden="true"
                />
            </button>
        </div>
        <div v-if="!items.length" :class="theme('empty')" :data-qa="`${qa}-empty`">
            {{ emptyText }}
        </div>
    </ScrollArea>
</template>
