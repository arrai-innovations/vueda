/**
 * @module use/useDetailView
 * @description Provides all reactive state and behaviour for a detail view that fetches and
 * displays a single model instance. Handles object fetching, title computation,
 * action and transition availability, error combination, and populating a form
 * initial-values object from the fetched data.
 *
 * Used directly by `DetailView.vue` and intended as a building block for custom
 * detail-view shells in consuming projects.
 *
 * @example Basic shell setup (update view)
 * ```vue
 * <script setup>
 * import { useDetailView } from "@vueda/use/useDetailView.js";
 * import { useForm } from "@vueda/use/useForm.js";
 * import { useObjectForm } from "@vueda/use/useObjectForm.js";
 * import { reactive, toRef } from "vue";
 *
 * const props = defineProps({ app: String, model: String, pk: String });
 * const formContextProps = reactive({ initialValues: {} });
 * const formContext = useForm(formContextProps);
 * const { modelConfig, instance, actions } = useDetailView(props, formContextProps.initialValues);
 * </script>
 * ```
 *
 * @example Wiring the page title
 * ```js
 * import { usePageTitle } from "@vueda/use/usePageTitle.js";
 *
 * // The layout's PageTitle shows a skeleton while the title is empty.
 * usePageTitle(() => ({ title: instance.titleStr, loading: instance.pageLoading }));
 * ```
 *
 * @example Wiring action buttons
 * ```html
 * <template v-for="actionName in actions.nonDetailActions" :key="actionName">
 *     <link-model-view :app="app" :model="model" :view="actionName" button />
 * </template>
 * <template v-for="actionName in actions.detailActions" :key="actionName">
 *     <link-model-view :app="app" :model="model" :pk="pk" :view="actionName" button />
 * </template>
 * <template v-for="transition in actions.availableTransitions" :key="transition">
 *     <link-model-view :app="app" :model="model" :pk="pk" :view="transition" button />
 * </template>
 * ```
 *
 * @example Wiring the form
 * ```vue
 * <script setup>
 * import { useFormLock } from "@vueda/use/useFormLock.js";
 * import { useTemplateRef } from "vue";
 *
 * // Locks the form from the state that disables the submit button.
 * const { attrs: formLockAttrs } = useFormLock({
 *     formElement: useTemplateRef("form"),
 *     locked: () => instance.formLocked,
 *     formContext,
 *     savedRows: () => objectForm.savedRows,
 * });
 * </script>
 * <template>
 *     <error-display
 *         :error="instance.combinedError"
 *         :errored="instance.combinedErrored"
 *         :while-text="instance.combinedWhileText"
 *     />
 *     <form ref="form" v-bind="formLockAttrs" :id="instance.formId" @submit.prevent="objectForm.submit">
 *         <form-model v-bind="instance.combinedFormProps" />
 *     </form>
 *     <!-- Required: resolves submit-time warning confirmations (HTTP 409); without it warned saves are cancelled. -->
 *     <form-confirm-dialog :controller="objectForm.confirmation" />
 * </template>
 * ```
 */
import { assignReactiveObject, loadingCombine, useObject } from "@arrai-innovations/reactive-helpers";
import { useFilteredActions } from "@vueda/use/useFilteredActions.js";
import { formModelExpand, pickViewFormModelProps, useFormModelProps } from "@vueda/use/useFormModelProps.js";
import { useIsActive } from "@vueda/use/useIsActive.js";
import { useLookupContext } from "@vueda/use/useLookupContext.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { useObject404 } from "@vueda/use/useObject404.js";
import { useObjectChangeNotice } from "@vueda/use/useObjectChangeNotice.js";
import { getActionName, unroutedActionNames } from "@vueda/utils/actionMap.js";
import { getSentenceTitle, getTransitionLabel } from "@vueda/utils/case.js";
import { EXPAND_PARAM, FIELDS_PARAM } from "@vueda/utils/constants.js";
import {
    comparableLookupValue,
    hasCustomLookupField,
    lookupFieldOf,
    lookupValueOf,
} from "@vueda/utils/lookupValues.js";
import { objectStreamsEnabled } from "@vueda/utils/objectStreams.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import cloneDeep from "lodash-es/cloneDeep.js";
import omit from "lodash-es/omit.js";
import { computed, inject, reactive, ref, shallowRef, toRef, watch } from "vue";

