<script setup>
import DrawerOverlay from "./DrawerOverlay.vue";
import "@vueda/theme/vueda-tailwind/shell/DrawerContent.theme.js";
import { useForwardPropsEmits } from "@vueda/use/useForwardPropsEmits.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { ActionSetSymbol } from "@vueda/utils/symbols.js";
import { reactiveOmit } from "@vueuse/core";
import { DrawerContent, DrawerPortal } from "vaul-vue";
import { provide } from "vue";

/**
 * The content panel of a Drawer, rendered in a portal and sliding in from a chosen direction.
 */
defineOptions({
    inheritAttrs: false,
});

const props = defineProps({
    ...THEME_OVERRIDE_PROPS,
    /**
     * Additional CSS classes to apply to the root element.
     * @type {import('vue').HTMLAttributes['class']}
     */
    class: { type: [String, Array, Object], default: undefined },
    /** Whether to force mount the content. */
    forceMount: { type: Boolean, default: undefined },
    /** Whether to trap focus inside the drawer. */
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

const delegatedProps = reactiveOmit(props, "class", "themeOverride");
const forwarded = useForwardPropsEmits(delegatedProps, emits);
const theme = useTheme("DrawerContent", props);

// An overlay starts its own button context: buttons inside it do not take the default emphasis of an
// ActionSet that encloses the trigger.
provide(ActionSetSymbol, null);
</script>

<template>
    <DrawerPortal>
        <DrawerOverlay />
        <DrawerContent
            data-slot="drawer-content"
            :class="[theme('root'), props.class]"
            :style="theme.hideStyle?.value"
            v-bind="{ ...$attrs, ...forwarded }"
        >
            <div :class="theme('handle')" />
            <slot />
        </DrawerContent>
    </DrawerPortal>
</template>
