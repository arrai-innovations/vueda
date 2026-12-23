/**
 * @module use/useObjectForm
 * @description Bridges a generic form context with an object instance, handling submission, redirection, and
 *  unsaved-change warnings.
 */
import { useLoadingError } from "@arrai-innovations/reactive-helpers";
import { toast } from "@arrai-innovations/vue-sonner";
import { storeUser } from "@vueda/stores/storeUser.js";
import { useConfirmationController } from "@vueda/use/useConfirmationController.js";
import { useLeaveUnload } from "@vueda/use/useLeaveUnload.js";
import { sentenceCase } from "@vueda/utils/case.js";
import {
    DETAIL_VIEW_CRUD_NAME,
    LIST_VIEW_CRUD_NAME,
    REAUTHENTICATION_FLOW_IDS,
    VALIDATION_SUMMARY_ANCHOR,
} from "@vueda/utils/constants.js";
import { ConfirmationRequiredError, ServerFeedbackError } from "@vueda/utils/errors.js";
import { comparableLookupValue } from "@vueda/utils/lookupValues.js";
import { recordSubmittedRows, toListIndexPaths } from "@vueda/utils/submittedPaths.js";
import isEmpty from "lodash-es/isEmpty.js";
import omit from "lodash-es/omit.js";
import pick from "lodash-es/pick.js";
import { getActivePinia } from "pinia";
import { computed, nextTick, onScopeDispose, reactive, watch } from "vue";
import { useRouter } from "vue-router";

/**
 * A function that picks where to send the user after a successful save. It receives the saved object and an object
 * whose `isUpdate` is `true` for an update and `false` for a create. It returns a `RedirectAfterResult`, which the form
 * handles in the same way as a `redirectAfter` value that is not a function.
 *
 * @typedef {(object: object, context: { isUpdate: boolean }) => RedirectAfterResult} RedirectAfterFunction
 */

/**
 * The value that a redirect function returns. It is one of these values:
 *
 * - `"list"` opens the model's list view.
 * - `"read"` opens the saved object's read view.
 * - `"update"` opens the saved object's update view.
 * - `null` keeps the user on the page.
 * - A route location object opens that location.
 *
 * The function may also return a promise that resolves to one of these values. Any other result, such as a path string
 * or `undefined` from a function with no `return`, is a mistake in the function. The form still shows the success
 * toast, and it keeps the user on the page. It also shows an error toast and logs an error to the console.
 *
 * @typedef {'list'|'update'|'read'|null|RedirectAfterLocation|
 *  Promise<'list'|'update'|'read'|null|RedirectAfterLocation>} RedirectAfterResult
 */

/**
 * A route location object for `router.push`, such as `{ name: "notice" }` or `{ path: "/notices" }`.
 *
 * @typedef {import('vue-router').RouteLocationAsRelative|import('vue-router').RouteLocationAsPath} RedirectAfterLocation
 */

/**
 * Where an object form sends the user after a successful save. It accepts these values:
 *
 * - `"list"` opens the model's list view.
 * - `"read"` opens the saved object's read view.
 * - `"update"` opens the saved object's update view.
 * - `null` keeps the user on the page.
 * - A route location object opens that location.
 * - A function returns the destination. The form awaits the function before it shows the success toast.
 *
 * A string always names one of the views above. A path goes in a route location object.
 *
 * @typedef {'list'|'update'|'read'|null|RedirectAfterLocation|RedirectAfterFunction} RedirectAfter
 */

/**
 * @typedef {object} ObjectFormRawProps
 * @property {string} app - The app name.
 * @property {string} model - The model name.
 * @property {string} verboseName - The verbose name of the model.
 * @property {RedirectAfter} redirectAfter - Where the form sends the user after a successful save.
 * @property {string[]} [submitFields] - Field paths to send in the request body. A top-level name sends that
 *  field's whole value; a dotted path sends only that nested value. When omitted, every non-ignored form value
 *  is sent.
 * @property {string} [primaryKeyField] - The name of the model's primary key field.
 * @property {string|number} [primaryKey] - The primary key of the object that the form edits. When the caller passes it
 *  with `primaryKeyField`, an update body carries it under that name. The update request's URL carries the instance's
 *  `pk`, the value that the route names.
 */

/**
 * @typedef {import('vue').UnwrapNestedRefs<ObjectFormRawProps>} ObjectFormProps
 */

/**
 * @typedef {object} ObjectFormRawState
 * @property {boolean|undefined} loading - Whether the object form is submitting. Does not include object loading.
 * @property {Error|null} error - The error that occurred.
 * @property {boolean} errored - Whether an error occurred.
 * @property {boolean} submitErrored - Whether an error occurred, regardless of it being handled or not.
 * @property {string} app - The app name.
 * @property {string} model - The model name.
 * @property {string} verboseName - The verbose name of the model.
 * @property {boolean} modified - Whether the form has changes from the initial values.
 * @property {string} firstErrorField - The name of the first field with an error.
 * @property {RedirectAfter} redirectAfter - Where the form sends the user after a successful save.
 * @property {string} pkKey - The primary key field name.
 * @property {string} pk - The primary key value.
 * @property {object} object - The object being edited.
 */

