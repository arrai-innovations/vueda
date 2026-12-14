/**
 * @module theme/vueda-tailwind/form
 * @description Tailwind CSS pass-through theme configuration for VUEDA Client form layout and field-set components.
 */
import "./FieldSetMany.theme.js";
import "./FieldSetRange.theme.js";
import "./FieldSetStackedInline.theme.js";
import "./FieldSetStackedInlineRow.theme.js";
import "./FieldSetTabularInline.theme.js";
import "./FieldWarningsList.theme.js";
import "./FilterChip.theme.js";
import "./FilterFieldForm.theme.js";
import "./FilterForm.theme.js";
import "./FilterGroup.theme.js";
import "./FilterMenu.theme.js";
import "./FormActions.theme.js";
import "./FormGrid.theme.js";
import "./FormHiddenFeedback.theme.js";
import "./FormMessage.theme.js";
import "./FormModel.theme.js";
import "./FormSection.theme.js";
import "./FormSectionTitle.theme.js";
import "./FormValidationSummary.theme.js";
import "./TypedConfirmField.theme.js";
import "./_FormValidationSummaryPrimitives.theme.js";

export default {
    // ---------- Inline field sets ----------
    FieldSetMany: {},
    FieldSetRange: {},
    FieldSetStackedInline: {},
    FieldSetStackedInlineRow: {},
    FieldSetTabularInline: {},
    // ---------- Filters ----------
    FilterChip: {},
    FilterFieldForm: {},
    FilterForm: {},
    FilterGroup: {},
    FilterMenu: {},
    // ---------- Form feedback ----------
    // `_FormValidationSummary` is a composition primitive. The `FormValidationSummary` keys and ActionForm's
    // `validation*` keys compose from it, so overriding it reaches both.
    _FormValidationSummary: {},
    FormMessage: {},
    FormModel: {},
    FormValidationSummary: {},
    // ---------- Form layout ----------
    FormSection: {},
    FormSectionTitle: {},
    FormGrid: {},
    FormActions: {},
    FormHiddenFeedback: {},
    // ---------- Confirmation ----------
    FieldWarningsList: {},
    TypedConfirmField: {},
};
