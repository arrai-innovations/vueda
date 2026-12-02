<script setup>
import Button from "@vueda/controls/button/Button.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import { storeWorkflow } from "@vueda/stores/storeWorkflow.js";
import "@vueda/theme/vueda-tailwind/views/ViewExecuteTransition.theme.js";
import { useLookupContext } from "@vueda/use/useLookupContext.js";
import { actionTargetLookupValues } from "@vueda/use/useModelAction.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { useWorkflowTransitions } from "@vueda/use/useWorkflowTransitions.js";
import { getLowerTitle, memoizedStartCase } from "@vueda/utils/case.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import ModelActionForm from "@vueda/views/ModelActionForm.vue";
import omit from "lodash-es/omit.js";
import { computed, inject, toRef, useSlots } from "vue";
import { useRouter } from "vue-router";

/**
 * Framework confirmation view for a workflow transition code that has no project-supplied
 * override. Renders a page title with a "Go Back" button and embeds a `ModelActionForm`, whose
 * submit runs through `storeWorkflow.executeTransition` instead of the generic model-action
 * endpoint. `ViewActionRouter` resolves this as the final fallback for a recognized transition
 * code, after any `ViewAction{App}{Model}{Code}.vue` or `ViewAction{Code}.vue` project override.
 *
 * A transition confirmation submits no form values: `run-action` forwards only the dry-run and
 * warning-acknowledgement arguments to `storeWorkflow.executeTransition`. A project supplying
 * fields through the `extra-fields` slot renders and validates them, but their values never reach
 * the request; forward them through a project-supplied override instead.
 */
defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    /** Django app label that owns the model. */
    app: {
        type: String,
        required: true,
    },
    /** Django model name the transition belongs to. */
    model: {
        type: String,
        required: true,
    },
    /**
     * Lookup value(s) of the object(s) to transition: the value of the model's lookup field (`lookupField` in model
     * info). Pass an array for a bulk transition.
     */
    pk: {
        type: [String, Number, Array],
        default: undefined,
    },
    /** Transition code to execute, passed through verbatim from the route. */
    action: {
        type: String,
        required: true,
    },
    /**
     * Reactive fetch state of the rows that the transition targets, keyed by primary key. The view passes it to
     * `ModelActionForm`. Without `pk`, its rows are the objects that the transition runs on.
     */
    fetchState: {
        type: Object,
        default: undefined,
    },
    /**
     * Page title override. The default title is the transition's display name as written, followed by the model's
     * verbose name. Until the workflow metadata supplies the display name, the default uses the start-cased transition
     * code. When the transition targets more than one object, the default uses the verbose plural name. The objects are
     * the ones that `pk` names. Without `pk`, they are the rows of `fetchState`. The default is empty until the verbose
     * name is known, so the layout shows a skeleton.
     */
    title: {
        type: String,
        default: undefined,
    },
    ...THEME_OVERRIDE_PROPS,
});
if (!inject(LookupContextSymbol, null)) {
    useLookupContext();
}
const slots = useSlots();
const router = useRouter();
const workflow = storeWorkflow();
const workflowTransitions = useWorkflowTransitions(toRef(props, "app"), toRef(props, "model"));
const modelConfig = useModelConfig(toRef(props, "app"), toRef(props, "model"));

const transition = computed(() => workflowTransitions.transitions?.find((t) => t.code === props.action));
// Falls back to a start-cased version of the code so copy stays readable while transitions are
// still loading, or for a code the model-level fetch does not (yet) report.
const transitionDisplayName = computed(() => transition.value?.name || memoizedStartCase(props.action));

// The display name is text that a person wrote, so the title shows it as written: start-casing it would
// drop punctuation ("Re-open" would read "Re Open"). Only the fallback above, built from the code, is
// start-cased. Empty until the model's verbose name is known, so PageTitle shows a skeleton instead of a
// guessed label.
const actionTitleText = computed(() => {
    if (props.title?.length > 0) {
        return props.title;
    }
    const bulk = actionTargetLookupValues(modelConfig.info, props.pk, props.fetchState).length > 1;
    const verboseName = memoizedStartCase(
        bulk ? modelConfig.config?.verboseNamePlural : modelConfig.config?.verboseName,
    );
    return verboseName ? `${transitionDisplayName.value} ${verboseName}` : "";
});
// `useModelAction` consumes `action-verbose-name` as `actionVerboseNameLowerCase` and interpolates it
// mid-sentence in the confirm prompt ("Are you sure you want to {verb} the selected {model}?"),
// exactly as it does the default `getLowerTitle(props.action)` value this replaces. The page title
// above uses `transitionDisplayName` as written; only the confirm-prompt copy needs the lower case.
const transitionVerboseName = computed(() => getLowerTitle(transitionDisplayName.value));
// Contribute the page title to the layout's PageTitle display.
usePageTitle(() => ({ title: actionTitleText.value }));

const handleReturnClick = () => {
    router.back();
};

/**
 * `ModelActionForm`'s default request targets the generic model-action endpoint, which does not
 * accept a `transition_code`. Passing `run-action` sends the request through the workflow
 * execute-transition endpoint instead, with the same dry-run and warning-acknowledgement arguments
 * that `ActionForm` passes to every other model action. A transition code is not a model action,
 * so model info gives it no request method; `run-action` also tells the form not to require one.
 *
 * The workflow endpoint identifies each object by its primary key. `ModelActionForm` passes the primary keys of the
 * objects that the form shows as `pks`. For a model with a custom lookup field, it reads them from the rows that it
 * loads by the route's lookup values. For any other model, they are the route's values. Without a `pk`, they are the
 * primary keys of the `fetchState` rows that a host passes. One primary key transitions one object, and several send
 * a bulk transition.
 *
 * @param {{dryRun?: boolean, acknowledgeWarnings?: string, pks?: unknown[]}} [options] - Run options from
 *  `ModelActionForm`. `formValues` is not in this signature: this view submits no form values (see the component doc
 *  block above).
 * @returns {Promise<any>} The transition execution result.
 */
const runAction = ({ dryRun = false, acknowledgeWarnings, pks = [] } = {}) =>
    workflow.executeTransition(
        props.app,
        props.model,
        pks.length > 1 ? pks : pks[0],
        props.action,
        router,
        undefined,
        dryRun,
        acknowledgeWarnings,
    );

const theme = useTheme("ViewExecuteTransition", props);
</script>

<template>
    <div :class="theme('root')" :style="theme.hideStyle?.value" v-bind="$attrs" data-qa="view-execute-transition-root">
        <!-- The "Go Back" action teleports into the layout's PageTitle action zone. -->
        <page-actions>
            <slot label="Go Back" name="return-button" @click="handleReturnClick">
                <Button emphasis="outline" @click="handleReturnClick">Go Back</Button>
            </slot>
        </page-actions>
        <model-action-form
            :action="action"
            :action-verbose-name="transitionVerboseName"
            :app="app"
            :model="model"
            :pk="pk"
            :fetch-state="fetchState"
            :run-action="runAction"
            page
            v-bind="omit($attrs, ['class'])"
        >
            <template v-for="(_, slot) in slots" #[slot]="slotProps">
                <slot :name="slot" v-bind="slotProps || {}" />
            </template>
        </model-action-form>
    </div>
</template>
