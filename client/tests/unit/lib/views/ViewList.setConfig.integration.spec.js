import { scopedIt } from "@tests/unit/utils.js";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, reactive, ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

const modelInfoPayload = {
    app_label: "shop",
    model: "widget",
    verbose_name: "widget",
    verbose_name_plural: "widgets",
    workflow_enabled: false,
    model_fields: {
        id: { pk: true, type_db: "AutoField", read_only: true, label: "ID" },
        name: { type_db: "CharField", label: "Name" },
        status: { type_db: "CharField", label: "Status" },
    },
    model_actions: [{ name: "list" }],
    model_expands: [],
    model_ordering: { default: [], fields: [] },
    model_filtering: {},
    model_permissions: [],
};

const fetchHelper = vi.fn(() => Promise.resolve(modelInfoPayload));
vi.mock("@vueda/utils/fetchSupport.js", () => ({ fetchHelper }));
vi.mock("@vueda/utils/urls.js", () => ({ getUrl: vi.fn((name) => `/${name}/`) }));
vi.mock("@vueda/utils/connectionHostname.js", () => ({ httpOrHttpsHostname: "http://host" }));
vi.mock("@vueda/utils/csrf.js", () => ({ getCSRFValue: vi.fn(() => "csrf") }));

let instanceList;
vi.mock("@vueuse/core", async (importOriginal) => ({
    ...(await importOriginal()),
    useBreakpoints: () => ({ greaterOrEqual: () => ref(true) }),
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

const ViewList = (await import("@vueda/views/ViewList.vue")).default;
const { storeModelConfig } = await import("@vueda/stores/storeModelConfig.js");
const Empty = defineComponent({ render: () => null });
enableAutoUnmount(afterEach);

describe("lib/views/ViewList.vue", () => {
    let pinia;

    beforeEach(() => {
        pinia = createPinia();
        setActivePinia(pinia);
        localStorage.clear();
        instanceList = {
            state: reactive({
                loading: false,
                errored: false,
                error: null,
                objectsInOrder: [{ id: 1, name: "Sprocket", status: "In stock" }],
                relatedObjects: {},
                calculatedObjects: {},
                paginateInfo: { perPage: 10, totalRecords: 1, totalPages: 1 },
                columnTotals: {},
            }),
            clearError: vi.fn(),
            clearList: vi.fn(),
            list: vi.fn(),
        };
    });

    async function mountList() {
        const router = createRouter({
            history: createMemoryHistory(),
            routes: [{ name: "list", path: "/:app/:model/:action", component: Empty }],
        });
        await router.push("/shop/widget/list");
        const wrapper = mount(ViewList, {
            props: { app: "shop", model: "widget", extraFieldObjects: [] },
            global: {
                plugins: [pinia, router],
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

    describe("Model config overrides", () => {
        scopedIt("renders the columns of the new list config after setConfig", async () => {
            const wrapper = await mountList();
            expect(wrapper.vm.list.computedFieldObjects.map((field) => field.name)).toEqual(["name", "status"]);
            expect(wrapper.text()).toContain("In stock");

            storeModelConfig().setConfig({ app: "shop", model: "widget" }, null, { list: { displayFields: ["name"] } });
            await flushPromises();

            expect(wrapper.vm.list.computedFieldObjects.map((field) => field.name)).toEqual(["name"]);
            expect(wrapper.text()).toContain("Sprocket");
            expect(wrapper.text()).not.toContain("In stock");
        });
    });
});
