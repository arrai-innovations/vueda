import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FormModel from "@vueda/form/form-model/FormModel.vue";
import FormModelField from "@vueda/form/form-model/FormModelField.vue";
import FormGrid from "@vueda/form/layout/FormGrid.vue";
import { storeModelInfo } from "@vueda/stores/storeModelInfo.js";
import { useForm } from "@vueda/use/useForm.js";
import { getAppModelDotName } from "@vueda/utils/case.js";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, reactive } from "vue";

// The form, the inlines, their rows, the fields, and the widgets are real. Only the model info is supplied, so each
// slot travels from FormModel to the row on the same path as in an application.
const model = { app: "shop", model: "order" };
const TEXT_INPUT = '[data-slot="input"]';
const ROW_ACTION_BAR = '[data-qa="field-set-stacked-inline-row-item-action-bar"]';

const text = (name, label) => ({ value: name, label, typeSerializer: "CharField", required: true });
const rowFields = { sku: text("sku", "SKU"), color: text("color", "Color"), note: text("note", "Note") };
const modelInfo = {
    appLabel: model.app,
    model: model.model,
    verboseName: "Order",
    verboseNamePlural: "Orders",
    pk: "id",
    fields: {
        reference: { name: "reference", ...text("reference", "Reference"), readOnly: false },
        lines: { name: "lines", label: "Lines", many: true, readOnly: false, typeSerializer: "ListSerializer" },
        detail: {
            name: "detail",
            label: "Detail",
            many: false,
            required: false,
            readOnly: false,
            typeSerializer: "DetailSerializer",
        },
    },
    expand: [
        { name: "lines", f: rowFields },
        { name: "detail", f: rowFields },
    ],
    actions: [{ name: "update", detail: true, bulk: false, methodNames: ["put"] }],
    permissions: [],
};

const lines = () => [
    { id: 11, sku: "a-1", color: "red", note: "first" },
    { id: 12, sku: "b-2", color: "blue", note: "second" },
];

const renderForm = async ({ fields = ["lines"], initialValues = { lines: lines() }, slots = {} } = {}) => {
    const pinia = createPinia();
    setActivePinia(pinia);
    storeModelInfo().infos[getAppModelDotName(model)] = modelInfo;
    const expand = fields.filter((name) => name !== "reference");
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues }));
                return () =>
                    h(
                        FormModel,
                        {
                            ...model,
                            view: "update",
                            fields,
                            expand,
                            fieldProps: Object.fromEntries(expand.map((name) => [name, { hiddenByDefault: "never" }])),
                        },
                        slots,
                    );
            },
        }),
        { attachTo: document.body, global: { plugins: [pinia] } },
    );
    onTestFinished(() => wrapper.unmount());
    // The inlines and widgets load on first use.
    await vi.dynamicImportSettled();
    await flushPromises();
    return { wrapper, form };
};

// A row layout that puts two fields in a grid and leaves out the third.
const gridLayout = ({ fields, index, pk }) =>
    h("section", { "data-qa": "row-layout", "data-index": index, "data-pk": pk }, [
        h(FormGrid, null, () => [
            h(FormModelField, { ...fields.color, class: "form-col-6" }),
            h(FormModelField, { ...fields.sku, class: "form-col-6" }),
        ]),
    ]);

const inputValues = (wrapper) => wrapper.findAll(TEXT_INPUT).map((input) => input.element.value);

