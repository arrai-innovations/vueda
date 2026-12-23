/**
 * @module use/useFormLock
 * @description Locks a form's controls while its save runs, and returns focus afterwards to the control that had it
 *  when the save began.
 */
import { useEventListener } from "@vueuse/core";
import { computed, onScopeDispose, toValue, watch } from "vue";

// The controls that the Tab key reaches. A widget gives its helper buttons `tabindex="-1"`, such as the button that
// deletes a tag or steps a number.
const TABBABLE_CONTROL = ['input:not([type="hidden"])', "select", "textarea", "button", "[tabindex]"]
    .map((control) => `${control}:not([disabled]):not([tabindex="-1"])`)
    .join(", ");

/**
 * @typedef {object} FormLockOptions
 * @property {import('vue').Ref<HTMLFormElement|null>} formElement - The `<form>` element to lock.
 * @property {import('vue').MaybeRefOrGetter<boolean|undefined>} locked - Whether the save runs. Bind the same state
 *  that disables the submit button, so the lock and the button always agree.
 * @property {import('@vueda/use/useForm.js').FormContext} [formContext] - The form's context. Its `focused` path
 *  names the field that has focus, which the lock finds again when a successful save re-renders the field.
 * @property {import('vue').MaybeRefOrGetter<import('@vueda/utils/submittedPaths.js').SubmittedRows|null|undefined>} [savedRows] -
 *  The rows that the save sent, such as `useObjectForm`'s `savedRows`. When the save removes an inline row, the rows
 *  below it move up. The lock then returns focus to the row that had it, at the row's new position.
 */

/**
 * @typedef {object} FormLock
 * @property {import('vue').ComputedRef<{ inert?: true, "aria-busy"?: "true" }>} attrs - Attributes to bind on the
 *  `<form>` element. The object is empty while the form is unlocked. `inert` blocks pointer, keyboard, and focus input
 *  for every control inside the form, which includes submitting it with Enter. `aria-busy` tells assistive technology
 *  that the form is saving, and themes style the saving form from it.
 */

/**
 * Locks a form while its save runs.
 *
 * While `locked` is true, the form is `inert`, so the user cannot change a value, add or remove an inline row, or
 * submit again. A popup that a control in the form opened, such as a dropdown list or a calendar, renders outside the
 * form. The lock makes each open popup `inert` too. The lock leaves each control's own disabled state and styling
 * alone.
 *
 * A focused control that becomes inert loses focus. That blur does not count as the user leaving the field: the field
 * keeps its server errors and warnings, and its `touched` state and any text that a widget commits on blur stay as
 * they were.
 *
 * When the lock ends, focus returns to the control that had it when the lock began: a field in the form, or a submit
 * button that the form owns. A field that the save re-rendered is found again by its form path. With `savedRows`,
 * that path follows an inline row that the save moved, and focus does not return when the row cannot be found. Focus
 * returns only while the form is still in the document, and only when focus is on the page body or inside an alert
 * dialog that is closing, which is where the lock or the save's confirmation dialog left it. Focus that the user
 * moved elsewhere during the save stays there, and the form context then counts the user as having left the field.
 *
 * @example
 * ```vue
 * <script setup>
 * import { useFormLock } from '@vueda/use/useFormLock.js';
 * import { useTemplateRef } from 'vue';
 *
 * const formElement = useTemplateRef('form');
 * const { attrs: formLockAttrs } = useFormLock({
 *   formElement,
 *   locked: () => objectForm.state.loading,
 *   formContext,
 *   savedRows: () => objectForm.savedRows,
 * });
 * </script>
 * <template>
 *   <form ref="form" v-bind="formLockAttrs" @submit.prevent="objectForm.submit">
 *     ...
 *   </form>
 * </template>
 * ```
 *
 * @param {FormLockOptions} options - The form to lock and the state that locks it.
 * @returns {FormLock}
 */
