<script setup>
import Combobox from "@vueda/controls/combobox/Combobox.vue";
import ComboboxAnchor from "@vueda/controls/combobox/ComboboxAnchor.vue";
import ComboboxEmpty from "@vueda/controls/combobox/ComboboxEmpty.vue";
import ComboboxGroup from "@vueda/controls/combobox/ComboboxGroup.vue";
import ComboboxInput from "@vueda/controls/combobox/ComboboxInput.vue";
import ComboboxItem from "@vueda/controls/combobox/ComboboxItem.vue";
import ComboboxItemIndicator from "@vueda/controls/combobox/ComboboxItemIndicator.vue";
import ComboboxList from "@vueda/controls/combobox/ComboboxList.vue";
import ComboboxTrigger from "@vueda/controls/combobox/ComboboxTrigger.vue";
import ComboboxViewport from "@vueda/controls/combobox/ComboboxViewport.vue";
import ComboboxVirtualizer from "@vueda/controls/combobox/ComboboxVirtualizer.vue";
import LinkModelView from "@vueda/navigation/link-model-view/LinkModelView.vue";
import "@vueda/theme/vueda-tailwind/widgets/WidgetCombobox.theme.js";
import { useComboboxFieldChoices } from "@vueda/use/useComboboxFieldChoices.js";
import { useComboboxSearch } from "@vueda/use/useComboboxSearch.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
import { choiceLabel, choiceValuesMatch, findChoice } from "@vueda/utils/choiceLabels.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { useFilter } from "reka-ui";
import { computed, inject } from "vue";

/**
 * A combobox widget supporting static options or API-backed search, single or multiple
 * selection, grouping, and read-only display. Replaces WidgetSearchableSelect,
 * WidgetAutoComplete, and WidgetMultiSelect.
 *
 * The widget has three modes, which it chooses when it mounts:
 *
 * - Field choices mode, for a relation field of a form. Give `fieldApp`, `fieldModel`, and `fieldName`. The options
 *   come from the field choices endpoint, so they follow the field's own queryset. The form passes these props to
 *   every relation field.
 * - Related model mode. Give `app` and `model`. The options come from the related model's `list` route. A field of a
 *   form uses this mode when it sets `relatedModelRoutes`, and a read-only combobox always uses it.
 * - Static mode. Give `options`.
 *
 * The `multiple` prop works in every mode.
 */
defineOptions({
    inheritAttrs: false,
});

const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    ...WIDGET_PROPS,
    /** Static option array. When provided, filtering is handled client-side via useFilter. */
    options: { type: Array, default: undefined },
    /** App label of the form's model (field choices mode). */
    fieldApp: { type: String, default: undefined },
    /** Name of the form's model (field choices mode). */
    fieldModel: { type: String, default: undefined },
    /** Name of the relation field whose options load (field choices mode). */
    fieldName: { type: String, default: undefined },
    /**
     * Whether the field choices endpoint searches the field's options (field choices mode). When false, the combobox
     * shows no search box. The form passes the value that model info reports for the field.
     */
    searchable: { type: Boolean, default: true },
    /**
     * Whether a form's relation field loads its options from the related model's routes instead of the field choices
     * endpoint. Set it through `widgetProps` in model config for a field that needs `modelFields`, `modelExpandFields`,
     * `modelOrdering`, or grouping. Its options then follow the related model's rules, not the field's. The field's
     * read-only label then comes from the same routes. Set it only for a primary key relation, because the options
     * of those routes hold primary keys.
     */
    relatedModelRoutes: { type: Boolean, default: false },
    /** Django app label for the model to search (API mode). */
    app: { type: String, default: undefined },
    /** Django model name (API mode). */
    model: { type: String, default: undefined },
    /** Additional field names to include in each API result (API mode). */
    modelFields: { type: Array, default: () => [] },
    /** Field names to expand in each API result (API mode). */
    modelExpandFields: { type: Array, default: () => [] },
    /** Default ordering for API results (API mode). */
    modelOrdering: { type: Array, default: () => [] },
    /** Whether multiple values can be selected. */
    multiple: { type: Boolean, default: false },
    /**
     * Field name on each option object to use as the displayed label. The default is `label` in static mode, which
     * matches the `{ label, value }` shape of model info choices. The default is `formatted_name` in API mode.
     */
    optionLabel: { type: String, default: undefined },
    /** Field name on each option object to use as the submitted value (static mode). */
    optionValue: { type: String, default: "value" },
    /** Field name on each resolved object to display when the combobox is closed (API mode). */
    selectedOptionLabel: { type: String, default: "formatted_name" },
    /** Whether the widget is in read-only mode. */
    readonly: { type: Boolean, default: false },
    /** Placeholder text shown when no value is selected. */
    placeholder: { type: String, default: undefined },
    /** Extra query parameters merged into every API request (field choices and API modes). */
    extraParams: { type: Object, default: () => ({}) },
    /** Function returning additional parameters from field dependency values (field choices and API modes). */
    getExtraParams: { type: Function, default: undefined },
    /** Whether to group API results by a field (API mode). */
    grouped: { type: Boolean, default: false },
    /** Field name to group results by (API mode). Requires `grouped: true`. */
    groupBy: { type: String, default: undefined },
});

