import { enableAutoUnmount, mount } from "@vue/test-utils";
import ObjectsGrid from "@vueda/objects-grid/ObjectsGrid.vue";
import "@vueda/theme/vueda-tailwind/form/FieldSetTabularInline.theme.js";
import { getTheme } from "@vueda/use/themeRegistry.js";
import { createPinia } from "pinia";
import { h, nextTick } from "vue";

// A failing test still unmounts, so its grid never leaks into the next test.
enableAutoUnmount(afterEach);

// Sub-pixel rounding can put adjacent boxes a fraction of a pixel apart.
const TOLERANCE = 0.5;

const FIELDS = [
    { name: "id", label: "ID" },
    { name: "code", label: "Code" },
    { name: "name", label: "Name" },
];

const OBJECTS = [
    { id: 1, code: "BEARING", name: "Bearing" },
    { id: 2, code: "FASTENER", name: "Fastener" },
    { id: 3, code: "GEAR", name: "Gear" },
];

const mountGrid = ({ width = "1200px", props = {}, slots = {} } = {}) =>
    mount(
        {
            render: () =>
                h("div", { "data-qa": "host", style: { width } }, [
                    h(ObjectsGrid, { fields: FIELDS, objectsInOrder: OBJECTS, tableBreakpoint: "xs", ...props }, slots),
                ]),
        },
        { attachTo: document.body, global: { plugins: [createPinia()] } },
    );

const nextFrame = () => new Promise((resolve) => requestAnimationFrame(() => resolve()));

const settle = async () => {
    await nextTick();
    await nextFrame();
};

const host = () => document.querySelector("[data-qa=host]");
const root = () => document.querySelector("[data-qa=objects-grid-root]");
const table = () => document.querySelector("[data-qa=objects-grid-table]");
const headerRow = () => document.querySelector("[data-qa=objects-grid-header-row]");
const bodyRows = () => [...document.querySelectorAll("[data-qa=objects-grid-row]")];
const headerWidths = () =>
    [...document.querySelectorAll("[data-qa=objects-grid-header]")].map((cell) => cell.getBoundingClientRect().width);
const afterStyle = (row) => getComputedStyle(row, "::after");

// The widths that the columns take when the grid has no spare width to share out.
const contentWidths = async () => {
    host().style.width = "max-content";
    await settle();
    const widths = headerWidths();
    host().style.width = "1200px";
    await settle();
    return widths;
};

