import { assignReactiveObject, del, flattenPaths } from "@arrai-innovations/reactive-helpers";
import { useFieldDependencyValuesRegistry } from "@vueda/use/useFieldDependencyValuesRegistry.js";
import { useReactiveHookRegistry } from "@vueda/use/useReactiveHookRegistry.js";
import { NON_FIELD_ERRORS_KEY } from "@vueda/utils/constants.js";
import { toListIndexPaths } from "@vueda/utils/submittedPaths.js";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import cloneDeep from "lodash-es/cloneDeep.js";
import escapeRegExp from "lodash-es/escapeRegExp.js";
import get from "lodash-es/get.js";
import has from "lodash-es/has.js";
import identity from "lodash-es/identity.js";
import isEqual from "lodash-es/isEqual.js";
import omit from "lodash-es/omit.js";
import set from "lodash-es/set.js";
import update from "lodash-es/update.js";
import { computed, markRaw, provide, reactive, readonly, ref, toRaw, toRef, watch } from "vue";

/**
 * @module use/useForm
 * @description A composable function for handling form state.
 */

/**
 * @typedef {{[fieldName: string]: FieldValues|any}} FieldValues
 */

/**
 * @typedef {object} FormContextRawState
 *
 * // *** Values & Initial State ***
 * @property {FieldValues} values - The form's values, referenced by lodash key path.
 * @property {FieldValues} submittingValues - The form's values for submission. Ignored fields are omitted. Each
 *  path in `submittedAsNull` holds `null`.
 * @property {{[fieldName: string]: any}} initialValues - The form's initial values (used for resets).
 *
 * // *** Validation & Errors ***
 * @property {{[path: string]: {[errorCode: string]: string}}} errors - Per-field validation errors.
 * @property {boolean} anyError - Whether any field has an error.
 * @property {{[path: string]: {[messageCode: string]: string}}} messages - Per-field validation messages.
 * @property {boolean} anyMessage - Whether any field has a message.
 *
 * // *** Interaction & Focus ***
 * @property {{[path: string]: boolean}} touched - Whether each field has been touched (blurred).
 * @property {boolean} anyTouched - Whether any field has been touched.
 * @property {string|null} focused - The currently focused field (if any).
 * @property {boolean} submitted - Whether the form has had a submission attempt (set by setAllTouched, cleared by
 *  reset).
 * @property {FormSubmission|null} lastSubmission - The values that the last request sent, as `recordSubmission` copied
 *  them. `null` before the first request and after a reset.
 *
 * // *** Tracking & Modification ***
 * @property {import('@vueda/use/useReactiveHookRegistry.js').ComputedAggregates} modified - Tracks modified fields.
 * @property {import('vue').ComputedRef<boolean>} anyModified - Whether any field has been modified.
 * @property {import('@vueda/use/useReactiveHookRegistry.js').ComputedAggregates} required - Tracks required fields.
 * @property {import('@vueda/use/useReactiveHookRegistry.js').ComputedAggregates} valid - Tracks field validity: `true`
 *  when every hook for the path passes, otherwise the first failing hook's result (a message or `false`).
 *
 * // *** Ignored Fields & Reset Behavior ***
 * @property {{[path: string]: string}} ignored - Fields ignored in validation/submission.
 * @property {boolean} anyIgnored - Whether any field has been ignored.
 * @property {{[path: string]: true}} submittedAsNull - Fields that the form submits as `null`. Each field keeps its
 *  value in `values`. Unlike an ignored field, it still counts as modified and keeps its required state.
 *
 * // *** Dependency Management ***
 * @property {{[path: string]: any}} dependencyValues - Resolved dependency values for fields registered via
 *  registerDependencyValues.
 *
 * // *** Field Metadata ***
 * @property {{[path: string]: string}} labels - Display labels reported by each rendered field's label hook, keyed by
 *  field path. Aggregates to the most recently registered hook still live for a path, so a field being replaced (same
 *  path, new component instance) is not left labelless by the outgoing instance's cleanup.
 * @property {{[path: string]: boolean}} showsErrors - Whether a rendered field displays its own error messages where
 *  the reader can see them, keyed by field path. True when any live registration for the path reports that it does. A
 *  path with no rendered field has no entry, which is how a form-level summary tells an error nothing else reports from
 *  one a field already shows.
 * @property {{[path: string]: RenderFailure}} renderFailures - The fields that failed to render, keyed by field path.
 *  A field's `FieldRenderer` registers an entry while the field is failed and removes it when the field recovers or
 *  unmounts. A field inside an inline row reports under its row path, such as `rows[2].q`.
 * @property {boolean} renderErrored - Whether any field in the form failed to render.
 * @property {Error|null} renderError - The error of the first field in `renderFailures`, or `null` when no field
 *  failed.
 */

/**
 * @typedef {object} FormSubmission
 * @property {FieldValues} values - A copy of the form's values when the request was sent.
 * @property {{[path: string]: true}} submittedAsNull - A copy of the paths that the request sent as `null`.
 * @property {{name: string, index: number}[]} removedItems - The list items that `removeArrayItem` removed since the
 *  copy, oldest first. Each entry holds the list's path and the item's index at the time of its removal.
 */

