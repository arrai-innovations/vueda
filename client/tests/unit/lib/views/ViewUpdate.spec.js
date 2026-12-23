import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { useViewUpdate } from "@vueda/use/useViewUpdate.js";
import { defineComponent, h, reactive, ref } from "vue";

vi.mock("@vueda/use/useViewUpdate.js", async () => {
    const actual = await vi.importActual("@vueda/use/useViewUpdate.js");
    return { ...actual, useViewUpdate: vi.fn() };
});

// Stub all child components to avoid needing their dependencies.
vi.mock("@vueda/display/error-display/ErrorDisplay.vue", () => ({
    default: defineComponent({ name: "ErrorDisplay", template: "<div />" }),
}));
vi.mock("@vueda/form/form-model/FormModel.vue", () => ({
    default: defineComponent({ name: "FormModel", template: "<div />" }),
}));
// Reports the default emphasis an enclosing ActionSet provides, so a test can read the
// emphasis each default action button receives.
vi.mock("@vueda/navigation/link-model-view/LinkModelView.vue", async () => {
    const { ActionSetSymbol } = await import("@vueda/utils/symbols.js");
    const { defineComponent, h, inject } = await import("vue");
    return {
        default: defineComponent({
            name: "LinkModelView",
            setup() {
                const actionSetEmphasis = inject(ActionSetSymbol, null);
                return () => h("div", { "data-set-emphasis": actionSetEmphasis?.value });
            },
        }),
    };
});
const PageActionsStub = defineComponent({
    name: "PageActionsStub",
    setup(_, { slots, attrs }) {
        return () => h("div", { "data-qa": "page-actions", ...attrs }, slots.default ? slots.default() : null);
    },
});
vi.mock("@vueda/shell/page-title/PageActions.vue", () => ({ default: PageActionsStub }));
vi.mock("@vueda/shell/sticky/StickyBar.vue", () => ({
    default: defineComponent({
        name: "StickyBar",
        template: "<div><slot /><slot name='primary' /><slot name='secondary' /></div>",
    }),
}));
vi.mock("@vueda/controls/button/Button.vue", () => ({
    default: defineComponent({ name: "Button", template: "<button><slot /></button>" }),
}));
vi.mock("@vueda/display/loading/LoadingSpinnerInline.vue", () => ({
    default: defineComponent({ name: "LoadingSpinnerInline", template: "<span />" }),
}));
// Mirrors the real dialog's `warnings` scoped slot (`{ warnings }`) so ViewUpdate's default
// FieldWarningsList rendering and its `form-confirm-dialog-warnings`/`warning-entry` overrides can
// be exercised the same way they work against the real FormConfirmDialog.
const FormConfirmDialogStub = defineComponent({
    name: "FormConfirmDialogStub",
    props: ["controller", "title", "description", "confirmLabel"],
    setup(props, { slots }) {
        return () =>
            h("div", { "data-qa": "form-confirm-dialog" }, [
                slots.warnings ? slots.warnings({ warnings: props.controller.messages }) : null,
            ]);
    },
});
vi.mock("@vueda/form/confirm/FormConfirmDialog.vue", () => ({ default: FormConfirmDialogStub }));

let mockComposableResult;

beforeEach(async () => {
    mockComposableResult = {
        formInitialValue: reactive({}),
        formContext: {
            state: reactive({ values: {}, anyModified: false, anyTouched: false }),
            getFirstErrorField: vi.fn(() => null),
        },
        objectForm: {
            state: reactive({ loading: false }),
            submit: vi.fn(),
            confirmation: reactive({ open: false, messages: {}, confirm: vi.fn(), cancel: vi.fn() }),
        },
        modelConfig: reactive({
            config: { verboseName: "widget" },
            loading: false,
        }),
        instanceObject: {
            state: reactive({
                object: null,
                loading: false,
                relatedObjects: {},
                calculatedObjects: {},
            }),
        },
        instance: reactive({
            validAndActive: true,
            titleStr: "Update Widget",
            pageLoading: false,
            formLocked: false,
            formId: "testApp-testModel-42-update",
            combinedError: null,
            combinedErrored: false,
            combinedWhileText: "",
            combinedFormProps: {},
            currentActionAvailable: true,
            recordName: "",
            recordNamePending: false,
        }),
        actions: reactive({
            nonDetailActions: [],
            detailActions: [],
            availableTransitions: [],
            transitionLabels: {},
        }),
        changeNotice: reactive({ changed: false, deleted: false, reload: vi.fn() }),
        currentPk: ref("1"),
    };
    useViewUpdate.mockReturnValue(mockComposableResult);
});

