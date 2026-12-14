import { scopedIt, withSetup } from "@tests/unit/utils.js";
import { useModelAction } from "@vueda/use/useModelAction.js";
import { DETAIL_VIEW_CRUD_NAME, LIST_VIEW_CRUD_NAME } from "@vueda/utils/constants.js";
import { FetchError } from "@vueda/utils/errors.js";
import { reactive } from "vue";

const mocks = vi.hoisted(() => {
    const modelConfig = {
        loading: false,
        info: { verboseName: "person", verboseNamePlural: "people" },
        config: { actionRedirects: { default: "detail" } },
    };
    return {
        modelConfig,
        routerPush: vi.fn(),
        routeQuery: {},
        // Assigned in beforeEach; the composable calls these factories during setup.
        fallbackList: null,
        instanceObject: null,
        useListInstanceCalls: vi.fn(),
        useObjectInstanceCalls: vi.fn(),
    };
});

const { modelConfig, routerPush } = mocks;
vi.mock("@vueda/use/useModelConfig.js", () => ({ useModelConfig: () => mocks.modelConfig }));
vi.mock("vue-router", () => ({
    useRouter: () => ({ push: mocks.routerPush }),
    useRoute: () => ({ query: mocks.routeQuery }),
}));
vi.mock("@arrai-innovations/reactive-helpers", async () => {
    const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
    return {
        ...actual,
        useListInstance: (...args) => {
            mocks.useListInstanceCalls(...args);
            return mocks.fallbackList;
        },
        useObjectInstance: (...args) => {
            mocks.useObjectInstanceCalls(...args);
            return mocks.instanceObject;
        },
    };
});

/**
 * A stand-in for a reactive-helpers instance: enough state for the composable's readiness gate and
 * error hand-off, with the action verbs spied.
 *
 * @returns {object} The instance stub.
 */
function createInstanceStub() {
    const state = reactive({ loading: false, errored: false, error: null });
    const stub = {
        state,
        clearError: vi.fn(() => {
            state.errored = false;
            state.error = null;
        }),
        bulkDelete: vi.fn(() => Promise.resolve(true)),
        delete: vi.fn(() => Promise.resolve(true)),
        executeAction: vi.fn(() => Promise.resolve({ ok: true })),
    };
    return stub;
}

/**
 * @param {object[]} [objectsInOrder] - The selected objects.
 * @returns {object} A fetch-state stand-in.
 */
function createFetchState(objectsInOrder = [{ id: 1 }, { id: 2 }]) {
    return reactive({
        objectsInOrder,
        objectsMap: new Map(objectsInOrder.map((obj) => [String(obj.id), obj])),
    });
}

