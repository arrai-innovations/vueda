import { scopedIt } from "@tests/unit/utils.js";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { FetchError, ListFilterError } from "@vueda/utils/errors.js";
import { createPinia } from "pinia";
import { defineComponent, reactive, ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

// The model config comes from the real useModelConfig and stores. Only the model info request is
// replaced, so each test decides whether that request fails or stays pending.
let instanceList, fetchModelInfo;
vi.mock("@vueda/utils/fetchSupport.js", async (importOriginal) => ({
    ...(await importOriginal()),
    fetchHelper: (...args) => fetchModelInfo(...args),
}));
vi.mock("@vueda/use/useWorkflowTransitions.js", () => ({
    useWorkflowTransitions: () => reactive({ transitions: [], loading: false, errored: false }),
}));
vi.mock("@vueda/use/useFilteredActions.js", () => ({
    useFilteredActions: () => reactive({ actions: [] }),
}));
vi.mock("@vueda/use/useIsActive.js", () => ({ useIsActive: () => ref(true) }));
vi.mock("@vueda/use/useLookupContext.js", () => ({ useLookupContext: () => ({}) }));
vi.mock("@arrai-innovations/reactive-helpers", async (importOriginal) => ({
    ...(await importOriginal()),
    useList: () => instanceList,
}));
vi.mock("@vueda/router/getCrud.js", () => ({ getCRUDForTo: async () => ({}) }));

const ViewList = (await import("@vueda/views/ViewList.vue")).default;
const Empty = defineComponent({ render: () => null });
enableAutoUnmount(afterEach);

async function mountList() {
    const router = createRouter({
        history: createMemoryHistory(),
        routes: [{ name: "list", path: "/:app/:model/:action", component: Empty }],
    });
    await router.push("/catalog/purchaseorder/list");
    const wrapper = mount(ViewList, {
        props: { app: "catalog", model: "purchaseorder" },
        global: {
            plugins: [createPinia(), router],
            stubs: {
                PageActions: true,
                FilterGroup: true,
                SortControl: true,
                SortGroup: true,
                FormMessage: true,
                PaginationFooter: true,
            },
        },
    });
    await flushPromises();
    return wrapper;
}

const modelInfoFails = () => {
    fetchModelInfo = vi.fn(() => Promise.reject(new FetchError("Failed to fetch model info")));
};

const errorAlerts = (wrapper) => wrapper.findAll('[role="alert"]').filter((alert) => alert.text().includes("error"));

beforeEach(() => {
    localStorage.clear();
    vi.spyOn(console, "error").mockImplementation(() => {});
    // A pending request leaves the model config without an error.
    fetchModelInfo = vi.fn(() => new Promise(() => {}));
    instanceList = {
        state: reactive({
            loading: false,
            errored: false,
            error: null,
            objectsInOrder: [],
            relatedObjects: {},
            calculatedObjects: {},
            paginateInfo: { perPage: 10, totalRecords: 0, totalPages: 1 },
            columnTotals: {},
        }),
        clearError: vi.fn(),
        clearList: vi.fn(),
        list: vi.fn(),
    };
});

afterEach(() => {
    vi.restoreAllMocks();
});

describe("lib/views/ViewList.vue", () => {
    describe("Main error display", () => {
        scopedIt("shows a model config error", async () => {
            modelInfoFails();
            const wrapper = await mountList();
            const alerts = errorAlerts(wrapper);
            expect(alerts).toHaveLength(1);
            expect(alerts[0].text()).toContain("There was an error while getting model information.");
            expect(alerts[0].text()).toContain("Failed to fetch model info");
        });

        scopedIt("shows a list fetch error", async () => {
            instanceList.state.errored = true;
            instanceList.state.error = new FetchError("Failed to fetch list");
            const wrapper = await mountList();
            const alerts = errorAlerts(wrapper);
            expect(alerts).toHaveLength(1);
            expect(alerts[0].text()).toContain("There was an error while fetching list data.");
            expect(alerts[0].text()).toContain("Failed to fetch list");
        });

        scopedIt("leaves a ListFilterError to the filter form", async () => {
            instanceList.state.errored = true;
            instanceList.state.error = new ListFilterError();
            const wrapper = await mountList();
            expect(errorAlerts(wrapper)).toHaveLength(0);
            expect(wrapper.vm.list.errored).toBe(false);
            expect(wrapper.vm.list.error).toBeNull();
        });

        scopedIt("shows the model config error when the list fetch also fails", async () => {
            modelInfoFails();
            instanceList.state.errored = true;
            instanceList.state.error = new FetchError("Failed to fetch list");
            const wrapper = await mountList();
            const alerts = errorAlerts(wrapper);
            expect(alerts).toHaveLength(1);
            expect(alerts[0].text()).toContain("There was an error while getting model information.");
            expect(alerts[0].text()).toContain("Failed to fetch model info");
            expect(alerts[0].text()).not.toContain("Failed to fetch list");
        });

        scopedIt("clears both sources on dismiss", async () => {
            modelInfoFails();
            instanceList.state.errored = true;
            instanceList.state.error = new FetchError("Failed to fetch list");
            const wrapper = await mountList();
            wrapper.vm.list.dismissError();
            expect(instanceList.clearError).toHaveBeenCalled();
            expect(wrapper.vm.modelConfig.errored).toBe(false);
        });
    });
});