/**
 * @typedef {import('vue').UnwrapNestedRefs<ObjectFormRawState>} ObjectFormState
 */

/**
 * Type for handling when there are no changes detected upon submission attempt.
 * @typedef {(options: {
 *     formContext: FormContext,
 *     toast: import("@arrai-innovations/vue-sonner").toast
 * }) => Promise<boolean>} OnSubmitNotAnyModified
 */

/**
 * Type for handling submission when form errors are present.
 * @typedef {(options: {
 *     formContext: FormContext,
 *     toast: import("@arrai-innovations/vue-sonner").toast
 * }) => Promise<boolean>} OnSubmitAnyError
 */

/**
 * Type for handling errors during form submission. Return true once the error has been rendered into
 * field/toast feedback, so it counts as ingested and does not also become the form's own visible
 * error. Return false (or leave the promise resolving to a falsy value, as with an override that
 * doesn't recognize the error) to have it become `state.error` instead, since `performAndHandle`
 * clears it off the submission instance either way; do not rely on reading the error back off the
 * submission `instanceObject` afterwards.
 * @typedef {(options: {
 *     error: Error,
 *     formContext: FormContext,
 *     toast: import("@arrai-innovations/vue-sonner").toast,
 *     isUpdate: boolean,
 *     state: ObjectFormState
 * }) => Promise<Boolean>} OnSubmissionError
 */

/**
 * Type for handling successful form submission.
 * @typedef {(options: {
 *     isUpdate: boolean,
 *     state: ObjectFormState,
 *     toast: import("@arrai-innovations/vue-sonner").toast,
 *     router: import("vue-router").Router,
 *     formContext: FormContext
 * }) => Promise<void>} OnSubmissionSuccess
 */

/**
 * Default implementation for onSubmitNotAnyModified hook.
 *
 * @param {object} options
 * @param {import("@arrai-innovations/vue-sonner").toast} options.toast
 * @returns {Promise<boolean>} True if the submission should be stopped.
 */
export const defaultOnSubmitNotAnyModified = async ({ toast }) => {
    toast.info("No Changes Detected", {
        description: "Please modify the fields before submitting.",
        duration: 15000,
    });
    return true;
};

/**
 * Picks the submitted fields from the form's submitting values.
 *
 * A dotted entry, such as `address.city`, narrows a nested value. A field that the form submits as `null`, such as a
 * saved singular inline object marked for removal, has nothing inside it to pick. Lodash `pick` would then leave the
 * field out of the body, and the save would keep the object. This function sends that field as `null` instead.
 *
 * Only a top-level field counts. The server accepts a `null` single relation only for the relations that the view's
 * serializer expands. A field that is `null` without the mark stays out of the body, as `pick` leaves it.
 *
 * @param {object} submittingValues - The form's values for submission.
 * @param {string[]} submitFields - The field paths to send.
 * @param {{[path: string]: true}} submittedAsNull - The fields that the form submits as `null`.
 * @returns {object} The body's values.
 */
