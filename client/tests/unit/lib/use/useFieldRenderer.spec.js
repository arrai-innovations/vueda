import { scopedIt, withSetup } from "@tests/unit/utils.js";
import { availableWidgets } from "@vueda/utils/formLookups.js";
import flushPromises from "flush-promises";

vi.mock("@vueda/use/useTheme.js", () => ({
    mergeTheme: vi.fn((...themes) => Object.assign({}, ...themes)),
}));
vi.mock("@vueda/utils/formLookups.js", async () => {
    const actual = await vi.importActual("@vueda/utils/formLookups.js");
    return {
        ...actual,
        availableWidgets: { WidgetUnmapped: { name: "WidgetUnmapped" } },
    };
});

describe("lib/use/useFieldRenderer.js", () => {
    let vue, useFieldRenderer;
    beforeEach(async () => {
        vue = await vi.importActual("vue");
        useFieldRenderer = (await vi.importActual("@vueda/use/useFieldRenderer.js")).useFieldRenderer;
    });
    afterEach(() => {
        vi.clearAllMocks();
    });

    scopedIt("computes props and slot names without field context", async () => {
        const props = vue.reactive({
            formModelName: "foo",
            themeOverride: { b: 2 },
            formModel: {
                fieldComponents: { foo: "FieldFoo" },
                widgetComponents: {},
                fieldDetails: { foo: { label: "Foo" } },
                fieldProps: { foo: { themeOverride: { a: 1 } } },
                widgetProps: { foo: { themeOverride: { c: 3 } } },
            },
            objectGridFieldSlotProps: { value: "val" },
        });
        const attrs = { id: "id1", class: "cls", other: "attr" };
        const slots = { custom: () => {}, default: () => {}, [`field(foo)`]: () => {} };
        const result = await withSetup(() => useFieldRenderer(props, attrs, slots));

        expect(result.fieldSlotName.value).toBe("field(foo)");
        expect(result.widgetSlotName.value).toBe("widget(foo)");
        expect(result.widgetComponent.value).toEqual(availableWidgets.WidgetUnmapped);
        // Outside a fieldset, a plain undotted identity has nothing to protect from lodash nesting,
        // so it passes through unchanged: this is the same raw key `useForm`'s `errors`, `messages`,
        // and `touched` maps use, so a server error or touched-state lookup for this field agrees
        // with its value path.
        expect(result.fieldProps.value.name).toBe("foo");
        expect(result.fieldProps.value.modelValue).toBe("val");
        expect(result.fieldProps.value.hidden).toBe(false);
        expect(result.remainingSlots.value).toEqual(["custom"]);
        expect(result.fieldProps.value.themeOverride).toEqual({ a: 1, b: 2 });
        expect(result.widgetProps.value.themeOverride).toEqual({ a: 1, c: 3, b: 2 });
    });

    scopedIt("overrides label visibility only on the field and otherwise preserves model configuration", async () => {
        const props = vue.reactive({
            formModelName: "quantity",
            formModel: {
                fieldComponents: {},
                widgetComponents: {},
                fieldDetails: { quantity: { label: "Quantity" } },
                fieldProps: { quantity: { hideLabel: true } },
                widgetProps: {},
            },
            objectGridFieldSlotProps: {},
        });
        const result = await withSetup(() => useFieldRenderer(props, {}, {}));
        expect(result.fieldProps.value.hideLabel).toBe(true);
        props.hideLabel = false;
        expect(result.fieldProps.value.hideLabel).toBe(false);
        props.hideLabel = true;
        expect(result.fieldProps.value.hideLabel).toBe(true);
        expect(result.widgetProps.value).not.toHaveProperty("hideLabel");
    });

    describe("grid cell context", () => {
        const cellContext = { value: "Saved", rowIndex: 0, pk: 1, isTableLayout: true, doCreate: () => {} };
        const makeProps = (fieldComponent, widgetComponent) =>
            vue.reactive({
                formModelName: "description",
                formModel: {
                    fieldComponents: { description: vue.markRaw(fieldComponent) },
                    widgetComponents: { description: vue.markRaw(widgetComponent) },
                    fieldDetails: { description: { label: "Description" } },
                    fieldProps: {},
                    widgetProps: {},
                },
                objectGridFieldSlotProps: { ...cellContext },
            });

        scopedIt("passes only the cell keys that the field and the widget declare as props", async () => {
            const field = { name: "CustomField", props: { pk: Number } };
            const widget = { name: "CustomWidget", props: ["row-index", "doCreate"] };
            const result = await withSetup(() => useFieldRenderer(makeProps(field, widget), {}, {}));
            expect(result.fieldProps.value).toMatchObject({ pk: 1, modelValue: "Saved" });
            expect(result.fieldProps.value).not.toHaveProperty("rowIndex");
            expect(result.fieldProps.value).not.toHaveProperty("isTableLayout");
            expect(result.fieldProps.value).not.toHaveProperty("doCreate");
            expect(result.widgetProps.value).toMatchObject({ rowIndex: 0, doCreate: cellContext.doCreate });
            expect(result.widgetProps.value).not.toHaveProperty("pk");
            expect(result.widgetProps.value).not.toHaveProperty("isTableLayout");
        });

        scopedIt("never passes the cell value to the widget", async () => {
            const widget = { name: "CustomWidget", props: { value: String } };
            const result = await withSetup(() => useFieldRenderer(makeProps({}, widget), {}, {}));
            // A widget reads its value from its field. A `value` attr would land on the native input and
            // overwrite what the user typed whenever the row re-renders.
            expect(result.widgetProps.value).not.toHaveProperty("value");
        });

        scopedIt("still derives the row's value path from an undeclared rowIndex", async () => {
            const fieldSetContext = { state: { name: "lines", formModelName: "lines" } };
            const props = makeProps({ props: {} }, { props: {} });
            props.formModelName = "lines.description";
            props.formModel.fieldComponents["lines.description"] = props.formModel.fieldComponents.description;
            props.formModel.widgetComponents["lines.description"] = props.formModel.widgetComponents.description;
            props.fieldsetStackedInlineProps = {};
            const result = await withSetup(() => useFieldRenderer(props, {}, {}, fieldSetContext));
            expect(result.fieldProps.value.name).toBe("lines[0].description");
            expect(result.fieldProps.value).not.toHaveProperty("rowIndex");
        });

        scopedIt("passes a declared cell key to an async widget once it has loaded", async () => {
            const widget = vue.defineAsyncComponent(async () => ({ name: "AsyncWidget", props: { rowIndex: Number } }));
            const result = await withSetup(() => useFieldRenderer(makeProps({ props: {} }, widget), {}, {}));
            await flushPromises();
            expect(result.widgetProps.value).toMatchObject({ rowIndex: 0 });
            expect(result.widgetProps.value).not.toHaveProperty("pk");
        });

        scopedIt("passes every cell key to a functional widget with no props option", async () => {
            const widget = () => null;
            const result = await withSetup(() => useFieldRenderer(makeProps({ props: {} }, widget), {}, {}));
            expect(result.widgetProps.value).toMatchObject({ rowIndex: 0, pk: 1, isTableLayout: true });
            expect(result.widgetProps.value).not.toHaveProperty("value");
        });
    });

    scopedIt("reports a component resolution failure as field error state", async () => {
        const props = vue.reactive({
            formModelName: "foo",
            formModel: {
                fieldComponents: { foo: "FieldFoo" },
                get widgetComponents() {
                    throw new Error('No widget component named "WidgetNope" for field "foo" in app "a" model "b"');
                },
                fieldDetails: {},
                fieldProps: {},
                widgetProps: {},
            },
            objectGridFieldSlotProps: {},
        });
        const result = await withSetup(() => useFieldRenderer(props, {}, {}));

        expect(result.errored.value).toBe(true);
        expect(result.error.value.message).toContain('No widget component named "WidgetNope"');
        // No widget resolved, so the phrase names the field alone.
        expect(result.renderFailureText.value).toBe('rendering the "foo" field');
        expect(result.fieldComponent.value).toBeNull();
        expect(result.widgetComponent.value).toBeNull();
    });

    scopedIt("reports no error and names the widget when resolution succeeds", async () => {
        const props = vue.reactive({
            formModelName: "foo",
            formModel: {
                fieldComponents: { foo: "FieldFoo" },
                widgetComponents: { foo: { name: "WidgetTextInput" } },
                fieldDetails: {},
                fieldProps: {},
                widgetProps: {},
            },
            objectGridFieldSlotProps: {},
        });
        const result = await withSetup(() => useFieldRenderer(props, {}, {}));

        expect(result.errored.value).toBe(false);
        expect(result.error.value).toBeNull();
        expect(result.renderFailureText.value).toBe('rendering the "foo" field with WidgetTextInput');
    });

    scopedIt("computes fieldValuePath for object grid rows", async () => {
        const fieldSetContext = { state: vue.reactive({ name: "items", formModelName: "items" }) };
        const props = vue.reactive({
            formModelName: "items.name",
            formModel: {
                fieldComponents: { "items.name": "FieldString" },
                widgetComponents: {},
                fieldDetails: {},
                fieldProps: { "items.name": {} },
                widgetProps: { "items.name": {} },
            },
            objectGridFieldSlotProps: { rowIndex: 2, value: "v" },
        });
        const result = await withSetup(() => useFieldRenderer(props, {}, {}, fieldSetContext));
        expect(result.fieldValuePath.value).toBe("items[2].name");

        props.objectGridFieldSlotProps.rowIndex = 3;
        await flushPromises();
        expect(result.fieldValuePath.value).toBe("items[3].name");
    });

    describe("fieldProps prop", () => {
        const makeProps = (overrides = {}) =>
            vue.reactive({
                formModelName: "foo",
                formModel: {
                    fieldComponents: { foo: "FieldFoo" },
                    widgetComponents: {},
                    fieldDetails: {},
                    fieldProps: { foo: { label: "Config", help: "From config", themeOverride: { a: 1 } } },
                    widgetProps: { foo: { themeOverride: { c: 3 } } },
                },
                objectGridFieldSlotProps: {},
                ...overrides,
            });

        scopedIt("applies props that only the prop sets", async () => {
            const props = makeProps({ fieldProps: { placeholder: "From prop" } });
            const result = await withSetup(() => useFieldRenderer(props, {}, {}));
            expect(result.fieldProps.value.placeholder).toBe("From prop");
            expect(result.fieldProps.value.help).toBe("From config");
        });

        scopedIt("wins over the form model's field props and attrs for the same key", async () => {
            const props = makeProps({ fieldProps: { label: "Prop" } });
            const result = await withSetup(() => useFieldRenderer(props, { label: "Attr" }, {}));
            expect(result.fieldProps.value.label).toBe("Prop");
        });

        scopedIt("does not replace the props that the renderer computes", async () => {
            const props = makeProps({ fieldProps: { name: "other", formModelName: "other", hidden: true } });
            const result = await withSetup(() => useFieldRenderer(props, {}, {}));
            expect(result.fieldProps.value.name).toBe("foo");
            expect(result.fieldProps.value.formModelName).toBe("foo");
            expect(result.fieldProps.value.hidden).toBe(false);
        });

        scopedIt("keeps the form model's readOnly", async () => {
            const props = makeProps({ fieldProps: { readOnly: false } });
            props.formModel.fieldProps.foo.readOnly = true;
            const result = await withSetup(() => useFieldRenderer(props, {}, {}));
            expect(result.fieldProps.value.readOnly).toBe(true);
            const editable = await withSetup(() =>
                useFieldRenderer(makeProps({ fieldProps: { readOnly: true } }), {}, {}),
            );
            expect(editable.fieldProps.value).not.toHaveProperty("readOnly");
        });

        scopedIt("composes its themeOverride with the form model's for the field and the widget", async () => {
            const props = makeProps({ fieldProps: { themeOverride: { p: 4 } }, themeOverride: { b: 2 } });
            const result = await withSetup(() => useFieldRenderer(props, {}, {}));
            expect(result.fieldProps.value.themeOverride).toEqual({ a: 1, p: 4, b: 2 });
            expect(result.widgetProps.value.themeOverride).toEqual({ a: 1, p: 4, c: 3, b: 2 });
        });

        scopedIt("layers its themeOverride after the form model's and before the component's", async () => {
            const props = makeProps({
                fieldProps: { themeOverride: { a: "prop", b: "prop" } },
                themeOverride: { b: "component" },
            });
            const result = await withSetup(() => useFieldRenderer(props, {}, {}));
            expect(result.fieldProps.value.themeOverride).toEqual({ a: "prop", b: "component" });
        });

        scopedIt("leaves the field props unchanged when the prop is empty", async () => {
            const attrs = { id: "id1", class: "cls" };
            const withoutProp = await withSetup(() => useFieldRenderer(makeProps(), attrs, {}));
            const withEmptyProp = await withSetup(() => useFieldRenderer(makeProps({ fieldProps: {} }), attrs, {}));
            const expected = {
                label: "Config",
                help: "From config",
                id: "id1",
                name: "foo",
                formModelName: "foo",
                modelValue: undefined,
                hidden: false,
                themeOverride: { a: 1 },
            };
            expect(withoutProp.fieldProps.value).toEqual(expected);
            expect(withEmptyProp.fieldProps.value).toEqual(expected);
            expect(withEmptyProp.widgetProps.value.themeOverride).toEqual({ a: 1, c: 3 });
        });
    });
});
