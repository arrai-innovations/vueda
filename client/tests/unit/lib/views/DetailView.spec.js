import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { ActionSetSymbol, FormContextSymbol } from "@vueda/utils/symbols.js";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, inject, reactive, ref } from "vue";

const assignReactiveObject = vi.fn();
const mockedUseObject = vi.fn();
vi.mock("@arrai-innovations/reactive-helpers", async (importOriginal) => ({
    ...(await importOriginal()),
    assignReactiveObject,
    loadingCombine: (a, b) => a || b,
    useObject: mockedUseObject,
}));

const ErrorDisplayStub = defineComponent({
    name: "ErrorDisplayStub",
    setup(_, { attrs }) {
        return () => h("div", { "data-qa": "error-display", ...attrs });
    },
});
const FormModelStub = defineComponent({
    name: "FormModelStub",
    props: ["app", "model", "view"],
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
const LinkModelViewStub = defineComponent({
    name: "LinkModelViewStub",
    props: { app: null, model: null, view: null, pk: null, label: null, button: Boolean, primary: Boolean },
    setup(props) {
        // Reports the default emphasis an enclosing ActionSet provides.
        const actionSetEmphasis = inject(ActionSetSymbol, null);
        return () =>
            h("div", {
                "data-qa": "link-model-view",
                "data-set-emphasis": actionSetEmphasis?.value,
                "data-primary": String(props.primary),
                "data-app": props.app,
                "data-model": props.model,
                "data-view": props.view,
                "data-pk": props.pk,
                "data-label": props.label,
                "data-button": String(props.button),
            });
    },
});
const PageActionsStub = defineComponent({
    name: "PageActionsStub",
    setup(_, { slots }) {
        return () => h("div", { "data-qa": "page-actions" }, slots.default ? slots.default() : null);
    },
});
const StickyBarStub = defineComponent({
    name: "StickyBarStub",
    setup(_, { slots }) {
        return () =>
            h("div", { "data-qa": "sticky-bar" }, [
                slots.default ? slots.default() : null,
                slots.primary ? slots.primary() : null,
                slots.secondary ? slots.secondary() : null,
            ]);
    },
});
const ButtonStub = defineComponent({
    name: "ButtonStub",
    props: ["form", "loading", "type", "tone", "emphasis"],
    setup(props, { slots }) {
        return () =>
            h(
                "button",
                {
                    "data-qa": "prime-button",
                    "data-form": props.form,
                    "data-loading": String(props.loading),
                    "data-emphasis": props.emphasis,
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

vi.mock("@vueda/display/error-display/ErrorDisplay.vue", () => ({ default: ErrorDisplayStub }));
vi.mock("@vueda/form/form-model/FormModel.vue", () => ({ default: FormModelStub }));
vi.mock("@vueda/navigation/link-model-view/LinkModelView.vue", () => ({ default: LinkModelViewStub }));
vi.mock("@vueda/shell/page-title/PageActions.vue", () => ({ default: PageActionsStub }));
vi.mock("@vueda/shell/sticky/StickyBar.vue", () => ({ default: StickyBarStub }));
vi.mock("@vueda/controls/button/Button.vue", () => ({ default: ButtonStub }));
vi.mock("@vueda/display/loading/LoadingSpinnerInline.vue", () => ({ default: FeedbackSpinnerStub }));

const filteredActions = reactive({ actions: [] });
vi.mock("@vueda/use/useFilteredActions.js", () => ({ useFilteredActions: () => filteredActions }));

const isActive = ref(true);
vi.mock("@vueda/use/useIsActive.js", () => ({ useIsActive: () => isActive }));

const modelConfig = reactive({
    loading: false,
    error: null,
    info: { pk: "id" },
    config: { verboseName: "Thing", fetchFields: [], actionDetails: {}, formProps: {} },
});
vi.mock("@vueda/use/useModelConfig.js", () => ({ useModelConfig: () => modelConfig }));

vi.mock("@vueda/use/useObject404.js", () => ({ useObject404: vi.fn() }));

describe("lib/views/DetailView.vue", () => {
    let DetailView, vue, instanceState;

    beforeEach(async () => {
        // The composables under test resolve their pinia stores during setup, so one has to exist.
        setActivePinia(createPinia());

        vue = await vi.importActual("vue");
        instanceState = vue.reactive({ loading: false, object: {}, relatedObjects: {}, calculatedObjects: {} });
        mockedUseObject.mockReturnValue({ state: instanceState });
        assignReactiveObject.mockClear();
        filteredActions.actions = [];
        DetailView = (await import("@vueda/views/DetailView.vue")).default;
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe("record name", () => {
        afterEach(() => {
            delete modelConfig.info.fields;
        });

        scopedIt("names the record from the fetched object's formatted name", async () => {
            modelConfig.info.fields = { formatted_name: { hidden: true } };
            instanceState.object = { id: "1", formatted_name: "Widget 42" };
            const wrapper = mountWithContext();
            expect(wrapper.find('[data-qa="record-name"]').text()).toBe("Widget 42");
        });

        scopedIt("shows a skeleton while the record loads", async () => {
            modelConfig.info.fields = { formatted_name: { hidden: true } };
            instanceState.object = null;
            instanceState.loading = true;
            const wrapper = mountWithContext();
            expect(wrapper.find('[data-qa="record-name-skeleton"]').exists()).toBe(true);
        });

        scopedIt("renders no heading for a model without a formatted name", async () => {
            instanceState.object = { id: "1" };
            const wrapper = mountWithContext();
            expect(wrapper.find('[data-qa="record-name"]').exists()).toBe(false);
            expect(wrapper.find('[data-qa="record-name-skeleton"]').exists()).toBe(false);
        });
    });

    function mountWithContext(options = {}) {
        const formContext = { state: vue.reactive({ values: {}, anyModified: false }) };
        const objectForm = { state: vue.reactive({ loading: false }), submit: vi.fn() };
        return mount(DetailView, {
            props: {
                modelValue: {},
                app: "app",
                model: "model",
                viewName: "read",
                pk: "1",
                objectForm,
                ...options.props,
            },
            attrs: options.attrs,
            slots: options.slots,
            global: { provide: { [FormContextSymbol]: formContext } },
        });
    }

    scopedIt("emits events on mount and populates form when loading complete", async () => {
        instanceState.object = { id: 5, available_actions: [] };
        instanceState.loading = false;
        const wrapper = mountWithContext();
        await vue.nextTick();
        expect(wrapper.emitted("object")).toBeTruthy();
        expect(wrapper.emitted("loading")).toBeTruthy();
        expect(wrapper.emitted("form-context")).toBeTruthy();
        expect(assignReactiveObject).toHaveBeenCalledTimes(1);
    });

    scopedIt("renders actions and transitions", async () => {
        filteredActions.actions = ["activate", "update", "destroy", "read"];
        modelConfig.config.actionDetails = {
            activate: { detail: true },
            update: { detail: false },
            destroy: { detail: false },
            read: { detail: true },
        };
        instanceState.object = {
            available_actions: ["activate", "update", "destroy", "read"],
            valid_transitions: [
                { name: "complete", code: "complete" },
                { name: "approve", code: "approve" },
            ],
        };
        const wrapper = mountWithContext();
        await vue.nextTick();
        const views = wrapper.findAll('[data-qa="link-model-view"]').map((n) => n.attributes("data-view"));
        expect(views.sort()).toEqual(["activate", "approve", "complete", "destroy", "read", "update"].sort());
    });

    scopedIt("labels the detail action bar buttons in sentence case", async () => {
        filteredActions.actions = ["send_reminder_email", "history_list"];
        modelConfig.config.actionDetails = { send_reminder_email: { detail: true }, history_list: { detail: true } };
        instanceState.object = { available_actions: ["send_reminder_email", "history_list"] };
        const wrapper = mountWithContext();
        await vue.nextTick();
        const labels = wrapper
            .findAll('[data-qa="link-model-view"]')
            .map((n) => [n.attributes("data-view"), n.attributes("data-label")]);
        expect(labels).toEqual(
            expect.arrayContaining([
                ["send_reminder_email", "Send reminder email"],
                ["history_list", "History list"],
            ]),
        );
    });

    scopedIt("renders page-title actions as buttons", async () => {
        filteredActions.actions = ["create", "list"];
        modelConfig.config.actionDetails = { create: { detail: false }, list: { detail: false } };
        instanceState.object = { available_actions: [] };
        const wrapper = mountWithContext();
        await vue.nextTick();
        const links = wrapper.get('[data-qa="page-actions"]').findAll('[data-qa="link-model-view"]');
        expect(links.map((n) => [n.attributes("data-view"), n.attributes("data-button")])).toEqual([
            ["create", "true"],
            ["list", "true"],
        ]);
    });

    describe("action emphasis", () => {
        const configureDetailActions = (names) => {
            filteredActions.actions = names;
            modelConfig.config.actionDetails = Object.fromEntries(names.map((name) => [name, { detail: true }]));
            instanceState.object = { available_actions: names };
        };
        const setEmphasisByView = (wrapper) =>
            Object.fromEntries(
                wrapper
                    .get('[data-qa="sticky-bar"]')
                    .findAll('[data-qa="link-model-view"]')
                    .map((n) => [n.attributes("data-view"), n.attributes("data-set-emphasis")]),
            );

        scopedIt("renders sticky bar actions as neutral fills beside a promoted action", async () => {
            configureDetailActions(["update", "activate"]);
            const wrapper = mountWithContext();
            await vue.nextTick();
            const bar = wrapper.get('[data-qa="sticky-bar"]');
            expect(bar.get('[data-view="update"]').attributes("data-primary")).toBe("true");
            expect(setEmphasisByView(wrapper).activate).toBe("fill");
        });

        scopedIt("renders sticky bar actions as neutral outlines without a primary action", async () => {
            configureDetailActions(["activate"]);
            const wrapper = mountWithContext();
            await vue.nextTick();
            expect(setEmphasisByView(wrapper)).toEqual({ activate: "outline" });
        });

        scopedIt("treats the update submit button as the sticky bar's primary action", async () => {
            configureDetailActions(["activate"]);
            const wrapper = mountWithContext({ props: { viewName: "update" } });
            await vue.nextTick();
            const submit = wrapper.get('[data-qa="update-action-button"] [data-qa="prime-button"]');
            expect(submit.attributes("data-emphasis")).toBe("fill");
            expect(setEmphasisByView(wrapper)).toEqual({ activate: "fill" });
        });

        scopedIt("renders page-title actions as neutral outlines", async () => {
            filteredActions.actions = ["create"];
            modelConfig.config.actionDetails = { create: { detail: false } };
            instanceState.object = { available_actions: [] };
            const wrapper = mountWithContext();
            await vue.nextTick();
            const create = wrapper.get('[data-qa="page-actions"] [data-view="create"]');
            expect(create.attributes("data-set-emphasis")).toBe("outline");
        });

        scopedIt("passes the resolved emphasis to action and targetless slots", async () => {
            configureDetailActions(["update", "activate"]);
            filteredActions.actions = ["update", "activate", "create"];
            modelConfig.config.actionDetails.create = { detail: false };
            const slot = (name) =>
                `<template #${name}="{ view, emphasis }"><span data-qa="slot-button" :data-view="view" :data-emphasis="emphasis" /></template>`;
            const wrapper = mountWithContext({
                slots: {
                    "targetless-action-button": slot("targetless-action-button"),
                    "action-button": slot("action-button"),
                },
            });
            await vue.nextTick();
            const emphasisByView = Object.fromEntries(
                wrapper
                    .findAll('[data-qa="slot-button"]')
                    .map((node) => [node.attributes("data-view"), node.attributes("data-emphasis")]),
            );
            expect(emphasisByView).toEqual({ create: "outline", update: "fill", activate: "fill" });
        });

        scopedIt("passes primary to the action-button slot for the promoted action", async () => {
            configureDetailActions(["update", "activate"]);
            const wrapper = mountWithContext({
                slots: {
                    "action-button": `<template #action-button="{ view, primary }"><span data-qa="slot-button" :data-view="view" :data-primary="String(primary)" /></template>`,
                },
            });
            await vue.nextTick();
            const primaryByView = Object.fromEntries(
                wrapper
                    .get('[data-qa="sticky-bar"]')
                    .findAll('[data-qa="slot-button"]')
                    .map((node) => [node.attributes("data-view"), node.attributes("data-primary")]),
            );
            expect(primaryByView).toEqual({ update: "true", activate: "false" });
        });
    });

    describe("form lock", () => {
        for (const source of ["save", "retrieval"]) {
            scopedIt(`locks the form and the submit button during a ${source}`, async () => {
                const objectForm = { state: vue.reactive({ loading: false }), submit: vi.fn() };
                const wrapper = mountWithContext({ props: { viewName: "update", objectForm } });
                const button = wrapper.get('[data-qa="update-action-button"] [data-qa="prime-button"]');
                expect(wrapper.get("form").attributes("aria-busy")).toBeUndefined();
                expect(button.attributes("disabled")).toBeUndefined();

                (source === "save" ? objectForm.state : instanceState).loading = true;
                await vue.nextTick();
                expect(wrapper.get("form").attributes()).toHaveProperty("inert");
                expect(wrapper.get("form").attributes("aria-busy")).toBe("true");
                expect(button.attributes("disabled")).toBeDefined();
            });
        }

        scopedIt("passes loading for the save and formLocked for the lock to the submit-button slot", async () => {
            const objectForm = { state: vue.reactive({ loading: false }), submit: vi.fn() };
            const wrapper = mountWithContext({
                props: { viewName: "update", objectForm },
                slots: {
                    "submit-button": `<template #submit-button="{ loading, formLocked }">
                        <i data-qa="states">{{ !!loading }} {{ !!formLocked }}</i>
                    </template>`,
                },
            });
            const states = () => wrapper.get('[data-qa="states"]').text();
            expect(states()).toBe("false false");
            instanceState.loading = true;
            await vue.nextTick();
            expect(states()).toBe("false true");
            instanceState.loading = false;
            objectForm.state.loading = true;
            await vue.nextTick();
            expect(states()).toBe("true true");
        });
    });

    describe("Submit button", () => {
        scopedIt("labels the default update button Update and targets the form", () => {
            const wrapper = mountWithContext({ props: { viewName: "update" } });
            const button = wrapper.get('[data-qa="update-action-button"] [data-qa="prime-button"]');
            expect(button.text()).toBe("Update");
            expect(button.attributes("data-type")).toBe("submit");
            expect(button.attributes("data-form")).toBe("app-model-1-update");
        });

        scopedIt("passes the Update label to the submit-button slot", () => {
            const wrapper = mountWithContext({
                props: { viewName: "update" },
                slots: {
                    "submit-button": `<template #submit-button="{ label, type }">
                        <button data-qa="custom-submit" :type="type">{{ label }}</button>
                    </template>`,
                },
            });
            expect(wrapper.get('[data-qa="custom-submit"]').text()).toBe("Update");
        });

        scopedIt("renders custom text from a submit-button slot override", () => {
            const wrapper = mountWithContext({
                props: { viewName: "update" },
                slots: { "submit-button": `<button data-qa="custom-submit" type="submit">Save order</button>` },
            });
            expect(wrapper.get('[data-qa="custom-submit"]').text()).toBe("Save order");
        });

        scopedIt("renders no submit button outside update mode", () => {
            const wrapper = mountWithContext();
            expect(wrapper.find('[data-qa="read-action-button"] [data-qa="prime-button"]').exists()).toBe(false);
        });

        scopedIt("keeps the Update button separate from a Submit workflow transition", async () => {
            instanceState.object = {
                available_actions: [],
                valid_transitions: [{ name: "Submit for approval", code: "submit_for_approval" }],
            };
            const wrapper = mountWithContext({ props: { viewName: "update" } });
            await vue.nextTick();
            const buttons = wrapper.get('[data-qa="update-action-button"]');
            expect(buttons.get('[data-qa="prime-button"]').text()).toBe("Update");
            const transition = buttons.get('[data-qa="link-model-view"]');
            expect(transition.attributes("data-view")).toBe("submit_for_approval");
            expect(transition.attributes("data-label")).toBe("Submit for approval");
        });

        scopedIt("labels a transition button with the transition's display name", async () => {
            instanceState.object = {
                available_actions: [],
                valid_transitions: [{ name: "Re-open", code: "re_open" }],
            };
            const wrapper = mountWithContext({ props: { viewName: "update" } });
            await vue.nextTick();
            const transition = wrapper.get('[data-qa="update-action-button"] [data-qa="link-model-view"]');
            expect(transition.attributes("data-view")).toBe("re_open");
            expect(transition.attributes("data-label")).toBe("Re-open");
        });

        scopedIt("labels a transition button with its code when the transition has no display name", async () => {
            instanceState.object = { available_actions: [], valid_transitions: [{ code: "re_open" }] };
            const wrapper = mountWithContext({ props: { viewName: "update" } });
            await vue.nextTick();
            const transition = wrapper.get('[data-qa="update-action-button"] [data-qa="link-model-view"]');
            expect(transition.attributes("data-label")).toBe("Re open");
        });
    });

    scopedIt("sets form id and forwards attrs", () => {
        const wrapper = mountWithContext({ attrs: { foo: "bar" } });
        const form = wrapper.get("form");
        expect(form.attributes("id")).toBe("app-model-1-read");
        expect(form.attributes("foo")).toBe("bar");
    });

    scopedIt("applies the body gutter and merges a themeOverride body class", () => {
        const wrapper = mountWithContext({
            props: { themeOverride: { DetailView: { body: { class: "my-body-class" } } } },
        });
        const body = wrapper.find('[data-qa="read-form"]');
        expect(body.classes()).toEqual(expect.arrayContaining(["px-5", "py-5", "my-body-class"]));
    });
});
