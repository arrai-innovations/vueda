/**
 * @module theme/vueda-tailwind/display/BulkActionsMenu.theme
 *
 * Per-component theme registration for BulkActionsMenu. Imported as a side
 * effect by BulkActionsMenu.vue, so a route chunk that pulls only that SFC
 * drags only this component's theme entry, not the entire display family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * BulkActionsMenu is the toolbar menu of the actions that apply to selected
     * rows. Its trigger and surface come from {@api theme-key:ResponsiveMenu},
     * and its rows from {@api theme-key:FieldPickerMenuList}.
     */
    BulkActionsMenu: {
        /**
         * Selected-row count that replaces the trigger's caret while rows are selected: a round primary badge. A
         * single digit makes a circle, and more digits stretch it into a pill. `tabular-nums` keeps every digit the
         * same width, so the badge does not change size as the count changes within the same number of digits.
         */
        count: {
            class: [
                "inline-flex h-5 min-w-5 items-center justify-center rounded-full px-1.5",
                "bg-primary text-primary-foreground text-xs font-semibold tabular-nums",
            ],
        },
        /**
         * The {@api vue:component:BulkActionsMenu:prop:countLabel} text after the count. It completes the trigger's
         * accessible name and is hidden on screen.
         */
        countLabel: {
            class: ["sr-only"],
        },
        /**
         * Line at the top of the menu, above the rows. It asks the reader to select rows while none are selected,
         * and gives the number of selected rows once some are.
         */
        status: {
            class: ["px-2 py-1.5 text-sm text-muted-foreground"],
        },
    },
});
