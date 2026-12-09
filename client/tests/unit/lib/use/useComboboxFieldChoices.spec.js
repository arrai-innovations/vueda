import { scopedIt } from "@tests/unit/utils.js";
import flushPromises from "flush-promises";
import { reactive } from "vue";

const listState = reactive({
    loading: false,
    objectsInOrder: [],
});

vi.mock("lodash-es/debounce.js", () => ({
    default: (fn) => {
        const d = (...args) => fn(...args);
        d.cancel = vi.fn();
        return d;
    },
}));

describe("lib/use/useComboboxFieldChoices.js", () => {
    let useComboboxFieldChoices;
    let props, widgetContext, listProps, clearList, choicesStore, labels, useRealList, listedRows;

    beforeEach(async () => {
        vi.clearAllMocks();
        vi.resetModules();

        clearList = vi.fn();
        useRealList = false;
        listedRows = [];
        labels = reactive({});
        choicesStore = {
            fetchChoiceLabels: vi.fn(async () => ({})),
            getChoiceLabel: vi.fn((_app, _model, _field, value) => labels[String(value)]),
        };

        vi.doMock("@vueda/stores/storeModelChoices.js", () => ({
            storeModelChoices: () => choicesStore,
        }));
        vi.doMock("@vueda/utils/urls.js", () => ({
            getModelChoicesUrl: ({ app, model, field }) => `/choices/${app}/${model}/${field}/`,
        }));
        vi.doMock("@arrai-innovations/reactive-helpers", async () => {
            const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
            return {
                ...actual,
                useList: vi.fn((options) => {
                    listProps = options.props;
                    if (useRealList) {
                        return actual.useList(options);
                    }
                    return { state: listState, clearList };
                }),
            };
        });

        vi.doMock("@vueda/utils/listCrud.js", () => ({
            allPagePaginatedListCrudAdaptor: vi.fn(({ pushObjects }) => {
                pushObjects(listedRows);
                return Promise.resolve();
            }),
        }));

        ({ useComboboxFieldChoices } = await import("@vueda/use/useComboboxFieldChoices.js"));

        Object.assign(listState, { loading: false, objectsInOrder: [] });

        props = reactive({
            fieldApp: "store",
            fieldModel: "product",
            fieldName: "category",
            searchable: true,
            placeholder: undefined,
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

    describe("Loading options", () => {
        scopedIt("lists the field choices endpoint of the field", async () => {
            useComboboxFieldChoices(props, widgetContext);
            expect(listProps.target.url).toBe("/choices/store/product/category/");
            expect(listProps.pkKey).toBe("value");
        });

        scopedIt("lists only while the combobox is open", async () => {
            const choices = useComboboxFieldChoices(props, widgetContext);
            expect(listProps.intendToList).toBe(false);
            choices.onOpen();
            expect(listProps.intendToList).toBe(true);
            choices.onClose();
            expect(listProps.intendToList).toBe(false);
        });

        scopedIt("sends the extra parameters and those from getExtraParams", async () => {
            props.extraParams = { active: "true" };
            props.getExtraParams = (dependencyValues) => ({ country: dependencyValues.country });
            widgetContext.state.dependencyValues = { country: 5 };
            useComboboxFieldChoices(props, widgetContext);
            expect(listProps.params).toMatchObject({ active: "true", country: 5 });
        });

        scopedIt("lists the other options when one option's value is null or empty", async () => {
            useRealList = true;
            listedRows = [
                { label: "New Town", value: null },
                { label: "Ottawa", value: "OTT" },
                { label: "Old Town", value: "" },
                { label: "Toronto", value: "TOR" },
            ];
            const choices = useComboboxFieldChoices(props, widgetContext);
            choices.onOpen();
            await vi.waitFor(() =>
                expect(choices.options).toEqual([
                    { label: "Ottawa", value: "OTT" },
                    { label: "Toronto", value: "TOR" },
                ]),
            );
        });

        scopedIt("loads new options when a value that getExtraParams reads changes", async () => {
            props.getExtraParams = (dependencyValues) => ({ country: dependencyValues.country });
            widgetContext.state.dependencyValues = { country: 5 };
            useComboboxFieldChoices(props, widgetContext);
            widgetContext.state.dependencyValues = { country: 7 };
            await flushPromises();
            expect(listProps.params.country).toBe(7);
            expect(clearList).toHaveBeenCalled();
        });

        scopedIt("uses label and value as the option keys", async () => {
            const choices = useComboboxFieldChoices(props, widgetContext);
            expect(choices.optionLabel).toBe("label");
            expect(choices.optionValue).toBe("value");
        });
    });

    describe("Search", () => {
        scopedIt("sends the search term as s for a searchable field", async () => {
            const choices = useComboboxFieldChoices(props, widgetContext);
            choices.query = "chair";
            await flushPromises();
            expect(listProps.params.s).toBe("chair");
        });

        scopedIt("sends no search term for a field that the endpoint does not search", async () => {
            props.searchable = false;
            const choices = useComboboxFieldChoices(props, widgetContext);
            choices.query = "chair";
            await flushPromises();
            expect(listProps.params).not.toHaveProperty("s");
            expect(choices.searchable).toBe(false);
        });

        scopedIt("clears the loaded options when the search term changes", async () => {
            const choices = useComboboxFieldChoices(props, widgetContext);
            choices.query = "chair";
            await flushPromises();
            expect(clearList).toHaveBeenCalled();
        });

        scopedIt("clears the search term when the combobox closes", async () => {
            const choices = useComboboxFieldChoices(props, widgetContext);
            choices.query = "chair";
            await flushPromises();
            choices.onClose();
            await flushPromises();
            expect(choices.query).toBe("");
            expect(listProps.params).not.toHaveProperty("s");
        });
    });

    describe("Props of the related model", () => {
        scopedIt("warns once per field about the related-model props that it ignores", async () => {
            const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
            props.grouped = true;
            props.groupBy = "parent";
            useComboboxFieldChoices(props, widgetContext);
            useComboboxFieldChoices(props, widgetContext);
            expect(warn).toHaveBeenCalledTimes(1);
            expect(warn.mock.calls[0][0]).toContain("grouped, groupBy for store.product.category");
            expect(warn.mock.calls[0][0]).toContain("relatedModelRoutes: true");
            warn.mockRestore();
        });

        scopedIt("does not warn when the field sets none of them", async () => {
            const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
            props.modelFields = [];
            useComboboxFieldChoices(props, widgetContext);
            expect(warn).not.toHaveBeenCalled();
            warn.mockRestore();
        });
    });

    describe("Label of the selected value", () => {
        scopedIt("fetches the label of a single value from the field choices endpoint", async () => {
            widgetContext.state.combinedValue = 4;
            labels["4"] = "Chairs";
            const choices = useComboboxFieldChoices(props, widgetContext);
            await flushPromises();
            expect(choicesStore.fetchChoiceLabels).toHaveBeenCalledWith("store", "product", "category", [4]);
            expect(choices.singleSelectedLabel).toBe("Chairs");
        });

        scopedIt("shows the value itself when no option matches it", async () => {
            widgetContext.state.combinedValue = 42;
            labels["42"] = null;
            const choices = useComboboxFieldChoices(props, widgetContext);
            await flushPromises();
            expect(choices.singleSelectedLabel).toBe("42");
        });

        scopedIt("shows a blank label while the label loads", async () => {
            let finish;
            choicesStore.fetchChoiceLabels.mockImplementation(
                () =>
                    new Promise((resolve) => {
                        finish = resolve;
                    }),
            );
            widgetContext.state.combinedValue = 4;
            const choices = useComboboxFieldChoices(props, widgetContext);
            await flushPromises();
            expect(choices.singleSelectedLabel).toBe(" ");
            labels["4"] = "Chairs";
            finish({});
            await flushPromises();
            expect(choices.singleSelectedLabel).toBe("Chairs");
        });

        scopedIt("shows the value itself when its label fails to load", async () => {
            choicesStore.fetchChoiceLabels.mockRejectedValue(new Error("offline"));
            widgetContext.state.combinedValue = 4;
            const choices = useComboboxFieldChoices(props, widgetContext);
            await flushPromises();
            expect(choices.singleSelectedLabel).toBe("4");
        });

        scopedIt("labels a picked value from its loaded option, with no request", async () => {
            listState.objectsInOrder = [{ label: "Chairs", value: "4" }];
            const choices = useComboboxFieldChoices(props, widgetContext);
            widgetContext.state.combinedValue = "4";
            await flushPromises();
            expect(choicesStore.fetchChoiceLabels).not.toHaveBeenCalled();
            expect(choices.singleSelectedLabel).toBe("Chairs");
            listState.objectsInOrder = [];
            await flushPromises();
            expect(choices.singleSelectedLabel).toBe("Chairs");
        });

        scopedIt("fetches no label for an array value", async () => {
            widgetContext.state.combinedValue = [4, 7];
            useComboboxFieldChoices(props, widgetContext);
            await flushPromises();
            expect(choicesStore.fetchChoiceLabels).not.toHaveBeenCalled();
        });
    });
});
