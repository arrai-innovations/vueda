<script setup>
import Button from "@vueda/controls/button/Button.vue";
import Dialog from "@vueda/shell/dialog/Dialog.vue";
import DialogContent from "@vueda/shell/dialog/DialogContent.vue";
import DialogHeader from "@vueda/shell/dialog/DialogHeader.vue";
import DialogTitle from "@vueda/shell/dialog/DialogTitle.vue";
import DialogTrigger from "@vueda/shell/dialog/DialogTrigger.vue";
import Popover from "@vueda/shell/popover/Popover.vue";
import PopoverContent from "@vueda/shell/popover/PopoverContent.vue";
import PopoverTrigger from "@vueda/shell/popover/PopoverTrigger.vue";
import { keepOpenOverNestedPopper } from "@vueda/shell/popover/keepOpenOverNestedPopper.js";
import "@vueda/theme/vueda-tailwind/display/ResponsiveMenu.theme.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { breakpointsVueda } from "@vueda/utils/breakpoints.js";
import { useBreakpoints } from "@vueuse/core";
import { useTemplateRef } from "vue";

/**
 * Responsive menu shell for a toolbar control: a teleported trigger button
 * (leading icon, label, and a caret that the `indicator` slot can replace)
 * that opens its slotted content as a popover on desktop and a full-screen
 * dialog on mobile. Shared by the sort add-menu
 * ({@api vue:component:SortControl}), the filter add-menu
 * ({@api vue:component:FilterMenu}), the bulk actions menu
 * ({@api vue:component:BulkActionsMenu}), and the column menu of
 * {@api vue:component:ViewList}, so all of them pick their surface by
 * viewport the same way. Presentational: the host supplies the menu body via
 * the default slot and owns what the menu does; this component owns only the
 * trigger, open/close state, and the popover/dialog choice.
 * `keepOpenOverNestedPopper` is applied so a nested popper (a Select or date
 * picker inside the body) does not dismiss the menu.
 */
defineOptions({});

const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    /** Icon-registry key for the leading trigger glyph (e.g. `"sort"`, `"filter"`). */
    icon: {
        type: String,
        default: null,
    },
    /** Trigger button label. The `label` slot replaces it. */
    label: {
        type: String,
        default: "",
    },
    /** Mobile dialog heading. When it is not set, the heading shows the trigger's label. */
    title: {
        type: String,
        default: null,
    },
    /** Element (or selector) the trigger teleports into. When falsy, the trigger renders in place. */
    triggerTarget: {
        type: [Object, String],
        default: null,
    },
    /** `data-qa` for the trigger button. */
    triggerQa: {
        type: String,
        default: "responsive-menu-trigger",
    },
    /** Alignment of the desktop popover against the trigger: `"start"`, `"center"`, or `"end"`. */
    align: {
        type: String,
        default: "center",
    },
    /** `data-qa` for the popover content / dialog body wrapper. */
    contentQa: {
        type: String,
        default: "responsive-menu-content",
    },
});

/** Open state; exposed so the host can close the menu programmatically (e.g. after applying). */
const open = defineModel("open", {
    type: Boolean,
    default: false,
});

const breakpoints = useBreakpoints(breakpointsVueda);
// Below the `md` (768px) breakpoint we present the menu in a full-screen dialog; at
// or above it, a popover. Matches the sidebar's mobile boundary.
const isMobile = breakpoints.smaller("md");

const theme = useTheme("ResponsiveMenu", props);
const icons = useIcons("ResponsiveMenu", props);

const trigger = useTemplateRef("trigger");
defineExpose({
    /** Returns the trigger button element, or `null` while it is not rendered. */
    triggerElement: () => trigger.value?.$el ?? null,
});
</script>

<template>
    <!-- Desktop: popover anchored to the teleported trigger. -->
    <Popover v-if="!isMobile" v-model:open="open">
        <Teleport :to="triggerTarget" :disabled="!triggerTarget">
            <PopoverTrigger as-child>
                <Button ref="trigger" size="sm" emphasis="outline" aria-haspopup="dialog" :data-qa="triggerQa">
                    <component
                        :is="icons(props.icon).component"
                        v-if="props.icon && icons(props.icon)"
                        v-bind="icons(props.icon).props"
                        aria-hidden="true"
                    />
                    <!-- @slot Replaces the label text, in the trigger and in the mobile dialog's heading. A `title` keeps the heading as it is. -->
                    <slot name="label">{{ label }}</slot>
                    <!-- @slot Content at the end of the trigger, after the label. Defaults to the caret. -->
                    <slot name="indicator">
                        <component
                            :is="icons('caretDown').component"
                            v-if="icons('caretDown')"
                            v-bind="icons('caretDown').props"
                            aria-hidden="true"
                        />
                    </slot>
                </Button>
            </PopoverTrigger>
        </Teleport>
        <PopoverContent
            :class="theme('popover')"
            :align="align"
            :data-qa="contentQa"
            @interact-outside="keepOpenOverNestedPopper"
        >
            <slot />
        </PopoverContent>
    </Popover>
    <!-- Mobile: full-screen dialog; the teleported trigger toggles it open. -->
    <Dialog v-else v-model:open="open">
        <Teleport :to="triggerTarget" :disabled="!triggerTarget">
            <DialogTrigger as-child>
                <Button
                    ref="trigger"
                    size="sm"
                    emphasis="outline"
                    aria-haspopup="dialog"
                    :data-qa="triggerQa"
                    @click="open = true"
                >
                    <component
                        :is="icons(props.icon).component"
                        v-if="props.icon && icons(props.icon)"
                        v-bind="icons(props.icon).props"
                        aria-hidden="true"
                    />
                    <!-- @slot Replaces the label text, in the trigger and in the mobile dialog's heading. A `title` keeps the heading as it is. -->
                    <slot name="label">{{ label }}</slot>
                    <!-- @slot Content at the end of the trigger, after the label. Defaults to the caret. -->
                    <slot name="indicator">
                        <component
                            :is="icons('caretDown').component"
                            v-if="icons('caretDown')"
                            v-bind="icons('caretDown').props"
                            aria-hidden="true"
                        />
                    </slot>
                </Button>
            </DialogTrigger>
        </Teleport>
        <DialogContent full-screen :class="theme('dialog')">
            <DialogHeader :class="theme('dialogHeader')">
                <DialogTitle>
                    <template v-if="title != null">{{ title }}</template>
                    <!-- @slot Replaces the label text, in the trigger and in the mobile dialog's heading. A `title` keeps the heading as it is. -->
                    <slot v-else name="label">{{ label }}</slot>
                </DialogTitle>
            </DialogHeader>
            <div :class="theme('dialogBody')" :data-qa="contentQa">
                <slot />
            </div>
        </DialogContent>
    </Dialog>
</template>
