import { setObjectCrud } from "@arrai-innovations/reactive-helpers";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FieldSetStackedInline from "@vueda/form/field-set/FieldSetStackedInline.vue";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import FormField from "@vueda/form/form-model/FormField.vue";
import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";
import { useForm } from "@vueda/use/useForm.js";
import { useFormLock } from "@vueda/use/useFormLock.js";
import { useLookupContext } from "@vueda/use/useLookupContext.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
import { ConfirmationRequiredError, ServerFeedbackError } from "@vueda/utils/errors.js";
import { recordSubmittedRows } from "@vueda/utils/submittedPaths.js";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import ActionForm from "@vueda/views/ActionForm.vue";
import ModelActionForm from "@vueda/views/ModelActionForm.vue";
import ViewCreate from "@vueda/views/ViewCreate.vue";
import ViewUpdate from "@vueda/views/ViewUpdate.vue";
import WidgetCombobox from "@vueda/widgets/WidgetCombobox.vue";
import WidgetDateField from "@vueda/widgets/WidgetDateField.vue";
import WidgetDecimalInput from "@vueda/widgets/WidgetDecimalInput.vue";
import WidgetHtml from "@vueda/widgets/WidgetHtml.vue";
import WidgetNumberInput from "@vueda/widgets/WidgetNumberInput.vue";
import WidgetSelectDropdown from "@vueda/widgets/WidgetSelectDropdown.vue";
import WidgetTagsInput from "@vueda/widgets/WidgetTagsInput.vue";
import WidgetTextInput from "@vueda/widgets/WidgetTextInput.vue";
import cloneDeep from "lodash-es/cloneDeep.js";
import { createPinia, setActivePinia } from "pinia";
import { PopoverContent, PopoverRoot, PopoverTrigger } from "reka-ui";
import { userEvent } from "vitest/browser";
import { Teleport, defineComponent, h, inject, provide, reactive, ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

// Keep the real views, forms, inlines, widgets, and object requests. Only model metadata and the CRUD transport are
// isolated.
const { fetchModelInfo, modelInfos } = vi.hoisted(() => ({ fetchModelInfo: vi.fn(), modelInfos: {} }));
vi.mock("@vueda/stores/storeModelInfo.js", () => ({ storeModelInfo: () => ({ fetchModelInfo, infos: modelInfos }) }));
vi.mock("@vueda/use/useModelConfig.js", async (importOriginal) => ({
    ...(await importOriginal()),
    useModelConfig: vi.fn(),
}));
vi.mock("@vueda/use/useFilteredActions.js", async (importOriginal) => ({
    ...(await importOriginal()),
    useFilteredActions: () => ({ actions: [] }),
}));
vi.mock("@vueda/use/useIsActive.js", async (importOriginal) => {
    const { ref } = await import("vue");
    return { ...(await importOriginal()), useIsActive: () => ref(true) };
});
vi.mock("@vueda/use/useObject404.js", async (importOriginal) => ({
    ...(await importOriginal()),
    useObject404: () => {},
}));
vi.mock("@vueda/use/useLeaveUnload.js", () => ({ useLeaveUnload: () => {} }));

// A failing test still unmounts, so its form never leaks into the next test.
enableAutoUnmount(afterEach);

/** A promise that the test settles. */
const deferred = () => {
    let resolve, reject;
    const promise = new Promise((_resolve, _reject) => {
        resolve = _resolve;
        reject = _reject;
    });
    return { promise, resolve, reject };
};

/** Lets the browser move focus off a control that became inert, which it does with its next rendered frame. */
const settle = async () => {
    await flushPromises();
    await new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve)));
    await flushPromises();
};

const mountWithRouter = async (component, routes = [{ path: "/", component: { template: "<div />" } }]) => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const router = createRouter({ history: createMemoryHistory(), routes });
    await router.push("/");
    const wrapper = mount(component, { attachTo: document.body, global: { plugins: [pinia, router] } });
    return { wrapper, router };
};

const charField = { label: "Name", many: false, readOnly: false, required: false, typeSerializer: "CharField" };
const idField = { ...charField, label: "ID", readOnly: true, typeSerializer: "IntegerField", pk: true };
const orderInfo = {
    appLabel: "sales",
    model: "order",
    verboseName: "order",
    verboseNamePlural: "orders",
    pk: "id",
    fields: {
        id: idField,
        name: charField,
        lines: { label: "Lines", many: true, readOnly: false, required: false, typeSerializer: "ManyRelatedField" },
    },
    actions: [
        { name: "retrieve", detail: true, bulk: false, methodNames: ["get"], parameters: ["pk"] },
        { name: "update", detail: true, bulk: false, methodNames: ["put"], parameters: ["pk"] },
    ],
    expand: [
        {
            name: "lines",
            readOnly: false,
            many: true,
            appLabel: "sales",
            model: "line",
            f: { id: idField, name: charField },
        },
    ],
};

/**
 * Mounts the real update view beside controls that belong to the page. The test settles each save, and each
 * retrieval after the first one.
 */
