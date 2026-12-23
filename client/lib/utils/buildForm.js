/**
 * @module utils/buildForm
 * @description Builds and manages reactive form state, resolving field and widget components from configuration and
 *  props.
 */
import { assignReactiveObject } from "@arrai-innovations/reactive-helpers";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { mergeTheme } from "@vueda/use/useTheme.js";
import { defaultFieldMappings } from "@vueda/utils/fieldMappings.js";
import { availableFields, availableWidgets } from "@vueda/utils/formLookups.js";
import { getTypeMapping, isSerializerType } from "@vueda/utils/getTypeMapping.js";
import isEmpty from "lodash-es/isEmpty.js";
import isEqual from "lodash-es/isEqual.js";
import isObject from "lodash-es/isObject.js";
import isPlainObject from "lodash-es/isPlainObject.js";
import isSet from "lodash-es/isSet.js";
import mapValues from "lodash-es/mapValues.js";
import omit from "lodash-es/omit.js";
import { computed, effectScope, toRaw, toRef, unref, watch } from "vue";

/**
 * @typedef {object} StateRaw
 * @property {string[]} fields - The list of field names.
 * @property {({
 *     [fieldName: string]: import('@vueda/stores/storeModelInfo.js').FieldInfo
 * })} fieldDetails - Details of each field by name.
 */

/**
 * @typedef {object} PropsRaw
 * @property {string} app - The app label.
 * @property {string} model - The model name.
 * @property {string} view - The view name.
 */

/**
 * Functions for managing form configuration and updating reactive state.
 *
 * @typedef {object} BuildForm
 * @property {((
 *     configKey: string,
 *     configDetailKey?: string,
 *     propKey?: string,
 *     propDetailKey?: string,
 *     stateKey?: string,
 *     stateDetailKey?: string
 * ) => void)} setUpWatch - Set up a watch for a configuration key.
 * @property {(args: {
 *     [key: string]: any
 * }) => void} assignStateObjectsIfChanged - Assign state objects if they have changed.
 * @property {(
 *    (key: string, detailObject: import('@vueda/stores/storeModelInfo.js').FieldInfo, baseExpanded?: boolean,
 *    fieldName?: string) => import('vue').ComputedRef<import('vue').Component> )} setFieldComponent - Set the component
 *    for a field.
 * @property {(
 *     key: string,
 *     detailObject: import('@vueda/stores/storeModelInfo.js').FieldInfo,
 *     fieldName?: string
 * ) => import('vue').ComputedRef<object>} setFieldComponentProps - Set the component props for a field.
 * @property {(
 *     key: string,
 *     detailObject: import('@vueda/stores/storeModelInfo.js').FieldInfo,
 *     baseExpanded?: boolean,
 *     fieldName?: string
 * ) => import('vue').ComputedRef<import('vue').Component>} setWidgetComponent - Set the widget for a field.
 * @property {(
 *     key: string,
 *     detailObject: import('@vueda/stores/storeModelInfo.js').FieldInfo,
 *     isExpandedField?: boolean,
 *     field?: object,
 *     fieldName?: string
 * ) => import('vue').ComputedRef<object>} setWidgetComponentProps - Set the widget props for a field.
 */

/**
 * Resolve a configured component reference to a mountable component, the way every form
 * and filter field does. A function wraps a component reference (to keep it out of reactive
 * state) and is called for it; a string names an entry in `lookup`; anything else truthy is the
 * component itself. Throws when nothing resolves, naming the field and its app and model: an
 * absent reference, a name missing from `lookup`, or a function that returns no component.
 *
 * @param {import('vue').Component|string|(() => import('vue').Component)|null|undefined} candidate - The override or
 *  mapping value to resolve.
 * @param {{[name: string]: import('vue').Component}} lookup - The registry a string name is looked up in
 *  (`availableFields` or `availableWidgets`).
 * @param {{kind: "field"|"widget", fieldName: string, app?: string, model?: string}} context - What is being resolved,
 *  for the error message.
 * @returns {import('vue').Component} The resolved component.
 */
