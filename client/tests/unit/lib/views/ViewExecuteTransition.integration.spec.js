import { scopedIt } from "@tests/unit/utils.js";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { PartialTransitionError } from "@vueda/stores/storeWorkflow.js";
import { FormValidationError } from "@vueda/utils/errors.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, reactive, ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

/**
 * Mounts ViewExecuteTransition over the real ModelActionForm and ActionForm.
 *
 * These tests cover the names that the selected-records panel shows, the banner's states, and how the page skips the
 * records that the dry run refuses. The workflow store is replaced, so each test decides what the transition request
 * returns.
 */

const modelConfig = reactive({
    loading: false,
    info: { pk: "id", verboseName: "purchase order", verboseNamePlural: "purchase orders", actions: [] },
    config: {
        verboseName: "purchase order",
        verboseNamePlural: "purchase orders",
        fetchFields: [],
        expand: [],
        actionRedirects: {},
    },
});
vi.mock("@vueda/use/useModelConfig.js", () => ({ useModelConfig: () => modelConfig }));
vi.mock("@vueda/use/useIsActive.js", () => ({ useIsActive: () => ref(true) }));
vi.mock("@vueda/use/usePageTitle.js", () => ({ usePageTitle: () => {} }));
vi.mock("@vueda/use/useWorkflowTransitions.js", () => ({
    useWorkflowTransitions: () => reactive({ transitions: [{ code: "submit", name: "Submit for approval" }] }),
}));
vi.mock("@vueda/shell/page-title/PageActions.vue", () => ({
    default: defineComponent({
        setup:
            (_, { slots }) =>
            () =>
                h("div", slots.default?.()),
    }),
}));

const toast = vi.hoisted(() => ({ warning: vi.fn(), error: vi.fn(), success: vi.fn(), info: vi.fn() }));
vi.mock("@arrai-innovations/vue-sonner", () => ({ toast }));

const executeTransition = vi.fn();
vi.mock("@vueda/stores/storeWorkflow.js", async (importOriginal) => ({
    PartialTransitionError: (await importOriginal()).PartialTransitionError,
    storeWorkflow: () => ({ executeTransition }),
}));

const RecordLink = defineComponent({
    props: ["app", "model", "pk", "view", "label"],
    setup: (props) => () => h("a", { href: `/${props.app}/${props.model}/${props.view}/${props.pk}` }, props.label),
});
const records = [
    { id: 4, formatted_name: "PO-1044" },
    { id: 5, formatted_name: "PO-1049" },
    { id: 6, formatted_name: "PO-HIST-5-26" },
];
const lookupContext = { requestObject: vi.fn(() => Promise.resolve({})) };
const rowSelector = '[data-qa="action-form-list-item"]';

let ViewExecuteTransition;

enableAutoUnmount(afterEach);

beforeEach(async () => {
    setActivePinia(createPinia());
    ViewExecuteTransition = (await import("@vueda/views/ViewExecuteTransition.vue")).default;
    (await import("@vueda/utils/listCrud.js")).setupDefaultListCrud();
    global.fetch = vi.fn(
        async () => new Response(JSON.stringify({ results: records, totalPages: 1 }), { status: 200 }),
    );
    executeTransition.mockReset();
    executeTransition.mockImplementation(() => Promise.resolve({}));
    for (const method of Object.values(toast)) {
        method.mockReset();
    }
});

/**
 * Mounts ViewExecuteTransition for the `submit` transition on the given purchase orders.
 *
 * @param {string|string[]} pk - The selected primary key, or keys for a bulk transition.
 * @returns {Promise<import('@vue/test-utils').VueWrapper>}
 */
async function mountTransition(pk) {
    const router = createRouter({
        history: createMemoryHistory(),
        routes: [
            { path: "/", component: { template: "<div />" } },
            { path: "/done", component: { template: "<div />" } },
        ],
    });
    await router.push("/?returnPath=/done");
    const wrapper = mount(ViewExecuteTransition, {
        props: { app: "purchasing", model: "purchaseorder", action: "submit", pk },
        attachTo: document.body,
        global: {
            plugins: [router],
            provide: { [LookupContextSymbol]: lookupContext },
            stubs: { LinkModelView: RecordLink },
        },
    });
    await flushPromises();
    return wrapper;
}

