<script setup>
import ActionSet from "@vueda/controls/action-set/ActionSet.vue";
import Button from "@vueda/controls/button/Button.vue";
import ErrorDisplay from "@vueda/display/error-display/ErrorDisplay.vue";
import LoadingSpinnerInline from "@vueda/display/loading/LoadingSpinnerInline.vue";
import Skeleton from "@vueda/feedback/skeleton/Skeleton.vue";
import FormModel from "@vueda/form/form-model/FormModel.vue";
import LinkModelView from "@vueda/navigation/link-model-view/LinkModelView.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import StickyBar from "@vueda/shell/sticky/StickyBar.vue";
import "@vueda/theme/vueda-tailwind/views/DetailView.theme.js";
import { useDetailView } from "@vueda/use/useDetailView.js";
import { useFormLock } from "@vueda/use/useFormLock.js";
import { VIEW_FORM_PROPS } from "@vueda/use/useFormModelProps.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { groupEmphasis } from "@vueda/utils/actionVariant.js";
import { getSentenceTitle } from "@vueda/utils/case.js";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import { computed, inject, onMounted, readonly, toRef, useSlots, useTemplateRef } from "vue";

/**
 * Renders a full detail page for a single model instance, including a page title, a sticky
 * action bar with available object actions and workflow transitions, and a FormModel that
 * displays or edits the object's fields. Fetches the object from the API automatically using
 * the provided app, model, and pk props.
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
    /** Django model name identifying which object type to fetch and display. */
    model: {
        type: String,
        required: true,
    },
    /** View identifier used to load the model config and construct the form ID. */
    viewName: {
        type: String,
        required: true,
    },
    /**
     * Lookup value of the object instance to fetch and render: the value of the model's lookup field (`lookupField` in
     * model info).
     */
    pk: {
        type: String,
        required: true,
    },
    /** Form state object returned by `useObjectForm`, used to track submission state and trigger submit. */
    objectForm: {
        type: Object,
        default: undefined,
    },
    /** Theme variant applied to the root element. */
    variant: {
        type: String,
        default: "default",
    },
    /** CSS class(es) applied to the outermost root element. */
    class: {
        type: [String, Array, Object],
        default: () => [],
    },
    /** Rules mapping related object keys to fetch data alongside the main object. */
    relatedObjectRules: {
        type: Object,
        default: () => ({}),
    },
    /** Rules mapping calculated object keys to derive computed data alongside the main object. */
    calculatedObjectRules: {
        type: Object,
        default: () => ({}),
    },
    /** Field names to request from the API when fetching the object; overrides the model config default. */
    fetchFields: {
        type: Array,
        default: undefined,
    },
    /** Field names to include when submitting the form; overrides the model config default. */
    submitFields: {
        type: Array,
        default: undefined,
    },
    /** Action names promoted to the filled hero CTA in the action bar; defaults to the `update` action. */
    primaryActions: {
        type: Array,
        default: undefined,
    },
    // Attributes that are not declared props land on the <form> element, not on FormModel.
});

const formInitialValue = defineModel({
    type: Object,
    required: true,
});

const emit = defineEmits(["object", "loading", "related-object", "calculated-object", "form-object", "form-context"]);

/** @type {import("@vueda/use/useForm.js").FormContext|null} */
const formContext = inject(FormContextSymbol, null);
const slots = useSlots();

const { instanceObject, instance, actions } = useDetailView(props, formInitialValue);

// Contribute the page title and loading state to the layout's PageTitle display.
usePageTitle(() => ({ title: instance.titleStr, loading: instance.pageLoading }));

const theme = useTheme("DetailView", props);
// The submit button reads the same state, so the form and the button lock and unlock together.
const { attrs: formLockAttrs } = useFormLock({
    formElement: useTemplateRef("form"),
    locked: () => instance.formLocked,
    formContext,
    savedRows: () => props.objectForm?.savedRows,
});
const stickyBarTheme = useTheme("StickyBar", {});
const dirtyClass = computed(() => stickyBarTheme("dirty"));
const showDirtyIndicator = computed(() => props.viewName === "update" && Boolean(formContext?.state?.anyModified));

onMounted(() => {
    emit(
        "object",
        toRef(() => instanceObject.state.object),
    );
    emit(
        "loading",
        toRef(() => instanceObject.state.loading),
    );
    emit("related-object", readonly(instanceObject.state.relatedObjects || {}));
    emit("calculated-object", readonly(instanceObject.state.calculatedObjects || {}));
    emit(
        "form-object",
        toRef(() => formContext.state.values),
    );
    emit("form-context", formContext);
});

