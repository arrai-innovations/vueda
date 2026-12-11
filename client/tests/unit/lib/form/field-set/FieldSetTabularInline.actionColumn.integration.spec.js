import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import { useForm } from "@vueda/use/useForm.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, provide, reactive } from "vue";

// Isolate model metadata, the layout breakpoint, and field rendering; retain the real useFieldSetTabularInline,
// useFieldSetInline, and ObjectsGrid, which decide the action column.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({ config: { expand: ["lines"], expandDetails: { lines: { f: {} } } } }),
}));
let isTable = true;
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => ({ value: isTable }) }),
}));
vi.mock("@vueda/form/form-model/FieldRenderer.vue", async () => {
    const { defineComponent, h } = await import("vue");
    return {
        default: defineComponent({
            props: ["formModelName"],
            setup: (props) => () => h("span", { "data-qa": "field-renderer-stub" }, props.formModelName),
        }),
    };
});

const ACTION_BAR = "item-action-bar";
const DATA_COLUMNS = ["lines.note", "lines.qty"];

function renderInline({ cards = false, lines = [], ...overrides } = {}) {
    isTable = !cards;
    const wrapper = mount(
        defineComponent({
            setup() {
                useForm(reactive({ initialValues: { lines } }));
                provide(FormModelSymbol, { fields: [], expand: ["lines"] });
                return () =>
                    h(FieldSetTabularInline, {
                        name: "lines",
                        label: "Lines",
                        hiddenByDefault: "never",
                        autoCreateWhenEmpty: false,
                        fieldObjects: [
                            { name: "lines.note", fieldName: "note", label: "Note" },
                            { name: "lines.qty", fieldName: "qty", label: "Qty" },
                        ],
                        ...overrides,
                    });
            },
        }),
        { attachTo: document.body },
    );
    onTestFinished(() => {
        wrapper.unmount();
        wrapper.element.remove();
    });
    return wrapper;
}

const headerNames = (wrapper) =>
    wrapper.findAll('[role="columnheader"]').map((header) => header.attributes("data-header"));
const rowCellNames = (row) => row.findAll('[role="cell"]').map((cell) => cell.attributes("data-field"));
const buttonByText = (wrapper, text) => wrapper.findAll("button").find((button) => button.text() === text);

describe("lib/form/field-set/FieldSetTabularInline.vue", () => {
    beforeAll(() => {
        Element.prototype.scrollIntoView = vi.fn();
    });
    afterAll(() => {
        delete Element.prototype.scrollIntoView;
    });

    describe("row action column with the real inline composables", () => {
        scopedIt("keeps the action column first in table layout as rows are added and deleted", async () => {
            const wrapper = renderInline();
            await flushPromises();
            expect(headerNames(wrapper)).toEqual([ACTION_BAR, ...DATA_COLUMNS]);

            buttonByText(wrapper, "Create").element.click();
            await flushPromises();
            expect(headerNames(wrapper)).toEqual([ACTION_BAR, ...DATA_COLUMNS]);
            const row = wrapper.get('[data-qa="objects-grid-row"]');
            expect(rowCellNames(row)).toEqual([ACTION_BAR, ...DATA_COLUMNS]);
            const actionCell = row.get(`[data-field="${ACTION_BAR}"]`);
            expect(actionCell.find('[data-qa="field-set-tabular-inline-item-action-bar"]').exists()).toBe(true);

            await buttonByText(actionCell, "Delete").trigger("click");
            await flushPromises();
            expect(wrapper.find('[data-qa="objects-grid-row"]').exists()).toBe(false);
            expect(headerNames(wrapper)).toEqual([ACTION_BAR, ...DATA_COLUMNS]);
        });

        scopedIt("puts the action bar at the top of each card in card layout", async () => {
            const wrapper = renderInline({ cards: true, lines: [{ id: 1, note: "Saved" }] });
            await flushPromises();
            const card = wrapper.get('[data-qa="objects-grid-row"]');
            const cardFields = card.findAll("[data-card]").map((cell) => cell.attributes("data-card"));
            expect(cardFields).toEqual([ACTION_BAR, ...DATA_COLUMNS]);
            expect(card.find('[data-qa="field-set-tabular-inline-item-action-bar"]').exists()).toBe(true);
        });

        scopedIt("renders no action column in a read-only inline", async () => {
            for (const cards of [false, true]) {
                const wrapper = renderInline({ cards, readOnly: true, lines: [{ id: 1, note: "Saved" }] });
                await flushPromises();
                expect(wrapper.find(`[data-header="${ACTION_BAR}"]`).exists()).toBe(false);
                expect(wrapper.find(`[data-field="${ACTION_BAR}"]`).exists()).toBe(false);
                expect(wrapper.find(`[data-card="${ACTION_BAR}"]`).exists()).toBe(false);
                expect(wrapper.find('[data-qa="field-set-tabular-inline-item-action-bar"]').exists()).toBe(false);
            }
        });
    });
});
