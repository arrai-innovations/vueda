/**
 * @module use/useActionForm
 * @description Provides submit, cancel, and dry-run logic for action forms. Handles
 * validation gating, error display, warning confirmation (HTTP 409 confirm-then-run), and
 * success/error callbacks. ActionForm uses this internally; callers that want the behaviour
 * without the shell can use it directly.
 */
import { loadingCombine } from "@arrai-innovations/reactive-helpers";
import { toast } from "@arrai-innovations/vue-sonner";
import { useConfirmationController } from "@vueda/use/useConfirmationController.js";
import {
    defaultOnSubmissionWarningsRequireConfirmation,
    defaultOnSubmitNotAnyModified,
} from "@vueda/use/useObjectForm.js";
import { ConfirmationRequiredError, RateLimitedError, ServerFeedbackError } from "@vueda/utils/errors.js";
import isEmpty from "lodash-es/isEmpty.js";
import omit from "lodash-es/omit.js";
import { computed, nextTick, onDeactivated, onUnmounted, reactive, watch } from "vue";
import { isNavigationFailure } from "vue-router";

/**
 * @typedef {object} ActionFormProps
 * @property {(options: { formValues: object, dryRun: boolean, acknowledgeWarnings?: string }) => Promise<any>} [runAction] -
 *  Executes the action. `acknowledgeWarnings` carries the warnings digest of a confirmed retry; implementations should
 *  forward it as the `Acknowledge-Warnings` header (see `useModelAction`).
 * @property {string} [actionSuccessSummary] - Toast text on success.
 * @property {string} [actionErrorSummary] - Toast text on failure.
 * @property {{ errored: boolean, error: Error|null, loading: boolean|undefined }} [fetchState] - Data-fetch status.
 * @property {{ errored: boolean, error: Error|null, loading: boolean|undefined }} [actionState] - Action execution
 *  status.
 * @property {boolean} [hasInput] - Whether the form has input fields that must be validated before submission.
 * @property {boolean} [requireModified] - When `false`, skips the "no changes detected" guard. Defaults to `true`. Set
 *  to `false` for forms that start empty (sign-in, forgot-password) where modification is not a meaningful concept.
 * @property {(reason: "success"|"cancel") => Promise<boolean|import('vue-router').NavigationFailure|void>} [redirectTo] -
 *  Called after success or cancel. Resolve after the navigation finishes. After success, the form stays locked until
 *  it unmounts, so the view it leaves cannot submit again while the destination loads. When the call does not navigate
 *  away, resolve `false` or the navigation failure that `router.push` resolved, and the form unlocks.
 * @property {(response: any) => void} [onSubmissionSuccessHandler] - Replaces the default success toast and redirect.
 * @property {(args: { error: Error, formContext: import('@vueda/use/useForm.js').FormContext, toast: any }) => Promise<boolean>} [onSubmissionErrorHandler] -
 *  Replaces the default error toast.
 * @property {(options: {
 *     error: import('@vueda/utils/errors.js').ConfirmationRequiredError,
 *     formContext: import('@vueda/use/useForm.js').FormContext,
 *     confirmation: import('@vueda/use/useConfirmationController.js').ConfirmationController,
 *     toast: import("@arrai-innovations/vue-sonner").toast
 * }) => Promise<boolean>} [onSubmissionWarningsRequireConfirmation] - Replaces the default handling of a
 *  confirmation-required response (HTTP 409): render the warnings and ask the user via the confirmation
 *  controller. Resolving `true` retries the action once with the warnings acknowledged.
 * @property {boolean} [readyToDryRun] - When `true`, permits the first automatic dry-run validation pass and another
 *  pass when `dryRunTarget` differs from the last run's target. Toggling readiness off and on does not repeat
 *  validation for the same target.
 * @property {string} [dryRunTarget] - Identity of the current dry-run target. A value different from the last run's
 *  target permits another automatic validation pass once `readyToDryRun` is `true`, including when returning to a
 *  previously validated target. Omit it for a caller with no target concept; automatic validation then runs at most
 *  once per `useActionForm` instance, even if readiness toggles.
 */