describe("lib/use/useModelAction.js", () => {
    beforeEach(() => {
        modelConfig.loading = false;
        modelConfig.info = {
            verboseName: "person",
            verboseNamePlural: "people",
            actions: [
                { name: "archive", detail: true, bulk: true, methodNames: ["put", "patch"], urlPath: "archive" },
                { name: "destroy", detail: true, bulk: true, methodNames: ["delete"] },
            ],
        };
        modelConfig.config = { actionRedirects: { default: "detail" } };
        mocks.fallbackList = createInstanceStub();
        mocks.instanceObject = createInstanceStub();
        mocks.useListInstanceCalls.mockClear();
        mocks.useObjectInstanceCalls.mockClear();
        routerPush.mockClear();
        mocks.routeQuery = {};
    });

    scopedIt("derives target state from fetchState and falls back to pk", async () => {
        const fromFetchState = await withSetup(() =>
            useModelAction(
                reactive({
                    app: "app",
                    model: "person",
                    action: "archive",
                    pk: ["4", "7"],
                    fetchState: createFetchState([{ id: 4 }, { id: 7 }]),
                }),
            ),
        );
        expect(fromFetchState.state.pks.value).toEqual(["4", "7"]);
        expect(fromFetchState.state.pksAsString.value).toEqual(["4", "7"]);
        expect(fromFetchState.state.bulk.value).toBe(true);
        expect(fromFetchState.state.pkCount.value).toBe(2);

        const fromPk = await withSetup(() =>
            useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "9" })),
        );
        expect(fromPk.state.pks.value).toEqual(["9"]);
        expect(fromPk.state.pksAsString.value).toEqual(["9"]);
        expect(fromPk.state.bulk.value).toBe(false);
    });

    describe("Model with a custom lookup field", () => {
        beforeEach(() => {
            // A primary key field that is not named `id` shows that the keys come from the model info.
            modelConfig.info = { ...modelConfig.info, pk: "uuid", lookupField: "sage_id" };
        });

        /**
         * @param {object[]} rows - The loaded rows.
         * @param {boolean} [loading] - Whether the rows are still loading.
         * @returns {object} A loaded fetch-state stand-in.
         */
        const loadedRows = (rows, loading = false) =>
            reactive({
                loading,
                errored: false,
                objectsInOrder: rows,
                objectsMap: new Map(rows.map((row) => [String(row.uuid), row])),
            });

        scopedIt("targets one object through its lookup value", async () => {
            await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: "SAGE-1",
                        fetchState: loadedRows([{ uuid: "u-4", sage_id: "SAGE-1" }]),
                    }),
                ),
            );

            const objectProps = mocks.useObjectInstanceCalls.mock.calls[0][0].props;
            expect(objectProps.pk).toBe("SAGE-1");
            expect(objectProps.pkKey).toBe("sage_id");
        });

        scopedIt("sends the loaded rows' primary keys in a bulk request", async () => {
            const instanceList = createInstanceStub();
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: ["SAGE-1", "SAGE,2"],
                        instanceList,
                        fetchState: loadedRows([
                            { uuid: "u-4", sage_id: "SAGE-1" },
                            { uuid: "u-7", sage_id: "SAGE,2" },
                        ]),
                    }),
                ),
            );

            expect(modelAction.state.pks.value).toEqual(["u-4", "u-7"]);
            await modelAction.runAction({});
            expect(instanceList.executeAction).toHaveBeenCalledWith(expect.objectContaining({ pks: ["u-4", "u-7"] }));
        });

        scopedIt("names a route value that no loaded row holds and refuses to run", async () => {
            const instanceList = createInstanceStub();
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: ["SAGE-1", "SAGE-9"],
                        instanceList,
                        fetchState: loadedRows([{ uuid: "u-4", sage_id: "SAGE-1" }]),
                    }),
                ),
            );

            expect(modelAction.state.missingLookupValues.value).toEqual(["SAGE-9"]);
            expect(modelAction.state.missingMessage.value).toBe(
                "SAGE-9 was not found. It may have been deleted or renamed, or you may not have access to it.",
            );
            expect(modelAction.state.readyToDryRun.value).toBe(false);
            await expect(modelAction.runAction({})).rejects.toThrow("SAGE-9 was not found.");
            expect(instanceList.executeAction).not.toHaveBeenCalled();
        });

        scopedIt("waits for the rows before it can run a bulk action", async () => {
            const instanceList = createInstanceStub();
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: ["SAGE-1", "SAGE-2"],
                        instanceList,
                        fetchState: loadedRows([], true),
                    }),
                ),
            );

            expect(modelAction.state.pks.value).toEqual([]);
            expect(modelAction.state.missingLookupValues.value).toEqual([]);
            await expect(modelAction.runAction({})).rejects.toThrow("The selected objects have not loaded.");
            expect(instanceList.executeAction).not.toHaveBeenCalled();
        });

        scopedIt("sends only the rows that the route names", async () => {
            const instanceList = createInstanceStub();
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: ["SAGE-1", "SAGE-2"],
                        instanceList,
                        fetchState: loadedRows([
                            { uuid: "u-4", sage_id: "SAGE-1" },
                            { uuid: "u-7", sage_id: "SAGE-2" },
                            { uuid: "u-9", sage_id: "SAGE-3" },
                        ]),
                    }),
                ),
            );

            await modelAction.runAction({});
            expect(instanceList.executeAction).toHaveBeenCalledWith(expect.objectContaining({ pks: ["u-4", "u-7"] }));
        });

        scopedIt("reports a route value whose spelling no loaded row holds", async () => {
            modelConfig.info = { ...modelConfig.info, lookupField: "order_number" };
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: ["1001.0", "1002"],
                        instanceList: createInstanceStub(),
                        fetchState: loadedRows([
                            { uuid: "u-1", order_number: "1001" },
                            { uuid: "u-2", order_number: "1002" },
                        ]),
                    }),
                ),
            );

            expect(modelAction.state.missingLookupValues.value).toEqual(["1001.0"]);
            expect(modelAction.state.pks.value).toEqual(["u-2"]);
        });

        scopedIt("stops reporting missing rows once a real run removes them", async () => {
            const instanceList = createInstanceStub();
            const fetchState = loadedRows([
                { uuid: "u-4", sage_id: "SAGE-1" },
                { uuid: "u-7", sage_id: "SAGE-2" },
            ]);
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: ["SAGE-1", "SAGE-2"],
                        instanceList,
                        fetchState,
                    }),
                ),
            );

            await modelAction.runAction({});
            // A successful bulk delete removes the rows from the list.
            fetchState.objectsInOrder = [];
            fetchState.objectsMap = new Map();

            expect(modelAction.state.missingLookupValues.value).toEqual([]);
            expect(modelAction.state.missingMessage.value).toBe("");
        });

        scopedIt("redirects to the detail route by the lookup value", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "billing",
                        model: "invoice",
                        action: "archive",
                        pk: "SAGE-1",
                        fetchState: loadedRows([{ uuid: "u-4", sage_id: "SAGE-1" }]),
                    }),
                ),
            );

            await modelAction.redirectTo("success");

            expect(routerPush).toHaveBeenCalledWith(
                expect.objectContaining({ params: expect.objectContaining({ pk: "SAGE-1" }) }),
            );
        });
    });

    scopedIt("matches a composite key route that spells the key differently from the row", async () => {
        // Model info reports no lookup field when the lookup field is the primary key.
        modelConfig.info = { ...modelConfig.info, pk: "pk", lookupField: null };
        const modelAction = await withSetup(() =>
            useModelAction(
                reactive({
                    app: "app",
                    model: "orderline",
                    action: "archive",
                    pk: "[1, 42]",
                    fetchState: reactive({
                        loading: false,
                        errored: false,
                        objectsInOrder: [{ pk: ["1", "42"] }],
                        objectsMap: new Map([["1,42", { pk: ["1", "42"] }]]),
                    }),
                }),
            ),
        );

        expect(modelAction.state.missingLookupValues.value).toEqual([]);
        expect(modelAction.state.pks.value).toEqual(["[1, 42]"]);
    });

    scopedIt("runs on a route value that the rows leave out for a model with the default lookup", async () => {
        // A list queryset can be narrower than the detail queryset, so the rows can leave out a value that the
        // detail route serves. The request sends the route value, so the action still has its target.
        const modelAction = await withSetup(() =>
            useModelAction(
                reactive({
                    app: "app",
                    model: "person",
                    action: "archive",
                    pk: "5",
                    fetchState: reactive({ loading: false, errored: false, ...createFetchState([]) }),
                }),
            ),
        );

        expect(modelAction.state.missingLookupValues.value).toEqual([]);
        expect(modelAction.state.missingMessage.value).toBe("");
        expect(modelAction.state.readyToDryRun.value).toBe(true);
        await modelAction.runAction({});
        expect(mocks.instanceObject.executeAction).toHaveBeenCalledTimes(1);
    });

    describe("Default copy", () => {
        const setUp = (props) =>
            withSetup(() => useModelAction(reactive({ app: "catalog", model: "purchaseorder", ...props })));

        beforeEach(() => {
            modelConfig.info = { verboseName: "purchase order", verboseNamePlural: "purchase orders", actions: [] };
        });

        scopedIt("starts the prompt and toasts with a verb-phrase action name, for one record", async () => {
            const { state } = await setUp({ action: "send_reminder_email", pk: "9" });
            expect(state.confirmMessage.value).toBe("Send reminder email?");
            expect(state.actionSuccessSummary.value).toBe("Send reminder email succeeded");
            expect(state.actionErrorSummary.value).toBe("Send reminder email failed");
        });

        scopedIt("uses the same prompt and toasts for several records", async () => {
            const { state } = await setUp({ action: "send_reminder_email", pk: ["4", "7"] });
            expect(state.confirmMessage.value).toBe("Send reminder email?");
            expect(state.actionSuccessSummary.value).toBe("Send reminder email succeeded");
            expect(state.actionErrorSummary.value).toBe("Send reminder email failed");
        });

        scopedIt("leaves the route's model segment and the raw action name out of the error toast", async () => {
            const { state } = await setUp({ action: "partial_update", pk: "9" });
            expect(state.actionErrorSummary.value).toBe("Partial update failed");
            expect(state.actionErrorSummary.value).not.toContain("purchaseorder");
            expect(state.actionErrorSummary.value).not.toContain("partial_update");
        });

        scopedIt("keeps the casing and punctuation of an action verbose name", async () => {
            const { state } = await setUp({ action: "reopen", actionVerboseName: "Re-open", pk: "9" });
            expect(state.confirmMessage.value).toBe("Re-open?");
            expect(state.actionSuccessSummary.value).toBe("Re-open succeeded");
            expect(state.bannerTitle.value).toBe("Re-open purchase order");
            expect(state.viewOnlyMessage.value).toBe("Only viewing is permitted. You cannot re-open this record.");
        });

        scopedIt("names the model by its verbose name in the banner title", async () => {
            const single = await setUp({ action: "destroy", actionVerboseName: "delete", pk: "9" });
            expect(single.state.modelVerboseName.value).toBe("purchase order");
            expect(single.state.bannerTitle.value).toBe("Delete purchase order");
            expect(single.state.confirmMessage.value).toBe("Delete?");

            const bulk = await setUp({ action: "destroy", actionVerboseName: "delete", pk: ["4", "7"] });
            expect(bulk.state.modelVerboseName.value).toBe("purchase orders");
            expect(bulk.state.bannerTitle.value).toBe("Delete purchase orders");
        });

        scopedIt("leaves the model out of the banner title until model info gives its verbose name", async () => {
            modelConfig.loading = true;
            modelConfig.info = undefined;
            const { state } = await setUp({ action: "submit_for_approval", pk: "9" });
            expect(state.bannerTitle.value).toBe("Submit for approval");
            expect(state.confirmMessage.value).toBe("Submit for approval?");
        });

        scopedIt("uses the text that the caller passes in place of each default", async () => {
            const { state } = await setUp({
                action: "send_reminder_email",
                pk: "9",
                confirmMessage: "Email the buyer again?",
                actionSuccessSummary: "Reminder sent",
                actionErrorSummary: "Reminder not sent",
                bannerTitle: "Remind the buyer",
            });
            expect(state.confirmMessage.value).toBe("Email the buyer again?");
            expect(state.actionSuccessSummary.value).toBe("Reminder sent");
            expect(state.actionErrorSummary.value).toBe("Reminder not sent");
            expect(state.bannerTitle.value).toBe("Remind the buyer");
        });
    });

    describe("Transport instances", () => {
        scopedIt("creates a transport-only list when the caller supplies none", async () => {
            await withSetup(() => useModelAction(reactive({ app: "app", model: "person", action: "archive" })));
            expect(mocks.useListInstanceCalls).toHaveBeenCalledTimes(1);
        });

        scopedIt("uses the caller's list instead of creating one", async () => {
            const instanceList = createInstanceStub();
            await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", instanceList })),
            );
            expect(mocks.useListInstanceCalls).not.toHaveBeenCalled();
        });
    });

    describe("runAction", () => {
        scopedIt("routes a bulk action through the list's executeAction", async () => {
            const instanceList = createInstanceStub();
            const transformSubmitDataFn = vi.fn(() => ({ reason: "stale" }));
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({
                        app: "app",
                        model: "person",
                        action: "archive",
                        requestMethod: "PATCH",
                        instanceList,
                        fetchState: createFetchState([{ id: 4 }, { id: 7 }]),
                        transformSubmitDataFn,
                    }),
                ),
            );

            const result = await modelAction.runAction({
                formValues: { raw: true },
                dryRun: true,
                acknowledgeWarnings: "d1",
            });

            expect(instanceList.executeAction).toHaveBeenCalledWith({
                action: "archive",
                urlPath: "archive",
                pks: [4, 7],
                requestMethod: "PATCH",
                formData: { reason: "stale" },
                dryRun: true,
                acknowledgeWarnings: "d1",
            });
            expect(transformSubmitDataFn).toHaveBeenCalledWith({ raw: true });
            expect(result).toEqual({ ok: true });
        });

        scopedIt("routes a single action through the object's executeAction", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "9" })),
            );

            await modelAction.runAction({ formValues: {} });

            expect(mocks.instanceObject.executeAction).toHaveBeenCalledWith({
                action: "archive",
                urlPath: "archive",
                requestMethod: "PUT",
                formData: undefined,
                dryRun: false,
                acknowledgeWarnings: undefined,
            });
        });

        describe("URL segment and method from model info", () => {
            beforeEach(() => {
                modelConfig.info = {
                    verboseName: "invoice",
                    verboseNamePlural: "invoices",
                    actions: [
                        { name: "send", detail: true, bulk: false, methodNames: ["post"], urlPath: "send" },
                        { name: "mark-paid", detail: true, bulk: false, methodNames: ["put"], urlPath: "mark_paid" },
                        {
                            name: "settle",
                            detail: true,
                            bulk: true,
                            methodNames: ["get", "patch"],
                            urlPath: "settle-up",
                        },
                    ],
                };
            });

            scopedIt("sends POST, for the dry run and the confirmed request, to a POST-only action", async () => {
                const modelAction = await withSetup(() =>
                    useModelAction(reactive({ app: "billing", model: "invoice", action: "send", pk: "9" })),
                );

                await modelAction.runAction({ dryRun: true });
                await modelAction.runAction({});

                expect(mocks.instanceObject.executeAction).toHaveBeenCalledTimes(2);
                for (const [args] of mocks.instanceObject.executeAction.mock.calls) {
                    expect(args).toMatchObject({ action: "send", urlPath: "send", requestMethod: "POST" });
                }
            });

            scopedIt("sends a detail action to its reported urlPath", async () => {
                const modelAction = await withSetup(() =>
                    useModelAction(reactive({ app: "billing", model: "invoice", action: "mark-paid", pk: "9" })),
                );

                await modelAction.runAction({});

                expect(mocks.instanceObject.executeAction).toHaveBeenCalledWith(
                    expect.objectContaining({ action: "mark-paid", urlPath: "mark_paid", requestMethod: "PUT" }),
                );
            });

            scopedIt("sends an action without a reported urlPath to its name with dashes as underscores", async () => {
                modelConfig.info.actions.push({ name: "write-off", detail: true, bulk: false, methodNames: ["put"] });
                const modelAction = await withSetup(() =>
                    useModelAction(reactive({ app: "billing", model: "invoice", action: "write-off", pk: "9" })),
                );

                await modelAction.runAction({});

                expect(mocks.instanceObject.executeAction).toHaveBeenCalledWith(
                    expect.objectContaining({ action: "write-off", urlPath: "write_off", requestMethod: "PUT" }),
                );
            });

            scopedIt("sends a bulk action to its reported urlPath with its first write method", async () => {
                const instanceList = createInstanceStub();
                const modelAction = await withSetup(() =>
                    useModelAction(
                        reactive({
                            app: "billing",
                            model: "invoice",
                            action: "settle",
                            instanceList,
                            fetchState: createFetchState([{ id: 4 }, { id: 7 }]),
                        }),
                    ),
                );

                await modelAction.runAction({});

                expect(instanceList.executeAction).toHaveBeenCalledWith(
                    expect.objectContaining({
                        action: "settle",
                        urlPath: "settle-up",
                        pks: [4, 7],
                        requestMethod: "PATCH",
                    }),
                );
            });

            scopedIt("sends the requestMethod prop when methodNames lists it", async () => {
                const modelAction = await withSetup(() =>
                    useModelAction(
                        reactive({
                            app: "billing",
                            model: "invoice",
                            action: "settle",
                            pk: "9",
                            requestMethod: "patch",
                        }),
                    ),
                );

                await modelAction.runAction({});

                expect(mocks.instanceObject.executeAction).toHaveBeenCalledWith(
                    expect.objectContaining({ urlPath: "settle-up", requestMethod: "PATCH" }),
                );
            });

            scopedIt("sends no request when methodNames does not list the requestMethod prop", async () => {
                const modelAction = await withSetup(() =>
                    useModelAction(
                        reactive({ app: "billing", model: "invoice", action: "send", pk: "9", requestMethod: "PUT" }),
                    ),
                );

                expect(modelAction.state.requestMethod.value).toBeNull();
                expect(modelAction.state.viewOnly.value).toBe(true);
                await expect(modelAction.runAction({})).rejects.toThrow();
                expect(mocks.instanceObject.executeAction).not.toHaveBeenCalled();
            });
        });

        scopedIt("routes a bulk destroy through bulkDelete, keeping rows only on a dry run", async () => {
            const instanceList = createInstanceStub();
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({ app: "app", model: "person", action: "destroy", pk: ["4", "7"], instanceList }),
                ),
            );

            await modelAction.runAction({ dryRun: true });
            expect(instanceList.bulkDelete).toHaveBeenLastCalledWith(
                expect.objectContaining({ pks: ["4", "7"], dryRun: true, keepObjects: true }),
            );

            await modelAction.runAction({});
            expect(instanceList.bulkDelete).toHaveBeenLastCalledWith(
                expect.objectContaining({ pks: ["4", "7"], dryRun: false, keepObjects: false }),
            );
            expect(instanceList.executeAction).not.toHaveBeenCalled();
        });

        scopedIt("routes a single destroy through the object's delete, keeping state only on a dry run", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "destroy", pk: "9" })),
            );

            await modelAction.runAction({ dryRun: true });
            expect(mocks.instanceObject.delete).toHaveBeenLastCalledWith(
                expect.objectContaining({ dryRun: true, keepObject: true }),
            );

            await modelAction.runAction({});
            expect(mocks.instanceObject.delete).toHaveBeenLastCalledWith(
                expect.objectContaining({ dryRun: false, keepObject: false }),
            );
        });

        scopedIt("rethrows the instance's stored error and clears it from the instance", async () => {
            const failure = new FetchError("nope", new Response(null, { status: 500 }), {});
            mocks.instanceObject.executeAction.mockImplementation(() => {
                mocks.instanceObject.state.errored = true;
                mocks.instanceObject.state.error = failure;
                return Promise.resolve(null);
            });
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "9" })),
            );

            await expect(modelAction.runAction({})).rejects.toBe(failure);
            // The views hand the same state to the form as `fetchState`; left in place the error would
            // also render as a fetch-failure banner beside whatever useActionForm reports.
            expect(mocks.instanceObject.clearError).toHaveBeenCalled();
        });
    });

    describe("View-only actions", () => {
        beforeEach(() => {
            modelConfig.info.actions = [
                { name: "close", detail: true, bulk: true, methodNames: ["get"], urlPath: "close" },
            ];
        });

        scopedIt("sends no request when methodNames lists no write method", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "close", pk: "9" })),
            );

            expect(modelAction.state.requestMethod.value).toBeNull();
            expect(modelAction.state.viewOnly.value).toBe(true);
            expect(modelAction.state.readyToDryRun.value).toBe(false);
            await expect(modelAction.runAction({})).rejects.toThrow(
                "Only viewing is permitted. You cannot close this record.",
            );
            expect(mocks.instanceObject.executeAction).not.toHaveBeenCalled();
        });

        scopedIt("sends no request for an action that model info does not list", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "reopen", pk: "9" })),
            );

            expect(modelAction.state.viewOnly.value).toBe(true);
            await expect(modelAction.runAction({})).rejects.toThrow();
            expect(mocks.instanceObject.executeAction).not.toHaveBeenCalled();
        });

        scopedIt("reports view-only only after model info loads", async () => {
            modelConfig.loading = true;
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "close", pk: "9" })),
            );

            expect(modelAction.state.requestMethod.value).toBeNull();
            expect(modelAction.state.viewOnly.value).toBe(false);
        });

        scopedIt("is ready to dry run with a host runAction for an action that model info does not list", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({ app: "app", model: "person", action: "approve", pk: "9", runAction: vi.fn() }),
                ),
            );

            expect(modelAction.state.requestMethod.value).toBeNull();
            expect(modelAction.state.viewOnly.value).toBe(false);
            expect(modelAction.state.readyToDryRun.value).toBe(true);
        });

        scopedIt("stays view-only with a requestMethod prop that methodNames does not list", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({ app: "app", model: "person", action: "close", pk: "9", requestMethod: "POST" }),
                ),
            );

            expect(modelAction.state.viewOnly.value).toBe(true);
            await expect(modelAction.runAction({})).rejects.toThrow();
            expect(mocks.instanceObject.executeAction).not.toHaveBeenCalled();
        });

        scopedIt("runs destroy through the delete handler when model info lists it", async () => {
            modelConfig.info.actions.push({ name: "destroy", detail: true, bulk: true, methodNames: ["delete"] });
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "destroy", pk: "9" })),
            );

            expect(modelAction.state.requestMethod.value).toBe("DELETE");
            await modelAction.runAction({});
            expect(mocks.instanceObject.delete).toHaveBeenCalled();
        });

        scopedIt("blocks destroy when model info does not list it, even with the requestMethod prop", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({ app: "app", model: "person", action: "destroy", pk: "9", requestMethod: "DELETE" }),
                ),
            );

            expect(modelAction.state.requestMethod.value).toBeNull();
            expect(modelAction.state.viewOnly.value).toBe(true);
            await expect(modelAction.runAction({})).rejects.toThrow();
            expect(mocks.instanceObject.delete).not.toHaveBeenCalled();
        });
    });

    describe("readyToDryRun", () => {
        scopedIt("waits for the instance to finish loading", async () => {
            const instanceList = createInstanceStub();
            instanceList.state.loading = true;
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({ app: "app", model: "person", action: "archive", pk: ["4", "7"], instanceList }),
                ),
            );

            expect(modelAction.state.readyToDryRun.value).toBe(false);
            instanceList.state.loading = false;
            expect(modelAction.state.readyToDryRun.value).toBe(true);
        });

        scopedIt("carries no latch of its own: stays true across a dry-run call for the same target", async () => {
            // The per-target latch lives in `useActionForm`, keyed off `dryRunTarget` below -- `readyToDryRun`
            // only reports whether a dry run could run right now, so it recomputes to `true` again as soon as
            // the (stubbed, always-idle) action instance settles back down after the call.
            const fetchState = createFetchState([{ id: 4 }]);
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", fetchState })),
            );

            expect(modelAction.state.readyToDryRun.value).toBe(true);
            await modelAction.runAction({ dryRun: true });
            expect(modelAction.state.readyToDryRun.value).toBe(true);
        });

        scopedIt("waits for model info to load", async () => {
            modelConfig.loading = true;
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "9" })),
            );
            expect(modelAction.state.readyToDryRun.value).toBe(false);
        });

        scopedIt("stays false when dry runs are disabled", async () => {
            const modelAction = await withSetup(() =>
                useModelAction(
                    reactive({ app: "app", model: "person", action: "archive", pk: "9", enableDryRun: false }),
                ),
            );
            expect(modelAction.state.readyToDryRun.value).toBe(false);
        });
    });

    describe("dryRunTarget", () => {
        scopedIt("distinguishes actions and models sharing the same primary key", async () => {
            const props = reactive({ app: "app", model: "person", action: "archive", pk: "4" });
            const action = await withSetup(() => useModelAction(props));
            const first = action.state.dryRunTarget.value;
            props.action = "activate";
            const second = action.state.dryRunTarget.value;
            props.model = "group";
            expect(new Set([first, second, action.state.dryRunTarget.value]).size).toBe(3);
        });

        scopedIt("identifies the current target and changes when the selection changes", async () => {
            const fetchState = createFetchState([{ id: 4 }, { id: 7 }]);
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", fetchState })),
            );

            expect(modelAction.state.dryRunTarget.value).toBe(JSON.stringify(["app", "person", "archive", ["4", "7"]]));
            fetchState.objectsInOrder = [{ id: 5 }];
            fetchState.objectsMap = new Map([["5", { id: 5 }]]);
            expect(modelAction.state.dryRunTarget.value).toBe(JSON.stringify(["app", "person", "archive", ["5"]]));
        });
    });

    scopedIt("preserves transport cancellation for action forms", async () => {
        const request = Promise.resolve({});
        request.cancel = vi.fn();
        mocks.instanceObject.executeAction.mockReturnValueOnce(request);
        const action = await withSetup(() =>
            useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "4" })),
        );
        const result = action.runAction();
        result.cancel("target changed");
        expect(request.cancel).toHaveBeenCalledWith("target changed");
        await result;
    });

    scopedIt("does not consume the destination's instance error when a cancelled action settles", async () => {
        let resolveRequest;
        const request = new Promise((resolve) => {
            resolveRequest = resolve;
        });
        request.cancel = vi.fn();
        mocks.instanceObject.executeAction.mockReturnValueOnce(request);
        const action = await withSetup(() =>
            useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "4" })),
        );
        const result = action.runAction();
        result.cancel();
        const destinationError = new Error("Destination failed");
        mocks.instanceObject.state.errored = true;
        mocks.instanceObject.state.error = destinationError;
        resolveRequest(false);
        await result;
        expect(mocks.instanceObject.clearError).not.toHaveBeenCalled();
        expect(mocks.instanceObject.state.error).toBe(destinationError);
    });

    describe("redirectTo", () => {
        scopedIt("redirects through returnPath, list, and detail targets", async () => {
            mocks.routeQuery = { returnPath: "/back" };
            const returnPathAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "9" })),
            );
            await returnPathAction.redirectTo("success");
            expect(routerPush).toHaveBeenLastCalledWith("/back");

            mocks.routeQuery = {};
            const detailAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "9" })),
            );
            await detailAction.redirectTo("success");
            expect(routerPush).toHaveBeenLastCalledWith({
                name: DETAIL_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "detail", pk: "9" },
            });

            const bulkAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: ["4", "7"] })),
            );
            await bulkAction.redirectTo("success");
            expect(routerPush).toHaveBeenLastCalledWith({
                name: LIST_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "list" },
            });
        });

        scopedIt("sends a successful single destroy to the list, since its row no longer exists", async () => {
            mocks.routeQuery = {};
            const destroyAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "destroy", pk: "9" })),
            );
            await destroyAction.redirectTo("success");
            expect(routerPush).toHaveBeenLastCalledWith({
                name: LIST_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "list" },
            });
        });

        scopedIt("returns a cancelled destroy to the default detail view", async () => {
            mocks.routeQuery = {};
            const destroyAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "destroy", pk: "9" })),
            );
            await destroyAction.redirectTo("cancel");
            expect(routerPush).toHaveBeenLastCalledWith({
                name: DETAIL_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "detail", pk: "9" },
            });
        });

        scopedIt("follows an explicit destroy redirect after a successful destroy", async () => {
            mocks.routeQuery = {};
            modelConfig.config = { actionRedirects: { default: "detail", destroy: () => "archived" } };
            const destroyAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "destroy", pk: "9" })),
            );
            await destroyAction.redirectTo("success");
            expect(routerPush).toHaveBeenLastCalledWith({
                name: DETAIL_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "archived", pk: "9" },
            });
        });

        scopedIt("resolves true when the router navigates and false when it reports a failure", async () => {
            mocks.routeQuery = {};
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", pk: "9" })),
            );
            routerPush.mockResolvedValueOnce(undefined);
            expect(await modelAction.redirectTo("success")).toBe(true);
            routerPush.mockResolvedValueOnce(new Error("Navigation aborted"));
            expect(await modelAction.redirectTo("success")).toBe(false);

            mocks.routeQuery = { returnPath: "/back" };
            routerPush.mockResolvedValueOnce(new Error("Navigation duplicated"));
            expect(await modelAction.redirectTo("success")).toBe(false);
        });

        scopedIt("passes the run's targets to the redirect after a bulk destroy emptied the rows", async () => {
            modelConfig.config = {
                actionRedirects: { default: "detail", destroy: ({ bulk }) => (bulk ? "list" : "read") },
            };
            const instanceList = createInstanceStub();
            const fetchState = createFetchState([{ id: 4 }, { id: 7 }]);
            // A real bulk delete removes the deleted rows, so `pks` is empty by the time the redirect runs.
            instanceList.bulkDelete.mockImplementation(() => {
                fetchState.objectsInOrder = [];
                fetchState.objectsMap = new Map();
                return Promise.resolve(true);
            });
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "destroy", instanceList, fetchState })),
            );

            await modelAction.runAction({});
            await modelAction.redirectTo("success");

            expect(routerPush).toHaveBeenLastCalledWith({
                name: LIST_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "list" },
            });
        });

        scopedIt("names the run's target in the redirect after a single run emptied the rows", async () => {
            modelConfig.config = { actionRedirects: { default: "detail", archive: "archived" } };
            const fetchState = createFetchState([{ id: 4 }]);
            // The host stops showing the row once the run succeeds.
            mocks.instanceObject.executeAction.mockImplementation(() => {
                fetchState.objectsInOrder = [];
                fetchState.objectsMap = new Map();
                return Promise.resolve({ ok: true });
            });
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", fetchState })),
            );

            await modelAction.runAction({});
            await modelAction.redirectTo("success");

            expect(routerPush).toHaveBeenLastCalledWith({
                name: DETAIL_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "archived", pk: 4 },
            });
        });

        scopedIt("names the current target in the redirect after a real run failed", async () => {
            modelConfig.config = { actionRedirects: { default: "read" } };
            const fetchState = createFetchState([{ id: 4 }]);
            const failure = new FetchError("nope", new Response(null, { status: 500 }), {});
            mocks.instanceObject.executeAction.mockImplementation(() => {
                mocks.instanceObject.state.errored = true;
                mocks.instanceObject.state.error = failure;
                return Promise.resolve(null);
            });
            const modelAction = await withSetup(() =>
                useModelAction(reactive({ app: "app", model: "person", action: "archive", fetchState })),
            );

            await expect(modelAction.runAction({})).rejects.toBe(failure);
            // The failed run leaves its row in place, and the host then shows another row.
            fetchState.objectsInOrder = [{ id: 7 }];
            fetchState.objectsMap = new Map([["7", { id: 7 }]]);
            await modelAction.redirectTo("cancel");

            expect(routerPush).toHaveBeenLastCalledWith({
                name: DETAIL_VIEW_CRUD_NAME,
                params: { app: "app", model: "person", action: "read", pk: 7 },
            });
        });
    });
});
