import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { DETAIL_VIEW_CRUD_NAME, LIST_VIEW_CRUD_NAME } from "@vueda/utils/constants.js";
import { FetchError } from "@vueda/utils/errors.js";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h } from "vue";

// Set by a test before mounting to drive ActionFormStub's `form-confirm-dialog-warnings` slot
// scope, mirroring what the real ActionForm forwards from FormConfirmDialog's `warnings` slot.
// `actionFormBulk` mirrors the `bulk` flag the real chain sources from the
// `ConfirmationRequiredError` that reported `actionFormWarnings` -- the request path that produced
// the response, not the component's own selection count.
let actionFormWarnings = {};
let actionFormBulk = false;

const ActionFormStub = defineComponent({
    name: "ActionFormStub",
    props: [
        "fetchState",
        "runAction",
        "redirectTo",
        "actionSuccessSummary",
        "actionErrorSummary",
        "readyToDryRun",
        "dryRunTarget",
        "page",
        "cancelButton",
    ],
    setup(props, { slots }) {
        return () =>
            h(
                "div",
                {
                    "data-qa": "action-form-stub",
                    "data-success": props.actionSuccessSummary,
                    "data-error": props.actionErrorSummary,
                    "data-page": String(props.page),
                    "data-cancel-button": String(props.cancelButton),
                },
                [
                    slots["action-form-inner"]
                        ? slots["action-form-inner"]({ combinedLoading: props.fetchState?.loading ?? false })
                        : null,
                    h(
                        "div",
                        { "data-qa": "action-form-stub-confirm-slot" },
                        slots["confirm-button"]
                            ? slots["confirm-button"]({
                                  label: "Yes, continue",
                                  loading: props.fetchState?.loading ?? false,
                                  verb: "confirm",
                                  type: "submit",
                                  form: "action-form-id",
                                  disabled: false,
                              })
                            : null,
                    ),
                    h(
                        "div",
                        { "data-qa": "action-form-stub-confirm-dialog-slot" },
                        slots["form-confirm-dialog-warnings"]
                            ? slots["form-confirm-dialog-warnings"]({
                                  warnings: actionFormWarnings,
                                  bulk: actionFormBulk,
                              })
                            : null,
                    ),
                    slots.default ? slots.default() : null,
                ],
            );
    },
});

const ButtonStub = defineComponent({
    name: "ButtonStub",
    props: ["type", "disabled", "tone", "emphasis"],
    setup(props, { slots, attrs }) {
        return () =>
            h(
                "button",
                {
                    type: props.type,
                    disabled: props.disabled || undefined,
                    "data-qa": "button-stub",
                    "data-tone": props.tone,
                    "data-emphasis": props.emphasis,
                    ...attrs,
                },
                slots.default ? slots.default() : null,
            );
    },
});

const LoadingSpinnerInlineStub = defineComponent({
    name: "LoadingSpinnerInlineStub",
    setup() {
        return () => h("span", { "data-qa": "spinner-inline" });
    },
});

const FormFieldStub = defineComponent({
    name: "FormFieldStub",
    props: ["fieldValue", "label", "name", "readOnly"],
    setup(_, { slots }) {
        return () => h("div", { "data-qa": "form-field" }, slots.default ? slots.default() : null);
    },
});

const WidgetReadOnlyStub = defineComponent({
    name: "WidgetReadOnlyStub",
    props: ["app", "model", "foreignKeyObj", "invalid", "hidden", "loading", "warning"],
    setup(_, { slots }) {
        return () => h("div", { "data-qa": "widget-read-only" }, slots.default ? slots.default() : null);
    },
});

// Renders one entry per field in `messages`, exposing the `entry` slot with `{ field, messages }`
// so a test can drive ModelActionForm's `warning-entry` forwarding without the real component's
// header/list/inline layout logic getting in the way.
const FieldWarningsListStub = defineComponent({
    name: "FieldWarningsListStub",
    props: ["messages", "fieldDetails"],
    setup(props, { slots }) {
        return () =>
            h(
                "div",
                { "data-qa": "field-warnings-list-stub" },
                Object.entries(props.messages ?? {}).map(([field, rawMessages]) => {
                    const messages = Array.isArray(rawMessages) ? rawMessages : [rawMessages];
                    return h(
                        "div",
                        { "data-qa": "field-warnings-list-entry", "data-field": field, key: field },
                        slots.entry ? slots.entry({ field, messages }) : messages.join("; "),
                    );
                }),
            );
    },
});

const { makeUseThemeMock } = await vi.hoisted(() => import("@tests/unit/themeStub.js"));
const mockedUseTheme = makeUseThemeMock({ slotResolver: () => "theme" });
vi.mock("@vueda/use/useTheme.js", () => ({ useTheme: mockedUseTheme, THEME_OVERRIDE_PROPS: {} }));

const modelConfig = {
    loading: false,
    info: { verboseName: "Person", verboseNamePlural: "People" },
    config: { actionRedirects: { default: "detail" } },
};
const mockedUseModelConfig = vi.fn(() => modelConfig);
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

