import { scopedIt } from "@tests/unit/utils.js";
import flushPromises from "flush-promises";
import { reactive } from "vue";

const listState = reactive({
    loading: false,
    objectsInOrder: [],
    totalRecords: 0,
});

vi.mock("lodash-es/debounce.js", () => ({
    default: (fn) => {
        const d = (...args) => fn(...args);
        d.cancel = vi.fn();
        return d;
    },
}));

describe("lib/use/useComboboxSearch.js", () => {
    let useComboboxSearch;
    let props, widgetContext, modelConfig, lookup, lookups, clearList;

    beforeEach(async () => {
        vi.clearAllMocks();
        vi.resetModules();

        clearList = vi.fn();

        modelConfig = reactive({
            info: { pk: "id" },
            config: { fetchFields: [], expand: [] },
            loading: false,
        });

        lookup = reactive({
            object: { id: 1, formatted_name: "Object One" },
            loading: false,
        });

        lookups = reactive({
            objects: {},
            loading: false,
        });

        vi.doMock("@vueda/use/useModelConfig.js", () => ({
            useModelConfig: vi.fn(() => modelConfig),
        }));
        vi.doMock("@vueda/use/useResolvedLookupObject.js", () => ({
            useResolvedLookupObject: vi.fn(() => lookup),
        }));
        vi.doMock("@vueda/use/useResolvedLookupObjects.js", () => ({
            useResolvedLookupObjects: vi.fn(() => lookups),
        }));
        vi.doMock("@arrai-innovations/reactive-helpers", async () => {
            const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
            return {
                ...actual,
                useList: vi.fn(() => ({ state: listState, clearList })),
            };
        });

        const mod = await import("@vueda/use/useComboboxSearch.js");
        useComboboxSearch = mod.useComboboxSearch;

        Object.assign(listState, {
            loading: false,
            objectsInOrder: [],
            totalRecords: 0,
        });

        props = reactive({
            app: "myapp",
            model: "thing",
            modelFields: [],
            modelExpandFields: [],
            modelOrdering: [],
            optionLabel: "formatted_name",
            selectedOptionLabel: "formatted_name",
            placeholder: undefined,
            grouped: false,
            groupBy: undefined,
            extraParams: {},
            getExtraParams: undefined,
        });

        widgetContext = {
            state: reactive({
                combinedValue: null,
                dependencyValues: {},
            }),
        };
    });

    describe("Initial state", () => {
        scopedIt("returns empty options before the combobox has been opened", async () => {
            const search = useComboboxSearch(props, widgetContext);
            await flushPromises();
            expect(search.options).toEqual([]);
        });

        scopedIt("returns placeholder using model name by default", async () => {
            const search = useComboboxSearch(props, widgetContext);
            expect(search.placeholder).toBe("Select a thing");
        });

        scopedIt("uses provided placeholder over generated one", async () => {
            props.placeholder = "Pick a thing";
            const search = useComboboxSearch(props, widgetContext);
            expect(search.placeholder).toBe("Pick a thing");
        });

        scopedIt("uses formatted_name as optionLabel when no optionLabel is given", async () => {
            props.optionLabel = undefined;
            const search = useComboboxSearch(props, widgetContext);
            expect(search.optionLabel).toBe("formatted_name");
        });

        scopedIt("uses the given optionLabel", async () => {
            props.optionLabel = "name";
            const search = useComboboxSearch(props, widgetContext);
            expect(search.optionLabel).toBe("name");
        });

        scopedIt("returns pkKey from model config as optionValue", async () => {
            const search = useComboboxSearch(props, widgetContext);
            expect(search.optionValue).toBe("id");
        });

        scopedIt("uses 'id' as fallback optionValue when model config has no pk", async () => {
            modelConfig.info = null;
            const search = useComboboxSearch(props, widgetContext);
            expect(search.optionValue).toBe("id");
        });
    });

    describe("onOpen / onClose", () => {
        scopedIt("onOpen triggers intent to search when no value is selected", async () => {
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            await flushPromises();
            expect(search.options.length).toBeGreaterThanOrEqual(0); // intendToSearch is now true
            expect(clearList).toHaveBeenCalled();
        });

        scopedIt("onClose clears the search query", async () => {
            const search = useComboboxSearch(props, widgetContext);
            search.query = "hello";
            search.onClose();
            expect(search.query).toBe("");
        });

        scopedIt("calling onOpen twice does not cause a second clearList call", async () => {
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            await flushPromises(); // let the first open's watcher settle
            const countAfterFirst = clearList.mock.calls.length;
            search.onOpen(); // hasBeenFocused already true; nothing changes
            await flushPromises();
            expect(clearList.mock.calls.length).toBe(countAfterFirst);
        });

        scopedIt("does not trigger a list request when closing with a selected value", async () => {
            widgetContext.state.combinedValue = 1;
            const search = useComboboxSearch(props, widgetContext);

            search.query = search.singleSelectedLabel;
            await flushPromises();

            search.onOpen();
            await flushPromises();
            clearList.mockClear();

            search.onClose();
            await flushPromises();

            expect(search.query).toBe("");
            expect(clearList).not.toHaveBeenCalled();
        });
    });

    describe("Search term and emptyMessage", () => {
        scopedIt("returns 'Type to search for results.' when query is empty and open", async () => {
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            await flushPromises();
            expect(search.emptyMessage).toBe("Type to search for results.");
        });

        scopedIt("returns 'Loading...' when list is loading", async () => {
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            listState.loading = true;
            await flushPromises();
            expect(search.emptyMessage).toBe("Loading...");
        });

        scopedIt("returns 'No matching results.' when query is set and list is not loading", async () => {
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            search.query = "xyz";
            await flushPromises();
            expect(search.emptyMessage).toBe("No matching results.");
        });
    });

    describe("Options population", () => {
        scopedIt("exposes search results after onOpen with a search query", async () => {
            listState.objectsInOrder = [
                { id: 10, formatted_name: "Alpha" },
                { id: 11, formatted_name: "Beta" },
            ];
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            search.query = "al";
            await flushPromises();
            expect(search.options).toHaveLength(2);
        });

        scopedIt("exposes resolved selected object as the only option when not searching", async () => {
            widgetContext.state.combinedValue = 1;
            const search = useComboboxSearch(props, widgetContext);
            await flushPromises();
            // Not opened yet; value is present so selectedLookup drives the options
            // intendToSearch is false (hasBeenFocused=false), but selectedLookup is ready
            expect(search.options).toHaveLength(1);
            expect(search.options[0]).toMatchObject({ id: 1, formatted_name: "Object One" });
        });

        scopedIt("returns empty options when selected lookup is loading", async () => {
            widgetContext.state.combinedValue = 1;
            lookup.loading = true;
            const search = useComboboxSearch(props, widgetContext);
            await flushPromises();
            expect(search.options).toEqual([]);
        });
    });

    describe("Research after a value is selected", () => {
        scopedIt("does not re-search while the query still matches the resolved selected label", async () => {
            listState.objectsInOrder = [
                { id: 1, formatted_name: "Alpha" },
                { id: 11, formatted_name: "Beta" },
            ];
            widgetContext.state.combinedValue = 1;
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            await flushPromises();
            clearList.mockClear();

            // Simulates Reka UI resetting the search box's text to the selected
            // value's label after a selection (or on reopening).
            search.query = search.singleSelectedLabel;
            await flushPromises();

            expect(search.options).toHaveLength(1);
            expect(search.options[0]).toMatchObject({ id: 1, formatted_name: "Object One" });
            expect(clearList).not.toHaveBeenCalled();
        });

        scopedIt(
            "re-fills options with the full list when the search box is cleared after selecting a value",
            async () => {
                listState.objectsInOrder = [
                    { id: 1, formatted_name: "Alpha" },
                    { id: 11, formatted_name: "Beta" },
                ];
                widgetContext.state.combinedValue = 1;
                const search = useComboboxSearch(props, widgetContext);
                search.onOpen();
                search.query = search.singleSelectedLabel;
                await flushPromises();

                // Sanity check: still pinned to the single resolved value before clearing.
                expect(search.options).toHaveLength(1);

                search.query = "";
                await flushPromises();

                expect(search.options).toHaveLength(2);
                expect(search.options.map((o) => o.formatted_name)).toEqual(["Alpha", "Beta"]);
                expect(clearList).toHaveBeenCalled();
            },
        );

        scopedIt("keeps searching when the query no longer matches the selected label", async () => {
            listState.objectsInOrder = [{ id: 20, formatted_name: "Cherry" }];
            widgetContext.state.combinedValue = 1;
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            search.query = search.singleSelectedLabel;
            await flushPromises();
            expect(search.options).toHaveLength(1);
            expect(search.options[0]).toMatchObject({ id: 1 });

            search.query = "cher";
            await flushPromises();

            expect(search.options).toHaveLength(1);
            expect(search.options[0]).toMatchObject({ id: 20, formatted_name: "Cherry" });
        });
    });

    describe("singleSelectedLabel", () => {
        scopedIt("returns non-breaking space while lookup is loading", async () => {
            widgetContext.state.combinedValue = 1;
            lookup.loading = true;
            const search = useComboboxSearch(props, widgetContext);
            expect(search.singleSelectedLabel).toBe("\u00A0");
        });

        scopedIt("returns resolved label when lookup has loaded", async () => {
            widgetContext.state.combinedValue = 1;
            lookup.loading = false;
            const search = useComboboxSearch(props, widgetContext);
            expect(search.singleSelectedLabel).toBe("Object One");
        });

        scopedIt("falls back to combinedValue when selectedOptionLabel field is absent", async () => {
            widgetContext.state.combinedValue = 99;
            lookup.object = {};
            lookup.loading = false;
            const search = useComboboxSearch(props, widgetContext);
            expect(search.singleSelectedLabel).toBe(99);
        });
    });

    describe("selectedLookupValue", () => {
        scopedIt("is the stored primary key when the lookup field is the primary key field", async () => {
            widgetContext.state.combinedValue = 1;
            lookup.object = {};
            lookup.loading = true;
            const search = useComboboxSearch(props, widgetContext);
            expect(search.selectedLookupValue).toBe(1);
        });

        scopedIt("is the loaded object's lookup value when the model has a custom lookup field", async () => {
            modelConfig.info = { pk: "id", lookupField: "sage_id" };
            widgetContext.state.combinedValue = 1;
            lookup.object = { id: 1, sage_id: "SAGE-1", formatted_name: "Object One" };
            const search = useComboboxSearch(props, widgetContext);
            expect(search.selectedLookupValue).toBe("SAGE-1");
        });

        scopedIt("is undefined while the object loads on a model with a custom lookup field", async () => {
            modelConfig.info = { pk: "id", lookupField: "sage_id" };
            widgetContext.state.combinedValue = 1;
            lookup.object = {};
            lookup.loading = true;
            const search = useComboboxSearch(props, widgetContext);
            expect(search.selectedLookupValue).toBeUndefined();
        });

        scopedIt("ignores a loaded object whose primary key is not the selected value", async () => {
            modelConfig.info = { pk: "id", lookupField: "sage_id" };
            widgetContext.state.combinedValue = 2;
            lookup.object = { id: 1, sage_id: "SAGE-1" };
            const search = useComboboxSearch(props, widgetContext);
            expect(search.selectedLookupValue).toBeUndefined();
        });

        scopedIt(
            "uses the selected value over an earlier object when the lookup field is the primary key",
            async () => {
                widgetContext.state.combinedValue = 2;
                lookup.object = { id: 1 };
                const search = useComboboxSearch(props, widgetContext);
                expect(search.selectedLookupValue).toBe(2);
            },
        );

        scopedIt(
            "is the stored primary keys of an array value when the lookup field is the primary key field",
            async () => {
                widgetContext.state.combinedValue = [1, 2];
                const search = useComboboxSearch(props, widgetContext);
                expect(search.selectedLookupValue).toEqual([1, 2]);
            },
        );

        scopedIt("is undefined for an array value on a model with a custom lookup field", async () => {
            modelConfig.info = { pk: "id", lookupField: "sage_id" };
            widgetContext.state.combinedValue = [1, 2];
            const search = useComboboxSearch(props, widgetContext);
            expect(search.selectedLookupValue).toBeUndefined();
        });

        scopedIt("requests the lookup field with the selected object", async () => {
            const { useResolvedLookupObject } = await import("@vueda/use/useResolvedLookupObject.js");
            modelConfig.info = { pk: "id", lookupField: "sage_id" };
            useComboboxSearch(props, widgetContext);
            const fields = useResolvedLookupObject.mock.calls.at(-1)[3];
            expect(fields.value).toEqual(expect.arrayContaining(["id", "sage_id"]));
        });
    });

    describe("Grouping", () => {
        scopedIt("isGrouped is false when grouped prop is false", async () => {
            const search = useComboboxSearch(props, widgetContext);
            expect(search.isGrouped).toBe(false);
        });

        scopedIt("isGrouped is true when grouped and groupBy are set", async () => {
            props.grouped = true;
            props.groupBy = "category";
            const search = useComboboxSearch(props, widgetContext);
            expect(search.isGrouped).toBe(true);
            expect(search.groupByField).toBe("category");
        });

        scopedIt("options are grouped into buckets when grouped=true", async () => {
            props.grouped = true;
            props.groupBy = "category";
            listState.objectsInOrder = [
                { id: 1, formatted_name: "A1", category: "Alpha" },
                { id: 2, formatted_name: "A2", category: "Alpha" },
                { id: 3, formatted_name: "B1", category: "Beta" },
            ];
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            search.query = "a";
            await flushPromises();
            expect(search.options).toHaveLength(2);
            expect(search.options[0].category).toBe("Alpha");
            expect(search.options[0].items).toHaveLength(2);
            expect(search.options[1].category).toBe("Beta");
            expect(search.options[1].items).toHaveLength(1);
        });
    });

    describe("hasValue handles arrays (multiple mode)", () => {
        scopedIt("treats an empty array as no value, enabling search on open", async () => {
            widgetContext.state.combinedValue = [];
            const search = useComboboxSearch(props, widgetContext);
            search.onOpen();
            await flushPromises();
            // intendToSearch should be true (empty array = no value + focused)
            expect(clearList).toHaveBeenCalled();
        });

        scopedIt("treats a non-empty array as having a value", async () => {
            widgetContext.state.combinedValue = [1, 2];
            lookups.objects = { 1: { id: 1 }, 2: { id: 2 } };
            // With a value and no search term, options come from the resolved selected objects
            const search = useComboboxSearch(props, widgetContext);
            await flushPromises();
            expect(search.options).toHaveLength(2);
        });

        scopedIt("resolves each selected pk on its own instead of the whole array as one pk", async () => {
            widgetContext.state.combinedValue = [13, 1];
            useComboboxSearch(props, widgetContext);
            await flushPromises();

            const { useResolvedLookupObject } = await import("@vueda/use/useResolvedLookupObject.js");
            const { useResolvedLookupObjects } = await import("@vueda/use/useResolvedLookupObjects.js");
            expect(useResolvedLookupObject.mock.calls.at(-1)[2].value).toBeNull();
            expect(useResolvedLookupObjects.mock.calls.at(-1)[2].value).toEqual([13, 1]);
        });

        scopedIt("shows each selected object in the order of the value", async () => {
            widgetContext.state.combinedValue = [13, 1];
            lookups.objects = {
                1: { id: 1, formatted_name: "Object One" },
                13: { id: 13, formatted_name: "Object Thirteen" },
            };
            const search = useComboboxSearch(props, widgetContext);
            await flushPromises();

            expect(search.options.map((option) => option.id)).toEqual([13, 1]);
        });

        scopedIt("leaves out a selected pk that did not resolve", async () => {
            widgetContext.state.combinedValue = [13, 1];
            lookups.objects = { 1: { id: 1 }, 13: undefined };
            const search = useComboboxSearch(props, widgetContext);
            await flushPromises();

            expect(search.options.map((option) => option.id)).toEqual([1]);
        });

        scopedIt("shows no selected objects while they load", async () => {
            widgetContext.state.combinedValue = [13, 1];
            lookups.loading = true;
            const search = useComboboxSearch(props, widgetContext);
            await flushPromises();

            expect(search.options).toEqual([]);
            expect(search.loading).toBe(true);
        });

        scopedIt("passes a single value to the single-object lookup", async () => {
            widgetContext.state.combinedValue = 13;
            useComboboxSearch(props, widgetContext);
            await flushPromises();

            const { useResolvedLookupObject } = await import("@vueda/use/useResolvedLookupObject.js");
            const { useResolvedLookupObjects } = await import("@vueda/use/useResolvedLookupObjects.js");
            expect(useResolvedLookupObject.mock.calls.at(-1)[2].value).toBe(13);
            expect(useResolvedLookupObjects.mock.calls.at(-1)[2].value).toEqual([]);
        });
    });

    describe("onClose cancels a pending debounced search (real debounce)", () => {
        afterEach(() => {
            vi.useRealTimers();
            vi.doMock("lodash-es/debounce.js", () => ({
                default: (fn) => {
                    const d = (...args) => fn(...args);
                    d.cancel = vi.fn();
                    return d;
                },
            }));
        });

        scopedIt(
            "closing then immediately reopening sends an empty search parameter instead of the stale query",
            async () => {
                vi.doUnmock("lodash-es/debounce.js");
                vi.resetModules();
                vi.useFakeTimers();

                let capturedOpts;
                vi.doMock("@vueda/use/useModelConfig.js", () => ({
                    useModelConfig: vi.fn(() => modelConfig),
                }));
                vi.doMock("@vueda/use/useResolvedLookupObject.js", () => ({
                    useResolvedLookupObject: vi.fn(() => lookup),
                }));
                vi.doMock("@vueda/use/useResolvedLookupObjects.js", () => ({
                    useResolvedLookupObjects: vi.fn(() => lookups),
                }));
                vi.doMock("@arrai-innovations/reactive-helpers", async () => {
                    const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
                    return {
                        ...actual,
                        useList: vi.fn((opts) => {
                            capturedOpts = opts;
                            return { state: listState, clearList };
                        }),
                    };
                });

                const mod = await import("@vueda/use/useComboboxSearch.js");
                const search = mod.useComboboxSearch(props, widgetContext);

                search.onOpen();
                search.query = "app";
                await flushPromises();
                // The leading edge of the debounce fires synchronously.
                expect(capturedOpts.props.params.s).toBe("app");

                search.onClose();
                search.onOpen();
                await flushPromises();

                expect(search.query).toBe("");
                expect(capturedOpts.props.params.s).toBe("");

                // Advancing past the debounce window must not resurrect the stale query:
                // onClose should have canceled the pending trailing invocation.
                vi.advanceTimersByTime(500);
                await flushPromises();

                expect(capturedOpts.props.params.s).toBe("");
            },
        );
    });
});
