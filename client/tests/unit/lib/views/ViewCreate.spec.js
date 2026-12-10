import { mockProvideInject, scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h } from "vue";

var provideStore, mockedProvide, mockedInject;

const mockedUseObject = vi.fn();
const mockedUseFilteredActions = vi.fn();
const mockedUseForm = vi.fn();
const mockedUseLookupContext = vi.fn();
const mockedUseModelConfig = vi.fn();
const mockedUseModelInitialValues = vi.fn();
const mockedUseObjectForm = vi.fn();

vi.mock("@arrai-innovations/reactive-helpers", async (importActual) => ({
    ...(await importActual()),
    useObject: mockedUseObject,
}));
vi.mock("@vueda/use/useFilteredActions.js", () => ({
    useFilteredActions: mockedUseFilteredActions,
}));
vi.mock("@vueda/use/useForm.js", () => ({
    useForm: mockedUseForm,
}));
vi.mock("@vueda/use/useLookupContext.js", () => ({
    useLookupContext: mockedUseLookupContext,
}));
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: mockedUseModelConfig,
}));
vi.mock("@vueda/use/useModelInitialValues.js", () => ({
    useModelInitialValues: mockedUseModelInitialValues,
}));
vi.mock("@vueda/use/useObjectForm.js", () => ({
    useObjectForm: mockedUseObjectForm,
}));
const PageActionsStub = defineComponent({
    name: "PageActionsStub",
    setup(_, { slots, attrs }) {
        return () => h("div", { "data-qa": "page-actions", ...attrs }, slots.default ? slots.default() : null);
    },
});
const StickyBarStub = defineComponent({
    name: "StickyBarStub",
    setup(_, { slots, attrs }) {
        return () =>
            h("div", { "data-qa": "sticky-bar", ...attrs }, [
                slots.default ? slots.default() : null,
                slots.primary ? slots.primary() : null,
                slots.secondary ? slots.secondary() : null,
            ]);
    },
});
const FormModelStub = defineComponent({
    name: "FormModelStub",
    props: ["app", "model", "view", "variant", "fieldComponents", "widgetComponents"],
    setup(props, { slots, attrs }) {
        return () =>
            h(
                "div",
                {
                    "data-qa": "form-model",
                    "data-app": props.app,
                    "data-model": props.model,
                    "data-view": props.view,
                    ...attrs,
                },
                Object.keys(slots).map((n) => h("div", { "data-slot": n }, slots[n] ? slots[n]() : null)),
            );
    },
});
const ErrorDisplayStub = defineComponent({
    name: "ErrorDisplayStub",
    setup(_, { attrs }) {
        return () => h("div", { "data-qa": "error-display", ...attrs });
    },
});
const LinkModelViewStub = defineComponent({
    name: "LinkModelViewStub",
    props: { app: null, model: null, view: null, label: null, button: Boolean },
    setup(props) {
        return () =>
            h(
                "div",
                {
                    "data-qa": "link-model-view",
                    "data-app": props.app,
                    "data-model": props.model,
                    "data-view": props.view,
                    "data-button": String(props.button),
                },
                props.label,
            );
    },
});
const ButtonStub = defineComponent({
    name: "ButtonStub",
    props: ["form", "loading", "type"],
    setup(props, { slots }) {
        return () =>
            h(
                "button",
                {
                    "data-qa": "button",
                    "data-form": props.form,
                    "data-loading": String(props.loading),
                    "data-type": props.type,
                },
                slots.default?.(),
            );
    },
});
const FeedbackSpinnerStub = defineComponent({
    name: "FeedbackSpinnerStub",
    setup() {
        return () => h("div", { "data-qa": "feedback-spinner" });
    },
});
// Mirrors the real dialog's `warnings` scoped slot (`{ warnings }`) so ViewCreate's default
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

vi.mock("@vueda/shell/page-title/PageActions.vue", () => ({ default: PageActionsStub }));
vi.mock("@vueda/shell/sticky/StickyBar.vue", () => ({ default: StickyBarStub }));
vi.mock("@vueda/form/form-model/FormModel.vue", () => ({ default: FormModelStub }));
vi.mock("@vueda/display/error-display/ErrorDisplay.vue", () => ({ default: ErrorDisplayStub }));
vi.mock("@vueda/navigation/link-model-view/LinkModelView.vue", () => ({ default: LinkModelViewStub }));
vi.mock("@vueda/controls/button/Button.vue", () => ({ default: ButtonStub }));
vi.mock("@vueda/display/loading/LoadingSpinnerInline.vue", () => ({ default: FeedbackSpinnerStub }));
vi.mock("@vueda/form/confirm/FormConfirmDialog.vue", () => ({ default: FormConfirmDialogStub }));

