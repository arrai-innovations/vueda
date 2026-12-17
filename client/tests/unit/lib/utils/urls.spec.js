import { scopedIt } from "@tests/unit/utils.js";
import {
    getDetailUrl,
    getListUrl,
    getModelChoicesUrl,
    getUrl,
    resetCustomUrls,
    setCustomUrl,
} from "@vueda/utils/urls.js";

describe("lib/utils/urls.js", () => {
    afterEach(() => {
        resetCustomUrls();
    });

    scopedIt("defaults the password reset URLs to the routes vueda.user serves", () => {
        expect(getUrl("forgotPassword")).toBe("/routes/vueda.user/forgot-password/");
        expect(getUrl("resetPassword")).toBe("/routes/vueda.user/reset-password/");
        expect(getUrl("isResetLinkValid")).toBe("/routes/vueda.user/reset-password/?pk={pk}&token={token}");
    });

    scopedIt("prefers a custom URL over the default", () => {
        setCustomUrl("forgotPassword", "/api/forgot/");
        expect(getUrl("forgotPassword")).toBe("/api/forgot/");
    });

    describe("Action segments", () => {
        // The router serves an extra action at its url_path, which can hold dashes or underscores.
        scopedIt("puts a detail action's segment in the URL as given", () => {
            expect(
                new URL(getDetailUrl({ app: "store", model: "invoice", pk: "7", action: "mark-paid" })).pathname,
            ).toBe("/routes/store/invoice/7/mark-paid/");
            expect(
                new URL(getDetailUrl({ app: "store", model: "invoice", pk: "7", action: "mark_paid" })).pathname,
            ).toBe("/routes/store/invoice/7/mark_paid/");
        });

        scopedIt("puts a list action's segment in the URL as given", () => {
            expect(new URL(getListUrl({ app: "store", model: "invoice", action: "settle-up" })).pathname).toBe(
                "/routes/store/invoice/settle-up/",
            );
        });

        scopedIt("fills the :action_name placeholder of a custom action template", () => {
            setCustomUrl("modelAction", "/api/:app/:model/:action_name/");
            setCustomUrl("modelDetailAction", "/api/:app/:model/:pk/:action_name/");

            expect(new URL(getListUrl({ app: "store", model: "invoice", action: "settle-up" })).pathname).toBe(
                "/api/store/invoice/settle-up/",
            );
            expect(
                new URL(getDetailUrl({ app: "store", model: "invoice", pk: "7", action: "mark_paid" })).pathname,
            ).toBe("/api/store/invoice/7/mark_paid/");
        });
    });

    describe("Field choices", () => {
        scopedIt("uses the field's name as given, so a name with a digit reaches its endpoint", () => {
            const url = getModelChoicesUrl({ app: "store", model: "invoice", field: "contact1" });

            expect(new URL(url).pathname.endsWith("/store/invoice/contact1/")).toBe(true);
        });
    });

    describe("Lookup values", () => {
        // A lookup value is the value of the model's lookup field, which can hold characters that a URL path
        // reserves, such as a space or `#`. The detail URL carries the value percent-encoded in one segment.
        scopedIt("percent-encodes a lookup value in the detail URL's path", () => {
            const url = getDetailUrl({ app: "billing", model: "invoice", pk: "SAGE 42 #1", action: "mark_paid" });

            expect(new URL(url).pathname).toBe("/routes/billing/invoice/SAGE%2042%20%231/mark_paid/");
        });
    });

    describe("Composite primary keys", () => {
        // The server sends a composite primary key as a JSON list. The detail URL must carry the
        // whole list in one path segment, which the server decodes back to the same text.
        scopedIt("puts the whole key in the detail URL's path", () => {
            const url = getDetailUrl({ app: "store", model: "orderitemcompositepk", pk: '["1", "2"]' });

            expect(decodeURIComponent(new URL(url).pathname)).toBe('/routes/store/orderitemcompositepk/["1", "2"]/');
        });

        scopedIt("puts the whole key in a detail action URL's path", () => {
            const url = getDetailUrl({
                app: "store",
                model: "orderitemcompositepk",
                pk: '["1", "2"]',
                action: "test_action",
            });

            expect(decodeURIComponent(new URL(url).pathname)).toBe(
                '/routes/store/orderitemcompositepk/["1", "2"]/test_action/',
            );
        });
    });
});