describe("lib/form/field-set/FieldSetStackedInlineRow.vue fields slot", () => {
    scopedIt("renders each row's fields in the supplied layout", async () => {
        const { wrapper } = await renderForm({ slots: { "field(lines)fields": gridLayout } });
        const rows = wrapper.findAll('[data-qa="row-layout"]');
        expect(rows.map((row) => [row.attributes("data-index"), row.attributes("data-pk")])).toEqual([
            ["0", "11"],
            ["1", "12"],
        ]);
        expect(inputValues(rows[0])).toEqual(["red", "a-1"]);
        expect(inputValues(rows[1])).toEqual(["blue", "b-2"]);
        for (const row of rows) {
            const cells = [...row.get('[data-slot="form-grid"]').element.children];
            expect(cells).toHaveLength(2);
            expect(cells.every((cell) => cell.classList.contains("form-col-6"))).toBe(true);
        }
    });

    scopedIt("edits the row that holds the field", async () => {
        const { wrapper, form } = await renderForm({ slots: { "field(lines)fields": gridLayout } });
        const [, second] = wrapper.findAll('[data-qa="row-layout"]');
        await second.findAll(TEXT_INPUT)[1].setValue("b-3");
        await flushPromises();
        expect(form.state.values.lines[0].sku).toBe("a-1");
        expect(form.state.values.lines[1].sku).toBe("b-3");
    });

    scopedIt("keeps the row's action bar outside the layout", async () => {
        const { wrapper } = await renderForm({ slots: { "field(lines)fields": gridLayout } });
        expect(wrapper.findAll(ROW_ACTION_BAR)).toHaveLength(2);
        expect(wrapper.find(`[data-qa="row-layout"] ${ROW_ACTION_BAR}`).exists()).toBe(false);
    });

    scopedIt("renders a row layout inside a form layout", async () => {
        const { wrapper } = await renderForm({
            fields: ["reference", "lines"],
            initialValues: { reference: "PO-1", lines: lines() },
            slots: {
                fields: ({ fieldNames, formModel }) =>
                    h(
                        "div",
                        { "data-qa": "form-layout" },
                        [...fieldNames].map((name) => h(FormModelField, { formModel, formModelName: name, key: name })),
                    ),
                "field(lines)fields": gridLayout,
            },
        });
        expect(wrapper.findAll('[data-qa="form-layout"]')).toHaveLength(1);
        expect(wrapper.findAll('[data-qa="form-layout"] [data-qa="row-layout"]')).toHaveLength(2);
        expect(inputValues(wrapper)).toEqual(["PO-1", "red", "a-1", "blue", "b-2"]);
    });

    scopedIt("passes the form's per-field slots to the fields of a row layout", async () => {
        const { wrapper } = await renderForm({
            slots: {
                "field(lines)fields": gridLayout,
                "widget(lines.sku)": ({ fieldProps }) => h("output", { "data-qa": "custom-sku" }, fieldProps.name),
            },
        });
        const custom = wrapper.findAll('[data-qa="row-layout"] [data-qa="custom-sku"]');
        expect(custom.map((widget) => widget.text())).toEqual(["lines[0].sku", "lines[1].sku"]);
    });

    scopedIt("lays out the object of a singular inline", async () => {
        const { wrapper, form } = await renderForm({
            fields: ["detail"],
            initialValues: { detail: { id: 7, sku: "c-3", color: "green", note: "only" } },
            slots: { "field(detail)fields": gridLayout },
        });
        const row = wrapper.get('[data-qa="row-layout"]');
        expect(row.attributes("data-index")).toBeUndefined();
        expect(row.attributes("data-pk")).toBe("7");
        await row.findAll(TEXT_INPUT)[1].setValue("c-4");
        await flushPromises();
        expect(form.state.values.detail.sku).toBe("c-4");
    });

    scopedIt("applies fieldset-fields to every inline except one with its own layout", async () => {
        const { wrapper } = await renderForm({
            fields: ["lines", "detail"],
            initialValues: { lines: lines(), detail: { id: 7, sku: "c-3", color: "green", note: "only" } },
            slots: {
                "fieldset-fields": () => h("p", { "data-qa": "shared-layout" }),
                "field(lines)fields": () => h("p", { "data-qa": "lines-layout" }),
            },
        });
        expect(wrapper.findAll('[data-qa="lines-layout"]')).toHaveLength(2);
        expect(wrapper.findAll('[data-qa="shared-layout"]')).toHaveLength(1);
    });

    scopedIt("renders every field in declared order when no layout is supplied", async () => {
        const { wrapper, form } = await renderForm();
        expect(inputValues(wrapper)).toEqual(["a-1", "red", "first", "b-2", "blue", "second"]);
        await wrapper.findAll(TEXT_INPUT)[3].setValue("b-3");
        await flushPromises();
        expect(form.state.values.lines.map((line) => line.sku)).toEqual(["a-1", "b-3"]);
    });
});
