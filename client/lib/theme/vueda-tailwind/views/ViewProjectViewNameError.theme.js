/**
 * @module theme/vueda-tailwind/views/ViewProjectViewNameError.theme
 *
 * Per-component theme registration for ViewProjectViewNameError. Imported as a side effect by
 * its consuming SFC, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire views family.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * ViewProjectViewNameError lists the project view files whose names fail the development check. Only development
     * builds render it.
     */
    ViewProjectViewNameError: {
        /**
         * Centering wrapper around the embedded {@api theme-key:SystemMessageCard}. Matches
         * {@api theme-key:ViewActionNotFound.root}.
         */
        root: {
            class: ["flex min-h-full items-center justify-center p-8"],
        },
        /**
         * Explanatory paragraph beneath the crest. Matches {@api theme-key:ViewActionNotFound.blurb}.
         */
        blurb: {
            class: ["text-[13px] leading-[1.5] text-muted-foreground"],
        },
        /** List of failing files, one entry per file. */
        list: {
            class: ["flex flex-col gap-3"],
        },
        /** One failing file: its name, the problem, and the names that would match. */
        item: {
            class: ["flex flex-col gap-1.5 rounded-vueda-card hairline hairline-border bg-muted/35 p-3"],
        },
        /** The failing file's name, in a monospace font. */
        fileName: {
            class: ["font-mono text-[12.5px] text-destructive break-all"],
        },
        /** The sentence that explains why the name fails. */
        message: {
            class: ["text-[13px] leading-[1.5]"],
        },
        /** Label above the names that would match. */
        matchesLabel: {
            class: ["text-[11px] uppercase tracking-wide text-muted-foreground"],
        },
        /** List of the names that would match. */
        matches: {
            class: ["flex flex-col gap-0.5"],
        },
        /** One name that would match, in a monospace font. */
        match: {
            class: ["font-mono text-[12.5px] break-all"],
        },
    },
});
