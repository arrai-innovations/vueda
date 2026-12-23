import { bootDemoSubApp, installDefaultCrud } from "../../../../docs/.vitepress/theme/components/demoSubApp.js";
import { registerDemoRoutes } from "../../../../docs/.vitepress/theme/fixtures/demoApi.js";
import { customerScenario } from "../../../../docs/.vitepress/theme/fixtures/showcaseRecords.js";
import { page, userEvent } from "vitest/browser";

const NOOP = { render: () => null };
const ROUTES = [
    { path: "/:app/:model/:action/:pk", name: "actionrouter.detailview", component: NOOP, meta: { detail: true } },
    { path: "/:app/:model/:action/", name: "actionrouter.listview", component: NOOP },
    { path: "/:pathMatch(.*)*", name: "catch-all", component: NOOP },
];

const APP = "columnmenu";
const MODEL = "customer";

const DESKTOP = { name: "desktop", width: 1280, height: 800 };
const PHONE = { name: "phone", width: 390, height: 844 };

// Sub-pixel rounding can put centers a fraction of a pixel apart.
const TOLERANCE = 0.5;

const qa = (name) => document.querySelector(`[data-qa="${name}"]`);
const trigger = () => qa("view-list-columns-trigger");
const filters = () => qa("filter-menu-trigger");
const sort = () => qa("sort-control-trigger");
const search = () => qa("view-list-under-actions").querySelector("[data-slot=input-group]");
const items = () => [...document.querySelectorAll("[data-qa=view-list-columns-item]")];
const item = (label) => items().find((element) => element.textContent.trim() === label);
const isChecked = (label) => item(label).getAttribute("aria-checked");
const popover = () => document.querySelector("[data-slot=popover-content]");
const dialog = () => document.querySelector("[data-slot=dialog-content]");
const headers = () => [...document.querySelectorAll("[role=columnheader]")].map((cell) => cell.textContent.trim());

const centerY = (element) => {
    const { top, height } = element.getBoundingClientRect();
    return top + height / 2;
};

// The computed styles that make up the button's height, outline, fill, and text.
const look = (element) => {
    const style = getComputedStyle(element);
    return Object.fromEntries(
        [
            "height",
            "boxShadow",
            "borderRadius",
            "backgroundColor",
            "color",
            "fontFamily",
            "fontSize",
            "fontWeight",
            "letterSpacing",
            "textTransform",
            "paddingLeft",
            "paddingRight",
            "columnGap",
        ].map((property) => [property, style[property]]),
    );
};

let cleanups = [];
const cleanUp = () => {
    cleanups.reverse().forEach((cleanup) => cleanup());
    cleanups = [];
};

beforeAll(() => installDefaultCrud());
beforeEach(() => localStorage.clear());
afterEach(() => {
    cleanUp();
    localStorage.clear();
});

// Mounts the list in a new app with new stores, as a page load does.
const mountList = async ({ width, height }, viewSlots) => {
    await page.viewport(width, height);
    const scenario = customerScenario({
        app: APP,
        viewConfigs: { list: { displayFields: ["account", "owner", "tier"] } },
    });
    cleanups.push(registerDemoRoutes(scenario.api));
    const mountPoint = document.createElement("div");
    document.body.append(mountPoint);
    cleanups.push(() => mountPoint.remove());

    const vueApp = await bootDemoSubApp({
        mountPoint,
        view: () => import("@vueda/views/ViewList.vue"),
        viewProps: { app: APP, model: MODEL, allowColumnHiding: true, tableBreakpoint: "xs" },
        viewSlots,
        routes: ROUTES,
        initialRoute: { name: "actionrouter.listview", params: { app: APP, model: MODEL, action: "list" } },
        seed: scenario.seed,
    });
    cleanups.push(() => vueApp.unmount());
    await vi.waitFor(() => {
        expect(filters()).not.toBeNull();
        expect(document.querySelector("[data-qa=objects-grid-row]")).not.toBeNull();
    }, 5000);
};

const openMenu = async () => {
    await userEvent.click(trigger());
    await vi.waitFor(() => expect(items()).toHaveLength(3));
};

