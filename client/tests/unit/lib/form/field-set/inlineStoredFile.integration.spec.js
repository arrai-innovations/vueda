import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FieldSetSingularStackedInline from "@vueda/form/field-set/FieldSetSingularStackedInline.vue";
import FieldSetStackedInline from "@vueda/form/field-set/FieldSetStackedInline.vue";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import { useForm } from "@vueda/use/useForm.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, provide, reactive } from "vue";

// Isolate model metadata, the layout breakpoint, and field selection. The form, the inlines, their rows, FormField,
// WidgetFile, and WidgetTextInput are real, so the stored file's ignore comes from the widget.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({ config: { expand: ["attachments"], expandDetails: { attachments: { f: {} } } } }),
}));
let isTable = true;
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => ({ value: isTable }) }),
}));
vi.mock("@vueda/form/form-model/FieldRenderer.vue", async () => {
    const { defineComponent, h, inject } = await import("vue");
    const { FieldContextSymbol } = await import("@vueda/utils/symbols.js");
    const { default: FormField } = await import("@vueda/form/form-model/FormField.vue");
    const { default: WidgetFile } = await import("@vueda/widgets/WidgetFile.vue");
    const { default: WidgetTextInput } = await import("@vueda/widgets/WidgetTextInput.vue");
    return {
        default: defineComponent({
            props: {
                formModelName: { type: String, required: true },
                objectGridFieldSlotProps: { type: Object, default: () => ({}) },
                fieldsetStackedInlineProps: { type: Object, default: () => ({}) },
            },
            setup(props) {
                // The inline's field context, which names the row path in the same way as useFieldRenderer.
                const fieldSetContext = inject(FieldContextSymbol);
                return () => {
                    const fieldName = props.formModelName.replace("attachments.", "");
                    const rowIndex = props.objectGridFieldSlotProps.rowIndex ?? props.fieldsetStackedInlineProps.index;
                    const name =
                        rowIndex === undefined
                            ? `${fieldSetContext.state.name}.${fieldName}`
                            : `${fieldSetContext.state.name}[${rowIndex}].${fieldName}`;
                    return h(FormField, { name, label: fieldName, required: false }, () =>
                        h(fieldName === "file" ? WidgetFile : WidgetTextInput),
                    );
                };
            },
        }),
    };
});

const layouts = [
    { name: "tabular table", component: FieldSetTabularInline },
    { name: "tabular cards", component: FieldSetTabularInline, cards: true },
    { name: "stacked", component: FieldSetStackedInline },
    { name: "singular stacked", component: FieldSetSingularStackedInline, singular: true },
];

const storedFile = { name: "proof.pdf", url: "/media/proof.pdf" };
const fieldObjects = [
    { name: "attachments.name", fieldName: "name", label: "Name" },
    { name: "attachments.file", fieldName: "file", label: "File" },
    { name: "attachments.destroy", fieldName: "destroy", action: true, label: "Delete" },
];

function renderInline(layout) {
    isTable = !layout.cards;
    const savedRow = { id: 1, name: "Proof", file: storedFile };
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues: { attachments: layout.singular ? savedRow : [savedRow] } }));
                provide(FormModelSymbol, { fields: [], expand: ["attachments"] });
                return () =>
                    h("form", [
                        h(layout.component, {
                            name: "attachments",
                            label: "Attachments",
                            required: false,
                            hiddenByDefault: "never",
                            autoCreateWhenEmpty: false,
                            fieldObjects,
                        }),
                    ]);
            },
        }),
        { attachTo: document.body },
    );
    onTestFinished(() => {
        wrapper.unmount();
        wrapper.element.remove();
    });
    const filePath = layout.singular ? "attachments.file" : "attachments[0].file";
    return { wrapper, form, filePath };
}

// The singular stacked inline marks its saved row with a toggle; the other layouts mark a row with a checkbox.
const markForRemoval = async (wrapper, layout) => {
    const control = layout.singular
        ? wrapper.get('[data-slot="toggle"]')
        : wrapper.get('[aria-label="Delete row 1 on save"]');
    await control.trigger("click");
    await flushPromises();
};

describe("lib/form/field-set/FieldSet*Inline*.vue with a stored file in a row", () => {
    beforeAll(() => {
        Element.prototype.scrollIntoView = vi.fn();
    });
    afterAll(() => {
        delete Element.prototype.scrollIntoView;
    });

    scopedIt.each(layouts)("$name loads unmodified and leaves the stored file out of the body", async (layout) => {
        const { form, filePath } = renderInline(layout);
        await flushPromises();
        expect(form.state.ignored[filePath]).toBe(true);
        expect(form.state.anyModified).toBe(false);
        const savedRow = { id: 1, name: "Proof" };
        expect(form.state.submittingValues.attachments).toEqual(layout.singular ? savedRow : [savedRow]);
    });

    scopedIt.each(layouts)("$name counts a row marked for removal", async (layout) => {
        const { wrapper, form } = renderInline(layout);
        await flushPromises();
        await markForRemoval(wrapper, layout);
        expect(form.state.anyModified).toBe(true);
    });

    scopedIt.each(layouts)("$name counts a new file chosen in the row", async (layout) => {
        const { form, filePath } = renderInline(layout);
        await flushPromises();
        form.updateValue(filePath, new File(["new"], "new.pdf", { type: "application/pdf" }));
        await flushPromises();
        expect(form.state.ignored[filePath]).toBeUndefined();
        expect(form.state.anyModified).toBe(true);
    });

    scopedIt.each(layouts)("$name counts the stored file removed from the row", async (layout) => {
        const { wrapper, form, filePath } = renderInline(layout);
        await flushPromises();
        await wrapper.get('[data-qa="file-remove"]').trigger("click");
        await flushPromises();
        expect(form.state.values.attachments).toMatchObject(layout.singular ? { file: null } : [{ file: null }]);
        expect(form.state.ignored[filePath]).toBeUndefined();
        expect(form.state.anyModified).toBe(true);
    });
});
