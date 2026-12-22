/**
 * @module utils/fieldMappings
 * @description Default mappings from DRF serializer field types to Vue field components and widget components.
 */
import { availableFields, availableWidgets } from "@vueda/utils/formLookups.js";
import merge from "lodash-es/merge.js";
import omit from "lodash-es/omit.js";
import pick from "lodash-es/pick.js";

/**
 * Describes how a DRF serializer field type maps to a Vue field component and widget.
 *
 * @typedef {object} FieldMappingEntry
 * @property {import('vue').Component|null} [component] - The field component override. Only used by filterFieldMapping;
 *  defaultFieldMappings and choiceFieldMappings rely on FormField as the hardcoded default.
 * @property {import('vue').Component|null} widget - The widget component, or null if none.
 * @property {import('vue').Component} [readOnlyWidget] - The widget component used when the field renders read-only.
 *  Falls back to `WidgetReadOnly` when absent.
 * @property {object} [readOnlyWidgetProps] - Extra props forwarded to `readOnlyWidget`, used in place of `widgetProps`
 *  when the field renders read-only.
 * @property {object} [fieldProps] - Extra props forwarded to the field component.
 * @property {object} [widgetProps] - Extra props forwarded to the widget component.
 * @property {import('vue').Component} [manyComponent] - Component for many-field wrappers.
 * @property {import('vue').Component} [manyWidget] - Widget for many-field wrappers.
 * @property {object} [manyWidgetProps] - Extra props for the many-field widget.
 * @property {import('vue').Component} [boundaryComponent] - Component for range field boundaries.
 * @property {import('vue').Component} [boundaryWidget] - Widget for range field boundaries.
 * @property {object} [boundaryFieldProps] - Extra props forwarded to the range boundary field component.
 * @property {object} [boundaryWidgetProps] - Extra props for the range boundary widget.
 * @property {boolean} [default] - Whether this is the default mapping for its serializer field type.
 */

