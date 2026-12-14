import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { useDetailView } from "@vueda/use/useDetailView.js";
import { useForm } from "@vueda/use/useForm.js";
import { defineComponent, h, reactive } from "vue";

vi.mock("@vueda/use/useDetailView.js", async () => {
    const actual = await vi.importActual("@vueda/use/useDetailView.js");
    return { ...actual, useDetailView: vi.fn() };
});
vi.mock("@vueda/use/useForm.js", async () => {
    const actual = await vi.importActual("@vueda/use/useForm.js");
    return { ...actual, useForm: vi.fn() };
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

let mockFormContext;
let mockDetailViewResult;

beforeEach(async () => {
    mockFormContext = {
        state: reactive({ values: {}, anyModified: false }),
        getFirstErrorField: vi.fn(() => null),
    };
    mockDetailViewResult = {
        modelConfig: reactive({ config: { verboseName: "widget" }, loading: false }),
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
            titleStr: "Read Widget",
            pageLoading: false,
            formId: "testApp-testModel-42-read",
            combinedError: null,
            combinedErrored: false,
            combinedWhileText: "",
            combinedFormProps: {},
            recordName: "",
            recordNamePending: false,
        }),
        actions: reactive({
            nonDetailActions: [],
            detailActions: [],
            availableTransitions: [],
            primaryActions: new Set(),
            transitionLabels: {},
        }),
    };
    useDetailView.mockReturnValue(mockDetailViewResult);
    useForm.mockReturnValue(mockFormContext);
});

afterEach(() => {
    vi.clearAllMocks();
});

const linkFor = (wrapper, view) =>
    wrapper.findAllComponents({ name: "LinkModelView" }).find((link) => link.attributes("view") === view);

