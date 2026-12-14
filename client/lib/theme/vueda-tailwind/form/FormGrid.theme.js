/**
 * @module theme/vueda-tailwind/form/FormGrid.theme
 *
 * Per-component theme registration for FormGrid. Imported as a side effect by
 * FormGrid.vue, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire form family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * Responsive 12-column grid for form fields. The grid is a size container
     * named `form-grid`, so its column spans follow the grid's own width. Direct
     * children default to the full width. A child with a `data-col` attribute
     * claims that many columns when the grid is at least the theme's `@3xl`
     * container size wide.
     */
    FormGrid: {
        /**
         * Twelve-column field grid with `data-col` span hooks at the `@3xl` container size. The full-width default has
         * zero specificity, so a span class on a child overrides it.
         */
        root: {
            class: [
                "@container/form-grid grid grid-cols-12 gap-x-5 gap-y-4 min-w-0",
                "[:where(&>*)]:col-span-12 [:where(&>*)]:min-w-0",
                "@3xl/form-grid:[&>[data-col='3']]:col-span-3",
                "@3xl/form-grid:[&>[data-col='4']]:col-span-4",
                "@3xl/form-grid:[&>[data-col='6']]:col-span-6",
                "@3xl/form-grid:[&>[data-col='8']]:col-span-8",
                "@3xl/form-grid:[&>[data-col='9']]:col-span-9",
            ],
        },
    },
});