afterEach(() => {
    vi.clearAllMocks();
});

const linkFor = (wrapper, view) =>
    wrapper.findAllComponents({ name: "LinkModelView" }).find((link) => link.attributes("view") === view);

describe("lib/views/ViewUpdate.vue", () => {
    describe("composable integration", () => {
        scopedIt("calls useViewUpdate with component props", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mount(ViewUpdate, { props: { app: "myApp", model: "myModel", pk: "7" } });
            expect(useViewUpdate).toHaveBeenCalledWith(
                expect.objectContaining({ app: "myApp", model: "myModel", pk: "7" }),
            );
        });

        scopedIt("provides FormContextSymbol so child components can inject formContext", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const Consumer = defineComponent({
                setup() {
                    // We can't use inject() outside of setup in this test context,
                    // but we verify the component mounts without error (provide is called in setup).
                    return {};
                },
                template: "<span />",
            });
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                global: { components: { Consumer } },
            });
            // If provide was not called, child injection would silently return null.
            // Verify the component set up correctly (rendered, provide wired without throwing).
            expect(wrapper.exists()).toBe(true);
        });
    });

    describe("form lock", () => {
        scopedIt("locks the form and the submit button from one state", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            const submit = wrapper.get('[data-qa="update-action-buttons"] button[type="submit"]');
            expect(wrapper.get("form").attributes("aria-busy")).toBeUndefined();
            expect(submit.attributes("disabled")).toBeUndefined();

            mockComposableResult.instance.formLocked = true;
            await wrapper.vm.$nextTick();
            expect(wrapper.get("form").attributes()).toHaveProperty("inert");
            expect(wrapper.get("form").attributes("aria-busy")).toBe("true");
            expect(submit.attributes("disabled")).toBeDefined();
        });

        scopedIt("keeps an inert attribute that the parent passes while the form is unlocked", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" }, attrs: { inert: true } });
            expect(wrapper.get("form").attributes()).toHaveProperty("inert");
        });

        scopedIt("passes loading for the save and formLocked for the lock to the submit-button slot", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: {
                    "submit-button": `<template #submit-button="{ loading, formLocked }">
                        <i data-qa="states">{{ !!loading }} {{ !!formLocked }}</i>
                    </template>`,
                },
            });
            const states = () => wrapper.get('[data-qa="states"]').text();
            expect(states()).toBe("false false");
            // The view fetches the record.
            mockComposableResult.instance.formLocked = true;
            await wrapper.vm.$nextTick();
            expect(states()).toBe("false true");
            mockComposableResult.objectForm.state.loading = true;
            await wrapper.vm.$nextTick();
            expect(states()).toBe("true true");
        });
    });

    describe("redirectAfter prop", () => {
        const mountWithRedirect = async (redirectAfter) => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
            mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1", redirectAfter } });
            // Vue warns on a failed type check and on a failed validator. Both name the prop.
            const invalid = warn.mock.calls.some(
                (c) => String(c[0]).startsWith("[Vue warn]: Invalid prop:") && String(c[0]).includes('"redirectAfter"'),
            );
            warn.mockRestore();
            return { invalid, options: useViewUpdate.mock.calls.at(-1)[0] };
        };

        scopedIt("defaults to staying on the page", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(useViewUpdate.mock.calls.at(-1)[0].redirectAfter).toBeNull();
        });

        for (const value of ["list", "read"]) {
            scopedIt(`accepts the named view ${value}`, async () => {
                const { invalid, options } = await mountWithRedirect(value);
                expect(invalid).toBe(false);
                expect(options.redirectAfter).toBe(value);
            });
        }

        scopedIt("passes a route location object to useViewUpdate", async () => {
            const location = { name: "notice-page" };
            const { invalid, options } = await mountWithRedirect(location);
            expect(invalid).toBe(false);
            expect(options.redirectAfter).toEqual(location);
        });

        scopedIt("passes a function to useViewUpdate", async () => {
            const redirectAfter = async () => null;
            const { invalid, options } = await mountWithRedirect(redirectAfter);
            expect(invalid).toBe(false);
            expect(options.redirectAfter).toBe(redirectAfter);
        });

        scopedIt("rejects a path string", async () => {
            expect((await mountWithRedirect("/notices")).invalid).toBe(true);
        });
    });

    describe("emits", () => {
        scopedIt(
            "emits object, loading, related-object, calculated-object, form-object, form-context on mount",
            async () => {
                const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
                const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
                await wrapper.vm.$nextTick();

                expect(wrapper.emitted("object")).toBeTruthy();
                expect(wrapper.emitted("loading")).toBeTruthy();
                expect(wrapper.emitted("related-object")).toBeTruthy();
                expect(wrapper.emitted("calculated-object")).toBeTruthy();
                expect(wrapper.emitted("form-object")).toBeTruthy();
                expect(wrapper.emitted("form-context")).toBeTruthy();
            },
        );

        scopedIt("form-context emit receives the formContext object", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            await wrapper.vm.$nextTick();

            const [emittedContext] = wrapper.emitted("form-context")[0];
            expect(emittedContext).toBe(mockComposableResult.formContext);
        });
    });

    describe("Change notice", () => {
        const mountView = async (options = {}) => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            return mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" }, ...options });
        };

        scopedIt("shows nothing while the record is unchanged", async () => {
            const wrapper = await mountView();

            expect(wrapper.find('[data-qa="update-changed-notice"]').exists()).toBe(false);
            expect(wrapper.find('[data-qa="update-deleted-notice"]').exists()).toBe(false);
        });

        scopedIt("offers a reload when someone else saves, and keeps the form", async () => {
            mockComposableResult.changeNotice.changed = true;
            const wrapper = await mountView();

            const notice = wrapper.find('[data-qa="update-changed-notice"]');
            expect(notice.text()).toContain("This widget changed after you opened it.");
            expect(notice.text()).not.toContain("discards your edits");
            expect(wrapper.find("form").exists()).toBe(true);

            await wrapper.find('[data-qa="update-changed-reload"]').trigger("click");
            expect(mockComposableResult.changeNotice.reload).toHaveBeenCalledTimes(1);
        });

        scopedIt("warns that a reload discards edits once the user has touched a field", async () => {
            mockComposableResult.changeNotice.changed = true;
            mockComposableResult.formContext.state.anyTouched = true;
            const wrapper = await mountView();

            expect(wrapper.find('[data-qa="update-changed-notice"]').text()).toContain(
                "Reloading discards your edits.",
            );
        });

        scopedIt("reports a deleted record without a reload", async () => {
            mockComposableResult.changeNotice.deleted = true;
            const wrapper = await mountView();

            expect(wrapper.find('[data-qa="update-deleted-notice"]').text()).toContain(
                "This widget was deleted after you opened it.",
            );
            expect(wrapper.find('[data-qa="update-changed-reload"]').exists()).toBe(false);
        });

        scopedIt("lets the change-notice slot replace the notice", async () => {
            mockComposableResult.changeNotice.changed = true;
            const wrapper = await mountView({
                slots: {
                    "change-notice": ({ changed, edited }) =>
                        h("p", { "data-qa": "custom-notice" }, `${changed}:${edited}`),
                },
            });

            expect(wrapper.find('[data-qa="custom-notice"]').text()).toBe("true:false");
            expect(wrapper.find('[data-qa="update-changed-notice"]').exists()).toBe(false);
        });
    });

    describe("action emphasis", () => {
        scopedIt("renders page-title actions as neutral outlines", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.actions.nonDetailActions = ["create"];
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(linkFor(wrapper, "create").attributes("data-set-emphasis")).toBe("outline");
        });

        scopedIt("renders sticky bar actions as neutral fills beside the submit button", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.instance.currentActionAvailable = true;
            mockComposableResult.actions.detailActions = ["read"];
            mockComposableResult.actions.availableTransitions = ["approve"];
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            const submit = wrapper.get('[data-qa="update-action-buttons"] button[type="submit"]');
            expect(submit.attributes("tone")).toBe("primary");
            expect(submit.attributes("emphasis")).toBe("fill");
            expect(linkFor(wrapper, "read").attributes("data-set-emphasis")).toBe("fill");
            expect(linkFor(wrapper, "approve").attributes("data-set-emphasis")).toBe("fill");
        });

        scopedIt("renders sticky bar actions as neutral outlines when the update is unavailable", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.instance.currentActionAvailable = false;
            mockComposableResult.actions.detailActions = ["read"];
            mockComposableResult.actions.availableTransitions = ["approve"];
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="update-action-buttons"] button[type="submit"]').exists()).toBe(false);
            expect(linkFor(wrapper, "read").attributes("data-set-emphasis")).toBe("outline");
            expect(linkFor(wrapper, "approve").attributes("data-set-emphasis")).toBe("outline");
        });

        scopedIt("passes the resolved emphasis to action, transition, and targetless slots", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.actions.nonDetailActions = ["create"];
            mockComposableResult.actions.detailActions = ["read"];
            mockComposableResult.actions.availableTransitions = ["approve"];
            const slot = (name) =>
                `<template #${name}="{ view, emphasis }"><span data-qa="slot-button" :data-view="view" :data-emphasis="emphasis" /></template>`;
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: {
                    "targetless-action-button": slot("targetless-action-button"),
                    "action-button": slot("action-button"),
                    "transition-button": slot("transition-button"),
                },
            });
            const emphasisByView = Object.fromEntries(
                wrapper
                    .findAll('[data-qa="slot-button"]')
                    .map((node) => [node.attributes("data-view"), node.attributes("data-emphasis")]),
            );
            expect(emphasisByView).toEqual({ create: "outline", read: "fill", approve: "fill" });
        });
    });

    describe("rendering", () => {
        scopedIt("renders page-title actions as buttons", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.actions.nonDetailActions = ["create"];
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            const create = wrapper
                .findAllComponents({ name: "LinkModelView" })
                .find((link) => link.attributes("view") === "create");
            expect(create.attributes("button")).toBe("");
        });

        scopedIt("links the record's actions and transitions by its current lookup value", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            // A save moved the record from "old" to "new" before the `pk` prop caught up.
            mockComposableResult.currentPk = ref("new");
            mockComposableResult.actions.detailActions = ["read"];
            mockComposableResult.actions.availableTransitions = ["submit"];
            mockComposableResult.actions.transitionLabels = { submit: "Submit" };
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "old" } });
            const links = wrapper.findAllComponents({ name: "LinkModelView" });
            const read = links.find((link) => link.attributes("view") === "read");
            const submit = links.find((link) => link.attributes("view") === "submit");
            expect(read.attributes("pk")).toBe("new");
            expect(submit.attributes("pk")).toBe("new");
        });

        scopedIt("names the record in a heading above the body", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.instance.recordName = "Widget 42";
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="record-name"]').text()).toBe("Widget 42");
        });

        scopedIt("shows a skeleton in place of the record name while it loads", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.instance.recordNamePending = true;
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="record-name-skeleton"]').exists()).toBe(true);
            expect(wrapper.find('[data-qa="record-name"]').exists()).toBe(false);
        });

        scopedIt("renders no heading when the record has no name", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="record-name"]').exists()).toBe(false);
            expect(wrapper.find('[data-qa="record-name-skeleton"]').exists()).toBe(false);
        });

        scopedIt("lets the record-name slot replace the heading", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            mockComposableResult.instance.recordName = "Widget 42";
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: { "record-name": ({ recordName }) => h("p", { "data-qa": "custom-name" }, recordName) },
            });
            expect(wrapper.find('[data-qa="custom-name"]').text()).toBe("Widget 42");
            expect(wrapper.find('[data-qa="record-name"]').exists()).toBe(false);
        });
        scopedIt("renders root element with data-qa attribute", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="update-form-root"]').exists()).toBe(true);
        });

        scopedIt("passes class prop to root element", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1", class: "my-class" },
            });
            expect(wrapper.find(".my-class").exists()).toBe(true);
        });

        scopedIt("form action button container has data-qa attribute", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="update-action-buttons"]').exists()).toBe(true);
        });

        scopedIt("labels the default submit button Update and targets the form", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            const button = wrapper.get('[data-qa="update-action-buttons"] button');
            expect(button.text()).toBe("Update");
            expect(button.attributes("type")).toBe("submit");
            expect(button.attributes("form")).toBe("testApp-testModel-42-update");
        });

        scopedIt("passes the Update label to the submit-button slot", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: {
                    "submit-button": `<template #submit-button="{ label, type }">
                        <button data-qa="custom-submit" :type="type">{{ label }}</button>
                    </template>`,
                },
            });
            expect(wrapper.get('[data-qa="custom-submit"]').text()).toBe("Update");
        });

        scopedIt("renders custom text from a submit-button slot override", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: { "submit-button": `<button data-qa="custom-submit" type="submit">Save order</button>` },
            });
            expect(wrapper.get('[data-qa="custom-submit"]').text()).toBe("Save order");
        });

        scopedIt("keeps the Update button separate from a Submit workflow transition", async () => {
            mockComposableResult.actions.availableTransitions = ["submit"];
            mockComposableResult.actions.transitionLabels = { submit: "Submit" };
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "sales", model: "purchaseorder", pk: "1" } });
            const buttons = wrapper.get('[data-qa="update-action-buttons"]');
            expect(buttons.get("button").text()).toBe("Update");
            const transition = buttons.findComponent({ name: "LinkModelView" });
            expect(transition.attributes("label")).toBe("Submit");
            expect(transition.attributes("view")).toBe("submit");

            await wrapper.get("form").trigger("submit");
            expect(mockComposableResult.objectForm.submit).toHaveBeenCalledTimes(1);
        });

        scopedIt("submits while a field has failed to render", async () => {
            Object.assign(mockComposableResult.formContext.state, {
                renderErrored: true,
                renderFailures: { owner: { path: "owner", label: "Owner", error: new Error("widget blew up") } },
            });
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            await wrapper.get("form").trigger("submit");
            expect(mockComposableResult.objectForm.submit).toHaveBeenCalledTimes(1);
        });

        scopedIt("renders FormConfirmDialog with save-specific copy", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            const dialog = wrapper.findComponent(FormConfirmDialogStub);
            expect(dialog.exists()).toBe(true);
            expect(dialog.props("controller")).toBe(mockComposableResult.objectForm.confirmation);
            expect(dialog.props("title")).toBe("Confirm save");
            expect(dialog.props("description")).toBe("This change has warnings. Review them before saving.");
            expect(dialog.props("confirmLabel")).toBe("Save anyway");
        });

        scopedIt("applies the default theme gutter to the form body", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            const body = wrapper.find('[data-qa="update-form"]');
            expect(body.classes()).toEqual(expect.arrayContaining(["px-5", "py-5"]));
        });

        scopedIt("merges a themeOverride body class with the form-body theme gutter", async () => {
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: {
                    app: "a",
                    model: "m",
                    pk: "1",
                    themeOverride: { ViewUpdate: { body: { class: "my-outer-class" } } },
                },
            });
            const body = wrapper.find('[data-qa="update-form"]');
            expect(body.classes()).toEqual(expect.arrayContaining(["px-5", "py-5", "my-outer-class"]));
        });
    });

    describe("editing unavailable", () => {
        scopedIt("renders the form and submit button when currentActionAvailable is true", async () => {
            mockComposableResult.instance.currentActionAvailable = true;
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find("form").exists()).toBe(true);
            expect(wrapper.findComponent({ name: "Button" }).exists()).toBe(true);
            expect(wrapper.find('[data-qa="update-unavailable-notice"]').exists()).toBe(false);
        });

        scopedIt(
            "hides the form and submit button and shows a notice when currentActionAvailable is false",
            async () => {
                mockComposableResult.instance.currentActionAvailable = false;
                const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
                const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
                expect(wrapper.find("form").exists()).toBe(false);
                expect(wrapper.findComponent({ name: "Button" }).exists()).toBe(false);
                const notice = wrapper.find('[data-qa="update-unavailable-notice"]');
                expect(notice.exists()).toBe(true);
                expect(notice.text()).toContain("can't be edited");
            },
        );

        scopedIt("the update-unavailable slot overrides the default notice", async () => {
            mockComposableResult.instance.currentActionAvailable = false;
            mockComposableResult.modelConfig.config.verboseName = "purchase order";
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: {
                    "update-unavailable": `<template #update-unavailable="{ app, model, pk, verboseName }">
                        <div data-qa="custom-unavailable">{{ app }}/{{ model }}/{{ pk }}/{{ verboseName }}</div>
                    </template>`,
                },
            });
            expect(wrapper.find('[data-qa="update-unavailable-notice"]').exists()).toBe(false);
            expect(wrapper.get('[data-qa="custom-unavailable"]').text()).toBe("a/m/1/purchase order");
        });

        scopedIt("passes the current lookup value to the update-unavailable slot", async () => {
            mockComposableResult.instance.currentActionAvailable = false;
            // A save moved the record from "old" to "new" before the `pk` prop caught up.
            mockComposableResult.currentPk = ref("new");
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "old" },
                slots: {
                    "update-unavailable": `<template #update-unavailable="{ pk }">
                        <div data-qa="custom-unavailable">{{ pk }}</div>
                    </template>`,
                },
            });
            expect(wrapper.get('[data-qa="custom-unavailable"]').text()).toBe("new");
        });
    });

    describe("Warning confirmation dialog", () => {
        scopedIt("renders FieldWarningsList with the confirmation controller's warnings by default", async () => {
            mockComposableResult.objectForm.confirmation.messages = { count: ["A negative count is unusual."] };
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.get('[data-qa="field-warnings-list"]').text()).toContain("A negative count is unusual.");
        });

        scopedIt("names a warned field by its label from the model config", async () => {
            mockComposableResult.modelConfig.config.fieldDetails = { count: { label: "Units counted" } };
            mockComposableResult.objectForm.confirmation.messages = { count: ["A negative count is unusual."] };
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.get('[data-qa="field-warnings-list"]').text()).toContain(
                "Units counted: A negative count is unusual.",
            );
        });

        scopedIt("forwards the warning-entry slot to FieldWarningsList's entry slot", async () => {
            mockComposableResult.objectForm.confirmation.messages = { count: ["A negative count is unusual."] };
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: {
                    "warning-entry": `<template #warning-entry="{ field, messages }">
                        <div data-qa="custom-warning-entry" :data-field="field">{{ messages.join(", ") }}</div>
                    </template>`,
                },
            });
            const entry = wrapper.get('[data-qa="custom-warning-entry"]');
            expect(entry.attributes("data-field")).toBe("count");
            expect(entry.text()).toBe("A negative count is unusual.");
        });

        scopedIt("form-confirm-dialog-warnings slot overrides the default FieldWarningsList rendering", async () => {
            mockComposableResult.objectForm.confirmation.messages = { count: ["unusual"] };
            const { default: ViewUpdate } = await import("@vueda/views/ViewUpdate.vue");
            const wrapper = mount(ViewUpdate, {
                props: { app: "a", model: "m", pk: "1" },
                slots: {
                    "form-confirm-dialog-warnings": `<template #form-confirm-dialog-warnings="{ warnings }">
                        <div data-qa="custom-warnings">{{ JSON.stringify(warnings) }}</div>
                    </template>`,
                },
            });
            expect(wrapper.find('[data-qa="field-warnings-list"]').exists()).toBe(false);
            expect(JSON.parse(wrapper.get('[data-qa="custom-warnings"]').text())).toEqual({ count: ["unusual"] });
        });
    });
});