// Whether the sticky bar holds a primary action, and the emphasis it gives the bar's other actions.
const stickyHasPrimary = computed(() => props.viewName === "update" || actions.primaryActions.size > 0);
const stickyEmphasis = computed(() => groupEmphasis(stickyHasPrimary.value));
</script>
<template>
    <!-- TODO: theme.hideStyle requires a single themed root -->
    <div :class="[theme('root'), props.class]" :data-qa="`${viewName}-form-root`">
        <!-- Detail-level actions teleport into the layout's PageTitle action zone. -->
        <page-actions>
            <action-set :has-primary="false">
                <template v-for="actionName in actions.nonDetailActions" :key="actionName">
                    <slot
                        :app="app"
                        :label="getSentenceTitle(actionName)"
                        :model="model"
                        name="targetless-action-button"
                        :view="actionName"
                        :emphasis="groupEmphasis(false)"
                    >
                        <link-model-view
                            :app="app"
                            button
                            :label="getSentenceTitle(actionName)"
                            :model="model"
                            :view="actionName"
                        />
                    </slot>
                </template>
                <!-- @slot [extra-buttons] Additional action buttons appended in the page title action area. The area is an `ActionSet` with no primary action, so a `Button` or `LinkModelView` here without an `emphasis` prop renders as an outline. Give a `tone="primary"` button `emphasis="fill"` to render it solid. -->
                <slot name="extra-buttons" />
            </action-set>
        </page-actions>
        <sticky-bar zone="top" reveal="scroll-up-or-idle">
            <template #primary>
                <div
                    class="flex flex-wrap gap-1 2xl:gap-2 w-full sm:w-fit sm:max-w-max"
                    :data-qa="`${viewName}-action-button`"
                >
                    <action-set :has-primary="stickyHasPrimary">
                        <!-- @slot [submit-button] Override the submit button shown in the sticky action bar for update views. Receives `loading` (true while the save runs) and `formLocked` (true while the save runs or the view fetches the record). Disable the button from `formLocked`. -->
                        <slot
                            v-if="viewName === 'update'"
                            :form="instance.formId"
                            label="Update"
                            :form-locked="instance.formLocked"
                            :loading="objectForm?.state?.loading"
                            :modified="formContext?.state?.anyModified"
                            name="submit-button"
                            type="submit"
                        >
                            <Button
                                :form="instance.formId"
                                :disabled="instance.formLocked"
                                type="submit"
                                tone="primary"
                                emphasis="fill"
                            >
                                <LoadingSpinnerInline v-if="instance.formLocked" />
                                Update
                            </Button>
                        </slot>
                        <template v-for="actionName in actions.detailActions" :key="actionName">
                            <!-- @slot [action-button] Override an individual action link button in the sticky bar. The slot props include the resolved `emphasis`, and `primary` for the promoted action. `primary` is a `LinkModelView` prop: binding the slot props onto `LinkModelView` renders the same button as the default. -->
                            <slot
                                :app="app"
                                :label="getSentenceTitle(actionName)"
                                :model="model"
                                name="action-button"
                                :pk="pk"
                                :view="actionName"
                                :primary="actions.primaryActions.has(actionName)"
                                :emphasis="actions.primaryActions.has(actionName) ? 'fill' : stickyEmphasis"
                            >
                                <link-model-view
                                    :app="app"
                                    button
                                    :label="getSentenceTitle(actionName)"
                                    :model="model"
                                    :pk="pk"
                                    :view="actionName"
                                    :primary="actions.primaryActions.has(actionName)"
                                />
                            </slot>
                        </template>
                        <template v-for="transition in actions.availableTransitions" :key="transition">
                            <!-- @slot [transition-button] Override an individual workflow transition button in the sticky bar. -->
                            <slot
                                :app="app"
                                :label="actions.transitionLabels[transition]"
                                :model="model"
                                name="transition-button"
                                :pk="pk"
                                :view="transition"
                                :emphasis="stickyEmphasis"
                            >
                                <link-model-view
                                    :app="app"
                                    button
                                    :label="actions.transitionLabels[transition]"
                                    :model="model"
                                    :pk="pk"
                                    :view="transition"
                                />
                            </slot>
                        </template>
                    </action-set>
                </div>
            </template>
            <template v-if="showDirtyIndicator" #secondary>
                <span :class="dirtyClass" :data-qa="`${viewName}-dirty-indicator`" role="status" aria-live="polite">
                    <span aria-hidden="true">●</span>
                    Unsaved changes
                </span>
            </template>
        </sticky-bar>
        <div :class="theme('body')" :data-qa="`${viewName}-form`">
            <!-- @slot [record-name] Override the heading that names the record above the form; receives `recordName` (the fetched object's formatted name, empty when there is none) and `pending` (true while the name is loading). -->
            <slot name="record-name" :record-name="instance.recordName" :pending="instance.recordNamePending">
                <skeleton
                    v-if="instance.recordNamePending"
                    :class="theme('recordNameSkeleton')"
                    data-qa="record-name-skeleton"
                />
                <h2 v-else-if="instance.recordName" :class="theme('recordName')" data-qa="record-name">
                    {{ instance.recordName }}
                </h2>
            </slot>
            <error-display
                :error="instance.combinedError"
                :errored="instance.combinedErrored"
                :ignore-form-validation-errors="true"
                :while-text="instance.combinedWhileText"
            />
            <form
                v-bind="{ ...$attrs, ...formLockAttrs }"
                :id="instance.formId"
                ref="form"
                :class="theme('form')"
                @submit.prevent="objectForm.submit"
            >
                <form-model v-bind="instance.combinedFormProps">
                    <template v-for="(_, slot) in slots" #[slot]="slotProps">
                        <slot :name="slot" v-bind="slotProps || {}" />
                    </template>
                </form-model>
            </form>
        </div>
    </div>
</template>

<style scoped></style>
