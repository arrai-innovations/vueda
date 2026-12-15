import { scopedIt } from "@tests/unit/utils.js";
import { enableAutoUnmount, mount } from "@vue/test-utils";
import flushPromises from "flush-promises";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, watchEffect } from "vue";

const modelInfoPayload = {
    app_label: "shop",
    model: "widget",
    verbose_name: "widget",
    verbose_name_plural: "widgets",
    workflow_enabled: false,
    model_fields: {
        id: { pk: true, type_db: "AutoField", read_only: true },
        name: { type_db: "CharField" },
        status: { type_db: "CharField" },
    },
    model_actions: [{ name: "list" }, { name: "create" }],
    model_expands: [],
    model_ordering: { default: [], fields: [] },
    model_filtering: {},
    model_permissions: [],
};

// set by a test to hold the model info response until the test resolves it
let heldResponse = null;
const fetchHelper = vi.fn(() => (heldResponse ? heldResponse.promise : Promise.resolve(modelInfoPayload)));
vi.mock("@vueda/utils/fetchSupport.js", () => ({ fetchHelper }));
vi.mock("@vueda/utils/urls.js", () => ({ getUrl: vi.fn((name) => `/${name}/`) }));
vi.mock("@vueda/utils/connectionHostname.js", () => ({ httpOrHttpsHostname: "http://host" }));
vi.mock("@vueda/utils/csrf.js", () => ({ getCSRFValue: vi.fn(() => "csrf") }));

enableAutoUnmount(afterEach);

describe("lib/use/useModelConfig.js", () => {
    const widget = { app: "shop", model: "widget" };
    let pinia, storeModelConfig, useModelConfig;

    beforeEach(async () => {
        pinia = createPinia();
        setActivePinia(pinia);
        heldResponse = null;
        fetchHelper.mockClear();
        ({ storeModelConfig } = await import("@vueda/stores/storeModelConfig.js"));
        ({ useModelConfig } = await import("@vueda/use/useModelConfig.js"));
    });

    /**
     * Mounts a component that uses `useModelConfig` for the widget list, and records each value that
     * `config.displayFields` takes. An entry of `undefined` means that `config` itself was undefined.
     *
     * @returns {{modelConfig: object, seen: (string[]|undefined)[]}}
     */
    function mountWidgetList() {
        const seen = [];
        let modelConfig;
        const Probe = defineComponent({
            setup() {
                modelConfig = useModelConfig("shop", "widget", "list");
                watchEffect(() => seen.push(modelConfig.config ? [...modelConfig.config.displayFields] : undefined), {
                    flush: "sync",
                });
                return () => h("div");
            },
        });
        mount(Probe, { global: { plugins: [pinia] } });
        return { modelConfig, seen };
    }

    describe("setConfig after the config is built", () => {
        scopedIt("keeps a config through the rebuild and ends with the new overrides", async () => {
            const { modelConfig, seen } = mountWidgetList();
            await flushPromises();
            expect(modelConfig.config.displayFields).toEqual(["name", "status"]);

            storeModelConfig().setConfig(widget, null, { list: { displayFields: ["name"] } });
            expect(modelConfig.config.displayFields).toEqual(["name", "status"]);
            expect(modelConfig.loading).toBe(false);
            await flushPromises();

            expect(modelConfig.config.displayFields).toEqual(["name"]);
            // the handle can be assigned again with the same key, so compare the distinct values
            const distinct = seen.filter(
                (value, i) => i === 0 || JSON.stringify(value) !== JSON.stringify(seen[i - 1]),
            );
            expect(distinct).toEqual([[], ["name", "status"], ["name"]]);
            expect(modelConfig.loading).toBe(false);
            expect(modelConfig.error).toBeNull();
        });

        scopedIt("reports a rebuild that fails and keeps the built config", async () => {
            const logSpy = vi.spyOn(console, "error").mockImplementation(() => {});
            const { modelConfig } = mountWidgetList();
            await flushPromises();

            storeModelConfig().setConfig(widget, null, { list: { displayFields: ["name", "bogus.name"] } });
            await flushPromises();

            expect(modelConfig.error?.message).toMatch(/bogus/);
            expect(modelConfig.config.displayFields).toEqual(["name", "status"]);
            expect(logSpy).toHaveBeenCalledOnce();
            logSpy.mockRestore();
        });

        scopedIt("clears the error when a later setConfig rebuilds the config", async () => {
            const logSpy = vi.spyOn(console, "error").mockImplementation(() => {});
            const { modelConfig } = mountWidgetList();
            await flushPromises();
            storeModelConfig().setConfig(widget, null, { list: { displayFields: ["name", "bogus.name"] } });
            await flushPromises();
            expect(modelConfig.errored).toBe(true);

            storeModelConfig().setConfig(widget, null, { list: { displayFields: ["status"] } });
            await flushPromises();

            expect(modelConfig.error).toBeNull();
            expect(modelConfig.config.displayFields).toEqual(["status"]);
            logSpy.mockRestore();
        });
    });

    describe("setConfig during the first build", () => {
        scopedIt("follows the replacement build and ends with the new overrides", async () => {
            let resolveResponse;
            heldResponse = { promise: new Promise((resolve) => (resolveResponse = resolve)) };
            const { modelConfig, seen } = mountWidgetList();
            await flushPromises();
            expect(modelConfig.loading).toBe(true);

            storeModelConfig().setConfig(widget, null, { list: { displayFields: ["name"] } });
            resolveResponse(modelInfoPayload);
            await flushPromises();

            expect(modelConfig.config.displayFields).toEqual(["name"]);
            const distinct = seen.filter(
                (value, i) => i === 0 || JSON.stringify(value) !== JSON.stringify(seen[i - 1]),
            );
            expect(distinct).toEqual([[], ["name"]]);
            expect(modelConfig.loading).toBe(false);
            expect(fetchHelper).toHaveBeenCalledOnce();
        });
    });
});
