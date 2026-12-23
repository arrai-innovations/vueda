/**
 * @module use/useViewCreate
 * @description Provides all reactive state and behaviour for a create view that collects
 * field values from a form and submits a new model instance to the server.
 * Handles model configuration, initial value derivation, form context setup,
 * action availability, error combination, and submission handling.
 *
 * Used directly by `ViewCreate.vue` and intended as a building block for custom create-view
 * shells in consuming projects.
 *
 * @example Basic shell setup
 * ```vue
 * <script setup>
 * import FormConfirmDialog from "@vueda/form/confirm/FormConfirmDialog.vue";
 * import { useViewCreate } from "@vueda/use/useViewCreate.js";
 * import { onMounted, toRef } from "vue";
 *
 * const props = defineProps({ app: String, model: String, redirectAfter: String });
 * const emit = defineEmits(["form-object", "form-context"]);
 * const { formContext, objectForm, instance, actions } = useViewCreate(props);
 *
 * onMounted(() => {
 *     emit("form-object", toRef(() => formContext.state.values));
 *     emit("form-context", formContext);
 * });
 * </script>
 * <template>
 *     <!-- ...form markup (see examples below)... -->
 *     <!-- Required: resolves submit-time warning confirmations (HTTP 409); without it warned saves are cancelled. -->
 *     <FormConfirmDialog :controller="objectForm.confirmation" />
 * </template>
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
 * });
 * </script>
 * <template>
 *     <error-display
 *         :error="instance.combinedError"
 *         :errored="instance.combinedErrored"
 *         :ignore-form-validation-errors="true"
 *         :while-text="instance.combinedWhileText"
 *     />
 *     <form ref="form" v-bind="formLockAttrs" :id="instance.formId" @submit.prevent="objectForm.submit">
 *         <form-model v-bind="instance.combinedFormProps" />
 *     </form>
 * </template>
 * ```
 *
 * @example Wiring the submit button
 * ```html
 * <Button :form="instance.formId" :disabled="instance.formLocked" type="submit">
 *     Create
 * </Button>
 * ```
 */
import { useObject } from "@arrai-innovations/reactive-helpers";
import { useFilteredActions } from "@vueda/use/useFilteredActions.js";
import { useForm } from "@vueda/use/useForm.js";
import {
    formModelExpand,
    formModelSaveExpand,
    pickViewFormModelProps,
    useFormModelProps,
} from "@vueda/use/useFormModelProps.js";
import { useLookupContext } from "@vueda/use/useLookupContext.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { useModelInitialValues } from "@vueda/use/useModelInitialValues.js";
import { objectFormSubmitValues, useObjectForm } from "@vueda/use/useObjectForm.js";
import { FIELDS_PARAM, NESTED_WRITE_PARAM } from "@vueda/utils/constants.js";
import { lookupFieldOf } from "@vueda/utils/lookupValues.js";
import { omitUnexpandedReverseForeignKeys } from "@vueda/utils/reverseForeignKey.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import { computed, inject, reactive, toRef, unref } from "vue";

/** @type {"create"} */
const VIEW_NAME = "create";

/**
 * @typedef {object} ViewCreateOptions
 *
 * Required identification.
 * @property {string} app - Django app label that owns the model.
 * @property {string} model - Django model name.
 *
 * Optional form overrides.
 * @property {string[]} [submitFields] - Field paths sent in the create request body; overrides the model config default
 *  when non-empty.
 * @property {string[]} [fetchFields] - Field names the server returns in the create response; overrides the model
 *  config default when non-empty.
 * @property {import('@vueda/use/useObjectForm.js').RedirectAfter} [redirectAfter] - Where the view sends the user after
 *  a successful create. Accepts `"update"`, `"read"`, `"list"`, a route location object, or a function. The function
 *  returns `"update"`, `"read"`, `"list"`, a route location object, or `null`. `null` keeps the user on the page.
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
 */

/**
 * @typedef {object} ViewCreateInstanceGroup
 * @property {string} titleStr - Page title derived from the model verbose name (e.g. "Create Widget"). Empty until the
 *  verbose name is known.
 * @property {boolean} pageLoading - True while model configuration is loading.
 * @property {boolean} formLocked - True while the form's save runs. A view locks its form and disables its submit
 *  button from this state.
 * @property {string} formId - Stable HTML `id` for the `<form>` element; use as `:id` on the form and `:form` on submit
 *  buttons.
 * @property {Error|null} combinedError - The first active error from model config or form submission. It is null
 *  when neither has an error.
 * @property {boolean} combinedErrored - True when `combinedError` is non-null.
 * @property {string} combinedWhileText - Human-readable description of the operation that produced `combinedError`;
 *  empty string when no error.
 * @property {object} combinedFormProps - Every prop for the FormModel component, from
 *  {@link module:use/useFormModelProps}. Bind it as the form's only prop source. A form prop that the options leave
 *  undefined keeps the model config value.
 */

/**
 * @typedef {object} ViewCreateActionsGroup
 * @property {string[]} nonDetailActions - Action names that appear in the page-title button area (non-detail, not the
 *  create view itself).
 */

/**
 * @typedef {object} ViewCreateContext
 * @property {import('@vueda/use/useForm.js').FormContext} formContext - The form context; nested field components
 *  inject this via FormContextSymbol.
 * @property {import('@vueda/use/useObjectForm.js').ObjectFormInstance} objectForm - The submit-side form state and
 *  submit trigger.
 * @property {import('@vueda/use/useModelConfig.js').ModelConfigState} modelConfig - Model metadata and view config.
 * @property {import('@arrai-innovations/reactive-helpers').ObjectInstance} instanceObject - The submit-side object
 *  instance. `combinedError` does not read this instance's error. `useObjectForm` moves an error that no hook handles
 *  onto `objectForm.state.error`.
 * @property {import('vue').UnwrapNestedRefs<ViewCreateInstanceGroup>} instance - Computed display state.
 * @property {import('vue').UnwrapNestedRefs<ViewCreateActionsGroup>} actions - Available action lists.
 */