function pickSubmitFields(submittingValues, submitFields, submittedAsNull) {
    const picked = pick(submittingValues, submitFields);
    for (const path of Object.keys(submittedAsNull ?? {})) {
        if (/[.[]/.test(path) || path in picked || submittingValues[path] !== null) {
            continue;
        }
        if (submitFields.some((field) => field.startsWith(`${path}.`) || field.startsWith(`${path}[`))) {
            picked[path] = null;
        }
    }
    return picked;
}

/**
 * Returns the values that a save request sends in its body.
 *
 * The values come from the form's submitting values. When `submitFields` is given, the body holds only those field
 * paths. A top-level field that the form submits as `null` stays in the body as `null`.
 *
 * Create and update views also read this body to choose the relations that the request names in its expand parameter.
 *
 * @param {FormContext} formContext - The form whose values the request sends.
 * @param {string[]|undefined} submitFields - The field paths to send. When omitted, the body holds every submitting
 *  value.
 * @returns {object} The body's values.
 */
export function objectFormSubmitValues(formContext, submitFields) {
    const submittingValues = formContext.state.submittingValues;
    return submitFields
        ? pickSubmitFields(submittingValues, submitFields, formContext.state.submittedAsNull)
        : submittingValues;
}

/**
 * Default implementation for onSubmitAnyError hook.
 *
 * @param {object} options
 * @param {import("@arrai-innovations/vue-sonner").toast} options.toast
 * @param {FormContext} options.formContext
 * @returns {Promise<boolean>} True if the submission should be stopped.
 */
export const defaultOnSubmitAnyError = async ({ state, formContext, toast }) => {
    // Neither an ignored field nor a field submitted as null sends its children's values, so errors
    // on those paths cannot apply to the request.
    const skippedPaths = Object.keys(formContext.state.submittedAsNull ?? {});
    if (formContext.state.anyIgnored) {
        skippedPaths.push(
            ...Object.entries(formContext.state.ignored)
                .filter(([, value]) => value === true)
                .map(([key]) => key),
        );
    }
    const errors = Object.entries(formContext.state.errors).filter(
        ([key]) => !skippedPaths.some((skipped) => key === skipped || key.startsWith(`${skipped}.`)),
    );

    const nonServerErrors = errors
        .map(([key, value]) => [key, omit(value, "server")])
        .filter(([, value]) => !isEmpty(value));
    // if there are server errors, they should disappear on blur of that field.
    // if there are server messages on one field related to multiple, you might resolve the issue by
    //  changing a difference field.
    // let them recheck with the server if only server validation errors exist.
    if (nonServerErrors.length) {
        const plural = nonServerErrors.length > 1;
        // no submission if there are errors
        toast.warning("Pre-save Validation Failed", {
            description: `Please correct the error${plural ? "s" : ""} indicated.`,
            duration: 15000,
        });
        const elementsByName = document.getElementsByName(state.firstErrorField);
        if (elementsByName.length) {
            const el = elementsByName[0];
            el.scrollIntoView({ behavior: "smooth", block: "center" });
        }
        return true;
    }
    return false;
};

/**
 * Default implementation for onSubmissionError hook.
 *
 * @param {object} options
 * @param {ObjectFormState} options.state - The form state.
 * @param {Error} options.error - The error that occurred.
 * @param {FormContext} options.formContext - The form context.
 * @param {import("@arrai-innovations/vue-sonner").toast} options.toast - The toast service.
 * @returns {Promise<boolean>} - True if the error is a recognized, ingestible form error and has been
 *  handled (rendered into field/toast feedback). False if it should instead surface as the form's
 *  visible save-failure error (e.g. a permission refusal, server failure, or network failure).
 */
export const defaultOnSubmissionError = async ({ state, error, formContext, toast }) => {
    if (error instanceof ServerFeedbackError && !(error instanceof ConfirmationRequiredError)) {
        formContext.handleServerFormValidationError(error);
        const count = Object.keys(error.errors).length;
        if (count === 0) {
            // `useObjectForm` drops the errors for rows that the user removed during the save. When it dropped every
            // error, no field shows one.
            toast.warning("Save Validation Failed", {
                description: "The server reported errors only for rows that are no longer in the form. Save again.",
                duration: 15000,
            });
            return true;
        }
        const plural = count > 1 ? "s" : "";
        // The non-field error alert and the validation summary, with their anchors, render only once the errors do.
        await nextTick();
        // Scroll to the first error's own anchor only when the reader can see that error there. Otherwise the
        // validation summary lists it, so scroll there.
        const field = state.firstErrorField;
        const fieldAnchor =
            field && formContext.isErrorShownInPlace(field) ? document.getElementsByName(field)[0] : undefined;
        const summaryAnchor = fieldAnchor ? undefined : document.getElementsByName(VALIDATION_SUMMARY_ANCHOR)[0];
        let description = `Please review the new error${plural} displayed.`;
        if (fieldAnchor) {
            description = `${description} You have been scrolled to the first error.`;
        } else if (summaryAnchor) {
            description = `Please review the error${plural} listed at the top of the form.`;
        }
        toast.warning("Save Validation Failed", { description, duration: 15000 });
        (fieldAnchor ?? summaryAnchor)?.scrollIntoView({ behavior: "smooth", block: "center" });
        return true;
    }
    return false;
};

/**
 * Type for handling a submission that the server reports requires confirmation (HTTP 409): the
 * change is valid but carries unacknowledged advisory warnings.
 * @typedef {(options: {
 *     error: import('@vueda/utils/errors.js').ConfirmationRequiredError,
 *     formContext: FormContext,
 *     confirmation: import('@vueda/use/useConfirmationController.js').ConfirmationController,
 *     toast: import("@arrai-innovations/vue-sonner").toast,
 *     state: ObjectFormState
 * }) => Promise<boolean>} OnSubmissionWarningsRequireConfirmation
 */

/**
 * Default implementation for onSubmissionWarningsRequireConfirmation hook.
 *
 * Renders the server warnings into the form (as messages) so they are visible behind the dialog,
 * then opens the confirmation controller and resolves to the user's choice. Returning `true`
 * triggers a single resubmission that acknowledges the warnings; `false` leaves the form unsaved
 * with the warnings still displayed.
 *
 * @param {object} options
 * @param {import('@vueda/utils/errors.js').ConfirmationRequiredError} options.error - The 409 error.
 * @param {FormContext} options.formContext - The form context.
 * @param {import('@vueda/use/useConfirmationController.js').ConfirmationController} options.confirmation - The
 *  confirmation dialog controller.
 * @returns {Promise<boolean>} - True if the user confirmed and the save should be retried.
 */
export const defaultOnSubmissionWarningsRequireConfirmation = async ({ error, formContext, confirmation }) => {
    showConfirmationWarnings({ error, formContext, confirmation });
    return await confirmation.request(error.messages, { bulk: error.bulk });
};

/**
 * Shows a 409's warnings in the form in place of the previous prompt's warnings.
 *
 * The confirmation controller still holds the previous prompt's warnings. Clearing them first keeps a changed warning
 * set from leaving stale messages on fields that the server no longer warns about. `clearServerErrors` removes only
 * the server's entry, so local validation messages stay.
 *
 * @param {object} options
 * @param {ConfirmationRequiredError} options.error - The 409 whose warnings the form shows.
 * @param {FormContext} options.formContext - The form that shows the warnings.
 * @param {import('@vueda/use/useConfirmationController.js').ConfirmationController} options.confirmation - The
 *  confirmation controller that holds the previous prompt's warnings.
 */
function showConfirmationWarnings({ error, formContext, confirmation }) {
    Object.keys(confirmation.messages ?? {}).forEach((name) => formContext.clearServerErrors(name));
    formContext.handleServerFormValidationError(error);
}

/**
 * Whether a value is one that `RedirectAfterResult` lists, after the hook awaits it.
 *
 * @param {*} value - The value that a redirect function returned.
 * @returns {boolean}
 */
const isRedirectAfterResult = (value) =>
    value === null ||
    ["list", "read", "update"].includes(value) ||
    (typeof value === "object" && !Array.isArray(value));

/**
 * Names a value for the error toast and console message. A string keeps its quotes, so a path string reads as a string.
 *
 * @param {*} value - The value that a redirect function returned.
 * @returns {string}
 */
const describeRedirectAfterValue = (value) => {
    if (typeof value === "string") {
        return JSON.stringify(value);
    }
    if (Array.isArray(value)) {
        return "an array";
    }
    if (typeof value === "function") {
        return "a function";
    }
    return String(value);
};

/**
 * The lookup value that an update saved, when it differs from the lookup value that the update requested. A lookup
 * value is the value of the model's lookup field (`lookupField` in model info). The saved value is a string, the form
 * that a route carries.
 *
 * @param {ObjectFormState} state - The form state after the update.
 * @returns {string|undefined} The saved lookup value, or undefined when the update kept the requested value.
 */
const changedLookupValueOf = (state) => {
    const savedValue = state.object?.[state.pkKey];
    if (savedValue == null || savedValue === "") {
        return undefined;
    }
    // `comparableLookupValue` gives two spellings of one composite key the same form, so an unchanged composite key
    // counts as unchanged.
    return comparableLookupValue(savedValue) === comparableLookupValue(state.pk) ? undefined : String(savedValue);
};

/**
 * Default implementation for onSubmissionSuccess hook.
 *
 * It shows a success toast, then sends the user where `state.redirectAfter` says. When `redirectAfter` is a function,
 * the hook awaits it before it shows the toast, and it uses the returned value as the destination. For a named view,
 * the toast says which view opens next. For a route location object, the toast has no description.
 *
 * When the function returns a value that `RedirectAfterResult` does not list, the hook treats the result as `null`.
 * It also shows an error toast and logs an error to the console, so that a developer sees the mistake while testing.
 *
 * An update stays on the page when `redirectAfter` gives no destination. When that update changed the object's lookup
 * value, the hook replaces the current detail route with one that carries the saved lookup value. The address bar then
 * names the saved record. The hook does this only when the current route is the detail route of this form's app,
 * model, and requested lookup value. A lookup value is the value of the model's lookup field (`lookupField` in model
 * info).
 *
 * A view built on `useViewUpdate` requests the record by the saved lookup value through the `onLookupValueChange`
 * callback of `useObjectForm`, whether its `pk` comes from the route or from a parent component. For that view, the
 * route change only keeps the address bar in sync. A custom view that calls `useObjectForm` itself passes
 * `onLookupValueChange` and sets its object instance's `pk` to the saved value.
 *
 * @param {object} options
 * @param {boolean} options.isUpdate - Whether it was a create or update submission.
 * @param {import("@arrai-innovations/vue-sonner").toast} options.toast - The toast service.
 * @param {import("vue-router").Router} options.router - The router.
 * @param {ObjectFormState} options.state - The form state.
 * @returns {Promise<void>}
 */
export const defaultOnSubmissionSuccess = async ({ isUpdate, state, toast, router }) => {
    let redirectAfter = state.redirectAfter;
    let unknownResult = null;
    if (typeof redirectAfter === "function") {
        redirectAfter = await redirectAfter(state.object, { isUpdate });
        if (!isRedirectAfterResult(redirectAfter)) {
            // the save succeeded, so a mistake in the redirect function must not read as a failed save. stay on the
            //  page, and tell the developer about the mistake after the success toast
            unknownResult = { value: redirectAfter };
            redirectAfter = null;
        }
    }
    let detailMsg = "";
    if (redirectAfter === "update") {
        detailMsg = "Redirecting to update view.";
    } else if (redirectAfter === "read") {
        detailMsg = "Redirecting to read view.";
    } else if (redirectAfter === "list") {
        detailMsg = "Returning to the list view.";
    }

    toast.success(`${sentenceCase(state.verboseName)} successfully ${isUpdate ? "updated" : "created"}`, {
        description: detailMsg,
        duration: 15000,
    });
    if (unknownResult) {
        const message =
            `The redirectAfter function returned ${describeRedirectAfterValue(unknownResult.value)}. ` +
            'It must return "list", "read", "update", a route location object, or null.';
        console.error(`useObjectForm: ${message}`, unknownResult.value);
        toast.error("Unknown Redirect", { description: message, duration: 15000 });
    }
    if (redirectAfter === "list") {
        await router.push({
            name: LIST_VIEW_CRUD_NAME,
            params: {
                app: state.app,
                model: state.model,
                action: "list",
            },
        });
    } else if (redirectAfter === "read") {
        await router.push({
            name: DETAIL_VIEW_CRUD_NAME,
            params: {
                app: state.app,
                model: state.model,
                action: "read",
                pk: state.object[state.pkKey],
            },
        });
    } else if (redirectAfter === "update") {
        await router.push({
            name: DETAIL_VIEW_CRUD_NAME,
            params: {
                app: state.app,
                model: state.model,
                action: "update",
                pk: state.object[state.pkKey],
            },
        });
    } else if (redirectAfter && typeof redirectAfter === "object") {
        await router.push(redirectAfter);
    } else if (isUpdate) {
        // Stay on the same page. A save that changed the object's lookup field changed its lookup value, so the detail
        // route of this form's object moves to the saved value. That route names the form's app, model, and old value.
        const savedValue = changedLookupValueOf(state);
        const route = router.currentRoute.value;
        if (
            route.name === DETAIL_VIEW_CRUD_NAME &&
            savedValue !== undefined &&
            String(route.params.app) === String(state.app) &&
            String(route.params.model) === String(state.model) &&
            comparableLookupValue(route.params.pk) === comparableLookupValue(state.pk)
        ) {
            // A named location lets the router percent-encode the value in the URL.
            await router.replace({
                name: route.name,
                params: { ...route.params, pk: savedValue },
                query: route.query,
                hash: route.hash,
            });
        }
    }
};

/** The id of the toast that asks the user to reauthenticate, so a repeated refusal replaces it. */
const REAUTHENTICATE_TOAST_ID = "vueda-object-form-reauthenticate";

/**
 * Asks the user to confirm their identity when the server refused a save because the session is not recent.
 *
 * The server answers such a save with a `401`. A `401` can also mean that the user is signed out, so this function
 * refetches the current user and prompts only when a signed-in user owes a reauthentication flow.
 *
 * The prompt opens the `reauthenticate` route in a new tab. The form stays mounted, so it keeps every value that the
 * user entered, including a password, without writing it to storage or to a URL.
 *
 * @param {object} options
 * @param {Error} options.error - The error from the save.
 * @param {import("pinia").Pinia} options.pinia - The application's Pinia instance.
 * @param {import("vue-router").Router} options.router - The router.
 * @returns {Promise<boolean>} Whether the user was prompted.
 */
async function promptToReauthenticate({ error, pinia, router }) {
    if (error?.response?.status !== 401) {
        return false;
    }
    const userStore = storeUser(pinia);
    try {
        await userStore.fetchCurrentUser({ preserveError: true });
    } catch {
        return false;
    }
    if (!userStore.loggedIn || !REAUTHENTICATION_FLOW_IDS.includes(userStore.authPendingFlow)) {
        return false;
    }
    if (!router.hasRoute("reauthenticate")) {
        console.warn("useObjectForm: a save needs a reauthentication, but the router has no `reauthenticate` route.");
        return false;
    }
    const { href } = router.resolve({ name: "reauthenticate" });
    toast.warning("Confirm your identity to save", {
        id: REAUTHENTICATE_TOAST_ID,
        description: "Your changes are still here. Confirm your identity in a new tab, then come back and save again.",
        duration: Infinity,
        action: { label: "Confirm identity", onClick: () => window.open(href, "_blank") },
    });
    return true;
}

/**
 * @typedef {object} ObjectFormInstance
 * @property {ObjectFormState} state - The form state.
 * @property {import('@vueda/use/useConfirmationController.js').ConfirmationController} confirmation - Controller for
 *  the warning confirmation dialog.
 * @property {() => Promise<void>} submit - Submit the form.
 * @property {import('@vueda/utils/submittedPaths.js').SubmittedRows|null} savedRows - The rows that the last submission
 *  saved. `useFormLock` reads it to return focus to a row that the save moved. It is null until a submission succeeds,
 *  and again from the start of the next one.
 * @property {OnSubmitNotAnyModified} onSubmitNotAnyModified - The hook to call when the form is submitted with no
 *  changes.
 * @property {OnSubmitAnyError} onSubmitAnyError - The hook to call when the form is submitted with errors.
 * @property {OnSubmissionError} onSubmissionError - The hook to call when an error occurs during submission.
 * @property {OnSubmissionWarningsRequireConfirmation} onSubmissionWarningsRequireConfirmation - The hook to call when
 *  the server requires confirmation of warnings.
 * @property {OnSubmissionSuccess} onSubmissionSuccess - The hook to call when submission is successful
 */

/**
 * This composition function bridges the gap between the generic FormContext (useForm) and data handling ObjectInstance
 *  (useObject, useObjectInstance). It provides a submit function that handles the form submission, and the state of the
 *  form. The objectForm is `loading` when the form is submitting, `instanceObject.state.loading` is not tied in.
 *  The form context's `submitting` state has the same value, so a widget can read it.
 *  The form will warn the user if they have unsaved changes when they try to navigate away from the page.
 *  The form will also display a toast message when the form is successfully submitted or when an error occurs.
 *
 * The server can refuse a save with a `401` because the signed-in user has not reauthenticated recently. The form then
 *  keeps its values and shows a toast that opens the `reauthenticate` route in a new tab. The user confirms their
 *  identity there and saves again. The `onSubmissionError` hook does not receive that error. It receives any other
 *  `401`, such as one for a signed-out user.
 *
 * @example
 * ```vue
 * <script setup>
 * import { useObjectInstance } from '@arrai-innovations/reactive-helpers';
 * import FormConfirmDialog from '@vueda/form/confirm/FormConfirmDialog.vue';
 * import { useForm } from '@vueda/use/useForm.js';
 * import { useFormLock } from '@vueda/use/useFormLock.js';
 * import { useObjectForm } from '@vueda/use/useObjectForm.js';
 * import { reactive, useTemplateRef } from 'vue';
 *
 * // Component props
 * const props = defineProps({
 *   app: String,
 *   model: String,
 * });
 *
 * // Setup form context with initial values
 * const formContext = useForm(reactive({ initialValues: { name: '', age: 0 } }));
 *
 * // Object instance for CRUD operations
 * const instanceObject = useObjectInstance({
 *   props: reactive({ id: '123', app: props.app, model: props.model }),
 *   handlers: {
 *       // CRUD handlers
 *   }
 * });
 *
 * // Object form handling
 * const objectForm = useObjectForm({ props, formContext, instanceObject });
 *
 * // Locks the form while the save runs
 * const { attrs: formLockAttrs } = useFormLock({
 *   formElement: useTemplateRef('form'),
 *   locked: () => objectForm.state.loading,
 *   formContext,
 *   savedRows: () => objectForm.savedRows,
 * });
 * </script>
 * <template>
 *   <form ref="form" v-bind="formLockAttrs" @submit.prevent="objectForm.submit">
 *     <input v-model="formContext.state.values.name" placeholder="Name" />
 *     <input v-model="formContext.state.values.age" placeholder="Age" type="number" />
 *     <button type="submit" :disabled="objectForm.state.loading || !formContext.state.anyModified">Submit</button>
 *   </form>
 *   <p v-if="objectForm.state.loading">Loading...</p>
 *   <p v-if="objectForm.state.error">{{ objectForm.state.error.message }}</p>
 *   <!-- Required: resolves submit-time warning confirmations (HTTP 409); without it warned saves are cancelled. -->
 *   <FormConfirmDialog :controller="objectForm.confirmation" />
 * </template>
 * ```
 *
 * You should refer to vueda's useForm example and reactive-helper's useObject/useObjectInstance examples for more
 *  detail on those individual parts.
 *
 * @param {object} options
 * @param {ObjectFormProps} options.props - The props object.
 * @param {import('./useForm.js').FormContext} options.formContext - The form context object.
 * @param {import("@arrai-innovations/reactive-helpers").ObjectInstance} options.instanceObject - The object instance.
 * @param {(lookupValue: string) => void} [options.onLookupValueChange] - Called after an update that changed the
 *  object's lookup value, with the saved value, once `onSubmissionSuccess` returns and while the form still counts as
 *  submitting. A caller that sets the object instance's `pk` to that value requests the record by its saved lookup
 *  value from then on. The form keeps its state through that `pk` change, because the record stays the same.
 * @returns {ObjectFormInstance} The object form instance.
 */
export function useObjectForm({ props, formContext, instanceObject, onLookupValueChange }) {
    const loadingError = useLoadingError();
    /** @type{ObjectFormState} */
    const state = reactive({
        loading: loadingError.loading,
        error: loadingError.error,
        errored: loadingError.errored,
        submitErrored: false,
        app: computed(() => props.app),
        model: computed(() => props.model),
        verboseName: computed(() => props.verboseName),
        modified: computed(() => formContext.state.anyModified),
        firstErrorField: computed(() => props.firstErrorField),
        redirectAfter: computed(() => props.redirectAfter),
        pkKey: computed(() => instanceObject.state.pkKey),
        // what we requested the pk to be, not what the server returned.
        // in success after create, state.object[state.pkKey] will have the new pk.
        pk: computed(() => instanceObject.state.pk),
        object: computed(() => instanceObject.state.object),
    });
    // Widgets read the save's state from the form context. It is the same state, so the two always agree.
    // A form context that a project builds itself may not offer the method.
    formContext.trackSubmitting?.(() => state.loading);
    const confirmation = useConfirmationController({
        noConsumerWarning:
            "useObjectForm: a save returned warnings that require confirmation, but no dialog is bound " +
            "to the confirmation controller; treating it as cancelled. Render " +
            '<FormConfirmDialog :controller="objectForm.confirmation" /> in the shell (or register a ' +
            "custom consumer via confirmation.register()) so the save can be confirmed.",
    });
    let savedRows = null;
    const returnObject = {
        state,
        confirmation,
        get savedRows() {
            return savedRows;
        },
        submit: () => {
            // prevent multiple submission.
            if (promises.submit) {
                return promises.submit;
            }
            const submitPromise = doSubmit();
            promises.submit = submitPromise;
            return submitPromise;
        },
        onSubmitNotAnyModified: defaultOnSubmitNotAnyModified,
        onSubmitAnyError: defaultOnSubmitAnyError,
        onSubmissionError: defaultOnSubmissionError,
        onSubmissionWarningsRequireConfirmation: defaultOnSubmissionWarningsRequireConfirmation,
        onSubmissionSuccess: defaultOnSubmissionSuccess,
    };
    useLeaveUnload(state);
    const router = useRouter();
    const pinia = getActivePinia();
    let reauthenticationPrompted = false;
    // Outlives the prompt: true from a refusal until a save succeeds.
    let reauthenticationOwed = false;
    const dismissReauthenticationPrompt = () => {
        if (reauthenticationPrompted) {
            reauthenticationPrompted = false;
            toast.dismiss(REAUTHENTICATE_TOAST_ID);
        }
    };
    const promises = {
        submit: null,
    };

    let targetGeneration = 0;
    let request = null;
    const cancelSubmission = () => {
        targetGeneration += 1;
        request?.cancel?.();
        request = null;
        confirmation.cancel();
        dismissReauthenticationPrompt();
        promises.submit = null;
        savedRows = null;
        loadingError.clearLoading();
    };
    onScopeDispose(cancelSubmission);
    // The lookup value that this form's last update moved the record to, until the object instance's `pk` changes.
    let savedLookupValue;
    // A new app, model, or `pk` names another record, so the form drops its submission and edits. A `pk` change to the
    // lookup value that this form's own update saved names the same record, so the form keeps its state.
    watch([() => props.app, () => props.model, () => state.pk], ([app, model, pk], [previousApp, previousModel]) => {
        const followsOwnSave =
            app === previousApp &&
            model === previousModel &&
            savedLookupValue !== undefined &&
            comparableLookupValue(pk) === comparableLookupValue(savedLookupValue);
        savedLookupValue = undefined;
        if (followsOwnSave) {
            return;
        }
        cancelSubmission();
        state.submitErrored = false;
        loadingError.clearError();
        instanceObject.clearError();
        formContext.reset();
    });

    // Performs one create/update attempt and routes the outcome. On a ConfirmationRequiredError
    // (server 409: valid but unacknowledged warnings) it asks the confirmation hook and, if the user
    // confirms, retries once with the warnings digest acknowledged. A changed warning set yields a
    // new digest and re-prompts, so this terminates on either a clean save, a real error, or a cancel.
    // `submittedRows` records the row behind each list index in the request body. The retry sends the same body, so
    // it passes the same record.
    // Ends a save whose warnings the user cannot confirm, because a confirmed retry would resend rows that the user
    // removed during the save. When `error` is given, its warnings replace the previous prompt's warnings in the form.
    const stopForRemovedRows = (error) => {
        if (error) {
            showConfirmationWarnings({ error, formContext, confirmation });
        }
        state.submitErrored = true;
        toast.warning("Rows Changed During Save", {
            description: "A row was removed while the save ran, so the save stopped. Review the form and save again.",
            duration: 15000,
        });
    };

    const performAndHandle = async (createOrUpdate, args, isUpdate, generation, submittedRows) => {
        request = createOrUpdate(args);
        await request;
        if (generation !== targetGeneration) {
            return;
        }
        if (!instanceObject.state.errored) {
            savedRows = submittedRows;
            // Read before the hook runs, while `state.pk` is still the requested lookup value.
            const changedLookupValue = isUpdate ? changedLookupValueOf(state) : undefined;
            // The record moved to its saved lookup value as soon as the update succeeded, so a `pk` change to that
            // value keeps the form's state, whether the hook, the route, or the callback below makes it.
            savedLookupValue = changedLookupValue;
            if (reauthenticationOwed) {
                reauthenticationOwed = false;
                // The user confirmed their identity in another tab, so this tab's store still names the flow. A route
                // guard waits for this request, so the redirect after the save does not ask for it again.
                storeUser(pinia)
                    .fetchCurrentUser({ preserveError: true })
                    .catch(() => {});
            }
            try {
                await returnObject.onSubmissionSuccess({ formContext, toast, router, isUpdate, state });
            } finally {
                // The form still counts as submitting here, so a view that waits for the submission to end before it
                // requests the record requests it by the saved value.
                if (changedLookupValue !== undefined && generation === targetGeneration) {
                    onLookupValueChange?.(changedLookupValue);
                }
            }
            return;
        }
        const error = instanceObject.state.error;
        // The server names a row by its index in the submitted list, sometimes as an object key such as `rows.1.q`.
        // Each index first takes the `[n]` form, checked against the submitted body. The form also shows the ignored
        // rows, and the user can remove rows during the save, so each index then moves to the submitted row's current
        // index before any hook reads the feedback. Feedback for a removed row is dropped. A bulk 409 keys its warnings
        // by object id and has no list indexes to map.
        if (error instanceof ServerFeedbackError && !error.bulk) {
            error.errors = submittedRows.toCurrentPaths(toListIndexPaths(error.errors, args.object));
            error.messages = submittedRows.toCurrentPaths(toListIndexPaths(error.messages, args.object));
        }
        // Only enter the confirmation flow when we have a digest to acknowledge with. A 409 without
        // one (e.g. a project with a custom EXCEPTION_HANDLER that drops it) would otherwise retry
        // without the header, be gated again, and loop forever; fall through to the error path instead.
        if (error instanceof ConfirmationRequiredError && error.digest != null) {
            // Not a failure: clear it so a later genuine error is not masked, then ask the user.
            instanceObject.clearError();
            // A confirmed retry resends the same body, which would save the rows that the user removed. Show the
            // warnings on the remaining rows and let the user save again instead.
            if (submittedRows.anyRemoved()) {
                stopForRemovedRows(error);
                return;
            }
            const confirmed = await returnObject.onSubmissionWarningsRequireConfirmation({
                error,
                formContext,
                confirmation,
                toast,
                state,
            });
            if (generation !== targetGeneration) {
                return;
            }
            if (confirmed && submittedRows.anyRemoved()) {
                stopForRemovedRows();
            } else if (confirmed) {
                await performAndHandle(
                    createOrUpdate,
                    { ...args, acknowledgeWarnings: error.digest },
                    isUpdate,
                    generation,
                    submittedRows,
                );
            } else {
                state.submitErrored = true;
            }
            return;
        }
        state.submitErrored = true;
        // Clear the instance error before the hook runs. While it is set, the view's ErrorDisplay renders it above
        // the form, and the hook would measure that layout when it scrolls to the first error.
        instanceObject.clearError();
        const prompted = await promptToReauthenticate({ error, pinia, router });
        if (generation !== targetGeneration) {
            if (prompted) {
                toast.dismiss(REAUTHENTICATE_TOAST_ID);
            }
            return;
        }
        if (prompted) {
            reauthenticationPrompted = true;
            reauthenticationOwed = true;
            return;
        }
        const handled = await returnObject.onSubmissionError({ error, formContext, toast, isUpdate, state });
        if (generation !== targetGeneration) {
            return;
        }
        if (!handled) {
            // The hook only ingests errors it recognizes (field validation, by default). An error it
            // doesn't recognize (permission refusal, server failure, network failure) still needs to
            // reach the user, so it becomes the form's own visible error instead of sitting unread on
            // the submission instance.
            loadingError.setError(error);
        }
    };

    const doSubmit = async () => {
        const generation = targetGeneration;
        try {
            savedRows = null;
            // start 'submitting' right away, makes it useful for disabling the submit button.
            loadingError.clearError();
            loadingError.setLoading();
            state.submitErrored = false;
            dismissReauthenticationPrompt();

            // set all fields as touched to show errors
            formContext.setAllTouched();
            // wait for validation watchers to run
            await nextTick();
            if (generation !== targetGeneration) {
                return;
            }
            if (!formContext.state.anyModified) {
                // should we stop if there is nothing changed?
                const stop = await returnObject.onSubmitNotAnyModified({ state, formContext, toast });
                if (generation !== targetGeneration) {
                    return;
                }
                if (stop) {
                    state.submitErrored = true;
                    return;
                }
            }
            if (formContext.state.anyError) {
                // should we stop for errors?
                const stop = await returnObject.onSubmitAnyError({ state, formContext, toast });
                if (generation !== targetGeneration) {
                    return;
                }
                if (stop) {
                    state.submitErrored = true;
                    return;
                }
            }
            const isUpdate = !!instanceObject.state.pk;
            const createOrUpdate = isUpdate ? instanceObject.update : instanceObject.create;
            const formValues = objectFormSubmitValues(formContext, props.submitFields);
            const submittedRows = recordSubmittedRows(
                formContext.state.values,
                formContext.state.ignored,
                props.submitFields,
            );
            const { pk } = instanceObject.state;
            // The request URL carries the instance's `pk`, the lookup value that the route names. The body carries
            // the form values and, when the caller passes it, the primary key, last, so the body names the object that
            // this form edits. The lookup field keeps its form value, so an edit of that field saves the new value.
            const primaryKeyEntry =
                props.primaryKeyField && props.primaryKey != null ? { [props.primaryKeyField]: props.primaryKey } : {};
            const args = isUpdate
                ? { object: { ...formValues, ...primaryKeyEntry }, pk }
                : { object: { ...formValues } };
            await performAndHandle(createOrUpdate, args, isUpdate, generation, submittedRows);
        } catch (e) {
            // errors here are outside the normal course for expected errors
            if (generation === targetGeneration) {
                loadingError.setError(e);
            }
        } finally {
            if (generation === targetGeneration) {
                loadingError.clearLoading();
                promises.submit = null;
                request = null;
            }
        }
    };
    return returnObject;
}
