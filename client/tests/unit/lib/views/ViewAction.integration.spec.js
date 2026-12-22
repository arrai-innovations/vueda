import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FormField from "@vueda/form/form-model/FormField.vue";
import { FormValidationError } from "@vueda/utils/errors.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import ViewAction from "@vueda/views/ViewAction.vue";
import WidgetTextInput from "@vueda/widgets/WidgetTextInput.vue";
import { defineComponent, effectScope, h, reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

// Keep the real view, form, fields, and widgets. Only metadata, lookup transport, and link routing are isolated
// from the consuming application's setup.
const mocks = vi.hoisted(() => ({ modelConfig: null }));
vi.mock("@vueda/use/useModelConfig.js", () => ({ useModelConfig: () => mocks.modelConfig }));
vi.mock("@vueda/use/useResolvedLookupObject.js", () => ({
    useResolvedLookupObject: () => ({ object: {}, loading: false, effectScope: effectScope() }),
}));
const RecordLink = defineComponent({
    props: ["app", "model", "pk", "view", "label"],
    setup: (props) => () => h("a", { href: `/${props.app}/${props.model}/${props.view}/${props.pk}` }, props.label),
});

const requiredMessage = "This field is required.";
const confirmSelector = '[data-qa="action-form-buttons"] button[type="submit"]';
const textField = (name, label) => h(FormField, { name, label, required: true }, () => h(WidgetTextInput));

/**
 * Mounts the view with two empty required fields in `extra-fields`. Model info loads after the fields mount, so the
 * dry run starts with the fields registered on the form.
 *
 * @param {(options: { dryRun: boolean }) => Promise<any>} runAction - Runs the action.
 * @returns {Promise<import('@vue/test-utils').VueWrapper>} The mounted view, once its dry run has settled.
 */
async function mountWithInput(runAction) {
    mocks.modelConfig = reactive({
        loading: true,
        info: {
            pk: "id",
            verboseName: "Order",
            verboseNamePlural: "Orders",
            actions: [{ name: "submit", detail: true, bulk: false, methodNames: ["put"], urlPath: "submit" }],
        },
        config: { fetchFields: [], expand: [], actionRedirects: {} },
    });
    const router = createRouter({
        history: createMemoryHistory(),
        routes: [{ path: "/", component: { template: "<div />" } }],
    });
    await router.push("/");
    const wrapper = mount(ViewAction, {
        props: { app: "catalog", model: "order", action: "submit", pk: "4" },
        attrs: {
            hasInput: true,
            requireModified: false,
            runAction,
            fetchState: reactive({
                loading: false,
                objectsMap: new Map([
                    ["4", { id: 4, formatted_name: "PO-1044" }],
                    ["5", { id: 5, formatted_name: "PO-1045" }],
                ]),
            }),
        },
        slots: { "extra-fields": () => [textField("reason", "Reason"), textField("reference", "Reference")] },
        attachTo: document.body,
        global: {
            plugins: [router],
            stubs: { LinkModelView: RecordLink },
            provide: { [LookupContextSymbol]: { requestObject: vi.fn(async () => ({})) } },
        },
    });
    await flushPromises();
    expect(runAction).not.toHaveBeenCalled();
    mocks.modelConfig.loading = false;
    await flushPromises();
    return wrapper;
}
const extraFields = (wrapper) => wrapper.get('[data-qa="action-form-extra-fields"]');
const errorTexts = (wrapper) =>
    extraFields(wrapper)
        .findAll('[data-slot="field-message"][data-severity="error"]')
        .map((message) => message.text());
const dryRunFlags = (runAction) => runAction.mock.calls.map(([options]) => options.dryRun);

describe("lib/views/ViewAction.vue", () => {
    describe("input field errors", () => {
        let wrapper;
        afterEach(() => {
            wrapper?.unmount();
            wrapper = undefined;
        });

        scopedIt("opens without errors, and a submit shows the error of every empty required field", async () => {
            const runAction = vi.fn(async () => ({}));
            wrapper = await mountWithInput(runAction);

            expect(dryRunFlags(runAction)).toEqual([true]);
            expect(errorTexts(wrapper)).toEqual([]);
            expect(extraFields(wrapper).find('[aria-invalid="true"]').exists()).toBe(false);
            expect(wrapper.get(confirmSelector).attributes("disabled")).toBeUndefined();

            await wrapper.get("form").trigger("submit");
            await flushPromises();

            expect(errorTexts(wrapper)).toEqual([requiredMessage, requiredMessage]);
            expect(wrapper.get(confirmSelector).attributes("disabled")).toBeDefined();
            // The local errors block the submit, so the dry run stays the only request.
            expect(dryRunFlags(runAction)).toEqual([true]);
        });

        scopedIt("shows only the field errors that a 400 answer to the dry run names", async () => {
            const runAction = vi.fn(async () => {
                throw new FormValidationError({ reason: ["Give a reason for this order."] });
            });
            wrapper = await mountWithInput(runAction);

            expect(dryRunFlags(runAction)).toEqual([true]);
            expect(errorTexts(wrapper)).toEqual(["Give a reason for this order."]);
        });

        scopedIt("opens without errors for a new target after a submit showed errors", async () => {
            const runAction = vi.fn(async () => ({}));
            wrapper = await mountWithInput(runAction);
            await wrapper.get("form").trigger("submit");
            await flushPromises();
            expect(errorTexts(wrapper)).toHaveLength(2);

            await wrapper.setProps({ pk: "5" });
            await flushPromises();

            expect(dryRunFlags(runAction)).toEqual([true, true]);
            expect(errorTexts(wrapper)).toEqual([]);
        });
    });
});