/**
 * @typedef {object} DetailViewOptions
 *
 * Required identification.
 * @property {string} app - Django app label that owns the model.
 * @property {string} model - Django model name.
 * @property {string} viewName - View identifier used to load model config and build the form ID (e.g. `"read"` or
 *  `"update"`).
 * @property {string} pk - Lookup value of the instance to fetch: the value of the model's lookup field (`lookupField`
 *  in model info).
 *
 * Optional data-fetching overrides.
 * @property {string[]} [fetchFields] - Field names to request from the API; overrides the model config default when
 *  non-empty.
 * @property {{ [key: string]: object }} [relatedObjectRules] - Rules for fetching related objects alongside the
 *  instance.
 * @property {{ [key: string]: object }} [calculatedObjectRules] - Rules for deriving calculated objects alongside the
 *  instance.
 *
 * Optional form overrides.
 * @property {object} [formProps] - Extra props for the FormModel component. They win over the model config's
 *  `formProps` and lose to the form props below. The `app`, `model`, and `view` keys are ignored, because the view sets
 *  them.
 * @property {string[]} [fields] - Field names that the form renders. Replaces the model config list.
 * @property {object} [fieldDetails] - Map of field paths to field detail overrides.
 * @property {string[]} [expand] - Relations that the form renders as inline fieldsets. Replaces the model config list.
 * @property {object} [expandDetails] - Map of expand paths to detail overrides.
 * @property {object} [fieldComponents] - Map of field paths to field component overrides.
 * @property {object} [widgetComponents] - Map of field paths to widget component overrides.
 * @property {object} [fieldProps] - Map of field paths to props for each field component.
 * @property {object} [widgetProps] - Map of field paths to props for each widget component.
 * @property {string} [formModelVariant] - Theme variant that the FormModel component receives as `variant`.
 * @property {string[]} [primaryActions] - Detail-level action names promoted to the filled hero CTA; defaults to
 *  `["update"]`.
 * @property {boolean} [noticeChanges] - For a view that holds unsaved edits, such as update. After
 *  `setupObjectStreams()`, the object subscription keeps the record current, the form keeps the values that it loaded,
 *  and the returned `changeNotice` reports the difference. `currentActionAvailable` reads the actions that the record
 *  allowed when the form took its values, with or without live updates.
 * @property {boolean} [subscribe] - For a view that shows no edits, such as read. After `setupObjectStreams()`, the
 *  view fetches the record again when the server reports a change, and the form values follow it. Without live updates,
 *  the option has no effect.
 *
 * Optional submit state (needed when the view has a submit button, e.g. update).
 * @property {{ state: { loading: boolean, submitErrored: boolean, error: Error|null } }} [objectForm] - The
 *  `useObjectForm` result; used to suppress re-fetching during submission and to surface submit errors.
 */

/**
 * @typedef {object} DetailViewInstanceGroup
 *
 * @property {boolean} validAndActive - True when the component is mounted and all required props are set and model
 *  config has loaded.
 * @property {string} titleStr - Formatted page title derived from the view name and model verbose name. Empty until the
 *  verbose name is known.
 * @property {boolean} pageLoading - Combined loading state (model config + instance fetch).
 * @property {boolean} formLocked - True while the form's save runs and while the view retrieves the record, including
 *  the retrieval after a save. Each retrieval resets the form to the retrieved values, so an edit made during it would
 *  be lost. A view locks its form and disables its submit button from this state.
 * @property {string} formId - Stable HTML `id` for the `<form>` element; use as `:id` on the form and `:form` on submit
 *  buttons.
 * @property {Error|null} combinedError - The first active error across prop validation, model config, instance fetch,
 *  and form submission; null when none.
 * @property {boolean} combinedErrored - True when `combinedError` is non-null.
 * @property {string} combinedWhileText - Human-readable description of the operation that produced `combinedError`;
 *  empty string when no error.
 * @property {object} combinedFormProps - Every prop for the FormModel component, from
 *  {@link module:use/useFormModelProps}. Bind it as the form's only prop source. A form prop that the options leave
 *  undefined keeps the model config value. When the object has calculated values, they join the merged `widgetProps`
 *  map.
 * @property {boolean} currentActionAvailable - Whether the fetched object's `available_actions` permits the current
 *  view's action. True (optimistic) until the object has loaded.
 * @property {string} recordName - The fetched object's `formatted_name`, which names the record in the view's header.
 *  Empty when the model has no formatted name, when the object has not loaded, or when the name is blank.
 * @property {boolean} recordNamePending - True while the model has a formatted name and the object that carries it is
 *  still loading. A view shows a skeleton in place of the name during this time.
 */

