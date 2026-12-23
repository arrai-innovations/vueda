import { bootDemoSubApp, installDefaultCrud } from "../../../../docs/.vitepress/theme/components/demoSubApp.js";
import { registerDemoRoutes } from "../../../../docs/.vitepress/theme/fixtures/demoApi.js";
import { customerScenario } from "../../../../docs/.vitepress/theme/fixtures/showcaseRecords.js";
import { enableAutoUnmount, mount } from "@vue/test-utils";
import PaginationFooter from "@vueda/navigation/pagination/PaginationFooter.vue";
import ObjectsGrid from "@vueda/objects-grid/ObjectsGrid.vue";
import { createPinia } from "pinia";
import { h } from "vue";

// A failing test still unmounts, so its component never leaks into the next test.
enableAutoUnmount(afterEach);

const NOOP = { render: () => null };
const ROUTES = [
    { path: "/:app/:model/:action/:pk", name: "actionrouter.detailview", component: NOOP, meta: { detail: true } },
    { path: "/:app/:model/:action/", name: "actionrouter.listview", component: NOOP },
    { path: "/:pathMatch(.*)*", name: "catch-all", component: NOOP },
];

const VIEWS = [
    {
        name: "ViewList",
        app: "cornerslist",
        view: () => import("@vueda/views/ViewList.vue"),
        route: "actionrouter.listview",
        params: { action: "list" },
    },
    {
        name: "ViewHistoryList",
        app: "cornershistory",
        view: () => import("@vueda/views/ViewHistoryList.vue"),
        route: "actionrouter.detailview",
        params: { action: "history_list", pk: "1" },
    },
];

// The test viewport is 1280 px wide: above `xs`, so the grid is a table, and below `2xl`, so it is cards.
const TABLE = "xs";
const CARDS = "2xl";

const grid = () => document.querySelector("[data-qa=objects-grid-root]");
const bar = () => document.querySelector("[data-slot=pagination-bar]");
const row = () => document.querySelector("[data-qa=objects-grid-row]");
const radius = (element) => getComputedStyle(element).borderRadius;
const cardRadius = () => getComputedStyle(document.documentElement).getPropertyValue("--vueda-card-radius").trim();

// The hairline edge is an inset box shadow. `shadow-none` computes to a list of zero-size shadows, so
// look for a length other than zero after dropping the colors.
const drawsOutline = (element) => /[1-9]/.test(getComputedStyle(element).boxShadow.replace(/[\w-]+\([^)]*\)/g, ""));

let cleanups = [];
afterEach(() => {
    cleanups.forEach((cleanup) => cleanup());
    cleanups = [];
});

const mountView = async ({ app, view, route, params }, tableBreakpoint) => {
    const scenario = customerScenario({ app });
    cleanups.push(registerDemoRoutes(scenario.api));
    const mountPoint = document.createElement("div");
    document.body.append(mountPoint);
    cleanups.push(() => mountPoint.remove());

    const vueApp = await bootDemoSubApp({
        mountPoint,
        view,
        viewProps: { app, model: "customer", pk: params.pk, tableBreakpoint },
        routes: ROUTES,
        initialRoute: { name: route, params: { app, model: "customer", ...params } },
        seed: scenario.seed,
    });
    cleanups.push(() => vueApp.unmount());
    await vi.waitFor(() => {
        expect(row()).not.toBeNull();
        expect(bar()).not.toBeNull();
    }, 5000);
};

describe("list and history view corners in a browser", () => {
    beforeAll(() => installDefaultCrud());

    for (const view of VIEWS) {
        it(`${view.name} squares the table and the pagination bar in the table layout`, async () => {
            await mountView(view, TABLE);

            expect(getComputedStyle(row()).display).toBe("table-row");
            expect(radius(grid())).toBe("0px");
            expect(drawsOutline(grid())).toBe(false);
            expect(radius(bar())).toBe("0px");
        });

        it(`${view.name} squares the pagination bar and keeps each card's edge in the card layout`, async () => {
            await mountView(view, CARDS);

            expect(getComputedStyle(row()).display).not.toBe("table-row");
            expect(radius(bar())).toBe("0px");
            expect(radius(row())).toBe(cardRadius());
            expect(drawsOutline(row())).toBe(true);
        });
    }
});

describe("default corners outside the list and history views in a browser", () => {
    const mountAlone = (component, props) =>
        mount({ render: () => h(component, props) }, { attachTo: document.body, global: { plugins: [createPinia()] } });

    it("rounds and outlines an ObjectsGrid table", () => {
        mountAlone(ObjectsGrid, {
            fields: [{ name: "id", label: "ID" }],
            objectsInOrder: [{ id: 1 }],
            tableBreakpoint: TABLE,
        });

        expect(radius(grid())).toBe(cardRadius());
        expect(drawsOutline(grid())).toBe(true);
    });

    it("rounds the bottom of a pagination bar", () => {
        mountAlone(PaginationFooter, { totalRecords: 60, currentPage: 1, rows: 25, perPage: 25 });

        expect(radius(bar())).toBe(`0px 0px ${cardRadius()} ${cardRadius()}`);
    });
});