describe("lib/views/ViewExecuteTransition.vue", () => {
    describe("Selected record names", () => {
        scopedIt("names a single selected record", async () => {
            const wrapper = await mountTransition("4");

            const rows = wrapper.findAll(rowSelector);
            expect(rows.map((row) => row.get("a").text())).toEqual(["PO-1044"]);
            expect(wrapper.find('[data-qa="action-form-list-item-pk"]').exists()).toBe(false);
        });

        scopedIt("names every record of a bulk selection", async () => {
            const wrapper = await mountTransition(["4", "5"]);

            const rows = wrapper.findAll(rowSelector);
            expect(rows.map((row) => row.get("a").text())).toEqual(["PO-1044", "PO-1049"]);
            expect(wrapper.find('[data-qa="action-form-list-item-pk"]').exists()).toBe(false);
        });
    });

    describe("Records that the dry run refuses", () => {
        const refusedBody = {
            target_state: { code: "submitted", name: "Submitted" },
            objects: {
                4: { state: { code: "draft", name: "Draft" } },
                5: {
                    state: { code: "submitted", name: "Submitted" },
                    errors: ["Already in the Submitted state."],
                    already_in_target_state: true,
                },
                6: {
                    state: { code: "received", name: "Received" },
                    errors: ["Submit for approval is not available from the Received state."],
                },
            },
        };

        /**
         * Builds the error that the workflow store rejects a refused bulk run with.
         *
         * @returns {FormValidationError}
         */
        const refusal = () => {
            const error = new FormValidationError(
                { 6: ["Submit for approval is not available from the Received state."] },
                new Response(null, { status: 400 }),
            );
            error.responseData = refusedBody;
            return error;
        };

        beforeEach(() => {
            executeTransition.mockImplementation((app, model, pk, code, router, url, dryRun) =>
                dryRun ? Promise.reject(refusal()) : Promise.resolve({ target_state: {}, objects: {} }),
            );
        });

        scopedIt("counts and labels only the record that can move", async () => {
            const wrapper = await mountTransition(["4", "5", "6"]);

            expect(wrapper.get('[data-qa="action-form-selected-count"]').text()).toBe("1 of 3 selected");
            const confirm = wrapper.get('[data-qa="action-form-buttons"] button[type="submit"]');
            expect(confirm.text()).toBe("Submit for approval (1 of 3)");
            expect(confirm.attributes("disabled")).toBeUndefined();
            expect(wrapper.get('[data-qa="action-form-skipped-message"]').text()).toBe(
                "2 of the selected purchase orders will be skipped. Go back to change your selection, or click " +
                    '"Submit for approval (1 of 3)" to continue without them.',
            );
        });

        scopedIt("names the target state and the source state of the records that move", async () => {
            const wrapper = await mountTransition(["4", "5", "6"]);

            expect(wrapper.get('[data-qa="model-action-form-banner-desc"]').text()).toBe(
                "Moves 1 of the selected purchase orders from Draft to Submitted.",
            );
        });

        scopedIt("shows the already-there record as information and the other refusal as an error", async () => {
            const wrapper = await mountTransition(["4", "5", "6"]);

            const rows = wrapper.findAll(rowSelector);
            const notice = rows[1].get('[data-qa="action-form-list-item-notice"]');
            expect(notice.text()).toBe("Already in the Submitted state.");
            expect(notice.attributes("data-severity")).toBe("info");
            expect(rows[1].find('[data-slot="field-message"][data-severity="error"]').exists()).toBe(false);
            const error = rows[2].get('[data-slot="field-message"][data-severity="error"]');
            expect(error.text()).toBe("Submit for approval is not available from the Received state.");
            expect(rows[0].find('[data-slot="field-message"]').exists()).toBe(false);
        });

        scopedIt("sends only the record that can move when confirmed", async () => {
            const wrapper = await mountTransition(["4", "5", "6"]);
            executeTransition.mockClear();

            await wrapper.get("form").trigger("submit");
            await flushPromises();

            expect(executeTransition).toHaveBeenCalledTimes(1);
            const [, , pk, , , , dryRun] = executeTransition.mock.calls[0];
            expect(pk).toEqual(["4"]);
            expect(dryRun).toBe(false);
        });

        scopedIt("disables the confirm button when no selected record can move", async () => {
            const wrapper = await mountTransition(["5", "6"]);

            expect(wrapper.get('[data-qa="action-form-selected-count"]').text()).toBe("0 of 2 selected");
            expect(wrapper.get('[data-qa="model-action-form-banner-desc"]').text()).toBe(
                "None of the selected purchase orders can move to Submitted.",
            );
            const confirm = wrapper.get('[data-qa="action-form-buttons"] button[type="submit"]');
            expect(confirm.attributes("disabled")).toBeDefined();
        });
    });
    describe("A confirm that saves nothing", () => {
        const dryRunBody = {
            target_state: { code: "submitted", name: "Submitted" },
            objects: {
                4: { state: { code: "draft", name: "Draft" } },
                5: { state: { code: "draft", name: "Draft" } },
            },
        };
        // Another request submitted PO-1049 after the page opened, so the confirm refuses it and saves nothing.
        const confirmBody = {
            target_state: { code: "submitted", name: "Submitted" },
            objects: {
                4: { state: { code: "draft", name: "Draft" } },
                5: {
                    state: { code: "submitted", name: "Submitted" },
                    errors: ["Already in the Submitted state."],
                    already_in_target_state: true,
                },
            },
        };

        beforeEach(() => {
            executeTransition.mockImplementation((app, model, pk, code, router, url, dryRun) => {
                if (dryRun) {
                    return Promise.resolve(dryRunBody);
                }
                // The store leaves an already-there object out of the form errors, so the error holds none.
                const error = new FormValidationError({}, new Response(null, { status: 400 }));
                error.responseData = confirmBody;
                return Promise.reject(error);
            });
        });

        scopedIt("warns that nothing was saved and names the record that moved", async () => {
            const wrapper = await mountTransition(["4", "5"]);
            expect(toast.warning).not.toHaveBeenCalled();

            await wrapper.get("form").trigger("submit");
            await flushPromises();

            expect(toast.warning).toHaveBeenCalledTimes(1);
            expect(toast.warning).toHaveBeenCalledWith("Nothing Saved", {
                description: "PO-1049 changed after the page opened, so nothing was saved. The page now skips it.",
                duration: 15000,
            });
            expect(toast.success).not.toHaveBeenCalled();
            expect(toast.error).not.toHaveBeenCalled();
            const confirm = wrapper.get('[data-qa="action-form-buttons"] button[type="submit"]');
            expect(confirm.text()).toBe("Submit for approval (1 of 2)");
        });

        scopedIt("does not warn again for a record that an earlier run already refused", async () => {
            const wrapper = await mountTransition(["4", "5"]);
            await wrapper.get("form").trigger("submit");
            await flushPromises();
            toast.warning.mockClear();

            await wrapper.get("form").trigger("submit");
            await flushPromises();

            expect(toast.warning).not.toHaveBeenCalled();
        });
    });
    describe("A confirm that moves some records and not others", () => {
        const dryRunBody = {
            target_state: { code: "submitted", name: "Submitted" },
            objects: {
                4: { state: { code: "draft", name: "Draft" } },
                5: { state: { code: "draft", name: "Draft" } },
                6: { state: { code: "draft", name: "Draft" } },
            },
        };
        // PO-1044 moves. Another request holds PO-1049's row, and PO-HIST-5-26 changed after the page opened.
        const confirmBody = {
            target_state: { code: "submitted", name: "Submitted" },
            objects: {
                4: {
                    state: { code: "draft", name: "Draft" },
                    new_state: { code: "submitted", name: "Submitted" },
                    new_transitions: [],
                },
                5: {
                    state: { code: "draft", name: "Draft" },
                    errors: ["This object cannot be updated right now. Please try again."],
                    locked: true,
                },
                6: {
                    state: { code: "void", name: "Void" },
                    errors: ["Submit for approval is not available from the Void state."],
                },
            },
        };

        beforeEach(() => {
            executeTransition.mockImplementation((app, model, pk, code, router, url, dryRun) => {
                if (dryRun) {
                    return Promise.resolve(dryRunBody);
                }
                return Promise.reject(new PartialTransitionError(confirmBody));
            });
        });

        scopedIt("stays on the page, names the moved and unmoved records, and shows each outcome", async () => {
            const wrapper = await mountTransition(["4", "5", "6"]);

            await wrapper.get("form").trigger("submit");
            await flushPromises();

            expect(toast.warning).toHaveBeenCalledTimes(1);
            expect(toast.warning).toHaveBeenCalledWith("Partly Saved", {
                description: "PO-1044 moved. PO-1049 and PO-HIST-5-26 did not move.",
                duration: 15000,
            });
            expect(toast.success).not.toHaveBeenCalled();
            expect(toast.error).not.toHaveBeenCalled();
            expect(wrapper.vm.$router.currentRoute.value.path).toBe("/");
            expect(wrapper.get('[data-qa="model-action-form-banner-desc"]').text()).toBe(
                "1 of the selected purchase orders moved to Submitted. Confirm again to move 1 more.",
            );
            const text = wrapper.text();
            expect(text).toContain("Moved to Submitted.");
            expect(text).toContain("This object cannot be updated right now. Please try again.");
            expect(text).toContain("Submit for approval is not available from the Void state.");
            const confirm = wrapper.get('[data-qa="action-form-buttons"] button[type="submit"]');
            expect(confirm.text()).toBe("Submit for approval (1 of 3)");
        });

        scopedIt("sends only the record that did not move and can still move in the next confirm", async () => {
            const wrapper = await mountTransition(["4", "5", "6"]);
            await wrapper.get("form").trigger("submit");
            await flushPromises();
            executeTransition.mockClear();

            await wrapper.get("form").trigger("submit");
            await flushPromises();

            expect(executeTransition).toHaveBeenCalledTimes(1);
            const [, , pk, , , , dryRun] = executeTransition.mock.calls[0];
            expect(pk).toEqual(["5"]);
            expect(dryRun).toBe(false);
        });
    });
});
