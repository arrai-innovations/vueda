/**
 * @module theme/vueda-tailwind/form/FormValidationSummary.theme
 *
 * Per-component theme registration for FormValidationSummary. Imported as a side effect by
 * FormValidationSummary.vue, so a route chunk that pulls only that SFC drags only this
 * component's theme entry, not the entire form family.
 */
import "@vueda/theme/vueda-tailwind/form/_FormValidationSummaryPrimitives.theme.js";
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * Alert that lists the field errors that no rendered field shows. Each key composes the matching
     * {@api theme-key:_FormValidationSummary} primitive, which `ActionForm`'s `validation*` keys also compose.
     */
    FormValidationSummary: {
        /** Alert root. `data-tone="danger"` on the root lets a skin route styles through tone variants. */
        validation: {
            composes: ["_FormValidationSummary.validation"],
            class: [],
        },
        /** Destructive icon tile leading the alert. */
        validationIcon: {
            composes: ["_FormValidationSummary.validationIcon"],
            class: [],
        },
        /** Body column beside the icon (title, description, list). */
        validationBody: {
            composes: ["_FormValidationSummary.validationBody"],
            class: [],
        },
        /** Alert title. */
        validationTitle: {
            composes: ["_FormValidationSummary.validationTitle"],
            class: [],
        },
        /** One-line description beneath the title. */
        validationDesc: {
            composes: ["_FormValidationSummary.validationDesc"],
            class: [],
        },
        /** Unmarked list of field errors. */
        validationList: {
            composes: ["_FormValidationSummary.validationList"],
            class: [],
        },
        /** One row in the list: the field name beside its messages. */
        validationListItem: {
            composes: ["_FormValidationSummary.validationListItem"],
            class: [],
        },
        /** Field-name fragment of a row. */
        validationField: {
            composes: ["_FormValidationSummary.validationField"],
            class: [],
        },
        /** Message fragment of a row. */
        validationMsg: {
            composes: ["_FormValidationSummary.validationMsg"],
            class: [],
        },
    },
});
