import { scopedIt } from "@tests/unit/utils.js";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FieldSetStackedInline from "@vueda/form/field-set/FieldSetStackedInline.vue";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import FormModel from "@vueda/form/form-model/FormModel.vue";
import { useForm } from "@vueda/use/useForm.js";
import { defineComponent, h, reactive, ref } from "vue";

enableAutoUnmount(afterEach);

const subFields = {
    id: { label: "ID", typeSerializer: "IntegerField", readOnly: true },
    name: { label: "Name", typeSerializer: "CharField", required: false },
};
const config = reactive({
    displayFields: ["lines", "notes"],
    fieldDetails: {
        lines: { name: "lines", label: "Lines", many: true, readOnly: false },
        notes: { name: "notes", label: "Notes", many: true, readOnly: false },
    },
    expand: ["lines", "notes"],
    expandDetails: { lines: { f: subFields }, notes: { f: subFields } },
});
vi.mock("@vueda/use/useModelConfig.js", () => ({ useModelConfig: () => ({ config }) }));
const isTable = ref(true);
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => isTable }),
}));

async function mountTwoInlines(layout) {
    isTable.value = layout !== "cards";
    const component = layout === "stacked" ? FieldSetStackedInline : FieldSetTabularInline;
    const formProps = reactive({
        initialValues: {
            lines: [
                { id: 1, name: "First line" },
                { id: 2, name: "Second line" },
            ],
            notes: [
                { id: 1, name: "First note" },
                { id: 2, name: "Second note" },
            ],
        },
    });
    const wrapper = mount(
        defineComponent({
            setup() {
                useForm(formProps);
                return () =>
                    h(FormModel, {
                        app: "store",
                        model: "invoice",
                        view: "update",
                        fieldComponents: { lines: () => component, notes: () => component },
                        fieldProps: { lines: { hidable: false }, notes: { hidable: false } },
                    });
            },
        }),
        { attachTo: document.body },
    );
    await flushPromises();
    return wrapper;
}

describe("lib/form/field-set/FieldSet*Inline.vue destroy checkbox ids", () => {
    describe.each(["stacked", "table", "cards"])("%s layout", (layout) => {
        scopedIt("gives every destroy checkbox on the page a distinct id", async () => {
            const wrapper = await mountTwoInlines(layout);
            const boxes = wrapper.findAll('[role="checkbox"]');
            expect(boxes).toHaveLength(4);
            const ids = boxes.map((box) => box.attributes("id"));
            expect(ids.every(Boolean)).toBe(true);
            expect(new Set(ids).size).toBe(4);
            for (const id of ids) {
                expect(document.querySelectorAll(`[id="${id}"]`)).toHaveLength(1);
            }
        });

        scopedIt("gives each destroy checkbox an id that a CSS selector matches without escaping", async () => {
            const wrapper = await mountTwoInlines(layout);
            for (const box of wrapper.findAll('[role="checkbox"]')) {
                expect(document.querySelector(`#${box.attributes("id")}`)).toBe(box.element);
            }
        });

        scopedIt("keeps no field label pointing at a destroy checkbox", async () => {
            const wrapper = await mountTwoInlines(layout);
            for (const box of wrapper.findAll('[role="checkbox"]')) {
                expect(document.querySelector(`label[for="${box.attributes("id")}"]`)).toBeNull();
                expect(box.attributes("input-id")).toBeUndefined();
            }
        });

        scopedIt("keeps each destroy checkbox's accessible name", async () => {
            const wrapper = await mountTwoInlines(layout);
            const labels = wrapper.findAll('[role="checkbox"]').map((box) => box.attributes("aria-label"));
            expect(labels).toEqual([
                "Delete row 1 on save",
                "Delete row 2 on save",
                "Delete row 1 on save",
                "Delete row 2 on save",
            ]);
        });
    });
});
