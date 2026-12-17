import { isRouteActionAllowed } from "@vueda/utils/routeAllowlist.js";

describe("lib/utils/routeAllowlist.js", () => {
    const modelActions = ["list", "retrieve", "create"];

    it("allows every model action when routeActions is not an array", () => {
        expect(isRouteActionAllowed("create", { modelActions, routeActions: undefined })).toBe(true);
    });

    it("allows a model action that routeActions names", () => {
        expect(isRouteActionAllowed("list", { modelActions, routeActions: ["list"] })).toBe(true);
    });

    it("refuses a model action that routeActions leaves out", () => {
        expect(isRouteActionAllowed("create", { modelActions, routeActions: ["list"] })).toBe(false);
    });

    it("refuses an action that routeActions names but the model actions leave out", () => {
        expect(isRouteActionAllowed("update", { modelActions, routeActions: ["update"] })).toBe(false);
    });

    it("maps a view name to its action name before it compares names", () => {
        expect(isRouteActionAllowed("read", { modelActions, routeActions: ["retrieve"] })).toBe(true);
        expect(isRouteActionAllowed("read", { modelActions, routeActions: ["read"] })).toBe(false);
    });

    it("allows a transition code that routeActions leaves out", () => {
        expect(
            isRouteActionAllowed("approve", { modelActions, routeActions: ["list"], transitionCodes: ["approve"] }),
        ).toBe(true);
    });

    it("accepts sets for the model actions and transition codes", () => {
        const allowlist = { modelActions: new Set(["list"]), transitionCodes: new Set(["approve"]) };
        expect(isRouteActionAllowed("list", allowlist)).toBe(true);
        expect(isRouteActionAllowed("approve", allowlist)).toBe(true);
        expect(isRouteActionAllowed("create", allowlist)).toBe(false);
    });
});
