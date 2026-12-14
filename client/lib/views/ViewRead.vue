<script setup>
import ActionSet from "@vueda/controls/action-set/ActionSet.vue";
import ErrorDisplay from "@vueda/display/error-display/ErrorDisplay.vue";
import Alert from "@vueda/feedback/alert/Alert.vue";
import AlertDescription from "@vueda/feedback/alert/AlertDescription.vue";
import AlertTitle from "@vueda/feedback/alert/AlertTitle.vue";
import Skeleton from "@vueda/feedback/skeleton/Skeleton.vue";
import FormModel from "@vueda/form/form-model/FormModel.vue";
import LinkModelView from "@vueda/navigation/link-model-view/LinkModelView.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import StickyBar from "@vueda/shell/sticky/StickyBar.vue";
import "@vueda/theme/vueda-tailwind/views/ViewRead.theme.js";
import { useDetailView } from "@vueda/use/useDetailView.js";
import { useForm } from "@vueda/use/useForm.js";
import { VIEW_FORM_PROPS } from "@vueda/use/useFormModelProps.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { groupEmphasis } from "@vueda/utils/actionVariant.js";
import { getSentenceTitle } from "@vueda/utils/case.js";
import omit from "lodash-es/omit.js";
import { computed, onMounted, reactive, readonly, toRef, useSlots } from "vue";

/**
 * Read-only detail view that fetches and displays a single model instance identified by its
 * primary key.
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
    /**
     * Lookup value of the object instance to fetch and display: the value of the model's lookup field (`lookupField` in
     * model info).
     */
    pk: {
        type: String,
        required: true,
    },
    /** Action names promoted to the filled hero CTA in the action bar; defaults to the `update` action. */
    primaryActions: {
        type: Array,
        default: undefined,
    },
    /**
     * Field names to request from the API when fetching the object; falls back to the model config's fetchFields when
     * omitted or empty.
     */
    fetchFields: {
        type: Array,
        default: undefined,
    },
});

const emit = defineEmits(["object", "loading", "related-object", "calculated-object", "form-object", "form-context"]);

const slots = useSlots();

const formContextProps = reactive({ initialValues: {} });
const formContext = useForm(formContextProps);

const internalOptions = reactive({
    app: toRef(props, "app"),
    model: toRef(props, "model"),
    viewName: "read",
    pk: toRef(props, "pk"),
    // A read view shows no edits, so it can take pushed changes when live updates are set up.
    subscribe: true,
    primaryActions: toRef(props, "primaryActions"),
    fetchFields: toRef(props, "fetchFields"),
    ...Object.fromEntries(Object.keys(VIEW_FORM_PROPS).map((key) => [key, toRef(props, key)])),
});

const { modelConfig, instanceObject, instance, actions } = useDetailView(
    internalOptions,
    formContextProps.initialValues,
);

const theme = useTheme("ViewRead", props);

// Contribute the page title and loading state to the layout's PageTitle display.
usePageTitle(() => ({ title: instance.titleStr, loading: instance.pageLoading }));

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
const stickyHasPrimary = computed(() => actions.primaryActions.size > 0);
const stickyEmphasis = computed(() => groupEmphasis(stickyHasPrimary.value));
</script>
<template>
    <div :class="theme('root')" data-qa="read-form-root">
        <!-- Page-level actions teleport into the layout's PageTitle action zone. -->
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
                <div class="flex flex-wrap gap-1 2xl:gap-2 w-full sm:w-fit sm:max-w-max" data-qa="read-action-buttons">
                    <action-set :has-primary="stickyHasPrimary">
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
        </sticky-bar>
        <div v-bind="$attrs" :class="theme('body')" data-qa="read-form">
            <!-- @slot [record-name] Override the heading that names the record above the fields; receives `recordName` (the fetched object's formatted name, empty when there is none) and `pending` (true while the name is loading). -->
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
            <!-- @slot [deleted-notice] Override the notice shown when someone deletes the record while it is open; receives `verboseName` (the model config's verbose name, if any). The last values stay on screen. Appears only after `setupObjectStreams()`. -->
            <slot
                v-if="instanceObject.state.deleted"
                name="deleted-notice"
                :verbose-name="modelConfig.config?.verboseName"
            >
                <Alert data-qa="read-deleted-notice" variant="destructive">
                    <AlertTitle>Deleted by someone else</AlertTitle>
                    <AlertDescription>
                        This {{ modelConfig.config?.verboseName || "record" }} was deleted after you opened it.
                    </AlertDescription>
                </Alert>
            </slot>
            <form-model v-bind="instance.combinedFormProps">
                <template v-for="(_, slot) in omit(slots, ['deleted-notice'])" #[slot]="slotProps">
                    <slot :name="slot" v-bind="slotProps || {}" />
                </template>
            </form-model>
        </div>
    </div>
</template>

<style scoped></style>
