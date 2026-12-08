<script setup>
import { useList } from "@arrai-innovations/reactive-helpers";
import Button from "@vueda/controls/button/Button.vue";
import LoadingSpinnerInline from "@vueda/display/loading/LoadingSpinnerInline.vue";
import FieldWarningsList from "@vueda/form/confirm/FieldWarningsList.vue";
import TypedConfirmField from "@vueda/form/confirm/TypedConfirmField.vue";
import FormField from "@vueda/form/form-model/FormField.vue";
import FieldMessage from "@vueda/shell/field/FieldMessage.vue";
import "@vueda/theme/vueda-tailwind/views/ModelActionForm.theme.js";
import { useForm } from "@vueda/use/useForm.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { useIsActive } from "@vueda/use/useIsActive.js";
import { useModelAction } from "@vueda/use/useModelAction.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { midSentenceCase, sentenceCase } from "@vueda/utils/case.js";
import { NON_FIELD_ERRORS_KEY } from "@vueda/utils/constants.js";
import { allPagePaginatedListCrudAdaptor } from "@vueda/utils/listCrud.js";
import { hasCustomLookupField, lookupValueOf, lookupValuesListParams } from "@vueda/utils/lookupValues.js";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import ActionForm from "@vueda/views/ActionForm.vue";
import ActionBanner from "@vueda/views/_ActionBanner.vue";
import WidgetReadOnly from "@vueda/widgets/WidgetReadOnly.vue";
import omit from "lodash-es/omit.js";
import {
    computed,
    inject,
    onBeforeUnmount,
    provide,
    reactive,
    ref,
    shallowRef,
    toRef,
    toRefs,
    unref,
    useSlots,
    watch,
} from "vue";

/**
 * Wraps `ActionForm` to execute a named action (such as delete or a custom
 * bulk operation) against one or more model instances. It displays the
 * selected objects, a confirmation message, and handles submission, dry-run
 * validation, and post-action redirect to the appropriate list or detail view.
 *
 * Renders a tone-tracked confirmation card with a banner, a selected-objects
 * chip-row panel, and a confirm-prompt panel. The `page` prop renders the same
 * parts as a routed page instead: the confirm button moves into the sticky
 * action bar and the parts sit in the page gutter, as the detail views lay out
 * a page. The action views and `ViewDestroy` set `page`. The `bare` prop
 * suppresses the card chrome and banner, for a host that wraps the form in a
 * card of its own.
 */

defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    /** Django app label that owns the model. */
    app: {
        type: String,
        required: true,
    },
    /** Django model name the action targets. */
    model: {
        type: String,
        required: true,
    },
    /** Action identifier (e.g. `"delete"` or a custom action name) sent to the server. */
    action: {
        type: String,
        required: true,
    },
    /**
     * The lookup value or lookup values of the objects that the action targets: the value of the model's lookup field
     * (`lookupField` in model info), as the route carries it.
     */
    pk: {
        type: [String, Number, Array],
        default: undefined,
    },
    /**
     * Human-readable action name, such as "send reminder email". It starts the default confirmation prompt, the toast
     * summaries, the banner title, and the confirm button label, which capitalize its first letter and keep the rest as
     * written. Without it, the name is `action` split into lower-case words.
     */
    actionVerboseName: {
        type: String,
        default: undefined,
    },
    /**
     * Toast summary shown on successful action completion. It replaces the default, which is the action's name followed
     * by "succeeded".
     */
    actionSuccessSummary: {
        type: String,
        default: undefined,
    },
    /**
     * Toast summary shown when the action fails. It replaces the default, which is the action's name followed by
     * "failed".
     */
    actionErrorSummary: {
        type: String,
        default: undefined,
    },
    /**
     * Confirmation message shown to the user before submitting. It replaces the default, which is the action's name
     * followed by a question mark, such as "Send reminder email?".
     */
    confirmMessage: {
        type: String,
        default: undefined,
    },
    /**
     * Reactive fetch state of the loaded rows that `pk` names, keyed by primary key. Without it, the form loads those
     * rows itself. A model with a custom lookup field loads them through the `lookup` filter. For such a model, a bulk
     * request sends the loaded rows' primary keys, and the form shows the loading and error state of its own request.
     * When the rows of a model with a custom lookup field load without an error, a `pk` value that no loaded row holds
     * blocks the confirm button. Any other model loads them through the `id` filter. Those rows give the chips their
     * labels, and the request sends the `pk` values, so a `pk` value that the rows leave out does not block the action.
     */
    fetchState: {
        type: Object,
        default: undefined,
    },
    /**
     * reactive-helpers list instance holding the selected objects. Bulk actions use it so a real
     * destroy reconciles the rows the caller is showing. Omit it to use a private transport-only list.
     */
    instanceList: {
        type: Object,
        default: undefined,
    },
    /**
     * Function that runs the action in place of the default request to the model's action URL. It receives the same
     * options as `ActionForm`'s `runAction`, plus `pks`, the primary keys of the objects that the action targets. For a
     * model with a custom lookup field, those keys come from the loaded rows. For any other model, they are the `pk`
     * values. A host that passes it sends the request itself, so the form does not require a request method from model
     * info. `ViewExecuteTransition` uses it to send a workflow transition.
     */
    runAction: {
        type: Function,
        default: undefined,
    },
    /** Optional function to transform form values before they are sent in the request body. */
    transformSubmitDataFn: {
        type: Function,
        default: undefined,
    },
    /**
     * HTTP method to use for the action request, chosen from the write methods that the action's `methodNames` in
     * model info lists. Without it, the form sends `PUT` when `methodNames` lists `put`, and otherwise the first write
     * method that it lists. When `methodNames` does not list the method, or lists no write method, the form runs no
     * dry run, disables the confirm button, and tells the user that only viewing is permitted. Destroy actions ignore
     * this prop and always use `DELETE`.
     */
    requestMethod: {
        type: String,
        default: undefined,
    },
    /** When true, performs a dry-run validation request before the final submission. */
    enableDryRun: {
        type: Boolean,
        default: true,
    },
    /**
     * Sentiment tone that drives the banner and card accents.
     * One of `info` (default confirmations), `success` (activate / restore),
     * `warning` (irreversible non-destructive), or `danger` (destructive).
     * `danger` also gives the default confirm button the destructive tone; the others keep it primary.
     * Routed via `data-tone` on the card root and consumed by Tailwind v4
     * `group-data-[tone=…]/model-action-form:` variants.
     */
    tone: {
        type: String,
        default: "info",
        validator: (value) => ["info", "success", "warning", "danger", "neutral"].includes(value),
    },
    /** Optional banner title; defaults to a sentence built from action + model name. */
    bannerTitle: {
        type: String,
        default: undefined,
    },
    /** Optional banner description; defaults to "Review the selected records before continuing." */
    bannerDescription: {
        type: String,
        default: undefined,
    },
    /**
     * When true, suppress the card chrome and tone-tracked banner, for a host
     * that wraps the form in a card of its own.
     */
    bare: {
        type: Boolean,
        default: false,
    },
    /**
     * When true, the form fills a view's page rather than sitting in a card. The confirm button moves
     * into a top-zone StickyBar beside the page title, and the cancel button is left out, because the
     * view's Go Back action already leaves the page. Without `bare`, the card chrome is also dropped:
     * the banner, selected records, and confirm prompt sit directly in the view's gutter.
     */
    page: {
        type: Boolean,
        default: false,
    },
    /**
     * Literal phrase the operator must type before the confirm button enables.
     * When set, a `TypedConfirmField` renders inside the body (after any
     * `extra-fields` slot content) and the submit button is gated until the
     * typed value matches. Leave undefined to skip the type-to-confirm gate.
     */
    confirmText: {
        type: String,
        default: undefined,
    },
    /**
     * Primary keys of the selected objects that the confirm button leaves out, such as objects that cannot take a
     * workflow transition. Each one stays in the selected list. The selected count and the confirm label count only
     * the objects that the action runs on, and a message explains the skip. The confirm button is disabled when every
     * selected object is skipped. The host's `run-action` decides which objects the request sends.
     */
    skippedPks: {
        type: Array,
        default: () => [],
    },
    /**
     * Information messages keyed by primary key. Each message shows under its selected object, as information,
     * for a fact that needs no action, such as an object that is already in a transition's target state.
     */
    pkNotices: {
        type: Object,
        // A map without a prototype, so a key such as "constructor" finds no notice.
        default: () => Object.create(null),
    },
});