const emit = defineEmits([...WIDGET_EMITS]);

/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldContext = inject(FieldContextSymbol, null);
const widgetContext = useWidget(props, emit);

// The mode is fixed when the widget mounts, because each mode loads its data through its own composable.
const isFieldChoicesMode =
    !!(props.fieldApp && props.fieldModel && props.fieldName) && !props.relatedModelRoutes && !props.readonly;
const isApiMode = computed(() => !isFieldChoicesMode && !!props.app && !!props.model);
// Whether the options come from the server, in either field choices mode or API mode.
const isRemoteMode = computed(() => isFieldChoicesMode || isApiMode.value);

const comboboxSearch = isFieldChoicesMode
    ? useComboboxFieldChoices(props, widgetContext)
    : useComboboxSearch(props, widgetContext);

// The options that hold `{label, value}` pairs, with the key of each option's value.
const valueOptions = computed(() =>
    isFieldChoicesMode
        ? { options: comboboxSearch.options, optionValue: comboboxSearch.optionValue }
        : { options: props.options, optionValue: props.optionValue },
);

// The key that holds each option's label in the current mode.
const labelKey = computed(() => (isRemoteMode.value ? comboboxSearch.optionLabel : (props.optionLabel ?? "label")));

// A choices endpoint sends every option value as a string, while a record holds a relation's
// primary key as a number. Reka matches a string option value to the bound value only by strict
// equality, so in static and field choices modes the control gets each bound value in its matching
// option's form.
const toOptionValue = (value) => {
    const { options, optionValue } = valueOptions.value;
    if (isApiMode.value || !options || value == null) {
        return value;
    }
    const option = findChoice(value, options, optionValue);
    return option ? option[optionValue] : value;
};

// A selected value that matches a value already bound, or the field's initial value, keeps that
// value's form. Writing the option's form over an equal value would mark the field as modified
// when the user changed nothing.
const toBoundValue = (value, boundValues) => {
    if (isApiMode.value || value == null) {
        return value;
    }
    const bound = boundValues.find((boundValue) => boundValue != null && choiceValuesMatch(value, boundValue));
    return bound === undefined ? value : bound;
};

// Normalise the bound value so multiple mode always has an array.
const effectiveValue = computed({
    get: () => {
        const value = widgetContext.state.combinedValue;
        if (props.multiple) {
            return Array.isArray(value) ? value.map(toOptionValue) : (value ?? []);
        }
        return toOptionValue(value);
    },
    set: (val) => {
        const asArray = (value) => (Array.isArray(value) ? value : [value]);
        const boundValues = asArray(widgetContext.state.combinedValue);
        boundValues.push(...asArray(widgetContext.state.initialValue));
        widgetContext.state.combinedValue = Array.isArray(val)
            ? val.map((value) => toBoundValue(value, boundValues))
            : toBoundValue(val, boundValues);
    },
});

