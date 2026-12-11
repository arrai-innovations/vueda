/**
 * @module use/useComboboxFieldChoices
 * @description Manages state and data-fetching for a combobox that loads a form field's options from the field
 * choices endpoint. Supports debounced search, extra query parameters, and the label of a saved value.
 */
import { deepUnref, loadingCombine, useList } from "@arrai-innovations/reactive-helpers";
import { storeModelChoices } from "@vueda/stores/storeModelChoices.js";
import { PAGE_PARAM, PAGE_SIZE_PARAM, SEARCH_PARAM } from "@vueda/utils/constants.js";
import { allPagePaginatedListCrudAdaptor } from "@vueda/utils/listCrud.js";
import { getModelChoicesUrl } from "@vueda/utils/urls.js";
import debounce from "lodash-es/debounce.js";
import isEqual from "lodash-es/isEqual.js";
import { computed, reactive, readonly, ref, watch } from "vue";

/**
 * The fields that the related-model props warning has named, keyed by app, model, and field name, so each field logs
 * it once.
 *
 * @type {Set<string>}
 * @private
 */
const warnedFields = new Set();

/**
 * Log a console warning, once per field, for each related-model prop that a field in field choices mode sets.
 *
 * `modelFields`, `modelExpandFields`, `modelOrdering`, `grouped`, and `groupBy` read columns of the related model. The
 * field choices endpoint returns only `{label, value}`, so field choices mode ignores them.
 *
 * @param {ComboboxFieldChoicesProps} props - The combobox props.
 * @returns {void}
 * @private
 */
function warnAboutRelatedModelProps(props) {
    const ignored = [
        props.modelFields?.length && "modelFields",
        props.modelExpandFields?.length && "modelExpandFields",
        props.modelOrdering?.length && "modelOrdering",
        props.grouped && "grouped",
        props.groupBy && "groupBy",
    ].filter(Boolean);
    const fieldKey = `${props.fieldApp}.${props.fieldModel}.${props.fieldName}`;
    if (!ignored.length || warnedFields.has(fieldKey)) {
        return;
    }
    warnedFields.add(fieldKey);
    console.warn(
        `WidgetCombobox ignores ${ignored.join(", ")} for ${fieldKey}, because it loads the field's options from the ` +
            "field choices endpoint, which returns only labels and values. To use them, set relatedModelRoutes: true " +
            "in the field's widgetProps. The options then follow the related model's routes.",
    );
}

/**
 * List every page of a field's options, without the options whose value is null or empty.
 *
 * The field choices endpoint sends a null value for a related row whose key is null, such as a row whose `slug_field`
 * is empty. No one can select such a row, because a null value means "no related row". The list keys each option by
 * its value and rejects an option without one, so the options are dropped before they reach it.
 *
 * @param {object} args - The arguments that `useList` passes to a list handler.
 * @param {(options: object[]) => void} args.pushObjects - Appends options to the list.
 * @returns {import('@arrai-innovations/reactive-helpers').CancellablePromise<void>} A cancellable promise.
 * @private
 */
function listSelectableOptions(args) {
    return allPagePaginatedListCrudAdaptor({
        ...args,
        pushObjects: (options) =>
            args.pushObjects(options.filter((option) => option.value != null && option.value !== "")),
    });
}

/**
 * @typedef {object} ComboboxFieldChoicesRawProps
 * @property {string} fieldApp - App label of the form's model.
 * @property {string} fieldModel - Name of the form's model.
 * @property {string} fieldName - Name of the relation field whose options load.
 * @property {boolean} searchable - Whether the field choices endpoint searches the field's options. Model info reports
 *  it for each relation field.
 * @property {string} [placeholder] - Placeholder text.
 * @property {{ [key: string]: unknown }} extraParams - Extra query parameters merged into every request.
 * @property {function} [getExtraParams] - Function returning additional parameters from dependency values.
 * @property {string[]} [modelFields] - Ignored in this mode. Logs a console warning when set.
 * @property {string[]} [modelExpandFields] - Ignored in this mode. Logs a console warning when set.
 * @property {string[]} [modelOrdering] - Ignored in this mode. Logs a console warning when set.
 * @property {boolean} [grouped] - Ignored in this mode. Logs a console warning when true.
 * @property {string} [groupBy] - Ignored in this mode. Logs a console warning when set.
 */