/**
 * @typedef {object} ActionFormRawState
 * @property {boolean} loading - Whether the action is in flight.
 * @property {boolean} dryRun - Whether the last run was a dry run.
 * @property {boolean} errored - Whether the last action errored.
 * @property {Error|null} error - The error from the last action, if any.
 */

/**
 * @typedef {import('vue').UnwrapNestedRefs<ActionFormRawState>} ActionFormState
 */

/**
 * @typedef {object} ActionFormContext
 * @property {import('vue').ComputedRef<Error|null>} combinedError - Fetch or action error, whichever is present.
 * @property {import('vue').ComputedRef<boolean>} combinedErrored - Whether any error is present.
 * @property {import('vue').ComputedRef<boolean|undefined>} combinedLoading - Combined fetch and action loading state.
 *  Stays set after a successful submit whose success redirect navigated away.
 * @property {import('vue').ComputedRef<boolean>} confirmDisabled - Whether the confirm control should be disabled:
 *  while loading, or while the form has errors other than server errors.
 * @property {import('vue').ComputedRef<boolean>} cancelDisabled - Whether the cancel control should be disabled: while
 *  loading.
 * @property {import('@vueda/use/useConfirmationController.js').ConfirmationController} confirmation - Controller for
 *  the warning confirmation dialog (`ActionForm` binds a `FormConfirmDialog` to it; standalone callers must mount
 *  one, or warned submissions are cancelled).
 * @property {(dryRun?: boolean) => Promise<void>} handleConfirm - Validates and submits the form. A submit marks
 *  every field touched, so each field shows its errors. A dry run leaves the fields untouched and shows only the field
 *  errors of a `400` answer. Does nothing while an action runs or after a successful submit navigated away.
 * @property {(e?: Event) => Promise<void>} handleCancelClick - Cancels and redirects. Does nothing while an action runs
 *  or after a successful submit navigated away.
 */

/**
 * Provides submit, cancel, and dry-run behaviour for action forms. Pass the injected
 * form context and a reactive props-compatible object. `ActionForm` calls this internally;
 * use it directly when you want the logic without the `ActionForm` shell.
 *
 * When the server gates the action behind warning acknowledgement (HTTP 409, surfaced as a
 * `ConfirmationRequiredError` with a digest), the returned `confirmation` controller prompts the
 * user and a confirmed action is retried once with the digest acknowledged. `ActionForm` mounts
 * the `FormConfirmDialog` bound to the controller; standalone callers must render one (or register
 * a custom consumer), otherwise warned submissions fail closed as cancelled.
 *
 * When the server refuses the action with a rate limit (HTTP 429, surfaced as a `RateLimitedError`), the
 * failure toast shows the error's message, and the form shows no error. The submit control stays enabled,
 * because the same action succeeds once the limit resets.
 *
 * @param {import('@vueda/use/useForm.js').FormContext} formContext - The form context providing validation state.
 * @param {import('vue').UnwrapNestedRefs<ActionFormProps>} props - Reactive action form configuration.
 * @returns {ActionFormContext}
 */