describe("lib/views/ViewRead.vue", () => {
    describe("composable integration", () => {
        scopedIt("calls useDetailView with viewName 'read'", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mount(ViewRead, { props: { app: "myApp", model: "myModel", pk: "7" } });
            const [internalOptions] = useDetailView.mock.calls[0];
            expect(internalOptions.viewName).toBe("read");
        });

        scopedIt("passes app, model, and pk to useDetailView", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mount(ViewRead, { props: { app: "myApp", model: "myModel", pk: "7" } });
            const [internalOptions] = useDetailView.mock.calls[0];
            expect(internalOptions.app).toBe("myApp");
            expect(internalOptions.model).toBe("myModel");
            expect(internalOptions.pk).toBe("7");
        });

        scopedIt("passes formContextProps.initialValues as formInitialValue to useDetailView", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            const [, formInitialValue] = useDetailView.mock.calls[0];
            expect(formInitialValue).toBeDefined();
        });
    });

    describe("emits", () => {
        scopedIt(
            "emits object, loading, related-object, calculated-object, form-object, form-context on mount",
            async () => {
                const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
                const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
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
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            await wrapper.vm.$nextTick();

            const [emittedContext] = wrapper.emitted("form-context")[0];
            expect(emittedContext).toBe(mockFormContext);
        });
    });

    describe("Deleted record", () => {
        const mountView = async (options = {}) => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            return mount(ViewRead, { props: { app: "a", model: "m", pk: "1" }, ...options });
        };

        scopedIt("shows no notice while the record exists", async () => {
            const wrapper = await mountView();

            expect(wrapper.find('[data-qa="read-deleted-notice"]').exists()).toBe(false);
        });

        scopedIt("reports a record deleted while open, and keeps the view", async () => {
            mockDetailViewResult.instanceObject.state.deleted = true;
            const wrapper = await mountView();

            expect(wrapper.find('[data-qa="read-deleted-notice"]').text()).toContain(
                "This widget was deleted after you opened it.",
            );
            expect(wrapper.find('[data-qa="read-deleted-notice"]').text()).not.toContain("Saving");
        });

        scopedIt("lets the deleted-notice slot replace the notice", async () => {
            mockDetailViewResult.instanceObject.state.deleted = true;
            const wrapper = await mountView({
                slots: { "deleted-notice": ({ verboseName }) => h("p", { "data-qa": "custom-deleted" }, verboseName) },
            });

            expect(wrapper.find('[data-qa="custom-deleted"]').text()).toBe("widget");
            expect(wrapper.find('[data-qa="read-deleted-notice"]').exists()).toBe(false);
        });
    });

    describe("action emphasis", () => {
        scopedIt("renders page-title actions as neutral outlines", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.actions.nonDetailActions = ["create"];
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(linkFor(wrapper, "create").attributes("data-set-emphasis")).toBe("outline");
        });

        scopedIt("renders sticky bar actions as neutral fills beside a primary action", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.actions.detailActions = ["update", "history"];
            mockDetailViewResult.actions.availableTransitions = ["approve"];
            mockDetailViewResult.actions.primaryActions = new Set(["update"]);
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(linkFor(wrapper, "update").attributes("primary")).toBe("true");
            expect(linkFor(wrapper, "history").attributes("data-set-emphasis")).toBe("fill");
            expect(linkFor(wrapper, "approve").attributes("data-set-emphasis")).toBe("fill");
        });

        scopedIt("renders sticky bar actions as neutral outlines without a primary action", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.actions.detailActions = ["history"];
            mockDetailViewResult.actions.availableTransitions = ["approve"];
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(linkFor(wrapper, "history").attributes("data-set-emphasis")).toBe("outline");
            expect(linkFor(wrapper, "approve").attributes("data-set-emphasis")).toBe("outline");
        });

        scopedIt("passes the resolved emphasis to action, transition, and targetless slots", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.actions.nonDetailActions = ["create"];
            mockDetailViewResult.actions.detailActions = ["update", "history"];
            mockDetailViewResult.actions.availableTransitions = ["approve"];
            mockDetailViewResult.actions.primaryActions = new Set(["update"]);
            const slot = (name) =>
                `<template #${name}="{ view, emphasis }"><span data-qa="slot-button" :data-view="view" :data-emphasis="emphasis" /></template>`;
            const wrapper = mount(ViewRead, {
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
            expect(emphasisByView).toEqual({ create: "outline", update: "fill", history: "fill", approve: "fill" });
        });

        scopedIt("passes primary to the action-button slot for the promoted action", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.actions.detailActions = ["update", "history"];
            mockDetailViewResult.actions.primaryActions = new Set(["update"]);
            const wrapper = mount(ViewRead, {
                props: { app: "a", model: "m", pk: "1" },
                slots: {
                    "action-button": `<template #action-button="{ view, primary }"><span data-qa="slot-button" :data-view="view" :data-primary="String(primary)" /></template>`,
                },
            });
            const primaryByView = Object.fromEntries(
                wrapper
                    .findAll('[data-qa="slot-button"]')
                    .map((node) => [node.attributes("data-view"), node.attributes("data-primary")]),
            );
            expect(primaryByView).toEqual({ update: "true", history: "false" });
        });
    });

    describe("rendering", () => {
        scopedIt("renders page-title actions as buttons", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.actions.nonDetailActions = ["create"];
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            const create = wrapper
                .findAllComponents({ name: "LinkModelView" })
                .find((link) => link.attributes("view") === "create");
            expect(create.attributes("button")).toBe("");
        });

        scopedIt("names the record in a heading above the body", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.instance.recordName = "Widget 42";
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="record-name"]').text()).toBe("Widget 42");
        });

        scopedIt("shows a skeleton in place of the record name while it loads", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.instance.recordNamePending = true;
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="record-name-skeleton"]').exists()).toBe(true);
            expect(wrapper.find('[data-qa="record-name"]').exists()).toBe(false);
        });

        scopedIt("renders no heading when the record has no name", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="record-name"]').exists()).toBe(false);
            expect(wrapper.find('[data-qa="record-name-skeleton"]').exists()).toBe(false);
        });

        scopedIt("lets the record-name slot replace the heading", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            mockDetailViewResult.instance.recordName = "Widget 42";
            const wrapper = mount(ViewRead, {
                props: { app: "a", model: "m", pk: "1" },
                slots: { "record-name": ({ recordName }) => h("p", { "data-qa": "custom-name" }, recordName) },
            });
            expect(wrapper.find('[data-qa="custom-name"]').text()).toBe("Widget 42");
            expect(wrapper.find('[data-qa="record-name"]').exists()).toBe(false);
        });
        scopedIt("renders root element with data-qa attribute", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="read-form-root"]').exists()).toBe(true);
        });

        scopedIt("action button container has data-qa attribute", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            expect(wrapper.find('[data-qa="read-action-buttons"]').exists()).toBe(true);
        });

        scopedIt("attrs are forwarded to the inner content div", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            const wrapper = mount(ViewRead, {
                props: { app: "a", model: "m", pk: "1" },
                attrs: { "data-test": "custom-value" },
            });
            expect(wrapper.find('[data-qa="read-form"]').attributes("data-test")).toBe("custom-value");
        });

        scopedIt("applies the default theme gutter to the body", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            const wrapper = mount(ViewRead, { props: { app: "a", model: "m", pk: "1" } });
            const body = wrapper.find('[data-qa="read-form"]');
            expect(body.classes()).toEqual(expect.arrayContaining(["px-5", "py-5"]));
        });

        scopedIt("merges forwarded attr classes with the body theme gutter", async () => {
            const { default: ViewRead } = await import("@vueda/views/ViewRead.vue");
            const wrapper = mount(ViewRead, {
                props: { app: "a", model: "m", pk: "1" },
                attrs: { class: "my-attr-class" },
            });
            const body = wrapper.find('[data-qa="read-form"]');
            expect(body.classes()).toEqual(expect.arrayContaining(["px-5", "py-5", "my-attr-class"]));
        });
    });
});