// The embedded ActionForm injects FormContextSymbol and useActionForm calls into it on
// every submit: setAllTouched(), state.submittingValues for the request body, and
// handleServerFormValidationError() to route a 400's field errors back onto the fields.
// Only ViewAction establishes a context of its own (it renders form fields, so it has to
// own one above this component); ViewDestroy and ViewActivate render this component
// directly with nothing above it. Establish one here when none is injected so those views
// have a working form rather than a missing dependency.
//
// A no-op stand-in is not a substitute. ActionForm builds its validation summary from
// state.errors and gates submit on state.anyError, so against a stub a server 400 would
// leave both empty: a generic toast, no per-field messages, and a submit button still
// enabled for the same rejection. The `extra-fields` slot has the same problem, since
// fields placed there would fall back to useField's per-field local context and never
// reach submittingValues.
//
// Provide only when absent: ViewAction's context sits above this component and must keep
// serving its own fields.
const injectedFormContext = inject(FormContextSymbol, null);
const formContext = injectedFormContext ?? useForm({});
if (!injectedFormContext) {
    provide(FormContextSymbol, formContext);
}

// A host that loads the rows passes them as `fetchState`. Without one, the form loads the rows that `pk` names
// through the filter that `lookupValuesListParams` picks. The loaded rows give each chip its formatted name. For a
// model with a custom lookup field, they also carry the primary keys that a bulk request sends. The lookup list uses
// the action's model config, so it is created after `useModelAction`. It sits in a ref, so the effective fetch state
// follows the list once the list exists.
const isActive = useIsActive();
/** @type {import('vue').ShallowRef<ReturnType<typeof useList>|null>} */
const selectedObjectsLookup = shallowRef(null);
const effectiveFetchState = computed(() => props.fetchState ?? selectedObjectsLookup.value?.state);

const modelAction = useModelAction(reactive({ ...toRefs(props), fetchState: effectiveFetchState }));
const modelConfig = modelAction.modelConfig;
const lookupValues = computed(() =>
    (Array.isArray(props.pk) ? props.pk : [props.pk]).filter((value) => value != null && value !== ""),
);
if (!props.fetchState) {
    selectedObjectsLookup.value = useList({
        props: reactive({
            target: { app: toRef(props, "app"), model: toRef(props, "model") },
            pkKey: computed(() => modelConfig.info?.pk ?? "id"),
            params: computed(() => lookupValuesListParams(modelConfig.info, lookupValues.value)),
            intendToList: computed(
                () => !!(isActive.value && lookupValues.value.length > 0 && modelConfig.loading === false),
            ),
        }),
        handlers: { list: allPagePaginatedListCrudAdaptor },
    });
}
// `ActionForm` shows the loading and error state of the rows that the action needs. A host's rows always count. The
// form's own rows count for a model with a custom lookup field, because its route carries lookup values and the
// primary keys that the action sends come from those rows. For any other model, the route carries the primary keys,
// so a failed request of the form's own rows leaves the chips showing primary keys, and the action can still run.
const actionFormFetchState = computed(() =>
    hasCustomLookupField(modelConfig.info) ? effectiveFetchState.value : props.fetchState,
);
const {
    pks,
    pksAsString,
    pkCount,
    objectsMap,
    missingMessage,
    modelVerboseName,
    actionSuccessSummary: actionSuccessSummaryComputed,
    actionErrorSummary: actionErrorSummaryComputed,
    confirmMessage: computedConfirmMessage,
    bannerTitle: computedBannerTitle,
    bannerDescription: computedBannerDescription,
    bannerIconName,
    readyToDryRun: dryRun,
    dryRunTarget,
    requestMethod: actionRequestMethod,
    viewOnly,
    viewOnlyMessage,
} = modelAction.state;
const redirectTo = modelAction.redirectTo;

/**
 * The label of a chip whose record has no formatted name: the record's lookup value, which the user knows from the
 * record's address. A record that has not loaded shows its primary key.
 *
 * @param {string} targetPk - The record's primary key, as a string.
 * @returns {string|number} The chip label.
 */
