import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import WidgetPreviewableTemplate from "@vueda/widgets/WidgetPreviewableTemplate.vue";
import WidgetTemplateLegend from "@vueda/widgets/WidgetTemplateLegend.vue";
import { reactive } from "vue";

const mountInField = (component, props, dependencyValues = {}) =>
    mount(component, {
        props,
        global: {
            provide: {
                [FieldContextSymbol]: {
                    state: reactive({
                        fieldId: "test-field-id",
                        name: "test",
                        value: props.modelValue,
                        required: false,
                        errors: {},
                        dependencyValues,
                    }),
                    registerDependencyValues: vi.fn(),
                    unregisterDependencyValues: vi.fn(),
                    setTouched: vi.fn(),
                    clearTouched: vi.fn(),
                    focus: vi.fn(),
                    blur: vi.fn(),
                },
            },
        },
    });

const previewText = (tagData) =>
    mountInField(
        WidgetPreviewableTemplate,
        { type: "textarea", modelValue: "Hello $name" },
        { preview_tag_data: tagData },
    )
        .get('[data-qa="widget-previewable-template-preview"]')
        .text();

// The legend item holds the description, the tag, and the copy button's "copy" label.
const legendText = (tagData) =>
    mountInField(WidgetTemplateLegend, { modelValue: tagData })
        .get('[data-qa="widget-template-legend-list-item"]')
        .text()
        .replace(/\s+/g, " ")
        .replace(/ ?copy$/, "");

describe("lib/widgets/{WidgetPreviewableTemplate,WidgetTemplateLegend}.vue", () => {
    describe("one preview_tag_data value in both widgets", () => {
        for (const [label, entry, preview, legend] of [
            [
                "a description and a value",
                { description: "Customer name", value: "Ana" },
                "Hello Ana",
                "Customer name: $name",
            ],
            ["a description and a value of 0", { description: "Count", value: 0 }, "Hello 0", "Count: $name"],
            ["a description only", { description: "Customer name" }, "Hello", "Customer name: $name"],
            [
                "a description and a null value",
                { description: "Customer name", value: null },
                "Hello",
                "Customer name: $name",
            ],
            [
                "a description and an object value",
                { description: "Name", value: { first: "Ana" } },
                "Hello",
                "Name: $name",
            ],
            ["a value only", { value: "Ana" }, "Hello Ana", "$name"],
            ["a plain string", "Ana", "Hello Ana", "$name"],
            ["a plain number", 0, "Hello 0", "$name"],
            ["a plain array", ["Ana", "Bo"], "Hello Ana,Bo", "$name"],
            ["an array of objects", [{ first: "Ana" }], "Hello", "$name"],
            ["null", null, "Hello", "$name"],
        ]) {
            scopedIt(`renders an entry that is ${label}`, () => {
                const tagData = { name: entry };
                expect(previewText(tagData)).toBe(preview);
                expect(legendText(tagData)).toBe(legend);
            });
        }
    });
});
