/**
 * @module theme/vueda-tailwind/form/FieldSetStackedInlineRow.theme
 *
 * Per-component theme registration for FieldSetStackedInlineRow. Imported as a side effect by
 * FieldSetStackedInlineRow.vue, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire form family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * Single row inside a stacked inline field set. Lays out the row fields,
     * before/after hooks, and row-level action bar for create, destroy, and
     * selection controls.
     */
    FieldSetStackedInlineRow: {
        /**
         * Class hook for the unsaved-row Delete button. Tone, emphasis, and size come from the component; appearance
         * comes from {@api theme-key:Button}.
         */
        destroyButton: {
            class: [],
        },
        /**
         * Class hook for the saved-row destroy toggle, which a singular stacked inline shows. Variant and size come
         * from the component; appearance comes from {@api theme-key:Toggle}.
         */
        destroyToggle: {
            class: [],
        },
        /**
         * Bordered row card with dirty and selected-for-destroy state chrome. The row wraps so that the action bar can
         * take its own line above the fields.
         */
        root: {
            class: [
                "flex flex-wrap items-start gap-3 hairline hairline-border rounded-vueda-card p-2.5",
                // Data attribute states.
                "data-[state=dirty]:border-l-2 data-[state=dirty]:border-l-primary",
                "data-[state=selected-for-destroy]:bg-destructive/5 data-[state=selected-for-destroy]:[--vueda-hairline-color:color-mix(in_oklab,var(--destructive)_40%,transparent)]",
            ],
        },
        /** Fixed leading hook before row fields, commonly used for drag handles or markers. */
        beforeFields: {
            class: ["w-6 shrink-0"],
        },
        /** Trailing hook after row fields and before actions. */
        afterFields: {
            class: ["shrink-0"],
        },
        /** Pass-through wrapper immediately inside a rendered row field. */
        fieldInner: {
            class: [],
        },
        /** Wrapper around each field rendered in the row. */
        field: {
            class: [
                // "rounded", "px-1 lg:px-2 py-1 lg:py-2", "mb-2 lg:mb-4"
            ],
        },
        /** Flexible field column that owns remaining row width. */
        fields: {
            class: ["flex flex-col flex-1 min-w-0 gap-4"],
        },
        /**
         * Outer action group for row controls, on the row's leading edge. In a row list narrower than the `md`
         * container size, it is a full-width header above the fields, with its controls at the start. From `md` up, it
         * is a column to the left of the fields, at the top of the row.
         */
        actionBarOuter: {
            class: [
                "flex gap-1 2xs:gap-2 items-start justify-start shrink-0",

                // Header above the fields in a narrow row list.
                "basis-full pb-2 border-b-hairline",

                // Left of the fields from the `md` container size up.
                "@md/inline-rows:basis-auto @md/inline-rows:pb-0 @md/inline-rows:border-b-0",
            ],
        },
    },
});
