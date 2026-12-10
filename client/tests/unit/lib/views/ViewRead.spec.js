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
vi.mock("@vueda/navigation/link-model-view/LinkModelView.vue", () => ({
    default: defineComponent({ name: "LinkModelView", template: "<div />" }),
}));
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
            transitionLabels: {},
        }),
    };
    useDetailView.mockReturnValue(mockDetailViewResult);
    useForm.mockReturnValue(mockFormContext);
});

afterEach(() => {
    vi.clearAllMocks();
});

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