const effectivePlaceholder = computed(
    () => props.placeholder ?? (isRemoteMode.value && props.model ? `Select a ${props.model}` : "Select an option"),
);

// Closed-state display label.
const closedStateLabel = computed(() => {
    const val = widgetContext.state.combinedValue;
    const isEmpty = val == null || val === "" || (Array.isArray(val) && val.length === 0);
    if (isEmpty) {
        return null;
    }

    if (props.multiple) {
        const count = Array.isArray(val) ? val.length : 1;
        if (!isRemoteMode.value && props.options) {
            const values = Array.isArray(val) ? val : [val];
            return values
                .map((v) =>
                    String(
                        choiceLabel(v, props.options, {
                            optionLabel: labelKey.value,
                            optionValue: props.optionValue,
                        }),
                    ),
                )
                .join(", ");
        }
        return count === 1 ? "1 item selected" : `${count} items selected`;
    }

    if (!isRemoteMode.value && props.options) {
        return String(choiceLabel(val, props.options, { optionLabel: labelKey.value, optionValue: props.optionValue }));
    }

    // A single remote value: use the label that the composable resolved.
    const label = comboboxSearch.singleSelectedLabel;
    return label && label !== "\u00A0" ? label : null;
});

// Options passed to the grouped item renderer (API mode only).
const displayOptions = computed(() => {
    if (isRemoteMode.value) {
        return comboboxSearch.options;
    }
    return props.options ?? [];
});

const { contains } = useFilter({ sensitivity: "base" });

// Filtered options for the virtualizer (non-grouped path).
// The virtualizer bypasses Reka UI's built-in filtering, so static mode
// options must be filtered manually.
const filteredDisplayOptions = computed(() => {
    if (isRemoteMode.value) {
        return comboboxSearch.options;
    }
    // Reka UI's ComboboxItem rejects an empty-string value (it is the sentinel for
    // "no selection"), so drop options that resolve to "" or null. In filter mode this
    // is the server's empty/placeholder choice (e.g. {label: "None", value: ""}); the
    // combobox already expresses "no selection" via its placeholder, so the option is
    // redundant as well as unrenderable.
    const opts = (props.options ?? []).filter((opt) => {
        const value = opt[props.optionValue];
        return value !== "" && value != null;
    });
    const q = comboboxSearch.query;
    if (!q) {
        return opts;
    }
    return opts.filter((opt) => {
        const label = opt[labelKey.value];
        return label != null && contains(String(label), q);
    });
});

// Reka UI's virtualizer treats each entry of its `options` as an item's value. When the list
// opens, it compares the entries with the model value to find the selected item and scroll to it.
// So the virtualizer gets the option values, and the item slot looks up each value's option.
const virtualOptionsByValue = computed(() => {
    const valueKey = isRemoteMode.value ? comboboxSearch.optionValue : props.optionValue;
    return new Map(filteredDisplayOptions.value.map((opt) => [opt[valueKey], opt]));
});
const virtualValues = computed(() => [...virtualOptionsByValue.value.keys()]);
const virtualOptionLabel = (value) => virtualOptionsByValue.value.get(value)?.[labelKey.value];

// Text content accessor for the virtualizer's type-ahead support.
const textContentFn = (value) => String(virtualOptionLabel(value) ?? "");

const emptyMessage = computed(() => {
    if (isRemoteMode.value) {
        return comboboxSearch.emptyMessage;
    }
    return comboboxSearch.query ? "No matching results." : "No options available.";
});

const isGrouped = computed(() => isApiMode.value && comboboxSearch.isGrouped);

// Field choices mode hides the search box for a field that the endpoint does not search.
const showSearchInput = computed(() => !isFieldChoicesMode || comboboxSearch.searchable);

const handleOpenChange = (open) => {
    if (open) {
        widgetContext.focus();
        comboboxSearch.onOpen();
    } else {
        widgetContext.blur();
        comboboxSearch.onClose();
    }
};

