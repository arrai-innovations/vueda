/**
 * @module theme/vueda-tailwind/views/ActionForm.theme
 *
 * Per-component theme registration for ActionForm. Imported as a side effect by
 * its consuming SFC, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire views family.
 */
import "@vueda/theme/vueda-tailwind/form/_FormValidationSummaryPrimitives.theme.js";
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * ActionForm lays out a model action form, validation summary, selected
     * objects, and submit controls inside a view or card surface.
     */
    ActionForm: {
        /**
         * Outer wrapper. Caps content at the `7xl` content column so a confirmation form does not stretch the full
         * width of a wide viewport. With `page`, the cap moves to {@api theme-key:ActionForm.content}, so the sticky
         * action bar spans the page.
         */
        root: {
            class: ({ page }) => (page ? [] : ["max-w-7xl"]),
        },
        /**
         * Wrapper around the error display, the validation summary, and the form. Without `page` it adds no box
         * (`display: contents`). With `page`, it is the page body above the sticky action bar: `px-5 py-5` sets the
         * gutter shared with {@api theme-key:ViewRead.body} and {@api theme-key:ViewUpdate.body}, and `max-w-7xl` caps
         * the content column.
         */
        content: {
            class: ({ page }) => (page ? ["px-5 py-5 max-w-7xl"] : ["contents"]),
        },
        /**
         * Vertical stack for the form body (selected objects, message, fields). Gap scales up at breakpoints to keep
         * section spacing legible on larger viewports.
         */
        inner: {
            class: ["flex flex-col gap-1 md:gap-2 2xl:gap-4"],
        },
        /**
         * The `<form>` element. While the action or its dry run runs, or the records that it needs load, the form
         * carries `aria-busy="true"` and is `inert`, so the user cannot change it. `aria-busy:opacity-60` fades it to
         * show that it is busy, and `aria-busy:delay-300` waits before fading, so a quick request does not flash. The
         * form returns to full opacity as soon as the request ends.
         */
        form: {
            class: ["transition-opacity aria-busy:opacity-60 aria-busy:delay-300"],
        },
        /**
         * Selected-objects panel passthrough when ActionForm renders standalone. When embedded in
         * {@api theme-key:ModelActionForm}, the inner card owns the tinted chip-strip container; this slot stays empty
         * so the parent recipe is authoritative.
         */
        selectedObjects: {
            class: [],
        },
        /**
         * Confirm-prompt passthrough when ActionForm renders standalone. The canonical 2 px primary left-rule recipe
         * lives on {@api theme-key:ModelActionForm.message}; this slot is intentionally empty for embedded usage.
         */
        message: {
            class: [],
        },
        /**
         * Pinned actions strip closing the card body: horizontal row with a top hairline and a tinted-muted background
         * that picks up the bottom radius via `rounded-b-vueda-card` when nested in
         * {@api theme-key:ModelActionForm.card}. Wraps on narrow viewports rather than stacking column.
         */
        buttons: {
            class: [
                "flex flex-row flex-wrap items-center gap-2",
                "px-4 py-3 mt-2",
                "border-t-hairline bg-muted/25",
                "rounded-b-vueda-card",
            ],
        },
        /**
         * Action row used in place of {@api theme-key:ActionForm.buttons} when `page` moves the bar into a StickyBar.
         * Wraps like the detail views' action bar and drops the strip's own hairline, tint, and padding, which the
         * StickyBar supplies.
         */
        stickyButtons: {
            class: ["flex flex-row flex-wrap items-center gap-1 2xl:gap-2 w-full"],
        },
        /**
         * Flexible filler between the confirm / cancel cluster and the optional hint, keeping the buttons pinned to the
         * start of the strip.
         */
        buttonsSpacer: {
            class: ["flex-1 min-w-0"],
        },
        /**
         * Right-aligned actions-hint slot inside the pinned strip, sized for keyboard shortcuts, reversibility notes,
         * or audit hints. Muted-foreground at 12 px so the hint reads as supporting copy beside the action buttons.
         */
        buttonsHint: {
            class: ["ml-auto text-[12px] leading-none text-muted-foreground", "inline-flex items-center gap-1.5"],
        },
        /**
         * Vertical list used when ActionForm is consumed outside the ModelActionForm chip-strip recipe (e.g. plain
         * stacked rows of selected objects). Caps at `max-w-max` on `lg+` so the column hugs its longest row.
         */
        list: {
            class: ["flex flex-col gap-1 md:gap-2 lg:max-w-max"],
        },
        /**
         * Row entry in the standalone list. Empty by default so the consumer can supply its own row chrome; the chip
         * recipe lives on {@api theme-key:ModelActionForm.listItem}.
         */
        listItem: {
            class: [],
        },
        /**
         * Form-scope feedback block above the fields: the non-field error alert, the structured validation alert for
         * field errors no rendered field shows, and the non-field warning alert. Empty by default, so the alerts are
         * spaced by their own vertical margins; consumers can opt into a richer block when they need free-form server
         * errors above the form.
         */
        nonFieldErrorBlock: {
            class: "",
        },
        /**
         * Structured per-field validation alert rendered above the fields when `formContext.state.anyError` is set and
         * at least one field error has no rendered field showing it beside the input. Destructive 6%-mix fill with a
         * destructive-tinted border; tone tracks danger via `data-tone="danger"` on the alert root so future skins can
         * route through `group-data-[tone=danger]/action-form-validation:` variants.
         */
        validation: {
            composes: ["_FormValidationSummary.validation"],
            class: [],
        },
        /**
         * Destructive 36 px icon tile leading the validation alert. Matches the icon-tile recipe used on the
         * {@api theme-key:ModelActionForm.bannerIcon} banner so the two destructive surfaces read as siblings.
         */
        validationIcon: {
            composes: ["_FormValidationSummary.validationIcon"],
            class: [],
        },
        /**
         * Inner body column inside the validation alert (title, description, bullet list). `min-w-0` lets the bullet
         * list ellipsize a long field message instead of pushing the alert wider.
         */
        validationBody: {
            composes: ["_FormValidationSummary.validationBody"],
            class: [],
        },
        /** Validation alert title. 14 px / 600 / foreground; carries the "Fix these to continue" headline copy. */
        validationTitle: {
            composes: ["_FormValidationSummary.validationTitle"],
            class: [],
        },
        /**
         * One-line description beneath the validation title. 12 px / muted-foreground so the headline / supporting-copy
         * hierarchy reads at a glance.
         */
        validationDesc: {
            composes: ["_FormValidationSummary.validationDesc"],
            class: [],
        },
        /**
         * Tight unmarked list of per-field errors. Removes the default `<ul>` margin and bullet glyph since the row
         * itself carries the field / message pairing.
         */
        validationList: {
            composes: ["_FormValidationSummary.validationList"],
            class: [],
        },
        /**
         * One row in the validation list: mono field name beside the human-readable message. Baseline-aligned so
         * descenders stay even with the field label.
         */
        validationListItem: {
            composes: ["_FormValidationSummary.validationListItem"],
            class: [],
        },
        /**
         * Field-name fragment in a validation row. Mono / 11.5 px / 500 / foreground; `shrink-0` keeps the name from
         * wrapping when the message is long.
         */
        validationField: {
            composes: ["_FormValidationSummary.validationField"],
            class: [],
        },
        /**
         * Human-readable message fragment in a validation row. 12 px / muted-foreground so the field name reads as the
         * primary token and the message as supporting copy.
         */
        validationMsg: {
            composes: ["_FormValidationSummary.validationMsg"],
            class: [],
        },
    },
});