let routeQuery = {};
const routerPush = vi.fn();
vi.mock("vue-router", () => ({
    useRouter: () => ({ push: routerPush }),
    useRoute: () => ({ query: routeQuery }),
}));

/**
 * A stand-in for a reactive-helpers instance, with the action verbs spied.
 *
 * @returns {object} The instance stub.
 */
function createInstanceStub() {
    const state = { loading: false, errored: false, error: null };
    return {
        state,
        clearError: vi.fn(),
        bulkDelete: vi.fn(() => Promise.resolve(true)),
        delete: vi.fn(() => Promise.resolve(true)),
        executeAction: vi.fn(() => Promise.resolve({ ok: true })),
    };
}

// `useModelAction` builds its own transport instances; stub the factories so this spec observes which
// verb the component's action reaches, not the HTTP the handlers would send.
const instanceStubs = { fallbackList: null, instanceObject: null };
vi.mock("@arrai-innovations/reactive-helpers", async () => {
    const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
    return {
        ...actual,
        useListInstance: () => instanceStubs.fallbackList,
        useObjectInstance: () => instanceStubs.instanceObject,
    };
});

vi.mock("@vueda/views/ActionForm.vue", () => ({ default: ActionFormStub }));
vi.mock("@vueda/display/loading/LoadingSpinnerInline.vue", () => ({ default: LoadingSpinnerInlineStub }));
vi.mock("@vueda/controls/button/Button.vue", () => ({ default: ButtonStub }));
vi.mock("@vueda/form/form-model/FormField.vue", () => ({ default: FormFieldStub }));
vi.mock("@vueda/widgets/WidgetReadOnly.vue", () => ({ default: WidgetReadOnlyStub }));
vi.mock("@vueda/form/confirm/FieldWarningsList.vue", () => ({ default: FieldWarningsListStub }));

let ModelActionForm, vue;

function createFetchState(overrides = {}) {
    const objectsInOrder = overrides.objectsInOrder ?? [{ id: 1 }, { id: 2 }];
    const objectsMap = overrides.objectsMap ?? new Map(objectsInOrder.map((obj) => [String(obj.id ?? obj), obj]));
    return {
        errored: false,
        error: null,
        loading: false,
        objectsInOrder,
        objectsMap,
        ...overrides,
    };
}

function mountModelActionForm(options = {}) {
    const state = vue.reactive({ submittingValues: { foo: "bar" }, errors: {} });
    const formContext = {
        state,
        updateError: vi.fn((name, code, message) => {
            state.errors[name] = { ...state.errors[name], [code]: message };
        }),
        deleteError: vi.fn((name) => {
            delete state.errors[name];
        }),
    };
    const wrapper = mount(ModelActionForm, {
        props: {
            app: "app",
            model: "person",
            action: "activate",
            fetchState: createFetchState(options.fetchState),
            actionVerboseName: options.actionVerboseName,
            actionSuccessSummary: options.actionSuccessSummary,
            actionErrorSummary: options.actionErrorSummary,
            transformSubmitDataFn: options.transformSubmitDataFn,
            requestMethod: options.requestMethod,
            enableDryRun: options.enableDryRun,
            confirmText: options.confirmText,
            instanceList: options.instanceList,
            tone: options.tone,
            ...options.props,
        },
        slots: options.slots,
        global: {
            provide: { [FormContextSymbol]: formContext },
        },
    });
    return { wrapper, formContext };
}

