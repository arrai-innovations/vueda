/**
 * @module theme/vueda-tailwind/widgets
 * @description Tailwind CSS pass-through theme configuration for VUEDA Client form widget components.
 */
import "./WidgetCheckbox.theme.js";
import "./WidgetCombobox.theme.js";
import "./WidgetDateField.theme.js";
import "./WidgetDateRangeField.theme.js";
import "./WidgetDuration.theme.js";
import "./WidgetFile.theme.js";
import "./WidgetGenericAutoComplete.theme.js";
import "./WidgetHtml.theme.js";
import "./WidgetHtmlLinkPanel.theme.js";
import "./WidgetImage.theme.js";
import "./WidgetJson.theme.js";
import "./WidgetLabel.theme.js";
import "./WidgetPreviewableTemplate.theme.js";
import "./WidgetReadOnly.theme.js";
import "./WidgetTemplateLegend.theme.js";
import "./WidgetTimeRangeField.theme.js";
import "./WidgetToggle.theme.js";
import "./WidgetUnmapped.theme.js";

export default {
    // ---------- Selection widgets ----------
    WidgetCheckbox: {},
    WidgetCombobox: {},
    WidgetDuration: {},
    WidgetToggle: {},
    // ---------- Date and time widgets ----------
    WidgetDateField: {},
    WidgetDateRangeField: {},
    WidgetTimeRangeField: {},
    // ---------- Fallback ----------
    WidgetUnmapped: {},
    // ---------- File and media widgets ----------
    WidgetFile: {},
    // ---------- Autocomplete widgets ----------
    WidgetGenericAutoComplete: {},
    // ---------- Rich content widgets ----------
    WidgetHtml: {},
    WidgetHtmlLinkPanel: {},
    WidgetImage: {},
    WidgetJson: {},
    // ---------- Read-only and labels ----------
    WidgetReadOnly: {},
    WidgetLabel: {},
    // ---------- Template widgets ----------
    WidgetPreviewableTemplate: {},
    WidgetTemplateLegend: {},
};
