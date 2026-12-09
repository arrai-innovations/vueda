import { enableAutoUnmount, mount } from "@vue/test-utils";
import FilterChip from "@vueda/form/filter/FilterChip.vue";
import FilterMenu from "@vueda/form/filter/FilterMenu.vue";
import { useFilter } from "@vueda/use/useFilter.js";
import { createPinia } from "pinia";
import { page, userEvent } from "vitest/browser";
import { h, reactive, ref } from "vue";

// A failing test still unmounts, so its popover never leaks into the next test.
enableAutoUnmount(afterEach);

// The theme's filter popover width: `w-80`.
const POPOVER_WIDTH = 320;
// The page gutter that a popover keeps from the viewport edge on a narrow screen.
const GUTTER = 16;
// Sub-pixel rounding can put edges a fraction of a pixel apart.
const TOLERANCE = 0.5;

const DESKTOP = { width: 1280, height: 800 };
const PHONE = { width: 390, height: 844 };
const NARROW_PHONE = { width: 320, height: 640 };

const CHOICES = [
    { value: "apex", label: "Apex Components Pty Ltd" },
    { value: "euro", label: "EuroBearings GmbH" },
    { value: "pacific", label: "Pacific Fasteners Ltd." },
];

// A multiple-choice filter renders a combobox, and a single-choice filter renders a select.
const FILTERS = {
    combobox: {
        details: { label: "Suppliers", typeFilter: "MultipleChoiceField", choices: CHOICES },
        value: ["apex"],
        selector: "[data-qa=widget-combobox]",
    },
    select: {
        details: { label: "Supplier", typeFilter: "ChoiceField", choices: CHOICES },
        value: "apex",
        selector: "[data-qa=widget-select-dropdown]",
    },
};

// Provides the filter context that the list view's FilterGroup gives the chips and the menu.
const FilterHost = {
    props: { filterName: { type: String, required: true } },
    setup(props, { slots }) {
        useFilter(
            reactive({
                app: "catalog",
                model: "widget",
                view: "list",
                filterables: [props.filterName],
                filterableDetails: { [props.filterName]: FILTERS[props.filterName].details },
            }),
        );
        return () => slots.default();
    },
};

const mountInHost = (filterName, style, child) =>
    mount(
        {
            render: () => h(FilterHost, { filterName }, () => h("div", { style }, [child()])),
        },
        { attachTo: document.body, global: { plugins: [createPinia()] } },
    );

const mountChip = (filterName, { justify = "flex-start" } = {}) => {
    const filter = FILTERS[filterName];
    const addedFilters = ref([{ field: filterName, value: filter.value }]);
    return mountInHost(filterName, { display: "flex", justifyContent: justify, padding: `40px ${GUTTER}px` }, () =>
        h(FilterChip, {
            filter: addedFilters.value[0],
            filterDetails: filter.details,
            modelValue: addedFilters.value,
            "onUpdate:modelValue": (next) => {
                addedFilters.value = next;
            },
        }),
    );
};

const mountMenu = (filterName) => {
    const addedFilters = ref([]);
    return mountInHost(filterName, { padding: `40px ${GUTTER}px` }, () =>
        h(FilterMenu, {
            filterables: [filterName],
            filterableDetails: { [filterName]: FILTERS[filterName].details },
            modelValue: addedFilters.value,
            "onUpdate:modelValue": (next) => {
                addedFilters.value = next;
            },
        }),
    );
};

const rect = (element) => element.getBoundingClientRect();

// Popovers and lists zoom in when they open, so measure them once their animations finish.
const settled = async (element) => {
    await Promise.all(element.getAnimations({ subtree: true }).map((animation) => animation.finished));
    return element;
};

const chipPopover = () => document.querySelector("[data-slot=popover-content]");
const menuSurface = () => document.querySelector("[data-qa=filter-menu-content]");

// Opens the chip's edit popover and returns its filter field.
const openChip = async (filterName) => {
    await userEvent.click(document.querySelector("[data-qa=filter-chip-edit]"));
    await vi.waitFor(() => expect(chipPopover()?.querySelector(FILTERS[filterName].selector)).toBeTruthy());
    await settled(chipPopover());
    return chipPopover().querySelector(FILTERS[filterName].selector);
};