/** @type {{[fieldType: string]: {[componentVariant: string]: FieldMappingEntry}}} */
export const defaultFieldMappings = {
    BooleanField: {
        BooleanField: {
            widget: availableWidgets.WidgetToggle,
            readOnlyWidget: availableWidgets.WidgetBooleanReadOnly,
            default: true,
        },
    },
    CharField: {
        CharField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { validation: "text" },
            default: true,
        },
        TextField: {
            widget: availableWidgets.WidgetTextTextarea,
            fieldProps: { validation: "text" },
        },
        // django-phonenumber-field's model field. Its serializer field subclasses CharField, so a field declared
        // with that serializer field also reaches this entry through its serializer ancestors.
        PhoneNumberField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { validation: "text" },
            widgetProps: { type: "tel" },
        },
    },
    CompositePrimaryKeyField: {
        CompositePrimaryKey: {
            widget: availableWidgets.WidgetReadOnly,
            default: true,
        },
    },
    DateField: {
        DateField: {
            widget: availableWidgets.WidgetDateField,
            fieldProps: { validation: "date" },
            // Read-only display options mirror the `columnProps` that
            // columnMappings gives ColumnDateTime, so a read view and a list
            // format the same field identically.
            readOnlyWidget: availableWidgets.WidgetDateTimeReadOnly,
            readOnlyWidgetProps: { showTime: false },
            default: true,
        },
    },
    DateTimeField: {
        DateTimeField: {
            widget: availableWidgets.WidgetDateField,
            fieldProps: { validation: "datetime" },
            widgetProps: { granularity: "minute" },
            readOnlyWidget: availableWidgets.WidgetDateTimeReadOnly,
            readOnlyWidgetProps: { showTime: true },
            default: true,
        },
    },
    DecimalField: {
        // The form passes the field's `decimal_places` to the decimal input as `decimalPlaces`. The read-only entry
        // keeps that prop off the read-only widget.
        DecimalField: {
            widget: availableWidgets.WidgetDecimalInput,
            fieldProps: { validation: "decimal" },
            readOnlyWidget: availableWidgets.WidgetReadOnly,
            default: true,
        },
        PositiveDecimalField: {
            widget: availableWidgets.WidgetDecimalInput,
            fieldProps: { validation: "decimal" },
            readOnlyWidget: availableWidgets.WidgetReadOnly,
        },
    },
    DurationSecondsField: {
        DurationField: {
            widget: availableWidgets.WidgetDuration,
            widgetProps: { seconds: true },
            // DurationDisplay reads a number as seconds and a string as Django's
            // duration format, so both duration types share one read-only widget.
            readOnlyWidget: availableWidgets.WidgetDurationReadOnly,
            default: true,
        },
    },
    DurationField: {
        DurationField: {
            widget: availableWidgets.WidgetDuration,
            readOnlyWidget: availableWidgets.WidgetDurationReadOnly,
            default: true,
        },
    },
    // A serializer EmailField or URLField can sit over a model CharField or TextField, so the
    // mapping covers those model types as well as its own.
    EmailField: {
        EmailField: {
            widget: availableWidgets.WidgetTextInput,
            widgetProps: { type: "email" },
            readOnlyWidget: availableWidgets.WidgetEmailReadOnly,
            default: true,
        },
        CharField: {
            widget: availableWidgets.WidgetTextInput,
            widgetProps: { type: "email" },
            readOnlyWidget: availableWidgets.WidgetEmailReadOnly,
        },
        TextField: {
            widget: availableWidgets.WidgetTextInput,
            widgetProps: { type: "email" },
            readOnlyWidget: availableWidgets.WidgetEmailReadOnly,
        },
    },
    FileField: {
        FileField: {
            widget: availableWidgets.WidgetFile,
            readOnlyWidget: availableWidgets.WidgetFileReadOnly,
            default: true,
        },
    },
    FloatField: {
        FloatField: {
            widget: availableWidgets.WidgetNumberInput,
            fieldProps: { validation: "numeric" },
            // Keep the typed fraction digits instead of snapping to whole numbers or rounding to three places.
            widgetProps: { stepSnapping: false, formatOptions: { maximumFractionDigits: 20, useGrouping: false } },
            // The read-only entry keeps those props off the read-only widget.
            readOnlyWidget: availableWidgets.WidgetReadOnly,
            default: true,
        },
    },
    ImageField: {
        ImageField: {
            widget: availableWidgets.WidgetImage,
            readOnlyWidget: availableWidgets.WidgetFileReadOnly,
            default: true,
        },
    },
    IntegerField: {
        AutoField: {
            widget: availableWidgets.WidgetTextInput,
        },
        BigAutoField: {
            widget: availableWidgets.WidgetTextInput,
        },
        BigIntegerField: {
            widget: availableWidgets.WidgetNumberInput,
            fieldProps: { validation: "numeric" },
        },
        IntegerField: {
            widget: availableWidgets.WidgetNumberInput,
            fieldProps: { validation: "numeric" },
            default: true,
        },
        PositiveBigIntegerField: {
            widget: availableWidgets.WidgetNumberInput,
            fieldProps: { validation: "numeric" },
        },
        PositiveIntegerField: {
            widget: availableWidgets.WidgetNumberInput,
            fieldProps: { validation: "numeric" },
        },
        PositiveSmallIntegerField: {
            widget: availableWidgets.WidgetNumberInput,
            fieldProps: { validation: "numeric" },
        },
        SmallIntegerField: {
            widget: availableWidgets.WidgetNumberInput,
            fieldProps: { validation: "numeric" },
        },
    },
    IPAddressField: {
        IPAddressField: {
            widget: availableWidgets.WidgetUnmapped,
            default: true,
        },
        GenericIPAddressField: {
            widget: availableWidgets.WidgetUnmapped,
        },
    },
    JSONField: {
        JSONField: {
            widget: availableWidgets.WidgetJson,
            readOnlyWidget: availableWidgets.WidgetJsonReadOnly,
            default: true,
        },
    },
    RangeField: {
        DateRangeField: {
            widget: availableWidgets.WidgetDateRangeField,
            default: true,
        },
        DateTimeRangeField: {
            widget: availableWidgets.WidgetDateRangeField,
            widgetProps: { granularity: "minute" },
        },
        FloatRangeField: {
            widget: availableWidgets.WidgetNumberInput,
        },
        IntegerRangeField: {
            widget: availableWidgets.WidgetNumberInput,
        },
        TimeRangeField: {
            widget: availableWidgets.WidgetTimeRangeField,
        },
    },
    ManyRelatedField: {
        // A reverse foreign key, which a form shows read-only unless the view expands it as an inline. It has no edit
        // widget, because the server does not replace its rows from a list of primary keys.
        ForeignKey: {
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
        },
        ManyToManyField: {
            widget: availableWidgets.WidgetCombobox,
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
            widgetProps: { multiple: true },
            fieldProps: {
                shouldRequireFn: (value) => {
                    if (Array.isArray(value)) {
                        return value.length;
                    } else {
                        return value !== null && value !== undefined && Object.keys(value).length > 0;
                    }
                },
            },
            default: true,
        },
        ManyRelatedField: {
            widget: availableWidgets.WidgetCombobox,
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
            widgetProps: { multiple: true },
            fieldProps: {
                shouldRequireFn: (value) => {
                    if (Array.isArray(value)) {
                        return value.length;
                    } else {
                        return value !== null && value !== undefined && Object.keys(value).length > 0;
                    }
                },
            },
        },
    },
    ModelField: {
        GeneratedField: {
            CharField: {
                widget: availableWidgets.WidgetReadOnly,
                default: true,
            },
            FloatField: {
                widget: availableWidgets.WidgetReadOnly,
                fieldProps: { validation: "numeric" },
            },
            default: true,
        },
    },
    NullBooleanField: {
        NullBooleanField: {
            widget: availableWidgets.WidgetCheckbox,
            readOnlyWidget: availableWidgets.WidgetBooleanReadOnly,
            default: true,
        },
    },
    PrimaryKeyRelatedField: {
        ForeignKey: {
            widget: availableWidgets.WidgetCombobox,
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
            default: true,
        },
        OneToOneField: {
            widget: availableWidgets.WidgetCombobox,
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
        },
        RelatedField: {
            widget: availableWidgets.WidgetCombobox,
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
            widgetProps: { multiple: true },
        },
    },
    SlugRelatedField: {
        ForeignKey: {
            widget: availableWidgets.WidgetCombobox,
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
            fieldProps: { validation: "text" },
            default: true,
        },
        OneToOneField: {
            widget: availableWidgets.WidgetCombobox,
            readOnlyWidget: availableWidgets.WidgetModelReadOnly,
            fieldProps: { validation: "text" },
        },
    },
    SerializerField: {
        BinaryField: { widget: null, fieldProps: {}, default: true },
    },
    SerializerMethodField: {
        GenericForeignKey: {
            widget: availableWidgets.WidgetGenericAutoComplete,
            default: true,
        },
        GenericRelation: {
            widget: availableWidgets.WidgetGenericAutoComplete,
        },
    },
    SlugField: {
        SlugField: {
            widget: availableWidgets.WidgetTextInput,
            default: true,
        },
    },
    TimeField: {
        TimeField: {
            widget: availableWidgets.WidgetTimeField,
            fieldProps: { validation: "time" },
            // Time-only value: no date, and no relative or tooltip text, which
            // would reference "today" and mislead.
            readOnlyWidget: availableWidgets.WidgetDateTimeReadOnly,
            readOnlyWidgetProps: { format: "t", showRelative: false, showTooltip: false },
            default: true,
        },
    },
    TemplatedTextField: {
        CharField: {
            widget: availableWidgets.WidgetPreviewableTemplate,
            fieldProps: { validation: "text" },
            widgetProps: { type: "input" },
            default: true,
        },
        TextField: {
            widget: availableWidgets.WidgetPreviewableTemplate,
            fieldProps: { validation: "text" },
            widgetProps: {},
        },
    },
    TemplateTagsDataField: {
        JSONField: {
            widget: availableWidgets.WidgetTemplateLegend,
            default: true,
        },
    },

    URLField: {
        URLField: {
            widget: availableWidgets.WidgetTextInput,
            widgetProps: { type: "url" },
            readOnlyWidget: availableWidgets.WidgetUrlReadOnly,
            default: true,
        },
        CharField: {
            widget: availableWidgets.WidgetTextInput,
            widgetProps: { type: "url" },
            readOnlyWidget: availableWidgets.WidgetUrlReadOnly,
        },
        TextField: {
            widget: availableWidgets.WidgetTextInput,
            widgetProps: { type: "url" },
            readOnlyWidget: availableWidgets.WidgetUrlReadOnly,
        },
    },
    UUIDField: {
        UUIDField: {
            widget: availableWidgets.WidgetTextInput,
            widgetProps: { mask: "********-****-****-****-************" },
            default: true,
        },
    },
};
/** @type {{[fieldType: string]: {[componentVariant: string]: FieldMappingEntry}}} */
export const choiceFieldMappings = {
    BooleanField: {
        BooleanField: {
            widget: availableWidgets.WidgetRadioGroup,
            manyWidget: availableWidgets.WidgetRadioGroup,
            readOnlyWidget: availableWidgets.WidgetBooleanReadOnly,
            default: true,
        },
    },
    CharField: {
        CharField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
            default: true,
        },
        TextField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
    },
    ChoiceField: {
        BooleanField: {
            widget: availableWidgets.WidgetRadioGroup,
            manyWidget: availableWidgets.WidgetRadioGroup,
        },
        CharField: {
            widget: availableWidgets.WidgetSelectDropdown,
            fieldProps: { validation: "text" },
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
            default: true,
        },
        TextField: {
            widget: availableWidgets.WidgetSelectDropdown,
            fieldProps: { validation: "text" },
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
    },
    // The CharField and TextField entries match the CharField choice entries, for a serializer
    // EmailField or URLField over those model types.
    EmailField: {
        EmailField: { widget: availableWidgets.WidgetTextInput, widgetProps: { type: "email" }, default: true },
        CharField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
        TextField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
    },
    ManyRelatedField: {
        ManyToManyField: {
            widget: availableWidgets.WidgetCombobox,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
            default: true,
        },
        ManyRelatedField: {
            widget: availableWidgets.WidgetCombobox,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
    },
    NullBooleanField: {
        NullBooleanField: {
            widget: availableWidgets.WidgetCheckbox,
            default: true,
        },
    },
    PrimaryKeyRelatedField: {
        ForeignKey: { widget: availableWidgets.WidgetCombobox, default: true },
        OneToOneField: { widget: availableWidgets.WidgetCombobox },
        RelatedField: {
            widget: availableWidgets.WidgetCombobox,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
    },
    SerializerMethodField: {
        GenericForeignKey: {
            widget: availableWidgets.WidgetCombobox,
            manyWidget: availableWidgets.WidgetCombobox,
            default: true,
        },
        GenericRelation: {
            widget: availableWidgets.WidgetCombobox,
            manyWidget: availableWidgets.WidgetCombobox,
        },
    },
    SlugField: {
        SlugField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
            default: true,
        },
    },
    URLField: {
        URLField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
            default: true,
        },
        CharField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
        TextField: {
            widget: availableWidgets.WidgetSelectDropdown,
            manyWidget: availableWidgets.WidgetCombobox,
            manyWidgetProps: { multiple: true },
        },
    },
};
/** @type {{[fieldType: string]: {[componentVariant: string]: FieldMappingEntry}}} */
export const manyFieldMappings = {
    BooleanField: {
        BooleanField: {
            fieldProps: { manyComponent: availableFields.FormField },
            widget: availableWidgets.WidgetToggle,
            default: true,
        },
    },
    CharField: {
        CharField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
        TextField: {
            widget: availableWidgets.WidgetTextTextarea,
            fieldProps: { manyComponent: availableFields.FormField },
        },
    },
    DateField: {
        DateField: {
            widget: availableWidgets.WidgetDateField,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    DateTimeField: {
        DateTimeField: {
            widget: availableWidgets.WidgetDateField,
            fieldProps: { manyComponent: availableFields.FormField },
            widgetProps: { granularity: "minute" },
            default: true,
        },
    },
    DecimalField: {
        DecimalField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
        PositiveDecimalField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
        },
    },
    DurationSecondsField: {
        DurationField: {
            widget: availableWidgets.WidgetDuration,
            fieldProps: { manyComponent: availableFields.FormField },
            widgetProps: { seconds: true },
            default: true,
        },
    },
    DurationField: {
        DurationField: {
            widget: availableWidgets.WidgetDuration,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    EmailField: {
        EmailField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
        CharField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
        },
        TextField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
        },
    },
    FileField: {
        FileField: {
            widget: availableWidgets.WidgetFile,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    FloatField: {
        FloatField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    ImageField: {
        ImageField: {
            widget: availableWidgets.WidgetImage,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    IntegerField: {
        AutoField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
        BigAutoField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
        },
    },
    IntegerRangeField: {
        IntegerRangeField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FieldSetRange },
            default: true,
        },
    },
    IPAddressField: {
        IPAddressField: {
            widget: availableWidgets.WidgetUnmapped,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
        GenericIPAddressField: {
            widget: availableWidgets.WidgetUnmapped,
            fieldProps: { manyComponent: availableFields.FormField },
        },
    },
    JSONField: {
        JSONField: {
            widget: availableWidgets.WidgetJson,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    DateRangeField: {
        DateRangeField: {
            widget: availableWidgets.WidgetDateRangeField,
            fieldProps: { manyComponent: availableFields.FieldSetRange },
            default: true,
        },
    },
    NullBooleanField: {
        NullBooleanField: {
            widget: availableWidgets.WidgetCheckbox,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    SlugField: {
        SlugField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    TimeField: {
        TimeField: {
            widget: availableWidgets.WidgetTimeField,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
    TimeRangeField: {
        TimeRangeField: {
            widget: availableWidgets.WidgetTimeRangeField,
            fieldProps: { manyComponent: availableFields.FieldSetRange },
            default: true,
        },
    },
    URLField: {
        URLField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
        CharField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
        },
        TextField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
        },
    },
    UUIDField: {
        UUIDField: {
            widget: availableWidgets.WidgetTextInput,
            fieldProps: { manyComponent: availableFields.FormField },
            default: true,
        },
    },
};
// Keep fractional values instead of snapping to integers or rounding the display to three places.
const FILTER_NUMBER_WIDGET_PROPS = { stepSnapping: false, formatOptions: { maximumFractionDigits: 20 } };

/**
 * Field-to-component mappings for filter form fields, keyed by the filter type the server
 * reports as a filter's `typeFilter`. Every type here also has value handling in
 * {@link FilterFieldMappings}. `ChoiceField`, `TypedChoiceField`, and `MultipleChoiceField` render
 * the choices listed in the filter metadata. The `ModelChoice*` and `AllValues*` types render
 * `WidgetModel`, which fetches their choices from the filter choices endpoint.
 *
 * @type {{[fieldType: string]: FieldMappingEntry}}
 */
export const filterFieldMapping = {
    BooleanField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetToggle,
    },
    CharField: {
        component: availableFields.FormField,
        fieldProps: { validation: "text", hidden: true },
        widget: availableWidgets.WidgetTextInput,
    },
    ChoiceField: {
        component: availableFields.FormField,
        fieldProps: { validation: "text", hidden: true },
        widget: availableWidgets.WidgetSelectDropdown,
    },
    TypedChoiceField: {
        component: availableFields.FormField,
        fieldProps: { validation: "text", hidden: true },
        widget: availableWidgets.WidgetSelectDropdown,
    },
    MultipleChoiceField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetCombobox,
        widgetProps: { multiple: true, optionLabel: "label" },
    },
    NullBooleanField: {
        component: availableFields.FormField,
        fieldProps: { validation: "text", hidden: true },
        widget: availableWidgets.WidgetSelectDropdown,
    },
    ModelMultipleChoiceInField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetModel,
        widgetProps: { type: "multiSelect", isFilter: true },
    },
    ModelMultipleChoiceField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetModel,
        widgetProps: { type: "multiSelect", isFilter: true },
    },
    AllValuesChoiceField: {
        component: availableFields.FormField,
        fieldProps: { validation: "text", hidden: true },
        widget: availableWidgets.WidgetModel,
        widgetProps: { type: "select", isFilter: true },
    },
    AllValuesMultipleChoiceField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetModel,
        widgetProps: { type: "multiSelect", isFilter: true },
    },
    ModelChoiceInField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetModel,
        widgetProps: { type: "multiSelect", isFilter: true },
    },
    RangeField: {
        component: availableFields.FieldSetRange,
        fieldProps: { type: "number", isFilter: true },
        boundaryComponent: availableFields.FormField,
        boundaryFieldProps: { validation: "decimal" },
        boundaryWidget: availableWidgets.WidgetNumberInput,
        boundaryWidgetProps: FILTER_NUMBER_WIDGET_PROPS,
    },
    DateRangeField: {
        component: availableFields.FieldSetRange,
        fieldProps: {
            type: "date",
            isFilter: true,
        },
        boundaryWidget: availableWidgets.WidgetDateField,
        boundaryComponent: availableFields.FormField,
        boundaryFieldProps: { validation: "date" },
    },
    DateTimeRangeField: {
        component: availableFields.FieldSetRange,
        boundaryComponent: availableFields.FormField,
        boundaryFieldProps: { validation: "datetime" },
        boundaryWidget: availableWidgets.WidgetDateField,
        boundaryWidgetProps: { granularity: "minute" },
    },
    DateField: {
        component: availableFields.FormField,
        fieldProps: { validation: "date", hidden: true },
        widget: availableWidgets.WidgetDateField,
    },
    DateTimeField: {
        component: availableFields.FormField,
        fieldProps: { validation: "datetime", hidden: true },
        widget: availableWidgets.WidgetDateField,
        widgetProps: { granularity: "minute" },
    },
    IsoDateTimeField: {
        component: availableFields.FormField,
        fieldProps: { validation: "date", hidden: true },
        widget: availableWidgets.WidgetDateField,
        widgetProps: { granularity: "minute" },
    },
    TimeField: {
        component: availableFields.FormField,
        fieldProps: { validation: "time", hidden: true },
        widget: availableWidgets.WidgetTimeField,
    },
    DurationField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetDuration,
        widgetProps: { showDays: true, showHours: true, showMinutes: true },
    },
    ModelChoiceField: {
        component: availableFields.FormField,
        fieldProps: { validation: "text", hidden: true },
        widget: availableWidgets.WidgetModel,
        widgetProps: { type: "select", isFilter: true },
    },
    DecimalField: {
        component: availableFields.FormField,
        fieldProps: { validation: "decimal", hidden: true },
        widget: availableWidgets.WidgetNumberInput,
        widgetProps: FILTER_NUMBER_WIDGET_PROPS,
    },
    PositiveDecimalField: {
        component: availableFields.FormField,
        fieldProps: { validation: "decimal", hidden: true },
        widget: availableWidgets.WidgetNumberInput,
        widgetProps: { ...FILTER_NUMBER_WIDGET_PROPS, min: 0 },
    },
    FloatField: {
        component: availableFields.FormField,
        fieldProps: { validation: "decimal", hidden: true },
        widget: availableWidgets.WidgetNumberInput,
        widgetProps: FILTER_NUMBER_WIDGET_PROPS,
    },
    DecimalInField: {
        component: availableFields.FormField,
        fieldProps: { hidden: true },
        widget: availableWidgets.WidgetTagsInput,
        widgetProps: { numeric: true },
    },
};

/**
 * Merge custom field mappings into the default set used for forms.
 *
 * @param {{ [key: string]: unknown }} customMappings - Additional mappings keyed by field type.
 * @returns {typeof defaultFieldMappings} The updated default field mappings.
 * @example
 * ```js
 * import MyCustomField from '@/components/MyCustomField.vue';
 * import MyCustomWidget from '@/components/MyCustomWidget.vue';
 *
 * mergeDefaultFieldMappings({
 *     MyCustomField: {
 *         MyCustomField: { component: MyCustomField, widget: MyCustomWidget, default: true },
 *     },
 * });
 * ```
 */
export function mergeDefaultFieldMappings(customMappings) {
    return merge(defaultFieldMappings, customMappings);
}

/**
 * How a filter type's value behaves in the filter form, the URL, and the list request.
 *
 * @typedef {object} FilterValueMapping
 * @property {any} [initialValue] - The empty value the filter form starts from.
 * @property {boolean} [array] - Whether the filter carries a list of values.
 * @property {boolean} [range] - Whether the filter is a range rendered as two boundary inputs.
 * @property {boolean} [repeatedKey] - Whether the list request sends each of the filter's values under its
 *  own repeated query key, as Django's `SelectMultiple` widget reads them. Without it, an array value is
 *  sent as one comma-separated value, as django-filter's CSV-based `in` filters read it.
 */

/**
 * Per-filter-type value configuration: the empty/initial value a filter field
 * starts from, whether it is a range (suffix pair) or an array filter, and how
 * the list request encodes an array value. The live filter form
 * (`useFilterField`) and URL→filter restoration (`buildFilterFromQuery`) both
 * read it, so query values coerce the same way in each. {@link filterFieldMapping} holds the components for the same
 * types. A custom filter type registers its entry here through {@link mergeFilterFieldMapping}, alongside its
 * components.
 *
 * @type {{[typeFilter: string]: FilterValueMapping}}
 */
export const FilterFieldMappings = {
    DateRangeField: {
        range: true,
        initialValue: {
            start: null, // Default to start and end, being overridden by the suffixes
            end: null,
        },
    },
    CharField: {
        initialValue: "",
    },
    DateField: {
        initialValue: null,
    },
    DateTimeField: {
        initialValue: null,
    },
    IsoDateTimeField: {
        initialValue: null,
    },
    DecimalField: {
        initialValue: null,
    },
    PositiveDecimalField: {
        initialValue: null,
    },
    DecimalInField: {
        initialValue: [],
        array: true,
    },
    DurationField: {
        initialValue: null,
    },
    FloatField: {
        initialValue: null,
    },
    ChoiceField: {
        initialValue: null,
    },
    ModelMultipleChoiceInField: {
        initialValue: [],
        array: true,
    },
    ModelChoiceInField: {
        initialValue: [],
        array: true,
    },
    ModelChoiceField: {
        initialValue: null,
    },
    BooleanField: {
        initialValue: null,
    },
    DateTimeRangeField: {
        range: true,
        initialValue: {
            start: null,
            end: null,
        },
    },
    RangeField: {
        range: true,
        initialValue: {
            start: null,
            end: null,
        },
    },
    ModelMultipleChoiceField: {
        initialValue: [],
        array: true,
        repeatedKey: true,
    },
    MultipleChoiceField: {
        initialValue: [],
        array: true,
        repeatedKey: true,
    },
    AllValuesChoiceField: {
        initialValue: null,
    },
    AllValuesMultipleChoiceField: {
        initialValue: [],
        array: true,
        repeatedKey: true,
    },
    TimeField: {
        initialValue: null,
    },
    TypedChoiceField: {
        initialValue: null,
    },
    NullBooleanField: {
        initialValue: null,
    },
};

/**
 * A filter type's registration: the components that render its input, plus the
 * value handling the filter form and URL restoration need for it.
 *
 * @typedef {FieldMappingEntry & FilterValueMapping} FilterFieldMappingInput
 */

const FILTER_VALUE_MAPPING_KEYS = ["initialValue", "array", "range", "repeatedKey"];

/**
 * Register custom filter types, or adjust existing ones, for filter forms. Each
 * entry's components merge into {@link filterFieldMapping}; its `initialValue`,
 * `array`, `range`, and `repeatedKey` keys merge into the value table
 * ({@link FilterFieldMappings}). A filter type needs both to be
 * offered in a list's filter menu: the value table tells the form what an empty
 * or URL-restored value looks like, and the component table tells it what to
 * render.
 *
 * @param {{ [typeFilter: string]: FilterFieldMappingInput }} customMappings - Registrations keyed by filter type.
 * @returns {typeof filterFieldMapping} The updated filter field mappings.
 * @example
 * ```js
 * mergeFilterFieldMapping({
 *     MyCustomField: { component: MyCustomField, widget: MyCustomWidget, initialValue: null },
 * });
 * ```
 */
export function mergeFilterFieldMapping(customMappings) {
    const componentMappings = {};
    for (const [typeFilter, entry] of Object.entries(customMappings || {})) {
        const valueMapping = pick(entry, FILTER_VALUE_MAPPING_KEYS);
        if (Object.keys(valueMapping).length) {
            FilterFieldMappings[typeFilter] = { ...FilterFieldMappings[typeFilter], ...valueMapping };
        }
        componentMappings[typeFilter] = omit(entry, FILTER_VALUE_MAPPING_KEYS);
    }
    return merge(filterFieldMapping, componentMappings);
}

/**
 * Merge custom field mappings used for many-to-many selections.
 *
 * @param {{ [key: string]: unknown }} customMappings - Additional mappings keyed by field type.
 * @returns {typeof manyFieldMappings} The updated many-to-many field mappings.
 * @example
 * ```js
 * mergeManyFieldMappings({
 *     MyCustomField: {
 *         MyCustomField: { widget: MyCustomWidget, fieldProps: { manyComponent: MyCustomField }, default: true },
 *     },
 * });
 * ```
 */
export function mergeManyFieldMappings(customMappings) {
    return merge(manyFieldMappings, customMappings);
}