const chipFallbackLabel = (targetPk) => lookupValueOf(modelConfig.info, objectsMap.value.get(targetPk)) ?? targetPk;
// A host `runAction` also receives the primary keys of the targeted objects, so it can send them.
const hostRunAction = computed(() =>
    props.runAction ? (options = {}) => props.runAction({ ...options, pks: [...unref(pks)] }) : undefined,
);
// The confirm button names the action it runs, in sentence case, so a reader who skips the prompt
// still sees what pressing it does.
// Only skipped keys that are still selected count, so a stale entry cannot push the counts below zero.
const skippedCount = computed(() => {
    const skipped = new Set(props.skippedPks.map(String));
    return pksAsString.value.filter((pk) => skipped.has(pk)).length;
});
const runCount = computed(() => pkCount.value - skippedCount.value);
// With objects skipped, the label adds how many of the selected objects the action runs on, so the
// button never reads as acting on the whole selection.
const confirmLabel = computed(() => {
    const label = sentenceCase(unref(modelAction.state.actionVerboseNameLowerCase));
    return skippedCount.value > 0 ? `${label} (${runCount.value} of ${pkCount.value})` : label;
});
// With nothing left to run, the confirm button is disabled, so the message offers only Go Back.
const skippedMessage = computed(() => {
    const count = skippedCount.value;
    const name = unref(modelVerboseName);
    if (runCount.value === 0) {
        const verb = midSentenceCase(unref(modelAction.state.actionVerboseNameLowerCase));
        const subject = count === 1 ? `The selected ${name} is` : `All of the selected ${name} are`;
        const message = `${subject} skipped, so there is nothing to ${verb}.`;
        // A single primary key comes from a detail page, which has no selection to change.
        return Array.isArray(props.pk) || count > 1 ? `${message} Go back to change your selection.` : message;
    }
    const pronoun = count === 1 ? "it" : "them";
    return (
        `${count} of the selected ${name} will be skipped. Go back to change your selection, ` +
        `or click "${confirmLabel.value}" to continue without ${pronoun}.`
    );
});
const defaultRunAction = modelAction.runAction;
const theme = useTheme("ModelActionForm", props, reactive({ page: toRef(props, "page") }));
const icon = useIcons("ModelActionForm", props);
const slots = useSlots();

const typedConfirmInput = ref("");
watch(dryRunTarget, () => {
    typedConfirmInput.value = "";
    if (!injectedFormContext) {
        formContext.reset();
    }
});
const typedConfirmMatch = computed(() => typedConfirmInput.value === props.confirmText);
const typedConfirmGateBlocking = computed(() => !!props.confirmText && !typedConfirmMatch.value);
const confirmBlocked = computed(
    () =>
        typedConfirmGateBlocking.value ||
        !unref(pks).length ||
        (!props.runAction && !actionRequestMethod.value) ||
        (pkCount.value > 0 && runCount.value === 0),
);

// A `pk` value that no loaded row holds blocks the action. The form shows `missingMessage` as its own form-level error,
// which also disables the confirm button. A reset of the form clears its errors, so the watch also follows the stored
// error, and it stores the message again while a value is still missing.
const MISSING_OBJECTS_ERROR_CODE = "missing_objects";
const storedMissingMessage = () => formContext.state.errors[NON_FIELD_ERRORS_KEY]?.[MISSING_OBJECTS_ERROR_CODE];
watch(
    () => [missingMessage.value, storedMissingMessage()],
    ([message, storedMessage]) => {
        if (message && storedMessage !== message) {
            formContext.updateError(NON_FIELD_ERRORS_KEY, MISSING_OBJECTS_ERROR_CODE, message);
        } else if (!message && storedMessage) {
            formContext.deleteError(NON_FIELD_ERRORS_KEY, MISSING_OBJECTS_ERROR_CODE);
        }
    },
    { immediate: true },
);
// A host that passes its form context keeps it after this form unmounts, so the error leaves with the form.
onBeforeUnmount(() => {
    if (storedMissingMessage()) {
        formContext.deleteError(NON_FIELD_ERRORS_KEY, MISSING_OBJECTS_ERROR_CODE);
    }
});