/**
 * @typedef {import('vue').UnwrapNestedRefs<ComboboxFieldChoicesRawProps>} ComboboxFieldChoicesProps
 */

/**
 * @typedef {object} ComboboxFieldChoicesRaw
 * @property {boolean} loading - Whether a fetch is in progress.
 * @property {readonly object[]} options - The loaded `{label, value}` options. An option whose value is null or empty
 *  is left out, because no one can select it.
 * @property {import('vue').ComputedRef<string>} optionLabel - The label field name, `label`.
 * @property {import('vue').ComputedRef<string>} optionValue - The value field name, `value`.
 * @property {import('vue').ComputedRef<string>} placeholder - Effective placeholder text.
 * @property {import('vue').Ref<string>} query - Search term; bind to ComboboxInput v-model.
 * @property {import('vue').ComputedRef<boolean>} searchable - Whether the combobox shows a search box.
 * @property {import('vue').ComputedRef<string>} singleSelectedLabel - Display label for a single selected value
 *  (closed state). A value that the user picked takes the label of its option. A saved value takes the label that the
 *  field choices endpoint returns for it. A value that matches no option shows as the value itself.
 * @property {import('vue').ComputedRef<string>} emptyMessage - Text shown when no options match.
 * @property {import('vue').ComputedRef<boolean>} isGrouped - Always false. Grouping reads columns of the related
 *  model, which the field choices endpoint does not return.
 * @property {import('vue').ComputedRef<undefined>} groupByField - Always undefined.
 * @property {function(): void} onOpen - Call when the combobox opens.
 * @property {function(): void} onClose - Call when the combobox closes.
 */

/**
 * @typedef {import('vue').Reactive<ComboboxFieldChoicesRaw>} ComboboxFieldChoices
 */

/**
 * Manages reactive state and data-fetching for a combobox that edits a relation field of a form.
 *
 * The options come from the field choices endpoint of the form's model, so they follow the field's own queryset. The
 * combobox loads every page of its options when it opens. A search term goes to the endpoint as `s` when the field is
 * searchable. `extraParams` and the output of `getExtraParams` go with every request, so the field's `get_queryset()`
 * can narrow its rows by them. The label of a saved value comes from `storeModelChoices.fetchChoiceLabels`.
 *
 * The props that read columns of the related model (`modelFields`, `modelExpandFields`, `modelOrdering`, `grouped`,
 * and `groupBy`) do nothing here. A field that sets one logs a console warning once.
 *
 * @param {ComboboxFieldChoicesProps} props - Component props that name the field and configure its search.
 * @param {import('@vueda/use/useWidget.js').WidgetContext} widgetContext - The widget context.
 * @returns {ComboboxFieldChoices} Reactive state.
 */
