import { scopedIt } from "@tests/unit/utils.js";
import { getAppModelDotName, getAppModelViewDotName } from "@vueda/utils/case.js";
import flushPromises from "flush-promises";
import { createPinia, setActivePinia } from "pinia";

const dummyModelInfo = {
    appLabel: "tim",
    model: "timesheet",
    verboseName: "timesheet",
    verboseNamePlural: "timesheets",
    pk: "id",
    fields: {
        id: {
            choices: false,
            label: "ID",
            many: false,
            read_only: true,
            required: false,
            type_db: "AutoField",
            type_model: "AutoField",
            type_serializer: "IntegerField",
            max_value: 2147483647,
            min_value: -2147483648,
            pk: true,
        },
        name: {
            choices: false,
            label: "Name",
            many: false,
            read_only: false,
            required: true,
            type_db: "CharField",
            type_model: "CharField",
            type_serializer: "CharField",
            max_length: 255,
        },
        description: {
            choices: false,
            label: "Description",
            many: false,
            read_only: false,
            required: false,
            type_db: "TextField",
            type_model: "TextField",
            type_serializer: "CharField",
        },
    },
    actions: [
        {
            name: "create",
            description: "create tim.timesheet",
            detail: false,
            bulk: false,
            methodNames: ["post"],
        },
        {
            name: "destroy",
            description: "destroy tim.timesheet",
            detail: true,
            bulk: true,
            methodNames: ["delete"],
            parameters: ["pk"],
        },
        {
            name: "list",
            description: "list tim.timesheet",
            detail: false,
            bulk: false,
            methodNames: ["get"],
        },
        {
            name: "partialUpdate",
            description: "partial_update tim.timesheet",
            detail: true,
            bulk: false,
            methodNames: ["patch"],
            parameters: ["pk"],
        },
        {
            name: "retrieve",
            description: "retrieve tim.timesheet",
            detail: true,
            bulk: false,
            methodNames: ["get"],
            parameters: ["pk"],
        },
        {
            name: "update",
            description: "update tim.timesheet",
            detail: true,
            bulk: false,
            methodNames: ["put"],
            parameters: ["pk"],
        },
        {
            name: "approve",
            description: "approve tim.timesheet",
            detail: true,
            bulk: true,
            methodNames: ["put"],
            parameters: ["args", "kwargs"],
        },
    ],
    expand: [
        {
            name: "employee",
            readOnly: false,
            many: false,
            appLabel: "empl",
            model: "employee",
            f: {
                id: {
                    choices: false,
                    label: "ID",
                    many: false,
                    readOnly: true,
                    required: false,
                    typeDb: "AutoField",
                    typeModel: "AutoField",
                    typeSerializer: "IntegerField",
                    maxValue: 2147483647,
                    minValue: -2147483648,
                    pk: true,
                },
                username: {
                    choices: false,
                    label: "Username",
                    many: false,
                    readOnly: false,
                    required: true,
                    typeDb: "CharField",
                    typeModel: "CharField",
                    typeSerializer: "CharField",
                    maxLength: 150,
                },
                email: {
                    choices: false,
                    label: "Email",
                    many: false,
                    readOnly: false,
                    required: true,
                    typeDb: "EmailField",
                    typeModel: "EmailField",
                    typeSerializer: "EmailField",
                },
            },
        },
        {
            name: "timesheet_days",
            readOnly: false,
            many: true,
            appLabel: "tim",
            model: "timesheetday",
            f: {
                id: {
                    choices: false,
                    label: "ID",
                    many: false,
                    readOnly: true,
                    required: false,
                    typeDb: "AutoField",
                    typeModel: "AutoField",
                    typeSerializer: "IntegerField",
                    maxValue: 2147483647,
                    minValue: -2147483648,
                    pk: true,
                },
                day: {
                    choices: false,
                    label: "Day",
                    many: false,
                    readOnly: false,
                    required: true,
                    typeDb: "DateField",
                    typeModel: "DateField",
                    typeSerializer: "DateField",
                },
            },
        },
    ],
    ordering: {
        default: ["week_start", "employee.last_name"],
        fields: [
            { name: "week_start", type: "date", ascending: false },
            { name: "employee.last_name", type: "alpha", ascending: true },
            { name: "employee.first_name", type: "alpha" },
        ],
    },
    filtering: {
        name: {
            label: "Name",
            fieldClass: "CharFilter",
            inputType: "text",
            lookupExprs: ["icontains", "exact"],
        },
    },
    columnTotals: {
        fields: ["hours", "product_price"],
    },
    permissions: [
        { codename: "activate_timesheet", name: "Can activate timesheet" },
        { codename: "add_timesheet", name: "Can add timesheet" },
        { codename: "view_timesheet", name: "Can view timesheet" },
    ],
    methods: ["get", "post", "put", "patch", "delete"],
    required_fields: ["name"],
    description: "A test timesheet model.",
    read_only: false,
    abstract: false,
};

