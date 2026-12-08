<script setup>
import { toast } from "@arrai-innovations/vue-sonner";
import Button from "@vueda/controls/button/Button.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import { PartialTransitionError, storeWorkflow } from "@vueda/stores/storeWorkflow.js";
import "@vueda/theme/vueda-tailwind/views/ViewExecuteTransition.theme.js";
import { useLookupContext } from "@vueda/use/useLookupContext.js";
import { actionTargetLookupValues } from "@vueda/use/useModelAction.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { useWorkflowTransitions } from "@vueda/use/useWorkflowTransitions.js";
import { getLowerTitle, memoizedStartCase } from "@vueda/utils/case.js";
import { getModelVerboseName, normalizePks } from "@vueda/utils/modelAction.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import ModelActionForm from "@vueda/views/ModelActionForm.vue";
import omit from "lodash-es/omit.js";
import { computed, inject, ref, toRef, useSlots, watch } from "vue";
import { useRouter } from "vue-router";

/**
 * Framework confirmation view for a workflow transition code that has no project-supplied
 * override. Renders a page title with a "Go Back" button and embeds a `ModelActionForm`, whose
 * submit runs through `storeWorkflow.executeTransition` instead of the generic model-action
 * endpoint. `ViewActionRouter` resolves this as the final fallback for a recognized transition
 * code, after any `ViewAction{App}{Model}{Code}.vue` or `ViewAction{Code}.vue` project override.
 *
 * The dry run, which runs when the page opens, reports the transition's target state, each selected
 * object's state, and each object that the server refuses. The banner names the target state and the
 * states that the objects are in now. A confirm that the server refuses reports more refused objects,
 * such as an object that changed state after the page opened. The page skips refused objects instead
 * of blocking the confirm button. The selected count and the button label count only the objects that
 * can move, and the request sends only those. An object that is already in the transition's target
 * state shows the server's message as information. Every other refused object shows its message as
 * an error. The confirm button is disabled when no selected object can move. A project can replace
 * the banner text with the `banner-description` attribute.
 *
 * The server refuses some objects only when the confirm runs, such as an object that another request moved after the
 * page opened, or one whose row another request holds. When no object moves, nothing is saved. The page then shows a
 * warning toast that says nothing was saved and names the refused objects. When some objects move and others do not,
 * the objects that moved are saved, and the page stays open instead of redirecting. A warning toast names the objects
 * that moved and the objects that did not. Each object that moved shows a notice that names its new state. Each
 * refused object shows the server's message. The page skips the moved objects and the refused objects from then on,
 * so the next confirm sends only the objects that did not move. The exception is an object whose row another request
 * held: it stays in the next confirm, because the same request can succeed once that lock is released.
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

// The lookup values of the objects that the transition targets, as strings. They are the values that `pk` holds.
// Without `pk`, they are the lookup values of the `fetchState` rows.
const targetLookupValues = computed(() =>
    actionTargetLookupValues(modelConfig.info, props.pk, props.fetchState).map(String),
);
// More than one targeted object.
const bulk = computed(() => targetLookupValues.value.length > 1);
// Whether `pk` is one value rather than a list, as on a detail page. Only such a confirm uses the single-object route.
const singlePk = computed(() => !Array.isArray(props.pk) && normalizePks(props.pk).length === 1);
// The primary keys of the targeted objects, as strings. The workflow endpoint and its responses name each object by
// its primary key. `ModelActionForm` passes these keys to `runAction`, and each run records them here. The list is
// empty until the first run.
const selectedPks = ref([]);

// The display name is text that a person wrote, so the title shows it as written: start-casing it would
// drop punctuation ("Re-open" would read "Re Open"). Only the fallback above, built from the code, is
// start-cased. Empty until the model's verbose name is known, so PageTitle shows a skeleton instead of a
// guessed label.
const actionTitleText = computed(() => {
    if (props.title?.length > 0) {
        return props.title;
    }
    const verboseName = memoizedStartCase(
        bulk.value ? modelConfig.config?.verboseNamePlural : modelConfig.config?.verboseName,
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

// The objects that the server refused, keyed by primary key. Each entry holds the server's messages and whether the
// object is already in the target state.
const refusedObjects = ref(Object.create(null));
// The objects that a confirm with a mixed result moved, keyed by primary key. Each entry holds the state that the
// object moved to.
const movedObjects = ref(Object.create(null));
// The transition's target state, and each selected object's state keyed by primary key. A run that reports objects
// fills it. Null until one answers.
const stateContext = ref(null);
// Bumped whenever the target changes, so a run that answers for an earlier target records nothing.
let outcomeGeneration = 0;
// Keyed by the targets' lookup values, so this state resets when the targets change, and not when a parent passes an
// equal selection again.
watch(
    () => JSON.stringify([props.app, props.model, props.action, targetLookupValues.value]),
    () => {
        outcomeGeneration += 1;
        refusedObjects.value = Object.create(null);
        movedObjects.value = Object.create(null);
        stateContext.value = null;
    },
);
const refusedPks = computed(() => Object.keys(refusedObjects.value));
const movedPks = computed(() => Object.keys(movedObjects.value));
// A moved object is skipped too, so the next confirm does not move it again.
const skippedPks = computed(() => [...movedPks.value, ...refusedPks.value]);
// The selected objects that a confirm sends. A Set, not `in`, so a key such as "constructor" is never mistaken for a
// refused one.
const movingPks = computed(() => {
    const skipped = new Set(skippedPks.value);
    return selectedPks.value.filter((pk) => !skipped.has(pk));
});
const pkNotices = computed(() => {
    const notices = Object.create(null);
    for (const [pk, moved] of Object.entries(movedObjects.value)) {
        notices[pk] = moved.newState?.name ? `Moved to ${moved.newState.name}.` : "Moved.";
    }
    for (const [pk, refusal] of Object.entries(refusedObjects.value)) {
        if (refusal.alreadyInTargetState) {
            notices[pk] = refusal.errors[0];
        }
    }
    return notices;
});

// The model's name as the form's own copy writes it, so the banner and the confirm prompt name it the same way.
const modelVerboseName = computed(() => getModelVerboseName(modelConfig.info, props.model, bulk.value));
const stateListFormat = new Intl.ListFormat("en", { type: "disjunction" });
const nameListFormat = new Intl.ListFormat("en", { type: "conjunction" });
// The form, which knows the formatted names of the selected objects.
const transitionForm = ref(null);
// The banner names the states that the moving objects are in now, and the state that the transition moves them to.
// Skipped objects do not move, so their states stay out, and so do the states of objects that are not selected. Until
// a run reports the states, the form keeps its default description.
const bannerDescription = computed(() => {
    const context = stateContext.value;
    if (!context?.targetState) {
        return undefined;
    }
    const name = modelVerboseName.value;
    const target = context.targetState.name;
    // The skipped list decides which objects move, as it does for the confirm button's count.
    const moving = movingPks.value;
    const movedCount = movedPks.value.length;
    if (movedCount > 0) {
        const done = `${movedCount} of the selected ${name} moved to ${target}.`;
        if (moving.length === 0) {
            return `${done} The others cannot move.`;
        }
        return `${done} Confirm again to move ${moving.length} more.`;
    }
    if (moving.length === 0) {
        const refusals = Object.values(refusedObjects.value);
        const allAlreadyThere = refusals.length > 0 && refusals.every((refusal) => refusal.alreadyInTargetState);
        if (allAlreadyThere) {
            return bulk.value
                ? `All of the selected ${name} are already in the ${target} state.`
                : `The selected ${name} is already in the ${target} state.`;
        }
        return bulk.value
            ? `None of the selected ${name} can move to ${target}.`
            : `The selected ${name} cannot move to ${target}.`;
    }
    const subject =
        moving.length < selectedPks.value.length ? `${moving.length} of the selected ${name}` : `the selected ${name}`;
    const sourceStates = moving.map((pk) => context.states[pk]);
    // An object with no reported state has no name to give, so the banner names no source rather than a wrong one.
    if (sourceStates.some((state) => !state?.name)) {
        return `Moves ${subject} to ${target}.`;
    }
    const sourceNames = [...new Set(sourceStates.map((state) => state.name))];
    return `Moves ${subject} from ${stateListFormat.format(sourceNames)} to ${target}.`;
});

/**
 * Records a run's body of objects.
 *
 * A dry run sends every selected object, so its refusals and states replace the earlier ones. A dry run that answers
 * without a body of objects clears them. A confirm sends only the objects that were not skipped, so its refusals join
 * the earlier ones, and its states update the objects that it reports. A confirm that answers without a body of
 * objects, such as a single-object confirm, changes nothing. A refusal marked `locked` never joins the skipped
 * objects, because the same request can succeed once the lock is released.
 *
 * @param {object|undefined} body - The response body, or the body of the error that the store rejected with.
 * @param {boolean} dryRun - Whether the run was a dry run.
 * @private
 */