export function useFormLock({ formElement, locked, formContext, savedRows }) {
    const isLocked = computed(() => !!toValue(locked));

    // The control that had focus when the lock began, and the form path of its field. `pastRows` holds the rows of an
    // earlier save when the form already shows that save's result, so `path` is already the field's saved path.
    /** @type {{ element: HTMLElement, path: string|null, pastRows: object|null }|null} */
    let returnTarget = null;

    // Capture phase on the form runs before the control's own listeners, so stopping the event here keeps them from
    // running. A widget can listen for either event. While the form is locked, nothing inside it can take focus, so
    // each of these events comes from the lock.
    useEventListener(
        formElement,
        ["blur", "focusout"],
        (event) => {
            if (isLocked.value) {
                event.stopPropagation();
            }
        },
        { capture: true },
    );

    // Popups that the lock made inert, so that it unlocks only those.
    /** @type {HTMLElement[]} */
    let lockedPopups = [];

    // The open popups that controls in the form opened, including a popup that another popup opened. Each control names
    // its open popup by `aria-controls`. A popup that renders inside the form is locked with the form.
    const openPopups = () => {
        const form = formElement.value;
        const popups = new Set();
        const visit = (root) => {
            for (const trigger of root?.querySelectorAll('[aria-expanded="true"][aria-controls]') ?? []) {
                const popup = root.ownerDocument.getElementById(trigger.getAttribute("aria-controls"));
                if (popup && !form.contains(popup) && !popups.has(popup)) {
                    popups.add(popup);
                    visit(popup);
                }
            }
        };
        visit(form);
        return [...popups];
    };

    const lockPopups = () => {
        lockedPopups = openPopups().filter((popup) => !popup.inert);
        for (const popup of lockedPopups) {
            popup.inert = true;
        }
    };

    const unlockPopups = () => {
        for (const popup of lockedPopups) {
            popup.inert = false;
        }
        lockedPopups = [];
    };
    onScopeDispose(unlockPopups);

    const focusedControl = () => {
        const form = formElement.value;
        const active = form?.ownerDocument.activeElement;
        if (!active || active === form.ownerDocument.body) {
            return null;
        }
        if (form.contains(active) || openPopups().some((popup) => popup.contains(active))) {
            const rows = toValue(savedRows);
            return {
                element: active,
                path: formContext?.state.focused ?? null,
                pastRows: rows?.anyRemoved() ? rows : null,
            };
        }
        // A submit button outside the form, such as one in a sticky action bar, names the form by its `form` attribute.
        if (active.form === form) {
            return { element: active, path: null, pastRows: null };
        }
        return null;
    };

    const focusIsUnclaimed = (form) => {
        const active = form.ownerDocument.activeElement;
        return (
            !active ||
            active === form.ownerDocument.body ||
            !!active.closest('[role="alertdialog"][data-state="closed"]')
        );
    };

    // A view can lock once for a save and again for the retrieval that puts the saved rows in the form. The path moves
    // when those rows arrive, in whichever lock covers it.
    const currentPath = ({ path, pastRows }) => {
        const rows = toValue(savedRows);
        return path && rows && rows !== pastRows ? rows.toSavedPath(path) : path;
    };

    const findControl = (target, form) => {
        const { element } = target;
        const usable = element.isConnected && !element.disabled;
        const path = currentPath(target);
        if (path === target.path && usable) {
            return element;
        }
        if (!path) {
            return null;
        }
        // FieldRenderer renders an anchor named by the field's form path just before the field's content.
        const anchor = [...form.ownerDocument.getElementsByName(path)].find(
            (el) => el.matches("a") && form.contains(el),
        );
        const content = anchor?.nextElementSibling;
        // An inline can keep a moved row's element, or reuse it for the row that took its place.
        if (usable && content?.contains(element)) {
            return element;
        }
        return content?.querySelector(TABBABLE_CONTROL) ?? null;
    };

    const returnFocus = (target) => {
        const form = formElement.value;
        if (!form?.isConnected || !focusIsUnclaimed(form)) {
            return;
        }
        findControl(target, form)?.focus({ preventScroll: true });
    };

    // The lock hid the blur of a field that had focus. When focus did not come back, the user has left that field.
    const leaveField = (path) => {
        const form = formElement.value;
        const active = form?.ownerDocument.activeElement;
        const inForm = form?.contains(active) || openPopups().some((popup) => popup.contains(active));
        if (path && !inForm && formContext.state.focused === path) {
            formContext.blur(path);
        }
    };

    // Synchronous, so the control is recorded before the render that makes the form inert moves focus off it. A lock
    // that ends and begins again before a render keeps the recorded control, because the form stayed inert throughout.
    watch(
        isLocked,
        (nowLocked) => {
            if (nowLocked) {
                returnTarget ??= focusedControl();
            }
        },
        { flush: "sync" },
    );
    // After the render that changes the form's `inert`, so the popups lock and unlock with it, and the control can take
    // focus again.
    watch(
        isLocked,
        (nowLocked) => {
            if (nowLocked) {
                lockPopups();
                return;
            }
            unlockPopups();
            if (!returnTarget) {
                return;
            }
            const target = returnTarget;
            returnTarget = null;
            returnFocus(target);
            leaveField(target.path);
        },
        { flush: "post" },
    );

    // Empty while unlocked, so an `inert` or `aria-busy` that the view's parent passes stays in place.
    const attrs = computed(() => (isLocked.value ? { inert: true, "aria-busy": "true" } : {}));

    return { attrs };
}