export function useActionForm(formContext, props) {
    /** @type {ActionFormState} */
    const localActionState = reactive({
        loading: false,
        dryRun: false,
        errored: false,
        error: null,
    });
    // Widgets read this state from the form context. The user has not submitted anything during a dry run.
    // A form context that a project builds itself may not offer the method.
    formContext.trackSubmitting?.(() => localActionState.loading && !localActionState.dryRun);

    const combinedError = computed(() => props.fetchState?.error || localActionState.error);
    const combinedErrored = computed(() => !!combinedError.value);
    const combinedLoading = computed(() => loadingCombine(props.fetchState?.loading, localActionState.loading));
    // Server errors do not disable confirm: a non-field server error has no field edit that clears it, and the server
    // re-validates each attempt.
    const nonServerErrorCount = computed(() => {
        if (!formContext.state.anyError) {
            return 0;
        }
        return Object.values(formContext.state.errors).filter((value) => !isEmpty(omit(value, "server"))).length;
    });
    const confirmDisabled = computed(() => !!combinedLoading.value || nonServerErrorCount.value > 0);
    const cancelDisabled = computed(() => !!combinedLoading.value);

    let actionPromise = null;
    // Invalidates completions when the shell or target changes.
    // reactive-helpers resolves a cancelled run rather than rejecting
    // it (`false`, or `null` for `executeAction`, with no stored error), so without this a cancelled action would
    // read as a success and toast on its way out.
    let actionGeneration = 0;
    // Set once a successful submit's redirect navigates away. The router keeps this view mounted until the
    // destination is ready, so loading stays set and the handlers refuse input until the form unmounts.
    let navigatedAway = false;

    const confirmation = useConfirmationController({
        noConsumerWarning:
            "useActionForm: an action returned warnings that require confirmation, but no dialog is bound " +
            "to the confirmation controller; treating it as cancelled. ActionForm mounts FormConfirmDialog " +
            "itself; when using useActionForm standalone, render " +
            '<FormConfirmDialog :controller="actionForm.confirmation" /> (or register a custom consumer via ' +
            "confirmation.register()) so the action can be confirmed.",
    });

    const handleError = async (error, dryRun, generation) => {
        if (error instanceof ServerFeedbackError && !(error instanceof ConfirmationRequiredError)) {
            formContext.handleServerFormValidationError(error);
            return;
        }
        if (dryRun) {
            return;
        }
        if (props.onSubmissionErrorHandler) {
            const handled = await props.onSubmissionErrorHandler({ error, formContext, toast });
            if (handled || generation !== actionGeneration) {
                return;
            }
        }
        // A rate-limited request fails only until the limit resets, so the toast is the whole response and the
        // form shows no error.
        if (error instanceof RateLimitedError) {
            toast.error(props.actionErrorSummary || "Action Failed", {
                description: error.message,
                duration: 15000,
            });
            return;
        }
        localActionState.errored = true;
        localActionState.error = error;
        toast.error(props.actionErrorSummary || "Action Failed", {
            description: localActionState.error,
            duration: 15000,
        });
    };

    // Routes a failed attempt. A ConfirmationRequiredError (server 409: valid but unacknowledged
    // warnings) asks the confirmation hook and, if the user confirms, retries once with the warnings
    // digest acknowledged. A changed warning set yields a new digest and re-prompts, so this
    // terminates on either a clean run, a real error, or a cancel. The confirmation flow never runs
    // during the dry-run pre-flight (a pre-flight 409 is dropped by handleError's dry-run
    // early-return), and a 409 without a digest falls through to normal error handling, since
    // retrying without the acknowledgement header would just be gated again, forever.
    const handleActionError = async (error, runArgs, dryRun, generation) => {
        if (!dryRun && error instanceof ConfirmationRequiredError && error.digest != null) {
            const onWarningsRequireConfirmation =
                props.onSubmissionWarningsRequireConfirmation || defaultOnSubmissionWarningsRequireConfirmation;
            const confirmed = await onWarningsRequireConfirmation({ error, formContext, confirmation, toast });
            if (generation !== actionGeneration) {
                return;
            }
            if (confirmed) {
                await performAction({ ...runArgs, acknowledgeWarnings: error.digest }, dryRun, generation);
            } else {
                // Cancelled: the action did not run, but it is not a failure to report. Flag errored
                // (the analogue of useObjectForm's submitErrored) without an error, so no failure
                // banner or toast renders and no redirect fires.
                localActionState.errored = true;
            }
            return;
        }
        await handleError(error, dryRun, generation);
    };

    // Performs one action attempt and routes the outcome; handleActionError recurses back into this
    // for a confirmed retry.
    const performAction = async (runArgs, dryRun, generation) => {
        try {
            actionPromise = props.runAction(runArgs);
            const response = await actionPromise;
            if (generation !== actionGeneration) {
                return;
            }
            if (props.actionState?.errored) {
                await handleActionError(props.actionState.error, runArgs, dryRun, generation);
                return;
            }
            if (dryRun) {
                return;
            }
            if (props.onSubmissionSuccessHandler) {
                props.onSubmissionSuccessHandler(response);
            } else {
                toast.success(props.actionSuccessSummary || "Action Succeeded", {
                    duration: 15000,
                });
                if (props.redirectTo) {
                    const navigated = await props.redirectTo("success");
                    if (generation === actionGeneration && navigated !== false && !isNavigationFailure(navigated)) {
                        navigatedAway = true;
                    }
                }
            }
        } catch (error) {
            if (generation !== actionGeneration) {
                return;
            }
            await handleActionError(error, runArgs, dryRun, generation);
        } finally {
            if (generation === actionGeneration) {
                actionPromise = null;
            }
        }
    };

    const handleConfirm = async (dryRun = false) => {
        if (localActionState.loading) {
            return;
        }
        const generation = actionGeneration;
        if (!dryRun) {
            formContext.setAllTouched();
        }
        localActionState.dryRun = !!dryRun;
        localActionState.loading = true;
        if (props.hasInput && !dryRun) {
            await nextTick();
            if (generation !== actionGeneration) {
                return;
            }
            if (props.requireModified !== false && !formContext.state.anyModified) {
                await defaultOnSubmitNotAnyModified({ toast });
                if (generation === actionGeneration) {
                    localActionState.loading = false;
                }
                return;
            }
            if (nonServerErrorCount.value) {
                const plural = nonServerErrorCount.value > 1;
                toast.warning("Submission Blocked", {
                    description: `Please correct the highlighted error${plural ? "s" : ""}.`,
                    duration: 10000,
                });
                localActionState.loading = false;
                return;
            }
        }

        localActionState.errored = false;
        localActionState.error = null;
        try {
            await performAction({ formValues: formContext.state.submittingValues, dryRun }, dryRun, generation);
        } finally {
            if (generation === actionGeneration && !navigatedAway) {
                localActionState.loading = false;
            }
        }
    };

    const handleCancelClick = async (e) => {
        if (e) {
            e.preventDefault();
            e.stopPropagation();
        }
        if (localActionState.loading) {
            return;
        }
        if (props.redirectTo) {
            await props.redirectTo("cancel");
        }
    };

    const cancelInFlightAction = () => {
        actionGeneration += 1;
        navigatedAway = false;
        actionPromise?.cancel?.();
        actionPromise = null;
        confirmation.cancel();
        localActionState.loading = false;
        localActionState.errored = false;
        localActionState.error = null;
    };
    watch(() => props.dryRunTarget, cancelInFlightAction);
    onDeactivated(cancelInFlightAction);
    onUnmounted(cancelInFlightAction);

    // Latches per `dryRunTarget` so a pre-flight cannot retrigger itself: `readyToDryRun` recomputes to `true`
    // whenever its own dependencies settle (e.g. `useModelAction`'s action-instance idle check, which the dry run
    // itself toggles), not only when the target actually changes. Recording the latch before `handleConfirm` even
    // starts closes that race -- the instance flips to loading only after this returns, so nothing re-reads
    // `readyToDryRun` in between.
    //
    // Immediate because readiness is a state, not an event. A shell whose target pks come from a prop rather than
    // a fetch (ModelActionForm reading `pk` when `fetchState` has not populated) evaluates `readyToDryRun` as true
    // on the very first pass, so a change-only watch never sees an edge and the pre-flight silently never runs.
    let dryRunRanFor = null;
    watch(
        () => [props.readyToDryRun, props.dryRunTarget],
        async ([ready, target]) => {
            if (ready && dryRunRanFor !== target) {
                dryRunRanFor = target;
                await handleConfirm(true);
            }
        },
        { immediate: true },
    );

    return {
        combinedError,
        combinedErrored,
        combinedLoading,
        confirmDisabled,
        cancelDisabled,
        confirmation,
        handleConfirm,
        handleCancelClick,
    };
}