describe("ObjectsGrid table layout in a browser", () => {
    it("sizes each column to its content and leaves the spare width after the last column", async () => {
        mountGrid();
        await settle();

        const expected = await contentWidths();
        const actual = headerWidths();
        actual.forEach((width, index) => expect(width).toBeCloseTo(expected[index], 0));

        const cells = [...document.querySelectorAll("[data-qa=objects-grid-header]")];
        const lastRight = cells.at(-1).getBoundingClientRect().right;
        expect(lastRight).toBeLessThan(root().getBoundingClientRect().right - 600);
        expect(cells[0].getBoundingClientRect().left).toBeCloseTo(root().getBoundingClientRect().left, 0);
    });

    it("carries the header and row dividers to the right edge of the root", async () => {
        mountGrid();
        await settle();

        const rootRect = root().getBoundingClientRect();
        expect(table().getBoundingClientRect().width).toBeCloseTo(root().clientWidth, 0);
        for (const row of [headerRow(), ...bodyRows()]) {
            expect(Math.abs(row.getBoundingClientRect().right - rootRect.right)).toBeLessThanOrEqual(TOLERANCE);
            expect(afterStyle(row).display).toBe("table-cell");
        }
        expect(parseFloat(afterStyle(headerRow()).borderBottomWidth)).toBeGreaterThan(0);
        expect(parseFloat(afterStyle(bodyRows()[0]).borderBottomWidth)).toBeGreaterThan(0);
        // The root edge closes the grid below the last row, so the last row has no divider.
        expect(parseFloat(afterStyle(bodyRows().at(-1)).borderBottomWidth)).toBe(0);
        const lastCell = bodyRows().at(-1).querySelector("[data-field]");
        expect(parseFloat(getComputedStyle(lastCell).borderBottomWidth)).toBe(0);
    });

    it("keeps one ARIA column for each field", async () => {
        mountGrid();
        await settle();

        expect(headerRow().querySelectorAll("[role=columnheader]")).toHaveLength(FIELDS.length);
        expect(headerRow().children).toHaveLength(FIELDS.length);
        for (const row of bodyRows()) {
            expect(row.querySelectorAll("[role=cell]")).toHaveLength(FIELDS.length);
        }
    });

    it("overflows into the root's horizontal scroll and divides the scrolled width", async () => {
        const wide = OBJECTS.map((obj) => ({ ...obj, name: `${obj.name} ${"wide ".repeat(40)}` }));
        mountGrid({ width: "400px", props: { objectsInOrder: wide } });
        await settle();

        expect(root().scrollWidth).toBeGreaterThan(root().clientWidth);
        const tableWidth = table().getBoundingClientRect().width;
        expect(tableWidth).toBeCloseTo(root().scrollWidth, 0);
        for (const row of [headerRow(), ...bodyRows()]) {
            expect(row.getBoundingClientRect().width).toBeCloseTo(tableWidth, 0);
        }
    });

    it("spans the empty-state cell across the full width", async () => {
        mountGrid({ props: { objectsInOrder: [] } });
        await settle();

        const cell = document.querySelector("[data-qa=objects-grid-empty]");
        const emptyRow = cell.parentElement;
        expect(afterStyle(emptyRow).display).toBe("none");
        expect(cell.getBoundingClientRect().width).toBeCloseTo(root().clientWidth, 0);
        expect(headerRow().getBoundingClientRect().width).toBeCloseTo(root().clientWidth, 0);
    });

    it("applies a width that a consumer sets through tableFieldClasses", async () => {
        mountGrid({ props: { tableFieldClasses: { code: "w-64" } } });
        await settle();

        const codeCell = bodyRows()[0].querySelector("[data-field=code]");
        expect(codeCell.getBoundingClientRect().width).toBeCloseTo(256, 0);
    });

    it("applies a width that a consumer sets on a header through tableHeaderClasses", async () => {
        mountGrid({ props: { tableHeaderClasses: { code: "w-64" } } });
        await settle();

        const header = headerRow().querySelector("[data-header=code]");
        expect(header.getBoundingClientRect().width).toBeCloseTo(256, 0);
    });

    it("applies a width that a theme override sets on the body cells", async () => {
        mountGrid({ props: { themeOverride: { ObjectsGridBodyCell: { root: { class: "w-64" } } } } });
        await settle();

        for (const width of headerWidths()) {
            expect(width).toBeCloseTo(256, 0);
        }
    });

    it("keeps full-width widgets at the column width under the tabular inline cell theme", async () => {
        const { themeOverride } = getTheme().FieldSetTabularInline;
        mountGrid({
            props: { themeOverride },
            slots: { field: () => h("input", { class: "w-full", "data-qa": "widget" }) },
        });
        await settle();

        const widgets = [...document.querySelectorAll("[data-qa=widget]")];
        expect(widgets).toHaveLength(OBJECTS.length * FIELDS.length);
        // `min-w-36` is 144px. Each cell sits at that floor, so its widget does not stretch.
        for (const widget of widgets) {
            const cell = widget.closest("[data-field]");
            expect(cell.getBoundingClientRect().width).toBeCloseTo(144, 0);
        }
        const lastRight = headerRow().querySelectorAll("[role=columnheader]")[FIELDS.length - 1];
        expect(lastRight.getBoundingClientRect().right).toBeLessThan(root().getBoundingClientRect().right - 600);
    });
});
