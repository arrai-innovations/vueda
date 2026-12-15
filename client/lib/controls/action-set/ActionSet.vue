<script setup>
import { groupEmphasis } from "@vueda/utils/actionVariant.js";
import { ActionSetSymbol } from "@vueda/utils/symbols.js";
import { computed, provide } from "vue";

/**
 * Sets the default emphasis for the buttons inside it from whether the group holds a primary action.
 * When `hasPrimary` is true, the other buttons render as neutral fills. Otherwise they render as
 * neutral outlines. A `Button` or `LinkModelView` button uses this default only when it has no
 * `emphasis` prop of its own.
 *
 * `ActionSet` renders no element of its own, so it adds no layout, spacing, or theme key. Place it
 * inside the container that lays out the buttons. It does not join button corners; place a
 * `ButtonGroup` inside it for that.
 */
defineOptions({});

const props = defineProps({
    /**
     * Whether the group holds a primary action. Pass the state the view already knows; `ActionSet`
     * does not detect a primary button among its children.
     */
    hasPrimary: { type: Boolean, default: false },
});

/** @type {import('vue').ComputedRef<'fill' | 'outline'>} */
const emphasis = computed(() => groupEmphasis(props.hasPrimary));
provide(ActionSetSymbol, emphasis);
</script>

<template>
    <slot />
</template>
