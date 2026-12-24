import { mockLifecycle, scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { NON_FIELD_ERRORS_KEY } from "@vueda/utils/constants.js";
import { ConfirmationRequiredError } from "@vueda/utils/errors.js";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import flushPromises from "flush-promises";
import { defineComponent, h, onBeforeUnmount, onMounted } from "vue";

const ErrorDisplayStub = defineComponent({
    name: "ErrorDisplayStub",
    props: ["error", "errored"],
    setup(props) {
        return () =>
            h("div", {
                "data-qa": "error-display",
                "data-error": props.error ? "true" : "false",
                "data-errored": String(props.errored),
            });
    },
});

const FormMessageStub = defineComponent({
    name: "FormMessageStub",
    setup(_, { slots }) {
        return () => h("div", { "data-qa": "form-message" }, slots.default ? slots.default() : null);
    },
});

const ButtonStub = defineComponent({
    name: "ButtonStub",
    props: ["loading"],
    emits: ["click"],
    setup(props, { emit, slots }) {
        return () => {
            const children = slots.default?.();
            const textNode = children?.find((c) => typeof c.children === "string");
            const label = textNode?.children;
            return h(
                "button",
                {
                    "data-qa": "prime-button",
                    "data-label": typeof label === "string" ? label.trim() : undefined,
                    "data-loading": String(props.loading),
                    onClick: (event) => emit("click", event),
                },
                children,
            );
        };
    },
});

const { makeUseThemeMock } = await vi.hoisted(() => import("@tests/unit/themeStub.js"));
const mockedUseTheme = makeUseThemeMock({ slotResolver: () => "theme" });
vi.mock("@vueda/use/useTheme.js", () => ({ useTheme: mockedUseTheme, THEME_OVERRIDE_PROPS: {} }));
const mockedUseModelConfig = vi.fn(() => ({ config: { actionRedirects: {} } }));
vi.mock("@vueda/use/useModelConfig", () => ({ useModelConfig: mockedUseModelConfig }));

const toastMock = {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
    loading: vi.fn(),
    message: vi.fn(),
};
vi.mock("@arrai-innovations/vue-sonner", () => ({ toast: toastMock }));

const routerPush = vi.fn();
vi.mock("vue-router", () => ({
    useRouter: () => ({ push: routerPush }),
}));

const defaultOnSubmitNotAnyModified = vi.fn(async () => undefined);
vi.mock("@vueda/use/useObjectForm.js", async () => {
    const actual = await vi.importActual("@vueda/use/useObjectForm.js");
    return {
        __esModule: true,
        ...actual,
        defaultOnSubmitNotAnyModified,
    };
});

const FeedbackSpinnerStub = defineComponent({
    name: "FeedbackSpinnerStub",
    setup() {
        return () => h("div", { "data-qa": "feedback-spinner" });
    },
});

// Mirrors the real dialog's consumer registration so the controller's fail-closed guard stays off
// and confirm/cancel can be driven through the controller in tests. Also mirrors the real
// dialog's `warnings` scoped slot (`{ warnings, bulk }`), so ActionForm's `form-confirm-dialog-warnings`
// forwarding can be exercised the same way it works against the real FormConfirmDialog. When
// ActionForm doesn't supply a `#warnings` template at all (no `form-confirm-dialog-warnings` slot
// given), `slots.warnings` is undefined here too, mirroring how the real FormConfirmDialog's own
// default rendering shows through in that case.
const FormConfirmDialogStub = defineComponent({
    name: "FormConfirmDialogStub",
    props: ["controller"],
    setup(props, { slots }) {
        onMounted(() => props.controller.register?.());
        onBeforeUnmount(() => props.controller.unregister?.());
        return () =>
            h(
                "div",
                {
                    "data-qa": "form-confirm-dialog",
                    "data-open": String(props.controller.open),
                },
                [
                    h(
                        "div",
                        { "data-qa": "form-confirm-dialog-warnings-slot" },
                        slots.warnings
                            ? slots.warnings({ warnings: props.controller.messages, bulk: props.controller.bulk })
                            : h("div", { "data-qa": "form-confirm-dialog-default-warnings" }),
                    ),
                ],
            );
    },
});

vi.mock("@vueda/display/error-display/ErrorDisplay.vue", () => ({ default: ErrorDisplayStub }));
vi.mock("@vueda/form/confirm/FormConfirmDialog.vue", () => ({ default: FormConfirmDialogStub }));
vi.mock("@vueda/form/form-model/FormMessage.vue", () => ({ default: FormMessageStub }));
vi.mock("@vueda/controls/button/Button.vue", () => ({ default: ButtonStub }));
vi.mock("@vueda/display/loading/LoadingSpinnerInline.vue", () => ({ default: FeedbackSpinnerStub }));

const lifecycle = mockLifecycle(vi);
const { mockedOnDeactivated, runDeactivatedHooks, clearDeactivated } = lifecycle;

let ActionForm, vue;

function createFormContext(overrides = {}) {
    const state = vue.reactive({
        anyError: false,
        errors: {},
        submittingValues: {},
        anyModified: overrides.anyModified ?? true,
        ...overrides.state,
    });
    return {
        state,
        setAllTouched: vi.fn(),
        handleServerFormValidationError: vi.fn(),
        clearServerErrors: vi.fn(),
        clearChangedServerErrors: vi.fn(),
        recordSubmission: vi.fn(),
        isErrorShownInPlace: (path) => path === NON_FIELD_ERRORS_KEY || !!state.showsErrors?.[path],
        ...overrides.methods,
    };
}

function mountActionForm(options = {}) {
    const formContext = createFormContext(options.formContext || {});
    const wrapper = mount(ActionForm, {
        props: {
            runAction: options.runAction,
            actionState: options.actionState,
            fetchState: options.fetchState,
            redirectTo: options.redirectTo,
            hasInput: options.hasInput,
            onSubmissionSuccessHandler: options.onSubmissionSuccessHandler,
            onSubmissionErrorHandler: options.onSubmissionErrorHandler,
            actionSuccessSummary: options.actionSuccessSummary,
            actionErrorSummary: options.actionErrorSummary,
            app: "app",
            model: "model",
            action: "activate",
            ...options.props,
        },
        slots: options.slots,
        attachTo: options.attachTo,
        global: {
            provide: { [FormContextSymbol]: formContext },
        },
    });
    return { wrapper, formContext };
}

describe("lib/views/ActionForm.vue", () => {
    beforeEach(async () => {
        vi.doMock("vue", async () => {
            const actual = await vi.importActual("vue");
            return { __esModule: true, ...actual, onDeactivated: mockedOnDeactivated };
        });
        vue = await import("vue");
        ActionForm = (await import("@vueda/views/ActionForm.vue")).default;
        vi.doUnmock("vue");
        Object.values(toastMock).forEach((fn) => fn.mockClear());
        routerPush.mockClear();
        defaultOnSubmitNotAnyModified.mockClear();
        mockedUseTheme.mockClear();
        mockedUseModelConfig.mockClear();
        clearDeactivated();
    });

    describe("Rendering", () => {
        scopedIt("renders error display and default buttons", () => {
            const { wrapper } = mountActionForm({
                fetchState: { error: new Error("boom"), loading: true },
            });
            const root = wrapper.get('[data-qa="action-form-root"]');
            expect(root.exists()).toBe(true);
            const display = wrapper.get('[data-qa="error-display"]');
            expect(display.attributes("data-error")).toBe("true");
            expect(display.attributes("data-errored")).toBe("true");
            const buttons = wrapper.findAll('[data-qa="prime-button"]');
            expect(buttons).toHaveLength(2);
            expect(buttons[0].text()).toContain("Yes, continue");
        });

        scopedIt("renders the action bar after the form content by default, with a cancel button", () => {
            const { wrapper } = mountActionForm();
            const form = wrapper.get("form");
            const buttons = form.get('[data-qa="action-form-buttons"]');
            expect(buttons.findAll('[data-qa="prime-button"]').map((b) => b.text().trim())).toEqual([
                "Yes, continue",
                "Cancel, go back",
            ]);
            expect(wrapper.findComponent({ name: "StickyBar" }).exists()).toBe(false);
        });

        scopedIt("with page, renders the action bar in a bottom-zone StickyBar after the content", () => {
            const { wrapper } = mountActionForm({ props: { page: true } });
            const stickyBar = wrapper.findComponent({ name: "StickyBar" });
            expect(stickyBar.exists()).toBe(true);
            expect(stickyBar.props("zone")).toBe("bottom");
            expect(stickyBar.props("reveal")).toBe("always");
            const buttons = stickyBar.get('[data-qa="action-form-buttons"]');
            const content = wrapper.get('[data-qa="action-form-content"]');
            // Outside the content wrapper, so the bar stays out of the page gutter without a sticky stack.
            expect(content.find('[data-qa="action-form-buttons"]').exists()).toBe(false);
            const order = buttons.element.compareDocumentPosition(content.element);
            expect(order & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy();
        });

        scopedIt("ties the confirm button to the form by id, so it submits from outside the form", () => {
            const { wrapper } = mountActionForm({ props: { page: true } });
            const formId = wrapper.get("form").attributes("id");
            expect(formId).toBeTruthy();
            const confirm = wrapper.get('[data-qa="action-form-buttons"] [data-qa="prime-button"]');
            expect(confirm.attributes("form")).toBe(formId);
        });

        scopedIt("leaves the form attribute off the confirm button without page", () => {
            const { wrapper } = mountActionForm();
            const confirm = wrapper.get('[data-qa="action-form-buttons"] [data-qa="prime-button"]');
            expect(confirm.attributes("form")).toBeUndefined();
        });

        scopedIt("gives each page form an id that is unique across Vue apps", () => {
            // Each mount() is a separate Vue app, as each documentation demo is. useId() restarts in
            // every app, so it would give both forms the same id.
            const first = mountActionForm({ props: { page: true }, attachTo: document.body }).wrapper;
            const second = mountActionForm({ props: { page: true }, attachTo: document.body }).wrapper;
            try {
                expect(first.get("form").attributes("id")).not.toBe(second.get("form").attributes("id"));
                for (const wrapper of [first, second]) {
                    const confirm = wrapper.get('[data-qa="action-form-buttons"] [data-qa="prime-button"]');
                    expect(confirm.element.form).toBe(wrapper.get("form").element);
                }
            } finally {
                first.unmount();
                second.unmount();
            }
        });

        scopedIt("passes the form id to a confirm-button slot", () => {
            const { wrapper } = mountActionForm({
                props: { page: true },
                slots: {
                    "confirm-button": `<template #confirm-button="{ form }"><button data-qa="custom-confirm" type="submit" :form="form">Go</button></template>`,
                },
            });
            expect(wrapper.get('[data-qa="custom-confirm"]').attributes("form")).toBe(
                wrapper.get("form").attributes("id"),
            );
        });

        scopedIt("renders no cancel button when cancelButton is false", () => {
            const { wrapper } = mountActionForm({ props: { cancelButton: false } });
            const labels = wrapper
                .get('[data-qa="action-form-buttons"]')
                .findAll('[data-qa="prime-button"]')
                .map((b) => b.text().trim());
            expect(labels).toEqual(["Yes, continue"]);
        });

        scopedIt("renders slot overrides for action bar", async () => {
            const { wrapper } = mountActionForm({
                slots: {
                    "action-bar": ({ handleConfirm, handleCancelClick }) =>
                        h("div", { "data-qa": "custom-bar" }, [
                            h(
                                "button",
                                {
                                    id: "confirm",
                                    onClick: () => handleConfirm(),
                                },
                                "confirm",
                            ),
                            h(
                                "button",
                                {
                                    id: "cancel",
                                    onClick: (e) => handleCancelClick(e),
                                },
                                "cancel",
                            ),
                        ]),
                },
            });
            await wrapper.find("#confirm").trigger("click");
            await flushPromises();
            await wrapper.find("#cancel").trigger("click");
            expect(wrapper.find('[data-qa="custom-bar"]').exists()).toBe(true);
        });
    });

    describe("Confirm flow", () => {
        scopedIt("runs action and redirects on success", async () => {
            const runAction = vi.fn(() => Promise.resolve("ok"));
            const redirectTo = vi.fn();
            const { wrapper } = mountActionForm({ runAction, redirectTo });
            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();
            expect(runAction).toHaveBeenCalledWith({ dryRun: false, formValues: {} });
            expect(redirectTo).toHaveBeenCalledWith("success");
            expect(toastMock.success).toHaveBeenCalledWith("Action Succeeded", expect.any(Object));
        });

        scopedIt("uses onSubmissionSuccessHandler when provided", async () => {
            const runAction = vi.fn(() => Promise.resolve("ok"));
            const handler = vi.fn();
            const redirectTo = vi.fn();
            const { wrapper } = mountActionForm({
                runAction,
                redirectTo,
                onSubmissionSuccessHandler: handler,
            });
            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();
            expect(handler).toHaveBeenCalledWith("ok");
            expect(redirectTo).not.toHaveBeenCalled();
            expect(toastMock.success).not.toHaveBeenCalled();
        });

        scopedIt("performs dry run automatically when ready", async () => {
            const runAction = vi.fn(() => Promise.resolve("ok"));
            const onSubmissionSuccessHandler = vi.fn();
            const redirectTo = vi.fn();
            const { wrapper } = mountActionForm({
                runAction,
                redirectTo,
                onSubmissionSuccessHandler,
            });

            await wrapper.setProps({ readyToDryRun: true });
            await flushPromises();

            expect(runAction).toHaveBeenCalledWith({ dryRun: true, formValues: {} });
            expect(onSubmissionSuccessHandler).not.toHaveBeenCalled();
            expect(toastMock.success).not.toHaveBeenCalled();
            expect(redirectTo).not.toHaveBeenCalled();
        });

        scopedIt("handles default error flow", async () => {
            const error = new Error("bad");
            const runAction = vi.fn(() => Promise.reject(error));
            const { wrapper } = mountActionForm({ runAction });
            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();
            expect(wrapper.find('[data-qa="error-display"]').attributes("data-error")).toBe("true");
            expect(toastMock.error).toHaveBeenCalled();
        });

        scopedIt("respects custom error handler", async () => {
            const error = new Error("bad");
            const runAction = vi.fn(() => Promise.reject(error));
            const handler = vi.fn(async () => true);
            const { wrapper } = mountActionForm({ runAction, onSubmissionErrorHandler: handler });
            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();
            expect(handler).toHaveBeenCalled();
            expect(wrapper.find('[data-qa="error-display"]').attributes("data-error")).toBe("false");
            expect(toastMock.error).not.toHaveBeenCalled();
        });

        scopedIt("actionState error should be displayed when not handled", async () => {
            const actionState = vue.reactive({
                error: null,
                errored: false,
                loading: false,
            });
            const runAction = vi.fn(() => {
                actionState.error = new Error("auth error");
                actionState.errored = true;
                return Promise.resolve();
            });

            const { wrapper } = mountActionForm({ runAction, actionState });

            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();

            const display = wrapper.get('[data-qa="error-display"]');
            expect(display.attributes("data-error")).toBe("true");
            expect(display.attributes("data-errored")).toBe("true");
        });

        scopedIt("does not display actionState error when handled", async () => {
            const actionState = vue.reactive({
                error: null,
                errored: false,
                loading: false,
            });
            const runAction = vi.fn(() => {
                actionState.error = new Error("handled error");
                actionState.errored = true;
                return Promise.resolve();
            });
            const handler = vi.fn(async () => true); // Returns true = handled

            const { wrapper } = mountActionForm({
                runAction,
                actionState,
                onSubmissionErrorHandler: handler,
            });

            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();

            const display = wrapper.get('[data-qa="error-display"]');
            expect(display.attributes("data-error")).toBe("false");
            expect(display.attributes("data-errored")).toBe("false");
        });
    });

    describe("Input validation", () => {
        scopedIt("prevents submission when no changes with input", async () => {
            const runAction = vi.fn();
            const { wrapper, formContext } = mountActionForm({
                hasInput: true,
                runAction,
                formContext: { state: { anyModified: false } },
            });
            const originalState = globalThis.state;
            globalThis.state = formContext.state;
            try {
                await wrapper.find("form").trigger("submit.prevent");
                await flushPromises();
            } finally {
                if (originalState === undefined) {
                    delete globalThis.state;
                } else {
                    globalThis.state = originalState;
                }
            }
            expect(formContext.setAllTouched).toHaveBeenCalled();
            expect(defaultOnSubmitNotAnyModified).toHaveBeenCalledWith({ toast: expect.any(Object) });
            expect(runAction).not.toHaveBeenCalled();
        });

        scopedIt("blocks submission when client validation errors exist", async () => {
            const runAction = vi.fn();
            const { wrapper, formContext } = mountActionForm({
                hasInput: true,
                runAction,
                formContext: {
                    state: {
                        anyModified: true,
                        anyError: true,
                        errors: { field: { client: "invalid" } },
                    },
                },
            });
            const originalState = globalThis.state;
            globalThis.state = formContext.state;
            try {
                await wrapper.find("form").trigger("submit.prevent");
                await flushPromises();
            } finally {
                if (originalState === undefined) {
                    delete globalThis.state;
                } else {
                    globalThis.state = originalState;
                }
            }
            expect(formContext.setAllTouched).toHaveBeenCalled();
            expect(runAction).not.toHaveBeenCalled();
            expect(toastMock.warning).toHaveBeenCalledWith("Submission Blocked", expect.any(Object));
        });
    });

    describe("Validation summary", () => {
        scopedIt("names a labelled field by its label, not its key", () => {
            const { wrapper } = mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: { email: { invalid: "Enter a valid email address." } },
                        labels: { email: "Email" },
                    },
                },
            });
            const field = wrapper.get('[data-qa="action-form-validation-field"]');
            expect(field.text()).toBe("Email");
        });

        scopedIt("names the field from its key when no field registered a label for it", () => {
            const { wrapper } = mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: { purchase_order: { invalid: "This field is required." } },
                        labels: {},
                    },
                },
            });
            const field = wrapper.get('[data-qa="action-form-validation-field"]');
            expect(field.text()).toBe("Purchase order");
        });

        scopedIt("keeps an error keyed to a field the form does not render, named from its key", () => {
            const { wrapper } = mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: {
                            email: { invalid: "Enter a valid email address." },
                            non_rendered_field: { server: "Unexpected server error." },
                        },
                        labels: { email: "Email" },
                    },
                },
            });
            const fields = wrapper.findAll('[data-qa="action-form-validation-field"]').map((f) => f.text());
            expect(fields).toEqual(["Email", "Non rendered field"]);
        });

        scopedIt("shows no summary when every field error is already shown beside its field", () => {
            const { wrapper } = mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: {
                            email: { invalid: "Enter a valid email address." },
                            password: { required: "This field is required." },
                        },
                        labels: { email: "Email", password: "Password" },
                        showsErrors: { email: true, password: true },
                    },
                },
            });
            expect(wrapper.find('[data-qa="action-form-validation"]').exists()).toBe(false);
        });

        scopedIt("keeps an error on a field rendered without an inline message row", () => {
            const { wrapper } = mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: { token: { invalid: "This token has expired." } },
                        labels: { token: "Token" },
                        showsErrors: { token: false },
                    },
                },
            });
            const fields = wrapper.findAll('[data-qa="action-form-validation-field"]').map((f) => f.text());
            expect(fields).toEqual(["Token"]);
        });

        scopedIt("lists only the errors no field shows when shown and unshown errors mix", () => {
            const { wrapper } = mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: {
                            email: { invalid: "Enter a valid email address." },
                            token: { invalid: "This token has expired." },
                            non_rendered_field: { server: "Unexpected server error." },
                        },
                        labels: { email: "Email", token: "Token" },
                        showsErrors: { email: true, token: false },
                    },
                },
            });
            const fields = wrapper.findAll('[data-qa="action-form-validation-field"]').map((f) => f.text());
            expect(fields).toEqual(["Token", "Non rendered field"]);
            expect(wrapper.get('[data-qa="action-form-validation-title"]').text()).toBe(
                "Cannot run action — 2 fields need attention",
            );
        });

        scopedIt("passes only the surviving errors to the validation-summary slot", () => {
            const scope = vi.fn(() => h("div", { "data-qa": "custom-summary" }));
            mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: {
                            email: { invalid: "Enter a valid email address." },
                            token: { invalid: "This token has expired." },
                        },
                        labels: { email: "Email", token: "Token" },
                        showsErrors: { email: true, token: false },
                    },
                },
                slots: { "validation-summary": scope },
            });
            expect(scope).toHaveBeenCalledWith(
                expect.objectContaining({
                    count: 1,
                    title: "Cannot run action — 1 field needs attention",
                    description: "These errors are not shown beside a field. Resolve them, then try again.",
                    entries: [
                        { field: "token", label: "Token", messages: ["This token has expired."], renderFailed: false },
                    ],
                }),
            );
        });

        scopedIt("renders the summary above the form, in the non-field error block", () => {
            const { wrapper } = mountActionForm({
                formContext: {
                    state: {
                        anyError: true,
                        errors: { token: { invalid: "This token has expired." } },
                        showsErrors: { token: false },
                    },
                },
            });
            const summary = wrapper.get('[data-qa="action-form-validation"]').element;
            const form = wrapper.get("form").element;
            const [nonFieldError, nonFieldWarning] = wrapper.findAll('[data-qa="form-message"]').map((m) => m.element);
            expect(form.contains(summary)).toBe(false);
            expect(summary.compareDocumentPosition(form) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
            expect(nonFieldError.compareDocumentPosition(summary) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
            expect(summary.compareDocumentPosition(nonFieldWarning) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
            expect(summary.parentElement).toBe(nonFieldError.parentElement);
        });
    });

    describe("Warning confirmation", () => {
        scopedIt("mounts FormConfirmDialog wired to the confirmation controller", () => {
            const { wrapper } = mountActionForm();
            const dialog = wrapper.findComponent(FormConfirmDialogStub);
            expect(dialog.exists()).toBe(true);
            const controller = dialog.props("controller");
            expect(controller.open).toBe(false);
            // The dialog registered itself as the consumer that resolves confirmation requests.
            expect(controller.consumers).toBe(1);
        });

        scopedIt("opens the dialog on a 409 and retries with the digest when confirmed", async () => {
            const error = new ConfirmationRequiredError(
                { confirmation_required: true, digest: "d1", warnings: { count: ["unusual"] } },
                {},
            );
            const runAction = vi.fn(({ acknowledgeWarnings }) =>
                acknowledgeWarnings === "d1" ? Promise.resolve("ok") : Promise.reject(error),
            );
            const redirectTo = vi.fn();
            const { wrapper } = mountActionForm({ runAction, redirectTo });
            const controller = wrapper.findComponent(FormConfirmDialogStub).props("controller");

            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();
            expect(controller.open).toBe(true);
            expect(runAction).toHaveBeenCalledTimes(1);
            expect(toastMock.error).not.toHaveBeenCalled();

            controller.confirm();
            await flushPromises();

            expect(runAction).toHaveBeenCalledTimes(2);
            expect(runAction).toHaveBeenLastCalledWith({
                formValues: {},
                dryRun: false,
                acknowledgeWarnings: "d1",
            });
            expect(toastMock.success).toHaveBeenCalled();
            expect(redirectTo).toHaveBeenCalledWith("success");
        });

        scopedIt("leaves the action unrun without an error banner when cancelled", async () => {
            const error = new ConfirmationRequiredError(
                { confirmation_required: true, digest: "d1", warnings: { count: ["unusual"] } },
                {},
            );
            const runAction = vi.fn(() => Promise.reject(error));
            const redirectTo = vi.fn();
            const { wrapper } = mountActionForm({ runAction, redirectTo });
            const controller = wrapper.findComponent(FormConfirmDialogStub).props("controller");

            await wrapper.find("form").trigger("submit.prevent");
            await flushPromises();
            expect(controller.open).toBe(true);

            controller.cancel();
            await flushPromises();

            expect(runAction).toHaveBeenCalledTimes(1);
            expect(toastMock.success).not.toHaveBeenCalled();
            expect(toastMock.error).not.toHaveBeenCalled();
            expect(redirectTo).not.toHaveBeenCalled();
            expect(wrapper.get('[data-qa="error-display"]').attributes("data-errored")).toBe("false");
        });

        scopedIt(
            "falls through to FormConfirmDialog's own default rendering when no form-confirm-dialog-warnings slot is provided",
            async () => {
                const error = new ConfirmationRequiredError(
                    { confirmation_required: true, digest: "d1", warnings: { count: ["unusual"] } },
                    {},
                );
                const runAction = vi.fn(() => Promise.reject(error));
                const { wrapper } = mountActionForm({ runAction });

                await wrapper.find("form").trigger("submit.prevent");
                await flushPromises();

                expect(wrapper.find('[data-qa="form-confirm-dialog-default-warnings"]').exists()).toBe(true);
            },
        );

        scopedIt(
            "forwards the controller's warnings mapping and bulk flag to the form-confirm-dialog-warnings slot",
            async () => {
                const error = new ConfirmationRequiredError(
                    {
                        confirmation_required: true,
                        digest: "d1",
                        warnings: { count: ["A negative count is unusual."] },
                    },
                    {},
                    { bulk: false },
                );
                const runAction = vi.fn(() => Promise.reject(error));
                const { wrapper } = mountActionForm({
                    runAction,
                    slots: {
                        "form-confirm-dialog-warnings": `<template #form-confirm-dialog-warnings="{ warnings, bulk }">
                            <div data-qa="custom-warnings" :data-bulk="bulk">{{ JSON.stringify(warnings) }}</div>
                        </template>`,
                    },
                });

                await wrapper.find("form").trigger("submit.prevent");
                await flushPromises();

                const custom = wrapper.get('[data-qa="custom-warnings"]');
                expect(JSON.parse(custom.text())).toEqual({ count: ["A negative count is unusual."] });
                expect(custom.attributes("data-bulk")).toBe("false");
            },
        );

        scopedIt(
            "forwards bulk:true from a custom bulk run-action's response even when it targets one object",
            async () => {
                const error = new ConfirmationRequiredError(
                    { confirmation_required: true, digest: "d1", warnings: { 9: { count: ["unusual"] } } },
                    {},
                    { bulk: true },
                );
                const runAction = vi.fn(() => Promise.reject(error));
                const { wrapper } = mountActionForm({
                    runAction,
                    slots: {
                        "form-confirm-dialog-warnings": `<template #form-confirm-dialog-warnings="{ warnings, bulk }">
                            <div data-qa="custom-warnings" :data-bulk="bulk">{{ JSON.stringify(warnings) }}</div>
                        </template>`,
                    },
                });

                await wrapper.find("form").trigger("submit.prevent");
                await flushPromises();

                const custom = wrapper.get('[data-qa="custom-warnings"]');
                expect(JSON.parse(custom.text())).toEqual({ 9: { count: ["unusual"] } });
                expect(custom.attributes("data-bulk")).toBe("true");
            },
        );
    });

    describe("Disabled state", () => {
        const submitButton = (wrapper) => wrapper.findAll("button").find((b) => b.attributes("type") === "submit");
        const cancelButton = (wrapper) => wrapper.findAll("button").find((b) => b.attributes("type") === "button");

        scopedIt("keeps both buttons disabled after a success redirect navigates away", async () => {
            const runAction = vi.fn(() => Promise.resolve("ok"));
            const redirectTo = vi.fn(async () => undefined);
            const { wrapper } = mountActionForm({ runAction, redirectTo });

            await wrapper.get("form").trigger("submit");
            await flushPromises();

            expect(redirectTo).toHaveBeenCalledWith("success");
            expect(submitButton(wrapper).attributes("disabled")).toBeDefined();
            expect(cancelButton(wrapper).attributes("disabled")).toBeDefined();

            await wrapper.get("form").trigger("submit");
            await flushPromises();
            expect(runAction).toHaveBeenCalledTimes(1);
        });

        scopedIt("passes the disabled flags to the confirm, cancel, and action-bar slots", async () => {
            const seen = { confirm: [], cancel: [], bar: [] };
            let settle;
            const runAction = vi.fn(() => new Promise((resolve) => (settle = resolve)));
            const { wrapper } = mountActionForm({
                runAction,
                redirectTo: vi.fn(async () => false),
                slots: {
                    "action-bar": (props) => {
                        seen.bar.push({ confirm: props.confirmDisabled, cancel: props.cancelDisabled });
                        return vue.h("div");
                    },
                },
            });
            const { wrapper: buttonsWrapper } = mountActionForm({
                runAction,
                slots: {
                    "confirm-button": ({ disabled }) => {
                        seen.confirm.push(disabled);
                        return vue.h("button", { type: "submit" }, "Confirm");
                    },
                    "cancel-button": ({ disabled }) => {
                        seen.cancel.push(disabled);
                        return vue.h("button", { type: "button" }, "Cancel");
                    },
                },
            });

            expect(seen.bar.at(-1)).toEqual({ confirm: false, cancel: false });
            expect(seen.confirm.at(-1)).toBe(false);
            expect(seen.cancel.at(-1)).toBe(false);

            await wrapper.get("form").trigger("submit");
            await buttonsWrapper.get("form").trigger("submit");
            await flushPromises();

            expect(seen.bar.at(-1)).toEqual({ confirm: true, cancel: true });
            expect(seen.confirm.at(-1)).toBe(true);
            expect(seen.cancel.at(-1)).toBe(true);
            settle("ok");
        });

        scopedIt("disables only the confirm slot while the form has errors", async () => {
            const seen = { confirm: [], cancel: [] };
            mountActionForm({
                formContext: { state: { anyError: true, errors: { name: { required: "This field is required." } } } },
                slots: {
                    "confirm-button": ({ disabled }) => {
                        seen.confirm.push(disabled);
                        return vue.h("button", { type: "submit" }, "Confirm");
                    },
                    "cancel-button": ({ disabled }) => {
                        seen.cancel.push(disabled);
                        return vue.h("button", { type: "button" }, "Cancel");
                    },
                },
            });

            expect(seen.confirm.at(-1)).toBe(true);
            expect(seen.cancel.at(-1)).toBe(false);
        });
    });

    describe("Cancel flow", () => {
        scopedIt("calls redirectTo on cancel", async () => {
            const redirectTo = vi.fn();
            const { wrapper } = mountActionForm({ redirectTo });
            const cancelBtn = wrapper
                .findAll('[data-qa="prime-button"]')
                .find((btn) => btn.text().includes("Cancel, go back"));
            await cancelBtn.trigger("click");
            expect(redirectTo).toHaveBeenCalledWith("cancel");
        });
    });

    describe("Lifecycle", () => {
        scopedIt("cancels inflight promise on deactivate", async () => {
            const cancel = vi.fn();
            const runAction = vi.fn(() => ({ then: vi.fn(), catch: vi.fn(), finally: vi.fn(), cancel }));
            const { wrapper } = mountActionForm({ runAction });
            await wrapper.find("form").trigger("submit.prevent");
            runDeactivatedHooks();
            expect(cancel).toHaveBeenCalled();
        });
    });
});
