import { scopedIt } from "@tests/unit/utils.js";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FieldSetStackedInline from "@vueda/form/field-set/FieldSetStackedInline.vue";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import FilterForm from "@vueda/form/filter/FilterForm.vue";
import FormModel from "@vueda/form/form-model/FormModel.vue";
import { useForm } from "@vueda/use/useForm.js";
import { useSubForm } from "@vueda/use/useSubForm.js";
import { FilterModelSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, provide, reactive, ref } from "vue";

enableAutoUnmount(afterEach);

vi.mock("@sentry/vue", () => ({ captureException: vi.fn() }));

// The real form context, form model, inline field sets, and field renderers. Only model metadata and the table
// breakpoint are isolated.
const config = reactive({
    displayFields: ["title", "lines"],
    fieldDetails: {
        title: { name: "title", label: "Title", typeSerializer: "CharField", required: false },
        lines: { name: "lines", label: "Lines", many: true, readOnly: false },
    },
    expand: ["lines"],
    expandDetails: {
        lines: {
            f: {
                id: { label: "ID", typeSerializer: "IntegerField", readOnly: true },
                name: { label: "Name", typeSerializer: "CharField", required: false },
            },
        },
    },
});
vi.mock("@vueda/use/useModelConfig.js", () => ({ useModelConfig: () => ({ config }) }));
const isTable = ref(true);
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => isTable }),
}));

const BoomWidget = defineComponent({
    name: "BoomWidget",
    setup: () => () => {
        throw new Error("widget blew up");
    },
});
const OkWidget = defineComponent({ name: "OkWidget", setup: () => () => h("span", { "data-qa": "ok-widget" }) });

const savedRows = [
    { id: 1, name: "First line" },
    { id: 2, name: "Second line" },
];

/**
 * Mounts a form whose `title` field and `lines` inline rows render through `FieldRenderer`. `widgetComponents` maps
 * a field path to the widget it renders with, and stays reactive so a test can swap a failed widget for a working
 * one. `shown` unmounts the form model while the form context stays.
 */
async function mountForm(layout, { widgets = {}, rows = savedRows } = {}) {
    isTable.value = layout !== "cards";
    const widgetComponents = reactive(Object.fromEntries(Object.entries(widgets).map(([k, w]) => [k, () => w])));
    const shown = ref(true);
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues: { title: "", lines: rows } }));
                return () =>
                    shown.value
                        ? h(FormModel, {
                              app: "store",
                              model: "invoice",
                              view: "update",
                              fieldComponents: {
                                  lines: () => (layout === "stacked" ? FieldSetStackedInline : FieldSetTabularInline),
                              },
                              fieldProps: { lines: { hidable: false } },
                              widgetComponents,
                          })
                        : null;
            },
        }),
    );
    await settle();
    return { wrapper, form, widgetComponents, shown };
}

async function settle() {
    await vi.dynamicImportSettled();
    await flushPromises();
}

const failurePaths = (form) => Object.keys(form.state.renderFailures).filter((path) => form.state.renderFailures[path]);

