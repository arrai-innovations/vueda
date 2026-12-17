import { scopedIt } from "@tests/unit/utils.js";
import flushPromises from "flush-promises";
import { reactive } from "vue";

const fetchModelInfo = vi.fn();
const getConfig = vi.fn();
const fetchWorkflowTransition = vi.fn();

const modelInfoStore = { fetchModelInfo };
const modelConfigStore = { getConfig };
const workflowStore = { fetchWorkflowTransition };

vi.mock("@vueda/stores/storeModelInfo.js", async (importOriginal) => ({
    ...(await importOriginal()),
    storeModelInfo: () => modelInfoStore,
}));

vi.mock("@vueda/stores/storeModelConfig.js", () => ({
    storeModelConfig: () => modelConfigStore,
}));

vi.mock("@vueda/stores/storeWorkflow.js", async (importOriginal) => ({
    ...(await importOriginal()),
    storeWorkflow: () => workflowStore,
}));

const userStoreMock = reactive({ identityGeneration: 0 });
vi.mock("@vueda/stores/storeUser.js", () => ({
    storeUser: vi.fn(() => userStoreMock),
}));

/**
 * Builds a model config whose `actionDetails` names the given DRF actions.
 *
 * @param {...string} actionNames - The DRF action names.
 * @returns {object} The model config.
 */
const configWithActions = (...actionNames) => ({
    actionDetails: Object.fromEntries(actionNames.map((name) => [name, { name }])),
});

