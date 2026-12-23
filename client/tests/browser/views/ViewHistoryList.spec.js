import { bootDemoSubApp, installDefaultCrud } from "../../../../docs/.vitepress/theme/components/demoSubApp.js";
import { demoResponse, registerDemoRoutes } from "../../../../docs/.vitepress/theme/fixtures/demoApi.js";
import { customerScenario } from "../../../../docs/.vitepress/theme/fixtures/showcaseRecords.js";

const APP = "historygroups";
const NOOP = { render: () => null };
const ROUTES = [
    { path: "/:app/:model/:action/:pk", name: "actionrouter.detailview", component: NOOP, meta: { detail: true } },
    { path: "/:pathMatch(.*)*", name: "catch-all", component: NOOP },
];

// The test viewport is 1280 px wide: above `xs`, so the grid is a table, and below `2xl`, so it is cards.
const TABLE = "xs";
const CARDS = "2xl";
const LAYOUTS = [
    { name: "table", tableBreakpoint: TABLE },
    { name: "card", tableBreakpoint: CARDS },
];

const historyEvent = (id, changes, overrides = {}) => ({
    id: `showcase.Customer:${id}`,
    model: "showcase.Customer",
    object_id: "1",
    relation: "self",
    type: "updated",
    recorded_at: "2026-08-14T15:22:04Z",
    changes,
    ...overrides,
});
const historyAction = (id, events) => ({
    id,
    action_id: id,
    recorded_at: "2026-08-14T15:22:04Z",
    kind: "request",
    label: "update",
    actor: { id: 3, display: "Mara Tani", missing: false },
    events,
});

// The first action takes three table rows: two changes in one event, then a second event. Its first
// change has an empty old side.
const HISTORY = [
    historyAction("first", [
        historyEvent(3, [
            { field: "tier", old: null, new: "enterprise" },
            { field: "mrr", old: "12400.00", new: "18400.00" },
        ]),
        historyEvent(41, [], { model: "showcase.Contract", object_id: "41", relation: "related", type: "created" }),
    ]),
    historyAction("second", [
        historyEvent(2, [
            {
                field: "owner",
                old: { id: 9, display: null, missing: true },
                new: { id: 3, display: "Mara Tani", missing: false },
            },
        ]),
    ]),
];

const rows = () => [...document.querySelectorAll("[data-qa=objects-grid-row]")];
const cells = (row) => [...row.querySelectorAll(":scope > [role=cell]")];
const chip = (row, side) => row.querySelector(`[data-side=${side}]`);

// Resolves any CSS color to the form that getComputedStyle reports.
const resolveColor = (color) => {
    const probe = document.createElement("span");
    probe.style.color = color;
    document.body.append(probe);
    const resolved = getComputedStyle(probe).color;
    probe.remove();
    return resolved;
};

// The bottom border width of every box that draws the row's divider: each cell, and the trailing `::after` cell.
const dividerWidths = (row) => [
    ...cells(row).map((cell) => parseFloat(getComputedStyle(cell).borderBottomWidth)),
    parseFloat(getComputedStyle(row, "::after").borderBottomWidth),
];

let cleanups = [];
afterEach(() => {
    cleanups.forEach((cleanup) => cleanup());
    cleanups = [];
});

const mountHistory = async (tableBreakpoint, { history = HISTORY, routes = [] } = {}) => {
    const scenario = customerScenario({ app: APP, history });
    // The first matching route answers, so `routes` can replace the scenario's own.
    cleanups.push(registerDemoRoutes([...routes, ...scenario.api]));
    const mountPoint = document.createElement("div");
    document.body.append(mountPoint);
    cleanups.push(() => mountPoint.remove());

    const params = { app: APP, model: "customer", action: "history_list", pk: "1" };
    const vueApp = await bootDemoSubApp({
        mountPoint,
        view: () => import("@vueda/views/ViewHistoryList.vue"),
        viewProps: { app: APP, model: "customer", pk: "1", tableBreakpoint },
        routes: ROUTES,
        initialRoute: { name: "actionrouter.detailview", params },
        seed: scenario.seed,
    });
    cleanups.push(() => vueApp.unmount());
    return mountPoint;
};

