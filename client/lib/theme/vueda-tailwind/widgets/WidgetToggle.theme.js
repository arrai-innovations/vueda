/**
 * @module theme/vueda-tailwind/widgets/WidgetToggle.theme
 *
 * Per-component theme registration for WidgetToggle. Imported as a side effect by
 * WidgetToggle.vue, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire widgets family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * Boolean form widget that pairs a {@api theme-key:Switch.root} with the word for its current value. A toggle that
     * shows no word renders the switch alone, without these slots.
     */
    WidgetToggle: {
        /** The row that holds the switch and the word, centered on one line with an 8px gap. */
        root: {
            class: ["inline-flex items-center gap-2"],
        },
        /**
         * The word for the current value. It follows the switch, so `peer-disabled` reads the disabled state that the
         * switch track already carries as its `peer` class, and the word dims with it.
         */
        valueLabel: {
            class: ["text-sm leading-snug select-none peer-disabled:text-disabled-foreground"],
        },
    },
});
