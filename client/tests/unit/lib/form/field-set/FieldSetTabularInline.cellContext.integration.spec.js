import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import { useForm } from "@vueda/use/useForm.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, provide, reactive } from "vue";

// Keep metadata offline and select the layout. The rows render the real field renderer, fields, and widgets.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({
        config: {
            expand: ["lines"],
            fieldDetails: {
                lines: {
                    label: "Lines",
                    many: true,
                    readOnly: false,
                    required: false,
                    typeSerializer: "ListSerializer",
                },
            },
            expandDetails: {
                lines: {
                    f: {
                        id: { label: "ID", readOnly: true, required: false, typeSerializer: "IntegerField", pk: true },
                        name: { label: "Name", readOnly: false, required: false, typeSerializer: "CharField" },
                        quantity: {
                            label: "Quantity",
                            readOnly: false,
                            required: true,
                            typeSerializer: "IntegerField",
                        },
                    },
                },
            },
        },
    }),
}));
let isTable = true;
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => ({ value: isTable }) }),
}));

const layouts = [
    { name: "table", cards: false },
    { name: "cards", cards: true },
];

// The grid's cell context, as lowercase HTML attribute names, and the inline's create function.
const CELL_CONTEXT_ATTRIBUTES = [
    "rowindex",
    "columnindex",
    "rowcount",
    "columncount",
    "pk",
    "pkkey",
    "lookupvalue",
    "istablelayout",
    "iscardlayout",
    "field",
    "obj",
    "calculatedobj",
    "relatedobj",
    "formatted",
    "docreate",
];

function renderInline(layout) {
    isTable = !layout.cards;
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(
                    reactive({
                        initialValues: {
                            lines: [
                                { id: 11, name: "Bolt", quantity: 3 },
                                { id: 12, name: "Nut", quantity: 5 },
                            ],
                        },
                    }),
                );
                provide(FormModelSymbol, { fields: ["lines.name", "lines.quantity"], expand: ["lines"] });
                return () =>
                    h(FieldSetTabularInline, {
                        name: "lines",
                        formModelName: "lines",
                        label: "Lines",
                        required: false,
                        autoCreateWhenEmpty: false,
                        fieldObjects: [
                            { name: "lines.name", fieldName: "name" },
                            { name: "lines.quantity", fieldName: "quantity" },
                        ],
                    });
            },
        }),
        { attachTo: document.body },
    );
    return { wrapper, form: () => form };
}

describe("lib/form/field-set/FieldSetTabularInline.vue", () => {
    describe("grid cell context on row fields and widgets", () => {
        scopedIt.each(layouts)("$name layout renders no cell context attributes", async (layout) => {
            const { wrapper, form } = renderInline(layout);
            try {
                // Field widgets load as async components, so the inputs appear a little after their rows.
                const name = await vi.waitFor(() => wrapper.get('input[name="lines[0].name"]'));
                const quantities = await vi.waitFor(() => {
                    const found = wrapper.findAll('input[role="spinbutton"]');
                    expect(found).toHaveLength(2);
                    return found;
                });
                expect(name.element.value).toBe("Bolt");
                expect(quantities[1].attributes("aria-valuenow")).toBe("5");

                const offenders = [...wrapper.element.querySelectorAll("*")]
                    .flatMap((element) =>
                        CELL_CONTEXT_ATTRIBUTES.filter((name) => element.hasAttribute(name)).map(
                            (name) => `<${element.tagName.toLowerCase()} ${name}>`,
                        ),
                    )
                    .filter((entry, index, all) => all.indexOf(entry) === index);
                expect(offenders).toEqual([]);

                await name.setValue("Washer");
                await flushPromises();
                expect(form().state.values.lines[0].name).toBe("Washer");
            } finally {
                wrapper.unmount();
                wrapper.element.remove();
            }
        });
    });
});
