import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FormField from "@vueda/form/form-model/FormField.vue";
import FormValidationSummary from "@vueda/form/form-model/_FormValidationSummary.vue";
import { useForm } from "@vueda/use/useForm.js";
import { NON_FIELD_ERRORS_KEY, VALIDATION_SUMMARY_ANCHOR } from "@vueda/utils/constants.js";
import WidgetTextInput from "@vueda/widgets/WidgetTextInput.vue";
import { createPinia } from "pinia";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@sentry/vue", () => ({ captureException: vi.fn() }));

const fieldNames = (wrapper) =>
    wrapper.findAll('[data-qa="form-validation-summary-field"]').map((field) => field.text());

/**
 * Mounts the summary over a real form context. `renderFields` supplies the rendered fields, and `summaryProps` and
 * `summarySlots` go to the summary. Returns the form so a test can feed it the server's rejection directly.
 */
async function renderSummary({ renderFields = () => [], initialValues = {}, summaryProps = {}, summarySlots } = {}) {
    let form;
    const router = createRouter({
        history: createMemoryHistory(),
        routes: [{ path: "/", component: { template: "<div />" } }],
    });
    await router.push("/");
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues }));
                return () => [h(FormValidationSummary, summaryProps, summarySlots), ...renderFields()];
            },
        }),
        { attachTo: document.body, global: { plugins: [createPinia(), router] } },
    );
    onTestFinished(() => {
        wrapper.unmount();
        wrapper.element?.remove?.();
    });
    await flushPromises();
    return { wrapper, form };
}

async function reject(form, errors) {
    form.handleServerFormValidationError({ errors, messages: {} });
    form.setAllTouched();
    await flushPromises();
}

describe("lib/form/form-model/_FormValidationSummary.vue", () => {
    scopedIt("names an entry by its registered label, then fieldDetails, then its key", async () => {
        const { wrapper, form } = await renderSummary({
            renderFields: () => [
                h(FormField, { name: "email", label: "Work email", hidden: true }, () => h(WidgetTextInput)),
            ],
            initialValues: { email: "" },
            summaryProps: { fieldDetails: { email: { label: "Email" }, owner: { label: "Owner" } } },
        });
        await reject(form, {
            email: "Enter a valid email address.",
            owner: "This field is required.",
            legacy_flag: "This flag is no longer supported.",
        });
        expect(fieldNames(wrapper)).toEqual(["Work email", "Owner", "Legacy flag"]);
    });

    scopedIt("leaves out non-field errors and errors that a rendered field shows", async () => {
        const { wrapper, form } = await renderSummary({
            renderFields: () => [h(FormField, { name: "name", label: "Name" }, () => h(WidgetTextInput))],
            initialValues: { name: "" },
        });
        await reject(form, {
            [NON_FIELD_ERRORS_KEY]: "These dates overlap.",
            name: "This name is taken.",
            owner: "This field is required.",
        });
        expect(fieldNames(wrapper)).toEqual(["Owner"]);
        expect(wrapper.get('[data-qa="form-validation-summary"]').text()).not.toContain("These dates overlap.");
        expect(wrapper.get('[data-qa="form-validation-summary-title"]').text()).toBe(
            "Cannot save — 1 field needs attention",
        );
    });

    scopedIt("renders its scroll anchor only while it lists an error", async () => {
        const { wrapper, form } = await renderSummary({
            renderFields: () => [h(FormField, { name: "name", label: "Name" }, () => h(WidgetTextInput))],
            initialValues: { name: "" },
        });
        await reject(form, { name: "This name is taken." });
        expect(wrapper.find(`a[name="${VALIDATION_SUMMARY_ANCHOR}"]`).exists()).toBe(false);

        await reject(form, { owner: "This field is required." });
        expect(wrapper.find(`a[name="${VALIDATION_SUMMARY_ANCHOR}"]`).exists()).toBe(true);
    });

    scopedIt("passes entries, count, and title to the default slot and keeps the anchor", async () => {
        const scope = vi.fn(() => h("div", { "data-qa": "custom-summary" }));
        const { wrapper, form } = await renderSummary({
            summaryProps: { heading: "Cannot run action", fieldDetails: { owner: { label: "Owner" } } },
            summarySlots: { default: scope },
        });
        await reject(form, { owner: "This field is required." });
        expect(scope).toHaveBeenLastCalledWith(
            expect.objectContaining({
                count: 1,
                title: "Cannot run action — 1 field needs attention",
                entries: [{ field: "owner", label: "Owner", messages: ["This field is required."] }],
            }),
        );
        expect(wrapper.find('[data-qa="custom-summary"]').exists()).toBe(true);
        expect(wrapper.find('[data-qa="form-validation-summary"]').exists()).toBe(false);
        expect(wrapper.find(`a[name="${VALIDATION_SUMMARY_ANCHOR}"]`).exists()).toBe(true);
    });

    scopedIt("resolves its classes through a parent theme resolver and QA prefix", async () => {
        const theme = vi.fn((key) => `parent-${key}`);
        const { wrapper, form } = await renderSummary({ summaryProps: { theme, qa: "parent-validation" } });
        await reject(form, { owner: "This field is required." });
        expect(wrapper.get('[data-qa="parent-validation"]').classes()).toContain("parent-validation");
        expect(wrapper.get('[data-qa="parent-validation-field"]').classes()).toContain("parent-validationField");
        expect(theme).toHaveBeenCalledWith("validationList");
    });
});
