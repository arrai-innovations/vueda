import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FieldSetStackedInline from "@vueda/form/field-set/FieldSetStackedInline.vue";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import FormField from "@vueda/form/form-model/FormField.vue";
import { useForm } from "@vueda/use/useForm.js";
import { filterFieldMapping } from "@vueda/utils/fieldMappings.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import WidgetBooleanReadOnly from "@vueda/widgets/WidgetBooleanReadOnly.vue";
import WidgetToggle from "@vueda/widgets/WidgetToggle.vue";
import { defineComponent, h, provide, reactive } from "vue";

// Keep model metadata offline. The inline rows resolve their field and widget through the real
// form model, field mappings, FieldRenderer, FormField, Switch, and BooleanDisplay.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({
        config: {
            expand: ["lines"],
            fieldDetails: { lines: {} },
            expandDetails: {
                lines: {
                    f: {
                        active: {
                            name: "active",
                            label: "Active",
                            typeSerializer: "BooleanField",
                            typeModel: "BooleanField",
                            many: false,
                            choices: false,
                            readOnly: false,
                        },
                    },
                },
            },
        },
    }),
}));
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => ({ value: true }) }),
}));

const SWITCH = "[data-qa='widget-toggle']";
const WORD = "[data-qa='widget-toggle-value-label']";

function renderInForm(initialValues, render) {
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues }));
                provide(FormModelSymbol, { fields: ["lines.active"], expand: ["lines"] });
                return render;
            },
        }),
        { attachTo: document.body },
    );
    onTestFinished(() => {
        wrapper.unmount();
        wrapper.element.remove();
    });
    return { wrapper, form };
}

describe("lib/widgets/WidgetToggle.vue", () => {
    describe("in a form field", () => {
        const renderCoverage = () =>
            renderInForm({ coverage: false }, () =>
                h(FormField, { name: "coverage", label: "Coverage" }, () => h(WidgetToggle)),
            );

        scopedIt("shows the word for the value and changes it when the user flips the switch", async () => {
            const { wrapper, form } = renderCoverage();
            await flushPromises();
            expect(wrapper.get(WORD).text()).toBe("No");

            await wrapper.get(SWITCH).trigger("click");
            await flushPromises();
            expect(form.state.values.coverage).toBe(true);
            expect(wrapper.get(SWITCH).attributes("aria-checked")).toBe("true");
            expect(wrapper.get(WORD).text()).toBe("Yes");
        });

        scopedIt(
            "names the switch with the field label only and hides the word from assistive technology",
            async () => {
                const { wrapper } = renderCoverage();
                await flushPromises();
                const control = wrapper.get(SWITCH).element;
                const word = wrapper.get(WORD).element;

                expect(control.getAttribute("role")).toBe("switch");
                expect(control.hasAttribute("aria-label")).toBe(false);
                expect(control.hasAttribute("aria-labelledby")).toBe(false);
                // The required marker is aria-hidden, so it is not part of the name either.
                const nameFromLabel = (label) => {
                    const copy = label.cloneNode(true);
                    copy.querySelectorAll("[aria-hidden='true']").forEach((node) => node.remove());
                    return copy.textContent.trim();
                };
                expect([...control.labels].map(nameFromLabel)).toEqual(["Coverage"]);
                expect(control.contains(word)).toBe(false);
                expect(control.labels[0].contains(word)).toBe(false);
                expect(word.getAttribute("aria-hidden")).toBe("true");
            },
        );

        scopedIt("shows the same displayChoices word that the read view shows", async () => {
            const options = [
                { value: true, label: "Submitted" },
                { value: false, label: "Draft" },
            ];
            const { wrapper } = renderInForm({ submitted: true, submittedRead: true }, () =>
                h("div", [
                    h(FormField, { name: "submitted", label: "Submitted" }, () => h(WidgetToggle, { options })),
                    h(FormField, { name: "submittedRead", label: "Submitted", readOnly: true }, () =>
                        h(WidgetBooleanReadOnly, { options }),
                    ),
                ]),
            );
            await flushPromises();
            const readView = wrapper.findComponent(WidgetBooleanReadOnly).get("[data-qa='boolean-display-value']");

            expect(readView.text()).toBe("Submitted");
            expect(wrapper.get(WORD).text()).toBe(readView.text());
        });
    });

    describe("in a filter", () => {
        scopedIt("renders the bare switch", async () => {
            const mapping = filterFieldMapping.BooleanField;
            const { wrapper } = renderInForm({ active: true }, () =>
                h(mapping.component, { ...mapping.fieldProps, name: "active", label: "Active" }, () =>
                    h(mapping.widget),
                ),
            );
            await flushPromises();

            expect(wrapper.get(SWITCH).attributes("aria-checked")).toBe("true");
            expect(wrapper.find(WORD).exists()).toBe(false);
        });
    });

    describe("in an inline row", () => {
        scopedIt.each([
            ["stacked", FieldSetStackedInline],
            ["tabular", FieldSetTabularInline],
        ])("%s inline shows the word and updates it", async (_, component) => {
            const { wrapper, form } = renderInForm({ lines: [{ active: true }] }, () =>
                h(component, {
                    name: "lines",
                    formModelName: "lines",
                    label: "Lines",
                    required: false,
                    autoCreateWhenEmpty: false,
                    hiddenByDefault: "never",
                    fields: ["lines.active"],
                    fieldObjects: [{ name: "lines.active", fieldName: "active" }],
                }),
            );
            await flushPromises();
            expect(wrapper.get(SWITCH).attributes("aria-checked")).toBe("true");
            expect(wrapper.get(WORD).text()).toBe("Yes");

            await wrapper.get(SWITCH).trigger("click");
            await flushPromises();
            expect(form.state.values.lines[0].active).toBe(false);
            expect(wrapper.get(WORD).text()).toBe("No");
        });
    });
});
