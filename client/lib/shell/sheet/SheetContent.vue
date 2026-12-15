<script setup>
import SheetOverlay from "./SheetOverlay.vue";
import "@vueda/theme/vueda-tailwind/shell/SheetContent.theme.js";
import { useForwardPropsEmits } from "@vueda/use/useForwardPropsEmits.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { ActionSetSymbol } from "@vueda/utils/symbols.js";
import { reactiveOmit } from "@vueuse/core";
import { DialogClose, DialogContent, DialogPortal } from "reka-ui";
import { provide, reactive, toRef } from "vue";

/**
 * The content panel of a Sheet, rendered in a portal and sliding in from a chosen side.
 */
defineOptions({
    inheritAttrs: false,
});

const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    /**
     * Additional CSS classes to apply to the root element.
     * @type {import('vue').HTMLAttributes['class']}
     */
    class: { type: [String, Array, Object], default: undefined },
    /** The side the sheet slides in from. */
    side: { type: String, default: "right" },
    /** Whether to force mount the content. */
    forceMount: { type: Boolean, default: undefined },
    /** Whether to trap focus inside the dialog. */
    trapFocus: { type: Boolean, default: undefined },
    /** Whether to disable outside pointer events. */
    disableOutsidePointerEvents: { type: Boolean, default: undefined },
});
const emits = defineEmits({
    /** Emitted when the Escape key is pressed. */
    escapeKeyDown: null,
    /** Emitted when a pointer-down event occurs outside the content. */
    pointerDownOutside: null,
    /** Emitted when focus moves outside the content. */
    focusOutside: null,
    /** Emitted when any interaction occurs outside the content. */
    interactOutside: null,
    /** Emitted when focus moves inside the content after it opens. */
    openAutoFocus: null,
    /** Emitted when focus returns to the trigger after the content closes. */
    closeAutoFocus: null,
});

const delegatedProps = reactiveOmit(props, "iconOverride", "class", "side", "themeOverride");
const forwarded = useForwardPropsEmits(delegatedProps, emits);
const theme = useTheme("SheetContent", props, reactive({ side: toRef(props, "side") }));
const icon = useIcons("SheetContent", props);

// An overlay starts its own button context: buttons inside it do not take the default emphasis of an
// ActionSet that encloses the trigger.
provide(ActionSetSymbol, null);
</script>

<template>
    <DialogPortal>
        <SheetOverlay />
        <DialogContent
            data-slot="sheet-content"
            :class="[theme('root'), props.class]"
            :style="theme.hideStyle?.value"
            v-bind="{ ...$attrs, ...forwarded }"
        >
            <slot />

            <DialogClose :class="theme('close')">
                <component
                    :is="icon('close').component"
                    v-if="icon('close')"
                    v-bind="icon('close').props"
                    aria-hidden="true"
                />
                <span class="sr-only">Close</span>
            </DialogClose>
        </DialogContent>
    </DialogPortal>
</template>