async function renderUpdate({
    lines = [{ id: 10, name: "First line" }],
    inline = FieldSetTabularInline,
    orderSaved = (saved) => saved,
    viewProps = {},
    ready = () => document.querySelector('input[name="lines[0].name"]'),
} = {}) {
    let record = { id: 1, name: "Order", lines };
    const saves = [];
    const retrievals = [];
    let loaded = false;
    let formContext;
    setObjectCrud({
        retrieve: async () => {
            if (loaded) {
                const retrieval = deferred();
                retrievals.push(retrieval);
                await retrieval.promise;
            }
            loaded = true;
            return cloneDeep(record);
        },
        update: async ({ object }) => {
            const save = deferred();
            saves.push({ ...save, body: cloneDeep(object) });
            await save.promise;
            record = {
                ...cloneDeep(object),
                lines: orderSaved(object.lines.map((line, index) => ({ id: 100 + index, ...cloneDeep(line) }))),
            };
            return cloneDeep(record);
        },
    });

    fetchModelInfo.mockResolvedValue(orderInfo);
    setActivePinia(createPinia());
    const store = storeModelConfig();
    store.setConfig({ app: "sales", model: "order" }, { expand: ["lines"], fields: ["name", "lines"] });
    const config = await store.getConfig({ app: "sales", model: "order", view: "update" });
    useModelConfig.mockReturnValue(reactive({ info: { pk: "id" }, config, loading: false }));

    const { wrapper } = await mountWithRouter(
        defineComponent({
            setup: () => () =>
                h("div", [
                    h("button", { "data-qa": "page-button" }, "Page button"),
                    h(PopoverRoot, null, () => [
                        h(PopoverTrigger, { "data-qa": "page-popover" }, () => "Page popover"),
                        h(PopoverContent, null, () => "Popover"),
                    ]),
                    h(ViewUpdate, {
                        app: "sales",
                        model: "order",
                        pk: "1",
                        redirectAfter: null,
                        onFormContext: (context) => (formContext = context),
                        fieldComponents: { lines: () => inline },
                        fieldProps: { lines: { hidable: false } },
                        ...viewProps,
                    }),
                ]),
        }),
    );
    const input = (name) => document.querySelector(`input[name="${name}"]`);
    // Field widgets load as async components.
    await vi.waitFor(() => expect(ready()).not.toBeNull(), { timeout: 5000 });
    const form = wrapper.get("form").element;
    const formButton = (label) => [...form.querySelectorAll("button")].find((el) => el.textContent.trim() === label);
    return {
        form,
        input,
        formButton,
        submitButton: () => document.querySelector('[data-qa="update-action-buttons"] button[type="submit"]'),
        saves,
        retrievals,
        submitting: () => formContext.state.submitting,
        /** Types into a field and submits with Enter. */
        async editAndSubmit(name, text) {
            await userEvent.click(input(name));
            await userEvent.keyboard(`{End}${text}{Enter}`);
            await settle();
        },
        async finishSave() {
            saves.at(-1).resolve();
            await settle();
        },
        async finishRetrieval() {
            retrievals.at(-1).resolve();
            await settle();
        },
    };
}