describe("lib/stores/storeModelConfig.js", () => {
    let mockedFetchModelInfo, storeModelConfigModule, storeModelConfig, AuthScopeInvalidatedError;
    beforeEach(async () => {
        // Reset Pinia before each test.
        setActivePinia(createPinia());
        mockedFetchModelInfo = vi.fn();
        mockedFetchModelInfo.mockResolvedValue(dummyModelInfo);
        vi.doMock("@vueda/stores/storeModelInfo.js", () => ({
            storeModelInfo: () => ({
                fetchModelInfo: mockedFetchModelInfo,
            }),
        }));

        storeModelConfigModule = await import("@vueda/stores/storeModelConfig.js");
        storeModelConfig = storeModelConfigModule.storeModelConfig;
        ({ AuthScopeInvalidatedError } = await import("@vueda/utils/errors.js"));
    });
    afterEach(() => {
        vi.resetAllMocks();
        vi.resetModules();
    });

    describe("getConfig", () => {
        scopedIt("builds a default config from modelInfo that expands nothing", async () => {
            const store = storeModelConfig();
            // Clear any caches.
            store.builtConfigs = {};
            store.initialized = {};

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            const genericKey = getAppModelDotName({ app: "testApp", model: "testModel" });

            expect(config.verboseName).toBe("timesheet");
            expect(config.verboseNamePlural).toBe("timesheets");
            expect(config.displayFields).toEqual(["name", "description"]);
            expect(config.fetchFields).toEqual(["name", "description"]);
            expect(config.detailLinkField).toBeNull();
            expect(config.submitFields).toEqual(["name", "description"]);

            expect(config.expand).toEqual([]);
            expect(config.routeActions).toEqual([
                "create",
                "destroy",
                "list",
                "partialUpdate",
                "retrieve",
                "update",
                "approve",
            ]);
            expect(config.actions).toEqual([
                "create",
                "destroy",
                "list",
                "partialUpdate",
                "retrieve",
                "update",
                "approve",
            ]);

            // Filtering and ordering
            expect(config.filterables).toEqual(["name"]);
            expect(config.sortables).toEqual(["week_start", "employee.last_name", "employee.first_name"]);
            expect(config.sorted).toEqual(["-week_start", "employee.last_name"]);

            // Column totals: the names a list request may ask for. The parameter that asks is a
            // client constant, not part of the config built from model info.
            expect(config.totalables).toEqual(["hours", "product_price"]);

            expect(config.fieldDetails).toHaveProperty("id");
            expect(config.fieldDetails).toHaveProperty("name");
            expect(config.fieldDetails).toHaveProperty("description");

            // Nothing is expanded, so nothing is flattened; the declared expands stay available.
            expect(config.fieldDetails).not.toHaveProperty("employee.id");
            expect(config.fieldDetails).not.toHaveProperty("timesheet_days.id");

            expect(config.expandDetails).toHaveProperty("employee");
            expect(config.expandDetails).toHaveProperty("timesheet_days");

            expect(Object.keys(config.actionDetails)).toEqual(
                expect.arrayContaining(["create", "destroy", "list", "partialUpdate", "retrieve", "update", "approve"]),
            );

            expect(config.filterableDetails).toEqual(dummyModelInfo.filtering);
            expect(config.sortablesDetails).toEqual(dummyModelInfo.ordering.fields);

            expect(config.actionRedirects.default).toBe("update");

            expect(config.formProps).toEqual({});
            expect(config).not.toHaveProperty("allowShowAllPages");
            expect(config).not.toHaveProperty("alwaysShowAllPages");
            expect(config.fieldComponents).toEqual({});
            expect(config.fieldProps).toEqual({});
            expect(config.widgetComponents).toEqual({});
            expect(config.widgetProps).toEqual({});

            expect(store.builtConfigs).toHaveProperty(genericKey);
        });

        scopedIt("throws an error if app or model is missing", async () => {
            const store = storeModelConfig();
            await expect(store.getConfig({ app: null, model: "testModel" })).rejects.toThrow();
            await expect(() => store.setConfig({ app: "", model: "testModel" })).toThrow();
        });

        scopedIt("handles incomplete modelInfo data gracefully", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const incompleteModelInfo = {
                verboseName: "Incomplete Model",
                verboseNamePlural: "Incomplete Models",
            };

            mockedFetchModelInfo.mockResolvedValue(incompleteModelInfo);

            const config = await store.getConfig({ app: "incompleteApp", model: "incompleteModel" });
            expect(config).toEqual({
                formProps: {},
                fieldComponents: {},
                fieldProps: {},
                widgetComponents: {},
                widgetProps: {},
                columnComponents: {},
                columnProps: {},
                actionRedirects: {},
                actionDetails: {},
                fieldDetails: {},
                filterableDetails: {},
                sortableDetails: {},
                // Present and empty rather than absent, so a list view reading `config.totalables`
                // gets a list to filter rather than `undefined` when model info never arrived.
                totalables: [],
            });
        });

        scopedIt("handles errors from fetchModelInfo", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const errorMessage = "Simulated error fetching model info";
            mockedFetchModelInfo.mockRejectedValue(new Error(errorMessage));

            await expect(store.getConfig({ app: "errorApp", model: "errorModel" })).rejects.toThrow(errorMessage);
        });

        scopedIt.for([
            { actions: ["retrieve", "list"], expected: "read" },
            { actions: ["list"], expected: "list" },
            { actions: [], expected: null },
        ])("sets default redirect based on available actions", async ({ actions, expected }) => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
            customModelInfo.actions = customModelInfo.actions.filter((a) => actions.includes(a.name));
            mockedFetchModelInfo.mockResolvedValue(customModelInfo);

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.actionRedirects.default).toBe(expected);
        });

        scopedIt("uses empty filter and sort info when not provided", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
            delete customModelInfo.filtering;
            delete customModelInfo.ordering;
            mockedFetchModelInfo.mockResolvedValue(customModelInfo);

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.filterables).toEqual([]);
            expect(config.sortables).toEqual([]);
            expect(config.sorted).toEqual([]);
        });

        scopedIt("offers no column totals when the server advertises no section", async () => {
            // An older server sends no `model_column_totals` at all, which has to read the same way
            // as a model that declares no totals: nothing to offer, so nothing is asked for.
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
            delete customModelInfo.columnTotals;
            mockedFetchModelInfo.mockResolvedValue(customModelInfo);

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.totalables).toEqual([]);
        });

        scopedIt("ignores anything the totals section carries beyond the names", async () => {
            // The config takes `fields` and nothing else, so a server sending more (an older one
            // reporting the parameter name, say) neither breaks the build nor leaks into the config.
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
            customModelInfo.columnTotals = { param: "totals", fields: ["hours"] };
            mockedFetchModelInfo.mockResolvedValue(customModelInfo);

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.totalables).toEqual(["hours"]);
            expect(config).not.toHaveProperty("totalablesParam");
        });

        scopedIt("derives the default sort from ordering.default, honoring each field's ascending flag", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
            customModelInfo.ordering = {
                default: ["employee.first_name", "week_start"],
                fields: [
                    { name: "week_start", type: "date", ascending: false },
                    { name: "employee.first_name", type: "alpha", ascending: true },
                    { name: "employee.last_name", type: "alpha" },
                ],
            };
            mockedFetchModelInfo.mockResolvedValue(customModelInfo);

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            // Priority order follows `default`; direction follows each field's `ascending`.
            expect(config.sorted).toEqual(["employee.first_name", "-week_start"]);
        });

        scopedIt(
            "logs an error and assumes ascending when a default sort field has no boolean ascending flag",
            async () => {
                const store = storeModelConfig();
                store.builtConfigs = {};
                store.initialized = {};
                const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});

                const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
                customModelInfo.ordering = {
                    default: ["employee.last_name"],
                    // `ascending` is only ever omitted by the server for fields that aren't
                    // in `default`; a `default` entry missing it is a server contract bug.
                    fields: [{ name: "employee.last_name", type: "alpha" }],
                };
                mockedFetchModelInfo.mockResolvedValue(customModelInfo);

                const config = await store.getConfig({ app: "testApp", model: "testModel" });
                expect(config.sorted).toEqual(["employee.last_name"]);
                expect(consoleError).toHaveBeenCalledWith(expect.stringContaining("employee.last_name"));

                consoleError.mockRestore();
            },
        );

        scopedIt(
            "logs an error and assumes ascending when a default sort field has no matching ordering.fields entry",
            async () => {
                const store = storeModelConfig();
                store.builtConfigs = {};
                store.initialized = {};
                const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});

                const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
                customModelInfo.ordering = {
                    default: ["not_a_real_field"],
                    fields: [{ name: "week_start", type: "date", ascending: false }],
                };
                mockedFetchModelInfo.mockResolvedValue(customModelInfo);

                const config = await store.getConfig({ app: "testApp", model: "testModel" });
                expect(config.sorted).toEqual(["not_a_real_field"]);
                expect(consoleError).toHaveBeenCalledWith(expect.stringContaining("not_a_real_field"));

                consoleError.mockRestore();
            },
        );

        scopedIt("exposes the primary key via fieldDetails", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
            customModelInfo.pk = "uuid";
            customModelInfo.fields.id.pk = false;
            customModelInfo.fields.uuid = {
                ...customModelInfo.fields.id,
                label: "UUID",
                pk: true,
            };
            mockedFetchModelInfo.mockResolvedValue(customModelInfo);

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.fieldDetails.uuid.pk).toBe(true);
            expect(config.displayFields).not.toContain("uuid");

            const foundPk = Object.keys(config.fieldDetails).find((f) => config.fieldDetails[f].pk);
            expect(foundPk).toBe("uuid");
        });
    });

    describe("setConfig and config merging", () => {
        scopedIt.each(["name", null])("lets the list override the generic detailLinkField with %s", async (value) => {
            const store = storeModelConfig();
            store.setConfig(
                { app: "testApp", model: "testModel" },
                { detailLinkField: "description" },
                { list: { detailLinkField: value } },
            );
            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "list" });
            expect(config.detailLinkField).toBe(value);
        });

        scopedIt("applies generic custom config overrides", async () => {
            const store = storeModelConfig();
            // Clear caches
            store.builtConfigs = {};
            store.initialized = {};

            const genericKey = getAppModelDotName({ app: "testApp", model: "testModel" });
            const customGenericConfig = {
                verboseName: "Custom Timesheet",
                displayFields: ["name"],
                formProps: { custom: true },
            };
            store.setConfig({ app: "testApp", model: "testModel" }, customGenericConfig);

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.verboseName).toBe("Custom Timesheet");
            expect(config.displayFields).toEqual(["name"]);
            expect(config.formProps).toEqual({ custom: true });
            expect(store.builtConfigs).toHaveProperty(genericKey);
        });

        scopedIt("applies view-specific custom config overrides", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customGenericConfig = {
                submitFields: ["name", "description"],
                widgetProps: { default: { size: "medium" } },
            };
            const customSpecificConfig = {
                submitFields: ["description"],
                widgetProps: { default: { color: "blue" } },
            };
            store.setConfig({ app: "testApp", model: "testModel" }, customGenericConfig, {
                update: customSpecificConfig,
            });

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "update" });

            expect(config.submitFields).toEqual(["description"]);

            expect(config.widgetProps.default).toEqual({ size: "medium", color: "blue" });
        });

        scopedIt("applies a read view config to the retrieve view that looks it up", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, null, {
                read: { displayFields: ["name"] },
            });

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "retrieve" });

            expect(config.displayFields).toEqual(["name"]);
        });

        scopedIt("merges shallow and deep properties correctly", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customGenericConfig = {
                fieldComponents: { name: { component: "GenericNameField" } },
                fieldDetails: { name: { label: "Generic Name" } },
            };
            const customSpecificConfig = {
                fieldComponents: { name: { extraProp: "specific" } },
                fieldDetails: {
                    name: {
                        label: "Specific Name",
                        extra: true,
                    },
                },
            };
            store.setConfig({ app: "testApp", model: "testModel" }, customGenericConfig, {
                update: customSpecificConfig,
            });

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "update" });
            expect(config.fieldComponents.name).toEqual({
                component: "GenericNameField",
                extraProp: "specific",
            });
            expect(config.fieldDetails.name).toEqual({
                choices: false,
                extra: true,
                label: "Specific Name",
                many: false,
                max_length: 255,
                read_only: false,
                required: true,
                type_db: "CharField",
                type_model: "CharField",
                type_serializer: "CharField",
            });
        });

        scopedIt("merges columnComponents (shallow) and columnProps (deep) across configs", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customGenericConfig = {
                columnComponents: { name: "ColumnText", category: "ColumnModelLink" },
                columnProps: { category: { app: "catalog", view: "read" } },
            };
            const customSpecificConfig = {
                columnComponents: { category: "ColumnText" },
                columnProps: { category: { model: "widgetcategory" } },
            };
            store.setConfig({ app: "testApp", model: "testModel" }, customGenericConfig, {
                update: customSpecificConfig,
            });

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "update" });
            // shallow: per-field entries from both configs are present; the
            // view-specific value replaces the generic one for the same field.
            expect(config.columnComponents).toEqual({ name: "ColumnText", category: "ColumnText" });
            // deep: per-field prop objects merge key-by-key.
            expect(config.columnProps.category).toEqual({ app: "catalog", view: "read", model: "widgetcategory" });
        });

        scopedIt("flattens expansion details and applies custom overrides", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customGenericConfig = {
                expand: ["employee"],
                expandDetails: {
                    employee: {
                        extra: "generic",
                        f: {
                            username: { label: "Generic Username" },
                        },
                    },
                },
                fieldDetails: {
                    "employee.username": { placeholder: "Enter username" },
                },
            };
            const customSpecificConfig = {
                expandDetails: {
                    employee: {
                        extra: "specific",
                        f: {
                            username: { label: "Specific Username" },
                        },
                    },
                },
                fieldDetails: {
                    "employee.username": { placeholder: "Specific placeholder" },
                },
            };

            store.setConfig({ app: "testApp", model: "testModel" }, customGenericConfig, {
                update: customSpecificConfig,
            });

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "update" });

            expect(config.expandDetails.employee.extra).toBe("specific");

            expect(config.fieldDetails["employee.username"].label).toBe("Specific Username");
            expect(config.fieldDetails["employee.username"].placeholder).toBe("Specific placeholder");
        });

        scopedIt("supports null specific config entries", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, null, { update: null });

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "update" });
            expect(config.verboseName).toBe("timesheet");
        });

        scopedIt("falls back to default field lists when overrides provide empty arrays", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                {
                    displayFields: [],
                    fetchFields: [],
                    submitFields: [],
                },
            );

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.displayFields).toEqual(["name", "description"]);
            expect(config.fetchFields).toEqual(["name", "description"]);
            expect(config.submitFields).toEqual(["name", "description"]);
        });

        scopedIt("returns no expansion fields when expand array is empty", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, { expand: [] });

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.expand).toEqual([]);
            expect(config.fieldDetails).not.toHaveProperty("employee");
            expect(config.fieldDetails).not.toHaveProperty("timesheet_days");
        });

        scopedIt("flattens the details of each configured expand", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, { expand: ["employee", "timesheet_days"] });

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.expand).toEqual(["employee", "timesheet_days"]);
            expect(config.fieldDetails).toHaveProperty("employee");
            expect(config.fieldDetails).toHaveProperty("employee.id");
            expect(config.fieldDetails).toHaveProperty("employee.username");
            expect(config.fieldDetails).toHaveProperty("employee.email");
            expect(config.fieldDetails).toHaveProperty("timesheet_days");
            expect(config.fieldDetails).toHaveProperty("timesheet_days.id");
            expect(config.fieldDetails).toHaveProperty("timesheet_days.day");
        });

        describe("readOnly of an expanded relation", () => {
            // The form renders an expanded relation as an inline fieldset, and the inline reads
            // `fieldDetails[<name>].readOnly`. For a name in `expand`, that entry is the plain field merged
            // with the expand descriptor, and the descriptor's `readOnly` wins.
            for (const [plainReadOnly, expandReadOnly] of [
                [true, true],
                [true, false],
                [false, true],
            ]) {
                scopedIt(
                    `is ${expandReadOnly} when the plain field says ${plainReadOnly} and the expand says ${expandReadOnly}`,
                    async () => {
                        const store = storeModelConfig();
                        store.builtConfigs = {};
                        store.initialized = {};

                        const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
                        customModelInfo.fields.employee = {
                            label: "Employee",
                            many: false,
                            readOnly: plainReadOnly,
                            required: false,
                            typeSerializer: "PrimaryKeyRelatedField",
                        };
                        customModelInfo.expand.find((expand) => expand.name === "employee").readOnly = expandReadOnly;
                        mockedFetchModelInfo.mockResolvedValue(customModelInfo);
                        store.setConfig({ app: "testApp", model: "testModel" }, { expand: ["employee"] });

                        const config = await store.getConfig({ app: "testApp", model: "testModel", view: "update" });
                        expect(config.fieldDetails.employee.readOnly).toBe(expandReadOnly);
                    },
                );
            }
        });

        scopedIt("keeps a view-specific expand to that view", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, null, { list: { expand: ["employee"] } });

            const listConfig = await store.getConfig({ app: "testApp", model: "testModel", view: "list" });
            const updateConfig = await store.getConfig({ app: "testApp", model: "testModel", view: "update" });
            expect(listConfig.expand).toEqual(["employee"]);
            expect(updateConfig.expand).toEqual([]);
        });

        scopedIt("handles expansions lacking sub-field info", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const customModelInfo = JSON.parse(JSON.stringify(dummyModelInfo));
            delete customModelInfo.expand[0].f;
            mockedFetchModelInfo.mockResolvedValue(customModelInfo);
            store.setConfig({ app: "testApp", model: "testModel" }, { expand: ["employee"] });

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.fieldDetails).toHaveProperty("employee");
            expect(config.fieldDetails).not.toHaveProperty("employee.id");
        });
    });

    describe("expand config validation", () => {
        scopedIt("rejects a field list entry that reads through an expand the config does not request", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, { displayFields: ["name", "employee.username"] });

            await expect(store.getConfig({ app: "testApp", model: "testModel", view: "list" })).rejects.toThrow(
                /testApp\.testModel is invalid: displayFields names employee\.username, but expand does not name employee; fetchFields names employee\.username, but expand does not name employee\./,
            );
        });

        scopedIt("rejects a fields shorthand entry under an expand the view does not request", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                { fields: ["name", "employee.username"] },
                { list: { expand: ["employee"] } },
            );

            await expect(store.getConfig({ app: "testApp", model: "testModel", view: "list" })).resolves.toBeTruthy();
            await expect(store.getConfig({ app: "testApp", model: "testModel", view: "update" })).rejects.toThrow(
                /displayFields names employee\.username, but expand does not name employee/,
            );
        });

        scopedIt("accepts related, calculated, and nested field paths", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                {
                    displayFields: ["name", "related.label", "calculated.total"],
                    fetchFields: ["name", "description"],
                    submitFields: ["name", "description.summary"],
                },
            );

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "list" });
            expect(config.displayFields).toEqual(["name", "related.label", "calculated.total"]);
            expect(config.submitFields).toEqual(["name", "description.summary"]);
        });

        scopedIt("rejects a dotted entry whose prefix the model does not provide", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, { displayFields: ["name", "bogus.name"] });

            await expect(store.getConfig({ app: "testApp", model: "testModel", view: "list" })).rejects.toThrow(
                /displayFields names bogus\.name, but bogus is not a declared expand, a field, or a related or calculated path/,
            );
        });

        describe("a model that declares a client path namespace", () => {
            // The model declares a field named `related` and an expand named `calculated`, so a path through
            // either one would read from the row's related or calculated object instead of the row.
            const namespacedModelInfo = () => ({
                ...dummyModelInfo,
                fields: { ...dummyModelInfo.fields, related: { ...dummyModelInfo.fields.name, label: "Related" } },
                expand: [...dummyModelInfo.expand, { ...dummyModelInfo.expand[0], name: "calculated" }],
            });

            const buildWith = async (config) => {
                mockedFetchModelInfo.mockResolvedValue(namespacedModelInfo());
                const store = storeModelConfig();
                store.builtConfigs = {};
                store.initialized = {};
                store.setConfig({ app: "testApp", model: "testModel" }, config);
                return store.getConfig({ app: "testApp", model: "testModel", view: "list" });
            };

            scopedIt("rejects a dotted entry through a field of that name", async () => {
                await expect(buildWith({ displayFields: ["name", "related.label"] })).rejects.toThrow(
                    /displayFields names related\.label, but the model declares related, a name that the VUEDA client reserves for related and calculated paths\. Rename the serializer field or expand named related/,
                );
            });

            scopedIt("rejects a dotted entry through an expand of that name", async () => {
                await expect(
                    buildWith({ expand: ["calculated"], displayFields: ["name", "calculated.username"] }),
                ).rejects.toThrow(
                    /displayFields names calculated\.username, but the model declares calculated, a name that the VUEDA client reserves/,
                );
            });

            scopedIt("accepts the field of that name as a single segment", async () => {
                const config = await buildWith({ displayFields: ["name", "related"] });
                expect(config.displayFields).toEqual(["name", "related"]);
            });
        });

        scopedIt("rejects an expand that model info does not declare", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, null, {
                create: { expand: ["employee", "bogus"] },
            });

            await expect(store.getConfig({ app: "testApp", model: "testModel", view: "list" })).resolves.toBeTruthy();
            await expect(store.getConfig({ app: "testApp", model: "testModel", view: "create" })).rejects.toThrow(
                /testApp\.testModel is invalid: expand names bogus, which model info does not declare\./,
            );
        });

        scopedIt("checks only the first segment of a dotted expand entry", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig({ app: "testApp", model: "testModel" }, { expand: ["employee", "timesheet_days.day"] });

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.expand).toEqual(["employee", "timesheet_days.day"]);
        });
    });

    describe("submitFields validation", () => {
        scopedIt("rejects a submitFields entry that names an expand-flattened display field", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                {
                    expand: ["employee"],
                    submitFields: ["name", "employee.username"],
                },
            );

            await expect(store.getConfig({ app: "testApp", model: "testModel" })).rejects.toThrow(
                /submitFields for testApp\.testModel names expand-flattened display field\(s\): employee\.username/,
            );
        });

        scopedIt("drops an expand-flattened field the fields shorthand names, rather than rejecting", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                {
                    expand: ["employee"],
                    fields: ["name", "employee.username"],
                },
            );

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.displayFields).toEqual(["name", "employee.username"]);
            expect(config.fetchFields).toEqual(["name", "employee.username"]);
            expect(config.submitFields).toEqual(["name"]);
        });

        scopedIt("builds a list config from a fields shorthand naming an expand-flattened field", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                {
                    expand: ["employee"],
                    fields: ["name", "employee.username"],
                },
            );

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "list" });
            expect(config.displayFields).toEqual(["name", "employee.username"]);
            expect(config.submitFields).toEqual(["name"]);
        });

        scopedIt("builds a read config from a fields shorthand naming an expand-flattened field", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                {
                    expand: ["employee"],
                    fields: ["name", "employee.username"],
                },
            );

            const config = await store.getConfig({ app: "testApp", model: "testModel", view: "read" });
            expect(config.displayFields).toEqual(["name", "employee.username"]);
            expect(config.submitFields).toEqual(["name"]);
        });

        scopedIt("still rejects an explicitly declared submitFields entry naming a flattened field", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                { expand: ["employee"], fields: ["name"], submitFields: ["name", "employee.username"] },
            );

            await expect(store.getConfig({ app: "testApp", model: "testModel" })).rejects.toThrow(
                /submitFields for testApp\.testModel names expand-flattened display field\(s\): employee\.username/,
            );
        });

        scopedIt("allows the same expand-flattened field in displayFields and fetchFields", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            store.setConfig(
                { app: "testApp", model: "testModel" },
                {
                    expand: ["employee"],
                    displayFields: ["name", "employee.username"],
                    fetchFields: ["name", "employee.username"],
                    submitFields: ["name"],
                },
            );

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.displayFields).toEqual(["name", "employee.username"]);
            expect(config.fetchFields).toEqual(["name", "employee.username"]);
            expect(config.submitFields).toEqual(["name"]);
        });
    });

    describe("per-view field defaults", () => {
        // A workflow model as model info reaches the store: camelCased, with server-maintained
        // fields read-only and the server's `listDefault: false` on columns a list leaves out. The
        // server marks `valid_transitions` hidden, as it marks `formatted_name`.
        const field = (label, extra = {}) => ({ label, many: false, readOnly: false, required: false, ...extra });
        const workflowModelInfo = {
            ...dummyModelInfo,
            fields: {
                id: field("ID", { readOnly: true, pk: true }),
                formatted_name: field("Formatted Name", { readOnly: true, hidden: true }),
                reference: field("Reference", { required: true }),
                order_date: field("Order Date"),
                total_value: field("Total Value", { readOnly: true }),
                workflow_state_code: field("Workflow State Code", { readOnly: true, listDefault: false }),
                workflow_state_name: field("Workflow State Name", { readOnly: true }),
                valid_transitions: field("Valid Transitions", { readOnly: true, many: true, hidden: true }),
                created_at: field("Created At", { readOnly: true, listDefault: false }),
                updated_at: field("Updated At", { readOnly: true, listDefault: false }),
            },
        };
        const allFields = [
            "reference",
            "order_date",
            "total_value",
            "workflow_state_code",
            "workflow_state_name",
            "created_at",
            "updated_at",
        ];
        const writableFields = ["reference", "order_date"];
        const listColumns = ["reference", "order_date", "total_value", "workflow_state_name"];

        beforeEach(() => {
            mockedFetchModelInfo.mockResolvedValue(workflowModelInfo);
        });

        const getConfig = (view, genericConfig, specificConfigs) => {
            const store = storeModelConfig();
            if (genericConfig || specificConfigs) {
                store.setConfig({ app: "testApp", model: "testModel" }, genericConfig || {}, specificConfigs);
            }
            return store.getConfig({ app: "testApp", model: "testModel", view });
        };

        scopedIt("defaults a create form to writable fields", async () => {
            const config = await getConfig("create");
            expect(config.displayFields).toEqual(writableFields);
            expect(config.submitFields).toEqual(writableFields);
        });

        scopedIt("defaults an update form to every field but submits only writable ones", async () => {
            const config = await getConfig("update");
            expect(config.displayFields).toEqual(allFields);
            expect(config.fetchFields).toEqual(allFields);
            expect(config.submitFields).toEqual(writableFields);
        });

        scopedIt("keeps every field on the read view and the view-independent config", async () => {
            for (const view of ["read", null]) {
                const config = await getConfig(view);
                expect(config.displayFields).toEqual(allFields);
                expect(config.fetchFields).toEqual(allFields);
            }
        });

        scopedIt("leaves the hidden valid_transitions out of every default field list", async () => {
            for (const view of ["create", "read", "update", "list", null]) {
                const config = await getConfig(view);
                expect(config.displayFields).not.toContain("valid_transitions");
                expect(config.fetchFields).not.toContain("valid_transitions");
            }
        });

        scopedIt("shows valid_transitions on the read view when displayFields lists it", async () => {
            const config = await getConfig("read", { displayFields: ["reference", "valid_transitions"] });
            expect(config.displayFields).toEqual(["reference", "valid_transitions"]);
        });

        scopedIt("defaults list columns to fields the server does not flag, and fetches only those", async () => {
            const config = await getConfig("list");
            expect(config.displayFields).toEqual(listColumns);
            expect(config.displayFields).not.toEqual(
                expect.arrayContaining(["workflow_state_code", "valid_transitions", "created_at", "updated_at"]),
            );
            expect(config.fetchFields).toEqual(listColumns);
        });

        scopedIt("gives a model-wide displayFields precedence over every per-view default", async () => {
            const displayFields = ["reference", "created_at"];
            for (const view of ["create", "list", "update"]) {
                const config = await getConfig(view, { displayFields });
                expect(config.displayFields).toEqual(displayFields);
            }
        });

        scopedIt("fetches the columns an integrator names for a list when fetchFields is unset", async () => {
            const config = await getConfig("list", {}, { list: { displayFields: ["reference", "created_at"] } });
            expect(config.displayFields).toEqual(["reference", "created_at"]);
            expect(config.fetchFields).toEqual(["reference", "created_at"]);
        });

        scopedIt("keeps an explicit list fetchFields", async () => {
            const config = await getConfig("list", { fetchFields: ["reference", "workflow_state_code"] });
            expect(config.displayFields).toEqual(listColumns);
            expect(config.fetchFields).toEqual(["reference", "workflow_state_code"]);
        });

        scopedIt("keeps an explicit submitFields that names read-only fields", async () => {
            const config = await getConfig("create", { submitFields: ["reference", "total_value"] });
            expect(config.submitFields).toEqual(["reference", "total_value"]);
        });

        scopedIt("gives the fields shorthand precedence over every per-view default", async () => {
            const fields = ["reference", "workflow_state_code"];
            for (const view of ["create", "list"]) {
                const config = await getConfig(view, { fields });
                expect(config.displayFields).toEqual(fields);
                expect(config.fetchFields).toEqual(fields);
                expect(config.submitFields).toEqual(fields);
            }
        });
    });

    describe("fields and expands locked for one write action", () => {
        // A timesheet whose serializer locks `employee` for update and `supervisor` for create, and
        // declares an expand for each. `boss` expands `supervisor` through its `source`.
        const field = (label, extra = {}) => ({ label, many: false, readOnly: false, required: false, ...extra });
        const expand = (name, extra = {}) => ({
            name,
            readOnly: false,
            many: false,
            appLabel: "empl",
            model: "employee",
            f: { id: field("ID", { readOnly: true, pk: true }), number: field("Number") },
            ...extra,
        });
        const updateActions = ["update", "partial_update"];
        const lockedModelInfo = {
            ...dummyModelInfo,
            fields: {
                id: field("ID", { readOnly: true, pk: true }),
                period_start: field("Period Start"),
                employee: field("Employee", { readOnlyActions: updateActions }),
                supervisor: field("Supervisor", { readOnlyActions: ["create"] }),
                created_at: field("Created At", { readOnly: true }),
            },
            expand: [
                expand("employee", { readOnlyActions: updateActions }),
                expand("supervisor", { readOnlyActions: ["create"] }),
                expand("boss", { readOnlyActions: ["create"] }),
            ],
        };

        beforeEach(() => {
            mockedFetchModelInfo.mockResolvedValue(lockedModelInfo);
        });

        const getConfig = (view, genericConfig, specificConfigs) => {
            const store = storeModelConfig();
            if (genericConfig || specificConfigs) {
                store.setConfig({ app: "testApp", model: "testModel" }, genericConfig || {}, specificConfigs);
            }
            return store.getConfig({ app: "testApp", model: "testModel", view });
        };

        scopedIt("leaves a create-locked field out of the create form", async () => {
            const config = await getConfig("create");
            expect(config.displayFields).toEqual(["period_start", "employee"]);
            expect(config.submitFields).toEqual(["period_start", "employee"]);
            expect(config.fieldDetails.supervisor.readOnly).toBe(true);
            expect(config.fieldDetails.employee.readOnly).toBe(false);
        });

        scopedIt("shows an update-locked field read-only on the update form and does not submit it", async () => {
            const config = await getConfig("update");
            expect(config.displayFields).toEqual(["period_start", "employee", "supervisor", "created_at"]);
            expect(config.submitFields).toEqual(["period_start", "supervisor"]);
            expect(config.fieldDetails.employee.readOnly).toBe(true);
            expect(config.fieldDetails.supervisor.readOnly).toBe(false);
        });

        scopedIt("marks the expands that each form view's action locks read-only", async () => {
            const update = await getConfig("update");
            expect(update.expandDetails.employee.readOnly).toBe(true);
            expect(update.expandDetails.supervisor.readOnly).toBe(false);
            expect(update.expandDetails.boss.readOnly).toBe(false);

            const create = await getConfig("create");
            expect(create.expandDetails.employee.readOnly).toBe(false);
            expect(create.expandDetails.supervisor.readOnly).toBe(true);
            expect(create.expandDetails.boss.readOnly).toBe(true);
        });

        scopedIt("renders a configured expand of a locked field read-only", async () => {
            const update = await getConfig("update", { expand: ["employee"] });
            expect(update.fieldDetails.employee.readOnly).toBe(true);
            expect(update.fieldDetails["employee.number"].readOnly).toBe(false);
            expect(update.submitFields).not.toContain("employee");

            const create = await getConfig("create", { expand: ["boss"] });
            expect(create.fieldDetails.boss.readOnly).toBe(true);
        });

        scopedIt("leaves the list and read views unchanged", async () => {
            for (const view of ["list", "read", null]) {
                const config = await getConfig(view);
                expect(config.displayFields).toEqual(["period_start", "employee", "supervisor", "created_at"]);
                expect(config.submitFields).toEqual(["period_start", "employee", "supervisor"]);
                expect(config.fieldDetails.employee.readOnly).toBe(false);
                expect(config.fieldDetails.supervisor.readOnly).toBe(false);
                expect(config.expandDetails.employee.readOnly).toBe(false);
                expect(config.expandDetails.supervisor.readOnly).toBe(false);
            }
        });

        scopedIt("lets a model-wide config override the defaults for a locked field", async () => {
            const config = await getConfig("update", {
                fieldDetails: { employee: { readOnly: false } },
                expandDetails: { employee: { readOnly: false } },
                submitFields: ["period_start", "employee"],
            });
            expect(config.fieldDetails.employee.readOnly).toBe(false);
            expect(config.expandDetails.employee.readOnly).toBe(false);
            expect(config.submitFields).toEqual(["period_start", "employee"]);
        });

        scopedIt("lets a model-wide displayFields show a create-locked field", async () => {
            const config = await getConfig("create", { displayFields: ["period_start", "supervisor"] });
            expect(config.displayFields).toEqual(["period_start", "supervisor"]);
            expect(config.fieldDetails.supervisor.readOnly).toBe(true);
        });
    });

    describe("Caching and concurrency", () => {
        scopedIt("caches the built configuration", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            await store.getConfig({ app: "testApp", model: "testModel" });
            const genericKey = getAppModelDotName({ app: "testApp", model: "testModel" });
            store.builtConfigs[genericKey].customCacheTest = true;
            const config2 = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config2.customCacheTest).toBe(true);
        });

        scopedIt("invalidates cache after updating configuration with setConfig", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const config1 = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config1.verboseName).toBe("timesheet");

            const customGenericConfig = {
                verboseName: "Updated Timesheet",
            };
            store.setConfig({ app: "testApp", model: "testModel" }, customGenericConfig);

            const config2 = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config2.verboseName).toBe("Updated Timesheet");
        });

        scopedIt("returns the same promise for concurrent getConfig calls", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const promise1 = store.getConfig({ app: "testApp", model: "testModel" });
            const promise2 = store.getConfig({ app: "testApp", model: "testModel" });
            const config1 = await promise1;
            const config2 = await promise2;
            expect(config1).toBe(config2);
        });

        scopedIt("caches fetch failures so subsequent getConfig calls return the same error", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            mockedFetchModelInfo.mockRejectedValueOnce(new Error("Fetch error"));

            await expect(store.getConfig({ app: "testApp", model: "testModel" })).rejects.toThrow("Fetch error");

            expect(store.initialized).toHaveProperty(getAppModelDotName({ app: "testApp", model: "testModel" }));

            await expect(store.getConfig({ app: "testApp", model: "testModel" })).rejects.toThrow("Fetch error");

            expect(mockedFetchModelInfo).toHaveBeenCalledTimes(1);
        });

        scopedIt("does not apply setConfig if a config is in flight", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            let resolveFetch;
            const delayedPromise = new Promise((resolve) => {
                resolveFetch = resolve;
            });
            mockedFetchModelInfo.mockReturnValue(delayedPromise);

            const inFlightPromise = store.getConfig({ app: "testApp", model: "testModel" });

            store.setConfig({ app: "testApp", model: "testModel" }, { verboseName: "Updated Timesheet" });

            resolveFetch(dummyModelInfo);
            const config = await inFlightPromise;
            expect(config.verboseName).toBe("timesheet");
        });

        scopedIt("does not cache a build that setConfig superseded while it was in flight", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            let resolveFetch;
            mockedFetchModelInfo.mockReturnValueOnce(
                new Promise((resolve) => {
                    resolveFetch = resolve;
                }),
            );

            const staleBuild = store.getConfig({ app: "testApp", model: "testModel" });
            store.setConfig({ app: "testApp", model: "testModel" }, { verboseName: "Updated Timesheet" });
            resolveFetch(dummyModelInfo);
            await staleBuild;

            const config = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(config.verboseName).toBe("Updated Timesheet");
        });

        scopedIt("keeps the newer build in flight when a superseded build completes", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            let resolveStaleFetch;
            mockedFetchModelInfo.mockReturnValueOnce(
                new Promise((resolve) => {
                    resolveStaleFetch = resolve;
                }),
            );
            let resolveCurrentFetch;
            mockedFetchModelInfo.mockReturnValueOnce(
                new Promise((resolve) => {
                    resolveCurrentFetch = resolve;
                }),
            );

            const args = { app: "testApp", model: "testModel" };
            const key = getAppModelDotName(args);
            const staleBuild = store.getConfig(args);
            store.setConfig(args, { verboseName: "Updated Timesheet" });
            const currentBuild = store.getConfig(args);
            resolveStaleFetch(dummyModelInfo);
            await staleBuild;

            expect(store.initialized).toHaveProperty(key);
            expect(store.builtConfigs).not.toHaveProperty(key);

            const joined = store.getConfig(args);
            resolveCurrentFetch(dummyModelInfo);
            expect((await currentBuild).verboseName).toBe("Updated Timesheet");
            expect((await joined).verboseName).toBe("Updated Timesheet");
            expect(mockedFetchModelInfo).toHaveBeenCalledTimes(2);
        });

        scopedIt("cancels the in-flight promise when setConfig is called", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const cancellablePromise = new Promise(() => {});
            const cancelMock = vi.fn();
            cancellablePromise.cancel = cancelMock;

            mockedFetchModelInfo.mockReturnValue(cancellablePromise);

            const key = getAppModelDotName({ app: "testApp", model: "testModel" });
            store.getConfig({ app: "testApp", model: "testModel" });
            const cancelled = store.initialized[key];

            store.setConfig({ app: "testApp", model: "testModel" }, { verboseName: "Updated Timesheet" });

            expect(cancelMock).toHaveBeenCalled();
            expect(store.initialized[key]).toBeDefined();
            expect(store.initialized[key]).not.toBe(cancelled);
        });

        scopedIt("leaves configs of a model whose name extends this model's name", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const itemModel = { app: "testApp", model: "testModelItem" };
            await store.getConfig(itemModel);
            await store.getConfig({ ...itemModel, view: "list" });

            const cancellablePromise = new Promise(() => {});
            const cancelMock = vi.fn();
            cancellablePromise.cancel = cancelMock;
            mockedFetchModelInfo.mockReturnValue(cancellablePromise);
            store.getConfig({ ...itemModel, view: "update" });

            store.setConfig({ app: "testApp", model: "testModel" }, { verboseName: "Updated Timesheet" });

            expect(cancelMock).not.toHaveBeenCalled();
            expect(store.initialized).toHaveProperty(getAppModelViewDotName({ ...itemModel, view: "update" }));
            expect(store.builtConfigs).toHaveProperty(getAppModelDotName(itemModel));
            expect(store.builtConfigs).toHaveProperty(getAppModelViewDotName({ ...itemModel, view: "list" }));
        });
    });
    describe("setConfig rebuilds", () => {
        const args = { app: "testApp", model: "testModel" };
        const key = getAppModelDotName(args);

        /**
         * Makes the next model info fetch wait until the returned function is called.
         *
         * @returns {() => void} Resolves the fetch with the dummy model info.
         */
        const deferNextFetch = () => {
            let resolveFetch;
            mockedFetchModelInfo.mockReturnValueOnce(
                new Promise((resolve) => {
                    resolveFetch = resolve;
                }),
            );
            return () => resolveFetch(dummyModelInfo);
        };

        scopedIt("builds nothing when no config of the model is built", async () => {
            const store = storeModelConfig();

            store.setConfig(args, { verboseName: "Updated Timesheet" });

            expect(mockedFetchModelInfo).not.toHaveBeenCalled();
            expect(store.initialized).toEqual({});
            expect(store.builtConfigs).toEqual({});
        });

        scopedIt("keeps a built config until its rebuild replaces it", async () => {
            const store = storeModelConfig();
            await store.getConfig(args);
            const original = store.builtConfigs[key];

            const resolveFetch = deferNextFetch();
            store.setConfig(args, { verboseName: "Updated Timesheet" });
            await flushPromises();
            expect(store.builtConfigs[key]).toBe(original);

            resolveFetch();
            await flushPromises();
            expect(store.builtConfigs[key].verboseName).toBe("Updated Timesheet");
            expect(store.initialized).not.toHaveProperty(key);
        });

        scopedIt("returns the rebuild to getConfig calls made while it runs", async () => {
            const store = storeModelConfig();
            await store.getConfig(args);

            const resolveFetch = deferNextFetch();
            store.setConfig(args, { verboseName: "Updated Timesheet" });
            const joined = store.getConfig(args);
            resolveFetch();

            expect((await joined).verboseName).toBe("Updated Timesheet");
        });

        scopedIt("rebuilds every config of the model with the arguments of its first build", async () => {
            const store = storeModelConfig();
            await store.getConfig(args);
            const createConfig = await store.getConfig({ ...args, view: "create" });
            mockedFetchModelInfo.mockClear();

            store.setConfig(args, { verboseName: "Updated Timesheet" });
            await flushPromises();

            expect(mockedFetchModelInfo).toHaveBeenCalledTimes(2);
            expect(store.builtConfigs[key].verboseName).toBe("Updated Timesheet");
            const createKey = getAppModelViewDotName({ ...args, view: "create" });
            expect(store.builtConfigs[createKey].verboseName).toBe("Updated Timesheet");
            // the create defaults leave out the read-only id, so this shows the rebuild kept its view
            expect(store.builtConfigs[createKey].displayFields).toEqual(createConfig.displayFields);
            expect(store.builtConfigs[createKey].displayFields).not.toContain("id");
        });

        scopedIt("leaves the built configs of other models in place", async () => {
            const store = storeModelConfig();
            const otherArgs = { app: "testApp", model: "otherModel" };
            await store.getConfig(otherArgs);
            const otherConfig = store.builtConfigs[getAppModelDotName(otherArgs)];
            await store.getConfig(args);
            mockedFetchModelInfo.mockClear();

            store.setConfig(args, { verboseName: "Updated Timesheet" });
            await flushPromises();

            expect(mockedFetchModelInfo).toHaveBeenCalledTimes(1);
            expect(mockedFetchModelInfo).toHaveBeenCalledWith({ ...args, view: null });
            expect(store.builtConfigs[getAppModelDotName(otherArgs)]).toBe(otherConfig);
        });

        scopedIt("keeps the built config and stores the failure when a rebuild fails", async () => {
            const store = storeModelConfig();
            await store.getConfig(args);
            const original = store.builtConfigs[key];

            store.setConfig(args, { displayFields: ["name", "bogus.name"] });
            await flushPromises();

            expect(store.builtConfigs[key]).toBe(original);
            await expect(store.getConfig(args)).rejects.toThrow(/bogus/);
        });

        scopedIt("rebuilds a failed build with the new overrides", async () => {
            const store = storeModelConfig();
            mockedFetchModelInfo.mockRejectedValueOnce(new Error("Fetch error"));
            await expect(store.getConfig(args)).rejects.toThrow("Fetch error");

            store.setConfig(args, { verboseName: "Updated Timesheet" });
            await flushPromises();

            expect(store.builtConfigs[key].verboseName).toBe("Updated Timesheet");
        });

        scopedIt("drops a rebuild that clearAuthScoped cancels", async () => {
            const store = storeModelConfig();
            await store.getConfig(args);

            const resolveFetch = deferNextFetch();
            store.setConfig(args, { verboseName: "Updated Timesheet" });
            store.clearAuthScoped();
            resolveFetch();
            await flushPromises();

            expect(store.builtConfigs).toEqual({});
            expect(store.initialized).toEqual({});
        });
    });
    describe("clearAuthScoped", () => {
        scopedIt("empties builtConfigs and initialized but keeps the integrator's own configs", async () => {
            const store = storeModelConfig();
            store.setConfig(
                { app: "testApp", model: "testModel" },
                { verboseName: "Mine" },
                { list: { sorted: ["name"] } },
            );
            await store.getConfig({ app: "testApp", model: "testModel" });

            const genericKey = getAppModelDotName({ app: "testApp", model: "testModel" });
            expect(store.builtConfigs[genericKey]).toBeDefined();

            store.clearAuthScoped();

            expect(store.builtConfigs).toEqual({});
            expect(store.initialized).toEqual({});
            expect(store.genericConfigs[genericKey]).toEqual({ verboseName: "Mine" });
            expect(store.specificConfigs[`${genericKey}-list`]).toEqual({ sorted: ["name"] });
        });

        scopedIt("cancels in-flight builds", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            const cancellablePromise = new Promise(() => {});
            const cancelMock = vi.fn();
            cancellablePromise.cancel = cancelMock;
            mockedFetchModelInfo.mockReturnValue(cancellablePromise);

            store.getConfig({ app: "testApp", model: "testModel" });
            expect(store.initialized).toHaveProperty(getAppModelDotName({ app: "testApp", model: "testModel" }));

            store.clearAuthScoped();

            expect(cancelMock).toHaveBeenCalled();
            expect(store.initialized).toEqual({});
        });

        scopedIt("writes nothing when a build finishes after the clear", async () => {
            const store = storeModelConfig();
            store.builtConfigs = {};
            store.initialized = {};

            let resolveFetch;
            mockedFetchModelInfo.mockReturnValue(
                new Promise((resolve) => {
                    resolveFetch = resolve;
                }),
            );

            const inFlight = store.getConfig({ app: "testApp", model: "testModel" });
            store.clearAuthScoped();
            resolveFetch(dummyModelInfo);

            await expect(inFlight).rejects.toThrow(AuthScopeInvalidatedError);
            expect(store.builtConfigs).toEqual({});

            mockedFetchModelInfo.mockResolvedValue(dummyModelInfo);
            const rebuilt = await store.getConfig({ app: "testApp", model: "testModel" });
            expect(rebuilt.verboseName).toBe("timesheet");
        });
    });
});
