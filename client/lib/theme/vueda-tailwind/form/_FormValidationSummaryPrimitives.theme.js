/**
 * @module theme/vueda-tailwind/form/_FormValidationSummaryPrimitives.theme
 *
 * Shared theme primitives for the form validation summary: the alert that lists the field errors no rendered field
 * shows. Create and update forms resolve the summary from this entry directly. ActionForm composes these into its own
 * `validation*` keys, so existing overrides of those keys still apply to action forms.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    _FormValidationSummary: {
        /**
         * Alert root. Destructive 6%-mix fill with a destructive-tinted border; `data-tone="danger"` on the root lets
         * a skin route styles through tone variants.
         */
        validation: {
            class: [
                "flex items-start gap-3 p-3 my-2",
                "rounded-vueda-card hairline [--vueda-hairline-color:color-mix(in_oklab,var(--destructive)_40%,transparent)]",
                "bg-[color-mix(in_oklab,var(--destructive)_6%,transparent)]",
            ],
        },
        /** Destructive 36 px icon tile leading the alert. */
        validationIcon: {
            class: [
                "flex items-center justify-center shrink-0",
                "w-9 h-9 rounded-full bg-destructive text-destructive-foreground",
                "text-[18px] leading-none",
            ],
        },
        /**
         * Body column beside the icon (title, description, list). `min-w-0` lets a long message wrap instead of
         * pushing the alert wider.
         */
        validationBody: {
            class: ["flex flex-col gap-1 min-w-0"],
        },
        /** Alert title. 14 px / 600 / foreground. */
        validationTitle: {
            class: ["text-[14px] font-semibold leading-[1.3] text-foreground"],
        },
        /** One-line description beneath the title. 12 px / muted-foreground. */
        validationDesc: {
            class: ["text-[12px] font-normal leading-[1.5] text-muted-foreground"],
        },
        /** Unmarked list of field errors, without the default `<ul>` margin and bullets. */
        validationList: {
            class: ["flex flex-col gap-0.5 m-0 mt-1 p-0 list-none"],
        },
        /** One row in the list: the field name beside its messages, baseline-aligned. */
        validationListItem: {
            class: ["flex items-baseline gap-2 text-[12px] leading-[1.5]"],
        },
        /** Field-name fragment of a row. Mono / 11.5 px / 500; `shrink-0` keeps a long message from wrapping it. */
        validationField: {
            class: ["font-mono text-[11.5px] font-medium text-foreground shrink-0"],
        },
        /** Message fragment of a row. 12 px / muted-foreground. */
        validationMsg: {
            class: ["text-[12px] font-normal text-muted-foreground"],
        },
    },
});