/**
 * Extracts all reactive state and wiring for a create view of a model instance.
 * The caller owns the template; this composable owns initial value derivation, form context
 * setup, action availability, error combination, and submission handling.
 *
 * Pass the component's `props` directly as `options`.
 *
 * @param {ViewCreateOptions} options
 * @returns {ViewCreateContext}
 */
export function useViewCreate(options) {
    if (!inject(LookupContextSymbol, null)) {
        useLookupContext();
    }

    const modelConfig = useModelConfig(toRef(options, "app"), toRef(options, "model"), VIEW_NAME);

    const filteredActions = useFilteredActions({ modelConfigInstance: modelConfig });

    // Empty until the model's verbose name is known, so PageTitle shows a skeleton instead of a
    // guessed label. A skeleton that never resolves points at the missing model config.
    const titleStr = computed(() => {
        const verboseName = modelConfig.config?.verboseName;
        return verboseName ? `Create ${verboseName}` : "";
    });

    const modelInitialValues = useModelInitialValues(
        toRef(options, "app"),
        toRef(options, "model"),
        toRef(() => modelConfig.config?.displayFields),
    );

    const formContextProps = reactive({ initialValues: modelInitialValues });
    const formContext = useForm(formContextProps);

    const combinedFormProps = useFormModelProps({
        app: () => options.app,
        model: () => options.model,
        view: VIEW_NAME,
        configFormProps: () => modelConfig.config.formProps,
        formProps: () => options.formProps,
        viewProps: () => pickViewFormModelProps(options),
    });

    const expand = computed(() => formModelExpand(combinedFormProps.value, modelConfig.config?.expand));
    // Forms show an unexpanded reverse foreign key read-only, so the default leaves it out; see
    // isReverseForeignKey. A submitFields option is sent as given.
    const submitFields = computed(() =>
        options.submitFields?.length
            ? options.submitFields
            : omitUnexpandedReverseForeignKeys(
                  modelConfig.config?.submitFields,
                  modelConfig.config?.fieldDetails,
                  expand.value,
              ),
    );
    const fetchFields = computed(() =>
        options.fetchFields?.length ? options.fetchFields : modelConfig.config?.fetchFields,
    );

    const instanceObjectProps = reactive({
        target: {
            app: toRef(options, "app"),
            model: toRef(options, "model"),
        },
        pk: null,
        // A redirect after the save names the created object by its lookup value.
        pkKey: computed(() => lookupFieldOf(modelConfig.info)),
        params: {
            [FIELDS_PARAM]: computed(() => {
                const fields = [...(fetchFields.value ?? [])];
                for (const keyField of [modelConfig.info?.pk ?? "id", lookupFieldOf(modelConfig.info)]) {
                    if (!fields.includes(keyField)) {
                        fields.push(keyField);
                    }
                }
                return fields;
            }),
            [NESTED_WRITE_PARAM]: computed(() =>
                formModelSaveExpand(expand.value, objectFormSubmitValues(formContext, submitFields.value)),
            ),
        },
        intendToRetrieve: false,
    });

    // The view does not read this instance's error. The instance holds each failed attempt's error until
    // useObjectForm routes it, including a 409 that useObjectForm turns into a confirmation prompt. useObjectForm
    // moves an error that no hook handles onto objectForm.state.error, which combinedError reads.
    const instanceObject = useObject({ props: instanceObjectProps });

    const arrayFields = computed(() => {
        const fieldDetails = modelConfig.config?.fieldDetails || {};
        return Object.entries(fieldDetails)
            .filter(([, field]) => field.many)
            .map(([fieldName]) => fieldName);
    });

    const firstErrorField = computed(() =>
        formContext.getFirstErrorField(
            modelConfig.config?.displayFields || modelConfig.config?.fields || [],
            unref(arrayFields),
        ),
    );

    const objectFormProps = reactive({
        app: toRef(options, "app"),
        model: toRef(options, "model"),
        verboseName: computed(() => modelConfig.config?.verboseName),
        firstErrorField,
        redirectAfter: toRef(options, "redirectAfter"),
        submitFields,
    });

    const objectForm = useObjectForm({ props: objectFormProps, formContext, instanceObject });

    const combinedError = computed(() => modelConfig.error || objectForm.state.error);
    const combinedErrored = computed(() => !!combinedError.value);
    const combinedWhileText = computed(() =>
        modelConfig.error ? "getting model information" : objectForm.state.error ? "submitting form" : "",
    );
    const pageLoading = computed(() => modelConfig.loading);
    const formLocked = computed(() => !!objectForm.state.loading);
    const formId = computed(() => `form-${options.app}-${options.model}-${VIEW_NAME}`);

    const nonDetailActions = computed(() =>
        (filteredActions.actions || []).filter((n) => {
            const a = modelConfig.config?.actionDetails?.[n];
            return a && VIEW_NAME !== n && !a.detail;
        }),
    );

    return {
        formContext,
        objectForm,
        modelConfig,
        instanceObject,
        instance: reactive({
            titleStr,
            pageLoading,
            formLocked,
            formId,
            combinedError,
            combinedErrored,
            combinedWhileText,
            combinedFormProps,
        }),
        actions: reactive({
            nonDetailActions,
        }),
    };
}
