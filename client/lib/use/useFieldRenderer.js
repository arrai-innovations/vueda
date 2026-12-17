/**
 * @module use/useFieldRenderer
 * @description Computes the resolved components, props, slot names, and theme for rendering a field and widget pair
 *  inside a FieldRenderer component.
 */
import { useError } from "@arrai-innovations/reactive-helpers";
import { mergeTheme } from "@vueda/use/useTheme.js";
import { getSentenceTitle } from "@vueda/utils/case.js";
import { getDeclaredPropNames, whenComponentLoaded } from "@vueda/utils/componentProps.js";
import { availableWidgets } from "@vueda/utils/formLookups.js";
import { toFlatValuePath } from "@vueda/utils/formValuePath.js";
import omit from "lodash-es/omit.js";
import pick from "lodash-es/pick.js";
import {
    computed,
    effectScope,
    markRaw,
    onErrorCaptured,
    onScopeDispose,
    shallowReadonly,
    shallowRef,
    toRaw,
    triggerRef,
    unref,
    watch,
} from "vue";

/**
 * @typedef {object} FieldRendererProps
 * @property {string} formModelName - The fully-qualified name of the field in the form model.
 * @property {import('@vueda/use/useFormModel.js').UseFormModelState} formModel - The reactive form model instance.
 * @property {{ [key: string]: unknown }} [objectGridFieldSlotProps] - Slot props passed from an ObjectGrid when
 *  rendering inline. The renderer reads `rowIndex` for the field's value path and `value` for its model value. It
 *  passes another key to the field or the widget only when that component declares the key as a prop.
 * @property {{ [key: string]: unknown }} [fieldsetStackedInlineProps] - Slot props used for stacked inline rendering.
 * @property {{ [key: string]: unknown }} [fieldProps] - Field props that win over `formModel.fieldProps[formModelName]`
 *  and attrs. Their `themeOverride` merges with the form model's instead of replacing it. Their `readOnly` is ignored.
 * @property {boolean} [hidden] - Whether to hide the widget from rendering.
 * @property {boolean} [hideLabel] - Overrides label visibility on the field component while retaining messages.
 * @property {boolean} isFilter - Whether to this was used with a filter model.
 */

/**
 * @typedef {object} FieldRendererRawInstance
 * @property {import('vue').ComputedRef<import('vue').ComponentInternalInstance>} fieldComponent - The field component.
 * @property {import('vue').ComputedRef<import('vue').ComponentInternalInstance>} widgetComponent - The widget
 *  component.
 * @property {import('vue').ComputedRef<string>} fieldSlotName - The field slot name.
 * @property {import('vue').ComputedRef<string>} widgetSlotName - The widget slot name.
 * @property {import('vue').ComputedRef<{ [key: string]: unknown }>} fieldProps - The field props.
 * @property {import('vue').ComputedRef<{ [key: string]: unknown }>} widgetProps - The widget props.
 * @property {import('vue').ComputedRef<{ [key: string]: unknown }>} fieldDetail - The field detail.
 * @property {import('vue').ComputedRef<string>} fieldValuePath - The field value path.
 * @property {import('vue').ComputedRef<string>} fieldDefaultSlotName - The field default slot name.
 * @property {import('vue').ComputedRef<string>} widgetDefaultSlotName - The widget default slot name.
 * @property {import('vue').ComputedRef<string[]>} remainingSlots - The remaining slots.
 * @property {import('vue').ComputedRef<Error|null>} error - The error that stopped this field rendering, or `null`.
 * @property {import('vue').ComputedRef<boolean>} errored - Whether this field failed to render.
 * @property {import('vue').ComputedRef<string>} renderFailureText - Phrase naming the field and widget that failed, for
 *  `ErrorDisplay`'s `whileText`.
 * @property {() => void} clearError - Clear a captured render error so the field retries.
 * @property {() => void} stop - A function to stop the effect scope.
 */