const theme = useTheme("WidgetCombobox", props);
const icon = useIcons("WidgetCombobox", props);
</script>
<template>
    <!-- TODO: theme.hideStyle requires a single themed root -->
    <template v-if="props.readonly">
        <LinkModelView
            v-if="isApiMode"
            :app="app"
            :label="comboboxSearch.singleSelectedLabel"
            :model="model"
            :pk="comboboxSearch.selectedLookupValue"
            :view="['update', 'read']"
        />
        <span v-else>{{ closedStateLabel }}</span>
    </template>
    <!-- Fields validate required values on submit; standalone widgets still need native validation. -->
    <Combobox
        v-else
        v-model="effectiveValue"
        v-bind="$attrs"
        :disabled="widgetContext.state.disabled"
        :multiple="props.multiple"
        :name="widgetContext.state.combinedName"
        :required="(!fieldContext || props.contextless) && widgetContext.state.required"
        :reset-search-term-on-select="false"
        :reset-search-term-on-blur="false"
        @update:open="handleOpenChange"
    >
        <ComboboxAnchor class="w-full">
            <ComboboxTrigger
                :id="fieldContext?.state.fieldId"
                :aria-invalid="widgetContext.state.validationState.invalid || undefined"
                :data-warning="widgetContext.state.validationState.warning || undefined"
                :aria-required="widgetContext.state.required || undefined"
                :class="theme('trigger')"
                data-qa="widget-combobox"
                @blur="widgetContext.blur"
                @focus="widgetContext.focus"
            >
                <span v-if="closedStateLabel">{{ closedStateLabel }}</span>
                <span v-else class="text-muted-foreground">{{ effectivePlaceholder }}</span>
                <component
                    :is="icon('caretDown').component"
                    v-if="icon('caretDown')"
                    v-bind="icon('caretDown').props"
                    aria-hidden="true"
                    class="opacity-50"
                />
            </ComboboxTrigger>
        </ComboboxAnchor>
        <ComboboxList class="w-[var(--reka-combobox-trigger-width)]">
            <ComboboxInput
                v-if="showSearchInput"
                v-model="comboboxSearch.query"
                :placeholder="isRemoteMode ? 'Type to search...' : 'Search...'"
            />
            <ComboboxViewport>
                <ComboboxEmpty>{{ emptyMessage }}</ComboboxEmpty>
                <template v-if="isGrouped">
                    <ComboboxGroup
                        v-for="group in displayOptions"
                        :key="group[comboboxSearch.groupByField]"
                        :heading="group[comboboxSearch.groupByField]"
                    >
                        <ComboboxItem
                            v-for="item in group.items"
                            :key="item[comboboxSearch.optionValue]"
                            :value="item[comboboxSearch.optionValue]"
                            :text-value="item[comboboxSearch.optionLabel]"
                        >
                            {{ item[comboboxSearch.optionLabel] }}
                            <ComboboxItemIndicator>
                                <component
                                    :is="icon('check').component"
                                    v-if="icon('check')"
                                    v-bind="icon('check').props"
                                    aria-hidden="true"
                                />
                            </ComboboxItemIndicator>
                        </ComboboxItem>
                    </ComboboxGroup>
                </template>
                <ComboboxVirtualizer
                    v-else
                    v-slot="{ option: value }"
                    :options="virtualValues"
                    :text-content="textContentFn"
                >
                    <ComboboxItem :value="value" :text-value="virtualOptionLabel(value)">
                        {{ virtualOptionLabel(value) }}
                        <ComboboxItemIndicator>
                            <component
                                :is="icon('check').component"
                                v-if="icon('check')"
                                v-bind="icon('check').props"
                                aria-hidden="true"
                            />
                        </ComboboxItemIndicator>
                    </ComboboxItem>
                </ComboboxVirtualizer>
            </ComboboxViewport>
        </ComboboxList>
    </Combobox>
</template>
