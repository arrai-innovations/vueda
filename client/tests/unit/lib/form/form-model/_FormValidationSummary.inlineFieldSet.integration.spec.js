import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FieldSetStackedInline from "@vueda/form/field-set/FieldSetStackedInline.vue";
import FormValidationSummary from "@vueda/form/form-model/_FormValidationSummary.vue";
import { useForm } from "@vueda/use/useForm.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import { createPinia } from "pinia";
import { defineComponent, h, provide, reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

// Keep the real form context, inline field set, Collapsible, field, and summary. Only model metadata, field
// selection, and error reporting are isolated.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({
        config: { expand: ["lines"], expandDetails: { lines: { f: {} } } },
    }),
}));
vi.mock("@vueda/form/form-model/FieldRenderer.vue", async () => {
    const { defineComponent, h } = await import("vue");
    const { default: FormField } = await import("@vueda/form/form-model/FormField.vue");
    const { default: WidgetTextInput } = await import("@vueda/widgets/WidgetTextInput.vue");
    return {
        default: defineComponent({
            props: ["fieldsetStackedInlineProps"],
            setup: (props) => () =>
                h(FormField, { name: `lines[${props.fieldsetStackedInlineProps?.index}].note`, label: "Note" }, () =>
                    h(WidgetTextInput),
                ),
        }),
    };
});
vi.mock("@sentry/vue", () => ({ captureException: vi.fn() }));

const fieldNames = (wrapper) =>
    wrapper.findAll('[data-qa="form-validation-summary-field"]').map((field) => field.text());

describe("lib/form/form-model/_FormValidationSummary.vue", () => {
    beforeAll(() => {
        Element.prototype.scrollIntoView = vi.fn();
    });
    afterAll(() => {
        delete Element.prototype.scrollIntoView;
    });

    scopedIt("lists a row field's error by its registered label while its inline is collapsed", async () => {
        let form;
        const router = createRouter({
            history: createMemoryHistory(),
            routes: [{ path: "/", component: { template: "<div />" } }],
        });
        await router.push("/");
        const wrapper = mount(
            defineComponent({
                setup() {
                    form = useForm(reactive({ initialValues: { lines: [{ note: "Draft" }] } }));
                    provide(FormModelSymbol, { fields: [], expand: ["lines"] });
                    return () => [
                        // A create or update form passes the model's fieldDetails, which has no entry for a row path.
                        h(FormValidationSummary, { fieldDetails: { lines: { label: "Lines" } } }),
                        h(FieldSetStackedInline, {
                            name: "lines",
                            label: "Lines",
                            required: false,
                            autoCreateWhenEmpty: false,
                            hiddenByDefault: "never",
                            fieldObjects: [{ name: "lines.note", fieldName: "note" }],
                        }),
                    ];
                },
            }),
            { attachTo: document.body, global: { plugins: [createPinia(), router] } },
        );
        onTestFinished(() => {
            wrapper.unmount();
        });
        await flushPromises();

        form.handleServerFormValidationError({ errors: { "lines[0].note": "Enter a note." }, messages: {} });
        form.setAllTouched();
        await flushPromises();
        expect(wrapper.find('[data-qa="form-validation-summary"]').exists()).toBe(false);

        await wrapper.get('[data-slot="collapsible-trigger"]').trigger("click");
        await flushPromises();
        expect(fieldNames(wrapper)).toEqual(["Note"]);
        expect(wrapper.get('[data-qa="form-validation-summary"]').text()).toContain("Enter a note.");
    });
});
