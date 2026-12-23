import writeLocksModelInfo from "../../../../../server/tests/fixtures/write-locks-model-info.json";
import { CalendarDate } from "@internationalized/date";
import { scopedIt, withSetup } from "@tests/unit/utils.js";
import flushPromises from "flush-promises";
import omit from "lodash-es/omit.js";

describe("lib/use/useFormModel.js", () => {
    let modelConfig;
    let vue;
    beforeEach(async () => {
        vi.doMock("@vueda/use/useModelConfig", () => ({
            useModelConfig: vi.fn(() => ({ config: {} })),
        }));
        vue = await import("vue");
        const useModelConfig = (await import("@vueda/use/useModelConfig")).useModelConfig;
        modelConfig = vue.reactive({ config: { fieldDetails: {} } });
        const modelConfigReturnValue = vue.readonly(modelConfig);
        useModelConfig.mockReturnValue(modelConfigReturnValue);
    });

    afterEach(() => {
        vi.resetAllMocks();
        vi.resetModules();
    });

    function makeBaseProps(overrides = {}) {
        const vue = require("vue");
        return vue.reactive({
            app: "foo",
            model: "bar",
            view: "create",
            fields: [],
            expand: [],
            fieldDetails: {},
            expandDetails: {},
            ...overrides,
        });
    }

    describe("field state computation", () => {
        scopedIt("creates field state including expansion fields", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["name", "department"],
                expand: ["department"],
                fieldDetails: {
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                    department: {
                        name: "department",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    department: {
                        f: {
                            title: {
                                name: "title",
                                typeSerializer: "CharField",
                                typeModel: "CharField",
                                many: false,
                                readOnly: false,
                            },
                        },
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;
            await flushPromises();

            expect([...state.baseFieldNames]).toEqual(["name", "department"]);
            expect([...state.expansionFieldNames]).toEqual(["department.title"]);
            expect([...state.expandedFieldNames]).toEqual(["department"]);

            expect(state.fieldComponents.name).toBeTruthy();
            expect(state.fieldComponents["department"]).toBeTruthy();
            expect(state.fieldComponents["department.title"]).toBeTruthy();
            expect(state.widgetComponents.name).toBeTruthy();
        });
        scopedIt("gives a read-only datetime field the read-only date widget and its options", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "read",
                fields: ["updated_at", "name"],
                expand: [],
                fieldDetails: {
                    updated_at: {
                        name: "updated_at",
                        typeSerializer: "DateTimeField",
                        typeModel: "DateTimeField",
                        many: false,
                        readOnly: true,
                    },
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: true,
                    },
                },
                expandDetails: {},
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;
            await flushPromises();

            expect(state.widgetComponents.updated_at).toBe(availableWidgets.WidgetDateTimeReadOnly);
            expect(state.widgetProps.updated_at.showTime).toBe(true);
            // The edit widget's props mean nothing to the read-only one.
            expect(state.widgetProps.updated_at.granularity).toBeUndefined();
            // A type with no read-only mapping keeps the plain read-only widget.
            expect(state.widgetComponents.name).toBe(availableWidgets.WidgetReadOnly);
        });
        scopedIt("gives a writable date field the read-only date widget on a read view", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                // A read view renders every field read-only, whether or not the server says so.
                view: "read",
                fields: ["release_date"],
                expand: [],
                fieldDetails: {
                    release_date: {
                        name: "release_date",
                        typeSerializer: "DateField",
                        typeModel: "DateField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {},
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;
            await flushPromises();

            expect(state.widgetComponents.release_date).toBe(availableWidgets.WidgetDateTimeReadOnly);
            expect(state.widgetProps.release_date.showTime).toBe(false);
        });
        scopedIt("keeps read-only date options when an override clears the read-only flag", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "update",
                fields: ["release_date", "opens_at"],
                expand: [],
                // An explicit false clears the effective read-only state, but a field the
                // server marks read-only still resolves to a read-only widget, so that
                // widget still needs its display options.
                fieldProps: {
                    release_date: { readOnly: false },
                    opens_at: { readOnly: false },
                },
                fieldDetails: {
                    release_date: {
                        name: "release_date",
                        typeSerializer: "DateField",
                        typeModel: "DateField",
                        many: false,
                        readOnly: true,
                    },
                    opens_at: {
                        name: "opens_at",
                        typeSerializer: "TimeField",
                        typeModel: "TimeField",
                        many: false,
                        readOnly: true,
                    },
                },
                expandDetails: {},
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;
            await flushPromises();

            expect(state.fieldProps.release_date.readOnly).toBe(false);
            expect(state.widgetComponents.release_date).toBe(availableWidgets.WidgetDateTimeReadOnly);
            expect(state.widgetProps.release_date.showTime).toBe(false);

            expect(state.widgetComponents.opens_at).toBe(availableWidgets.WidgetDateTimeReadOnly);
            expect(state.widgetProps.opens_at.format).toBe("t");
            expect(state.widgetProps.opens_at.showRelative).toBe(false);
        });
        scopedIt("uses expand details when field name contains '.'", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["department.title"],
                expand: ["department"],
                fieldDetails: {
                    department: {
                        name: "department",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    department: {
                        f: {
                            title: {
                                name: "title",
                                typeSerializer: "CharField",
                                typeModel: "CharField",
                                many: false,
                                readOnly: false,
                            },
                        },
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;

            await flushPromises();

            expect([...state.baseFieldNames]).toEqual([]);
            expect([...state.expansionFieldNames]).toEqual(["department.title"]);
            expect([...state.expandedFieldNames]).toEqual([]);

            expect(state.fieldComponents["department.title"]).toBeTruthy();
            expect(state.widgetComponents["department.title"]).toBeTruthy();
        });
        scopedIt("handles missing field details by clearing state", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const vue = await import("vue");
            const useModelConfig = (await import("@vueda/use/useModelConfig")).useModelConfig;

            const modelConfig = vue.readonly(vue.reactive({ config: {} }));
            useModelConfig.mockReturnValue(modelConfig);

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                // fields will be provided by model config once loaded
                expand: [],
                fieldDetails: {},
                expandDetails: {},
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents).toEqual({});
            expect(state.widgetComponents).toEqual({});
            expect([...state.baseFieldNames]).toEqual([]);
            expect([...state.expansionFieldNames]).toEqual([]);
            expect([...state.expandedFieldNames]).toEqual([]);
        });
        scopedIt("creates default details for top-level fields with underscore suffixes", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["display_"],
                expand: [],
                fieldDetails: {
                    display_: {
                        name: "display_",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                    },
                },
                expandDetails: {},
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect([...state.baseFieldNames]).toEqual(["display_"]);
            expect(state.fieldComponents.display_).toBeTruthy();
            expect(state.widgetComponents.display_).toBeTruthy();
        });
        scopedIt("creates default details for expansion fields with underscore suffixes", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["department.display_"],
                expand: ["department"],
                fieldDetails: {
                    department: {
                        name: "department",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    department: {
                        f: {
                            display_: {
                                name: "display_",
                                typeSerializer: "CharField",
                                typeModel: "CharField",
                                readOnly: true,
                            },
                        },
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;

            await flushPromises();

            expect([...state.baseFieldNames]).toEqual([]);
            expect([...state.expansionFieldNames]).toEqual(["department.display_"]);
            expect(state.fieldComponents["department.display_"]).toBeTruthy();
            expect(state.widgetComponents["department.display_"]).toBeTruthy();
            expect(state.fieldProps["department.display_"].readOnly).toBe(true);
        });
        scopedIt("defaults to [] when computedFields is falsey", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["name"],
                computedFields: null,
                fieldDetails: {
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.computedFields).toEqual([]);
            expect(state.fieldProps.name.contextless).toBe(false);
        });
        scopedIt("uses FormField for computed fields", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["score"],
                computedFields: ["score"],
                fieldDetails: {
                    score: {
                        name: "score",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.score).toStrictEqual(availableFields.FormField);
        });
        scopedIt("uses prop.fields when both prop and config supply fields", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["title"],
                fieldDetails: {
                    title: {
                        name: "title",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        readOnly: false,
                    },
                },
            });
            modelConfig.config.fields = ["name"];

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect([...state.baseFieldNames]).toEqual(["title"]);
        });
    });
    describe("expand from model config", () => {
        const departmentFieldDetails = {
            name: { name: "name", typeSerializer: "CharField", typeModel: "CharField", many: false, readOnly: false },
            department: {
                name: "department",
                typeSerializer: "PrimaryKeyRelatedField",
                typeModel: "ForeignKey",
                many: false,
                readOnly: false,
            },
        };
        const departmentExpandDetails = {
            department: {
                many: false,
                f: {
                    title: {
                        name: "title",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
            },
        };

        /**
         * Build form state for a form whose `expand` prop is left undefined, as every view leaves it.
         *
         * @param {string[]} configExpand - The model config's `expand`.
         * @returns {Promise<object>} The form state.
         */
        async function buildWithConfigExpand(configExpand) {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            modelConfig.config = {
                fieldDetails: departmentFieldDetails,
                expandDetails: departmentExpandDetails,
                expand: configExpand,
            };
            const props = makeBaseProps({
                view: "update",
                fields: ["name", "department"],
                expand: undefined,
                fieldDetails: undefined,
                expandDetails: undefined,
            });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return state;
        }

        scopedIt("renders a relation with its mapped field when the config expands nothing", async () => {
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const state = await buildWithConfigExpand([]);

            expect([...state.expandedFieldNames]).toEqual([]);
            expect([...state.expansionFieldNames]).toEqual([]);
            expect(state.fieldComponents.department).not.toBe(availableFields.FieldSetSingularStackedInline);
        });

        scopedIt("renders a relation the config expands as an inline fieldset", async () => {
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const state = await buildWithConfigExpand(["department"]);

            expect([...state.expandedFieldNames]).toEqual(["department"]);
            expect([...state.expansionFieldNames]).toEqual(["department.title"]);
            expect(state.fieldComponents.department).toBe(availableFields.FieldSetSingularStackedInline);
        });
    });
    describe("serializer field subclass", () => {
        // A project's `RolesField` subclasses `ManyRelatedField` only to filter the rows that it reads.
        const relationDetail = (typeSerializer, extra = {}) => ({
            name: "groups",
            typeSerializer,
            typeModel: "ManyToManyField",
            many: true,
            choices: true,
            readOnly: false,
            ...extra,
        });

        /**
         * Build a form with one relation field, and copy that field's widget and props.
         *
         * The form computes its widget and props from `modelConfig`, which the next call replaces. The copy keeps the
         * values that this call's field details produced, so a test can compare two builds.
         *
         * @param {object} detail - The relation's field details.
         * @returns {Promise<object>} The field's `widgetComponents`, `widgetProps`, and `fieldProps` entries, keyed by
         *   field name.
         */
        async function buildRelationForm(detail) {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            modelConfig.config = { fieldDetails: { groups: detail }, expandDetails: {}, expand: [] };
            const props = makeBaseProps({
                view: "update",
                fields: ["groups"],
                expand: undefined,
                fieldDetails: undefined,
                expandDetails: undefined,
            });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return {
                widgetComponents: { groups: state.widgetComponents.groups },
                widgetProps: { groups: { ...state.widgetProps.groups } },
                fieldProps: { groups: { ...state.fieldProps.groups } },
            };
        }

        scopedIt("renders a ManyRelatedField subclass with the stock ManyRelatedField widget and props", async () => {
            const stock = await buildRelationForm(relationDetail("ManyRelatedField"));
            const subclass = await buildRelationForm(
                relationDetail("RolesField", { typeSerializerAncestors: ["ManyRelatedField"] }),
            );

            expect(subclass.widgetComponents.groups).toBe(stock.widgetComponents.groups);
            expect(subclass.widgetProps.groups).toEqual(stock.widgetProps.groups);
            // The field props carry the field's own serializer type, which differs by design.
            const typeKeys = ["typeSerializer", "typeSerializerAncestors"];
            expect(omit(subclass.fieldProps.groups, typeKeys)).toEqual(omit(stock.fieldProps.groups, typeKeys));
        });

        scopedIt("uses a base entry mapped for the subclass's own name over the ancestor's choice entry", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");
            const { mergeDefaultFieldMappings } = await import("@vueda/utils/fieldMappings.js");
            const mappings = mergeDefaultFieldMappings({
                RolesField: {
                    ManyToManyField: {
                        // A name, because the merge deep-copies a component object.
                        widget: "WidgetTagsInput",
                        widgetProps: { placeholder: "Roles" },
                        default: true,
                    },
                },
            });
            try {
                const state = await buildRelationForm(
                    relationDetail("RolesField", { typeSerializerAncestors: ["ManyRelatedField"] }),
                );
                expect(state.widgetComponents.groups).toBe(availableWidgets.WidgetTagsInput);
                expect(state.widgetProps.groups).toMatchObject({ placeholder: "Roles" });
                // The stock ManyRelatedField choice entry adds `multiple: true`, which must not mix in.
                expect(state.widgetProps.groups).not.toHaveProperty("multiple");
            } finally {
                delete mappings.RolesField;
            }
        });

        scopedIt("uses the ancestor's entries when the subclass's entries do not cover its typeModel", async () => {
            const { mergeDefaultFieldMappings } = await import("@vueda/utils/fieldMappings.js");
            const mappings = mergeDefaultFieldMappings({
                RolesField: { ForeignKey: { widget: "WidgetTagsInput" } },
            });
            try {
                const stock = await buildRelationForm(relationDetail("ManyRelatedField"));
                const subclass = await buildRelationForm(
                    relationDetail("RolesField", { typeSerializerAncestors: ["ManyRelatedField"] }),
                );
                expect(subclass.widgetComponents.groups).toBe(stock.widgetComponents.groups);
                expect(subclass.widgetProps.groups).toEqual(stock.widgetProps.groups);
            } finally {
                delete mappings.RolesField;
            }
        });

        scopedIt("renders a ManyRelatedField subclass over a reverse foreign key read-only", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildRelationForm(
                relationDetail("OwnItemsField", {
                    typeSerializerAncestors: ["ManyRelatedField"],
                    typeModel: "ForeignKey",
                }),
            );

            expect(state.widgetComponents.groups).toBe(availableWidgets.WidgetModelReadOnly);
            expect(state.fieldProps.groups.readOnly).toBe(true);
        });

        // Model info reports a MultipleChoiceField as `many`, because its value is a list of choices.
        for (const typeModel of ["CharField", null]) {
            scopedIt(
                `renders a MultipleChoiceField over typeModel ${typeModel} with the ChoiceField multi-select`,
                async () => {
                    const { availableWidgets } = await import("@vueda/utils/formLookups.js");
                    const choiceDetail = (typeSerializer, extra = {}) => ({
                        name: "groups",
                        typeSerializer,
                        typeModel,
                        many: true,
                        choices: [{ label: "A", value: "a" }],
                        readOnly: false,
                        ...extra,
                    });

                    const state = await buildRelationForm(
                        choiceDetail("MultipleChoiceField", { typeSerializerAncestors: ["ChoiceField"] }),
                    );
                    // A ListField of ChoiceField reports its child's type, ChoiceField, with `many`.
                    const listOfChoices = await buildRelationForm(choiceDetail("ChoiceField"));

                    expect(state.widgetComponents.groups).toBe(availableWidgets.WidgetCombobox);
                    expect(state.widgetProps.groups).toMatchObject({ multiple: true });
                    expect(state.widgetProps.groups).toEqual(listOfChoices.widgetProps.groups);
                },
            );
        }

        // Model info reports a ListField of ChoiceField with its child's type and choices, and with `many`.
        for (const typeModel of ["CharField", null]) {
            scopedIt(
                `renders a ListField of ChoiceField over typeModel ${typeModel} with the ChoiceField multi-select`,
                async () => {
                    const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                    const state = await buildRelationForm({
                        name: "groups",
                        typeSerializer: "ChoiceField",
                        typeModel,
                        many: true,
                        choices: [
                            { label: "A", value: "a" },
                            { label: "B", value: "b" },
                        ],
                        readOnly: false,
                    });

                    expect(state.widgetComponents.groups).toBe(availableWidgets.WidgetCombobox);
                    expect(state.widgetProps.groups).toMatchObject({ multiple: true });
                },
            );
        }
    });
    describe("fields and expands locked for one write action", () => {
        /**
         * Build form state for the timesheet in `write-locks-model-info.json`, through the real model info and model
         * config stores.
         *
         * A server test checks the fixture against the real model info response. The fixture leaves out each
         * expand's `f`, so this adds one field to each expand for the inline to render.
         *
         * @param {string} view - The form's view.
         * @param {string[]} fields - The form's fields.
         * @param {string[]} configExpand - The model config's `expand`.
         * @returns {Promise<{state: object, config: object}>} The form state and the model config that it read.
         */
        async function buildLockedForm(view, fields, configExpand = []) {
            const serverData = {
                ...writeLocksModelInfo,
                model_actions: [],
                model_expands: writeLocksModelInfo.model_expands.map((expand) => ({
                    ...expand,
                    f: {
                        id: { type_serializer: "IntegerField", type_model: "AutoField", read_only: true, pk: true },
                        name: { type_serializer: "CharField", type_model: "CharField", read_only: false },
                    },
                })),
            };
            vi.doMock("@vueda/utils/fetchSupport.js", () => ({ fetchHelper: vi.fn().mockResolvedValue(serverData) }));
            vi.doMock("@vueda/utils/urls.js", () => ({ getUrl: () => "/info/" }));
            vi.doMock("@vueda/utils/connectionHostname.js", () => ({ httpOrHttpsHostname: "http://test" }));
            const { createPinia, setActivePinia } = await import("pinia");
            setActivePinia(createPinia());
            const { storeModelConfig } = await import("@vueda/stores/storeModelConfig.js");
            const store = storeModelConfig();
            const args = { app: "timesheet", model: "timesheet" };
            store.setConfig(args, { expand: configExpand });
            modelConfig.config = await store.getConfig({ ...args, view });

            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const props = makeBaseProps({
                ...args,
                view,
                fields,
                expand: undefined,
                fieldDetails: undefined,
                expandDetails: undefined,
            });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return { state, config: modelConfig.config };
        }

        scopedIt("renders an update-locked field read-only on the update form, and does not submit it", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const { state, config } = await buildLockedForm("update", ["employee", "supervisor"]);

            expect(state.widgetComponents.employee).toBe(availableWidgets.WidgetModelReadOnly);
            expect(state.fieldProps.employee.readOnly).toBe(true);
            expect(state.fieldProps.supervisor.readOnly).toBe(false);
            expect(config.submitFields).not.toContain("employee");
            expect(config.submitFields).toContain("supervisor");
        });

        scopedIt("leaves a create-locked field out of the create form's default fields", async () => {
            const { config } = await buildLockedForm("create", undefined);

            expect(config.displayFields).not.toContain("supervisor");
            expect(config.submitFields).not.toContain("supervisor");
            expect(config.displayFields).toContain("employee");
            expect(config.submitFields).toContain("employee");
        });

        scopedIt("renders the inline of an update-locked expand read-only on the update form", async () => {
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const { state } = await buildLockedForm("update", ["employee", "supervisor"], ["employee", "supervisor"]);

            expect(state.fieldComponents.employee).toBe(availableFields.FieldSetSingularStackedInline);
            expect(state.fieldProps.employee.readOnly).toBe(true);
            expect(state.fieldProps.supervisor.readOnly).toBe(false);
        });

        scopedIt("renders the inline of a create-locked expand read-only on the create form", async () => {
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const { state } = await buildLockedForm("create", ["employee", "supervisor"], ["employee", "supervisor"]);

            expect(state.fieldComponents.supervisor).toBe(availableFields.FieldSetSingularStackedInline);
            expect(state.fieldProps.supervisor.readOnly).toBe(true);
            expect(state.fieldProps.employee.readOnly).toBe(false);
        });

        // `manager` expands `supervisor` through `source`, and `timesheet_entries` is a to-many expand. Both share
        // the create lock. `approver` unlocks the `editable=False` `approved_by`, and no action locks it.
        for (const [view, locked] of [
            ["create", true],
            ["update", false],
        ]) {
            scopedIt(
                `renders the manager and timesheet entry inlines with readOnly ${locked} on the ${view} form`,
                async () => {
                    const { availableFields } = await import("@vueda/utils/formLookups.js");
                    const expand = ["manager", "timesheet_entries", "approver"];

                    const { state } = await buildLockedForm(view, expand, expand);

                    expect(state.fieldComponents.timesheet_entries).toBe(availableFields.FieldSetStackedInline);
                    expect(state.fieldProps.manager.readOnly).toBe(locked);
                    expect(state.fieldProps.timesheet_entries.readOnly).toBe(locked);
                    expect(state.fieldProps.approver.readOnly).toBe(false);
                },
            );
        }
    });
    describe("reverse foreign key", () => {
        const relationDetail = (typeModel, extra = {}) => ({
            name: "items",
            typeSerializer: "ManyRelatedField",
            typeModel,
            many: true,
            choices: true,
            readOnly: false,
            ...extra,
        });

        /**
         * Build form state for a form with one relation field, configured the way a view leaves it.
         *
         * @param {string} view - The form's view.
         * @param {object} detail - The relation's field details.
         * @param {string[]} configExpand - The model config's `expand`.
         * @returns {Promise<object>} The form state.
         */
        async function buildRelationForm(view, detail, configExpand = []) {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            modelConfig.config = {
                fieldDetails: { items: detail },
                expandDetails: { items: { many: true, f: {} } },
                expand: configExpand,
            };
            const props = makeBaseProps({
                view,
                fields: ["items"],
                expand: undefined,
                fieldDetails: undefined,
                expandDetails: undefined,
            });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return state;
        }

        for (const view of ["create", "update"]) {
            scopedIt(`renders a writable unexpanded reverse foreign key read-only on the ${view} form`, async () => {
                const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                const state = await buildRelationForm(view, relationDetail("ForeignKey"));

                expect(state.widgetComponents.items).toBe(availableWidgets.WidgetModelReadOnly);
                expect(state.fieldProps.items.readOnly).toBe(true);
            });

            scopedIt(`renders a read-only unexpanded reverse foreign key read-only on the ${view} form`, async () => {
                const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                const state = await buildRelationForm(view, relationDetail("ForeignKey", { readOnly: true }));

                expect(state.widgetComponents.items).toBe(availableWidgets.WidgetModelReadOnly);
            });

            scopedIt(`renders an expanded reverse foreign key as an inline on the ${view} form`, async () => {
                const { availableFields } = await import("@vueda/utils/formLookups.js");

                const state = await buildRelationForm(view, relationDetail("ForeignKey"), ["items"]);

                expect(state.fieldComponents.items).toBe(availableFields.FieldSetStackedInline);
                expect(state.widgetComponents.items).toBeNull();
                expect(state.fieldProps.items.readOnly).toBe(false);
            });

            scopedIt(`keeps the multi-select widget for a many-to-many relation on the ${view} form`, async () => {
                const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                const state = await buildRelationForm(view, relationDetail("ManyToManyField"));

                expect(state.widgetComponents.items).toBe(availableWidgets.WidgetCombobox);
                expect(state.fieldProps.items.readOnly).toBe(false);
            });
        }
    });
    describe("decimal and float fields", () => {
        /**
         * Build form state for a form with one `price` field.
         *
         * @param {string} view - The form's view.
         * @param {object} detail - The field's details.
         * @param {object} [overrides] - Extra form props, such as `widgetProps`.
         * @returns {Promise<object>} The form state.
         */
        async function buildPriceForm(view, detail, overrides = {}) {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const fieldDetails = { price: { name: "price", readOnly: false, many: false, ...detail } };
            modelConfig.config = { fieldDetails };
            const props = makeBaseProps({ view, fields: ["price"], fieldDetails, ...overrides });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return state;
        }

        const decimal = { typeSerializer: "DecimalField", typeModel: "DecimalField", maxDigits: 10, decimalPlaces: 2 };

        scopedIt("edits a decimal field with the decimal input at the field's decimal places", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildPriceForm("update", decimal);

            expect(state.widgetComponents.price).toBe(availableWidgets.WidgetDecimalInput);
            expect(state.widgetProps.price.decimalPlaces).toBe(2);
        });

        scopedIt("passes zero decimal places", async () => {
            const state = await buildPriceForm("update", { ...decimal, decimalPlaces: 0 });

            expect(state.widgetProps.price.decimalPlaces).toBe(0);
        });

        scopedIt("lets the form's widgetProps override the decimal places", async () => {
            const state = await buildPriceForm("update", decimal, { widgetProps: { price: { decimalPlaces: 4 } } });

            expect(state.widgetProps.price.decimalPlaces).toBe(4);
        });

        scopedIt("keeps the decimal places off the read-only widget on a read view", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildPriceForm("read", decimal);

            expect(state.widgetComponents.price).toBe(availableWidgets.WidgetReadOnly);
            expect(state.widgetProps.price.decimalPlaces).toBeUndefined();
        });

        scopedIt("edits a float field with the number input without step snapping", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildPriceForm("update", { typeSerializer: "FloatField", typeModel: "FloatField" });

            expect(state.widgetComponents.price).toBe(availableWidgets.WidgetNumberInput);
            expect(state.widgetProps.price.stepSnapping).toBe(false);
            expect(state.widgetProps.price.formatOptions).toEqual({ maximumFractionDigits: 20, useGrouping: false });
        });

        scopedIt("keeps the number input's props off the read-only widget on a float field's read view", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildPriceForm("read", { typeSerializer: "FloatField", typeModel: "FloatField" });

            expect(state.widgetComponents.price).toBe(availableWidgets.WidgetReadOnly);
            expect(state.widgetProps.price).not.toHaveProperty("stepSnapping");
            expect(state.widgetProps.price).not.toHaveProperty("formatOptions");
        });
    });

    describe("values inside fieldProps and widgetProps", () => {
        /**
         * Build form state for a form with one `starts_on` field.
         *
         * @param {"model config"|"form props"} source - Where the field and widget props come from.
         * @param {object} propMaps - The `fieldProps` and `widgetProps` maps.
         * @returns {Promise<object>} The form state.
         */
        async function buildDateForm(source, propMaps) {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const fieldDetails = {
                starts_on: { name: "starts_on", readOnly: false, typeSerializer: "DateField", typeModel: "DateField" },
            };
            const fromConfig = source === "model config";
            modelConfig.config = { fieldDetails, ...(fromConfig ? propMaps : {}) };
            const props = makeBaseProps({ fields: ["starts_on"], fieldDetails, ...(fromConfig ? {} : propMaps) });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return state;
        }

        for (const source of ["model config", "form props"]) {
            for (const mapName of ["fieldProps", "widgetProps"]) {
                scopedIt(`keeps the methods of a class instance in ${mapName} from ${source}`, async () => {
                    const limit = new CalendarDate(2026, 12, 15);

                    const state = await buildDateForm(source, {
                        [mapName]: { starts_on: { limit, nested: { limits: [limit] } } },
                    });

                    const { limit: passed, nested } = state[mapName].starts_on;
                    for (const instance of [passed, nested.limits[0]]) {
                        expect(instance).toBeInstanceOf(CalendarDate);
                        expect(instance.add({ days: 1 }).toString()).toBe("2026-12-16");
                    }
                });

                scopedIt(`unwraps the refs in ${mapName} from ${source}`, async () => {
                    const limit = new CalendarDate(2026, 12, 15);

                    const state = await buildDateForm(source, {
                        // markRaw keeps the reactive test props from unwrapping the refs before the form does
                        [mapName]: {
                            starts_on: vue.markRaw({
                                direct: vue.ref("a"),
                                limit: vue.shallowRef(limit),
                                nested: { list: [vue.ref("b"), { deep: vue.ref("c") }] },
                            }),
                        },
                    });

                    const passed = vue.toRaw(state[mapName].starts_on);
                    expect(passed.direct).toBe("a");
                    expect(passed.limit).toBe(limit);
                    expect(passed.nested).toEqual({ list: ["b", { deep: "c" }] });
                });
            }
        }

        scopedIt("merges themeOverride across the form, field, and widget layers", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const fieldDetails = { name: { name: "name", readOnly: false, typeSerializer: "CharField" } };
            const layer = (part) => ({ Input: { root: { [part]: part } } });
            modelConfig.config = { fieldDetails, widgetProps: { name: { themeOverride: layer("configWidget") } } };
            const props = makeBaseProps({
                fields: ["name"],
                fieldDetails,
                themeOverride: layer("form"),
                fieldProps: { name: { themeOverride: layer("field") } },
                widgetProps: { name: { themeOverride: layer("widget") } },
            });

            const state = await withSetup(() => useFormModel(props));
            await flushPromises();

            expect(state.fieldProps.name.themeOverride.Input.root).toEqual({ form: "form", field: "field" });
            expect(state.widgetProps.name.themeOverride.Input.root).toEqual({
                form: "form",
                field: "field",
                configWidget: "configWidget",
                widget: "widget",
            });
        });
    });

    describe("email and URL fields over a model CharField or TextField", () => {
        /**
         * Build form state for a form with one `contact` field.
         *
         * @param {string} view - The form's view.
         * @param {object} detail - The field's details.
         * @returns {Promise<object>} The form state.
         */
        async function buildContactForm(view, detail) {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const fieldDetails = { contact: { name: "contact", readOnly: false, many: false, ...detail } };
            modelConfig.config = { fieldDetails };
            const props = makeBaseProps({ view, fields: ["contact"], fieldDetails });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return state;
        }

        const cases = [
            ["EmailField", "CharField", "WidgetEmailReadOnly", "email"],
            ["EmailField", "TextField", "WidgetEmailReadOnly", "email"],
            ["URLField", "CharField", "WidgetUrlReadOnly", "url"],
            ["URLField", "TextField", "WidgetUrlReadOnly", "url"],
        ];

        for (const [typeSerializer, typeModel, readOnlyWidget, inputType] of cases) {
            scopedIt(`edits ${typeSerializer} over a ${typeModel} with a text input`, async () => {
                const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                const state = await buildContactForm("update", { typeSerializer, typeModel });

                expect(state.widgetComponents.contact).toBe(availableWidgets.WidgetTextInput);
                expect(state.widgetProps.contact.type).toBe(inputType);
            });

            scopedIt(`shows ${typeSerializer} over a ${typeModel} with ${readOnlyWidget} on a read view`, async () => {
                const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                const state = await buildContactForm("read", { typeSerializer, typeModel });

                expect(state.widgetComponents.contact).toBe(availableWidgets[readOnlyWidget]);
            });

            scopedIt(`edits a many-valued ${typeSerializer} over a ${typeModel} with one input per value`, async () => {
                const { availableFields, availableWidgets } = await import("@vueda/utils/formLookups.js");

                const state = await buildContactForm("update", { typeSerializer, typeModel, many: true });

                expect(state.widgetComponents.contact).toBe(availableWidgets.WidgetTextInput);
                expect(state.fieldProps.contact.manyComponent).toBe(availableFields.FormField);
            });

            scopedIt(`edits ${typeSerializer} with choices over a ${typeModel} with a dropdown`, async () => {
                const { availableWidgets } = await import("@vueda/utils/formLookups.js");
                const choices = [{ value: "a", label: "A" }];

                const single = await buildContactForm("update", { typeSerializer, typeModel, choices });
                expect(single.widgetComponents.contact).toBe(availableWidgets.WidgetSelectDropdown);

                const many = await buildContactForm("update", { typeSerializer, typeModel, choices, many: true });
                expect(many.widgetComponents.contact).toBe(availableWidgets.WidgetCombobox);
                expect(many.widgetProps.contact.multiple).toBe(true);
            });
        }
    });
    describe("sub-fields of a read-only inline", () => {
        // `lines.note` keeps the `readOnly: false` that its own serializer reports, whichever
        // setting makes the `lines` inline read-only.
        const noteDetail = { name: "note", typeSerializer: "CharField", typeModel: "CharField", many: false };
        const mountLines = async ({
            inlineReadOnly = false,
            expandReadOnly = inlineReadOnly,
            configFieldProps,
            formFieldProps,
        } = {}) => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const props = makeBaseProps({
                view: "update",
                fields: ["lines"],
                expand: ["lines"],
                fieldDetails: {
                    lines: {
                        name: "lines",
                        typeSerializer: "ListSerializer",
                        typeModel: "ForeignKey",
                        many: true,
                        readOnly: inlineReadOnly,
                    },
                },
                expandDetails: {
                    lines: { many: true, readOnly: expandReadOnly, f: { note: { ...noteDetail, readOnly: false } } },
                },
                ...(formFieldProps ? { fieldProps: formFieldProps } : {}),
            });
            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;
            if (configFieldProps) {
                modelConfig.config.fieldProps = configFieldProps;
            }
            await flushPromises();
            return state;
        };

        const expectReadOnlyNote = async (state) => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");
            expect(state.fieldProps.lines.readOnly).toBe(true);
            expect(state.fieldProps["lines.note"].readOnly).toBe(true);
            expect(state.widgetProps["lines.note"].readOnly).toBe(true);
            expect(state.widgetComponents["lines.note"]).toBe(availableWidgets.WidgetReadOnly);
        };

        scopedIt("makes a sub-field read-only when the server marks the expand read-only", async () => {
            await expectReadOnlyNote(await mountLines({ inlineReadOnly: true }));
        });

        scopedIt("makes a sub-field read-only when only the expand details mark the inline read-only", async () => {
            // The `lines` field itself stays writable; only its expand reports `read_only`.
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");
            const state = await mountLines({ expandReadOnly: true });
            expect(state.fieldProps["lines.note"].readOnly).toBe(true);
            expect(state.widgetProps["lines.note"].readOnly).toBe(true);
            expect(state.widgetComponents["lines.note"]).toBe(availableWidgets.WidgetReadOnly);
        });

        scopedIt("makes a sub-field read-only when the model config marks the inline read-only", async () => {
            await expectReadOnlyNote(await mountLines({ configFieldProps: { lines: { readOnly: true } } }));
        });

        scopedIt("makes a sub-field read-only when the form's fieldProps mark the inline read-only", async () => {
            await expectReadOnlyNote(await mountLines({ formFieldProps: { lines: { readOnly: true } } }));
        });

        scopedIt("keeps a sub-field editable when it sets readOnly: false inside a read-only inline", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");
            const state = await mountLines({
                inlineReadOnly: true,
                configFieldProps: { "lines.note": { readOnly: false } },
            });
            expect(state.fieldProps.lines.readOnly).toBe(true);
            expect(state.fieldProps["lines.note"].readOnly).toBe(false);
            expect(state.widgetComponents["lines.note"]).not.toBe(availableWidgets.WidgetReadOnly);
        });

        scopedIt("keeps a sub-field editable when its inline is writable", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");
            const state = await mountLines();
            expect(state.fieldProps.lines.readOnly).toBe(false);
            expect(state.fieldProps["lines.note"].readOnly).toBe(false);
            expect(state.widgetComponents["lines.note"]).not.toBe(availableWidgets.WidgetReadOnly);
        });
    });
    describe("read-only widget of a relation", () => {
        const slugDetail = (extra = {}) => ({
            name: "country",
            typeSerializer: "SlugRelatedField",
            typeModel: "ForeignKey",
            appLabel: "geo",
            model: "country",
            many: false,
            choices: true,
            readOnly: false,
            ...extra,
        });
        const primaryKeyDetail = (extra = {}) => ({
            name: "country",
            typeSerializer: "PrimaryKeyRelatedField",
            typeModel: "ForeignKey",
            appLabel: "geo",
            model: "country",
            many: false,
            choices: true,
            readOnly: false,
            ...extra,
        });

        /**
         * Build form state for a form with one `country` field.
         *
         * @param {string} view - The form's view.
         * @param {object} detail - The field's details.
         * @param {object} [widgetComponents] - The form's `widgetComponents` prop.
         * @param {object} [fieldProps] - The model config's `fieldProps`.
         * @returns {Promise<object>} The form state.
         */
        async function buildCountryForm(view, detail, widgetComponents = undefined, fieldProps = undefined) {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            modelConfig.config = { fieldDetails: { country: detail }, expandDetails: {}, fieldProps };
            const props = makeBaseProps({
                view,
                fields: ["country"],
                fieldDetails: undefined,
                expandDetails: undefined,
                widgetComponents,
            });
            const state = await withSetup(() => useFormModel(props));
            await flushPromises();
            return state;
        }

        scopedIt("renders a slug relation on a read view with WidgetModelReadOnly", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("read", slugDetail());

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
            expect(state.widgetProps.country).toMatchObject({
                fieldApp: "foo",
                fieldModel: "bar",
                fieldName: "country",
                readOnly: true,
            });
        });

        scopedIt("edits a slug relation with WidgetCombobox, which reads the field choices endpoint", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("update", slugDetail({ searchable: false }));

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetCombobox);
            expect(state.widgetProps.country).toMatchObject({
                fieldApp: "foo",
                fieldModel: "bar",
                fieldName: "country",
                searchable: false,
            });
        });

        scopedIt("renders a slug relation that model config makes read-only with WidgetModelReadOnly", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("update", slugDetail(), undefined, { country: { readOnly: true } });

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
        });

        scopedIt("renders a primary key relation on a read view with WidgetModelReadOnly", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("read", primaryKeyDetail());

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
            expect(state.widgetProps.country).toMatchObject({
                fieldApp: "foo",
                fieldModel: "bar",
                fieldName: "country",
                app: "geo",
                model: "country",
                readOnly: true,
            });
        });

        for (const opensRelatedRow of [true, false]) {
            scopedIt(`passes opensRelatedRow ${opensRelatedRow} from model info to the read-only widget`, async () => {
                const state = await buildCountryForm("read", primaryKeyDetail({ opensRelatedRow }));

                expect(state.widgetProps.country.opensRelatedRow).toBe(opensRelatedRow);
            });
        }

        scopedIt("does not link when the model info has no opensRelatedRow", async () => {
            const state = await buildCountryForm("read", primaryKeyDetail());

            expect(state.widgetProps.country.opensRelatedRow).toBe(false);
        });

        scopedIt(
            "passes opensRelatedRow only to the read-only widget and searchable only to the edit one",
            async () => {
                const detail = primaryKeyDetail({ opensRelatedRow: true, searchable: true });

                const readState = await buildCountryForm("read", detail);
                expect(readState.widgetProps.country).not.toHaveProperty("searchable");

                const updateState = await buildCountryForm("update", detail);
                expect(updateState.widgetProps.country).not.toHaveProperty("opensRelatedRow");
                expect(updateState.widgetProps.country.searchable).toBe(true);
            },
        );

        scopedIt("keeps the type's read-only widget when a widgetComponents override names WidgetModel", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("read", primaryKeyDetail(), { country: "WidgetModel" });

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
        });

        scopedIt("passes display choices instead of the choices endpoint when the field sends them", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");
            const displayChoices = [{ label: "Canada", value: "CA" }];

            const state = await buildCountryForm("read", slugDetail({ displayChoices }));

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
            expect(state.widgetProps.country.options).toEqual(displayChoices);
            expect(state.widgetProps.country.fieldApp).toBeUndefined();
        });

        const manyToManyDetail = (extra = {}) => ({
            name: "country",
            typeSerializer: "ManyRelatedField",
            typeModel: "ManyToManyField",
            appLabel: "geo",
            model: "country",
            many: true,
            choices: true,
            readOnly: false,
            ...extra,
        });

        scopedIt("renders a many-to-many relation on a read view with WidgetModelReadOnly", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("read", manyToManyDetail({ opensRelatedRow: true }));

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
            expect(state.widgetProps.country).toMatchObject({
                fieldApp: "foo",
                fieldModel: "bar",
                fieldName: "country",
                app: "geo",
                model: "country",
                opensRelatedRow: true,
                readOnly: true,
            });
            expect(state.widgetProps.country).not.toHaveProperty("multiple");
        });

        scopedIt("renders a many-to-many relation that the update form shows read-only the same way", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("update", manyToManyDetail(), undefined, {
                country: { readOnly: true },
            });

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
            expect(state.widgetProps.country).toMatchObject({ fieldName: "country", readOnly: true });
        });

        // Model info reports a to-many slug relation as ManyRelatedField, as it does a to-many primary key relation.
        // The field choices endpoint keys each option by the field's own key, so the options hold slugs.
        scopedIt("edits a to-many relation with a multiple WidgetCombobox in field choices mode", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const state = await buildCountryForm("update", manyToManyDetail({ searchable: true }));

            expect(state.widgetComponents.country).toBe(availableWidgets.WidgetCombobox);
            expect(state.widgetProps.country).toMatchObject({
                multiple: true,
                fieldApp: "foo",
                fieldModel: "bar",
                fieldName: "country",
                searchable: true,
            });
        });

        describe("relation that the server marks read-only", () => {
            // The server sends no choices for a relation that it marks read-only, but it names the related model. It
            // reports `labelsFromChoices` when the field choices endpoint labels the values of such a field.
            scopedIt(
                "passes the field choices endpoint for a slug relation that the server marks read-only",
                async () => {
                    const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                    const state = await buildCountryForm(
                        "update",
                        slugDetail({ readOnly: true, choices: false, labelsFromChoices: true, opensRelatedRow: false }),
                    );

                    expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
                    expect(state.widgetProps.country).toMatchObject({
                        fieldApp: "foo",
                        fieldModel: "bar",
                        fieldName: "country",
                        app: "geo",
                        model: "country",
                        opensRelatedRow: false,
                        readOnly: true,
                    });
                },
            );

            scopedIt(
                "passes the field choices endpoint for a foreign key that the server marks read-only",
                async () => {
                    const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                    const state = await buildCountryForm(
                        "read",
                        primaryKeyDetail({
                            readOnly: true,
                            choices: false,
                            labelsFromChoices: true,
                            opensRelatedRow: true,
                        }),
                    );

                    expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
                    expect(state.widgetProps.country).toMatchObject({
                        fieldApp: "foo",
                        fieldModel: "bar",
                        fieldName: "country",
                        app: "geo",
                        model: "country",
                        opensRelatedRow: true,
                        readOnly: true,
                    });
                },
            );

            scopedIt(
                "passes the field choices endpoint for a many-to-many field that the server marks read-only",
                async () => {
                    const { availableWidgets } = await import("@vueda/utils/formLookups.js");

                    const state = await buildCountryForm(
                        "update",
                        manyToManyDetail({
                            readOnly: true,
                            choices: false,
                            labelsFromChoices: true,
                            opensRelatedRow: false,
                        }),
                    );

                    expect(state.widgetComponents.country).toBe(availableWidgets.WidgetModelReadOnly);
                    expect(state.widgetProps.country).toMatchObject({
                        fieldApp: "foo",
                        fieldModel: "bar",
                        fieldName: "country",
                        app: "geo",
                        model: "country",
                        opensRelatedRow: false,
                        readOnly: true,
                    });
                },
            );

            scopedIt(
                "passes no field choices endpoint to a read-only relation whose labels it cannot fetch",
                async () => {
                    // A StringRelatedField names its related model, but its values are not keys of the related rows.
                    const state = await buildCountryForm(
                        "read",
                        primaryKeyDetail({
                            typeSerializer: "StringRelatedField",
                            readOnly: true,
                            choices: false,
                            labelsFromChoices: false,
                        }),
                    );

                    expect(state.widgetProps.country.fieldApp).toBeUndefined();
                    expect(state.widgetProps.country.app).toBeUndefined();
                    expect(state.widgetProps.country.model).toBeUndefined();
                },
            );

            scopedIt("passes no field choices endpoint to a read-only field that names no related model", async () => {
                const state = await buildCountryForm(
                    "read",
                    primaryKeyDetail({ appLabel: undefined, model: undefined, readOnly: true, choices: false }),
                );

                expect(state.widgetProps.country.fieldApp).toBeUndefined();
                expect(state.widgetProps.country.app).toBeUndefined();
                expect(state.widgetProps.country.model).toBeUndefined();
            });

            scopedIt(
                "passes the expanded model's choices endpoint for a relation inside an expanded serializer",
                async () => {
                    const { useFormModel } = await import("@vueda/use/useFormModel.js");
                    modelConfig.config = {
                        fieldDetails: {
                            order: {
                                name: "order",
                                typeSerializer: "PrimaryKeyRelatedField",
                                many: false,
                                readOnly: false,
                            },
                        },
                        expandDetails: {
                            order: {
                                appLabel: "shop",
                                model: "order",
                                f: {
                                    country: primaryKeyDetail({
                                        readOnly: true,
                                        choices: false,
                                        labelsFromChoices: true,
                                    }),
                                },
                            },
                        },
                    };
                    const props = makeBaseProps({
                        view: "read",
                        fields: ["order.country"],
                        expand: ["order"],
                        fieldDetails: undefined,
                        expandDetails: undefined,
                    });

                    const state = await withSetup(() => useFormModel(props));
                    await flushPromises();

                    expect(state.widgetProps["order.country"]).toMatchObject({
                        fieldApp: "shop",
                        fieldModel: "order",
                        fieldName: "country",
                        app: "geo",
                        model: "country",
                        readOnly: true,
                    });
                },
            );
        });
    });
    describe("field detail fallback behavior", () => {
        scopedIt("prefers explicit prop readOnly over config defaults", async () => {
            // mock model-config to declare name readOnly=true

            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["code"],
                fieldDetails: {
                    code: {
                        name: "code",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        readOnly: false,
                    },
                },
                fieldProps: {
                    code: { readOnly: false }, // override
                },
            });
            modelConfig.config.fieldProps = { code: { readOnly: true } };

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.widgetProps.code.readOnly).toBe(false);
        });
        scopedIt("merges themeOverride from form + fieldProps", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["name"],
                fieldDetails: {
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        readOnly: false,
                    },
                },
                themeOverride: {
                    slots: {
                        control: {
                            base: {
                                class: "form-ctrl",
                            },
                        },
                    },
                },
                fieldProps: {
                    name: {
                        themeOverride: {
                            slots: {
                                control: {
                                    base: {
                                        style: "color:red;",
                                    },
                                },
                            },
                        },
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            const theme = state.fieldProps.name.themeOverride;
            expect(theme.slots.control.base.class).toBe("form-ctrl");
            expect(theme.slots.control.base.style).toBe("color:red;");
        });
        scopedIt("applies ModelField specific fieldProps", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["rating"],
                fieldDetails: {
                    rating: {
                        name: "rating",
                        typeSerializer: "ModelField",
                        typeModel: "GeneratedField",
                        typeDb: "FloatField",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldProps.rating.validation).toBe("numeric");
        });
        scopedIt("defaults readOnly to false when field detail omits property", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["name"],
                fieldDetails: {
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        // no readOnly property
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldProps.name.readOnly).toBe(false);
            expect(state.widgetProps.name.readOnly).toBe(false);
        });
        scopedIt("sets orientation=read on fieldProps when view=read", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                view: "read",
                fields: ["name"],
                fieldDetails: {
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldProps.name.orientation).toBe("read");
        });
        scopedIt("does not set orientation on fieldProps for non-read views", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["name"],
                fieldDetails: {
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldProps.name.orientation).toBeUndefined();
        });
    });
    describe("expand field resolution", () => {
        scopedIt("throws on unknown expand name", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const vue = await import("vue");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["department.title"],
                expand: [],
                fieldDetails: {
                    department: {
                        name: "department",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {},
            });
            let errorThrown = null;
            try {
                await withSetup(() => useFormModel(props));
                modelConfig.config.fieldDetails = props.fieldDetails;
                await vue.nextTick();
            } catch (err) {
                errorThrown = err;
            }
            expect(errorThrown.message).toBe("Unknown expand department specified for foo.bar");
        });
        scopedIt("throws on unknown field inside a known expand", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["department.bogus"], // <-- bogus sub-field, **no trailing _**
                expand: ["department"],
                fieldDetails: {
                    department: {
                        name: "department",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    department: { f: {} }, // no bogus entry here
                },
            });
            let errorThrown = null;
            try {
                await withSetup(() => useFormModel(props));
                modelConfig.config.fieldDetails = props.fieldDetails;
                modelConfig.config.expandDetails = props.expandDetails;
                await vue.nextTick();
            } catch (err) {
                errorThrown = err;
            }

            expect(errorThrown.message).toBe("Unknown field bogus specified for expand department on foo.bar");
        });
        scopedIt("ignores expand base names not present in fields", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["name"],
                expand: ["department"],
                fieldDetails: {
                    name: {
                        name: "name",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    department: {
                        f: {
                            title: {
                                name: "title",
                                typeSerializer: "CharField",
                                typeModel: "CharField",
                                many: false,
                                readOnly: false,
                            },
                        },
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;

            await flushPromises();

            expect([...state.baseFieldNames]).toEqual(["name"]);
            expect([...state.expansionFieldNames]).toEqual([]);
        });
        scopedIt("handles expand with no field definitions", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["department"],
                expand: ["department"],
                fieldDetails: {
                    department: {
                        name: "department",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    department: {}, // no 'f' property
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;

            await flushPromises();

            expect([...state.baseFieldNames]).toEqual(["department"]);
            expect([...state.expansionFieldNames]).toEqual([]);
            expect([...state.expandedFieldNames]).toEqual(["department"]);
            expect(state.fieldComponents.department).toBeTruthy();
            expect(state.widgetComponents.department).toBe(null);
        });
    });
    describe("widget and component resolution", () => {
        scopedIt("maps ChoiceField -> choice widget and props.options", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["status"],
                fieldDetails: {
                    status: {
                        name: "status",
                        typeSerializer: "ChoiceField",
                        typeModel: "CharField",
                        many: false,
                        choices: [{ value: "A", display_name: "Active" }],
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.widgetComponents.status).toBeTruthy();
            // default widgetProps should include the collapsed choices array
            expect(state.widgetProps.status.options).toEqual(props.fieldDetails.status.choices);
        });
        scopedIt("uses displayChoices as read-only widget options", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["submitted"],
                fieldDetails: {
                    submitted: {
                        name: "submitted",
                        typeSerializer: "BooleanField",
                        typeModel: "BooleanField",
                        many: false,
                        choices: false,
                        displayChoices: [
                            { value: true, label: "Submitted" },
                            { value: false, label: "-" },
                        ],
                        readOnly: true,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.widgetProps.submitted.options).toEqual(props.fieldDetails.submitted.displayChoices);
        });
        describe("boolean toggle value words", () => {
            const submittedDetail = (overrides = {}) => ({
                name: "submitted",
                typeSerializer: "BooleanField",
                typeModel: "BooleanField",
                many: false,
                choices: false,
                readOnly: false,
                ...overrides,
            });
            const displayChoices = [
                { value: true, label: "Submitted" },
                { value: false, label: "-" },
            ];
            const buildSubmitted = async (detail) => {
                const { useFormModel } = await import("@vueda/use/useFormModel.js");
                const props = makeBaseProps({ fields: ["submitted"], fieldDetails: { submitted: detail } });
                const state = await withSetup(() => useFormModel(props));
                modelConfig.config.fieldDetails = props.fieldDetails;
                await flushPromises();
                return state;
            };

            scopedIt("gives the editable toggle the same displayChoices options as the read-only widget", async () => {
                const { availableWidgets } = await import("@vueda/utils/formLookups.js");
                const editable = await buildSubmitted(submittedDetail({ displayChoices }));
                const readOnly = await buildSubmitted(submittedDetail({ displayChoices, readOnly: true }));

                expect(editable.widgetComponents.submitted).toBe(availableWidgets.WidgetToggle);
                expect(editable.widgetProps.submitted.options).toEqual(displayChoices);
                expect(readOnly.widgetProps.submitted.options).toEqual(displayChoices);
            });

            scopedIt("leaves options false for an editable toggle without displayChoices", async () => {
                const state = await buildSubmitted(submittedDetail());
                expect(state.widgetProps.submitted.options).toBe(false);
            });

            scopedIt("does not pass displayChoices to an editable widget of another type", async () => {
                const state = await buildSubmitted(
                    submittedDetail({ typeSerializer: "CharField", typeModel: "CharField", displayChoices }),
                );
                expect(state.widgetProps.submitted.options).toBe(false);
            });

            scopedIt("passes the words and the off switch that a project mapping sets", async () => {
                const { defaultFieldMappings, mergeDefaultFieldMappings } =
                    await import("@vueda/utils/fieldMappings.js");
                mergeDefaultFieldMappings({
                    BooleanField: { BooleanField: { widgetProps: { trueLabel: "On", falseLabel: "Off" } } },
                });
                try {
                    const words = await buildSubmitted(submittedDetail());
                    expect(words.widgetProps.submitted).toMatchObject({ trueLabel: "On", falseLabel: "Off" });

                    mergeDefaultFieldMappings({
                        BooleanField: { BooleanField: { widgetProps: { showValueLabel: false } } },
                    });
                    const off = await buildSubmitted(submittedDetail());
                    expect(off.widgetProps.submitted).toMatchObject({ showValueLabel: false });
                } finally {
                    delete defaultFieldMappings.BooleanField.BooleanField.widgetProps;
                }
            });
        });
        scopedIt("maps ChoiceField BooleanField choices to radio widget", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["approved"],
                fieldDetails: {
                    approved: {
                        name: "approved",
                        typeSerializer: "ChoiceField",
                        typeModel: "BooleanField",
                        many: false,
                        choices: [
                            { value: true, label: "Yes" },
                            { value: false, label: "No" },
                        ],
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.widgetComponents.approved).toStrictEqual(availableWidgets.WidgetRadioGroup);
        });
        scopedIt("maps GeneratedField using typeDb mapping", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["amount"],
                fieldDetails: {
                    amount: {
                        name: "amount",
                        typeSerializer: "ModelField",
                        typeModel: "GeneratedField",
                        typeDb: "FloatField",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.amount).toStrictEqual(availableFields.FormField);
        });
        scopedIt("uses default mapping when typeModel is missing", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableFields } = await import("@vueda/utils/formLookups.js");
            const { defaultFieldMappings } = await import("@vueda/utils/fieldMappings.js");

            const props = makeBaseProps({
                fields: ["title"],
                fieldDetails: {
                    title: {
                        name: "title",
                        typeSerializer: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.title).toStrictEqual(availableFields.FormField);
            expect(state.widgetComponents.title).toStrictEqual(defaultFieldMappings.CharField.CharField.widget);
        });
        scopedIt("resolves FormField for unknown typeModel but throws for widget", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["title"],
                fieldDetails: {
                    title: {
                        name: "title",
                        typeSerializer: "CharField",
                        typeModel: "UnknownFieldType",
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.title).toStrictEqual(availableFields.FormField);
            expect(() => state.widgetComponents.title).toThrow(
                'No widget component found for field "title" in app "foo" model "bar"',
            );
        });
        scopedIt("uses choice field component when choices provided", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["kind"],
                fieldDetails: {
                    kind: {
                        name: "kind",
                        typeSerializer: "ChoiceField",
                        typeModel: "CharField",
                        choices: [{ value: "A", display_name: "Alpha" }],
                        many: false,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.kind).toStrictEqual(availableFields.FormField);
        });
        scopedIt("uses many field / widget mappings when many=true", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["tags"],
                fieldDetails: {
                    tags: {
                        name: "tags",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: true,
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.tags).toBeTruthy();
            expect(state.widgetComponents.tags).toBeTruthy();
            // manyFieldMappings should set default fieldProps
            expect(state.fieldProps.tags.manyComponent).toBeTruthy();
        });
        scopedIt("accepts factory functions for custom field + widget components", async () => {
            // simple placeholder components
            const FieldCustom = { name: "FieldCustom" };
            const WidgetCustom = { name: "WidgetCustom" };

            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["summary"],
                fieldDetails: {
                    summary: {
                        name: "summary",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        readOnly: false,
                    },
                },
                fieldComponents: {
                    summary: () => FieldCustom,
                },
                widgetComponents: {
                    summary: () => WidgetCustom,
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.summary).toStrictEqual(FieldCustom);
            expect(state.widgetComponents.summary).toStrictEqual(WidgetCustom);
        });
        scopedIt("uses WidgetReadOnly when field.readOnly is true", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["title"],
                fieldDetails: {
                    title: {
                        name: "title",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: true,
                    },
                },
                fieldProps: {
                    title: { readOnly: false },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.widgetComponents.title).toStrictEqual(availableWidgets.WidgetReadOnly);
        });
        scopedIt("uses manyWidget for choice fields when many=true", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["status"],
                fieldDetails: {
                    status: {
                        name: "status",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: true,
                        choices: [{ value: "A", display_name: "Active" }],
                        readOnly: false,
                    },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            await flushPromises();

            expect(state.widgetComponents.status).toStrictEqual(availableWidgets.WidgetCombobox);
        });
        scopedIt("infers FieldSetStackedInline for expanded many fields", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["tags"],
                expand: ["tags"],
                fieldDetails: {
                    tags: {
                        name: "tags",
                        typeSerializer: "TagField",
                        typeModel: "TagField",
                        many: true,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    tags: { f: {} },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;

            await flushPromises();

            expect(state.fieldComponents.tags).toStrictEqual(availableFields.FieldSetStackedInline);
        });
        scopedIt("resolves field component names passed as strings", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");
            const { availableFields } = await import("@vueda/utils/formLookups.js");

            const props = makeBaseProps({
                fields: ["title"],
                fieldDetails: {
                    title: {
                        name: "title",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                fieldComponents: {
                    title: "FieldSetTabularInline",
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.fieldComponents.title).toStrictEqual(availableFields.FieldSetTabularInline);
        });
        scopedIt("resolves widget names from props", async () => {
            const { availableWidgets } = await import("@vueda/utils/formLookups.js");
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["notes"],
                fieldDetails: {
                    notes: {
                        name: "notes",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                widgetComponents: {
                    notes: "WidgetTextTextarea",
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            expect(state.widgetComponents.notes).toStrictEqual(availableWidgets.WidgetTextTextarea);
        });
        scopedIt("throws for a widget name that is not registered", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["notes"],
                fieldDetails: {
                    notes: {
                        name: "notes",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                widgetComponents: {
                    notes: "WidgetTextarea",
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;

            await flushPromises();

            // A misspelled name used to resolve to undefined and render nothing at all.
            expect(() => state.widgetComponents.notes).toThrow(
                'No widget component named "WidgetTextarea" for field "notes"',
            );
        });
        scopedIt("returns null widget for base expanded fields", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = makeBaseProps({
                fields: ["dep"],
                expand: ["dep"],
                fieldDetails: {
                    dep: {
                        name: "dep",
                        typeSerializer: "CharField",
                        typeModel: "CharField",
                        many: false,
                        readOnly: false,
                    },
                },
                expandDetails: {
                    dep: { f: {} },
                },
            });

            const state = await withSetup(() => useFormModel(props));
            modelConfig.config.fieldDetails = props.fieldDetails;
            modelConfig.config.expandDetails = props.expandDetails;

            await flushPromises();

            expect(state.widgetComponents.dep).toBe(null);
        });
    });
    describe("error handling for misconfigured fields", () => {
        scopedIt("throws on unknown field", async () => {
            const { useFormModel } = await import("@vueda/use/useFormModel.js");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                fields: ["bogus"],
                expand: [],
                fieldDetails: {},
                expandDetails: {},
            });
            await withSetup(() => useFormModel(props));
            let errorThrown = null;
            try {
                await withSetup(() => useFormModel(props));
                modelConfig.config.fieldDetails = { test: {} };
                await vue.nextTick();
            } catch (err) {
                errorThrown = err;
            }

            expect(errorThrown.message).toBe("Unknown field bogus specified for foo.bar");
        });
    });
    describe("setWidgetComponentProps", () => {
        scopedIt("buildForm setWidgetComponentProps handles choice props for base field", async () => {
            const { buildForm } = await import("@vueda/utils/buildForm.js");
            const vue = await import("vue");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                widgetProps: {},
                fieldProps: {},
            });
            const state = vue.reactive({ computedFields: [] });

            const getWidgetProps = vi.fn(() => false);

            const { setWidgetComponentProps } = buildForm(
                props,
                state,
                () => {},
                () => {},
                () => {},
                getWidgetProps,
            );

            const detail = {
                choices: true,
                appLabel: "baz",
                model: "Thing",
                readOnly: false,
            };

            const widget = setWidgetComponentProps("status", detail);

            expect(widget.value).toEqual({
                fieldApp: "foo",
                fieldModel: "bar",
                app: "baz",
                model: "Thing",
                fieldName: "status",
                themeOverride: undefined,
                readOnly: false,
            });
            expect(getWidgetProps).toHaveBeenCalledWith(detail);
            expect(widget.value).not.toHaveProperty("options");
        });
        scopedIt("buildForm setWidgetComponentProps handles choice props for expanded field", async () => {
            const { buildForm } = await import("@vueda/utils/buildForm.js");
            const vue = await import("vue");

            const props = vue.reactive({
                app: "foo",
                model: "bar",
                view: "create",
                widgetProps: {},
                fieldProps: {},
            });
            const state = vue.reactive({ computedFields: [] });

            const getWidgetProps = vi.fn(() => false);

            const { setWidgetComponentProps } = buildForm(
                props,
                state,
                () => {},
                () => {},
                () => {},
                getWidgetProps,
            );

            const detail = {
                choices: true,
                appLabel: "baz",
                model: "Thing",
                readOnly: false,
            };

            const expandField = {
                expandDetail: { appLabel: "app", model: "Model" },
                expandFieldName: "title",
            };

            const widget = setWidgetComponentProps("department.title", detail, true, expandField);

            expect(widget.value).toEqual({
                fieldApp: "app",
                fieldModel: "Model",
                app: "baz",
                model: "Thing",
                fieldName: "title",
                themeOverride: undefined,
                readOnly: false,
            });
            expect(getWidgetProps).toHaveBeenCalledWith(detail);
            expect(widget.value).not.toHaveProperty("options");
        });
    });
});
