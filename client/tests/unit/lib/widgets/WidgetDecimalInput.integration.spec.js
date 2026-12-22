import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import FormField from "@vueda/form/form-model/FormField.vue";
import { useForm } from "@vueda/use/useForm.js";
import { filterFieldMapping } from "@vueda/utils/fieldMappings.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import WidgetDecimalInput from "@vueda/widgets/WidgetDecimalInput.vue";
import WidgetNumberInput from "@vueda/widgets/WidgetNumberInput.vue";
import { defineComponent, h, provide, reactive } from "vue";

// Keep model metadata offline. The inline row resolves its widget and the widget's props through the real form
// model and field mappings.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({
        config: {
            expand: ["lines"],
            fieldDetails: { lines: {} },
            expandDetails: {
                lines: {
                    f: {
                        price: {
                            name: "price",
                            label: "Price",
                            typeSerializer: "DecimalField",
                            typeModel: "DecimalField",
                            maxDigits: 10,
                            decimalPlaces: 2,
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

const DECIMAL = "[data-qa='widget-decimal-input']";
const NUMBER = "[data-qa='widget-number-input']";

function renderInForm(initialValues, render) {
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues }));
                provide(FormModelSymbol, { fields: ["lines.price"], expand: ["lines"] });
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

/**
 * Render one decimal field in a form.
 *
 * @param {*} value - The field's initial value.
 * @param {object} [widgetProps] - Props for the decimal input.
 * @returns {{wrapper: import('@vue/test-utils').VueWrapper, form: object}} The mounted form.
 */
function renderPrice(value, widgetProps = { decimalPlaces: 2 }) {
    return renderInForm({ price: value }, () =>
        h(FormField, { name: "price", label: "Price", validation: "decimal" }, () =>
            h(WidgetDecimalInput, widgetProps),
        ),
    );
}

/**
 * Focus an input, optionally type into it, and leave it.
 *
 * @param {import('@vue/test-utils').DOMWrapper} input - The input.
 * @param {string} [typed] - The text that replaces the input's value.
 */
async function focusTypeBlur(input, typed) {
    await input.trigger("focus");
    if (typed !== undefined) {
        await input.setValue(typed);
    }
    await input.trigger("blur");
    await flushPromises();
}

/**
 * Send a `beforeinput` event for typed text and report whether the input rejected it.
 *
 * @param {HTMLInputElement} element - The input element, with its selection at the end.
 * @param {string} data - The typed text.
 * @returns {boolean} Whether the input prevented the event.
 */
function rejects(element, data) {
    element.setSelectionRange(element.value.length, element.value.length);
    const event = new InputEvent("beforeinput", { data, inputType: "insertText", cancelable: true });
    element.dispatchEvent(event);
    return event.defaultPrevented;
}

describe("lib/widgets/WidgetDecimalInput.vue", () => {
    describe("in a form field", () => {
        scopedIt.each([
            ["1.50", 2],
            ["0.0750", 4],
            ["12.3456", 4],
            ["1234567.89", 2],
            ["99999999999999.99", 2],
        ])("shows %s and keeps it, unmodified, through focus and blur", async (value, decimalPlaces) => {
            const { wrapper, form } = renderPrice(value, { decimalPlaces });
            await flushPromises();
            const input = wrapper.get(DECIMAL);
            expect(input.element.value).toBe(value);

            await focusTypeBlur(input);

            expect(form.state.values.price).toBe(value);
            expect(form.state.modified.price).toBeFalsy();
            expect(input.element.value).toBe(value);
        });

        scopedIt("renders a text input for decimal entry without stepper buttons", async () => {
            const { wrapper } = renderPrice("1.50");
            await flushPromises();
            const input = wrapper.get(DECIMAL);

            expect(input.attributes("type")).toBe("text");
            expect(input.attributes("inputmode")).toBe("decimal");
            expect(input.attributes("role")).toBeUndefined();
            expect(wrapper.findAll("button")).toHaveLength(0);
        });

        scopedIt("pads a shorter value to the decimal places without writing it", async () => {
            const { wrapper, form } = renderPrice("1.5");
            await flushPromises();
            const input = wrapper.get(DECIMAL);
            expect(input.element.value).toBe("1.50");

            await focusTypeBlur(input);

            expect(form.state.values.price).toBe("1.5");
            expect(form.state.modified.price).toBeFalsy();
        });

        scopedIt("submits a typed value as the string the user typed", async () => {
            const { wrapper, form } = renderPrice("1.50");
            await flushPromises();

            await focusTypeBlur(wrapper.get(DECIMAL), "1.75");

            expect(form.state.values.price).toBe("1.75");
            expect(form.state.modified.price).toBe(true);
        });

        scopedIt("keeps a value typed into an empty field", async () => {
            const { wrapper, form } = renderPrice(null);
            await flushPromises();
            expect(wrapper.get(DECIMAL).element.value).toBe("");

            await focusTypeBlur(wrapper.get(DECIMAL), "0.25");

            expect(form.state.values.price).toBe("0.25");
        });

        scopedIt("pads a typed value on blur, so retyping the loaded number leaves the field unmodified", async () => {
            const { wrapper, form } = renderPrice("1.50");
            await flushPromises();
            const input = wrapper.get(DECIMAL);

            await focusTypeBlur(input, "1.5");

            expect(input.element.value).toBe("1.50");
            expect(form.state.values.price).toBe("1.50");
            expect(form.state.modified.price).toBeFalsy();
        });

        scopedIt.each([
            [".5", "0.50"],
            ["7", "7.00"],
            ["7.", "7.00"],
            ["-3.1", "-3.10"],
        ])("normalizes typed %s to %s", async (typed, expected) => {
            const { wrapper, form } = renderPrice(null);
            await flushPromises();

            await focusTypeBlur(wrapper.get(DECIMAL), typed);

            expect(form.state.values.price).toBe(expected);
        });

        scopedIt("submits more fraction digits than the field allows without rounding them", async () => {
            const { wrapper, form } = renderPrice("1.50");
            await flushPromises();

            await focusTypeBlur(wrapper.get(DECIMAL), "1.755");

            expect(form.state.values.price).toBe("1.755");
            expect(wrapper.get(DECIMAL).element.value).toBe("1.755");
        });

        scopedIt("submits null when the user clears the input", async () => {
            const { wrapper, form } = renderPrice("1.50");
            await flushPromises();

            await focusTypeBlur(wrapper.get(DECIMAL), "");

            expect(form.state.values.price).toBeNull();
        });

        scopedIt("shows the value's own digits when the field has no decimal places", async () => {
            const { wrapper, form } = renderPrice("2.5", {});
            await flushPromises();
            const input = wrapper.get(DECIMAL);
            expect(input.element.value).toBe("2.5");

            await focusTypeBlur(input, "3");

            expect(form.state.values.price).toBe("3");
        });

        scopedIt("rejects typed text that would not be a decimal", async () => {
            const { wrapper } = renderPrice("1.50");
            await flushPromises();
            const element = wrapper.get(DECIMAL).element;

            expect(rejects(element, "a")).toBe(true);
            expect(rejects(element, ".")).toBe(true);
            expect(rejects(element, ",")).toBe(true);
            expect(rejects(element, "5")).toBe(false);
        });

        scopedIt("updates the text when the form value changes from outside", async () => {
            const { wrapper, form } = renderPrice("1.50");
            await flushPromises();

            form.updateValue("price", "8.25");
            await flushPromises();

            expect(wrapper.get(DECIMAL).element.value).toBe("8.25");
        });

        scopedIt("shows a unit label after the input", async () => {
            const { wrapper } = renderPrice("1.50", { decimalPlaces: 2, unit: "CAD" });
            await flushPromises();

            expect(wrapper.get(DECIMAL).element.value).toBe("1.50");
            expect(wrapper.text()).toContain("CAD");
        });
    });

    describe("in an inline row", () => {
        scopedIt("takes its decimal places from the field's model info", async () => {
            const { wrapper, form } = renderInForm({ lines: [{ price: "4.5" }] }, () =>
                h(FieldSetTabularInline, {
                    name: "lines",
                    formModelName: "lines",
                    label: "Lines",
                    required: false,
                    autoCreateWhenEmpty: false,
                    hiddenByDefault: "never",
                    fields: ["lines.price"],
                    fieldObjects: [{ name: "lines.price", fieldName: "price" }],
                }),
            );
            await flushPromises();
            const input = wrapper.get(DECIMAL);
            expect(input.element.value).toBe("4.50");

            await focusTypeBlur(input, "6.1");

            expect(form.state.values.lines[0].price).toBe("6.10");
        });
    });

    describe("in a filter", () => {
        scopedIt("keeps the number input and a typed fraction", async () => {
            const mapping = filterFieldMapping.DecimalField;
            const { wrapper, form } = renderInForm({ price: null }, () =>
                h(mapping.component, { ...mapping.fieldProps, name: "price", label: "Price" }, () =>
                    h(mapping.widget, mapping.widgetProps),
                ),
            );
            await flushPromises();
            expect(wrapper.findComponent(WidgetNumberInput).exists()).toBe(true);

            await focusTypeBlur(wrapper.get(NUMBER), "3.25");

            expect(form.state.values.price).toBe("3.25");
        });
    });
});