export function useComboboxFieldChoices(props, widgetContext) {
    warnAboutRelatedModelProps(props);
    const choicesStore = storeModelChoices();
    const isOpen = ref(false);
    const query = ref("");
    const bouncedQuery = ref("");
    const labelRequests = ref(0);
    // Labels of values that the user picked from the loaded options, keyed by the value as a string. They keep the
    // closed combobox labelled after a new search or new extra parameters clear the options.
    const pickedLabels = reactive({});

    const singleValue = computed(() => {
        const value = widgetContext.state.combinedValue;
        if (Array.isArray(value) || value == null || value === "") {
            return undefined;
        }
        return value;
    });

    const singleSelectedLabel = computed(() => {
        const value = singleValue.value;
        if (value === undefined) {
            return "\u00A0";
        }
        const label =
            pickedLabels[String(value)] ??
            choicesStore.getChoiceLabel(props.fieldApp, props.fieldModel, props.fieldName, value);
        if (label) {
            return label;
        }
        if (label === undefined && labelRequests.value > 0) {
            return "\u00A0";
        }
        return String(value);
    });

    const effectiveSearch = computed(() => {
        if (!props.searchable || !bouncedQuery.value) {
            return "";
        }
        // Avoid a search when the query still matches the label of the selected value.
        if (bouncedQuery.value === singleSelectedLabel.value) {
            return "";
        }
        return bouncedQuery.value;
    });

    const extraParams = computed(() => {
        const base = props.getExtraParams ? props.getExtraParams(widgetContext.state.dependencyValues) : {};
        return { ...base, ...props.extraParams };
    });

    const criticalParams = computed(() => ({
        ...(effectiveSearch.value ? { [SEARCH_PARAM]: effectiveSearch.value } : {}),
        ...extraParams.value,
    }));

    const fullParams = computed(() => ({
        ...criticalParams.value,
        [PAGE_PARAM]: 1,
        [PAGE_SIZE_PARAM]: 200,
    }));

    const url = computed(() =>
        getModelChoicesUrl({ app: props.fieldApp, model: props.fieldModel, field: props.fieldName }),
    );

    const optionList = useList({
        props: reactive({
            target: reactive({ url }),
            pkKey: "value",
            params: fullParams,
            intendToList: isOpen,
        }),
        handlers: {
            list: listSelectableOptions,
        },
    });

    watch(
        () => [url.value, deepUnref(criticalParams)],
        (newParams, oldParams) => {
            if (!isEqual(newParams, oldParams)) {
                optionList.clearList();
            }
        },
        { deep: true },
    );

    const updateBouncedQuery = debounce(
        (val) => {
            if (bouncedQuery.value !== val) {
                bouncedQuery.value = val;
            }
        },
        500,
        { leading: true },
    );

    watch(query, updateBouncedQuery);

    const options = computed(() => {
        if (optionList.state.loading) {
            return readonly([]);
        }
        return readonly(deepUnref(optionList.state.objectsInOrder) || []);
    });

    // A value that matches a loaded option takes that option's label, with no request. Any other value asks the
    // field choices endpoint for its label.
    watch(
        () => [props.fieldApp, props.fieldModel, props.fieldName, singleValue.value],
        async ([app, model, field, value]) => {
            if (value === undefined) {
                return;
            }
            const loaded = (deepUnref(optionList.state.objectsInOrder) || []).find(
                (option) => String(option.value) === String(value),
            );
            if (loaded) {
                pickedLabels[String(value)] = loaded.label;
                return;
            }
            labelRequests.value += 1;
            try {
                await choicesStore.fetchChoiceLabels(app, model, field, [value]);
            } catch {
                // The closed combobox shows the value itself when its label cannot load.
            } finally {
                labelRequests.value -= 1;
            }
        },
        { immediate: true },
    );

    const emptyMessage = computed(() => {
        if (optionList.state.loading) {
            return "Loading...";
        }
        if (effectiveSearch.value) {
            return "No matching results.";
        }
        return "No options available.";
    });

    /** @type {ComboboxFieldChoices} */
    return reactive({
        loading: computed(() => loadingCombine(labelRequests.value > 0, optionList.state.loading)),
        options,
        optionLabel: computed(() => "label"),
        optionValue: computed(() => "value"),
        placeholder: computed(() => props.placeholder || "Select an option"),
        query,
        searchable: computed(() => !!props.searchable),
        singleSelectedLabel,
        emptyMessage,
        isGrouped: computed(() => false),
        groupByField: computed(() => undefined),
        onOpen: () => {
            isOpen.value = true;
        },
        onClose: () => {
            isOpen.value = false;
            updateBouncedQuery.cancel();
            bouncedQuery.value = "";
            query.value = "";
        },
    });
}