const mountRows = async (tableBreakpoint) => {
    await mountHistory(tableBreakpoint);
    await vi.waitFor(() => expect(rows().length).toBeGreaterThan(0), 5000);
};

describe("ViewHistoryList in a browser", () => {
    beforeAll(() => installDefaultCrud());

    it("divides the table between actions and not inside one", async () => {
        await mountRows(TABLE);

        const [firstChange, secondChange, secondEvent, nextAction] = rows();
        expect(getComputedStyle(firstChange).display).toBe("table-row");
        expect(nextAction.dataset.revStart).toBe("true");

        for (const row of [firstChange, secondChange]) {
            expect(dividerWidths(row).every((width) => width === 0)).toBe(true);
        }
        expect(dividerWidths(secondEvent).every((width) => width > 0)).toBe(true);
    });

    for (const { name, tableBreakpoint } of LAYOUTS) {
        it(`draws no stripe or primary-colored border in the ${name} layout`, async () => {
            await mountRows(tableBreakpoint);

            const primary = resolveColor("var(--primary)");
            for (const row of rows()) {
                for (const child of row.children) {
                    const style = getComputedStyle(child);
                    expect(style.borderLeftWidth).toBe("0px");
                    for (const side of ["top", "right", "bottom", "left"]) {
                        expect(style.getPropertyValue(`border-${side}-color`)).not.toBe(primary);
                    }
                }
            }
        });

        it(`puts the relative time below the date in the ${name} layout`, async () => {
            await mountRows(tableBreakpoint);

            const cell = rows()[0].querySelector("[data-field=recorded_at], [data-card=recorded_at]");
            const [date, relative] = cell.querySelectorAll("span");
            expect(relative.textContent).toMatch(/ago|in /);
            expect(relative.getBoundingClientRect().top).toBeGreaterThanOrEqual(date.getBoundingClientRect().bottom);
        });

        it(`gives only an empty value the transparent chip in the ${name} layout`, async () => {
            await mountRows(tableBreakpoint);

            const empty = chip(rows()[0], "old");
            expect(empty.dataset.empty).toBe("true");
            expect(getComputedStyle(empty).backgroundColor).toBe("rgba(0, 0, 0, 0)");
            expect(getComputedStyle(empty).color).toBe(resolveColor("var(--muted-foreground)"));
            expect(getComputedStyle(empty, "::before").content).toBe('"·"');

            const filled = chip(rows()[0], "new");
            expect(getComputedStyle(filled).backgroundColor).not.toBe("rgba(0, 0, 0, 0)");
            expect(getComputedStyle(filled, "::before").content).toBe('"+"');
        });

        it(`mutes a reference whose row is gone and keeps its tint in the ${name} layout`, async () => {
            await mountRows(tableBreakpoint);

            const missing = chip(rows().at(-1), "old");
            expect(missing.dataset.missing).toBe("true");
            expect(getComputedStyle(missing).color).toBe(resolveColor("var(--muted-foreground)"));
            expect(getComputedStyle(missing).backgroundColor).not.toBe("rgba(0, 0, 0, 0)");
            expect(getComputedStyle(missing, "::before").content).toBe('"−"');
        });
    }

    it("shows the error of a failed request and not the empty state", async () => {
        const failure = {
            path: new RegExp(`/${APP}/customer/.*history_list`),
            handler: () => demoResponse(500, { detail: "Server error" }),
        };
        const view = await mountHistory(TABLE, { routes: [failure] });

        await vi.waitFor(() => expect(view.textContent).toContain("while fetching history"), 5000);
        expect(view.textContent).not.toContain("No history yet");
        expect(rows()).toHaveLength(0);
    });

    it("shows the empty state after a successful response with no actions", async () => {
        const view = await mountHistory(TABLE, { history: [] });

        await vi.waitFor(() => expect(view.textContent).toContain("No history yet"), 5000);
        expect(view.textContent).not.toContain("while fetching history");
    });
});