vi.mock("vue", async () => {
    const actual = await vi.importActual("vue");
    ({ provideStore, mockedProvide, mockedInject } = mockProvideInject(vi));
    return { __esModule: true, ...actual, inject: mockedInject, provide: mockedProvide };
});

let ViewCreate, vue, modelConfig, objectForm;

beforeEach(async () => {
    vue = await vi.importActual("vue");
    modelConfig = vue.reactive({
        loading: vue.ref(false),
        error: vue.ref(null),
        info: { pk: "id" },
        config: { verboseName: "Thing", actionDetails: {}, formProps: {} },
    });
    mockedUseModelConfig.mockReturnValue(modelConfig);
    mockedUseModelInitialValues.mockReturnValue(vue.reactive({}));
    mockedUseForm.mockReturnValue({ state: vue.reactive({ values: {}, anyModified: false }) });
    mockedUseObject.mockReturnValue({ state: vue.reactive({ error: null }) });
    objectForm = {
        state: vue.reactive({ loading: false, error: null }),
        submit: vi.fn(),
        confirmation: vue.reactive({ open: false, messages: {}, confirm: vi.fn(), cancel: vi.fn() }),
    };
    mockedUseObjectForm.mockReturnValue(objectForm);
    mockedUseFilteredActions.mockReturnValue(vue.reactive({ actions: [] }));
    ViewCreate = (await import("@vueda/views/ViewCreate.vue")).default;
    provideStore.clear();
});

afterEach(() => {
    vi.clearAllMocks();
});

