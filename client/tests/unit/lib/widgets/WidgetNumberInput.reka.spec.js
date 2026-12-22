import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FormField from "@vueda/form/form-model/FormField.vue";
import { useForm } from "@vueda/use/useForm.js";
import { defaultFieldMappings } from "@vueda/utils/fieldMappings.js";
import WidgetNumberInput from "@vueda/widgets/WidgetNumberInput.vue";
import { defineComponent, h, reactive } from "vue";

const NUMBER = "[data-qa='widget-number-input']";

/**
 * Render one number field in a form, with the real Reka number field.
 *
 * @param {*} value - The field's initial value.
 * @param {object} [widgetProps] - Props for the number input.
 * @returns {{wrapper: import('@vue/test-utils').VueWrapper, form: object}} The mounted form.
 */
function renderAmount(value, widgetProps = {}) {
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues: { amount: value } }));
                return () =>
                    h(FormField, { name: "amount", label: "Amount", validation: "numeric" }, () =>
                        h(WidgetNumberInput, widgetProps),
                    );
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

describe("lib/widgets/WidgetNumberInput.vue with the Reka number field", () => {
    const floatProps = defaultFieldMappings.FloatField.FloatField.widgetProps;

    scopedIt.each([
        ["an integer", 5, {}],
        ["an integer string", "5", {}],
        ["a float", 1.5, floatProps],
    ])("leaves %s unmodified through focus and blur", async (_, value, widgetProps) => {
        const { wrapper, form } = renderAmount(value, widgetProps);
        await flushPromises();

        await focusTypeBlur(wrapper.get(NUMBER));

        expect(form.state.values.amount).toBe(value);
        expect(form.state.modified.amount).toBeFalsy();
    });

    scopedIt("keeps a typed float's fraction digits", async () => {
        const { wrapper, form } = renderAmount(null, floatProps);
        await flushPromises();

        await focusTypeBlur(wrapper.get(NUMBER), "2.0625");

        expect(form.state.values.amount).toBe("2.0625");
        expect(wrapper.get(NUMBER).element.value).toBe("2.0625");
    });

    scopedIt("shows a large float without grouping separators", async () => {
        const { wrapper } = renderAmount(1234567.5, floatProps);
        await flushPromises();

        expect(wrapper.get(NUMBER).element.value).toBe("1234567.5");
    });

    scopedIt("writes a changed integer", async () => {
        const { wrapper, form } = renderAmount(5);
        await flushPromises();

        await focusTypeBlur(wrapper.get(NUMBER), "7");

        expect(form.state.values.amount).toBe("7");
        expect(form.state.modified.amount).toBe(true);
    });
});