// Opens the Filters menu, picks the field, and returns its filter field.
const openMenuField = async (filterName) => {
    await userEvent.click(document.querySelector("[data-qa=filter-menu-trigger]"));
    await vi.waitFor(() => expect(document.querySelector("[data-qa=filter-menu-item]")).toBeTruthy());
    await userEvent.click(document.querySelector("[data-qa=filter-menu-item]"));
    await vi.waitFor(() => expect(menuSurface()?.querySelector(FILTERS[filterName].selector)).toBeTruthy());
    await settled(document.body);
    return menuSurface().querySelector(FILTERS[filterName].selector);
};

// The field fills the popover: it is centered, inset on each side only by the popover's padding.
const expectFieldFills = (surface, field) => {
    const outer = rect(surface);
    const inner = rect(field);
    const leftInset = inner.left - outer.left;
    const rightInset = outer.right - inner.right;
    expect(Math.abs(leftInset - rightInset)).toBeLessThanOrEqual(TOLERANCE);
    expect(leftInset).toBeLessThanOrEqual(24);
};

describe("filter popovers at desktop width", () => {
    beforeEach(async () => {
        await page.viewport(DESKTOP.width, DESKTOP.height);
    });

    for (const filterName of Object.keys(FILTERS)) {
        it(`gives the chip's edit popover the theme width, and a ${filterName} fills it`, async () => {
            mountChip(filterName);
            const field = await openChip(filterName);
            expect(rect(chipPopover()).width).toBeCloseTo(POPOVER_WIDTH, 0);
            expectFieldFills(chipPopover(), field);
        });

        it(`gives the Filters menu's drill-in form the same width, and a ${filterName} fills it`, async () => {
            mountMenu(filterName);
            const field = await openMenuField(filterName);
            expect(rect(menuSurface()).width).toBeCloseTo(POPOVER_WIDTH, 0);
            expectFieldFills(menuSurface(), field);
        });
    }

    it("aligns the Filters menu's popover with the trigger's leading edge", async () => {
        mountMenu("select");
        await openMenuField("select");
        const trigger = rect(document.querySelector("[data-qa=filter-menu-trigger]"));
        expect(rect(menuSurface()).left).toBeCloseTo(trigger.left, 0);
    });

    it("keeps the Filters menu's field list at its content width until a field is picked", async () => {
        mountMenu("select");
        await userEvent.click(document.querySelector("[data-qa=filter-menu-trigger]"));
        await vi.waitFor(() => expect(document.querySelector("[data-qa=filter-menu-item]")).toBeTruthy());
        await settled(menuSurface());
        expect(rect(menuSurface()).width).toBeLessThan(POPOVER_WIDTH);
    });

    it("opens the combobox list as wide as the field", async () => {
        mountChip("combobox");
        const field = await openChip("combobox");
        await userEvent.click(field);
        await vi.waitFor(() => expect(document.querySelector("[role=listbox]")).toBeTruthy());
        await settled(document.body);
        expect(rect(document.querySelector("[role=listbox]")).width).toBeCloseTo(rect(field).width, 0);
    });
});

describe("filter popovers on a phone", () => {
    beforeEach(async () => {
        await page.viewport(PHONE.width, PHONE.height);
    });

    for (const justify of ["flex-start", "flex-end"]) {
        it(`keeps the chip's edit popover inside the gutter with the chip at ${justify}`, async () => {
            mountChip("combobox", { justify });
            const field = await openChip("combobox");
            const box = rect(chipPopover());
            expect(box.width).toBeCloseTo(POPOVER_WIDTH, 0);
            expect(box.left).toBeGreaterThanOrEqual(GUTTER - TOLERANCE);
            expect(box.right).toBeLessThanOrEqual(PHONE.width - GUTTER + TOLERANCE);
            expectFieldFills(chipPopover(), field);
        });
    }

    it("narrows the chip's edit popover to the viewport less the gutters when 320px does not fit", async () => {
        await page.viewport(NARROW_PHONE.width, NARROW_PHONE.height);
        mountChip("combobox", { justify: "flex-end" });
        const field = await openChip("combobox");
        const box = rect(chipPopover());
        expect(box.width).toBeCloseTo(NARROW_PHONE.width - 2 * GUTTER, 0);
        expect(box.left).toBeGreaterThanOrEqual(GUTTER - TOLERANCE);
        expect(box.right).toBeLessThanOrEqual(NARROW_PHONE.width - GUTTER + TOLERANCE);
        expectFieldFills(chipPopover(), field);
    });

    it("opens the Filters menu as a full-width panel", async () => {
        mountMenu("combobox");
        await openMenuField("combobox");
        expect(rect(document.querySelector("[role=dialog]")).width).toBeCloseTo(PHONE.width, 0);
        expect(chipPopover()).toBeNull();
    });
});