/**
 * Normalizes the confirmation dialog's raw warnings mapping into one display group per warned
 * object. `bulk` (from the confirmation controller's `ConfirmationRequiredError`, forwarded
 * through `ActionForm`'s `form-confirm-dialog-warnings` slot) reports which shape `warnings` is
 * actually in -- the request that produced it, not the current selection count, since a custom
 * `run-action` can issue a bulk request regardless of how many objects are selected. A bulk
 * action's `warnings` is keyed by object id (`{ [pk]: {field: [messages]} }`); a single-object
 * action's `warnings` is already one object's field-messages mapping, so it becomes the sole
 * group, with no pk to resolve a display name for.
 *
 * A bulk mapping can also hold message lists keyed by field rather than by object: an
 * `@action(confirm=True)` gate sends `{ non_field_errors: [message] }` on its bulk route too.
 * Those entries form one leading group with no pk, so a field key is never read as an object id.
 */
const resolveWarningGroups = (warnings, bulk) => {
    if (!bulk) {
        return [{ pk: undefined, fieldMessages: warnings }];
    }
    const groups = [];
    const unkeyedMessages = {};
    for (const [key, value] of Object.entries(warnings ?? {})) {
        if (Array.isArray(value)) {
            unkeyedMessages[key] = value;
        } else {
            groups.push({ pk: key, fieldMessages: value });
        }
    }
    if (Object.keys(unkeyedMessages).length) {
        groups.unshift({ pk: undefined, fieldMessages: unkeyedMessages });
    }
    return groups;
};

defineExpose({
    /**
     * The selected records that the form has fetched, keyed by primary key as a string. A host reads a record's
     * `formatted_name` from it to name the record in its own messages. A record that is not fetched yet has no entry.
     */
    objectsMap,
});
</script>