/**
 * @typedef {object} DetailViewActionsGroup
 *
 * @property {string[]} nonDetailActions - Action names that appear in the page-title button area (not detail-level, not
 *  the current view).
 * @property {string[]} detailActions - Action names that appear in the sticky bar alongside the submit button
 *  (detail-level, not the current view). The list leaves out actions that have no client route, such as
 *  `partial_update`, which the `update` route serves.
 * @property {string[]} availableTransitions - Workflow transition codes available for the current instance.
 * @property {{[code: string]: string}} transitionLabels - The button label for each code in `availableTransitions`: the
 *  transition's display name in sentence case. When a transition has no display name, its label is the code split into
 *  words in sentence case.
 * @property {Set<string>} primaryActions - Detail action names promoted to the filled hero CTA.
 */

/**
 * @typedef {object} DetailViewContext
 * @property {import('@vueda/use/useModelConfig.js').ModelConfigState} modelConfig - Model metadata and view config.
 * @property {import('@arrai-innovations/reactive-helpers').ObjectInstance} instanceObject - The `useObject` result;
 *  exposes `.state.object`, `.state.loading`, `.state.error`, `.state.relatedObjects`, `.state.calculatedObjects`, etc.
 * @property {import('vue').UnwrapNestedRefs<DetailViewInstanceGroup>} instance - Computed display state: title,
 *  loading, errors, and form wiring.
 * @property {import('vue').UnwrapNestedRefs<DetailViewActionsGroup>} actions - Available action and transition lists.
 * @property {import('@vueda/use/useObjectChangeNotice.js').ObjectChangeNotice} changeNotice - Whether someone else
 *  changed or deleted the record, and `reload`. Stays clear unless `noticeChanges` is set.
 */

/**
 * Extracts all reactive state and wiring for a detail view of a single model instance.
 * The caller owns the template; this composable owns object fetching, action availability,
 * error combination, and populating `formInitialValue` from the fetched object.
 *
 * Pass the component's `props` directly as `options` — the composable reads what it needs
 * via reactive property access. `formInitialValue` must be a reactive object (or a ref to
 * one); the composable watches the fetch and assigns the object data into it automatically.
 *
 * Theme, slot name resolution, `useSlots`, `defineEmits`, and `onMounted` event emission
 * are all caller responsibilities and are not handled by this composable.
 *
 * @param {DetailViewOptions} options
 * @param {import('vue').Ref<object> | object} formInitialValue - Reactive target populated with the fetched object data
 *  on each successful load.
 * @returns {DetailViewContext}
 */