describe("FieldRenderer render failures in the form context", () => {
    let errorSpy;
    beforeEach(() => {
        errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    });
    afterEach(() => {
        errorSpy.mockRestore();
    });

    scopedIt("reports nothing while every field renders", async () => {
        const { form } = await mountForm("stacked");
        expect(form.state.renderFailures).toEqual({});
        expect(form.state.renderErrored).toBe(false);
        expect(form.state.renderError).toBe(null);
    });

    scopedIt("names a failed top-level field by path and label", async () => {
        const { wrapper, form } = await mountForm("stacked", { widgets: { title: BoomWidget } });
        expect(wrapper.find('[data-qa="field-renderer-error"]').exists()).toBe(true);
        expect(form.state.renderFailures).toEqual({
            title: { path: "title", label: "Title", error: expect.objectContaining({ message: "widget blew up" }) },
        });
        expect(form.state.renderErrored).toBe(true);
        expect(form.state.renderError).toBe(form.state.renderFailures.title.error);
    });

    scopedIt("leaves the registry when the field recovers", async () => {
        const { form, widgetComponents } = await mountForm("stacked", { widgets: { title: BoomWidget } });
        expect(failurePaths(form)).toEqual(["title"]);
        widgetComponents.title = () => OkWidget;
        await settle();
        expect(failurePaths(form)).toEqual([]);
        expect(form.state.renderErrored).toBe(false);
    });

    scopedIt("leaves the registry when the field unmounts", async () => {
        const { form, shown } = await mountForm("stacked", { widgets: { title: BoomWidget } });
        expect(failurePaths(form)).toEqual(["title"]);
        shown.value = false;
        await settle();
        expect(failurePaths(form)).toEqual([]);
        expect(form.state.renderErrored).toBe(false);
    });

    describe.each(["stacked", "table", "cards"])("%s inline", (layout) => {
        // The outer form owns submit, so a row field reports there under its row path, the same key that the
        // server's errors and `showsErrors` use for that field.
        scopedIt("reports a failed row field on the outer form under its row path", async () => {
            const { form } = await mountForm(layout, { widgets: { "lines.name": BoomWidget } });
            expect(failurePaths(form).sort()).toEqual(["lines[0].name", "lines[1].name"]);
            expect(form.state.renderFailures["lines[1].name"]).toEqual({
                path: "lines[1].name",
                label: "Name",
                error: expect.objectContaining({ message: "widget blew up" }),
            });
        });

        scopedIt("moves a row field's failure to its new path when a row above it is removed", async () => {
            const rows = [{ name: "Unsaved" }, ...savedRows];
            const { wrapper, form } = await mountForm(layout, { widgets: { "lines.name": BoomWidget }, rows });
            expect(failurePaths(form).sort()).toEqual(["lines[0].name", "lines[1].name", "lines[2].name"]);
            const deleteButton = wrapper.findAll("button").find((button) => button.text() === "Delete");
            await deleteButton.trigger("click");
            await settle();
            expect(form.state.values.lines).toEqual(savedRows);
            expect(failurePaths(form).sort()).toEqual(["lines[0].name", "lines[1].name"]);
        });
    });

    describe("filter form", () => {
        const PassThroughField = defineComponent({
            name: "PassThroughField",
            setup:
                (_p, { slots }) =>
                () =>
                    h("div", slots.default?.()),
        });

        // `subFormPath` puts a `useSubForm` at that path between the form and the filter form.
        async function mountFilterForm(applyFilter, { subFormPath = null } = {}) {
            let form;
            let subForm;
            const SubFormHost = defineComponent({
                setup(_p, { slots }) {
                    subForm = useSubForm({ parentPath: subFormPath });
                    return () => slots.default();
                },
            });
            const wrapper = mount(
                defineComponent({
                    setup() {
                        form = useForm(reactive({ initialValues: subFormPath ? { [subFormPath]: {} } : {} }));
                        provide(
                            FilterModelSymbol,
                            reactive({
                                theme: {},
                                fieldComponents: { status: PassThroughField },
                                widgetComponents: { status: BoomWidget },
                                filterableDetails: { status: { label: "Status" } },
                                fieldProps: {},
                                widgetProps: {},
                            }),
                        );
                        const filterForm = () =>
                            h(FilterForm, { filterName: "status", filterLabel: "Status", applyFilter });
                        return () => (subFormPath ? h(SubFormHost, null, { default: filterForm }) : filterForm());
                    },
                }),
            );
            await settle();
            return { wrapper, form, subForm };
        }

        // A filter form is a read surface, so a failed field reports without changing whether it applies.
        scopedIt("reports a failed filter field and still applies", async () => {
            const applyFilter = vi.fn((event) => event?.preventDefault?.());
            const { wrapper, form } = await mountFilterForm(applyFilter);
            expect(form.state.renderFailures).toEqual({
                status: {
                    path: "status",
                    label: "Status",
                    error: expect.objectContaining({ message: "widget blew up" }),
                },
            });
            const apply = wrapper.get('button[type="submit"]');
            expect(apply.attributes("disabled")).toBeUndefined();
            await wrapper.get("form").trigger("submit");
            expect(applyFilter).toHaveBeenCalled();
        });

        // The entry's `path` is the key it is filed under, so it names the same field as `errors` and `showsErrors`.
        scopedIt("reports a failed field inside a sub-form with its prefixed path", async () => {
            const { form, subForm } = await mountFilterForm(vi.fn(), { subFormPath: "child" });
            const expected = {
                "child.status": {
                    path: "child.status",
                    label: "Status",
                    error: expect.objectContaining({ message: "widget blew up" }),
                },
            };
            expect(form.state.renderFailures).toEqual(expected);
            expect(subForm.state.renderFailures).toEqual(expected);
            expect(subForm.state.renderErrored).toBe(true);
            expect(subForm.state.renderError).toBe(form.state.renderError);
        });
    });
});
