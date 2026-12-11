let warnUnmatchedProjectViews;
let checkProjectViewNames;
let reportProjectViewNameFailures;
let loadRouteNames;
let warn;

const model = {
    app: "shop",
    model: "order",
    actionNames: ["list", "retrieve", "partial_update", "approve"],
    transitionCodes: [],
    registryKeys: ["list", "read", "update"],
};

beforeEach(async () => {
    // The module remembers warned file names for the session, so each test starts from a fresh copy.
    vi.resetModules();
    ({ warnUnmatchedProjectViews, checkProjectViewNames, reportProjectViewNameFailures, loadRouteNames } =
        await import("@vueda/utils/projectViewOverrides.js"));
    warn = vi.spyOn(console, "warn").mockImplementation(() => {});
});

afterEach(() => {
    warn.mockRestore();
    vi.unstubAllGlobals();
});

const registryKeys = ["list", "read", "create", "update", "history-list"];
const routeNames = [
    {
        app: "shop",
        model: "order",
        actions: ["list", "retrieve", "partial_update", "update", "approve"],
        transitions: ["mark_paid"],
    },
    { app: "retail_shop", model: "order", actions: ["list"], transitions: [] },
    { app: "shop_order", model: "item", actions: ["approve"], transitions: [] },
];
const check = (fileNames, names = routeNames) => checkProjectViewNames(fileNames, { routeNames: names, registryKeys });