/**
 * A helper composable that computes the derived props and metadata needed to render a field & widget pair,
 *  via FieldRenderer.
 *
 * This composable abstracts out logic around:
 *  - Slot scoping (e.g. field(x), widget(y), default)
 *  - Widget and field component resolution
 *  - Prop merging across field context, object-grid slots, and attribute passthrough
 *  - Theme resolution for `themeOverride` values
 *  - Auto-naming the field input for context or standalone usage
 *
 * @param {FieldRendererProps} props - The props from the FieldRenderer component.
 * @param {{ [key: string]: any }} attrs - Raw `useAttrs()` output (e.g. class, id, etc.).
 * @param {import('vue').Slots} slots - Raw `useSlots()` output, for detecting scoped slot names.
 * @param {FieldContext | null} [fieldSetContext] - The injected field context if inside a fieldset; used to compute
 *  full path names.
 * @param {import('@vueda/use/useForm.js').FormContext | null} [formContext] - The injected form context, if any. While
 *  the field fails to render, it reports the failure there under the field's form path.
 * @returns {import('vue').Readonly<FieldRendererRawInstance>} - The reactive field renderer instance.
 */
export function useFieldRenderer(props, attrs, slots, fieldSetContext, formContext) {
    const es = effectScope();
    return es.run(() => {
        const relativeFieldName = computed(() =>
            !fieldSetContext
                ? props.formModelName
                : // Stripped against the fieldset's identity (`formModelName`), not its value path
                  // (`name`): a top-level fieldset's `name` is the flattened, lodash-safe form of that
                  // same identity (see `toFlatValuePath` below), and `formModelName` is never wrapped.
                  props.formModelName.replace(`${fieldSetContext.state.formModelName}.`, ""),
        );
        const fieldValuePath = computed(() => {
            if (!fieldSetContext) {
                // Outside a real fieldset, `formModelName` is a flat identity — a related filter or
                // an expand-flattened display field — not a nested substructure, even when it is
                // dotted. `useForm` addresses its value maps by lodash path, where a bare `.` means
                // nesting, so this has to reach it as one literal key instead.
                return toFlatValuePath(props.formModelName);
            } else {
                if (props.objectGridFieldSlotProps.rowIndex !== undefined) {
                    return `${fieldSetContext.state.name}[${props.objectGridFieldSlotProps.rowIndex}].${unref(relativeFieldName)}`;
                } else if (props.fieldsetStackedInlineProps.index !== undefined) {
                    return `${fieldSetContext.state.name}[${props.fieldsetStackedInlineProps.index}].${unref(relativeFieldName)}`;
                }
            }
            return `${fieldSetContext.state.name}.${unref(relativeFieldName)}`;
        });
        const fieldSlotName = computed(() => `${props.isFilter ? "filter-" : ""}field(${props.formModelName})`);
        const fieldDefaultSlotName = computed(() => `${unref(fieldSlotName)}default`);
        const widgetSlotName = computed(() => `${props.isFilter ? "filter-" : ""}widget(${props.formModelName})`);
        const widgetDefaultSlotName = computed(() => `${unref(widgetSlotName)}default`);
        const knownSlots = computed(() => [
            unref(fieldSlotName),
            unref(fieldDefaultSlotName),
            unref(widgetSlotName),
            unref(widgetDefaultSlotName),
            "default",
        ]);
        const remainingSlots = computed(() =>
            Object.keys(slots).filter((slotName) => !unref(knownSlots).includes(slotName)),
        );
        // Component resolution happens in the consuming component's own render, where onErrorCaptured
        // cannot reach it, so the throw has to be caught here rather than by the boundary below.
        const resolution = computed(() => {
            try {
                return {
                    field: markRaw(toRaw(props.formModel.fieldComponents[props.formModelName])),
                    widget: markRaw(
                        toRaw(props.formModel.widgetComponents[props.formModelName] ?? availableWidgets.WidgetUnmapped),
                    ),
                    error: null,
                };
            } catch (e) {
                return { field: null, widget: null, error: e };
            }
        });
        // Errors thrown while a resolved field or widget sets up or renders. Those are descendants of
        // the consuming component, so a boundary does reach them.
        const captured = useError();
        onErrorCaptured((e) => {
            captured.setError(e);
            // Contain the failure: the surrounding form keeps rendering.
            return false;
        });
        // A configuration change that resolves different components clears a stale capture, so a
        // field fixed upstream renders again instead of staying broken.
        watch(resolution, () => captured.clearError());

        const fieldComponent = computed(() => unref(resolution).field);
        const widgetComponent = computed(() => unref(resolution).widget);
        const error = computed(() => unref(resolution).error ?? unref(captured.error));
        const errored = computed(() => Boolean(unref(error)));
        const renderFailureText = computed(() => {
            const widget = unref(resolution).widget;
            const widgetName = widget?.name || widget?.__name;
            const field = `rendering the "${props.formModelName}" field`;
            return widgetName ? `${field} with ${widgetName}` : field;
        });
        // An async field or widget declares no props until it loads. Recompute the cell context that
        // each one receives once it has loaded, so a component that declares a cell key gets it.
        const asyncLoaded = shallowRef(0);
        watch(
            resolution,
            ({ field, widget }) => {
                for (const component of [field, widget]) {
                    whenComponentLoaded(component)?.then(() => triggerRef(asyncLoaded));
                }
            },
            { immediate: true },
        );
        /**
         * The keys of the grid cell context that a component declares as props. Undeclared keys would
         * render as attributes on the component's root element.
         *
         * @param {import('vue').Component|null} component
         * @returns {{ [key: string]: unknown }}
         */
        const cellContextFor = (component) => {
            unref(asyncLoaded);
            const cellContext = omit(props.objectGridFieldSlotProps, ["value"]);
            const declared = getDeclaredPropNames(component);
            return declared ? pick(cellContext, [...declared]) : cellContext;
        };
        const fieldDetail = computed(() =>
            props.isFilter
                ? props.formModel.filterableDetails[props.formModelName]
                : props.formModel.fieldDetails[props.formModelName],
        );
        const computedHidden = computed(() => {
            if (props.hidden !== undefined) {
                return props.hidden;
            }
            return !!fieldSetContext;
        });
        // The renderer's own `fieldProps` prop is the most specific source, so it wins over the form
        // model's entry and attrs. It cannot set `readOnly`, which the form model resolves from every
        // configuration layer. The keys that the renderer computes below still win over all of them.
        const fieldProps = computed(() => ({
            ...cellContextFor(unref(fieldComponent)),
            ...omit(props.formModel.fieldProps[props.formModelName], ["themeOverride"]),
            ...omit(attrs, ["class"]),
            ...omit(props.fieldProps, ["themeOverride", "readOnly"]),
            name: unref(fieldValuePath),
            formModelName: props.formModelName,
            modelValue: props.objectGridFieldSlotProps?.value,
            hidden: computedHidden.value,
            ...(props.hideLabel !== undefined ? { hideLabel: props.hideLabel } : {}),
            themeOverride: mergeTheme(
                props.formModel.fieldProps[props.formModelName]?.themeOverride,
                props.fieldProps?.themeOverride,
                props.themeOverride,
            ),
        }));
        const widgetProps = computed(() => ({
            ...cellContextFor(unref(widgetComponent)),
            ...omit(props.formModel.widgetProps[props.formModelName], ["themeOverride"]),
            ...omit(attrs, ["class"]),
            ...props.widgetProps,
            themeOverride: mergeTheme(
                props.formModel.fieldProps[props.formModelName]?.themeOverride,
                props.fieldProps?.themeOverride,
                props.formModel.widgetProps[props.formModelName]?.themeOverride,
                props.themeOverride,
            ),
        }));
        // A failed field never mounts its field component, so `useField` registers no label for it.
        // Read the label from the same configuration that field component would have received.
        const renderFailureLabel = computed(
            () => unref(fieldProps)?.label || unref(fieldDetail)?.label || getSentenceTitle(props.formModelName),
        );
        // Report the failure to the form while the field is failed, so the form can name the fields
        // that did not render. A path change, such as a row moving up after a removal, moves the entry.
        let renderFailureId = null;
        const unregisterRenderFailure = () => {
            if (renderFailureId) {
                unref(formContext)?.unregisterRenderFailure(renderFailureId);
                renderFailureId = null;
            }
        };
        if (unref(formContext)) {
            watch(
                [errored, fieldValuePath],
                ([isErrored, path]) => {
                    unregisterRenderFailure();
                    if (isErrored) {
                        renderFailureId = unref(formContext).registerRenderFailure(path, () => ({
                            label: unref(renderFailureLabel),
                            error: unref(error),
                        }));
                    }
                },
                { immediate: true },
            );
            onScopeDispose(unregisterRenderFailure);
        }
        const slotsForPassing = computed(() => unref(remainingSlots).map((slotName) => [slotName, slots[slotName]]));
        return shallowReadonly({
            fieldComponent,
            widgetComponent,
            fieldSlotName,
            widgetSlotName,
            fieldProps,
            widgetProps,
            fieldDetail,
            slotsForPassing,
            fieldValuePath,
            fieldDefaultSlotName,
            widgetDefaultSlotName,
            remainingSlots,
            error,
            errored,
            renderFailureText,
            clearError: captured.clearError,
            stop: () => {
                es.stop();
            },
        });
    });
}