export function resolveComponent(candidate, lookup, { kind, fieldName, app, model }) {
    const where = `for field "${fieldName}" in app "${app}" model "${model}"`;
    if (typeof candidate === "function") {
        const wrapped = candidate();
        if (!wrapped) {
            throw new Error(`No ${kind} component returned by the function configured ${where}`);
        }
        return wrapped;
    }
    if (typeof candidate === "string") {
        const named = lookup[candidate];
        if (!named) {
            throw new Error(`No ${kind} component named "${candidate}" ${where}`);
        }
        return named;
    }
    if (!candidate) {
        throw new Error(`No ${kind} component found ${where}`);
    }
    return toRaw(candidate);
}

/**
 * Unwraps the refs inside a value from `fieldProps`, `widgetProps`, or `themeOverride`. It copies arrays and plain
 * objects. It returns any other object as it is, so a class instance such as a `CalendarDate` keeps its methods.
 *
 * @param {any} value - The value, or a ref to it.
 * @returns {any} The value without refs.
 */
function unwrapRefs(value) {
    const unwrapped = unref(value);
    if (Array.isArray(unwrapped)) {
        return unwrapped.map(unwrapRefs);
    }
    return isPlainObject(unwrapped) ? mapValues(unwrapped, unwrapRefs) : unwrapped;
}

/**
 * Builds the form configuration by setting up state management for fields, components, and widgets.
 *
 * @param {import('vue').UnwrapNestedRefs<PropsRaw>} props - The reactive props object containing form metadata.
 * @param {import('vue').UnwrapNestedRefs<StateRaw>} state - The target reactive object to manage for form state.
 * @param {(field: import('@vueda/stores/storeModelInfo.js').FieldInfo) => import('vue').Component} getFieldComponent -
 *  Function to retrieve the component for a given field.
 * @param {(field: import('@vueda/stores/storeModelInfo.js').FieldInfo) => object} getFieldProps - Function to retrieve
 *  field-specific properties.
 * @param {(field: import('@vueda/stores/storeModelInfo.js').FieldInfo) => import('vue').Component} getWidgetComponent -
 *  Function to retrieve the widget for a given field.
 * @param {(field: import('@vueda/stores/storeModelInfo.js').FieldInfo) => object} getWidgetProps - Function to retrieve
 *  widget-specific properties.
 * @returns {BuildForm} Functions for managing form configuration and updating reactive state.
 */