export function useDetailView(options, formInitialValue) {
    if (!inject(LookupContextSymbol, null)) {
        useLookupContext();
    }

    const isActive = useIsActive();
    const modelConfig = useModelConfig(toRef(options, "app"), toRef(options, "model"), toRef(options, "viewName"));
    const filteredActions = useFilteredActions({ modelConfigInstance: modelConfig });

    const validAndActive = computed(
        () =>
            !!(
                isActive.value &&
                options.app &&
                options.model &&
                options.pk &&
                modelConfig.loading === false &&
                modelConfig.config?.fetchFields
            ),
    );

    const intendToRetrieve = computed(
        () => validAndActive.value && !options.objectForm?.state?.loading && !options.objectForm?.state?.submitErrored,
    );

    const capitalizedViewName = computed(() => getSentenceTitle(options.viewName));
    // Empty until the model's verbose name is known, so PageTitle shows a skeleton instead of a
    // guessed label. A skeleton that never resolves points at the missing model config.
    const titleStr = computed(() => {
        const verboseName = modelConfig.config?.verboseName;
        return verboseName ? `${capitalizedViewName.value} ${verboseName}` : "";
    });

    const fetchFields = computed(() =>
        options.fetchFields?.length ? options.fetchFields : modelConfig.config?.fetchFields,
    );
    const hasValidTransitions = computed(() => !!modelConfig.info?.fields?.valid_transitions);
    // The record name heading needs the object's formatted name even when the field list leaves it
    // out. VuedaSerializer marks its formatted_name field hidden, which keeps it out of the default
    // field lists, so most models need this. A model whose serializer drops the field has no entry
    // in the model info, and the request does not ask for one.
    const hasFormattedName = computed(() => !!modelConfig.info?.fields?.formatted_name);
    const addsFormattedName = computed(
        () => hasFormattedName.value && !(fetchFields.value || []).includes("formatted_name"),
    );

    const formModelProps = useFormModelProps({
        app: () => options.app,
        model: () => options.model,
        view: () => options.viewName,
        configFormProps: () => modelConfig.config.formProps,
        formProps: () => options.formProps,
        viewProps: () => pickViewFormModelProps(options),
    });

    // An object subscription names its record by primary key. For a model with a custom lookup field, that key is the
    // primary key of the held record once the record holds the route's lookup value. Lookup values are unique within a
    // model, and the view clears its record when the app or model changes, so a held record with the route's lookup
    // value is the route's record. Until that record loads, the key is undefined and the view does not subscribe. For
    // any other model, the route value is the primary key.
    /** @type {import('vue').ShallowRef<ReturnType<typeof useObject>|null>} */
    const heldInstance = shallowRef(null);
    const recordPrimaryKey = computed(() => {
        const info = modelConfig.info;
        if (!hasCustomLookupField(info)) {
            return options.pk;
        }
        const object = heldInstance.value?.state.object;
        const holdsRouteRecord =
            comparableLookupValue(lookupValueOf(info, object)) === comparableLookupValue(options.pk);
        return holdsRouteRecord ? object?.[info.pk ?? "id"] : undefined;
    });

    const instanceObjectProps = reactive({
        // `recordPk` reaches the object stream subscribe handler, which subscribes by it.
        target: {
            app: toRef(options, "app"),
            model: toRef(options, "model"),
            recordPk: recordPrimaryKey,
        },
        // The route's `pk` is the lookup value, so the object instance retrieves and saves through it.
        pkKey: computed(() => lookupFieldOf(modelConfig.info)),
        pk: toRef(options, "pk"),
        params: {
            [FIELDS_PARAM]: computed(() =>
                [
                    ...new Set([modelConfig.info?.pk ?? "id", lookupFieldOf(modelConfig.info)]),
                    fetchFields.value,
                    addsFormattedName.value ? "formatted_name" : null,
                    "available_actions",
                    hasValidTransitions.value ? "valid_transitions" : null,
                ].filter(Boolean),
            ),
            [EXPAND_PARAM]: computed(() => formModelExpand(formModelProps.value, modelConfig.config?.expand)),
        },
        intendToRetrieve,
        intendToSubscribe: computed(
            () =>
                (!!options.subscribe || !!options.noticeChanges) &&
                objectStreamsEnabled() &&
                validAndActive.value &&
                recordPrimaryKey.value != null,
        ),
        relatedObjectRules: toRef(options, "relatedObjectRules"),
        calculatedObjectRules: toRef(options, "calculatedObjectRules"),
    });

    const instanceObject = useObject({ props: instanceObjectProps });
    heldInstance.value = instanceObject;

    // A held record belongs to one model. When the route moves to another app or model, the view clears the record, so
    // the previous model's record never stands in for the next one while the next one loads.
    watch(
        () => [options.app, options.model],
        () => {
            instanceObject.clear();
        },
    );

    /**
     * The form values of a record. A formatted name fetched only for the header stays out, so the
     * form holds just the fields that the field list asked for.
     *
     * @param {object} object
     * @returns {object}
     */
    function formValuesOf(object) {
        return omit(
            cloneDeep(object),
            "available_actions",
            "valid_transitions",
            ...(addsFormattedName.value ? ["formatted_name"] : []),
        );
    }

    // The actions that the record allowed when the form took its values. A view that holds edits checks
    // its own action against these, so a pushed change never replaces the form while the user edits it.
    /** @type {import('vue').Ref<string[]|undefined>} */
    const baselineAvailableActions = ref(undefined);

    function assignFormInitialValue() {
        assignReactiveObject(formInitialValue, formValuesOf(instanceObject.state.object));
        baselineAvailableActions.value = cloneDeep(instanceObject.state.object?.available_actions);
    }

    watch(
        [validAndActive, toRef(instanceObject.state, "loading")],
        ([vAA, loading]) => {
            if (vAA && loading === false) {
                assignFormInitialValue();
            }
        },
        { immediate: true },
    );

    if (options.subscribe && objectStreamsEnabled()) {
        // A pushed change replaces the object in place, without a loading cycle. A deleted record
        // keeps its last values on screen.
        watch(
            () => instanceObject.state.object,
            () => {
                if (validAndActive.value && !instanceObject.state.deleted) {
                    assignFormInitialValue();
                }
            },
            { deep: true },
        );
    }

    /** @type {import('vue').Ref<Error|null>} */
    const myError = ref(null);
    useObject404(options, instanceObject, modelConfig, myError);

    const combinedError = computed(
        () => myError.value || modelConfig.error || instanceObject.state.error || options.objectForm?.state?.error,
    );
    const combinedErrored = computed(() => !!combinedError.value);
    const combinedWhileText = computed(() =>
        myError.value
            ? "validating props"
            : modelConfig.error
              ? "getting model information"
              : instanceObject.state.error
                ? "fetching object data"
                : options.objectForm?.state?.error
                  ? "submitting form"
                  : "",
    );

    const pageLoading = computed(() => loadingCombine(modelConfig.loading, instanceObject.state.loading));
    const formLocked = computed(() => !!options.objectForm?.state?.loading || !!instanceObject.state.loading);
    const recordName = computed(() => instanceObject.state.object?.formatted_name || "");
    const recordNamePending = computed(
        () => hasFormattedName.value && !recordName.value && instanceObject.state.loading !== false,
    );
    const formId = computed(() => `${options.app}-${options.model}-${options.pk}-${options.viewName}`);

    // Calculated values join the widgetProps map that the merge picked, so they never change which map applies.
    const combinedFormProps = computed(() => {
        const calculatedObject = instanceObject?.state?.calculatedObject;
        if (!Object.keys(calculatedObject || {}).length) {
            return formModelProps.value;
        }
        const merged = { ...formModelProps.value };
        // When both spellings remain, Vue binds the later key, so read that one.
        const widgetPropsKey = Object.keys(merged)
            .reverse()
            .find((key) => key === "widgetProps" || key === "widget-props");
        merged.widgetProps = { ...merged[widgetPropsKey], ...calculatedObject };
        delete merged["widget-props"];
        return merged;
    });

    const availableActions = computed(() => {
        const objectAvailableActions = instanceObject.state.object?.available_actions;
        return (filteredActions.actions || []).filter((n) => objectAvailableActions?.includes(n));
    });

    // Whether the fetched object itself permits the current view's action, independent of
    // whether the model allows it in general. Optimistic (true) until the object has loaded,
    // so the view does not flash an unavailable state while the initial fetch is in flight.
    const currentActionAvailable = computed(() => {
        const object = instanceObject.state.object;
        if (!object) {
            return true;
        }
        const objectAvailableActions = options.noticeChanges
            ? baselineAvailableActions.value
            : object.available_actions;
        if (!objectAvailableActions) {
            return true;
        }
        return objectAvailableActions.includes(getActionName(options.viewName));
    });

    const availableTransitions = computed(() => instanceObject.state.object?.valid_transitions?.map((t) => t.code));
    const transitionLabels = computed(() =>
        Object.fromEntries(
            (instanceObject.state.object?.valid_transitions || []).map((t) => [t.code, getTransitionLabel(t)]),
        ),
    );

    const detailActions = computed(() =>
        availableActions.value.filter((n) => {
            const a = modelConfig.config?.actionDetails?.[n];
            return a && getActionName(options.viewName) !== n && a.detail && !unroutedActionNames.has(n);
        }),
    );

    // Non-detail actions (such as `create` and `list`) act on the model, not this object, so
    // they come from the model-level action list. The server omits `create` from an object's
    // `available_actions`, so filtering through it would hide the page-title Create button.
    const nonDetailActions = computed(() =>
        (filteredActions.actions || []).filter((n) => {
            const a = modelConfig.config?.actionDetails?.[n];
            return a && getActionName(options.viewName) !== n && !a.detail;
        }),
    );

    // The detail view's hero action: the one promoted to a filled CTA in the
    // action bar. By convention that is `update` (the edit affordance on a read
    // view); a consumer can override the set via `primaryActions`. Intersected
    // with the rendered detail actions so it never double-promotes (on an update
    // view `update` is the current view and not a detail action) and an override
    // naming an unavailable action is simply inert.
    const primaryActions = computed(() => {
        const candidates = options.primaryActions ?? ["update"];
        return new Set(candidates.filter((name) => detailActions.value.includes(name)));
    });

    const changeNotice = useObjectChangeNotice({
        enabled: () => !!options.noticeChanges && validAndActive.value,
        current: () => formValuesOf(instanceObject.state.object),
        baseline: () => formInitialValue,
        deleted: () => instanceObject.state.deleted,
        busy: () => instanceObject.state.loading !== false || !!options.objectForm?.state?.loading,
        reload: assignFormInitialValue,
    });

    return {
        modelConfig,
        instanceObject,
        changeNotice,
        instance: reactive({
            validAndActive,
            titleStr,
            pageLoading,
            formLocked,
            formId,
            combinedError,
            combinedErrored,
            combinedWhileText,
            combinedFormProps,
            currentActionAvailable,
            recordName,
            recordNamePending,
        }),
        actions: reactive({
            nonDetailActions,
            detailActions,
            availableTransitions,
            transitionLabels,
            primaryActions,
        }),
    };
}