const recordOutcome = (body, dryRun) => {
    const objects = body?.objects;
    if (!dryRun && !objects) {
        return;
    }
    // Maps without a prototype, so a key such as "__proto__" stays an ordinary key.
    const refused = Object.assign(Object.create(null), dryRun ? {} : refusedObjects.value);
    const states = Object.assign(Object.create(null), dryRun ? {} : stateContext.value?.states);
    for (const [pk, entry] of Object.entries(objects ?? {})) {
        states[pk] = entry?.state ?? null;
        if (entry?.errors && !entry.locked) {
            refused[pk] = { errors: entry.errors, alreadyInTargetState: !!entry.already_in_target_state };
        }
    }
    refusedObjects.value = refused;
    // A confirm may report objects without the target; a dry run reports its own or clears it.
    const targetState = dryRun ? body?.target_state : (body?.target_state ?? stateContext.value?.targetState);
    stateContext.value = objects && targetState ? { targetState, states } : null;
};

/**
 * Returns the name of each object, as the form shows it. An object that the form has not fetched shows its primary
 * key.
 *
 * @param {string[]} objectPks - The primary keys of the objects.
 * @returns {string[]} The names.
 * @private
 */
const objectNames = (objectPks) => {
    const objectsMap = transitionForm.value?.objectsMap;
    return objectPks.map((pk) => objectsMap?.get(pk)?.formatted_name || pk);
};