describe("lib/utils/projectViewOverrides.js", () => {
    describe("checkProjectViewNames with the route names list", () => {
        it("passes every file name form that the router looks up", () => {
            expect(
                check([
                    "ViewList.vue",
                    "ViewHistoryList.vue",
                    "ViewAction.vue",
                    "ViewExecuteTransition.vue",
                    "ViewActionApprove.vue",
                    "ViewActionMarkPaid.vue",
                    "ViewListShopOrder.vue",
                    "ViewReadShopOrder.vue",
                    "ViewUpdateShopOrder.vue",
                    "ViewActionShopOrderApprove.vue",
                    "ViewActionShopOrderMarkPaid.vue",
                ]),
            ).toEqual([]);
        });

        it("passes a correct name for an app label that contains an underscore", () => {
            expect(check(["ViewListRetailShopOrder.vue", "ViewActionShopOrderItemApprove.vue"])).toEqual([]);
        });

        it("fails a misspelled model part and names the closest file names", () => {
            const [failure] = check(["ViewListShopOrdr.vue"]);
            expect(failure).toMatchObject({ fileName: "ViewListShopOrdr.vue", problem: "unmatched" });
            expect(failure.matches[0]).toBe("ViewListShopOrder.vue");
            expect(failure.matches.length).toBeLessThanOrEqual(5);
            expect(failure.message).toContain("@/views/vueda/ViewListShopOrdr.vue");
        });

        it("fails a misspelled project-wide action view", () => {
            const [failure] = check(["ViewActionAprove.vue"]);
            expect(failure).toMatchObject({ fileName: "ViewActionAprove.vue", problem: "unmatched" });
            expect(failure.matches[0]).toBe("ViewActionApprove.vue");
        });

        it("fails a misspelled project-wide built-in view", () => {
            expect(check(["ViewLsit.vue"])).toMatchObject([{ fileName: "ViewLsit.vue", problem: "unmatched" }]);
        });

        it("fails an ordinary page placed among the overrides", () => {
            expect(check(["ViewWelcome.vue"])).toMatchObject([{ fileName: "ViewWelcome.vue", problem: "unmatched" }]);
        });

        it("fails an action view named for a built-in action, which the registry resolves", () => {
            expect(check(["ViewActionShopOrderList.vue"])).toMatchObject([{ problem: "unmatched" }]);
        });

        it("fails a file for an action without a client route", () => {
            expect(check(["ViewActionShopOrderPartialUpdate.vue"])).toMatchObject([{ problem: "unmatched" }]);
        });

        it("expects the action view form for a transition code that equals a registry key", () => {
            const names = [{ app: "shop", model: "order", actions: [], transitions: ["update"] }];
            expect(check(["ViewActionShopOrderUpdate.vue"], names)).toEqual([]);
            expect(check(["ViewUpdateShopOrder.vue"], names)).toMatchObject([{ problem: "unmatched" }]);
        });

        it("fails a model-specific name that two models both build", () => {
            const names = [
                { app: "retail_shop", model: "order", actions: ["list"], transitions: [] },
                { app: "retail", model: "shop_order", actions: ["list"], transitions: [] },
            ];
            expect(check(["ViewListRetailShopOrder.vue"], names)).toEqual([
                expect.objectContaining({
                    fileName: "ViewListRetailShopOrder.vue",
                    problem: "ambiguous",
                    matches: ["retail.shop_order", "retail_shop.order"],
                }),
            ]);
        });

        it("reports failures in the order of the file names", () => {
            expect(check(["ViewLsit.vue", "ViewList.vue", "ViewWelcome.vue"]).map((f) => f.fileName)).toEqual([
                "ViewLsit.vue",
                "ViewWelcome.vue",
            ]);
        });
    });

    describe("checkProjectViewNames without the route names list", () => {
        it("fails a name that has none of the file name forms", () => {
            const failures = check(["ViewLsit.vue", "ViewWelcome.vue"], null);
            expect(failures).toMatchObject([
                { fileName: "ViewLsit.vue", problem: "unknown-form" },
                { fileName: "ViewWelcome.vue", problem: "unknown-form" },
            ]);
            expect(failures[0].matches[0]).toBe("ViewList.vue");
        });

        it("passes a name that has one of the forms, because it cannot check the app, model, or action part", () => {
            expect(
                check(
                    [
                        "ViewList.vue",
                        "ViewAction.vue",
                        "ViewExecuteTransition.vue",
                        "ViewActionAprove.vue",
                        "ViewListShopOrdr.vue",
                        "ViewHistoryListShopOrder.vue",
                    ],
                    null,
                ),
            ).toEqual([]);
        });
    });

    describe("reportProjectViewNameFailures", () => {
        it("logs each failing file once for the session", () => {
            const error = vi.spyOn(console, "error").mockImplementation(() => {});
            const failure = {
                fileName: "ViewLsit.vue",
                problem: "unmatched",
                message: "msg",
                matches: ["ViewList.vue"],
            };
            reportProjectViewNameFailures([failure]);
            reportProjectViewNameFailures([failure]);
            expect(error).toHaveBeenCalledTimes(1);
            expect(error).toHaveBeenCalledWith("msg", ["ViewList.vue"]);
            error.mockRestore();
        });
    });

    describe("loadRouteNames", () => {
        const jsonResponse = (status, body) =>
            new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

        it("fetches the list once for the session", async () => {
            const fetch = vi.fn(async () => jsonResponse(200, routeNames));
            vi.stubGlobal("fetch", fetch);
            expect(await loadRouteNames()).toEqual(routeNames);
            expect(await loadRouteNames()).toEqual(routeNames);
            expect(fetch).toHaveBeenCalledTimes(1);
            expect(fetch.mock.calls[0][0]).toContain("/routes/vueda.info/route_names/");
        });

        it("resolves to null and stops asking when the server does not serve the list", async () => {
            const fetch = vi.fn(async () => jsonResponse(404, { detail: "Not found." }));
            vi.stubGlobal("fetch", fetch);
            expect(await loadRouteNames()).toBeNull();
            expect(await loadRouteNames()).toBeNull();
            expect(fetch).toHaveBeenCalledTimes(1);
        });

        it("resolves to null and asks again after another failure", async () => {
            const fetch = vi
                .fn()
                .mockResolvedValueOnce(jsonResponse(403, { detail: "Not signed in." }))
                .mockResolvedValueOnce(jsonResponse(200, routeNames));
            vi.stubGlobal("fetch", fetch);
            expect(await loadRouteNames()).toBeNull();
            expect(await loadRouteNames()).toEqual(routeNames);
        });
    });

    describe("warnUnmatchedProjectViews", () => {
        it("warns once about an action view whose action part matches no action", () => {
            const fileNames = ["ViewActionShopOrderAprove.vue"];
            warnUnmatchedProjectViews(fileNames, model);
            warnUnmatchedProjectViews(fileNames, model);
            expect(warn).toHaveBeenCalledTimes(1);
            expect(warn).toHaveBeenCalledWith(expect.stringContaining("ViewActionShopOrderAprove.vue"), [
                "ViewListShopOrder.vue",
                "ViewReadShopOrder.vue",
                "ViewActionShopOrderApprove.vue",
            ]);
            expect(warn.mock.calls[0][0]).toContain("shop.order");
        });

        it("expects no file name for an action without a client route", () => {
            warnUnmatchedProjectViews(["ViewActionShopOrderAprove.vue"], model);
            expect(warn.mock.calls[0][1]).not.toContain("ViewActionShopOrderPartialUpdate.vue");
        });

        it("warns about a built-in view whose view name matches no built-in action", () => {
            warnUnmatchedProjectViews(["ViewLsitShopOrder.vue"], model);
            expect(warn).toHaveBeenCalledTimes(1);
            expect(warn.mock.calls[0][0]).toContain("ViewLsitShopOrder.vue");
        });

        it("warns about an action view named for a built-in action, which the registry resolves", () => {
            warnUnmatchedProjectViews(["ViewActionShopOrderList.vue"], model);
            expect(warn).toHaveBeenCalledTimes(1);
            expect(warn.mock.calls[0][1]).toContain("ViewListShopOrder.vue");
        });

        it("does not warn about files that match an action", () => {
            warnUnmatchedProjectViews(
                ["ViewActionShopOrderApprove.vue", "ViewListShopOrder.vue", "ViewReadShopOrder.vue"],
                model,
            );
            expect(warn).not.toHaveBeenCalled();
        });

        it("does not warn about a file that matches a transition code", () => {
            warnUnmatchedProjectViews(["ViewActionShopOrderMarkPaid.vue"], {
                ...model,
                transitionCodes: ["mark_paid"],
            });
            expect(warn).not.toHaveBeenCalled();
        });

        it("expects the action view form for a transition code that equals a registry key", () => {
            const transitionModel = { ...model, actionNames: [], transitionCodes: ["update"] };
            warnUnmatchedProjectViews(["ViewActionShopOrderUpdate.vue"], transitionModel);
            expect(warn).not.toHaveBeenCalled();
            warnUnmatchedProjectViews(["ViewUpdateShopOrder.vue"], transitionModel);
            expect(warn).toHaveBeenCalledWith(expect.stringContaining("ViewUpdateShopOrder.vue"), [
                "ViewActionShopOrderUpdate.vue",
            ]);
        });

        it("does not warn when the project has no view files", () => {
            warnUnmatchedProjectViews([], model);
            expect(warn).not.toHaveBeenCalled();
        });

        it("ignores files for other models, project-wide files, and files without an action part", () => {
            warnUnmatchedProjectViews(
                [
                    "ViewActionShopOrderlineApprove.vue",
                    "ViewActionShopOrder2Approve.vue",
                    "ViewActionShopCustomerAprove.vue",
                    "ViewListShopCustomer.vue",
                    "ViewActionAprove.vue",
                    "ViewActionShopOrder.vue",
                    "ViewShopOrder.vue",
                    "ViewList.vue",
                    "ViewAction.vue",
                    "ViewWelcome.vue",
                ],
                model,
            );
            expect(warn).not.toHaveBeenCalled();
        });
    });
});
