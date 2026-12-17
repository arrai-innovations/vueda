<script>
import { ComboboxVirtualizer } from "reka-ui";
import { Fragment, cloneVNode, defineComponent, h, nextTick } from "vue";

/**
 * Virtualizes the list of items inside ComboboxViewport for large datasets.
 * Requires manual filtering of options before passing them in.
 *
 * Each item fills the width of the list and takes the height it renders at, so
 * a label that wraps pushes the following items down. Reka UI positions each
 * item absolutely, with no width, and spaces items by `estimateSize` alone. This
 * wrapper gives each item a full width and passes its element to the
 * virtualizer's `measureElement`, which reads the `data-index` that Reka UI sets.
 *
 * Uses a render function (not a template) to pass slots directly to reka-ui's
 * ComboboxVirtualizer without adding an extra renderSlot Fragment layer. A
 * template-based wrapper would produce two nested Fragments, causing
 * ListboxVirtualizer's depth-1 VNode search to return undefined and crash.
 */
export default defineComponent({
    name: "ComboboxVirtualizer",
    props: {
        /** List of items to render. */
        options: { type: Array, required: true },
        /** Estimated size (in px) of each item before it renders and is measured. */
        estimateSize: { type: [Number, Function], default: undefined },
        /** Number of items rendered outside the visible area. */
        overscan: { type: Number, default: undefined },
        /** Text content for each item to achieve type-ahead feature. */
        textContent: { type: Function, default: undefined },
    },
    setup(props, { slots }) {
        // One ref function for every item. A new function on each render would make Vue
        // detach and attach every item's ref, and measure every item again.
        let virtualizer;
        const measure = (refValue) => {
            // An item component's ref is its instance. The virtualizer needs the element.
            const element = refValue?.$el ?? refValue;
            if (!(element instanceof Element)) {
                // A null measure lets the virtualizer forget items that have left the DOM.
                virtualizer?.measureElement(null);
                return;
            }
            // Vue calls this ref while it patches Reka UI's virtualizer. A size change makes the
            // virtualizer ask that same component to render again, and Vue drops an update that a
            // component requests during its own update. Measuring after the patch lets the new
            // positions render.
            nextTick(() => virtualizer?.measureElement(element));
        };

        // Reka UI uses the first node of the slot, or the first non-symbol child of a
        // Fragment, as the item. Find it the same way and return it at the same depth.
        const sizeItem = (slotProps) => {
            virtualizer = slotProps.virtualizer;
            const node = slots.default(slotProps)[0];
            const item =
                node.type === Fragment && Array.isArray(node.children)
                    ? node.children.find((child) => typeof child.type !== "symbol")
                    : node;
            return [cloneVNode(item, { ref: measure, style: { width: "100%" } }, true)];
        };

        return () => h(ComboboxVirtualizer, props, { ...slots, default: sizeItem });
    },
});
</script>