describe("lib/views/ViewCreate.vue", () => {
    describe("Lookup context", () => {
        scopedIt("calls useLookupContext if lookup context is missing", () => {
            mockedInject.mockReturnValueOnce(null);
            mount(ViewCreate, { props: { app: "app", model: "model" } });
            expect(mockedUseLookupContext).toHaveBeenCalled();
        });

        scopedIt("does not call useLookupContext when lookup context exists", () => {
            mockedInject.mockReturnValueOnce({});
            mount(ViewCreate, { props: { app: "app", model: "model" } });
            expect(mockedUseLookupContext).not.toHaveBeenCalled();
        });
    });

    describe("redirectAfter prop", () => {
        const mountWithRedirect = (redirectAfter) => {
            mockedInject.mockReturnValueOnce({});
            const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
            mount(ViewCreate, { props: { app: "app", model: "model", redirectAfter } });
            // Vue warns on a failed type check and on a failed validator. Both name the prop.
            const invalid = warn.mock.calls.some(
                (c) => String(c[0]).startsWith("[Vue warn]: Invalid prop:") && String(c[0]).includes('"redirectAfter"'),
            );
            warn.mockRestore();
            return { invalid, objectFormProps: mockedUseObjectForm.mock.calls.at(-1)[0].props };
        };

        scopedIt("defaults to the update view", () => {
            mockedInject.mockReturnValueOnce({});
            mount(ViewCreate, { props: { app: "app", model: "model" } });
            expect(mockedUseObjectForm.mock.calls.at(-1)[0].props.redirectAfter).toBe("update");
        });

        for (const value of ["list", "read", "update"]) {
            scopedIt(`accepts the named view ${value}`, () => {
                const { invalid, objectFormProps } = mountWithRedirect(value);
                expect(invalid).toBe(false);
                expect(objectFormProps.redirectAfter).toBe(value);
            });
        }

        scopedIt("passes a route location object to the object form", () => {
            const location = { name: "notice-page" };
            const { invalid, objectFormProps } = mountWithRedirect(location);
            expect(invalid).toBe(false);
            expect(objectFormProps.redirectAfter).toEqual(location);
        });

        scopedIt("passes a function to the object form", () => {
            const redirectAfter = async () => ({ path: "/notices" });
            const { invalid, objectFormProps } = mountWithRedirect(redirectAfter);
            expect(invalid).toBe(false);
            expect(objectFormProps.redirectAfter).toBe(redirectAfter);
        });

        scopedIt("rejects a path string", () => {
            expect(mountWithRedirect("/notices").invalid).toBe(true);
        });
    });

    describe("Component overrides", () => {
        scopedIt("forwards fieldComponents and widgetComponents to FormModel", () => {
            mockedInject.mockReturnValueOnce({});
            const fieldComponents = { name: vi.fn() };
            const widgetComponents = { email: vi.fn() };
            const wrapper = mount(ViewCreate, {
                props: { app: "app", model: "model", fieldComponents, widgetComponents },
            });
            const formModel = wrapper.findComponent(FormModelStub);
            expect(formModel.props("fieldComponents")).toStrictEqual(fieldComponents);
            expect(formModel.props("widgetComponents")).toStrictEqual(widgetComponents);
        });

        scopedIt("keeps model-config formProps component maps when the props are not passed", () => {
            mockedInject.mockReturnValueOnce({});
            const fieldComponents = { name: vi.fn() };
            const widgetComponents = { email: vi.fn() };
            modelConfig.config.formProps = { fieldComponents, widgetComponents };
            const wrapper = mount(ViewCreate, { props: { app: "app", model: "model" } });
            const formModel = wrapper.findComponent(FormModelStub);
            expect(formModel.props("fieldComponents")).toStrictEqual(fieldComponents);
            expect(formModel.props("widgetComponents")).toStrictEqual(widgetComponents);
        });
    });

    describe("Form integration", () => {
        scopedIt("emits form events and renders non-detail actions as buttons", async () => {
            mockedInject.mockReturnValueOnce({});
            mockedUseFilteredActions.mockReturnValueOnce(
                vue.reactive({ actions: ["create", "update", "list", "read"] }),
            );
            modelConfig.config.actionDetails = {
                create: {},
                update: {},
                list: {},
                read: { detail: true },
            };
            const wrapper = mount(ViewCreate, {
                props: { app: "myapp", model: "mymodel" },
                slots: { default: "<span>form content</span>" },
            });
            await wrapper.vm.$nextTick();

            expect(wrapper.emitted("form-object")).toBeTruthy();
            expect(wrapper.emitted("form-context")).toBeTruthy();
            const formArg = mockedUseForm.mock.calls[0][0];
            expect(vue.isReactive(formArg)).toBe(true);

            const links = wrapper.findAll('[data-qa="link-model-view"]');
            const views = links.map((l) => [l.attributes("data-view"), l.attributes("data-button")]);
            expect(views).toEqual([
                ["update", "true"],
                ["list", "true"],
            ]);
        });

        scopedIt("renders FormConfirmDialog bound to the objectForm confirmation controller", () => {
            mockedInject.mockReturnValueOnce({});
            const wrapper = mount(ViewCreate, { props: { app: "app", model: "model" } });
            const dialog = wrapper.findComponent(FormConfirmDialogStub);
            expect(dialog.exists()).toBe(true);
            expect(dialog.props("controller")).toBe(objectForm.confirmation);
            expect(dialog.props("title")).toBe("Confirm save");
            expect(dialog.props("description")).toBe("This change has warnings. Review them before saving.");
            expect(dialog.props("confirmLabel")).toBe("Save anyway");
        });
    });

    describe("Rendering", () => {
        scopedIt("applies the default theme gutter to the form body", () => {
            mockedInject.mockReturnValueOnce({});
            const wrapper = mount(ViewCreate, { props: { app: "app", model: "model" } });
            const body = wrapper.find('[data-qa="create-form"]');
            expect(body.classes()).toEqual(expect.arrayContaining(["px-5", "py-5"]));
        });
    });

    describe("Submit button", () => {
        scopedIt("labels the default button Create and targets the form", () => {
            mockedInject.mockReturnValueOnce({});
            const wrapper = mount(ViewCreate, { props: { app: "app", model: "model" } });
            const button = wrapper.get('[data-qa="create-action-buttons"] [data-qa="button"]');
            expect(button.text()).toBe("Create");
            expect(button.attributes("data-type")).toBe("submit");
            expect(button.attributes("data-form")).toBe(wrapper.get("form").attributes("id"));
        });

        scopedIt("passes the Create label to the submit-button slot", () => {
            mockedInject.mockReturnValueOnce({});
            const wrapper = mount(ViewCreate, {
                props: { app: "app", model: "model" },
                slots: {
                    "submit-button": `<template #submit-button="{ label, type }">
                        <button data-qa="custom-submit" :type="type">{{ label }}</button>
                    </template>`,
                },
            });
            expect(wrapper.get('[data-qa="custom-submit"]').text()).toBe("Create");
            expect(wrapper.find('[data-qa="create-action-buttons"] [data-qa="button"]').exists()).toBe(false);
        });

        scopedIt("renders custom text from a submit-button slot override", () => {
            mockedInject.mockReturnValueOnce({});
            const wrapper = mount(ViewCreate, {
                props: { app: "app", model: "model" },
                slots: { "submit-button": `<button data-qa="custom-submit" type="submit">Add thing</button>` },
            });
            expect(wrapper.get('[data-qa="custom-submit"]').text()).toBe("Add thing");
        });

        scopedIt("submitting the form runs the create request", async () => {
            mockedInject.mockReturnValueOnce({});
            const wrapper = mount(ViewCreate, { props: { app: "app", model: "model" } });
            await wrapper.get("form").trigger("submit");
            expect(objectForm.submit).toHaveBeenCalledTimes(1);
        });
    });

    describe("Warning confirmation dialog", () => {
        scopedIt("renders FieldWarningsList with the confirmation controller's warnings by default", () => {
            mockedInject.mockReturnValueOnce({});
            objectForm.confirmation.messages = { count: ["A negative count is unusual."] };
            const wrapper = mount(ViewCreate, { props: { app: "app", model: "model" } });
            expect(wrapper.get('[data-qa="field-warnings-list"]').text()).toContain("A negative count is unusual.");
        });

        scopedIt("forwards the warning-entry slot to FieldWarningsList's entry slot", () => {
            mockedInject.mockReturnValueOnce({});
            objectForm.confirmation.messages = { count: ["A negative count is unusual."] };
            const wrapper = mount(ViewCreate, {
                props: { app: "app", model: "model" },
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

        scopedIt("form-confirm-dialog-warnings slot overrides the default FieldWarningsList rendering", () => {
            mockedInject.mockReturnValueOnce({});
            objectForm.confirmation.messages = { count: ["unusual"] };
            const wrapper = mount(ViewCreate, {
                props: { app: "app", model: "model" },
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

    describe("Validation summary", () => {
        const mountWithErrors = (formState, options = {}) => {
            mockedInject.mockReturnValueOnce({});
            modelConfig.config.fieldDetails = { owner: { label: "Owner" }, name: { label: "Name" } };
            // useForm is mocked here, so stand in for the form context it provides.
            provideStore.set(FormContextSymbol, { state: vue.reactive({ labels: {}, showsErrors: {}, ...formState }) });
            return mount(ViewCreate, { props: { app: "app", model: "model" }, ...options });
        };

        scopedIt("lists an error for a field the form does not render, labelled from fieldDetails", () => {
            const wrapper = mountWithErrors({
                anyError: true,
                errors: { owner: { server: "This field is required." } },
            });
            const chores = wrapper.get('[data-slot="form-level-chores"]');
            expect(chores.findAll('[data-qa="form-validation-summary-field"]').map((f) => f.text())).toEqual(["Owner"]);
            expect(chores.get('[data-qa="form-validation-summary-title"]').text()).toBe(
                "Cannot save — 1 field needs attention",
            );
            expect(chores.text()).toContain("This field is required.");
        });

        scopedIt("shows no summary when every error belongs to a field that shows it", () => {
            const wrapper = mountWithErrors({
                anyError: true,
                errors: { name: { server: "This name is taken." } },
                labels: { name: "Name" },
                showsErrors: { name: true },
            });
            expect(wrapper.find('[data-qa="form-validation-summary"]').exists()).toBe(false);
        });

        scopedIt("lists a field that failed to render and still submits", async () => {
            const wrapper = mountWithErrors({
                renderErrored: true,
                renderFailures: { owner: { path: "owner", label: "Owner", error: new Error("widget blew up") } },
            });
            const chores = wrapper.get('[data-slot="form-level-chores"]');
            expect(chores.findAll('[data-qa="form-validation-summary-field"]').map((f) => f.text())).toEqual(["Owner"]);
            await wrapper.get("form").trigger("submit");
            expect(objectForm.submit).toHaveBeenCalledTimes(1);
        });

        scopedIt("leaves a form-level-chores override in place of the summary", () => {
            const wrapper = mountWithErrors(
                { anyError: true, errors: { owner: { server: "This field is required." } } },
                { slots: { "form-level-chores": "<span data-qa='custom-chores' />" } },
            );
            expect(wrapper.find('[data-qa="custom-chores"]').exists()).toBe(true);
            expect(wrapper.find('[data-qa="form-validation-summary"]').exists()).toBe(false);
        });
    });
});