/**
 * Records the objects that a confirm with a mixed result moved, and warns that only those were saved.
 *
 * The toast names the objects that moved and the objects that did not. Without it, a user could take the page that
 * stays open for a failure that saved nothing.
 *
 * @param {PartialTransitionError} error - The store's rejection, whose `responseData` holds the body.
 * @private
 */
const recordPartlySaved = (error) => {
    const objects = error.responseData?.objects ?? {};
    const moved = Object.assign(Object.create(null), movedObjects.value);
    for (const pk of error.movedPks) {
        moved[pk] = { newState: objects[pk]?.new_state };
    }
    movedObjects.value = moved;
    const notMovedPks = Object.keys(objects).filter((pk) => !error.movedPks.includes(pk));
    toast.warning("Partly Saved", {
        description:
            `${nameListFormat.format(objectNames(error.movedPks))} moved. ` +
            `${nameListFormat.format(objectNames(notMovedPks))} did not move.`,
        duration: 15000,
    });
};

/**
 * Warns that a refused confirm saved nothing, and names the objects that it newly refused.
 *
 * A confirm sends only objects that no earlier run refused, so each refusal is for an object that changed after the
 * page opened. Without this warning, the page would change only the button label and the notices, and a user could
 * take that for success. A refusal marked `locked` adds no name, because it shows its own error and stays selected.
 *
 * @param {string[]} newlyRefusedPks - The primary keys that this confirm refused for the first time.
 * @private
 */