export function buildForm(props, state, getFieldComponent, getFieldProps, getWidgetComponent, getWidgetProps) {
    const modelConfig = useModelConfig(toRef(props, "app"), toRef(props, "model"), toRef(props, "view"));
    const es = effectScope();

    const assignStateObjectsIfChanged = (args) => {
        for (const key in args) {
            if (!isEqual(state[key], args[key])) {
                if (isSet(args[key])) {
                    state[key] = new Set(args[key]);
                } else {
                    assignReactiveObject(state[key], args[key]);
                }
            }
        }
    };

    function setUpWatch(
        configKey,
        configDetailKey = undefined,
        propKey = configKey,
        propDetailKey = configDetailKey,
        stateKey = propKey,
        stateDetailKey = propDetailKey,
    ) {
        watch(
            [
                () => modelConfig.config[configKey],
                () => (configDetailKey ? modelConfig.config[configDetailKey] : undefined),
                toRef(props, propKey),
                toRef(props, propDetailKey),
            ],
            () => {
                if (configDetailKey && !Object.keys(modelConfig.config?.[configDetailKey] || {}).length) {
                    return;
                }
                // props has priority over config
                const desired = props[propKey] || modelConfig.config?.[configKey] || [];
                // details fields merge at the field property level
                const desiredDetails = {};
                if (configDetailKey) {
                    for (const d of desired) {
                        if (modelConfig.config?.[configDetailKey]?.[d] || props[propDetailKey]?.[d]) {
                            desiredDetails[d] = {
                                ...modelConfig.config?.[configDetailKey]?.[d],
                                ...props[propDetailKey]?.[d],
                            };
                        }
                    }
                    assignStateObjectsIfChanged({
                        [stateKey]: desired,
                        [stateDetailKey]: desiredDetails,
                    });
                } else {
                    assignStateObjectsIfChanged({
                        [stateKey]: desired,
                    });
                }
            },
            { immediate: true, deep: true },
        );
    }

    function setFieldComponent(key, detailObject, baseExpanded = false, fieldName = key) {
        let component;
        es.run(() => {
            component = computed(() => {
                if ((unwrapRefs(state.computedFields) || []).includes(fieldName)) {
                    return availableFields.FormField;
                }
                const customField =
                    props.fieldComponents?.[fieldName] ||
                    modelConfig?.config?.fieldComponents?.[fieldName] ||
                    (baseExpanded
                        ? detailObject.many
                            ? availableFields.FieldSetStackedInline
                            : availableFields.FieldSetSingularStackedInline
                        : getFieldComponent(detailObject));
                return resolveComponent(customField, availableFields, {
                    kind: "field",
                    fieldName,
                    app: props.app,
                    model: props.model,
                });
            });
        });
        return component;
    }

    function setFieldComponentProps(key, detailObject, fieldName = key) {
        let componentProps;
        es.run(() => {
            componentProps = computed(() => {
                const fieldLevelThemeOverride = getFieldLevelThemeOverride(fieldName);
                return {
                    // useFormModel resolves type, the fields don't care about the server type.
                    contextless: (unwrapRefs(state.computedFields) || []).includes(fieldName),
                    ...omit(detailObject, ["type"]),
                    ...getFieldProps(detailObject),
                    ...(props.view === "read" ? { orientation: "read" } : {}),
                    ...(unwrapRefs(modelConfig.config?.fieldProps?.[fieldName]) || {}),
                    ...(unwrapRefs(props.fieldProps?.[fieldName]) || {}),
                    themeOverride: fieldLevelThemeOverride,
                    name: key,
                    readOnly: getIsReadOnly(fieldName, detailObject.readOnly),
                };
            });
        });
        return componentProps;
    }

    function getIsReadOnly(fieldName, detailReadOnly = false) {
        const readOnlyProp = props.fieldProps?.[fieldName]?.readOnly;
        const modelConfigReadOnly = modelConfig.config?.fieldProps?.[fieldName]?.readOnly;

        const hasExplicitFalseOverride = readOnlyProp === false || modelConfigReadOnly === false;

        const rv =
            !hasExplicitFalseOverride &&
            (props.view === "read" ||
                (unwrapRefs(state.computedFields) || []).includes(fieldName) ||
                readOnlyProp === true ||
                modelConfigReadOnly === true ||
                detailReadOnly === true ||
                getIsParentReadOnly(fieldName));
        return rv;
    }

    // A dotted sub-field such as `lines.note` renders in the rows of the `lines` inline. When that
    // inline is read-only, its rows are read-only too, unless the sub-field sets `readOnly: false`.
    function getIsParentReadOnly(fieldName) {
        const dotIndex = fieldName.lastIndexOf(".");
        if (dotIndex === -1) {
            return false;
        }
        const parentName = fieldName.slice(0, dotIndex);
        const parentDetailReadOnly =
            state.fieldDetails?.[parentName]?.readOnly === true || state.expandDetails?.[parentName]?.readOnly === true;
        return getIsReadOnly(parentName, parentDetailReadOnly);
    }

    function setWidgetComponent(key, detailObject, baseExpanded = false, fieldName = key) {
        let widget;
        es.run(() => {
            widget = computed(() => {
                if (getIsReadOnly(fieldName, detailObject.readOnly)) {
                    // A field can render read-only without being read-only on the server (a
                    // whole ViewRead, a computed field, a read-only model config), so the
                    // per-type read-only widget resolves here as well as in getWidgetComponent.
                    return (
                        getTypeMapping(defaultFieldMappings, detailObject)?.readOnlyWidget ??
                        availableWidgets.WidgetReadOnly
                    );
                }
                if (baseExpanded) {
                    return null;
                }
                const customWidget =
                    props.widgetComponents?.[fieldName] ||
                    modelConfig?.config?.widgetComponents?.[fieldName] ||
                    getWidgetComponent(detailObject);
                return resolveComponent(customWidget, availableWidgets, {
                    kind: "widget",
                    fieldName,
                    app: props.app,
                    model: props.model,
                });
            });
        });

        return widget;
    }

    function setWidgetComponentProps(key, detailObject, isExpandedField = false, field = {}, fieldName = key) {
        let widget;
        es.run(() => {
            widget = computed(() => {
                const fieldLevelThemeOverride = getFieldLevelThemeOverride(fieldName, true);
                const readOnly = getIsReadOnly(fieldName, detailObject.readOnly);
                const readOnlyMapping = readOnly ? getTypeMapping(defaultFieldMappings, detailObject) : null;
                const baseProps = {
                    // A read-only widget takes its own display options; the edit widget's props
                    // (granularity, validation helpers) mean nothing to it.
                    ...(readOnlyMapping?.readOnlyWidget
                        ? readOnlyMapping.readOnlyWidgetProps
                        : getWidgetProps(detailObject)),
                    ...(unwrapRefs(modelConfig.config?.widgetProps?.[fieldName]) || {}),
                    ...(unwrapRefs(props.widgetProps?.[fieldName]) || {}),
                };
                // An editable boolean field without choices shows the word for its value beside the toggle. Its
                // display labels replace that word, as they do in the read view.
                const labelsBooleanValue = !detailObject.choices && isSerializerType(detailObject, "BooleanField");
                if (detailObject.displayChoices && (readOnly || labelsBooleanValue)) {
                    baseProps.options = detailObject.displayChoices;
                } else if (
                    detailObject.choices === true ||
                    (detailObject.choices === false && detailObject.labelsFromChoices === true)
                ) {
                    // A field with `choices: true` reads its options and labels from the field choices endpoint. A
                    // relation that the server marks read-only reports `labelsFromChoices` when the endpoint labels
                    // its values.
                    if (isExpandedField) {
                        const { expandDetail, expandFieldName } = field;
                        baseProps.fieldApp = expandDetail.appLabel;
                        baseProps.fieldModel = expandDetail.model;
                        baseProps.app = detailObject.appLabel;
                        baseProps.model = detailObject.model;
                        baseProps.fieldName = expandFieldName;
                    } else {
                        baseProps.fieldApp = props.app;
                        baseProps.fieldModel = props.model;
                        baseProps.app = detailObject.appLabel;
                        baseProps.model = detailObject.model;
                        baseProps.fieldName = fieldName;
                    }
                    if (readOnly) {
                        baseProps.opensRelatedRow = detailObject.opensRelatedRow === true;
                    } else if (detailObject.searchable !== undefined) {
                        baseProps.searchable = detailObject.searchable;
                    }
                } else {
                    baseProps.options = detailObject.choices;
                }
                baseProps.themeOverride = fieldLevelThemeOverride;
                baseProps.readOnly = readOnly;
                return baseProps;
            });
        });
        return widget;
    }

    function getFieldLevelThemeOverride(fieldName, widgetOverride = false) {
        const formThemeOverride = unwrapRefs(props.themeOverride) || {};
        const modelFieldProps = unwrapRefs(modelConfig.config?.fieldProps?.[fieldName]) || {};
        const propFieldProps = unwrapRefs(props.fieldProps?.[fieldName]) || {};
        let modelWidgetProps = {};
        if (widgetOverride) {
            modelWidgetProps = unwrapRefs(modelConfig.config?.widgetProps?.[fieldName]) || {};
        }
        let propWidgetProps = {};
        if (widgetOverride) {
            propWidgetProps = unwrapRefs(props.widgetProps?.[fieldName]) || {};
        }

        const modelFieldThemeOverride = unwrapRefs(modelFieldProps.themeOverride) || {};
        const propFieldThemeOverride = unwrapRefs(propFieldProps.themeOverride) || {};
        let modelWidgetThemeOverride = {};
        if (widgetOverride) {
            modelWidgetThemeOverride = unwrapRefs(modelWidgetProps.themeOverride) || {};
        }
        let propWidgetThemeOverride = {};
        if (widgetOverride) {
            propWidgetThemeOverride = unwrapRefs(propWidgetProps.themeOverride) || {};
        }

        const themeOverride = mergeTheme(
            {},
            formThemeOverride,
            modelFieldThemeOverride,
            propFieldThemeOverride,
            modelWidgetThemeOverride,
            propWidgetThemeOverride,
            (objValue, srcValue, _key, _object, _source, stack) => {
                // merge component, slot, and property level, but clobber below that
                if (stack.size < 3) {
                    // use default behavior for this level
                    return undefined;
                }
                if (isObject(objValue) && isObject(srcValue)) {
                    return {
                        ...objValue,
                        ...srcValue,
                    };
                }
                if (Array.isArray(objValue) && Array.isArray(srcValue)) {
                    return [...objValue, ...srcValue];
                }
                return undefined;
            },
        );
        return isEmpty(themeOverride) ? undefined : themeOverride;
    }

    return {
        assignStateObjectsIfChanged,
        setFieldComponent,
        setFieldComponentProps,
        setUpWatch,
        setWidgetComponent,
        setWidgetComponentProps,
    };
}
