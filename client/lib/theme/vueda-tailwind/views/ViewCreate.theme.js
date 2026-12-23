/**
 * @module theme/vueda-tailwind/views/ViewCreate.theme
 *
 * Per-component theme registration for ViewCreate. Imported as a side effect by
 * its consuming SFC, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire views family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * ViewCreate renders a blank form for a new model instance. PageTitle and a
     * StickyBar own the page chrome above the form; these slots style the form
     * body region beneath them.
     */
    ViewCreate: {
        /**
         * Outer wrapper. Layout-only; PageTitle, the StickyBar, and the form body below own the visible chrome, so this
         * stays empty by default. The `class` prop merges here.
         */
        root: {
            class: [],
        },
        /**
         * Form body region wrapping the error display and the generated form. `px-5 py-5` sets the content gutter; the
         * horizontal `px-5` aligns the form's left edge with the {@api theme-key:StickyBar} controls and
         * {@api theme-key:PageTitle} title above it so the page chrome reads as a continuous column.
         */
        body: {
            class: ["px-5 py-5"],
        },
        /**
         * The `<form>` element. While a save runs, the form carries `aria-busy="true"` and is `inert`, so the user
         * cannot change it. `aria-busy:opacity-60` fades it to show that it is saving, and `aria-busy:delay-300` waits
         * before fading, so a quick save does not flash. The form returns to full opacity as soon as the save ends.
         */
        form: {
            class: ["transition-opacity aria-busy:opacity-60 aria-busy:delay-300"],
        },
    },
});