<template>
    <action-form
        :fetch-state="actionFormFetchState"
        :redirect-to="redirectTo"
        :run-action="hostRunAction ?? defaultRunAction"
        :ready-to-dry-run="dryRun"
        :dry-run-target="dryRunTarget"
        v-bind="$attrs"
        :action-error-summary="actionErrorSummaryComputed"
        :action-success-summary="actionSuccessSummaryComputed"
        :page="page"
        :cancel-button="!page"
    >
        <template
            v-for="(_, slot) in omit(slots, [
                'action-form-inner',
                'confirm-button',
                'form-confirm-dialog-warnings',
                'warning-entry',
            ])"
            #[slot]="slotProps"
        >
            <slot :name="slot" v-bind="slotProps || {}" />
        </template>
        <template #confirm-button="slotProps">
            <!-- @slot [confirm-button] Override the confirm button. Receives `ActionForm`'s `confirm-button` slot props, with `label` set to the action's name and `disabled` also true while the typed confirmation does not match, the action cannot run, or every selected object is skipped. When objects are skipped, `label` ends with the count of objects that the action runs on, such as "Approve (2 of 3)". `runCount` is the number of objects that the action runs on, `selectedCount` the number of selected objects, and `skippedCount` the number that `skippedPks` leaves out. `requestMethod` is the HTTP method that the default request sends, and it is `null` when the user may not run the action, so a host can hide the button instead of disabling it. With the `runAction` prop, the host decides whether the action can run. -->
            <slot
                v-if="$slots['confirm-button']"
                name="confirm-button"
                v-bind="{
                    ...slotProps,
                    label: confirmLabel,
                    disabled: slotProps.disabled || confirmBlocked,
                    requestMethod: actionRequestMethod,
                    runCount,
                    selectedCount: pkCount,
                    skippedCount,
                }"
            />
            <Button
                v-else
                type="submit"
                :form="slotProps.form"
                :tone="tone === 'danger' ? 'destructive' : 'primary'"
                :disabled="slotProps.loading || slotProps.disabled || confirmBlocked"
            >
                <LoadingSpinnerInline v-if="slotProps.loading" />
                {{ confirmLabel }}
            </Button>
        </template>
        <template #action-form-inner="{ combinedLoading }">
            <component
                :is="bare ? 'div' : 'section'"
                :class="bare ? theme('bare') : theme('card')"
                :style="theme.hideStyle?.value"
                :data-tone="bare ? undefined : tone"
                :data-qa="bare ? undefined : 'model-action-form-card'"
            >
                <!-- @slot [action-banner] Override the tone-tracked banner shown above the confirmation body. Only rendered when `bare` is false. -->
                <slot
                    v-if="!bare"
                    name="action-banner"
                    :tone="tone"
                    :title="computedBannerTitle"
                    :description="computedBannerDescription"
                    :action="action"
                    :pk-count="pkCount"
                    :model-verbose-name="modelVerboseName"
                >
                    <action-banner
                        :theme="theme"
                        :icon="icon"
                        :icon-name="bannerIconName"
                        :title="computedBannerTitle"
                        :description="computedBannerDescription"
                        banner-qa="model-action-form-banner"
                        title-qa="model-action-form-banner-title"
                        description-qa="model-action-form-banner-desc"
                    >
                        <!-- @slot [banner-meta] Optional mono meta strip rendered below the banner description (e.g. "action archive · scope 4 selected"). -->
                        <div
                            v-if="$slots['banner-meta']"
                            :class="theme('bannerMeta')"
                            data-qa="model-action-form-banner-meta"
                        >
                            <slot name="banner-meta" :tone="tone" :action="action" :pk-count="pkCount" />
                        </div>
                    </action-banner>
                </slot>
                <div :class="theme('body')" data-qa="model-action-form-body">
                    <div :class="theme('selectedObjects')" data-qa="action-form-selected-objects" data-tone="neutral">
                        <!-- @slot [selected-objects] Override the list of selected objects shown above the confirmation form. -->
                        <slot
                            :loading="combinedLoading"
                            name="selected-objects"
                            :objects="objectsMap"
                            :pks="pksAsString"
                            :theme="theme"
                        >
                            <div :class="theme('selectedHead')">
                                <span :class="theme('selectedObjectsLabel')">
                                    Selected {{ unref(modelVerboseName) }}
                                </span>
                                <span
                                    v-if="pkCount > 0"
                                    :class="theme('selectedHeadCount')"
                                    data-qa="action-form-selected-count"
                                >
                                    {{ runCount }} of {{ pkCount }} selected
                                </span>
                            </div>
                            <div v-if="combinedLoading">
                                <p>Loading objects...</p>
                            </div>
                            <ul v-else :class="theme('list')" data-qa="action-form-list">
                                <li
                                    v-for="targetPk in pksAsString"
                                    :key="targetPk"
                                    :class="theme('listItem')"
                                    data-qa="action-form-list-item"
                                >
                                    <form-field
                                        :field-value="targetPk"
                                        :hide-label="true"
                                        :label="targetPk"
                                        :name="targetPk"
                                        :read-only="true"
                                    >
                                        <widget-read-only
                                            :app="app"
                                            :foreign-key-obj="objectsMap.get(targetPk)"
                                            :invalid="false"
                                            :loading="combinedLoading"
                                            :model="model"
                                            :warning="false"
                                        >
                                            <template #link-item="linkItemSlotProps">
                                                <!-- @slot [link-item] Override the link rendered for each selected object in the default list. -->
                                                <slot name="link-item" v-bind="linkItemSlotProps" />
                                            </template>
                                        </widget-read-only>
                                        <!-- Inside the field, so the notice sits below the name, where a refusal error sits. -->
                                        <field-message
                                            v-if="pkNotices[targetPk]"
                                            severity="info"
                                            :messages="[pkNotices[targetPk]]"
                                            data-qa="action-form-list-item-notice"
                                        />
                                    </form-field>
                                    <span
                                        v-if="!objectsMap.get(targetPk)?.formatted_name"
                                        :class="theme('listItemPk')"
                                        data-qa="action-form-list-item-pk"
                                    >
                                        {{ chipFallbackLabel(targetPk) }}
                                    </span>
                                </li>
                            </ul>
                        </slot>
                    </div>
                    <div :class="theme('message')" data-qa="action-form-message">
                        <!-- @slot [view-only-message] Override the message shown in place of the confirmation prompt when the action cannot be executed. Receives `message`, the default text. -->
                        <slot v-if="viewOnly" name="view-only-message" :message="viewOnlyMessage">
                            <p :class="theme('messageText')" data-qa="action-form-view-only-message">
                                {{ viewOnlyMessage }}
                            </p>
                        </slot>
                        <!-- @slot [confirm-message] Override the confirmation prompt shown before submitting. The default prompt is hidden when `skippedPks` leaves out every selected object, because the `skipped-message` text then replaces it. Content that a project puts in this slot always shows. -->
                        <slot v-else name="confirm-message">
                            <p v-if="runCount > 0 || pkCount === 0" :class="theme('messageText')">
                                {{ computedConfirmMessage }}
                            </p>
                        </slot>
                        <!-- @slot [skipped-message] Override the message shown when `skippedPks` leaves selected objects out. Receives `message`, the default text, and `label`, `runCount`, `selectedCount`, and `skippedCount`, the values that the confirm button receives. -->
                        <slot
                            v-if="!viewOnly && skippedCount > 0"
                            name="skipped-message"
                            :message="skippedMessage"
                            :label="confirmLabel"
                            :run-count="runCount"
                            :selected-count="pkCount"
                            :skipped-count="skippedCount"
                        >
                            <p :class="theme('messageText')" data-qa="action-form-skipped-message">
                                {{ skippedMessage }}
                            </p>
                        </slot>
                    </div>
                    <!-- @slot [extra-fields] Additional FormField inputs rendered below the confirm prompt, inside the card body. -->
                    <div v-if="$slots['extra-fields']" :class="theme('extraFields')" data-qa="action-form-extra-fields">
                        <slot name="extra-fields" :loading="combinedLoading" :pks="pksAsString" :objects="objectsMap" />
                    </div>
                    <typed-confirm-field v-if="confirmText" v-model="typedConfirmInput" :expected-value="confirmText" />
                </div>
            </component>
        </template>
        <!--
            Overrides ActionForm's `form-confirm-dialog-warnings` slot (in turn FormConfirmDialog's
            `warnings` slot). `resolveWarningGroups` normalizes a bulk action's per-object-id
            warnings and a single-object action's plain warnings into the same one-group-per-object
            shape, so this renders both identically: each group's display name resolves via the same
            WidgetReadOnly link used by the selected-objects list above (omitted for the single,
            unkeyed group), and each group's own field-messages mapping renders via
            `FieldWarningsList. The `warning-entry` slot forwards to every group's
            `FieldWarningsList`, with `pk` added to its scope (`undefined` for the single, unkeyed
            group) so a consumer can tell which warned object it's rendering for.
        -->
        <template #form-confirm-dialog-warnings="{ warnings, bulk }">
            <slot
                name="form-confirm-dialog-warnings"
                :warnings="warnings"
                :bulk="bulk"
                :normalized-warnings="resolveWarningGroups(warnings, bulk)"
                data-qa="model-action-form-confirm-warning-group"
                :class="theme('confirmWarningGroup')"
            >
                <div
                    v-for="group in resolveWarningGroups(warnings, bulk)"
                    :key="group.pk ?? 'single'"
                    :class="theme('confirmWarningGroup')"
                    data-qa="model-action-form-confirm-warning-group"
                >
                    <div v-if="group.pk" :class="theme('confirmWarningLabel')">
                        <widget-read-only
                            :app="app"
                            :foreign-key-obj="objectsMap.get(group.pk)"
                            :invalid="false"
                            :model="model"
                            :warning="false"
                        >
                            <template #link-item="linkItemSlotProps">
                                <slot name="link-item" v-bind="linkItemSlotProps" />
                            </template>
                        </widget-read-only>
                    </div>
                    <field-warnings-list
                        :messages="group.fieldMessages"
                        :field-details="modelConfig?.config?.fieldDetails"
                    >
                        <!-- @slot [warning-entry] Override one warned object's field's entire warning layout; receives FieldWarningsList's `entry` slot scope (`field`, `label`, `messages`) plus `pk`. -->
                        <template v-if="$slots['warning-entry']" #entry="entrySlotProps">
                            <slot name="warning-entry" v-bind="{ ...entrySlotProps, pk: group.pk }" />
                        </template>
                    </field-warnings-list>
                </div>
            </slot>
        </template>
    </action-form>
</template>
