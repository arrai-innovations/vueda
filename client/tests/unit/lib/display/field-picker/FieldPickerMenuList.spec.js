import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";

vi.mock("@vueda/use/useIcons.js", () => ({
    ICON_OVERRIDE_PROPS: {},
    useIcons: () => (name) => (name === "check" ? { component: "i", props: { "data-qa": "check" } } : null),
}));

const { makeUseThemeMock } = await vi.hoisted(() => import("@tests/unit/themeStub.js"));
const mockedUseTheme = makeUseThemeMock({ slotResolver: (key) => key });
vi.mock("@vueda/use/useTheme.js", () => ({
    useTheme: mockedUseTheme,
    THEME_OVERRIDE_PROPS: {},
    mergeTheme: (...themes) => Object.assign({}, ...themes),
}));

let FieldPickerMenuList;

beforeEach(async () => {
    FieldPickerMenuList = (await import("@vueda/display/field-picker/FieldPickerMenuList.vue")).default;
});

afterEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
});

const items = [
    { value: "a", label: "Alpha" },
    { value: "b", label: "Beta" },
];

describe("lib/display/field-picker/FieldPickerMenuList.vue", () => {
    scopedIt("renders one row per item, labeled, under a qa namespace", () => {
        const wrapper = mount(FieldPickerMenuList, { props: { items, eyebrow: "Add sort", qa: "sort-add-menu" } });
        const rows = wrapper.findAll('[data-qa="sort-add-menu-item"]');
        expect(rows.map((row) => row.text())).toEqual(["Alpha", "Beta"]);
    });

    scopedIt("emits pick with the field value when a row is clicked", async () => {
        const wrapper = mount(FieldPickerMenuList, { props: { items, qa: "sort-add-menu" } });
        await wrapper.findAll('[data-qa="sort-add-menu-item"]')[1].trigger("click");
        expect(wrapper.emitted("pick")[0][0]).toBe("b");
    });

    scopedIt("shows the empty state with no items", () => {
        const wrapper = mount(FieldPickerMenuList, {
            props: { items: [], emptyText: "All fields sorted.", qa: "sort-add-menu" },
        });
        expect(wrapper.findAll('[data-qa="sort-add-menu-item"]')).toHaveLength(0);
        const empty = wrapper.get('[data-qa="sort-add-menu-empty"]');
        expect(empty.text()).toBe("All fields sorted.");
    });

    scopedIt("omits the eyebrow while it is empty", () => {
        const wrapper = mount(FieldPickerMenuList, { props: { items, qa: "sort-add-menu" } });
        expect(wrapper.find(".eyebrow").exists()).toBe(false);
    });

    scopedIt("renders grouped rows under one heading per group, in first-seen order", () => {
        const wrapper = mount(FieldPickerMenuList, {
            props: {
                qa: "actions",
                items: [
                    { value: "delete", label: "Delete", group: "Bulk actions" },
                    { value: "approve", label: "Approve", group: "Workflow" },
                    { value: "export", label: "Export", group: "Bulk actions" },
                ],
            },
        });
        const order = wrapper.findAll('[data-qa="actions-group"], [data-qa="actions-item"]').map((node) => node.text());
        expect(order).toEqual(["Bulk actions", "Delete", "Export", "Workflow", "Approve"]);
    });

    scopedIt("labels each group with its heading", () => {
        const wrapper = mount(FieldPickerMenuList, {
            props: {
                qa: "actions",
                items: [
                    { value: "delete", label: "Delete", group: "Bulk actions" },
                    { value: "approve", label: "Approve", group: "Workflow" },
                ],
            },
        });
        const groups = wrapper.findAll('[role="group"]');
        expect(groups.map((group) => group.find('[data-qa="actions-item"]').text())).toEqual(["Delete", "Approve"]);
        const labels = groups.map((group) => wrapper.get(`#${group.attributes("aria-labelledby")}`).text());
        expect(labels).toEqual(["Bulk actions", "Workflow"]);
    });

    scopedIt("renders no heading for rows without a group", () => {
        const wrapper = mount(FieldPickerMenuList, { props: { items, qa: "sort-add-menu" } });
        expect(wrapper.find('[data-qa="sort-add-menu-group"]').exists()).toBe(false);
        expect(wrapper.find('[role="group"]').exists()).toBe(false);
    });

    scopedIt("marks a disabled row aria-disabled, keeps it focusable, and emits no pick for it", async () => {
        const wrapper = mount(FieldPickerMenuList, {
            props: { qa: "actions", items: [{ value: "delete", label: "Delete", disabled: true }, ...items] },
        });
        const [disabledRow, enabledRow] = wrapper.findAll('[data-qa="actions-item"]');
        expect(disabledRow.attributes("aria-disabled")).toBe("true");
        expect(disabledRow.attributes("disabled")).toBeUndefined();
        expect(enabledRow.attributes("aria-disabled")).toBeUndefined();
        await disabledRow.trigger("click");
        expect(wrapper.emitted("pick")).toBeUndefined();
        await enabledRow.trigger("click");
        expect(wrapper.emitted("pick")[0][0]).toBe("a");
    });

    scopedIt("exposes the checked state of a row that carries one, and marks a checked row with an icon", async () => {
        const wrapper = mount(FieldPickerMenuList, {
            props: {
                qa: "columns",
                items: [
                    { value: "a", label: "Alpha", checked: true },
                    { value: "b", label: "Beta", checked: false },
                ],
            },
        });
        const rows = wrapper.findAll('[data-qa="columns-item"]');
        expect(rows.map((row) => row.attributes("role"))).toEqual(["checkbox", "checkbox"]);
        expect(rows.map((row) => row.attributes("aria-checked"))).toEqual(["true", "false"]);
        expect(rows.map((row) => row.find('[data-qa="check"]').exists())).toEqual([true, false]);
        expect(rows.map((row) => row.find(".itemCheck").exists())).toEqual([true, true]);

        await rows[1].trigger("click");
        expect(wrapper.emitted("pick")[0][0]).toBe("b");
        expect(rows[1].attributes("aria-checked")).toBe("false");
    });

    scopedIt("keeps a row without a checked state a plain button", () => {
        const wrapper = mount(FieldPickerMenuList, { props: { items, qa: "sort-add-menu" } });
        const row = wrapper.get('[data-qa="sort-add-menu-item"]');
        expect(row.attributes("role")).toBeUndefined();
        expect(row.attributes("aria-checked")).toBeUndefined();
        expect(row.find(".itemCheck").exists()).toBe(false);
    });
});