describe("the ViewList column menu in a browser", () => {
    for (const viewport of [DESKTOP, PHONE]) {
        it(`matches Filters and Sort and is centered on the search box on a ${viewport.name}`, async () => {
            await mountList(viewport);

            expect(trigger().textContent.trim()).toBe("Columns");
            // A leading icon and a caret, on either side of the label.
            expect(trigger().firstElementChild.tagName).toBe("svg");
            expect(trigger().querySelectorAll("svg")).toHaveLength(2);
            expect(look(trigger())).toEqual(look(filters()));
            expect(look(trigger())).toEqual(look(sort()));
            expect(Math.abs(centerY(trigger()) - centerY(search()))).toBeLessThanOrEqual(TOLERANCE);
        });
    }

    it("opens a popover from the md breakpoint up, which stays open while several columns change", async () => {
        await mountList({ width: 768, height: 800 });
        const [account, owner, tier] = headers().filter(Boolean);
        await openMenu();

        expect(popover()).not.toBeNull();
        expect(dialog()).toBeNull();
        expect(items().map((element) => element.getAttribute("role"))).toEqual(["checkbox", "checkbox", "checkbox"]);

        await userEvent.click(item(owner));
        await userEvent.click(item(tier));
        expect([account, owner, tier].map(isChecked)).toEqual(["true", "false", "false"]);
        expect(headers().filter(Boolean)).toEqual([account]);

        await userEvent.click(item(owner));
        expect(isChecked(owner)).toBe("true");
        expect(headers().filter(Boolean)).toEqual([account, owner]);
        expect(popover()).not.toBeNull();
    });

    it("opens a full-screen dialog below the md breakpoint, which stays open while several columns change", async () => {
        await mountList(PHONE);
        const [account, owner, tier] = headers().filter(Boolean);
        await openMenu();

        expect(popover()).toBeNull();
        await Promise.all(
            dialog()
                .getAnimations()
                .map((animation) => animation.finished),
        );
        const { width, height } = dialog().getBoundingClientRect();
        expect([width, height]).toEqual([PHONE.width, PHONE.height]);
        expect(dialog().querySelector("[data-slot=dialog-title]").textContent.trim()).toBe("Columns");

        await userEvent.click(item(owner));
        await userEvent.click(item(tier));
        expect([account, owner, tier].map(isChecked)).toEqual(["true", "false", "false"]);
        expect(headers().filter(Boolean)).toEqual([account]);
        expect(dialog()).not.toBeNull();
    });

    it("opens, changes a column, and closes from the keyboard", async () => {
        await mountList(DESKTOP);
        const [account, owner] = headers().filter(Boolean);
        trigger().focus();
        await userEvent.keyboard("{Enter}");
        await vi.waitFor(() => expect(popover()?.contains(document.activeElement)).toBe(true));

        // The scrolling list is the first stop, then each column in turn.
        await userEvent.keyboard("{Tab}");
        expect(document.activeElement).toBe(item(account));
        await userEvent.keyboard("{Tab}");
        expect(document.activeElement).toBe(item(owner));
        await userEvent.keyboard("[Space]");
        expect(isChecked(owner)).toBe("false");
        expect(headers()).not.toContain(owner);
        expect(document.activeElement).toBe(item(owner));

        await userEvent.keyboard("{Escape}");
        await vi.waitFor(() => expect(popover()).toBeNull());
        expect(document.activeElement).toBe(trigger());
    });

    it("keeps a hidden column hidden after a reload", async () => {
        await mountList(DESKTOP);
        const [account, owner, tier] = headers().filter(Boolean);
        await openMenu();
        await userEvent.click(item(owner));
        cleanUp();

        await mountList(DESKTOP);
        expect(headers().filter(Boolean)).toEqual([account, tier]);
        await openMenu();
        expect([account, owner, tier].map(isChecked)).toEqual(["true", "false", "true"]);
    });

    it("shows columns-select-value-label content on the trigger and as the dialog's heading", async () => {
        await mountList(PHONE, { "columns-select-value-label": () => "Visible fields" });
        expect(trigger().textContent.trim()).toBe("Visible fields");
        await openMenu();
        expect(dialog().querySelector("[data-slot=dialog-title]").textContent.trim()).toBe("Visible fields");
    });

    it("shows columns-select content in place of the menu", async () => {
        await mountList(DESKTOP, { "columns-select": () => "Custom control" });
        expect(trigger()).toBeNull();
        expect(qa("view-list-under-actions").textContent).toContain("Custom control");
    });
});