describe("lib/views/ModelActionForm.vue", () => {
    beforeEach(async () => {
        vue = await import("vue");
        ModelActionForm = (await import("@vueda/views/ModelActionForm.vue")).default;
        mockedUseModelConfig.mockClear();
        mockedUseTheme.mockClear();
        Object.values(toastMock).forEach((fn) => fn.mockClear());
        routerPush.mockClear();
        instanceStubs.fallbackList = createInstanceStub();
        instanceStubs.instanceObject = createInstanceStub();
        routeQuery = {};
        modelConfig.info = {
            verboseName: "Person",
            verboseNamePlural: "People",
            actions: [
                {
                    name: "activate",
                    detail: true,
                    bulk: true,
                    methodNames: ["post", "put", "patch"],
                    urlPath: "activate",
                },
                { name: "archive", detail: true, bulk: true, methodNames: ["put"], urlPath: "archive" },
            ],
        };
        modelConfig.config = { actionRedirects: { default: "detail" } };
        actionFormWarnings = {};
        actionFormBulk = false;
    });

    describe("Rendering", () => {
        scopedIt("gives the default confirm button the primary tone", () => {
            const { wrapper } = mountModelActionForm();
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            expect(button.attributes("data-tone")).toBe("primary");
        });

        scopedIt("gives the default confirm button the destructive tone for a danger form", () => {
            const { wrapper } = mountModelActionForm({ tone: "danger" });
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            expect(button.attributes("data-tone")).toBe("destructive");
        });

        scopedIt("renders selected objects and confirm message", () => {
            const { wrapper } = mountModelActionForm();
            const items = wrapper.findAll('[data-qa="action-form-list-item"]');
            expect(items).toHaveLength(2);
            const message = wrapper.get('[data-qa="action-form-message"]').text();
            expect(message).toBe("Activate?");
            expect(mockedUseTheme).toHaveBeenCalledWith("ModelActionForm", expect.any(Object), expect.any(Object));
        });

        scopedIt("tags the selected-objects container with neutral tone and renders pk chips", () => {
            const { wrapper } = mountModelActionForm();
            const container = wrapper.get('[data-qa="action-form-selected-objects"]');
            expect(container.attributes("data-tone")).toBe("neutral");
            const pkChips = wrapper.findAll('[data-qa="action-form-list-item-pk"]');
            expect(pkChips).toHaveLength(2);
            expect(pkChips[0].text()).toBe("1");
            expect(pkChips[1].text()).toBe("2");
        });

        scopedIt("shows a record's primary key only when the record has no formatted name", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: 1, formatted_name: "Ada" }, { id: 2 }] },
            });
            const items = wrapper.findAll('[data-qa="action-form-list-item"]');
            expect(items[0].find('[data-qa="action-form-list-item-pk"]').exists()).toBe(false);
            expect(items[1].get('[data-qa="action-form-list-item-pk"]').text()).toBe("2");
        });

        scopedIt("shows loading placeholder when fetchState.loading", () => {
            const { wrapper } = mountModelActionForm({ fetchState: { loading: true, objectsInOrder: [{ id: 1 }] } });
            expect(wrapper.findAll('[data-qa="action-form-list-item"]').length).toBe(0);
            expect(wrapper.text()).toContain("Loading objects...");
        });

        scopedIt("custom slots override defaults", () => {
            const { wrapper } = mountModelActionForm({
                slots: {
                    "selected-objects": '<div data-qa="custom-selected">x</div>',
                    "confirm-message": '<p data-qa="custom-message">hello</p>',
                    "link-item": '<span data-qa="custom-link">L</span>',
                },
            });
            expect(wrapper.find('[data-qa="custom-selected"]').exists()).toBe(true);
            expect(wrapper.find('[data-qa="action-form-list-item"]').exists()).toBe(false);
            expect(wrapper.find('[data-qa="custom-message"]').exists()).toBe(true);
        });
    });

    describe("Computed summaries", () => {
        scopedIt("provides default summaries to ActionForm", () => {
            const { wrapper } = mountModelActionForm();
            const stub = wrapper.getComponent(ActionFormStub);
            expect(stub.props("actionSuccessSummary")).toBe("Activate succeeded");
            expect(stub.props("actionErrorSummary")).toBe("Activate failed");
        });

        scopedIt("uses prop summaries when provided", () => {
            const { wrapper } = mountModelActionForm({
                actionSuccessSummary: "Great job",
                actionErrorSummary: "Uh oh",
            });
            const stub = wrapper.getComponent(ActionFormStub);
            expect(stub.props("actionSuccessSummary")).toBe("Great job");
            expect(stub.props("actionErrorSummary")).toBe("Uh oh");
        });

        scopedIt("starts the default copy with a verb-phrase actionVerboseName", () => {
            const { wrapper } = mountModelActionForm({ actionVerboseName: "send reminder email" });
            const stub = wrapper.getComponent(ActionFormStub);
            expect(wrapper.get('[data-qa="action-form-message"]').text()).toBe("Send reminder email?");
            expect(stub.props("actionSuccessSummary")).toBe("Send reminder email succeeded");
            expect(stub.props("actionErrorSummary")).toBe("Send reminder email failed");
        });

        scopedIt("uses the confirmMessage prop in place of the default prompt", () => {
            const { wrapper } = mountModelActionForm({ props: { confirmMessage: "Email the buyer again?" } });
            expect(wrapper.get('[data-qa="action-form-message"]').text()).toBe("Email the buyer again?");
        });
    });

    describe("Dry run readiness", () => {
        scopedIt("enables dry run when required props and primary keys are ready", () => {
            const { wrapper } = mountModelActionForm();
            const stub = wrapper.getComponent(ActionFormStub);
            expect(stub.props("readyToDryRun")).toBe(true);
        });

        scopedIt("disables dry run when enableDryRun is false", () => {
            const { wrapper } = mountModelActionForm({ enableDryRun: false });
            const stub = wrapper.getComponent(ActionFormStub);
            expect(stub.props("readyToDryRun")).toBe(false);
        });

        scopedIt("forwards a dryRunTarget identity built from the selected pks", () => {
            const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 1 }, { id: 2 }] } });
            expect(wrapper.getComponent(ActionFormStub).props("dryRunTarget")).toBe(
                JSON.stringify(["app", "person", "activate", ["1", "2"]]),
            );
        });
    });

    describe("Action routing", () => {
        scopedIt("runs a bulk action through the supplied list", async () => {
            const instanceList = createInstanceStub();
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: 1 }, { id: 2 }] },
                requestMethod: "PATCH",
                instanceList,
            });
            const runAction = wrapper.getComponent(ActionFormStub).props("runAction");

            const result = await runAction({});

            expect(instanceList.executeAction).toHaveBeenCalledWith(
                expect.objectContaining({ action: "activate", pks: [1, 2], requestMethod: "PATCH" }),
            );
            expect(result).toEqual({ ok: true });
        });

        scopedIt("falls back to a transport-only list when the caller supplies none", async () => {
            const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 1 }, { id: 2 }] } });
            const runAction = wrapper.getComponent(ActionFormStub).props("runAction");

            await runAction({});

            expect(instanceStubs.fallbackList.executeAction).toHaveBeenCalled();
        });

        scopedIt("runs a single-object action through the object instance", async () => {
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: 5 }] },
                requestMethod: "POST",
            });
            const runAction = wrapper.getComponent(ActionFormStub).props("runAction");

            await runAction({});

            expect(instanceStubs.instanceObject.executeAction).toHaveBeenCalledWith(
                expect.objectContaining({ action: "activate", requestMethod: "POST" }),
            );
        });

        scopedIt("passes transformed submit data through as the request body", async () => {
            const transformSubmitDataFn = vi.fn(() => ({ custom: true }));
            const instanceList = createInstanceStub();
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: 9 }, { id: 10 }] },
                transformSubmitDataFn,
                instanceList,
            });
            const runAction = wrapper.getComponent(ActionFormStub).props("runAction");

            await runAction({});

            expect(instanceList.executeAction).toHaveBeenCalledWith(
                expect.objectContaining({ formData: { custom: true } }),
            );
            expect(transformSubmitDataFn).toHaveBeenCalled();
        });

        scopedIt("rethrows an error the instance stored", async () => {
            const failure = new FetchError("nope", new Response(null, { status: 500 }), {});
            instanceStubs.instanceObject.executeAction.mockImplementation(() => {
                instanceStubs.instanceObject.state.errored = true;
                instanceStubs.instanceObject.state.error = failure;
                return Promise.resolve(null);
            });
            const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 9 }] } });
            const runAction = wrapper.getComponent(ActionFormStub).props("runAction");

            await expect(runAction({})).rejects.toBe(failure);
            expect(instanceStubs.instanceObject.clearError).toHaveBeenCalled();
        });

        scopedIt("forwards the dry-run flag and an acknowledged warnings digest", async () => {
            const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 11 }] } });

            await wrapper.vm.defaultRunAction({ dryRun: true, formValues: {} });
            expect(instanceStubs.instanceObject.executeAction).toHaveBeenLastCalledWith(
                expect.objectContaining({ dryRun: true, acknowledgeWarnings: undefined }),
            );

            await wrapper.vm.defaultRunAction({ formValues: {}, acknowledgeWarnings: "d1" });
            expect(instanceStubs.instanceObject.executeAction).toHaveBeenLastCalledWith(
                expect.objectContaining({ dryRun: false, acknowledgeWarnings: "d1" }),
            );
        });
    });

    describe("redirectTo", () => {
        scopedIt("uses returnPath when provided", async () => {
            routeQuery = { returnPath: "/back" };
            const { wrapper } = mountModelActionForm();
            const redirectTo = wrapper.getComponent(ActionFormStub).props("redirectTo");
            await redirectTo("success");
            expect(routerPush).toHaveBeenCalledWith("/back");
        });

        scopedIt("redirects to detail when configured", async () => {
            routeQuery = {};
            const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 3 }] } });
            const redirectTo = wrapper.getComponent(ActionFormStub).props("redirectTo");
            await redirectTo("success");
            expect(routerPush).toHaveBeenCalledWith({
                name: DETAIL_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "detail", pk: 3 },
            });
        });

        scopedIt("redirects to list for bulk actions", async () => {
            modelConfig.config.actionRedirects = {};
            const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 1 }, { id: 2 }] } });
            const redirectTo = wrapper.getComponent(ActionFormStub).props("redirectTo");
            await redirectTo("success");
            expect(routerPush).toHaveBeenCalledWith({
                name: LIST_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "list" },
            });
        });
    });

    describe("Page mode", () => {
        scopedIt("labels the default confirm button with the action name and ties it to the form", () => {
            const { wrapper } = mountModelActionForm();
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            expect(button.text()).toBe("Activate");
            expect(button.attributes("form")).toBe("action-form-id");
        });

        scopedIt("keeps ActionForm in card mode with its cancel button by default", () => {
            const { wrapper } = mountModelActionForm();
            const stub = wrapper.get('[data-qa="action-form-stub"]');
            expect(stub.attributes("data-page")).toBe("false");
            expect(stub.attributes("data-cancel-button")).toBe("true");
        });

        scopedIt("with page, puts ActionForm in page mode without a cancel button", () => {
            const { wrapper } = mountModelActionForm({ props: { page: true } });
            const stub = wrapper.get('[data-qa="action-form-stub"]');
            expect(stub.attributes("data-page")).toBe("true");
            expect(stub.attributes("data-cancel-button")).toBe("false");
        });

        scopedIt("passes page to the theme context", () => {
            mountModelActionForm({ props: { page: true } });
            const [, , context] = mockedUseTheme.mock.calls.at(-1);
            expect(context.page).toBe(true);
        });
    });

    describe("View-only actions", () => {
        beforeEach(() => {
            modelConfig.info.actions = [
                { name: "activate", detail: true, bulk: true, methodNames: ["get"], urlPath: "activate" },
            ];
        });

        scopedIt("tells the user they only have view permission instead of asking to confirm", () => {
            const { wrapper } = mountModelActionForm();
            expect(wrapper.get('[data-qa="action-form-view-only-message"]').text()).toBe(
                "Only viewing is permitted. You cannot activate these records.",
            );
            expect(wrapper.text()).not.toContain("Are you sure");
        });

        scopedIt("renders the view-only-message slot with the default text", () => {
            const { wrapper } = mountModelActionForm({
                slots: {
                    "view-only-message": `<template #view-only-message="{ message }">
                        <strong data-qa="custom-view-only">Custom: {{ message }}</strong>
                    </template>`,
                },
            });
            expect(wrapper.get('[data-qa="custom-view-only"]').text()).toBe(
                "Custom: Only viewing is permitted. You cannot activate these records.",
            );
            expect(wrapper.find('[data-qa="action-form-view-only-message"]').exists()).toBe(false);
        });

        scopedIt("disables the confirm button and the dry run", () => {
            const { wrapper } = mountModelActionForm();
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            expect(button.attributes("disabled")).toBeDefined();
            expect(wrapper.findComponent(ActionFormStub).props("readyToDryRun")).toBe(false);
        });

        scopedIt("passes requestMethod to the confirm-button slot so a host can hide the button", async () => {
            const { wrapper } = mountModelActionForm({
                slots: {
                    "confirm-button": `<template #confirm-button="{ requestMethod, label }">
                        <button v-if="requestMethod" data-qa="custom-confirm">{{ label }}</button>
                    </template>`,
                },
            });
            expect(wrapper.find('[data-qa="custom-confirm"]').exists()).toBe(false);

            modelConfig.info.actions = [
                { name: "activate", detail: true, bulk: true, methodNames: ["patch"], urlPath: "activate" },
            ];
            const { wrapper: permitted } = mountModelActionForm({
                slots: {
                    "confirm-button": `<template #confirm-button="{ requestMethod, label }">
                        <button v-if="requestMethod" data-qa="custom-confirm">{{ label }}</button>
                    </template>`,
                },
            });
            expect(permitted.find('[data-qa="custom-confirm"]').exists()).toBe(true);
        });

        scopedIt("runs a host runAction for an action that model info does not list", async () => {
            const runAction = vi.fn(() => Promise.resolve({ ok: true }));
            const { wrapper } = mountModelActionForm({ props: { action: "approve", runAction } });
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            const actionForm = wrapper.findComponent(ActionFormStub);

            expect(button.attributes("disabled")).toBeUndefined();
            expect(actionForm.props("readyToDryRun")).toBe(true);
            expect(wrapper.find('[data-qa="action-form-view-only-message"]').exists()).toBe(false);
            await actionForm.props("runAction")({ dryRun: true });
            // The host also receives the loaded rows' primary keys.
            expect(runAction).toHaveBeenCalledWith({ dryRun: true, pks: [1, 2] });
            expect(instanceStubs.instanceObject.executeAction).not.toHaveBeenCalled();
            expect(instanceStubs.fallbackList.executeAction).not.toHaveBeenCalled();
        });

        scopedIt("blocks a requestMethod prop that methodNames does not list", async () => {
            const { wrapper } = mountModelActionForm({ requestMethod: "PATCH" });
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            const actionForm = wrapper.findComponent(ActionFormStub);

            expect(button.attributes("disabled")).toBeDefined();
            expect(actionForm.props("readyToDryRun")).toBe(false);
            expect(wrapper.find('[data-qa="action-form-view-only-message"]').exists()).toBe(true);
            await expect(actionForm.props("runAction")({})).rejects.toThrow();
            expect(instanceStubs.fallbackList.executeAction).not.toHaveBeenCalled();
        });
    });

    describe("Typed-confirm gating", () => {
        scopedIt("omits the TypedConfirmField when confirmText is not set", () => {
            const { wrapper } = mountModelActionForm();
            expect(wrapper.find('[data-slot="typed-confirm-field"]').exists()).toBe(false);
        });

        scopedIt("renders the TypedConfirmField when confirmText is set", () => {
            const { wrapper } = mountModelActionForm({ confirmText: "delete 2 people" });
            const field = wrapper.get('[data-slot="typed-confirm-field"]');
            expect(field.attributes("data-match")).toBe("false");
            expect(wrapper.get('[data-qa="typed-confirm-field-chip"]').text()).toBe("delete 2 people");
        });

        scopedIt("keeps the default confirm button disabled until the typed value matches", async () => {
            const { wrapper } = mountModelActionForm({ confirmText: "delete 2 people" });
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            expect(button.attributes("disabled")).toBeDefined();

            const input = wrapper.get('[data-qa="typed-confirm-field-input"]');
            await input.setValue("delete");
            expect(button.attributes("disabled")).toBeDefined();

            await input.setValue("delete 2 people");
            expect(button.attributes("disabled")).toBeUndefined();
            expect(wrapper.get('[data-slot="typed-confirm-field"]').attributes("data-match")).toBe("true");
        });

        scopedIt("requires fresh typed confirmation after the action target changes", async () => {
            const { wrapper } = mountModelActionForm({ confirmText: "yes" });
            const input = wrapper.get('[data-qa="typed-confirm-field-input"]');
            await input.setValue("yes");
            expect(wrapper.vm.typedConfirmMatch).toBe(true);
            await wrapper.setProps({ action: "archive" });
            expect(input.element.value).toBe("");
            expect(wrapper.vm.typedConfirmMatch).toBe(false);
        });

        scopedIt("re-disables when the typed value drifts back out of match", async () => {
            const { wrapper } = mountModelActionForm({ confirmText: "delete 2 people" });
            const input = wrapper.get('[data-qa="typed-confirm-field-input"]');
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');

            await input.setValue("delete 2 people");
            expect(button.attributes("disabled")).toBeUndefined();

            await input.setValue("delete 2 peopl");
            expect(button.attributes("disabled")).toBeDefined();
        });

        scopedIt("forwards a parent confirm-button slot with augmented disabled", async () => {
            const { wrapper } = mountModelActionForm({
                confirmText: "yes",
                slots: {
                    "confirm-button": `<template #confirm-button="{ disabled, label }">
                        <button data-qa="custom-confirm" :disabled="disabled || undefined">{{ label }}</button>
                    </template>`,
                },
            });
            const custom = wrapper.get('[data-qa="custom-confirm"]');
            expect(custom.text()).toBe("Activate");
            expect(custom.attributes("disabled")).toBeDefined();

            await wrapper.get('[data-qa="typed-confirm-field-input"]').setValue("yes");
            expect(custom.attributes("disabled")).toBeUndefined();
        });
    });

    describe("Skipped objects", () => {
        const threeObjects = { objectsInOrder: [{ id: 1 }, { id: 2 }, { id: 3 }] };

        scopedIt("counts and labels the whole selection when nothing is skipped", () => {
            const { wrapper } = mountModelActionForm({ fetchState: threeObjects });

            expect(wrapper.get('[data-qa="action-form-selected-count"]').text()).toBe("3 of 3 selected");
            expect(wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]').text()).toBe(
                "Activate",
            );
            expect(wrapper.find('[data-qa="action-form-skipped-message"]').exists()).toBe(false);
        });

        scopedIt("counts only the objects that the action runs on, in the heading and the button label", () => {
            const { wrapper } = mountModelActionForm({ fetchState: threeObjects, props: { skippedPks: ["2"] } });

            expect(wrapper.get('[data-qa="action-form-selected-count"]').text()).toBe("2 of 3 selected");
            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            expect(button.text()).toBe("Activate (2 of 3)");
            expect(button.attributes("disabled")).toBeUndefined();
        });

        scopedIt("explains the skip with the button's own label", () => {
            const { wrapper } = mountModelActionForm({ fetchState: threeObjects, props: { skippedPks: ["2"] } });

            expect(wrapper.get('[data-qa="action-form-skipped-message"]').text()).toBe(
                '1 of the selected People will be skipped. Go back to change your selection, or click "Activate (2 of 3)" ' +
                    "to continue without it.",
            );
        });

        scopedIt("ignores a skipped key that is not selected", () => {
            const { wrapper } = mountModelActionForm({ fetchState: threeObjects, props: { skippedPks: ["9"] } });

            expect(wrapper.get('[data-qa="action-form-selected-count"]').text()).toBe("3 of 3 selected");
            expect(wrapper.find('[data-qa="action-form-skipped-message"]').exists()).toBe(false);
        });

        scopedIt("disables the confirm button when every selected object is skipped", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: threeObjects,
                props: { skippedPks: ["1", "2", "3"] },
            });

            const button = wrapper.get('[data-qa="action-form-stub-confirm-slot"] [data-qa="button-stub"]');
            expect(button.text()).toBe("Activate (0 of 3)");
            expect(button.attributes("disabled")).toBeDefined();
            expect(wrapper.get('[data-qa="action-form-skipped-message"]').text()).toBe(
                "All of the selected People are skipped, so there is nothing to activate. Go back to change your " +
                    "selection.",
            );
            expect(wrapper.get('[data-qa="action-form-message"]').text()).not.toContain("Are you sure");
        });

        scopedIt("does not offer Go Back for one skipped record, which may have no selection", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: 1 }] },
                props: { skippedPks: ["1"] },
            });

            expect(wrapper.get('[data-qa="action-form-skipped-message"]').text()).toBe(
                "The selected Person is skipped, so there is nothing to activate.",
            );
        });

        scopedIt("offers Go Back for one skipped record that came from a list selection", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: 1 }] },
                props: { pk: ["1"], skippedPks: ["1"] },
            });

            expect(wrapper.get('[data-qa="action-form-skipped-message"]').text()).toBe(
                "The selected Person is skipped, so there is nothing to activate. Go back to change your selection.",
            );
        });

        scopedIt("keeps a project's confirm-message content when every record is skipped", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: threeObjects,
                props: { skippedPks: ["1", "2", "3"] },
                slots: { "confirm-message": '<p data-qa="custom-message">Read the policy first.</p>' },
            });

            expect(wrapper.get('[data-qa="custom-message"]').text()).toBe("Read the policy first.");
        });

        scopedIt("gives a confirm-button slot the counts", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: threeObjects,
                props: { skippedPks: ["2", "3"] },
                slots: {
                    "confirm-button": `<template #confirm-button="{ runCount, selectedCount, skippedCount }">
                        <button data-qa="custom-confirm">{{ runCount }}/{{ selectedCount }}/{{ skippedCount }}</button>
                    </template>`,
                },
            });

            expect(wrapper.get('[data-qa="custom-confirm"]').text()).toBe("1/3/2");
        });

        scopedIt("lets a skipped-message slot replace the default text", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: threeObjects,
                props: { skippedPks: ["2"] },
                slots: {
                    "skipped-message": `<template #skipped-message="{ label, skippedCount }">
                        <p data-qa="custom-skipped">{{ skippedCount }} left out by {{ label }}</p>
                    </template>`,
                },
            });

            expect(wrapper.get('[data-qa="custom-skipped"]').text()).toBe("1 left out by Activate (2 of 3)");
            expect(wrapper.find('[data-qa="action-form-skipped-message"]').exists()).toBe(false);
        });

        scopedIt("shows a notice under its object in the info severity", () => {
            const { wrapper } = mountModelActionForm({
                fetchState: threeObjects,
                props: { skippedPks: ["2"], pkNotices: { 2: "Already in the Active state." } },
            });

            const items = wrapper.findAll('[data-qa="action-form-list-item"]');
            expect(items[0].find('[data-qa="action-form-list-item-notice"]').exists()).toBe(false);
            const notice = items[1].get('[data-qa="action-form-list-item-notice"]');
            expect(notice.text()).toBe("Already in the Active state.");
            expect(notice.attributes("data-severity")).toBe("info");
        });

        scopedIt("shows no notice for an object whose key names an Object.prototype member", () => {
            // Without pkNotices, the default map must not find "constructor" or "toString" on its prototype.
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: "constructor" }, { id: "toString" }] },
            });

            expect(wrapper.findAll('[data-qa="action-form-list-item"]')).toHaveLength(2);
            expect(wrapper.find('[data-qa="action-form-list-item-notice"]').exists()).toBe(false);
        });
    });

    describe("Warning confirmation dialog", () => {
        scopedIt(
            "renders one group per warned object for bulk warnings, each with a WidgetReadOnly label and its own FieldWarningsList",
            () => {
                actionFormWarnings = {
                    1: { count: ["Order 1001 ships express."] },
                    2: { count: ["Order 1002 ships express."] },
                };
                actionFormBulk = true;
                const { wrapper } = mountModelActionForm();

                const groups = wrapper.findAll('[data-qa="model-action-form-confirm-warning-group"]');
                expect(groups).toHaveLength(2);

                const widgetReadOnly1 = groups[0].getComponent(WidgetReadOnlyStub);
                expect(widgetReadOnly1.props("app")).toBe("app");
                expect(widgetReadOnly1.props("model")).toBe("person");
                expect(widgetReadOnly1.props("foreignKeyObj")).toEqual({ id: 1 });
                expect(groups[0].get('[data-qa="field-warnings-list-stub"]').text()).toContain(
                    "Order 1001 ships express.",
                );

                const widgetReadOnly2 = groups[1].getComponent(WidgetReadOnlyStub);
                expect(widgetReadOnly2.props("app")).toBe("app");
                expect(widgetReadOnly2.props("model")).toBe("person");
                expect(widgetReadOnly2.props("foreignKeyObj")).toEqual({ id: 2 });
                expect(groups[1].get('[data-qa="field-warnings-list-stub"]').text()).toContain(
                    "Order 1002 ships express.",
                );
            },
        );

        scopedIt("passes the model's fieldDetails through, so warned fields carry their labels", () => {
            modelConfig.config.fieldDetails = { count: { label: "Units counted" } };
            actionFormWarnings = { count: ["A negative count is unusual."] };
            const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 9 }] } });

            expect(wrapper.getComponent(FieldWarningsListStub).props("fieldDetails")).toEqual({
                count: { label: "Units counted" },
            });
        });

        scopedIt(
            "renders a single unkeyed group with no WidgetReadOnly label for a single-object action's flat warnings",
            () => {
                actionFormWarnings = { count: ["A negative count is unusual."] };
                const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 9 }] } });

                const groups = wrapper.findAll('[data-qa="model-action-form-confirm-warning-group"]');
                expect(groups).toHaveLength(1);
                expect(groups[0].find('[data-qa="widget-read-only"]').exists()).toBe(false);
                expect(groups[0].get('[data-qa="field-warnings-list-stub"]').text()).toContain(
                    "A negative count is unusual.",
                );
            },
        );

        scopedIt(
            "renders per-object groups for a one-object custom bulk-runner response, even though only one object is selected",
            () => {
                // Mirrors a custom `run-action` (e.g. a workflow-transition runner) that always issues
                // a bulk request: the response's ConfirmationRequiredError reports bulk:true
                // regardless of how many objects are targeted, and the renderer must follow that
                // signal rather than the component's own one-object selection count.
                actionFormWarnings = { 9: { count: ["A negative count is unusual."] } };
                actionFormBulk = true;
                const { wrapper } = mountModelActionForm({ fetchState: { objectsInOrder: [{ id: 9 }] } });

                const groups = wrapper.findAll('[data-qa="model-action-form-confirm-warning-group"]');
                expect(groups).toHaveLength(1);
                const widgetReadOnly = groups[0].getComponent(WidgetReadOnlyStub);
                expect(widgetReadOnly.props("foreignKeyObj")).toEqual({ id: 9 });
                expect(groups[0].get('[data-qa="field-warnings-list-stub"]').text()).toContain(
                    "A negative count is unusual.",
                );
            },
        );

        scopedIt(
            "renders a single unkeyed group for a multi-object selection when the response reports the aggregate shape",
            () => {
                actionFormWarnings = { count: ["A negative count is unusual."] };
                actionFormBulk = false;
                const { wrapper } = mountModelActionForm({
                    fetchState: { objectsInOrder: [{ id: 1 }, { id: 2 }] },
                });

                const groups = wrapper.findAll('[data-qa="model-action-form-confirm-warning-group"]');
                expect(groups).toHaveLength(1);
                expect(groups[0].find('[data-qa="widget-read-only"]').exists()).toBe(false);
                expect(groups[0].get('[data-qa="field-warnings-list-stub"]').text()).toContain(
                    "A negative count is unusual.",
                );
            },
        );

        scopedIt(
            "renders a bulk response's field-keyed message lists as one unkeyed group, as a confirm=True gate sends",
            () => {
                actionFormWarnings = { non_field_errors: ["Reissuing voids the original invoices."] };
                actionFormBulk = true;
                const { wrapper } = mountModelActionForm({
                    fetchState: { objectsInOrder: [{ id: 1 }, { id: 2 }] },
                });

                const groups = wrapper.findAll('[data-qa="model-action-form-confirm-warning-group"]');
                expect(groups).toHaveLength(1);
                expect(groups[0].find('[data-qa="widget-read-only"]').exists()).toBe(false);
                expect(groups[0].get('[data-qa="field-warnings-list-stub"]').text()).toContain(
                    "Reissuing voids the original invoices.",
                );
            },
        );

        scopedIt("puts a bulk response's field-keyed messages before its per-object groups", () => {
            actionFormWarnings = {
                non_field_errors: ["Some orders ship express."],
                1: { count: ["Order 1001 ships express."] },
            };
            actionFormBulk = true;
            const { wrapper } = mountModelActionForm();

            const groups = wrapper.findAll('[data-qa="model-action-form-confirm-warning-group"]');
            expect(groups).toHaveLength(2);
            expect(groups[0].find('[data-qa="widget-read-only"]').exists()).toBe(false);
            expect(groups[0].get('[data-qa="field-warnings-list-stub"]').text()).toContain("Some orders ship express.");
            expect(groups[1].getComponent(WidgetReadOnlyStub).props("foreignKeyObj")).toEqual({ id: 1 });
        });

        scopedIt("forwards the warning-entry slot to every group's FieldWarningsList, adding pk to the scope", () => {
            actionFormWarnings = {
                1: { count: ["Order 1001 ships express."] },
                2: { count: ["Order 1002 ships express."] },
            };
            actionFormBulk = true;
            const { wrapper } = mountModelActionForm({
                slots: {
                    "warning-entry": `<template #warning-entry="{ field, messages, pk }">
                        <div data-qa="custom-warning-entry" :data-pk="pk" :data-field="field">{{ messages.join(", ") }}</div>
                    </template>`,
                },
            });

            const entries = wrapper.findAll('[data-qa="custom-warning-entry"]');
            expect(entries).toHaveLength(2);
            expect(entries[0].attributes("data-pk")).toBe("1");
            expect(entries[0].attributes("data-field")).toBe("count");
            expect(entries[0].text()).toBe("Order 1001 ships express.");
            expect(entries[1].attributes("data-pk")).toBe("2");
        });

        scopedIt("forwards warnings, bulk, and normalized-warnings to a form-confirm-dialog-warnings override", () => {
            actionFormWarnings = { 9: { count: ["A negative count is unusual."] } };
            actionFormBulk = true;
            const { wrapper } = mountModelActionForm({
                fetchState: { objectsInOrder: [{ id: 9 }] },
                slots: {
                    "form-confirm-dialog-warnings": `<template #form-confirm-dialog-warnings="{ warnings, bulk, normalizedWarnings }">
                            <div
                                data-qa="custom-dialog-warnings"
                                :data-bulk="bulk"
                                :data-warnings="JSON.stringify(warnings)"
                                :data-normalized-count="normalizedWarnings.length"
                                :data-normalized-pk="normalizedWarnings[0].pk"
                            />
                        </template>`,
                },
            });

            const custom = wrapper.get('[data-qa="custom-dialog-warnings"]');
            expect(custom.attributes("data-bulk")).toBe("true");
            expect(JSON.parse(custom.attributes("data-warnings"))).toEqual({
                9: { count: ["A negative count is unusual."] },
            });
            expect(custom.attributes("data-normalized-count")).toBe("1");
            expect(custom.attributes("data-normalized-pk")).toBe("9");
        });
    });
});