describe("lib/use/useFormLock.js", () => {
    describe("ViewUpdate", () => {
        it("blocks typing, clicking, row buttons, and a second submit while an update runs", async () => {
            const view = await renderUpdate();
            await userEvent.click(view.formButton("Create"));
            await vi.waitFor(() => expect(view.input("lines[1].name")).not.toBeNull());
            await view.editAndSubmit("lines[1].name", "Added");
            expect(view.saves).toHaveLength(1);
            expect(view.form.getAttribute("aria-busy")).toBe("true");
            expect(view.submitButton().disabled).toBe(true);

            await userEvent.keyboard("typed{Enter}");
            // `force` sends the pointer event at the control's position, as a user's click does.
            await userEvent.click(view.input("name"), { force: true });
            await userEvent.keyboard("typed{Enter}");
            await userEvent.click(view.formButton("Create"), { force: true });
            await userEvent.click(view.formButton("Delete"), { force: true });
            await settle();

            expect(view.saves).toHaveLength(1);
            expect(view.input("name").value).toBe("Order");
            expect(view.input("lines[1].name").value).toBe("Added");
            expect(view.input("lines[2].name")).toBeNull();
        });

        it("stays locked until the saved record is back in the form, then returns focus to the new row", async () => {
            const view = await renderUpdate();
            await userEvent.click(view.formButton("Create"));
            await vi.waitFor(() => expect(view.input("lines[1].name")).not.toBeNull());
            await view.editAndSubmit("lines[1].name", "Added");
            const submittedInput = view.input("lines[1].name");

            expect(view.submitting()).toBe(true);
            await view.finishSave();
            expect(view.submitting()).toBe(false);
            expect(view.retrievals).toHaveLength(1);
            expect(view.form.inert).toBe(true);
            expect(view.submitButton().disabled).toBe(true);
            await userEvent.keyboard("lost");

            await view.finishRetrieval();
            expect(view.form.inert).toBe(false);
            expect(view.submitButton().disabled).toBe(false);
            // The saved row has a primary key, so the grid renders it as a new row.
            expect(submittedInput.isConnected).toBe(false);
            expect(document.activeElement).toBe(view.input("lines[1].name"));
            await userEvent.keyboard("{End} kept");
            expect(view.input("lines[1].name").value).toBe("Added kept");
        });

        for (const [name, inline] of [
            ["tabular", FieldSetTabularInline],
            ["stacked", FieldSetStackedInline],
        ]) {
            const savedLines = [
                { id: 10, name: "First" },
                { id: 11, name: "Second" },
                { id: 12, name: "Third" },
            ];

            it(`returns focus to a saved ${name} row that moved up when the save deleted a row above it`, async () => {
                const view = await renderUpdate({ inline, lines: savedLines });
                await userEvent.click(view.form.querySelector('[role="checkbox"]'));
                await view.editAndSubmit("lines[1].name", " edited");
                await view.finishSave();
                await view.finishRetrieval();
                expect(view.input("lines[2].name")).toBeNull();
                expect(document.activeElement).toBe(view.input("lines[0].name"));
                expect(document.activeElement.value).toBe("Second edited");

                // Nothing moves in the next save, so focus stays on the same row.
                await view.editAndSubmit("lines[0].name", " again");
                expect(view.saves[1].body.lines.map((line) => line.id)).toEqual([11, 12]);
                await view.finishSave();
                await view.finishRetrieval();
                expect(document.activeElement.value).toBe("Second edited again");
            });

            it(`returns focus to a new ${name} row that moved up when the save deleted a row above it`, async () => {
                const view = await renderUpdate({ inline, lines: savedLines.slice(0, 1) });
                for (const [index, text] of [
                    [1, "New A"],
                    [2, "New B"],
                ]) {
                    await userEvent.click(view.formButton("Create"));
                    await vi.waitFor(() => expect(view.input(`lines[${index}].name`)).not.toBeNull());
                    await userEvent.click(view.input(`lines[${index}].name`));
                    await userEvent.keyboard(text);
                }
                await userEvent.click(view.form.querySelector('[role="checkbox"]'));
                await view.editAndSubmit("lines[1].name", "!");
                await view.finishSave();
                await view.finishRetrieval();
                expect(document.activeElement).toBe(view.input("lines[0].name"));
                expect(document.activeElement.value).toBe("New A!");
            });

            it(`returns focus to a saved ${name} row that the server moved`, async () => {
                const view = await renderUpdate({ inline, lines: savedLines, orderSaved: (saved) => saved.reverse() });
                await view.editAndSubmit("lines[0].name", " edited");
                await view.finishSave();
                await view.finishRetrieval();
                expect(document.activeElement).toBe(view.input("lines[2].name"));
                expect(document.activeElement.value).toBe("First edited");
            });
        }

        for (const { name, widget, selector, saved, typed, more, kept } of [
            {
                name: "number input",
                widget: WidgetNumberInput,
                selector: '[data-qa="widget-number-input"]',
                saved: "1",
                typed: "57{Enter}",
                more: "{End}8{Enter}",
                kept: "578",
            },
            {
                name: "tags input",
                widget: WidgetTagsInput,
                selector: '[data-qa="widget-tags-input"] input:not([aria-hidden])',
                saved: ["first"],
                // The first Enter adds the tag. The second submits the form.
                typed: "urgent{Enter}{Enter}",
                more: "fragile{Enter}{Enter}",
                kept: ["urgent", "fragile"],
            },
        ]) {
            it(`returns focus to the entry of a ${name} in a new row, past the widget's buttons`, async () => {
                const view = await renderUpdate({
                    lines: [{ id: 10, name: saved }],
                    viewProps: { widgetComponents: { "lines.name": () => widget } },
                    ready: () => document.querySelector(selector),
                });
                const entries = () => view.form.querySelectorAll(selector);
                await userEvent.click(view.formButton("Create"));
                await vi.waitFor(() => expect(entries()).toHaveLength(2));
                const submittedEntry = entries()[1];
                await userEvent.click(submittedEntry);
                await userEvent.keyboard(typed);
                await settle();
                await view.finishSave();
                await view.finishRetrieval();
                expect(submittedEntry.isConnected).toBe(false);
                expect(document.activeElement).toBe(entries()[1]);

                await userEvent.keyboard(more);
                await settle();
                expect(view.saves).toHaveLength(2);
                expect(view.saves[1].body.lines[1].name).toEqual(kept);
            });
        }

        it("returns focus to the same row after a retrieval that follows a finished save", async () => {
            const viewProps = reactive({ fetchFields: ["id", "name", "lines"] });
            const view = await renderUpdate({
                lines: [
                    { id: 10, name: "First" },
                    { id: 11, name: "Second" },
                ],
                viewProps,
            });
            await userEvent.click(view.form.querySelector('[role="checkbox"]'));
            await view.editAndSubmit("lines[1].name", " edited");
            await view.finishSave();
            await view.finishRetrieval();
            expect(document.activeElement).toBe(view.input("lines[0].name"));

            // The rows already moved to their saved places, so the next retrieval moves nothing.
            viewProps.fetchFields = ["id", "lines", "name", "formatted_name"];
            await settle();
            expect(view.retrievals).toHaveLength(2);
            expect(view.form.inert).toBe(true);
            await view.finishRetrieval();
            expect(document.activeElement).toBe(view.input("lines[0].name"));
            expect(document.activeElement.value).toBe("Second edited");
        });

        it("fades the form only when the save takes longer than a moment", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("name", " edited");
            expect(view.form.inert).toBe(true);
            expect(getComputedStyle(view.form).opacity).toBe("1");
            await vi.waitFor(() => expect(Number(getComputedStyle(view.form).opacity)).toBeLessThan(1));
            await view.finishSave();
            await view.finishRetrieval();
            await vi.waitFor(() => expect(getComputedStyle(view.form).opacity).toBe("1"));
        });

        it("ends the save's lock when the view moves to another record", async () => {
            const viewProps = reactive({ pk: "1" });
            const view = await renderUpdate({ viewProps });
            await view.editAndSubmit("name", " edited");
            expect(view.submitting()).toBe(true);

            viewProps.pk = "2";
            await settle();
            expect(view.submitting()).toBe(false);
            // The view retrieves the other record, which keeps the form locked.
            expect(view.retrievals).toHaveLength(1);
            expect(view.form.inert).toBe(true);
            await view.finishRetrieval();
            expect(view.form.inert).toBe(false);
            expect(view.submitButton().disabled).toBe(false);

            // The first record's save settles late and changes nothing.
            await view.finishSave();
            expect(view.form.inert).toBe(false);
            expect(view.submitting()).toBe(false);
        });

        it("returns focus to the submit button that started the save", async () => {
            const view = await renderUpdate();
            await userEvent.click(view.input("name"));
            await userEvent.keyboard("{End} edited");
            await userEvent.click(view.submitButton());
            await settle();
            await view.finishSave();
            await view.finishRetrieval();
            expect(document.activeElement).toBe(view.submitButton());
        });

        it("returns focus with the field's server error after a rejected save", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("lines[0].name", " edited");
            view.saves[0].reject(
                new ServerFeedbackError("Invalid", { errors: { "lines[0].name": ["Choose another name."] } }),
            );
            await settle();
            expect(view.form.inert).toBe(false);
            expect(document.activeElement).toBe(view.input("lines[0].name"));
            expect(view.form.textContent).toContain("Choose another name.");
            await userEvent.keyboard("{End}!");
            expect(view.input("lines[0].name").value).toBe("First line edited!");
        });

        it("unlocks after a save that fails without field errors", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("name", " edited");
            expect(view.submitting()).toBe(true);
            view.saves[0].reject(new Error("Server unavailable"));
            await settle();
            expect(view.submitting()).toBe(false);
            expect(view.form.inert).toBe(false);
            expect(document.activeElement).toBe(view.input("name"));
        });

        it("tells a widget in an inline row when the save starts and ends", async () => {
            const SubmittingWidget = defineComponent({
                setup() {
                    const formContext = inject(FormContextSymbol);
                    return () => h("output", formContext.state.submitting ? "uploading" : "idle");
                },
            });
            const view = await renderUpdate({
                viewProps: { widgetComponents: { "lines.name": () => SubmittingWidget } },
                ready: () => document.querySelector("output"),
            });
            const status = () => view.form.querySelector("output").textContent;
            expect(status()).toBe("idle");
            await view.editAndSubmit("name", " edited");
            expect(status()).toBe("uploading");
            await view.finishSave();
            // The form stays locked for the retrieval, but nothing uploads then.
            expect(view.form.inert).toBe(true);
            expect(status()).toBe("idle");
            await view.finishRetrieval();
            expect(status()).toBe("idle");
        });

        it("unlocks after a submit that changes nothing", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("name", "");
            expect(view.saves).toHaveLength(0);
            expect(view.form.inert).toBe(false);
            expect(view.submitting()).toBe(false);
            expect(document.activeElement).toBe(view.input("name"));
        });

        it("unlocks after a submission hook throws", async () => {
            const redirectAfter = vi.fn(() => {
                throw new Error("Redirect failed");
            });
            const view = await renderUpdate({ viewProps: { redirectAfter } });
            await view.editAndSubmit("name", " edited");
            await view.finishSave();
            expect(redirectAfter).toHaveBeenCalledOnce();
            expect(view.submitting()).toBe(false);
            await view.finishRetrieval();
            expect(view.form.inert).toBe(false);
            expect(document.activeElement).toBe(view.input("name"));
        });

        it("shows errors on the right rows when a row marked for deletion is left out of the body", async () => {
            const view = await renderUpdate({
                lines: [
                    { id: 10, name: "First" },
                    { id: 11, name: "Second" },
                ],
            });
            await userEvent.click(view.form.querySelector('[role="checkbox"]'));
            await view.editAndSubmit("lines[1].name", " edited");
            expect(view.saves[0].body.lines).toEqual([{ id: 11, name: "Second edited" }]);
            view.saves[0].reject(new ServerFeedbackError("Invalid", { errors: { "lines[0].name": ["Taken."] } }));
            await settle();
            const invalid = [...view.form.querySelectorAll('input[aria-invalid="true"]')].map((el) => el.name);
            expect(invalid).toEqual(["lines[1].name"]);
            expect(document.activeElement).toBe(view.input("lines[1].name"));
        });

        const warning = () => new ConfirmationRequiredError({ digest: "d1", warnings: { name: ["Check the name."] } });

        it("stays locked behind the confirmation dialog and unlocks when the user cancels", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("name", " edited");
            view.saves[0].reject(warning());
            await settle();
            expect(view.form.inert).toBe(true);
            expect(view.submitting()).toBe(true);
            await userEvent.click(document.querySelector('[data-qa="form-confirm-cancel"]'));
            await vi.waitFor(() => expect(document.querySelector('[data-qa="form-confirm-dialog"]')).toBeNull());
            await settle();
            expect(view.form.inert).toBe(false);
            expect(document.activeElement).toBe(view.input("name"));
            expect(view.submitting()).toBe(false);
            expect(view.form.textContent).toContain("Check the name.");
            expect(view.saves).toHaveLength(1);
        });

        it("stays locked until a confirmed retry ends", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("name", " edited");
            view.saves[0].reject(warning());
            await settle();
            await userEvent.click(document.querySelector('[data-qa="form-confirm-action"]'));
            await vi.waitFor(() => expect(view.saves).toHaveLength(2));
            await vi.waitFor(() => expect(document.querySelector('[data-qa="form-confirm-dialog"]')).toBeNull());
            expect(view.form.inert).toBe(true);
            await view.finishSave();
            await view.finishRetrieval();
            expect(view.form.inert).toBe(false);
            expect(document.activeElement).toBe(view.input("name"));
        });

        it("leaves focus on a page button that the user clicked during the save", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("name", " edited");
            const button = document.querySelector('[data-qa="page-button"]');
            await userEvent.click(button);
            await view.finishSave();
            await view.finishRetrieval();
            expect(document.activeElement).toBe(button);
        });

        it("leaves focus on the trigger of a popover that the user closed during the save", async () => {
            const view = await renderUpdate();
            await view.editAndSubmit("name", " edited");
            const trigger = document.querySelector('[data-qa="page-popover"]');
            await userEvent.click(trigger);
            await vi.waitFor(() => expect(trigger.dataset.state).toBe("open"));
            await userEvent.click(trigger);
            await vi.waitFor(() => expect(trigger.dataset.state).toBe("closed"));
            await settle();
            expect(document.activeElement).toBe(trigger);
            await view.finishSave();
            await view.finishRetrieval();
            expect(document.activeElement).toBe(trigger);
        });
    });

    describe("ViewCreate", () => {
        it("locks while the create runs, then unlocks with the field's server error", async () => {
            const save = deferred();
            const create = vi.fn(() => save.promise);
            setObjectCrud({ create });
            fetchModelInfo.mockResolvedValue(orderInfo);
            modelInfos["sales.order"] = orderInfo;
            setActivePinia(createPinia());
            const store = storeModelConfig();
            store.setConfig({ app: "sales", model: "order" }, { fields: ["name"] });
            const config = await store.getConfig({ app: "sales", model: "order", view: "create" });
            useModelConfig.mockReturnValue(reactive({ info: orderInfo, config, loading: false }));
            const { wrapper } = await mountWithRouter(
                defineComponent({
                    setup: () => () => h(ViewCreate, { app: "sales", model: "order", redirectAfter: null }),
                }),
            );
            const form = wrapper.get("form").element;
            const input = await vi.waitFor(() => wrapper.get('input[name="name"]').element, { timeout: 5000 });
            const submit = document.querySelector('[data-qa="create-action-buttons"] button[type="submit"]');
            await userEvent.click(input);
            await userEvent.keyboard("New order{Enter}");
            await settle();
            expect(form.inert).toBe(true);
            expect(submit.disabled).toBe(true);
            await userEvent.keyboard("typed{Enter}");
            expect(input.value).toBe("New order");
            expect(create).toHaveBeenCalledOnce();

            save.reject(new ServerFeedbackError("Invalid", { errors: { name: ["Choose another name."] } }));
            await settle();
            expect(form.inert).toBe(false);
            expect(submit.disabled).toBe(false);
            expect(document.activeElement).toBe(input);
            expect(form.textContent).toContain("Choose another name.");
        });
    });

    describe("ActionForm", () => {
        const renderAction = async ({ widget = WidgetTextInput, initialValues = { note: "" }, ...props }, routes) => {
            const rendered = await mountWithRouter(
                defineComponent({
                    setup() {
                        useLookupContext();
                        provide(FormContextSymbol, useForm(reactive({ initialValues })));
                        return () =>
                            h(
                                ActionForm,
                                { hasInput: true, ...props },
                                {
                                    "action-form-inner": () =>
                                        h(FormField, { name: "note", label: "Note" }, () => h(widget)),
                                },
                            );
                    },
                }),
                routes,
            );
            return { ...rendered, form: rendered.wrapper.get("form").element };
        };

        it("unlocks when a navigation guard blocks the router.push that redirectTo returns", async () => {
            const action = deferred();
            const redirectTo = vi.fn();
            const { router, form } = await renderAction({ runAction: () => action.promise, redirectTo }, [
                { path: "/", component: { template: "<div />" } },
                { path: "/done", component: { template: "<div />" } },
            ]);
            router.beforeEach((to) => to.path !== "/done");
            redirectTo.mockImplementation(() => router.push("/done"));
            const input = form.querySelector("input");
            await userEvent.click(input);
            await userEvent.keyboard("Ready{Enter}");
            await settle();
            expect(form.inert).toBe(true);
            action.resolve({});
            await settle();
            expect(redirectTo).toHaveBeenCalledOnce();
            expect(form.inert).toBe(false);
            expect(document.activeElement).toBe(input);
        });

        it("unlocks when the action fails", async () => {
            const action = deferred();
            const { form } = await renderAction({ runAction: () => action.promise });
            const input = form.querySelector("input");
            await userEvent.click(input);
            await userEvent.keyboard("Ready{Enter}");
            await settle();
            expect(form.inert).toBe(true);
            action.reject(new ServerFeedbackError("Invalid", { errors: { note: ["Choose another note."] } }));
            await settle();
            expect(form.inert).toBe(false);
            expect(document.activeElement).toBe(input);
            expect(form.textContent).toContain("Choose another note.");
        });

        it("stays locked behind the confirmation dialog and unlocks when the user cancels", async () => {
            const action = deferred();
            const runAction = vi.fn(() => action.promise);
            const { form } = await renderAction({ runAction });
            const input = form.querySelector("input");
            await userEvent.click(input);
            await userEvent.keyboard("Ready{Enter}");
            await settle();
            action.reject(new ConfirmationRequiredError({ digest: "d1", warnings: { note: ["Check the note."] } }));
            await settle();
            expect(form.inert).toBe(true);
            await userEvent.click(document.querySelector('[data-qa="form-confirm-cancel"]'));
            await vi.waitFor(() => expect(document.querySelector('[data-qa="form-confirm-dialog"]')).toBeNull());
            await settle();
            expect(form.inert).toBe(false);
            expect(document.activeElement).toBe(input);
            expect(form.textContent).toContain("Check the note.");
            expect(runAction).toHaveBeenCalledOnce();
        });

        it("sends text typed in a tags input", async () => {
            const runAction = vi.fn(async () => ({}));
            const { form } = await renderAction({
                widget: WidgetTagsInput,
                initialValues: { note: [] },
                runAction,
                redirectTo: async () => false,
            });
            const input = form.querySelector('[data-qa="widget-tags-input"] input');
            await userEvent.click(input);
            // The first Enter adds the tag. The second submits the form from the empty entry.
            await userEvent.keyboard("urgent{Enter}{Enter}");
            await settle();
            expect(runAction.mock.calls[0][0].formValues).toEqual({ note: ["urgent"] });

            await userEvent.click(input);
            await userEvent.keyboard("fragile");
            await userEvent.click(form.querySelector('button[type="submit"]'));
            await settle();
            expect(runAction.mock.calls[1][0].formValues).toEqual({ note: ["urgent", "fragile"] });
        });
    });

    describe("ModelActionForm", () => {
        it("locks the form while its dry run runs", async () => {
            useModelConfig.mockReturnValue(
                reactive({
                    loading: false,
                    info: {
                        pk: "id",
                        verboseName: "order",
                        verboseNamePlural: "orders",
                        actions: [{ name: "submit", detail: true, methodNames: ["put"], urlPath: "submit" }],
                    },
                    config: { fetchFields: [], expand: [], actionRedirects: {} },
                }),
            );
            modelInfos["sales.order"] = orderInfo;
            const dryRun = deferred();
            const runAction = vi.fn(() => dryRun.promise);
            const { wrapper } = await mountWithRouter(
                defineComponent({
                    setup() {
                        useLookupContext();
                        provide(FormContextSymbol, useForm(reactive({ initialValues: { note: "" } })));
                        const fetchState = reactive({
                            loading: false,
                            objectsMap: new Map([["4", { id: 4, formatted_name: "PO-1044" }]]),
                        });
                        return () =>
                            h(
                                ModelActionForm,
                                { app: "sales", model: "order", action: "submit", pk: "4", runAction, fetchState },
                                {
                                    "extra-fields": () =>
                                        h(FormField, { name: "note", label: "Note" }, () => h(WidgetTextInput)),
                                },
                            );
                    },
                }),
            );
            await vi.waitFor(() => expect(runAction).toHaveBeenCalledOnce());
            expect(runAction.mock.calls[0][0].dryRun).toBe(true);
            const form = wrapper.get("form").element;
            const input = form.querySelector('input[name="note"]');
            expect(form.inert).toBe(true);
            await userEvent.click(input, { force: true });
            await userEvent.keyboard("early");
            expect(input.value).toBe("");

            dryRun.resolve({});
            await settle();
            expect(form.inert).toBe(false);
            await userEvent.click(input);
            await userEvent.keyboard("ready");
            expect(input.value).toBe("ready");
        });
    });

    describe("fields during the lock", () => {
        const renderLockable = async (widget, widgetProps = {}, initialValue = "") => {
            const locked = ref(false);
            let formContext;
            await mountWithRouter(
                defineComponent({
                    setup() {
                        useLookupContext();
                        formContext = useForm(reactive({ initialValues: { note: initialValue } }));
                        const formElement = ref(null);
                        const { attrs } = useFormLock({ formElement, locked, formContext });
                        return () =>
                            h("div", [
                                h("button", { "data-qa": "page-button" }, "Page button"),
                                h("form", { ref: formElement, ...attrs.value }, [
                                    h(FormField, { name: "note", label: "Note" }, () => h(widget, widgetProps)),
                                ]),
                            ]);
                    },
                }),
            );
            await settle();
            return {
                formContext,
                pageButton: document.querySelector('[data-qa="page-button"]'),
                async setLocked(value) {
                    locked.value = value;
                    await settle();
                },
            };
        };
        const options = [
            { label: "One", value: "1" },
            { label: "Two", value: "2" },
        ];

        for (const { name, widget, widgetProps, trigger, choice } of [
            {
                name: "dropdown list",
                widget: WidgetSelectDropdown,
                widgetProps: { options },
                trigger: '[data-qa="widget-select-dropdown"]',
                choice: '[role="option"]',
            },
            {
                name: "combobox list",
                widget: WidgetCombobox,
                widgetProps: { options },
                trigger: '[data-qa="widget-combobox"]',
                choice: '[role="option"]',
            },
            {
                name: "calendar",
                widget: WidgetDateField,
                widgetProps: {},
                trigger: '[data-qa="widget-date-field-trigger"]',
                choice: "[data-reka-calendar-cell-trigger]",
            },
        ]) {
            it(`locks an open ${name}, which renders outside the form`, async () => {
                const { formContext, setLocked } = await renderLockable(widget, widgetProps);
                await userEvent.click(document.querySelector(trigger));
                await vi.waitFor(() => expect(document.querySelector(choice)).not.toBeNull());
                await settle();
                const before = formContext.state.values.note;
                await setLocked(true);
                await userEvent.click(document.querySelector(choice), { force: true });
                await userEvent.keyboard("{ArrowDown}{Enter}");
                await settle();
                expect(formContext.state.values.note).toBe(before);

                await setLocked(false);
                // A click on the locked popup counts as a click outside it, which closes some popups.
                if (document.querySelector(trigger).getAttribute("aria-expanded") !== "true") {
                    await vi.waitFor(() => expect(document.querySelector(choice)).toBeNull());
                    await userEvent.click(document.querySelector(trigger));
                    await vi.waitFor(() => expect(document.querySelector(choice)).not.toBeNull());
                    await settle();
                }
                await userEvent.click(document.querySelector(choice));
                await settle();
                expect(formContext.state.values.note).not.toBe(before);
            });
        }

        describe("popups that a widget renders outside the form", () => {
            const PopupWidget = defineComponent({
                props: { ...WIDGET_PROPS, blocked: Boolean },
                emits: WIDGET_EMITS,
                setup(props, { emit }) {
                    const widget = useWidget(props, emit);
                    const trigger = (id) =>
                        h("button", { type: "button", "aria-expanded": "true", "aria-controls": id }, id);
                    return () => [
                        trigger("outer-popup"),
                        h(Teleport, { to: "body" }, [
                            h("div", { id: "outer-popup" }, [
                                h("input", { "data-qa": "outer-input", onFocus: widget.focus }),
                                trigger("nested-popup"),
                            ]),
                            h("div", { id: "nested-popup", inert: props.blocked }, [
                                h("input", { "data-qa": "nested-input" }),
                            ]),
                        ]),
                    ];
                },
            });
            const popup = (name) => document.getElementById(`${name}-popup`);
            const popupInput = (name) => document.querySelector(`[data-qa="${name}-input"]`);

            it("locks a popup that another popup opened", async () => {
                const { setLocked } = await renderLockable(PopupWidget);
                await setLocked(true);
                await userEvent.click(popupInput("nested"), { force: true });
                await userEvent.keyboard("typed");
                expect(popupInput("nested").value).toBe("");
                await setLocked(false);
                await userEvent.click(popupInput("nested"));
                await userEvent.keyboard("typed");
                expect(popupInput("nested").value).toBe("typed");
            });

            it("keeps a popup inert that was inert before the lock", async () => {
                const { setLocked } = await renderLockable(PopupWidget, { blocked: true });
                await setLocked(true);
                await setLocked(false);
                expect(popup("outer").inert).toBe(false);
                expect(popup("nested").inert).toBe(true);
            });

            it("returns focus to the control in the popup that had it", async () => {
                const { formContext, setLocked } = await renderLockable(PopupWidget);
                await userEvent.click(popupInput("outer"));
                await setLocked(true);
                expect(document.activeElement).toBe(document.body);
                await setLocked(false);
                expect(document.activeElement).toBe(popupInput("outer"));
                expect(formContext.state.focused).toBe("note");
                expect(formContext.state.touched).toEqual({});
            });

            it("unlocks a popup when the form leaves the page during the lock", async () => {
                const shown = ref(true);
                const LockedForm = defineComponent({
                    setup() {
                        const formElement = ref(null);
                        const locked = ref(false);
                        const { attrs } = useFormLock({ formElement, locked });
                        const lock = () => (locked.value = true);
                        return () =>
                            h("form", { ref: formElement, ...attrs.value }, [
                                h(
                                    "button",
                                    {
                                        type: "button",
                                        "data-qa": "lock",
                                        "aria-expanded": "true",
                                        "aria-controls": "page-popup",
                                        onClick: lock,
                                    },
                                    "Lock",
                                ),
                            ]);
                    },
                });
                await mountWithRouter(
                    defineComponent({
                        setup: () => () =>
                            h("div", [shown.value ? h(LockedForm) : null, h("div", { id: "page-popup" }, "Popup")]),
                    }),
                );
                await userEvent.click(document.querySelector('[data-qa="lock"]'));
                await settle();
                expect(popup("page").inert).toBe(true);
                shown.value = false;
                await settle();
                expect(popup("page").inert).toBe(false);
            });
        });

        it("keeps focus on the same control of a row whose elements an inline moves with the row", async () => {
            const locked = ref(false);
            const savedRows = ref(null);
            let formContext;
            await mountWithRouter(
                defineComponent({
                    setup() {
                        formContext = useForm(reactive({ initialValues: { rows: [{ id: 1 }, { id: 2 }] } }));
                        const formElement = ref(null);
                        const { attrs } = useFormLock({ formElement, locked, formContext, savedRows });
                        // The inline keys its rows by `id`, and each row's widget has two controls.
                        return () =>
                            h(
                                "form",
                                { ref: formElement, ...attrs.value },
                                formContext.state.values.rows.map(({ id }, index) => {
                                    const path = `rows[${index}].period`;
                                    const control = (end) =>
                                        h("input", {
                                            "data-qa": `${end}-${id}`,
                                            onFocus: () => formContext.focus(path),
                                        });
                                    return h("div", { key: id }, [
                                        h("a", { name: path }),
                                        h("div", [control("start"), control("end")]),
                                    ]);
                                }),
                            );
                    },
                }),
            );
            const end = document.querySelector('[data-qa="end-2"]');
            await userEvent.click(end);
            const submittedRows = recordSubmittedRows(formContext.state.values, { "rows[0]": true });
            locked.value = true;
            await settle();
            formContext.updateValue("rows", [{ id: 2 }]);
            savedRows.value = submittedRows;
            locked.value = false;
            await settle();
            expect(document.activeElement).toBe(end);
            expect(formContext.state.focused).toBe("rows[0].period");
        });

        it("returns focus after a lock that ends and begins again before a render", async () => {
            const { setLocked } = await renderLockable(WidgetTextInput);
            const input = document.querySelector('input[name="note"]');
            await userEvent.click(input);
            await setLocked(true);
            setLocked(false);
            await setLocked(true);
            expect(document.activeElement).toBe(document.body);
            await setLocked(false);
            expect(document.activeElement).toBe(input);
        });

        it("counts the user as having left the field when they moved focus elsewhere", async () => {
            const { formContext, pageButton, setLocked } = await renderLockable(WidgetTextInput);
            await userEvent.click(document.querySelector('input[name="note"]'));
            await setLocked(true);
            expect(formContext.state.focused).toBe("note");
            await userEvent.click(pageButton);
            await setLocked(false);
            expect(document.activeElement).toBe(pageButton);
            expect(formContext.state.focused).toBeNull();
        });

        it("pads a decimal that the user typed before the lock when they leave the field after it", async () => {
            const { formContext, pageButton, setLocked } = await renderLockable(
                WidgetDecimalInput,
                { decimalPlaces: 2 },
                "1.00",
            );
            const input = document.querySelector('input[name="note"]');
            await userEvent.fill(input, "2.5");
            await setLocked(true);
            await setLocked(false);
            expect(document.activeElement).toBe(input);
            await userEvent.click(pageButton);
            expect(input.value).toBe("2.50");
            expect(formContext.state.values.note).toBe("2.50");
        });
    });

    describe("field feedback", () => {
        for (const { name, widget, selector } of [
            { name: "a widget that listens for blur", widget: WidgetTextInput, selector: "input" },
            { name: "a widget that listens for focusout", widget: WidgetHtml, selector: '[contenteditable="true"]' },
        ]) {
            it(`keeps the server error and the untouched state of ${name}`, async () => {
                const locked = ref(false);
                let formContext;
                const { wrapper } = await mountWithRouter(
                    defineComponent({
                        setup() {
                            formContext = useForm(reactive({ initialValues: { note: "x" } }));
                            const formElement = ref(null);
                            const { attrs } = useFormLock({ formElement, locked, formContext });
                            return () =>
                                h("form", { ref: formElement, ...attrs.value }, [
                                    h(FormField, { name: "note", label: "Note" }, () => h(widget)),
                                ]);
                        },
                    }),
                );
                const control = await vi.waitFor(() => wrapper.get(selector).element);
                await userEvent.click(control);
                formContext.handleServerFormValidationError({ errors: { note: "Rejected." }, messages: {} });
                locked.value = true;
                await settle();
                expect(document.activeElement).toBe(document.body);
                locked.value = false;
                await settle();
                expect(document.activeElement).toBe(control);
                expect(formContext.state.errors.note).toEqual({ server: "Rejected." });
                expect(formContext.state.touched).toEqual({});
            });
        }
    });
});