describe("lib/use/useNavigation.js", () => {
    let useNavigation, ModelInfoError, WorkflowError, WorkflowPermissionDeniedError;

    const refusal = () => new ModelInfoError("Failed to fetch model info", { status: 403 }, { detail: "denied" });

    beforeEach(async () => {
        useNavigation = (await import("@vueda/use/useNavigation.js")).useNavigation;
        ({ ModelInfoError } = await import("@vueda/stores/storeModelInfo.js"));
        ({ WorkflowError, WorkflowPermissionDeniedError } = await import("@vueda/stores/storeWorkflow.js"));
        fetchModelInfo.mockReset();
        getConfig.mockReset();
        fetchWorkflowTransition.mockReset();
        fetchWorkflowTransition.mockResolvedValue([]);
        userStoreMock.identityGeneration = 0;
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    /**
     * Builds a one-app user config.
     *
     * @param {...object} models - The model entries.
     * @returns {object} The reactive user config.
     */
    const appConfig = (...models) =>
        reactive({
            apps: [{ name: "App", models }],
            customRoutes: [],
        });

    scopedIt("builds navigation from config and custom routes", async () => {
        fetchModelInfo.mockResolvedValue({});
        getConfig.mockResolvedValue(configWithActions("list", "create"));

        const userConfig = reactive({
            apps: [
                {
                    name: "Blog",
                    link: "/blog",
                    models: [{ name: "Post", link: "/blog/post", actions: ["list", "create"] }],
                },
            ],
            customRoutes: [{ name: "About", link: "/about" }],
        });

        const state = useNavigation(userConfig);
        await flushPromises();

        expect(fetchModelInfo).toHaveBeenCalledWith({ app: "Blog", model: "Post" });
        expect(getConfig).toHaveBeenCalledWith({ app: "Blog", model: "Post" });
        expect(state.navigation).toEqual([
            {
                name: "Blog",
                link: "/blog",
                children: [
                    {
                        name: "Post",
                        link: "/blog/post",
                        actions: [
                            { name: "list", link: "/blog/post/list" },
                            { name: "create", link: "/blog/post/create" },
                        ],
                    },
                ],
            },
            { name: "About", link: "/about" },
        ]);
        expect(state.loading).toBe(false);
        expect(state.error).toBe(null);
        expect(state.errored).toBe(false);
    });

    describe("a failure other than a refusal", () => {
        scopedIt.each([
            ["a 404", () => new ModelInfoError("Failed to fetch model info", { status: 404 }, {})],
            ["a 500", () => new ModelInfoError("Failed to fetch model info", { status: 500 }, {})],
            ["a network error", () => new TypeError("Failed to fetch")],
        ])("sets error, logs, and keeps the models that loaded on %s", async (_label, makeError) => {
            const failure = makeError();
            fetchModelInfo.mockImplementation(({ model }) =>
                model === "Bad" ? Promise.reject(failure) : Promise.resolve({}),
            );
            getConfig.mockResolvedValue(configWithActions("list"));
            const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});

            const state = useNavigation(
                appConfig(
                    { name: "Good", link: "/good", actions: ["list"] },
                    { name: "Bad", link: "/bad", actions: ["list"] },
                ),
            );
            await flushPromises();

            expect(state.navigation).toEqual([
                {
                    name: "App",
                    link: null,
                    children: [{ name: "Good", link: "/good", actions: [{ name: "list", link: "/good/list" }] }],
                },
            ]);
            expect(state.error).toBe(failure);
            expect(state.errored).toBe(true);
            expect(state.loading).toBe(false);
            expect(consoleSpy).toHaveBeenCalledWith("Error fetching model data for App.Bad:", failure);
        });

        scopedIt("sets error when workflow discovery fails with a status other than 403", async () => {
            const failure = new WorkflowError("Failed to fetch workflow transitions for model", { status: 500 }, {});
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list"));
            fetchWorkflowTransition.mockRejectedValue(failure);
            const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});

            const state = useNavigation(appConfig({ name: "Post", link: "/post", actions: ["list"] }));
            await flushPromises();

            expect(state.navigation[0].children).toEqual([]);
            expect(state.error).toBe(failure);
            expect(consoleSpy).toHaveBeenCalled();
        });

        scopedIt("clears the error when a rebuild succeeds", async () => {
            fetchModelInfo.mockRejectedValueOnce(new TypeError("Failed to fetch")).mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list"));
            vi.spyOn(console, "error").mockImplementation(() => {});

            const state = useNavigation(appConfig({ name: "Post", link: "/post", actions: ["list"] }));
            await flushPromises();
            expect(state.errored).toBe(true);

            userStoreMock.identityGeneration = 1;
            await flushPromises();

            expect(state.errored).toBe(false);
            expect(state.error).toBe(null);
            expect(state.navigation[0].children).toHaveLength(1);
        });
    });

    describe("a refused model info", () => {
        scopedIt("leaves the model out of the menu and logs nothing", async () => {
            fetchModelInfo.mockImplementation(({ model }) =>
                model === "Secret" ? Promise.reject(refusal()) : Promise.resolve({}),
            );
            getConfig.mockResolvedValue(configWithActions("list"));
            const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});

            const state = useNavigation(
                appConfig(
                    { name: "Post", link: "/post", actions: ["list"] },
                    { name: "Secret", link: "/secret", actions: ["list"] },
                ),
            );
            await flushPromises();

            expect(state.navigation[0].children.map((child) => child.name)).toEqual(["Post"]);
            expect(state.error).toBe(null);
            expect(state.errored).toBe(false);
            expect(consoleSpy).not.toHaveBeenCalled();
        });

        scopedIt("does not hide the model from the next user", async () => {
            fetchModelInfo.mockRejectedValueOnce(refusal()).mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list"));

            const state = useNavigation(appConfig({ name: "Post", link: "/post", actions: ["list"] }));
            await flushPromises();
            expect(state.navigation[0].children).toEqual([]);

            userStoreMock.identityGeneration = 1;
            await flushPromises();

            expect(state.navigation[0].children.map((child) => child.name)).toEqual(["Post"]);
        });
    });

    describe("the action list", () => {
        scopedIt("lists only the actions that actionDetails includes, mapping views to DRF actions", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list", "retrieve"));

            const state = useNavigation(
                appConfig({ name: "Post", link: "/post", actions: ["list", "create", "read", "update"] }),
            );
            await flushPromises();

            expect(state.navigation[0].children[0].actions).toEqual([
                { name: "list", link: "/post/list" },
                { name: "read", link: "/post/read" },
            ]);
        });

        scopedIt("lists an action that a workflow transition includes", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list"));
            fetchWorkflowTransition.mockResolvedValue([{ code: "approve" }]);

            const state = useNavigation(
                appConfig({ name: "Post", link: "/post", actions: ["list", "approve", "reject"] }),
            );
            await flushPromises();

            expect(fetchWorkflowTransition).toHaveBeenCalledWith("App", "Post");
            expect(state.navigation[0].children[0].actions.map((action) => action.name)).toEqual(["list", "approve"]);
        });

        scopedIt("keeps the CRUD actions when workflow discovery answers 403", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list"));
            fetchWorkflowTransition.mockRejectedValue(
                new WorkflowPermissionDeniedError(
                    "Failed to fetch workflow transitions for model",
                    { status: 403 },
                    {},
                ),
            );
            const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});

            const state = useNavigation(appConfig({ name: "Post", link: "/post", actions: ["list", "approve"] }));
            await flushPromises();

            expect(state.navigation[0].children[0].actions.map((action) => action.name)).toEqual(["list"]);
            expect(state.errored).toBe(false);
            expect(consoleSpy).not.toHaveBeenCalled();
        });

        scopedIt("leaves out a model when the user can open none of its configured actions", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list"));

            const state = useNavigation(
                appConfig(
                    { name: "Post", link: "/post", actions: ["list"] },
                    { name: "Draft", link: "/draft", actions: ["create"] },
                ),
            );
            await flushPromises();

            expect(state.navigation[0].children.map((child) => child.name)).toEqual(["Post"]);
            expect(state.errored).toBe(false);
        });

        scopedIt("keeps a model whose configuration names no actions", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue(configWithActions("list"));

            const state = useNavigation(appConfig({ name: "Post", link: "/post", actions: [] }));
            await flushPromises();

            expect(state.navigation[0].children).toEqual([{ name: "Post", link: "/post", actions: [] }]);
        });
    });

    describe("routeActions", () => {
        scopedIt("leaves out a model action that the model-wide routeActions leaves out", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue({
                ...configWithActions("list", "retrieve", "create"),
                routeActions: ["list", "retrieve"],
            });

            const state = useNavigation(
                appConfig({ name: "Post", link: "/post", actions: ["list", "read", "create"] }),
            );
            await flushPromises();

            expect(state.navigation[0].children[0].actions.map((action) => action.name)).toEqual(["list", "read"]);
        });

        scopedIt("lists a workflow transition that routeActions leaves out", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockResolvedValue({ ...configWithActions("list"), routeActions: ["list"] });
            fetchWorkflowTransition.mockResolvedValue([{ code: "approve" }]);

            const state = useNavigation(appConfig({ name: "Post", link: "/post", actions: ["list", "approve"] }));
            await flushPromises();

            expect(state.navigation[0].children[0].actions.map((action) => action.name)).toEqual(["list", "approve"]);
        });

        scopedIt("leaves out a model when routeActions closes all of its configured actions", async () => {
            fetchModelInfo.mockResolvedValue({});
            getConfig.mockImplementation(async ({ model }) =>
                model === "Draft"
                    ? { ...configWithActions("list", "create"), routeActions: ["list"] }
                    : configWithActions("list"),
            );

            const state = useNavigation(
                appConfig(
                    { name: "Post", link: "/post", actions: ["list"] },
                    { name: "Draft", link: "/draft", actions: ["create"] },
                ),
            );
            await flushPromises();

            expect(state.navigation[0].children.map((child) => child.name)).toEqual(["Post"]);
        });

        scopedIt("ignores a view-specific routeActions", async () => {
            fetchModelInfo.mockResolvedValue({});
            // a view's config would close `create`, but the menu reads only the model-wide config
            getConfig.mockImplementation(async ({ view }) => ({
                ...configWithActions("list", "create"),
                routeActions: view ? ["list"] : ["list", "create"],
            }));

            const state = useNavigation(appConfig({ name: "Post", link: "/post", actions: ["list", "create"] }));
            await flushPromises();

            expect(getConfig).toHaveBeenCalledWith({ app: "App", model: "Post" });
            expect(state.navigation[0].children[0].actions.map((action) => action.name)).toEqual(["list", "create"]);
        });
    });

    scopedIt("rebuilds navigation when the authenticated user changes", async () => {
        fetchModelInfo.mockResolvedValue({});
        getConfig.mockResolvedValue(configWithActions("list"));

        const userConfig = reactive({
            apps: [
                {
                    name: "Blog",
                    link: "/blog",
                    models: [{ name: "Post", link: "/blog/post", actions: ["list"] }],
                },
            ],
            customRoutes: [],
        });

        useNavigation(userConfig);
        await flushPromises();
        expect(fetchModelInfo).toHaveBeenCalledTimes(1);

        // the stores dropped their caches at the identity boundary, so the menu has to be rebuilt from
        // what the new user is permitted to see
        userStoreMock.identityGeneration = 1;
        await flushPromises();

        expect(fetchModelInfo).toHaveBeenCalledTimes(2);
        expect(getConfig).toHaveBeenCalledTimes(2);
    });

    scopedIt("does not let an invalidated navigation build overwrite the current navigation", async () => {
        let rejectPreviousFetch;
        fetchModelInfo
            .mockImplementationOnce(
                () =>
                    new Promise((resolve, reject) => {
                        rejectPreviousFetch = reject;
                    }),
            )
            .mockResolvedValueOnce({});
        getConfig.mockResolvedValue(configWithActions("list"));
        const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});

        const userConfig = reactive({
            apps: [
                {
                    name: "Blog",
                    link: "/blog",
                    models: [{ name: "Post", link: "/blog/post", actions: ["list"] }],
                },
            ],
            customRoutes: [],
        });

        const state = useNavigation(userConfig);

        userStoreMock.identityGeneration = 1;
        await flushPromises();

        expect(state.navigation[0].children).toHaveLength(1);

        rejectPreviousFetch(new Error("Auth scope invalidated"));
        await flushPromises();
        consoleSpy.mockRestore();

        expect(state.navigation[0].children).toHaveLength(1);
    });

    scopedIt("updates navigation when customRoutes change", async () => {
        fetchModelInfo.mockResolvedValue({});
        getConfig.mockResolvedValue(configWithActions("list"));

        const userConfig = reactive({
            apps: [
                {
                    name: "Blog",
                    link: "/blog",
                    models: [{ name: "Post", link: "/blog/post", actions: ["list"] }],
                },
            ],
            customRoutes: [],
        });

        const state = useNavigation(userConfig);
        await flushPromises();

        expect(state.navigation.length).toBe(1); // only app

        userConfig.customRoutes.push({ name: "Extra", link: "/extra" });
        await flushPromises();

        expect(state.navigation.length).toBe(2);
        expect(state.navigation[1]).toEqual({ name: "Extra", link: "/extra" });
    });
});