/**
 * @typedef {object} RenderFailure
 * @property {string} path - The field's form path, the same key that `errors` and `showsErrors` use.
 * @property {string} label - The field's label, for listing the field to the reader.
 * @property {Error} error - The error that stopped the field rendering.
 */

/**
 * @typedef {import('vue').UnwrapNestedRefs<FormContextRawState>} FormContextState
 */

const validateName = (name) => {
    if (!name) {
        throw new Error("No name provided");
    }
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to update.
 * @param {any} value - The value to update the field with.
 * @private
 */
const updateInitialValue = (state, name, value) => {
    validateName(name);
    if (!isEqual(get(state.initialValues, name), value)) {
        set(state.initialValues, name, value);
    }
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to delete.
 * @private
 */
const deleteInitialValue = (state, name) => {
    validateName(name);
    if (get(state.initialValues, name) !== undefined) {
        del(state.initialValues, name);
    }
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to update.
 * @param {any} value - The value to update the field with.
 * @private
 */
const updateValue = (state, name, value) => {
    validateName(name);
    if (!isEqual(get(state.values, name), value)) {
        set(state.values, name, value);
    }
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to delete.
 * @private
 */
const deleteValue = (state, name) => {
    validateName(name);
    if (get(state.values, name) !== undefined) {
        del(state.values, name);
    }
};

/**
 * Splits a path at its index in a list.
 *
 * @param {string} path
 * @param {string} listName - The list's path.
 * @returns {{index: number, rest: string}|null} The item's index and the path under the item. It is null when the path
 *  is outside the list's items.
 * @private
 */
const splitItemPath = (path, listName) => {
    const prefix = `${listName}[`;
    const match = path.startsWith(prefix) ? path.slice(prefix.length).match(/^(\d+)\](.*)$/) : null;
    return match && { index: Number(match[1]), rest: match[2] };
};

/**
 * Remove an array entry and move indexed feedback and interaction state with
 * the surviving values. Initial values retain their original indexes so the
 * resulting edits remain visible to modification tracking.
 *
 * @param {FormContextState} state - The form state.
 * @param {string} name - The array field path.
 * @param {number} index - The zero-based index to remove.
 * @private
 */
const removeArrayItem = (state, name, index) => {
    validateName(name);
    const values = get(state.values, name);
    if (!Array.isArray(values) || !Number.isInteger(index) || index < 0 || index >= values.length) {
        return;
    }
    state.lastSubmission?.removedItems.push({ name, index });
    /** @param {string} path @returns {string|null} */
    const shiftedPath = (path) => {
        const item = splitItemPath(path, name);
        if (!item || item.index < index) {
            return path;
        }
        return item.index === index ? null : `${name}[${item.index - 1}]${item.rest}`;
    };
    for (const collection of [state.errors, state.messages, state.touched, state.ignored, state.submittedAsNull]) {
        const entries = Object.entries(collection);
        for (const [path] of entries) {
            if (shiftedPath(path) !== path) {
                delete collection[path];
            }
        }
        for (const [path, value] of entries) {
            const nextPath = shiftedPath(path);
            if (nextPath !== null && nextPath !== path) {
                collection[nextPath] = value;
            }
        }
    }
    if (state.focused) {
        state.focused = shiftedPath(state.focused);
    }
    state.anyError = Object.keys(state.errors).length > 0;
    state.anyMessage = Object.keys(state.messages).length > 0;
    state.anyTouched = Object.keys(state.touched).length > 0;
    state.anyIgnored = Object.keys(state.ignored).length > 0;
    updateValue(
        state,
        name,
        values.filter((_, i) => i !== index),
    );
};

function validateCode(code) {
    if (!code) {
        throw new Error("No code provided");
    }
}

function validateMessage(message) {
    if (!message) {
        throw new Error("No message provided");
    }
}

const RESERVED_SERVER_CODE = "server";

const validateReservedServerCode = (code, allowReservedServerCode = false) => {
    if (!allowReservedServerCode && code === RESERVED_SERVER_CODE) {
        throw new Error(
            'Error code "server" is reserved for server-originated validation and cannot be set from local validation. Use a non-reserved code (e.g. "validate" or custom) for client validation.',
        );
    }
};

/**
 *
 * @param {'error'|'message'} kind - The kind of error or message to update.
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {string} code - The code of the error to update.
 * @param {string} message - The message to update.
 * @private
 */
const updateErrorOrMessage = (kind, state, name, code, message, allowReservedServerCode = false) => {
    validateName(name);
    validateCode(code);
    validateMessage(message);
    validateReservedServerCode(code, allowReservedServerCode);
    const collection = kind === "error" ? state.errors : state.messages;
    const anyFlagKey = kind === "error" ? "anyError" : "anyMessage";
    if (!isEqual(collection[name]?.[code], message)) {
        if (!collection[name]) {
            collection[name] = {};
        }
        collection[name][code] = message;
        state[anyFlagKey] = true;
    }
};

/**
 *
 * @param {'error'|'message'} kind - The kind of error or message to clear.
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {string} code - The code of the error to update.
 * @private
 */
const deleteErrorOrMessage = (kind, state, name, code) => {
    validateName(name);
    let didSomething = false;
    const collection = kind === "error" ? state.errors : state.messages;
    const anyFlagKey = kind === "error" ? "anyError" : "anyMessage";
    if (code) {
        if (collection[name]?.[code]) {
            delete collection[name][code];
            didSomething = true;
        }
    }
    if (collection[name] && (!code || Object.keys(collection[name]).length === 0)) {
        delete collection[name];
        didSomething = true;
    }
    if (didSomething) {
        state[anyFlagKey] = Object.keys(collection).length > 0;
    }
};

/**
 *
 * @param {'error'|'message'} kind - The kind of error or message to clear.
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name (path) of the field whose error or message should be cleared.
 * @param {number} [childIndex] - If provided, clears only the error/message for a specific item in an array field
 *  (e.g., `field[1]`). If omitted, clears the error/message for the entire field.
 * @private
 */
const clearErrorOrMessage = (kind, state, name, childIndex) => {
    let didSomething = false;
    const collection = kind === "error" ? state.errors : state.messages;
    const anyFlagKey = kind === "error" ? "anyError" : "anyMessage";
    if (childIndex !== undefined) {
        const key = `${name}[${childIndex}]`;
        // direct
        if (collection[key]) {
            delete collection[key];
            didSomething = true;
        }
        // nested
        for (const potentialNestedKey of Object.keys(collection)) {
            if (potentialNestedKey.startsWith(`${name}[${childIndex}]`)) {
                delete collection[potentialNestedKey];
                didSomething = true;
            }
        }
    } else {
        if (collection[name]) {
            delete collection[name];
            didSomething = true;
        }
    }
    if (didSomething) {
        state[anyFlagKey] = Object.keys(collection).length > 0;
    }
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {number} [childIndex] - The index of the child field to calculate if it has been modified.
 * @private
 */
const clearErrors = (state, name, childIndex) => {
    validateName(name);
    clearErrorOrMessage("error", state, name, childIndex);
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {number} [childIndex] - The index of the child field to calculate if it has been modified.
 * @private
 */
const clearMessages = (state, name, childIndex) => {
    validateName(name);
    clearErrorOrMessage("message", state, name, childIndex);
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {string} code - The code of the error to update.
 * @param {string} message - The message of the error to update.
 * @private
 */
const updateError = (state, name, code, message) => {
    updateErrorOrMessage("error", state, name, code, message);
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {string} [code] - The code of the error to delete.
 * @private
 */
const deleteError = (state, name, code) => {
    deleteErrorOrMessage("error", state, name, code);
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {string} code - The code of the error to update.
 * @param {string} message
 * @private
 */
const updateMessage = (state, name, code, message) => {
    updateErrorOrMessage("message", state, name, code, message);
};

/**
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to calculate if it has been modified.
 * @param {string} [code] - The code of the error to delete.
 * @private
 */
const deleteMessage = (state, name, code) => {
    deleteErrorOrMessage("message", state, name, code);
};

/**
 *
 * @param {FormContextState} state
 * @param {string} name
 * @private
 */
const setTouched = (state, name) => {
    validateName(name);
    if (!state.touched[name]) {
        state.touched[name] = true;
    }
    if (!state.anyTouched) {
        state.anyTouched = true;
    }
};

/**
 * @param {FormContextState} state
 * @private
 */
const setAllTouched = (state) => {
    // Empty arrays have no leaf paths, but their registered field still needs
    // required validation on submission (for example an empty FieldSetMany).
    const paths = new Set([...flattenPaths(state.values), ...Object.keys(state.required)]);
    assignReactiveObject(state.touched, Object.fromEntries([...paths].map((path) => [path, true])));
    if (!state.anyTouched) {
        state.anyTouched = true;
    }
    state.submitted = true;
};

/**
 * @param {FormContextState} state
 * @param {string} name
 * @private
 */
const clearTouch = (state, name) => {
    validateName(name);
    if (state.touched[name]) {
        delete state.touched[name];
    }
    if (state.anyTouched && Object.keys(state.touched).length === 0) {
        state.anyTouched = false;
    }
};

/**
 * @param {FormContextState} state
 * @private
 */
const clearAllTouched = (state) => {
    assignReactiveObject(state.touched, {});
    if (state.anyTouched) {
        state.anyTouched = false;
    }
    if (state.submitted) {
        state.submitted = false;
    }
};

/**
 * Take server feedback and put it in the form context. `ServerFeedbackError` exposes
 * `{errors, messages}`; callers decide whether the caught class belongs on the generic
 * ingestion path or on a more specific flow such as confirmation.
 *
 * @param {FormContextState} state
 * @param {import('@vueda/utils/errors.js').ServerFeedbackError} error
 * @private
 */
const handleServerFormValidationError = (state, error) => {
    // A list index that arrives as an object key, such as `rows.1.q`, takes the `[n]` form that a row's field reads.
    const messages = toListIndexPaths(error.messages, state.values);
    const errors = toListIndexPaths(error.errors, state.values);
    for (const [name, message] of Object.entries(messages)) {
        updateErrorOrMessage("message", state, name, RESERVED_SERVER_CODE, message, true);
    }
    for (const [name, error] of Object.entries(errors)) {
        updateErrorOrMessage("error", state, name, RESERVED_SERVER_CODE, error, true);
    }
};

/**
 *
 * @param {FormContextState} state
 * @param {string} name
 * @private
 */
const focus = (state, name) => {
    validateName(name);
    state.focused = name;
};

/**
 *
 * @param {FormContextState} state
 * @param {string} name
 * @param {string[]} clearServerErrorDependents
 * @private
 */
const clearServerErrors = (state, name, clearServerErrorDependents = []) => {
    validateName(name);
    deleteError(state, name, "server");
    deleteMessage(state, name, "server");

    // Intentionally one-hop clearing: each recursive call omits dependents, so we do not
    // traverse a dependent graph (and cannot loop on A<->B dependent declarations).
    for (const dep of clearServerErrorDependents) {
        let resolvedName = dep;
        if (dep.includes("$parent") && name.includes(".")) {
            const parent = name.split(".").slice(0, -1).join(".");
            resolvedName = dep.replace("$parent", parent);
        }
        clearServerErrors(state, resolvedName);
    }
};

/**
 * Copies the form's values as the ones that a request sends. Server errors and messages describe these values, so a
 * field keeps them until it differs from this copy.
 *
 * @param {FormContextState} state
 * @private
 */
const recordSubmission = (state) => {
    // Nothing renders the copy, so it stays raw and Vue does not track it.
    state.lastSubmission = markRaw({
        values: cloneDeep(toRaw(state.values)),
        submittedAsNull: { ...state.submittedAsNull },
        removedItems: [],
    });
};

/**
 * Finds the path that a field had when the last request was sent. Each removal of a list item moved the later items
 * down one index, so this undoes the removals from the newest to the oldest.
 *
 * @param {FormSubmission} submission
 * @param {string} name - The field's current path.
 * @returns {string}
 * @private
 */
const toSubmittedPath = (submission, name) =>
    submission.removedItems.reduceRight((path, removed) => {
        const item = splitItemPath(path, removed.name);
        return item && item.index >= removed.index ? `${removed.name}[${item.index + 1}]${item.rest}` : path;
    }, name);

/**
 * Whether a field differs from the values that the last request sent. A field in a list item compares with the values
 * that the request sent for the same item. With no recorded request, every field counts as changed.
 *
 * @param {FormContextState} state
 * @param {string} name
 * @returns {boolean}
 * @private
 */
const changedSinceSubmission = (state, name) => {
    const submission = state.lastSubmission;
    if (!submission) {
        return true;
    }
    const submittedName = toSubmittedPath(submission, name);
    return (
        !isEqual(get(state.values, name), get(submission.values, submittedName)) ||
        !!state.submittedAsNull[name] !== !!submission.submittedAsNull[submittedName]
    );
};

/**
 * Clears a field's server errors and messages, and those of its dependents, when the field differs from the values
 * that the last request sent. The server's feedback describes those values, so it stays while the field holds them.
 *
 * @param {FormContextState} state
 * @param {string} name
 * @param {string[]} clearServerErrorDependents
 * @private
 */
const clearChangedServerErrors = (state, name, clearServerErrorDependents = []) => {
    validateName(name);
    if (changedSinceSubmission(state, name)) {
        clearServerErrors(state, name, clearServerErrorDependents);
    }
};

/**
 *
 * @param {FormContextState} state - The form context state.
 * @param {string} name - The name of the field to blur.
 * @private
 */
const blur = (state, name) => {
    validateName(name);
    if (state.focused === name) {
        state.focused = null;
    }
    setTouched(state, name);
};

/**
 *
 * @param {FormContextState} state
 * @param {import('vue').Ref<boolean>} hasInitialized
 * @private
 */
const reset = (state, hasInitialized) => {
    // WARNING: do not replace state.values, existing refs will be lost
    assignReactiveObject(state.values, cloneDeep(state.initialValues));
    if (hasInitialized.value) {
        // skip resetting the first time for the sake of tests.
        assignReactiveObject(state.errors, {});
        state.anyError = false;
        assignReactiveObject(state.messages, {});
        state.anyMessage = false;
        clearAllTouched(state);
        state.focused = null;
        state.lastSubmission = null;
    } else {
        hasInitialized.value = true;
    }
};

/**
 *
 * @param {FormContextState} state
 * @param {string} name
 * @private
 */
const ignore = (state, name) => {
    validateName(name);
    if (!state.ignored[name]) {
        state.ignored[name] = true;
    }
    if (!state.anyIgnored) {
        state.anyIgnored = true;
    }
};

/**
 *
 * @param {FormContextState} state
 * @param {string} name
 * @private
 */
const removeIgnore = (state, name) => {
    validateName(name);
    if (state.ignored[name]) {
        delete state.ignored[name];
    }
    if (state.anyIgnored && Object.keys(state.ignored).length === 0) {
        state.anyIgnored = false;
    }
};

/**
 * Marks a field to be submitted as `null`. The field keeps its value in `values`.
 *
 * @param {FormContextState} state
 * @param {string} name
 * @private
 */
const submitAsNull = (state, name) => {
    validateName(name);
    if (!state.submittedAsNull[name]) {
        state.submittedAsNull[name] = true;
    }
};

/**
 * Removes the mark that `submitAsNull` set, so the form submits the field's value again.
 *
 * @param {FormContextState} state
 * @param {string} name
 * @private
 */
const removeSubmitAsNull = (state, name) => {
    validateName(name);
    if (state.submittedAsNull[name]) {
        delete state.submittedAsNull[name];
    }
};

/**
 * Get the first displayed field with an error.
 * @param {FormContextState} state - The form context state.
 * @param {string[]} displayFields - The list of fields being displayed.
 * @param {string[]} arrayFields - The list of array fields.
 * @returns {string|null} - The first displayed field with an error, NON_FIELD_ERRORS_KEY, or null if none exist.
 */
function getFirstErrorField(state, displayFields, arrayFields) {
    const allDisplayFields = [NON_FIELD_ERRORS_KEY, ...displayFields];

    const hasErrors = (field) => state.errors[field] && Object.keys(state.errors[field]).length > 0;
    const getArrayFieldKeys = (baseField, suffix = "") => {
        const regex = new RegExp(`^${baseField}\\[\\d+\\]${escapeRegExp(suffix)}$`);
        return Object.keys(state.errors).filter((key) => regex.test(key));
    };

    // Find the first displayed field with an error
    for (const field of allDisplayFields) {
        if (hasErrors(field)) {
            return field;
        }

        if (arrayFields.includes(field)) {
            // Check array-style errors
            const arrayKeys = getArrayFieldKeys(field);
            if (arrayKeys.some(hasErrors)) {
                return arrayKeys.find(hasErrors);
            }
        }

        // Check for nested fields (e.g., field.child)
        const fieldSplit = field.split(".");
        const localFieldName = fieldSplit.pop();
        const parentField = fieldSplit.join(".");
        if (parentField.length && arrayFields.includes(parentField)) {
            const nestedKeys = getArrayFieldKeys(parentField, `.${localFieldName}`);
            for (const key of nestedKeys) {
                if (hasErrors(key)) {
                    return key;
                }
            }
        }
    }

    return null;
}

/**
 * Report whether the reader sees a path's errors where they belong.
 *
 * `FormMessage` shows the errors under `NON_FIELD_ERRORS_KEY`, so that key counts as shown. Any other path counts as
 * shown when a rendered field reports that it displays its own error messages (`state.showsErrors`).
 * @param {FormContextState} state - The form context state.
 * @param {string} path - A key of `state.errors`.
 * @returns {boolean} Whether the path's errors are visible without a validation summary.
 */
function isErrorShownInPlace(state, path) {
    return path === NON_FIELD_ERRORS_KEY || !!state.showsErrors[path];
}

/**
 * The aggregate render failure state of a form, for `useForm` and `useSubForm` to put in their state.
 *
 * A group whose last hook threw aggregates to `false`, so neither value counts it as a failure.
 * @param {() => {[path: string]: RenderFailure|false}} getRenderFailures - Returns the form's `renderFailures`.
 * @returns {{renderErrored: import('vue').ComputedRef<boolean>, renderError: import('vue').ComputedRef<Error|null>}}
 *  The values for `state.renderErrored` and `state.renderError`.
 */
export function renderFailureAggregates(getRenderFailures) {
    const failures = computed(() => Object.values(getRenderFailures()).filter(Boolean));
    return {
        renderErrored: computed(() => failures.value.length > 0),
        renderError: computed(() => failures.value[0]?.error ?? null),
    };
}

/**
 * The form context object, providing methods to update form values, errors, messages,
 * touched state, modified state, and form-level behavior.
 *
 * @typedef {object} FormContext
 * @property {FormContextState} state - The reactive form state.
 *
 * // *** Form Reset & State Management ***
 * @property {() => void} reset - Reset the form to its initial values.
 * @property {(displayFields: string[], arrayFields: string[]) => string|null} getFirstErrorField - Get the first
 *  displayed field with an error.
 *
 * // *** Value & Initial Value Handling ***
 * @property {(name: string, value: any) => void} updateValue - Update a field's value.
 * @property {(name: string) => void} deleteValue - Delete a field's value.
 * @property {(name: string, index: number) => void} removeArrayItem - Remove an array entry and shift its indexed
 *  errors, messages, touched, ignored, submitted-as-null, and focused state with the remaining values.
 * @property {(name: string, value: any) => void} updateInitialValue - Update a field's initial value.
 * @property {(name: string) => void} deleteInitialValue - Delete a field's initial value.
 *
 * // *** Error & Message Handling ***
 * @property {(name: string, childIndex?: number) => void} clearErrors - Clear all errors for a field, or a child's
 *  errors if childIndex is given.
 * @property {(name: string, code: string, message: string) => void} updateError - Update a field's error.
 * @property {(name: string, code?: string) => void} deleteError - Delete a field's error.
 * @property {(name: string, code: string, message: string) => void} updateMessage - Update a field's message.
 * @property {(name: string, childIndex?: number) => void} clearMessages - Clear a field's messages, or a child's
 *  messages if childIndex is given.
 * @property {(name: string, code?: string) => void} deleteMessage - Delete a field's message.
 * @property {(error: import('@vueda/utils/errors.js').ServerFeedbackError) => void} handleServerFormValidationError -
 *  Handle server feedback that should be ingested into form state.
 * @property {(name: string, dependants: string[]|undefined) => void} clearServerErrors - clear errors and messages for
 *  the named field and optionally dependants
 * @property {(name: string, dependants: string[]|undefined) => void} clearChangedServerErrors - Clear server errors
 *  and messages for the named field and its dependants when the field differs from the values that the last request
 *  sent.
 * @property {() => void} recordSubmission - Copy the form's values as the ones that a request sends. Call it just
 *  before the request, so that server feedback stays on each field until the field changes.
 *
 * // *** Touch & Focus Management ***
 * @property {(name: string) => void} setTouched - Mark a field as touched.
 * @property {() => void} setAllTouched - Mark all fields as touched.
 * @property {(name: string) => void} clearTouched - Clear the touched state of a field.
 * @property {() => void} clearAllTouched - Clear the touched state of all fields.
 * @property {(name: string) => void} focus - Focus on a field.
 * @property {(name: string) => void} blur - Blur a field.
 *
 * // *** Ignore State Management ***
 * @property {(name: string) => void} ignore - Mark a field as ignored.
 * @property {(name: string) => void} removeIgnore - Remove the ignored state from a field.
 * @property {(name: string) => void} submitAsNull - Submit a field as `null`. The field keeps its value in `values`,
 *  so its widgets still show that value.
 * @property {(name: string) => void} removeSubmitAsNull - Submit the field's value again. This removes the mark that
 *  `submitAsNull` set.
 *
 * // *** Hook Registrations ***
 * @property {import('@vueda/use/useReactiveHookRegistry.js').BoundRegisterHook} registerIsModifiedHook -
 *  Register a function to track modification.
 * @property {import('@vueda/use/useReactiveHookRegistry.js').BoundUnregisterHook} unregisterIsModifiedHook -
 *  Unregister a modification tracking function.
 * @property {import('@vueda/use/useReactiveHookRegistry.js').BoundRegisterHook} registerIsRequiredHook -
 *  Register a function to track required state.
 * @property {import('@vueda/use/useReactiveHookRegistry.js').BoundUnregisterHook} unregisterIsRequiredHook -
 *  Unregister a required state tracking function.
 * @property {import('@vueda/use/useReactiveHookRegistry.js').BoundRegisterHook} registerIsValidHook -
 *  Register a function to track validation.
 * @property {import('@vueda/use/useReactiveHookRegistry.js').BoundUnregisterHook} unregisterIsValidHook -
 *  Unregister a validation tracking function.
 *
 * // *** Dependency Management ***
 * @property {(fieldRef: import('vue').Ref<string>, dependencyPathsRef: import('vue').Ref<string[]>) => string} registerDependencyValues -
 *  Register a field's dependency paths for reactive value tracking.
 * @property {(registryId: string) => boolean} unregisterDependencyValues -
 *  Unregister a field from dependency value tracking.
 *
 * // *** Field Metadata ***
 * @property {(name: string, labelHook: () => string) => string} registerLabel -
 *  Register a hook returning a rendered field's current label, grouped by field path; returns a registration id.
 * @property {(id: string) => boolean} unregisterLabel -
 *  Unregister a previously registered label hook by its registration id.
 * @property {(name: string, showsErrorsHook: () => boolean) => string} registerShowsErrors -
 *  Register a hook reporting whether a rendered field displays its own error messages, grouped by field path; returns a
 *  registration id.
 * @property {(id: string) => boolean} unregisterShowsErrors -
 *  Unregister a previously registered shows-errors hook by its registration id.
 * @property {(path: string) => boolean} isErrorShownInPlace - Report whether the reader sees a path's errors where
 *  they belong. The path is a key of `state.errors`. `NON_FIELD_ERRORS_KEY` counts as shown, because `FormMessage`
 *  shows it. Any other path counts as shown when a rendered field reports that it displays its own error messages.
 * @property {(name: string, renderFailureHook: () => Omit<RenderFailure, 'path'>) => string} registerRenderFailure -
 *  Register a hook returning a failed field's label and error, grouped by field path; returns a registration id. The
 *  form adds the field path as the entry's `path`.
 * @property {(id: string) => boolean} unregisterRenderFailure -
 *  Unregister a previously registered render failure hook by its registration id.
 */

/**
 * The raw reactive props for the useForm function.
 *
 * @typedef {object} FormContextRawProps
 * @property {{[fieldName: string]: any}} initialValues - The form's initial values. Not mutated, but changes reset the
 *  form.
 */

/**
 * The reactive arguments for the useForm function.
 *
 * @typedef {import('vue').UnwrapNestedRefs<FormContextRawProps>} FormContextProps
 */

/**
 * Generate and provide a form context for a form, using the provided initial values, including methods to update the
 *  form's values, errors, messages, touched state, modified state, and to reset the form.
 *
 * @example
 * ```vue
 * <script setup>
 * import Button from "@vueda/controls/button/Button.vue"
 * import { ConfirmationRequiredError, ServerFeedbackError } from "@vueda/utils/errors.js";
 * const myState = reactive({
 *     submitting: false,
 *     // when initialValues is changed, the form's values are reset to match
 *     initialValues: {},
 * });
 * const formContext = useForm(myState);
 * const handleSubmit = async () => {
 *     try {
 *         myState.submitting = true;
 *         // allow all validation to run
 *         formContext.setAllTouched();
 *         await nextTick();
 *         if (formContext.state.anyError) {
 *             return;
 *         }
 *         if (!formContext.state.anyModified) {
 *             return;
 *         }
 *         formContext.recordSubmission();
 *         await submitToServer(formContext.state.submittingValues);
 *     } catch (e) {
 *         if (e instanceof ServerFeedbackError && !(e instanceof ConfirmationRequiredError)) {
 *             formContext.handleServerFormValidationError(e);
 *             return;
 *         }
 *         throw e;
 *     } finally {
 *         myState.submitting = false;
 *     }
 * };
 * </script>
 * <template>
 * <form @submit.prevent="handleSubmit">
 *     <form-message type="error" />
 *     <form-message type="message" />
 *     <form-field name="field1" label="Field 1">
 *         <form-label>
 *             <widget-input />
 *         </form-label>
 *     </form-field>
 *     <form-field name="field2" label="Field 2" validation="numeric" :max-value="100" :min-value="1">
 *         <form-label>
 *             <widget-input step="1" />
 *         </form-label>
 *     </form-field>
 *     <Button type="submit">Submit</Button>
 * </form>
 * </template>
 * ```
 *
 * @param {FormContextProps} props - The form context's initial values.
 * @returns {FormContext}
 */
export function useForm(props) {
    const hasInitialized = ref(false);
    const modifiedHookRegistry = useReactiveHookRegistry();
    const requiredHookRegistry = useReactiveHookRegistry();
    // Aggregates to the first hook result that is not `true` (a field's message, or `false`), so a
    // path reports why it is invalid rather than whether any hook returned a truthy value. A
    // message string is truthy, so the default some-of-values aggregation would report it as valid.
    const validationHookRegistry = useReactiveHookRegistry((values) => values.find((value) => value !== true) ?? true);
    // Aggregates to the last-registered surviving hook for a path (rather than the default
    // some-of-booleans aggregation), so a field being replaced under the same path is labelled by
    // whichever instance registered most recently, not left labelless by the outgoing instance's
    // unregister.
    const labelHookRegistry = useReactiveHookRegistry((values) => values[values.length - 1]);
    // Default some-of-booleans aggregation: a path shows its errors when any rendered
    // instance for it does.
    const showsErrorsHookRegistry = useReactiveHookRegistry();
    // Aggregates to the last-registered surviving hook for a path, as `labels` does, so a field
    // replaced under the same path reports the incoming instance's failure. The entry's `path` is
    // the group key, so it matches the key whether a `useSubForm` prefixed it or not.
    const renderFailureHookRegistry = useReactiveHookRegistry((values, path) => {
        const failure = values[values.length - 1];
        return failure ? { ...failure, path } : failure;
    });

    /** @type {FormContextState} */
    const state = reactive({
        // *** Meta Information ***
        parentPath: "", // keep similar shape to useSubForm

        // *** Values & Initial State ***
        values: {},
        submittingValues: computed(() => {
            // Paths that exist hold null. This runs before ignored array items close their gaps,
            // which would shift the indexes in these paths.
            const nullPaths = Object.keys(state.submittedAsNull).filter((path) => has(state.values, path));
            if (state.anyIgnored || nullPaths.length) {
                const ignoredFields = Object.entries(state.ignored)
                    .filter(([, value]) => value === true)
                    .map(([key]) => key);
                const nulledValues = cloneDeep(state.values);
                for (const path of nullPaths) {
                    set(nulledValues, path, null);
                }
                const values = omit(nulledValues, ignoredFields);
                for (const ignoredField of ignoredFields) {
                    if (ignoredField.match(/.*\[\d+\]$/)) {
                        const arrayField = ignoredField.split("[").slice(0, -1).join("[");
                        // omit leaves a hole where the item was; filter skips holes, so it removes only
                        // the ignored items and keeps falsy values such as 0, "", false, and null.
                        update(values, arrayField, (array) =>
                            Array.isArray(array) ? array.filter(() => true) : array,
                        );
                    }
                }
                return values;
            }
            return state.values;
        }),
        initialValues: {},

        // *** Validation & Errors ***
        errors: {},
        anyError: false,
        messages: {},
        anyMessage: false,

        // *** Interaction & Focus ***
        touched: {},
        anyTouched: false,
        focused: null,
        submitted: false,
        lastSubmission: null,

        // *** Tracking & Modification ***
        modified: modifiedHookRegistry.computedAggregates,
        anyModified: computed(() => Object.values(state.modified).some(identity)),
        required: requiredHookRegistry.computedAggregates,
        valid: validationHookRegistry.computedAggregates,

        // *** Ignored Fields & Reset Behavior ***
        ignored: {},
        anyIgnored: false,
        submittedAsNull: {},

        // *** Dependency Management ***
        dependencyValues: {},

        // *** Field Metadata ***
        labels: labelHookRegistry.computedAggregates,
        showsErrors: showsErrorsHookRegistry.computedAggregates,
        renderFailures: renderFailureHookRegistry.computedAggregates,
        ...renderFailureAggregates(() => state.renderFailures),
    });
    const dependencyRegistry = useFieldDependencyValuesRegistry(state.values);
    state.dependencyValues = dependencyRegistry.dependencyValues;
    // Allow controlled test manipulation
    /* v8 ignore start */
    if (import.meta.env.MODE === "test") {
        if (props.testErrors) {
            state.errors = cloneDeep(props.testErrors);
            state.anyError = !!Object.keys(state.errors).length;
        }
        if (props.testMessages) {
            state.messages = cloneDeep(props.testMessages);
            state.anyMessage = !!Object.keys(state.messages).length;
        }
        if (props.testTouched) {
            state.touched = cloneDeep(props.testTouched);
            state.anyTouched = !!Object.keys(state.touched).length;
        }
    }
    /* v8 ignore end */

    watch(
        toRef(props, "initialValues"),
        (newInitialValues) => {
            // todo: do we need a trigger for this? I could see initial values changing, but not
            //  wanting to reset the form
            if (newInitialValues && !isEqual(state.initialValues, newInitialValues)) {
                // WARNING: do not replace state.initialValues, existing refs will be lost
                assignReactiveObject(state.initialValues, cloneDeep(newInitialValues));
                reset(state, hasInitialized);
            }
        },
        {
            immediate: true,
            deep: true,
        },
    );
    /** @type{FormContext} */
    const formContext = {
        state: readonly(state),

        // *** Form Reset & State Management ***
        reset: reset.bind(null, state, hasInitialized),
        getFirstErrorField: getFirstErrorField.bind(null, state),

        // *** Value & Initial Value Handling ***
        updateValue: updateValue.bind(null, state),
        deleteValue: deleteValue.bind(null, state),
        removeArrayItem: removeArrayItem.bind(null, state),
        updateInitialValue: updateInitialValue.bind(null, state),
        deleteInitialValue: deleteInitialValue.bind(null, state),

        // *** Error & Message Handling ***
        clearErrors: clearErrors.bind(null, state),
        updateError: updateError.bind(null, state),
        deleteError: deleteError.bind(null, state),
        clearMessages: clearMessages.bind(null, state),
        updateMessage: updateMessage.bind(null, state),
        deleteMessage: deleteMessage.bind(null, state),
        handleServerFormValidationError: handleServerFormValidationError.bind(null, state),
        clearServerErrors: clearServerErrors.bind(null, state),
        clearChangedServerErrors: clearChangedServerErrors.bind(null, state),
        recordSubmission: recordSubmission.bind(null, state),

        // *** Touch & Focus Management ***
        setTouched: setTouched.bind(null, state),
        setAllTouched: setAllTouched.bind(null, state),
        clearTouched: clearTouch.bind(null, state),
        clearAllTouched: clearAllTouched.bind(null, state),
        focus: focus.bind(null, state),
        blur: blur.bind(null, state),

        // *** Ignore State Management ***
        ignore: ignore.bind(null, state),
        removeIgnore: removeIgnore.bind(null, state),
        submitAsNull: submitAsNull.bind(null, state),
        removeSubmitAsNull: removeSubmitAsNull.bind(null, state),

        // *** Hook Registrations ***
        registerIsModifiedHook: modifiedHookRegistry.registerHook,
        unregisterIsModifiedHook: modifiedHookRegistry.unregisterHook,
        registerIsRequiredHook: requiredHookRegistry.registerHook,
        unregisterIsRequiredHook: requiredHookRegistry.unregisterHook,
        registerIsValidHook: validationHookRegistry.registerHook,
        unregisterIsValidHook: validationHookRegistry.unregisterHook,
        registerDependencyValues: dependencyRegistry.register,
        unregisterDependencyValues: dependencyRegistry.unregister,

        // *** Field Metadata ***
        registerLabel: labelHookRegistry.registerHook,
        unregisterLabel: labelHookRegistry.unregisterHook,
        registerShowsErrors: showsErrorsHookRegistry.registerHook,
        unregisterShowsErrors: showsErrorsHookRegistry.unregisterHook,
        isErrorShownInPlace: isErrorShownInPlace.bind(null, state),
        registerRenderFailure: renderFailureHookRegistry.registerHook,
        unregisterRenderFailure: renderFailureHookRegistry.unregisterHook,
    };
    provide(FormContextSymbol, formContext);
    return formContext;
}
