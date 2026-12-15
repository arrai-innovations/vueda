import { scopedIt } from "@tests/unit/utils.js";
import { flushPromises, mount } from "@vue/test-utils";
import FieldSetSingularStackedInline from "@vueda/form/field-set/FieldSetSingularStackedInline.vue";
import { useForm } from "@vueda/use/useForm.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, provide, reactive } from "vue";

// Isolate model metadata and field selection; retain the real form, field, inline, and row.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({ config: { expand: ["contact"], expandDetails: { contact: { f: {} } } } }),
}));
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => ({ value: true }) }),
}));
vi.mock("@vueda/form/form-model/FieldRenderer.vue", async () => {
    const { defineComponent, h } = await import("vue");
    const { default: FormField } = await import("@vueda/form/form-model/FormField.vue");
    const { default: WidgetTextInput } = await import("@vueda/widgets/WidgetTextInput.vue");
    return {
        default: defineComponent({
            setup: () => () =>
                h(FormField, { name: "contact.note", label: "Note", required: false }, () => h(WidgetTextInput)),
        }),
    };
});

const noteField = { name: "contact.note", fieldName: "note" };
const saved = { id: 1, note: "Saved" };

/**
 * Mounts a real form around a singular inline. The inline starts without field objects, as it does before model
 * info loads; each test sets `inlineProps.fieldObjects` to load them.
 */
function renderInline({ required, autoCreateWhenEmpty, initialValues, ...extraProps }) {
    let form;
    const formProps = reactive({ initialValues });
    const inlineProps = reactive({
        name: "contact",
        label: "Contact",
        required,
        // `undefined` leaves the prop to its default.
        autoCreateWhenEmpty,
        ...extraProps,
        hiddenByDefault: "never",
        fieldObjects: [],
    });
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(formProps);
                provide(FormModelSymbol, { fields: [], expand: ["contact"] });
                return () => h("form", [h(FieldSetSingularStackedInline, inlineProps)]);
            },
        }),
        { attachTo: document.body },
    );
    onTestFinished(() => {
        wrapper.unmount();
        wrapper.element.remove();
    });
    return { wrapper, form, formProps, inlineProps };
}

const expectSavedObjectShown = ({ wrapper, form }) => {
    expect(form.state.values.contact).toEqual(saved);
    expect(form.state.initialValues.contact).toEqual(saved);
    expect(form.state.anyModified).toBe(false);
    expect(wrapper.get("input").element.value).toBe("Saved");
};

describe("lib/form/field-set/FieldSetSingularStackedInline.vue auto-create", () => {
    beforeAll(() => {
        Element.prototype.scrollIntoView = vi.fn();
    });
    afterAll(() => {
        delete Element.prototype.scrollIntoView;
    });

    describe.each([
        ["an optional", false],
        ["a required", true],
    ])("on an update form, %s inline", (_, required) => {
        scopedIt("shows the saved object when the field objects load after the record", async () => {
            const rendered = renderInline({ required, initialValues: { contact: { ...saved } } });
            await flushPromises();
            rendered.inlineProps.fieldObjects = [noteField];
            await flushPromises();

            expectSavedObjectShown(rendered);
        });

        scopedIt("shows the saved object when the field objects load before the record", async () => {
            const rendered = renderInline({ required, initialValues: {} });
            await flushPromises();
            rendered.inlineProps.fieldObjects = [noteField];
            await flushPromises();
            rendered.formProps.initialValues = { contact: { ...saved } };
            await flushPromises();

            expectSavedObjectShown(rendered);
        });

        scopedIt("keeps the saved object when the field objects change again", async () => {
            const rendered = renderInline({ required, initialValues: { contact: { ...saved } } });
            await flushPromises();
            rendered.inlineProps.fieldObjects = [noteField];
            await flushPromises();
            rendered.inlineProps.fieldObjects = [{ ...noteField }];
            await flushPromises();

            expectSavedObjectShown(rendered);
        });
    });

    const loadFieldObjects = async ({ inlineProps }) => {
        await flushPromises();
        inlineProps.fieldObjects = [noteField];
        await flushPromises();
    };
    const expectAutoCreated = ({ wrapper, form }) => {
        expect(form.state.values.contact).toEqual({});
        expect(form.state.anyModified).toBe(false);
        expect(wrapper.find("input").exists()).toBe(true);
    };
    const expectStartsEmpty = ({ wrapper, form }) => {
        expect(form.state.values.contact).toBeNull();
        expect(form.state.anyModified).toBe(false);
        expect(wrapper.find("input").exists()).toBe(false);
        expect(wrapper.find('[data-qa="field-set-singular-stacked-inline-empty-state"]').exists()).toBe(true);
        expect(wrapper.findAll("button").some((button) => button.text() === "Create")).toBe(true);
    };

    for (const [formDescription, initialValues] of [
        ["a create form", () => ({ contact: null })],
        ["an update form for a parent without a related object", () => ({ id: 1, contact: null })],
    ]) {
        describe(`on ${formDescription}`, () => {
            for (const [description, options] of [
                ["a required inline", { required: true }],
                ["a required inline with autoCreateWhenEmpty false", { required: true, autoCreateWhenEmpty: false }],
                ["an inline that shouldRequireFn requires", { required: false, shouldRequireFn: () => true }],
                ["an optional inline with autoCreateWhenEmpty", { required: false, autoCreateWhenEmpty: true }],
            ]) {
                scopedIt(`auto-creates an empty object for ${description}`, async () => {
                    const rendered = renderInline({ ...options, initialValues: initialValues() });
                    await loadFieldObjects(rendered);

                    expectAutoCreated(rendered);
                });
            }

            for (const [description, options] of [
                ["an optional inline", { required: false }],
                ["an optional inline with autoCreateWhenEmpty false", { required: false, autoCreateWhenEmpty: false }],
            ]) {
                scopedIt(`starts ${description} empty, with its Create button`, async () => {
                    const rendered = renderInline({ ...options, initialValues: initialValues() });
                    await loadFieldObjects(rendered);

                    expectStartsEmpty(rendered);
                });
            }

            scopedIt("does not auto-create an object for a read-only inline whose field is required", async () => {
                const rendered = renderInline({ required: true, readOnly: true, initialValues: initialValues() });
                await loadFieldObjects(rendered);

                expect(rendered.form.state.values.contact).toBeNull();
                expect(rendered.wrapper.find("input").exists()).toBe(false);
            });

            scopedIt("adds the object when the user clicks Create on an optional inline", async () => {
                const rendered = renderInline({ required: false, initialValues: initialValues() });
                await loadFieldObjects(rendered);
                await rendered.wrapper
                    .findAll("button")
                    .find((button) => button.text() === "Create")
                    .trigger("click");
                await flushPromises();

                expect(rendered.form.state.values.contact).toEqual({});
                expect(rendered.form.state.anyModified).toBe(true);
                expect(rendered.wrapper.find("input").exists()).toBe(true);
            });
        });
    }
});
