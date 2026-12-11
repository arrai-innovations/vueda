import { scopedIt } from "@tests/unit/utils.js";
import { enableAutoUnmount, mount } from "@vue/test-utils";
import { reactive } from "vue";

enableAutoUnmount(afterEach);

const route = reactive({ fullPath: "/shop/order/list" });
vi.mock("vue-router", async () => ({
    ...(await vi.importActual("vue-router")),
    useRoute: () => route,
}));

let ViewProjectViewNameError;

beforeEach(async () => {
    ViewProjectViewNameError = (await import("@vueda/views/ViewProjectViewNameError.vue")).default;
});

describe("lib/views/ViewProjectViewNameError.vue", () => {
    scopedIt("names each failing file, its problem, and the names that would match", () => {
        const wrapper = mount(ViewProjectViewNameError, {
            props: {
                failures: [
                    {
                        fileName: "ViewListShopOrdr.vue",
                        problem: "unmatched",
                        message: "Project view @/views/vueda/ViewListShopOrdr.vue matches nothing.",
                        matches: ["ViewListShopOrder.vue", "ViewList.vue"],
                    },
                    {
                        fileName: "ViewListRetailShopOrder.vue",
                        problem: "ambiguous",
                        message: "Project view @/views/vueda/ViewListRetailShopOrder.vue matches two models.",
                        matches: ["retail.shop_order", "retail_shop.order"],
                    },
                ],
            },
        });
        const items = wrapper.findAll('[data-qa="view-project-view-name-error-item"]');
        expect(items).toHaveLength(2);
        expect(items[0].find('[data-qa="view-project-view-name-error-file"]').text()).toBe("ViewListShopOrdr.vue");
        expect(items[0].text()).toContain("matches nothing.");
        expect(items[0].text()).toContain("File names that would match");
        expect(items[0].findAll('[data-qa="view-project-view-name-error-match"]').map((m) => m.text())).toEqual([
            "ViewListShopOrder.vue",
            "ViewList.vue",
        ]);
        expect(items[1].text()).toContain("Models whose routes match");
        expect(wrapper.text()).toContain("/shop/order/list");
    });
});
