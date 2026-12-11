<script setup>
import Button from "@vueda/controls/button/Button.vue";
import ErrorDisplay from "@vueda/display/error-display/ErrorDisplay.vue";
import LoadingSpinnerInline from "@vueda/display/loading/LoadingSpinnerInline.vue";
import FieldWarningsList from "@vueda/form/confirm/FieldWarningsList.vue";
import FormConfirmDialog from "@vueda/form/confirm/FormConfirmDialog.vue";
import FormMessage from "@vueda/form/form-model/FormMessage.vue";
import FormModel from "@vueda/form/form-model/FormModel.vue";
import FormValidationSummary from "@vueda/form/form-model/_FormValidationSummary.vue";
import LinkModelView from "@vueda/navigation/link-model-view/LinkModelView.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import StickyBar from "@vueda/shell/sticky/StickyBar.vue";
import "@vueda/theme/vueda-tailwind/views/ViewCreate.theme.js";
import { VIEW_FORM_PROPS } from "@vueda/use/useFormModelProps.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { useViewCreate } from "@vueda/use/useViewCreate.js";
import { getSentenceTitle } from "@vueda/utils/case.js";
import omit from "lodash-es/omit.js";
import { onMounted, toRef } from "vue";

/**
 * Form view for creating a new model instance, including a page title, a sticky submit button
 * bar, and a FormModel that renders the configured fields.
 *
 * @vueda-slot-forward FormModel
 */
defineOptions({
    inheritAttrs: false,
});

const props = defineProps({
    ...THEME_OVERRIDE_PROPS,
    ...VIEW_FORM_PROPS,
    /** Django app label that owns the model. */
    app: {
        type: String,
        required: true,
    },
    /** Django model name used to resolve API endpoints and configuration. */
    model: {
        type: String,
        required: true,
    },
    /** View variant key used to select the model configuration for this view. */
    variant: {
        type: String,
        default: "default",
    },
    /** CSS class(es) applied to the root element. */
    class: {
        type: [String, Array, Object],
        default: () => [],
    },
    /**
     * Field paths sent in the create request body; falls back to the model config's submitFields when omitted or empty.
     */
    submitFields: {
        type: Array,
        default: undefined,
    },
    /**
     * Field names the server returns in the create response; falls back to the model config's fetchFields when omitted
     * or empty.
     */
    fetchFields: {
        type: Array,
        default: undefined,
    },
    /**
     * Where the view sends the user after a successful create. `"update"` opens the new record's update view. `"read"`
     * opens the new record's read view. `"list"` opens the model's list view. A route location object, such as
     * `{ name: "notice" }` or `{ path: "/notices" }`, opens that location. A function receives the saved object and
     * `{ isUpdate: false }`. It returns `"update"`, `"read"`, `"list"`, or a route location object, which the view
     * handles as it would the same prop value. When the function returns `null`, the user stays on the page. When it
     * returns a promise, the view awaits it. A string always names one of the views above, so pass a path as
     * `{ path }`.
     */
    redirectAfter: {
        type: [String, Object, Function],
        default: "update",
        validator: (value) =>
            typeof value === "function" ||
            (typeof value === "object" && value !== null && !Array.isArray(value)) ||
            ["list", "update", "read"].includes(value),
    },
    // Attributes that are not declared props land on the <form> element, not on FormModel.
});
const emit = defineEmits(["form-object", "form-context"]);

const { formContext, objectForm, instance, actions, modelConfig } = useViewCreate(props);

const theme = useTheme("ViewCreate", props);

// Contribute the page title and loading state to the layout's PageTitle display.
usePageTitle(() => ({ title: instance.titleStr, loading: instance.pageLoading }));

onMounted(() => {
    emit(
        "form-object",
        toRef(() => formContext.state.values),
    );
    emit("form-context", formContext);
});
</script>
<template>
    <div :class="[theme('root'), props.class]" data-qa="create-form-root">
        <!-- Page-level actions teleport into the layout's PageTitle action zone. -->
        <page-actions>
            <template v-for="actionName in actions.nonDetailActions" :key="actionName">
                <slot
                    :app="app"
                    :label="getSentenceTitle(actionName)"
                    :model="model"
                    name="targetless-action-button"
                    :view="actionName"
                >
                    <link-model-view
                        :app="app"
                        button
                        :label="getSentenceTitle(actionName)"
                        :model="model"
                        :view="actionName"
                        emphasis="outline"
                    />
                </slot>
            </template>
        </page-actions>
        <sticky-bar zone="top" reveal="scroll-up-or-idle">
            <template #primary>
                <div
                    class="flex flex-wrap gap-1 2xl:gap-2 w-full sm:w-fit sm:max-w-max"
                    data-qa="create-action-buttons"
                >
                    <slot
                        :form="instance.formId"
                        label="Create"
                        :loading="objectForm.state.loading"
                        :modified="formContext.state.anyModified"
                        name="submit-button"
                        type="submit"
                    >
                        <Button
                            :form="instance.formId"
                            :disabled="objectForm.state.loading"
                            type="submit"
                            tone="primary"
                        >
                            <LoadingSpinnerInline v-if="objectForm.state.loading" />
                            Create
                        </Button>
                    </slot>
                </div>
            </template>
        </sticky-bar>
        <div :class="theme('body')" data-qa="create-form">
            <error-display
                :error="instance.combinedError"
                :errored="instance.combinedErrored"
                :ignore-form-validation-errors="true"
                :while-text="instance.combinedWhileText"
            />
            <form v-bind="$attrs" :id="instance.formId" @submit.prevent="objectForm.submit">
                <form-model v-bind="instance.combinedFormProps">
                    <template
                        v-for="(_, slot) in omit($slots, ['form-confirm-dialog-warnings', 'warning-entry'])"
                        #[slot]="slotProps"
                    >
                        <slot :name="slot" v-bind="slotProps || {}" />
                    </template>
                    <!-- Without a form-level-chores override, list the save errors that no rendered field shows between the non-field errors and warnings. -->
                    <template v-if="!$slots['form-level-chores']" #form-level-chores>
                        <form-message type="error" />
                        <form-validation-summary :field-details="modelConfig.config?.fieldDetails" />
                        <form-message type="message" />
                    </template>
                </form-model>
            </form>
        </div>
        <form-confirm-dialog
            :controller="objectForm.confirmation"
            title="Confirm save"
            description="This change has warnings. Review them before saving."
            confirm-label="Save anyway"
        >
            <!-- @slot [form-confirm-dialog-warnings] Override how warning messages render inside the confirmation dialog entirely; receives FormConfirmDialog's `warnings` slot scope (`warnings`, the object form's raw warnings mapping). Defaults to `FieldWarningsList`; a consumer that only wants to customize one field's entry can instead use the `warning-entry` slot below. -->
            <template #warnings="{ warnings }">
                <slot name="form-confirm-dialog-warnings" :warnings="warnings">
                    <FieldWarningsList :messages="warnings" :field-details="modelConfig?.config?.fieldDetails">
                        <!-- @slot [warning-entry] Override one field's entire warning layout; receives FieldWarningsList's `entry` slot scope (`field`, `label`, `messages`). -->
                        <template v-if="$slots['warning-entry']" #entry="entrySlotProps">
                            <slot name="warning-entry" v-bind="entrySlotProps" />
                        </template>
                    </FieldWarningsList>
                </slot>
            </template>
        </form-confirm-dialog>
    </div>
</template>

<style scoped></style>
