/**
 * @module theme/vueda-tailwind/display/FieldPickerMenuList.theme
 *
 * Per-component theme registration for FieldPickerMenuList. Imported as a side
 * effect by FieldPickerMenuList.vue, so a route chunk that pulls only that SFC
 * drags only this component's theme entry, not the entire display family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * FieldPickerMenuList is the shared row list inside the sort and filter
     * add-menus, the card layout's Actions menu, and the list view's column menu:
     * an eyebrow, a scrollable list of pickable rows with optional group headings
     * and check icons, and an empty state. One home for the row styling the menus
     * use.
     */
    FieldPickerMenuList: {
        /** Eyebrow at the top of the field-picker list. The in-popover micro-eyebrow recipe (11 px / 600 / 0.04em). */
        eyebrow: {
            class: [
                "px-2 py-1.5 text-[length:var(--vueda-text-micro)] font-semibold uppercase tracking-[0.04em] text-muted-foreground",
            ],
        },
        /**
         * Scrollable viewport capped at 15rem, with space for the scrollbar that stays visible while the list
         * overflows.
         */
        list: {
            class: ["max-h-60 pr-3"],
        },
        /**
         * Heading above a group of rows, for items that name a `group`. The eyebrow recipe, with space above so a
         * later group separates from the rows before it.
         */
        groupHeading: {
            class: [
                "px-2 pt-2 pb-1 text-[length:var(--vueda-text-micro)] font-semibold uppercase tracking-[0.04em] text-muted-foreground",
            ],
        },
        /**
         * A selectable row. An unavailable row (`aria-disabled="true"`) is dimmed and takes no hover tint, and stays
         * focusable.
         */
        item: {
            class: [
                "flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-sm hover:bg-accent hover:text-accent-foreground",
                "aria-disabled:cursor-not-allowed aria-disabled:opacity-50 aria-disabled:hover:bg-transparent aria-disabled:hover:text-inherit",
            ],
        },
        /**
         * Leading space for the check icon of a row that carries `checked`. It has the same width whether or not the
         * row is checked, so the labels line up and stay in place as rows change.
         */
        itemCheck: {
            class: ["flex size-4 shrink-0 items-center justify-center"],
        },
        /** Empty-state message shown when every field is already in use. */
        empty: {
            class: ["px-2 py-1.5 text-sm text-muted-foreground"],
        },
    },
});
