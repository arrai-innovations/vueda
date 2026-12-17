import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FormField from "@vueda/form/form-model/FormField.vue";
import { useForm } from "@vueda/use/useForm.js";
import WidgetDecimalInput from "@vueda/widgets/WidgetDecimalInput.vue";
import { createPinia } from "pinia";
import { userEvent } from "vitest/browser";
import { defineComponent, h, reactive } from "vue";

enableAutoUnmount(afterEach);

const mountPrice = (value) => {
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues: { price: value } }));
                return () =>
                    h("div", [
                        h(FormField, { name: "price", label: "Price", validation: "decimal" }, () =>
                            h(WidgetDecimalInput, { decimalPlaces: 2 }),
                        ),
                        h("button", { type: "button", "data-qa": "after" }, "After"),
                    ]);
            },
        }),
        { attachTo: document.body, global: { plugins: [createPinia()] } },
    );
    return { wrapper, form, input: wrapper.get("[data-qa='widget-decimal-input']").element };
};

describe("WidgetDecimalInput in a browser", () => {
    it("keeps a loaded value unmodified when the user tabs through it", async () => {
        const { form, input } = mountPrice("1.50");
        await flushPromises();
        expect(input.value).toBe("1.50");

        await userEvent.click(input);
        await userEvent.tab();
        await flushPromises();

        expect(form.state.values.price).toBe("1.50");
        expect(form.state.modified.price).toBeFalsy();
    });

    it("keeps typed cents and ignores letters", async () => {
        const { form, input } = mountPrice("1.50");
        await flushPromises();

        await userEvent.clear(input);
        await userEvent.type(input, "1x.7a5");
        await userEvent.tab();
        await flushPromises();

        expect(input.value).toBe("1.75");
        expect(form.state.values.price).toBe("1.75");
    });

    it("pads a typed whole number to the field's decimal places", async () => {
        const { form, input } = mountPrice(null);
        await flushPromises();

        await userEvent.type(input, "25");
        await userEvent.tab();
        await flushPromises();

        expect(input.value).toBe("25.00");
        expect(form.state.values.price).toBe("25.00");
    });
});