const warnNothingSaved = (newlyRefusedPks) => {
    if (newlyRefusedPks.length === 0) {
        return;
    }
    const names = objectNames(newlyRefusedPks);
    const one = names.length === 1;
    toast.warning("Nothing Saved", {
        description:
            `${nameListFormat.format(names)} changed after the page opened, so nothing was saved. ` +
            `The page now skips ${one ? "it" : "them"}.`,
        duration: 15000,
    });
};

/**
 * `ModelActionForm`'s default request targets the generic model-action endpoint, which does not
 * accept a `transition_code`. Passing `run-action` sends the request through the workflow
 * execute-transition endpoint instead, with the same dry-run and warning-acknowledgement arguments
 * that `ActionForm` passes to every other model action. A transition code is not a model action,
 * so model info gives it no request method; `run-action` also tells the form not to require one.
 *
 * The workflow endpoint and its responses name each object by its primary key. `ModelActionForm` passes the primary
 * keys of the objects that the form shows as `pks`. For a model with a custom lookup field, it reads them from the rows
 * that it loads by the route's lookup values. For any other model, they are the route's values. Without a `pk`, they
 * are the primary keys of the `fetchState` rows that a host passes.
 *
 * A dry run sends a list of primary keys, even for one object, because only the bulk response names the target state
 * and each object's state. The single-object route runs the same eligibility checks. When `pk` is one value, a confirm
 * sends its object's primary key alone, so the response keeps the single-object shape. When `pk` is a list, even a list
 * of one, or when the targets are the `fetchState` rows, a confirm sends a list of the objects that no run has
 * refused. Its refusal then names each refused object, so the page can skip it. With no primary key, the dry run
 * passes none, so the store rejects it.
 *
 * @param {{dryRun?: boolean, acknowledgeWarnings?: string, pks?: unknown[]}} [options] - Run options from
 *  `ModelActionForm`. `formValues` is not in this signature: this view submits no form values (see the component doc
 *  block above).
 * @returns {Promise<any>} The transition execution result.
 */
const runAction = ({ dryRun = false, acknowledgeWarnings, pks = [] } = {}) => {
    selectedPks.value = pks.map(String);
    let objectPk;
    if (dryRun) {
        objectPk = selectedPks.value.length > 0 ? selectedPks.value : undefined;
    } else if (singlePk.value) {
        objectPk = selectedPks.value[0];
    } else {
        objectPk = movingPks.value;
    }
    const generation = outcomeGeneration;
    const request = workflow.executeTransition(
        props.app,
        props.model,
        objectPk,
        props.action,
        router,
        undefined,
        dryRun,
        acknowledgeWarnings,
    );
    // The form awaits the request itself, so a rejection still reaches it. This branch only records the outcome.
    // A successful confirm records nothing, so the banner keeps its text while the form redirects.
    request.then(
        (body) => {
            if (dryRun && generation === outcomeGeneration) {
                recordOutcome(body, true);
            }
        },
        (error) => {
            if (generation === outcomeGeneration) {
                const earlier = new Set(skippedPks.value);
                recordOutcome(error?.responseData, dryRun);
                if (dryRun) {
                    return;
                }
                if (error instanceof PartialTransitionError) {
                    recordPartlySaved(error);
                } else {
                    warnNothingSaved(skippedPks.value.filter((pk) => !earlier.has(pk)));
                }
            }
        },
    );
    return request;
};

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
            ref="transitionForm"
            :action="action"
            :action-verbose-name="transitionVerboseName"
            :app="app"
            :model="model"
            :pk="pk"
            :fetch-state="fetchState"
            :run-action="runAction"
            :skipped-pks="skippedPks"
            :pk-notices="pkNotices"
            :banner-description="bannerDescription"
            page
            v-bind="omit($attrs, ['class'])"
        >
            <template v-for="(_, slot) in slots" #[slot]="slotProps">
                <slot :name="slot" v-bind="slotProps || {}" />
            </template>
        </model-action-form>
    </div>
</template>
