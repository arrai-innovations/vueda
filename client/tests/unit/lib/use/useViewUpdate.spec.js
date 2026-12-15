import { useObject } from "@arrai-innovations/reactive-helpers";
import { scopedIt, withSetup } from "@tests/unit/utils.js";
import { useDetailView } from "@vueda/use/useDetailView.js";
import { useFilteredActions } from "@vueda/use/useFilteredActions.js";
import { useForm } from "@vueda/use/useForm.js";
import { useIsActive } from "@vueda/use/useIsActive.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { useObject404 } from "@vueda/use/useObject404.js";
import { useObjectForm } from "@vueda/use/useObjectForm.js";
import { useViewUpdate } from "@vueda/use/useViewUpdate.js";
import { EXPAND_PARAM, FIELDS_PARAM, NESTED_WRITE_PARAM } from "@vueda/utils/constants.js";
import cloneDeep from "lodash-es/cloneDeep.js";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, nextTick, reactive, ref } from "vue";

vi.mock("@vueda/use/useDetailView.js", async () => {
    const actual = await vi.importActual("@vueda/use/useDetailView.js");
    return { ...actual, useDetailView: vi.fn() };
});
vi.mock("@arrai-innovations/reactive-helpers", async () => {
    const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
    return { ...actual, useObject: vi.fn() };
});
vi.mock("@vueda/use/useForm.js", async () => {
    const actual = await vi.importActual("@vueda/use/useForm.js");
    return { ...actual, useForm: vi.fn() };
});
vi.mock("@vueda/use/useObjectForm.js", async () => {
    const actual = await vi.importActual("@vueda/use/useObjectForm.js");
    return { ...actual, useObjectForm: vi.fn() };
});

// The composables below are only exercised by the "real composition" describe block further down,
// which drives the actual useDetailView.js (rather than the useDetailView mock above) to prove
// useViewUpdate.js's own wiring — its two separate object instances — surfaces a submission failure.
// Every other test in this file mocks useDetailView wholesale, so these never get called for them.
vi.mock("@vueda/use/useLeaveUnload.js", () => ({ useLeaveUnload: vi.fn() }));
vi.mock("vue-router", async () => ({
    ...(await vi.importActual("vue-router")),
    useRouter: () => ({ push: vi.fn(), replace: vi.fn(), currentRoute: { value: { name: "home", params: {} } } }),
}));
vi.mock("@arrai-innovations/vue-sonner", () => ({
    toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn(), loading: vi.fn(), message: vi.fn() },
}));
vi.mock("@vueda/use/useModelConfig.js", async () => {
    const actual = await vi.importActual("@vueda/use/useModelConfig.js");
    return { ...actual, useModelConfig: vi.fn() };
});
vi.mock("@vueda/use/useIsActive.js", async () => {
    const actual = await vi.importActual("@vueda/use/useIsActive.js");
    return { ...actual, useIsActive: vi.fn() };
});
vi.mock("@vueda/use/useFilteredActions.js", async () => {
    const actual = await vi.importActual("@vueda/use/useFilteredActions.js");
    return { ...actual, useFilteredActions: vi.fn() };
});
vi.mock("@vueda/use/useObject404.js", async () => {
    const actual = await vi.importActual("@vueda/use/useObject404.js");
    return { ...actual, useObject404: vi.fn() };
});

// Stubs for mounting the real ErrorDisplay.vue (visible-feedback assertions below): the component
// itself and formatError() run for real, only their own presentational dependencies are stubbed.
const ErrorDisplayAlertStub = defineComponent({
    name: "ErrorDisplayAlertStub",
    props: ["variant"],
    setup(props, { slots }) {
        return () => h("div", { "data-qa": "error-display-alert", "data-variant": props.variant }, slots.default?.());
    },
});
const ErrorDisplayAlertDescriptionStub = defineComponent({
    name: "ErrorDisplayAlertDescriptionStub",
    setup(_, { slots }) {
        return () => h("div", { "data-qa": "error-display-alert-description" }, slots.default?.());
    },
});
const ErrorDisplayAlertCloseStub = defineComponent({
    name: "ErrorDisplayAlertCloseStub",
    setup: () => () => h("button", { "data-qa": "error-display-alert-close" }),
});
vi.mock("@vueda/feedback/alert/Alert.vue", () => ({ default: ErrorDisplayAlertStub }));
vi.mock("@vueda/feedback/alert/AlertDescription.vue", () => ({ default: ErrorDisplayAlertDescriptionStub }));
vi.mock("@vueda/feedback/alert/AlertClose.vue", () => ({ default: ErrorDisplayAlertCloseStub }));
const { makeUseThemeMock } = await vi.hoisted(() => import("@tests/unit/themeStub.js"));
const mockedUseTheme = makeUseThemeMock({ slotResolver: () => "cls" });
vi.mock("@vueda/use/useTheme.js", () => ({ useTheme: mockedUseTheme, THEME_OVERRIDE_PROPS: {} }));
vi.mock("@sentry/vue", () => ({ captureException: vi.fn() }));

describe("lib/use/useViewUpdate.js", () => {
    let props, mockModelConfig, mockInstanceObject, mockDetailViewInstance, mockDetailViewActions;
    let mockFormContext, mockObjectForm;

    beforeEach(() => {
        props = reactive({
            app: "testApp",
            model: "testModel",
            pk: "42",
            submitFields: undefined,
            fetchFields: undefined,
            redirectAfter: null,
            relatedObjectRules: {},
            calculatedObjectRules: {},
        });

        mockModelConfig = reactive({
            info: { pk: "id" },
            config: {
                fetchFields: ["id", "name"],
                submitFields: ["name"],
                verboseName: "widget",
                expand: [],
                formProps: {},
                actionDetails: {},
                fieldDetails: {},
                fields: ["name"],
            },
            loading: false,
            error: null,
        });

        mockInstanceObject = {
            state: reactive({
                object: { id: "42", name: "Test Widget", available_actions: [] },
                loading: false,
                error: null,
                relatedObjects: {},
                calculatedObjects: {},
                calculatedObject: {},
            }),
        };

        mockDetailViewInstance = reactive({
            validAndActive: true,
            titleStr: "Update Widget",
            pageLoading: false,
            formId: "testApp-testModel-42-update",
            combinedError: null,
            combinedErrored: false,
            combinedWhileText: "",
            combinedFormProps: {},
        });

        mockDetailViewActions = reactive({
            nonDetailActions: [],
            detailActions: [],
            availableTransitions: [],
            transitionLabels: {},
        });

        mockFormContext = {
            state: reactive({ values: {}, submittingValues: {}, submittedAsNull: {}, anyModified: false }),
            getFirstErrorField: vi.fn(() => null),
        };

        mockObjectForm = {
            state: reactive({ loading: false, submitErrored: false, error: null }),
            submit: vi.fn(),
        };

        useDetailView.mockReturnValue({
            modelConfig: mockModelConfig,
            instanceObject: mockInstanceObject,
            instance: mockDetailViewInstance,
            actions: mockDetailViewActions,
        });
        useObject.mockReturnValue({
            state: reactive({ object: null, loading: false }),
        });
        useForm.mockReturnValue(mockFormContext);
        useObjectForm.mockReturnValue(mockObjectForm);
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe("return shape", () => {
        scopedIt("returns all expected keys", () => {
            const result = useViewUpdate(props);
            expect(result).toHaveProperty("formInitialValue");
            expect(result).toHaveProperty("formContext");
            expect(result).toHaveProperty("objectForm");
            expect(result).toHaveProperty("modelConfig");
            expect(result).toHaveProperty("instanceObject");
            expect(result).toHaveProperty("instance");
            expect(result).toHaveProperty("actions");
            expect(result).toHaveProperty("currentPk");
        });

        scopedIt("formContext is the useForm return value", () => {
            const { formContext } = useViewUpdate(props);
            expect(formContext).toBe(mockFormContext);
        });

        scopedIt("objectForm is the useObjectForm return value", () => {
            const { objectForm } = useViewUpdate(props);
            expect(objectForm).toBe(mockObjectForm);
        });

        scopedIt("modelConfig is passed through from useDetailView", () => {
            const { modelConfig } = useViewUpdate(props);
            expect(modelConfig).toBe(mockModelConfig);
        });

        scopedIt("instance is passed through from useDetailView", () => {
            const { instance } = useViewUpdate(props);
            expect(instance).toBe(mockDetailViewInstance);
        });

        scopedIt("actions is passed through from useDetailView", () => {
            const { actions } = useViewUpdate(props);
            expect(actions).toBe(mockDetailViewActions);
        });
    });

    describe("useDetailView wiring", () => {
        scopedIt("calls useDetailView with viewName 'update'", () => {
            useViewUpdate(props);
            const [internalOptions] = useDetailView.mock.calls[0];
            expect(internalOptions.viewName).toBe("update");
        });

        scopedIt("passes app and model through to useDetailView", () => {
            useViewUpdate(props);
            const [internalOptions] = useDetailView.mock.calls[0];
            expect(internalOptions.app).toBe("testApp");
            expect(internalOptions.model).toBe("testModel");
        });

        scopedIt("passes pk through to useDetailView", () => {
            useViewUpdate(props);
            const [internalOptions] = useDetailView.mock.calls[0];
            expect(internalOptions.pk).toBe("42");
        });

        scopedIt("internalOptions.objectForm is set to objectForm after creation", () => {
            useViewUpdate(props);
            const [internalOptions] = useDetailView.mock.calls[0];
            // reactive() wraps nested objects, so reference identity doesn't hold; check the submit fn
            expect(internalOptions.objectForm).toBeTruthy();
            expect(internalOptions.objectForm.submit).toBe(mockObjectForm.submit);
        });

        scopedIt("passes formContextProps.initialValues as formInitialValue to useDetailView", () => {
            useViewUpdate(props);
            const [, formInitialValue] = useDetailView.mock.calls[0];
            expect(formInitialValue).toBeDefined();
        });
    });

    describe("useObjectForm wiring", () => {
        scopedIt("calls useObjectForm with props, formContext, and instanceObjectForSubmit", () => {
            useViewUpdate(props);
            expect(useObjectForm).toHaveBeenCalledWith(
                expect.objectContaining({
                    props: expect.objectContaining({
                        app: expect.any(String),
                        model: expect.any(String),
                    }),
                    formContext: mockFormContext,
                    instanceObject: expect.objectContaining({ state: expect.any(Object) }),
                }),
            );
        });

        scopedIt("redirectAfter is included in objectFormProps", () => {
            props.redirectAfter = "list";
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            expect(objectFormProps.redirectAfter).toBe("list");
        });

        scopedIt("redirectAfter updates reactively", async () => {
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            expect(objectFormProps.redirectAfter).toBeNull();
            props.redirectAfter = "read";
            await nextTick();
            expect(objectFormProps.redirectAfter).toBe("read");
        });

        scopedIt("verboseName comes from modelConfig", () => {
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            expect(objectFormProps.verboseName).toBe("widget");
        });

        scopedIt("submitFields comes from props when provided", () => {
            props.submitFields = ["name", "status"];
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            expect(objectFormProps.submitFields).toEqual(["name", "status"]);
        });

        scopedIt("submitFields falls back to modelConfig when the prop is omitted or empty", async () => {
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            expect(objectFormProps.submitFields).toEqual(["name"]);
            props.submitFields = [];
            await nextTick();
            expect(objectFormProps.submitFields).toEqual(["name"]);
        });
    });

    describe("submit-side useObject setup", () => {
        scopedIt("calls useObject with intendToRetrieve: false", () => {
            useViewUpdate(props);
            const objectCall = useObject.mock.calls[0][0];
            expect(objectCall.props.intendToRetrieve).toBe(false);
        });

        scopedIt("FIELDS_PARAM includes pkKey", () => {
            useViewUpdate(props);
            const objectCall = useObject.mock.calls[0][0];
            const fields = objectCall.props.params[FIELDS_PARAM];
            expect(fields).toContain("id");
        });

        scopedIt("FIELDS_PARAM uses fetchFields from props when provided", () => {
            props.fetchFields = ["name", "status"];
            useViewUpdate(props);
            const objectCall = useObject.mock.calls[0][0];
            const fields = objectCall.props.params[FIELDS_PARAM];
            expect(fields).toEqual(["name", "status", "id"]);
        });

        scopedIt("FIELDS_PARAM falls back to modelConfig fetchFields", () => {
            useViewUpdate(props);
            const objectCall = useObject.mock.calls[0][0];
            const fields = objectCall.props.params[FIELDS_PARAM];
            expect(fields).toEqual(["id", "name"]);
        });

        scopedIt("FIELDS_PARAM falls back to modelConfig fetchFields when the prop is empty", () => {
            props.fetchFields = [];
            useViewUpdate(props);
            const objectCall = useObject.mock.calls[0][0];
            const fields = objectCall.props.params[FIELDS_PARAM];
            expect(fields).toEqual(["id", "name"]);
        });

        scopedIt("NESTED_WRITE_PARAM names each expand that the request body sends, including a null one", () => {
            mockModelConfig.config.expand = ["details", "contact", "tags", "note"];
            props.submitFields = ["details", "contact", "tags"];
            // `tags` has no value, and submitFields leaves out `note`, so the body sends neither.
            mockFormContext.state.submittingValues = { details: { id: 1 }, contact: null, note: null };
            useViewUpdate(props);
            const objectCall = useObject.mock.calls[0][0];
            expect(objectCall.props.params[NESTED_WRITE_PARAM]).toEqual(["details", "contact"]);
            expect(objectCall.props.params).not.toHaveProperty(EXPAND_PARAM);
        });
    });

    describe("arrayFields and firstErrorField", () => {
        scopedIt("arrayFields filters fieldDetails by many: true", () => {
            mockModelConfig.config.fieldDetails = {
                tags: { many: true },
                name: { many: false },
            };
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            // firstErrorField is a lazy computed; access it to trigger evaluation
            expect(objectFormProps.firstErrorField).toBeDefined();
            const getFirstErrorFieldCall = mockFormContext.getFirstErrorField.mock.calls[0];
            expect(getFirstErrorFieldCall[1]).toContain("tags");
            expect(getFirstErrorFieldCall[1]).not.toContain("name");
        });

        scopedIt("firstErrorField uses displayFields when available", () => {
            mockModelConfig.config.displayFields = ["status", "name"];
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            expect(objectFormProps.firstErrorField).toBeDefined();
            const getFirstErrorFieldCall = mockFormContext.getFirstErrorField.mock.calls[0];
            expect(getFirstErrorFieldCall[0]).toEqual(["status", "name"]);
        });

        scopedIt("firstErrorField falls back to fields when displayFields is absent", () => {
            delete mockModelConfig.config.displayFields;
            mockModelConfig.config.fields = ["name", "email"];
            useViewUpdate(props);
            const { props: objectFormProps } = useObjectForm.mock.calls[0][0];
            expect(objectFormProps.firstErrorField).toBeDefined();
            const getFirstErrorFieldCall = mockFormContext.getFirstErrorField.mock.calls[0];
            expect(getFirstErrorFieldCall[0]).toEqual(["name", "email"]);
        });
    });

    describe("formInitialValue", () => {
        scopedIt("formInitialValue is the reactive initialValues object passed to useDetailView", () => {
            const { formInitialValue } = useViewUpdate(props);
            const [, detailFormInitialValue] = useDetailView.mock.calls[0];
            expect(formInitialValue).toBe(detailFormInitialValue);
        });
    });

    describe("real composition: submission failure visibility", () => {
        /**
         * Wires the real useViewUpdate() end-to-end: real useDetailView, useObjectForm, useForm, and
         * useObject — called twice, since useViewUpdate.js creates two separate object instances (one
         * for retrieval inside useDetailView, one for submission directly in useViewUpdate.js itself).
         * Only the metadata composables useDetailView.js depends on (useModelConfig, useIsActive,
         * useFilteredActions, useObject404) stay mocked with static return values, reusing the same
         * shapes the "wiring" tests above already use.
         */
        const buildRealViewUpdate = async (update) => {
            setActivePinia(createPinia());
            const { useDetailView: realUseDetailView } = await vi.importActual("@vueda/use/useDetailView.js");
            const { useObjectForm: realUseObjectForm } = await vi.importActual("@vueda/use/useObjectForm.js");
            const { useForm: realUseForm } = await vi.importActual("@vueda/use/useForm.js");
            const { useObject: realUseObject } = await vi.importActual("@arrai-innovations/reactive-helpers");

            useModelConfig.mockReturnValue(mockModelConfig);
            useIsActive.mockReturnValue(ref(true));
            useFilteredActions.mockReturnValue(reactive({ actions: [] }));
            useObject404.mockReturnValue(undefined);
            useDetailView.mockImplementation(realUseDetailView);
            useObjectForm.mockImplementation(realUseObjectForm);
            useForm.mockImplementation(realUseForm);

            const retrieve = vi.fn().mockResolvedValue({ id: "42", name: "Test Widget" });
            let callCount = 0;
            useObject.mockImplementation((options) => {
                callCount += 1;
                // First call is useDetailView's retrieval instance; the second is useViewUpdate.js's
                // own instanceObjectForSubmit.
                return callCount === 1
                    ? realUseObject({ ...options, handlers: { retrieve } })
                    : realUseObject({ ...options, handlers: { update } });
            });

            return withSetup(() => useViewUpdate(props));
        };

        /**
         * Mounts the real ErrorDisplay.vue with the same three props ViewUpdate.vue binds it to, so a
         * test can assert on rendered, user-visible text instead of only the reactive state behind it.
         */
        const mountErrorDisplay = async (instance) => {
            const { mount } = await import("@vue/test-utils");
            const { default: ErrorDisplay } = await import("@vueda/display/error-display/ErrorDisplay.vue");
            return mount(ErrorDisplay, {
                props: {
                    error: instance.combinedError,
                    errored: instance.combinedErrored,
                    whileText: instance.combinedWhileText,
                    ignoreFormValidationErrors: true,
                },
            });
        };

        scopedIt(
            "surfaces an unhandled update failure (e.g. HTTP 403) through combinedError, without the " +
                "retrieval instance ever holding it",
            async () => {
                const { FetchError } = await import("@vueda/utils/errors.js");
                const { default: flushPromises } = await import("flush-promises");

                // Same failure the server sends for a rejected authorization check: a 403 whose body
                // identifies the refusal, not a form-validation (400) or confirmation-required (409)
                // error.
                const forbidden = new FetchError(
                    "Failed to update object",
                    { status: 403, statusText: "Forbidden" },
                    { detail: "You do not have permission to perform this action." },
                );
                const update = vi.fn(() => Promise.reject(forbidden));

                const result = await buildRealViewUpdate(update);
                await flushPromises();
                expect(result.instance.combinedErrored).toBe(false);

                // No field component is mounted here, so simulate one reporting the "name" field
                // dirty the same way useField.js does, rather than pulling in the full form-rendering
                // stack just to flip anyModified.
                result.formContext.registerIsModifiedHook("name", () => true);
                result.formContext.updateValue("name", "Edited Widget");
                await flushPromises();

                await result.objectForm.submit();
                await flushPromises();

                expect(update).toHaveBeenCalled();
                expect(result.instance.combinedError).toBe(forbidden);
                expect(result.instance.combinedErrored).toBe(true);
                expect(result.instance.combinedWhileText).toBe("submitting form");
                expect(result.objectForm.state.loading).toBe(false);
                expect(result.objectForm.state.submitErrored).toBe(true);
                // Retains the edited value instead of discarding it on a failed save.
                expect(result.formContext.state.values.name).toBe("Edited Widget");
                // The defect this guards against: the failure must not depend on the retrieval
                // instance useViewUpdate.js returns as `instanceObject`.
                expect(result.instanceObject.state.error).toBeNull();

                // Visible feedback: mount the real ErrorDisplay.vue (the component ViewUpdate.vue
                // renders, bound to these same three props) and assert the user-facing text it
                // produces, not just the reactive state that feeds it.
                const errorWrapper = await mountErrorDisplay(result.instance);
                expect(errorWrapper.find('[data-qa="error-display-alert"]').exists()).toBe(true);
                expect(errorWrapper.text()).toContain("There was an error while submitting form.");
                expect(errorWrapper.text()).toContain("You do not have permission to perform this action.");

                // A successful retry clears the failure and follows the normal successful-save
                // behavior.
                update.mockImplementationOnce(() => Promise.resolve({ id: "42", name: "Edited Widget" }));
                await result.objectForm.submit();
                await flushPromises();

                expect(result.instance.combinedError).toBeNull();
                expect(result.instance.combinedErrored).toBe(false);
                expect(result.objectForm.state.submitErrored).toBe(false);
            },
        );

        scopedIt(
            "surfaces an unhandled server failure (HTTP 500) through combinedError, same as a permission " + "refusal",
            async () => {
                const { FetchError } = await import("@vueda/utils/errors.js");
                const { default: flushPromises } = await import("flush-promises");

                // A server-side crash: no `detail` (nothing about the request was rejected on purpose),
                // only a stack trace the server includes for diagnostics. Exercises formatError's
                // `responseData.serverStack` branch, distinct from the 403 test's `detail` branch.
                const serverFailure = new FetchError(
                    "Failed to update object",
                    { status: 500, statusText: "Internal Server Error" },
                    { serverStack: "Traceback (most recent call last):\n  ZeroDivisionError" },
                );
                const update = vi.fn(() => Promise.reject(serverFailure));

                const result = await buildRealViewUpdate(update);
                await flushPromises();

                result.formContext.registerIsModifiedHook("name", () => true);
                result.formContext.updateValue("name", "Edited Widget");
                await flushPromises();

                await result.objectForm.submit();
                await flushPromises();

                expect(update).toHaveBeenCalled();
                expect(result.instance.combinedError).toBe(serverFailure);
                expect(result.instance.combinedErrored).toBe(true);
                expect(result.objectForm.state.loading).toBe(false);
                expect(result.formContext.state.values.name).toBe("Edited Widget");
                expect(result.instanceObject.state.error).toBeNull();

                const errorWrapper = await mountErrorDisplay(result.instance);
                expect(errorWrapper.find('[data-qa="error-display-alert"]').exists()).toBe(true);
                expect(errorWrapper.text()).toContain("500: Internal Server Error");
                expect(errorWrapper.text()).toContain("ZeroDivisionError");
            },
        );

        scopedIt(
            "surfaces an unhandled network failure (no response at all) through combinedError, same as an " +
                "HTTP failure",
            async () => {
                const { default: flushPromises } = await import("flush-promises");

                // What fetch() itself rejects with when the network drops: no `.response`/`.responseData`
                // at all, so it is not a FetchError and is not recognized by any error-shape-specific
                // handling (field validation, confirmation). It must still reach the visible error.
                const networkFailure = new TypeError("Failed to fetch");
                const update = vi.fn(() => Promise.reject(networkFailure));

                const result = await buildRealViewUpdate(update);
                await flushPromises();

                result.formContext.registerIsModifiedHook("name", () => true);
                result.formContext.updateValue("name", "Edited Widget");
                await flushPromises();

                await result.objectForm.submit();
                await flushPromises();

                expect(update).toHaveBeenCalled();
                expect(result.instance.combinedError).toBe(networkFailure);
                expect(result.instance.combinedErrored).toBe(true);
                expect(result.objectForm.state.loading).toBe(false);
                expect(result.instanceObject.state.error).toBeNull();

                const errorWrapper = await mountErrorDisplay(result.instance);
                expect(errorWrapper.find('[data-qa="error-display-alert"]').exists()).toBe(true);
                expect(errorWrapper.text()).toContain("Failed to fetch");
            },
        );
    });

    describe("real composition: submission and response field selection", () => {
        /**
         * Wires the real useViewUpdate() the same way "submission failure visibility" does, but with a
         * model config that fetches more than it submits, and a server stub that records each save's
         * body and `f` parameter and recomputes `total` from the submitted `quantity`. Passing `update`
         * replaces that stub with another update handler.
         */
        const buildSelectionViewUpdate = async ({ config, retrieved, update: updateHandler }) => {
            setActivePinia(createPinia());
            const { useDetailView: realUseDetailView } = await vi.importActual("@vueda/use/useDetailView.js");
            const { useObjectForm: realUseObjectForm } = await vi.importActual("@vueda/use/useObjectForm.js");
            const { useForm: realUseForm } = await vi.importActual("@vueda/use/useForm.js");
            const { useObject: realUseObject } = await vi.importActual("@arrai-innovations/reactive-helpers");

            Object.assign(mockModelConfig.config, config);
            useModelConfig.mockReturnValue(mockModelConfig);
            useIsActive.mockReturnValue(ref(true));
            useFilteredActions.mockReturnValue(reactive({ actions: [] }));
            useObject404.mockReturnValue(undefined);
            useDetailView.mockImplementation(realUseDetailView);
            useObjectForm.mockImplementation(realUseObjectForm);
            useForm.mockImplementation(realUseForm);

            let serverObject = { ...retrieved };
            const retrieve = vi.fn(() => Promise.resolve({ ...serverObject }));
            const saves = [];
            const recordingUpdate = vi.fn(({ object, params }) => {
                saves.push({ body: cloneDeep(object), fields: [...params[FIELDS_PARAM]] });
                serverObject = { ...serverObject, ...object, total: serverObject.unit_price * object.quantity };
                return Promise.resolve({ ...serverObject });
            });
            const update = updateHandler ?? recordingUpdate;
            let callCount = 0;
            useObject.mockImplementation((options) => {
                callCount += 1;
                return callCount === 1
                    ? realUseObject({ ...options, handlers: { retrieve } })
                    : realUseObject({ ...options, handlers: { update } });
            });

            const result = await withSetup(() => useViewUpdate(props));
            return { result, retrieve, saves };
        };

        const orderConfig = {
            displayFields: ["quantity", "total"],
            fetchFields: ["quantity", "unit_price", "total", "notes"],
            submitFields: ["quantity"],
            fieldDetails: {},
        };
        const orderRetrieved = { id: "42", quantity: 1, unit_price: 5, total: 5, notes: "packed" };

        const editAndSubmit = async (result, name, value) => {
            const { default: flushPromises } = await import("flush-promises");
            result.formContext.registerIsModifiedHook(name, () => true);
            result.formContext.updateValue(name, value);
            await flushPromises();
            await result.objectForm.submit();
            await flushPromises();
        };

        scopedIt("submits the pk and submitFields, leaving fetched and displayed fields out of the body", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const { result, saves } = await buildSelectionViewUpdate({
                config: orderConfig,
                retrieved: orderRetrieved,
            });
            await flushPromises();

            await editAndSubmit(result, "quantity", 2);

            // `total` is displayed and `notes` is fetched but not displayed. Sending `notes` back would
            // overwrite a change another user made after this form loaded.
            expect(saves).toHaveLength(1);
            expect(saves[0].body).toEqual({ quantity: 2, id: "42" });
        });

        scopedIt("requests fetchFields in the save response and exposes them on the save result", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const { result, saves } = await buildSelectionViewUpdate({
                config: orderConfig,
                retrieved: orderRetrieved,
            });
            await flushPromises();

            await editAndSubmit(result, "quantity", 2);

            expect(saves[0].fields).toEqual(expect.arrayContaining(["id", "quantity", "unit_price", "total", "notes"]));
            expect(result.objectForm.state.object).toMatchObject({ quantity: 2, unit_price: 5, total: 10 });
        });

        scopedIt("keeps the body narrow across saves while fetched fields refresh", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const { result, saves } = await buildSelectionViewUpdate({
                config: orderConfig,
                retrieved: orderRetrieved,
            });
            await flushPromises();

            await editAndSubmit(result, "quantity", 2);
            expect(result.instanceObject.state.object.total).toBe(10);

            await editAndSubmit(result, "quantity", 3);
            expect(saves).toHaveLength(2);
            expect(saves[1].body).toEqual({ quantity: 3, id: "42" });
            expect(result.instanceObject.state.object.total).toBe(15);
            expect(result.objectForm.state.object.total).toBe(15);
        });

        scopedIt("uses the submitFields prop over the model config", async () => {
            const { default: flushPromises } = await import("flush-promises");
            props.submitFields = ["quantity", "notes"];
            const { result, saves } = await buildSelectionViewUpdate({
                config: orderConfig,
                retrieved: orderRetrieved,
            });
            await flushPromises();

            await editAndSubmit(result, "quantity", 2);

            expect(saves[0].body).toEqual({ quantity: 2, notes: "packed", id: "42" });
        });

        scopedIt("keeps falsy submitted values and still drops ignored fields", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const { result, saves } = await buildSelectionViewUpdate({
                config: {
                    ...orderConfig,
                    fetchFields: ["quantity", "unit_price", "active", "note", "tags", "photo"],
                    submitFields: ["quantity", "active", "note", "tags", "photo"],
                },
                retrieved: {
                    id: "42",
                    quantity: 0,
                    unit_price: 5,
                    active: false,
                    note: null,
                    tags: [],
                    photo: "a.png",
                },
            });
            await flushPromises();

            result.formContext.ignore("photo");
            await editAndSubmit(result, "quantity", 0);

            expect(saves[0].body).toEqual({ quantity: 0, active: false, note: null, tags: [], id: "42" });
        });

        scopedIt("sends a nested value whole under a top-level entry and narrows a dotted entry", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const lines = [
                { id: 1, sku: "A-1", count: 2 },
                { id: 2, sku: "B-2", count: 1 },
            ];
            const { result, saves } = await buildSelectionViewUpdate({
                config: {
                    ...orderConfig,
                    fetchFields: ["quantity", "unit_price", "lines", "address"],
                    submitFields: ["quantity", "lines", "address.city"],
                },
                retrieved: {
                    id: "42",
                    quantity: 1,
                    unit_price: 5,
                    lines,
                    address: { street: "1 Main St", city: "Calgary" },
                },
            });
            await flushPromises();

            await editAndSubmit(result, "quantity", 2);

            expect(saves[0].body).toEqual({ quantity: 2, lines, address: { city: "Calgary" }, id: "42" });
        });

        scopedIt("sends a relation that a dotted entry narrows as null when the form submits it as null", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const { result, saves } = await buildSelectionViewUpdate({
                config: {
                    ...orderConfig,
                    fetchFields: ["quantity", "unit_price", "address"],
                    submitFields: ["quantity", "address.city"],
                },
                retrieved: { id: "42", quantity: 1, unit_price: 5, address: { street: "1 Main St", city: "Calgary" } },
            });
            await flushPromises();

            // A saved singular inline object marked for removal submits its relation as null. No field renders
            // here, so the test reports the relation as modified itself, as its inline would.
            result.formContext.registerIsModifiedHook("address", () => true);
            result.formContext.submitAsNull("address");
            await flushPromises();
            await result.objectForm.submit();
            await flushPromises();

            expect(saves[0].body).toEqual({ quantity: 1, address: null, id: "42" });
        });

        scopedIt("leaves out a null relation that a dotted entry narrows when nothing marks it", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const { result, saves } = await buildSelectionViewUpdate({
                config: {
                    ...orderConfig,
                    fetchFields: ["quantity", "unit_price", "address"],
                    submitFields: ["quantity", "address.city"],
                },
                retrieved: { id: "42", quantity: 1, unit_price: 5, address: null },
            });
            await flushPromises();

            await editAndSubmit(result, "quantity", 2);

            expect(saves[0].body).toEqual({ quantity: 2, id: "42" });
        });

        scopedIt("saves to the edited object's URL through the default update handler", async () => {
            const { default: flushPromises } = await import("flush-promises");
            const { defaultObjectUpdate } = await import("@vueda/utils/objectCrud.js");
            const fetchMock = vi.fn(() =>
                Promise.resolve(
                    new Response(JSON.stringify({ ...orderRetrieved, quantity: 2, total: 10 }), {
                        status: 200,
                        headers: { "Content-Type": "application/json" },
                    }),
                ),
            );
            vi.stubGlobal("fetch", fetchMock);
            try {
                // The server returns an integer pk while the route value is the string "42". The URL takes the route
                // value, and the body takes the integer primary key that the retrieved object holds.
                const { result } = await buildSelectionViewUpdate({
                    config: orderConfig,
                    retrieved: { ...orderRetrieved, id: 42 },
                    update: defaultObjectUpdate,
                });
                await flushPromises();

                // orderConfig.submitFields names only `quantity`, as the default submitFields leave out the pk.
                await editAndSubmit(result, "quantity", 2);

                expect(fetchMock).toHaveBeenCalledTimes(1);
                const [url, options] = fetchMock.mock.calls[0];
                expect(new URL(url, "http://domain.invalid").pathname).toBe("/routes/testapp/test_model/42/");
                expect(options.method).toBe("PUT");
                expect(JSON.parse(options.body)).toEqual({ quantity: 2, id: 42 });
            } finally {
                vi.unstubAllGlobals();
            }
        });
    });

    describe("real composition: a save that changes the lookup value", () => {
        /**
         * Wires the real useViewUpdate() for a model whose lookup field is `slug`. The server stub keeps its rows by
         * slug, records the lookup value of each retrieve and update, and rejects a retrieve of a slug that names no
         * row, as the server answers 404.
         */
        const buildLookupViewUpdate = async () => {
            setActivePinia(createPinia());
            const { useDetailView: realUseDetailView } = await vi.importActual("@vueda/use/useDetailView.js");
            const { useObjectForm: realUseObjectForm } = await vi.importActual("@vueda/use/useObjectForm.js");
            const { useForm: realUseForm } = await vi.importActual("@vueda/use/useForm.js");
            const { useObject: realUseObject } = await vi.importActual("@arrai-innovations/reactive-helpers");

            mockModelConfig.info = { pk: "id", lookupField: "slug" };
            Object.assign(mockModelConfig.config, {
                fetchFields: ["slug", "name"],
                submitFields: ["slug", "name"],
                fields: ["slug", "name"],
            });
            useModelConfig.mockReturnValue(mockModelConfig);
            useIsActive.mockReturnValue(ref(true));
            useFilteredActions.mockReturnValue(reactive({ actions: [] }));
            useObject404.mockReturnValue(undefined);
            useDetailView.mockImplementation(realUseDetailView);
            useObjectForm.mockImplementation(realUseObjectForm);
            useForm.mockImplementation(realUseForm);

            const rows = {
                old: { id: 7, slug: "old", name: "Widget" },
                other: { id: 8, slug: "other", name: "Gadget" },
            };
            const retrievedKeys = [];
            const updatedKeys = [];
            const retrieve = vi.fn(({ pk }) => {
                retrievedKeys.push(pk);
                return rows[pk] ? Promise.resolve({ ...rows[pk] }) : Promise.reject(new Error(`No row ${pk}`));
            });
            const update = vi.fn(({ object, pk }) => {
                updatedKeys.push(pk);
                const saved = { ...rows[pk], ...object };
                delete rows[pk];
                rows[saved.slug] = saved;
                return Promise.resolve({ ...saved });
            });
            let callCount = 0;
            useObject.mockImplementation((options) => {
                callCount += 1;
                return callCount === 1
                    ? realUseObject({ ...options, handlers: { retrieve } })
                    : realUseObject({ ...options, handlers: { update } });
            });

            props.pk = "old";
            const result = await withSetup(() => useViewUpdate(props));
            const { default: flushPromises } = await import("flush-promises");
            await flushPromises();
            return { result, retrievedKeys, updatedKeys, flushPromises };
        };

        const saveValues = async (result, values, flushPromises) => {
            for (const [name, value] of Object.entries(values)) {
                result.formContext.registerIsModifiedHook(name, () => true);
                result.formContext.updateValue(name, value);
            }
            await flushPromises();
            await result.objectForm.submit();
            await flushPromises();
        };

        scopedIt("requests the record by the saved lookup value when the pk comes from a parent", async () => {
            const { result, retrievedKeys, updatedKeys, flushPromises } = await buildLookupViewUpdate();
            const reset = vi.spyOn(result.formContext, "reset");

            await saveValues(result, { slug: "new" }, flushPromises);

            // The parent keeps passing "old", and the view requests only the saved value after the save.
            expect(props.pk).toBe("old");
            expect(updatedKeys).toEqual(["old"]);
            expect(retrievedKeys).toEqual(["old", "new"]);
            expect(result.currentPk.value).toBe("new");
            expect(result.instance.combinedError).toBeFalsy();
            expect(reset).not.toHaveBeenCalled();
        });

        scopedIt("sends no further request when the route's pk reaches the view after the save", async () => {
            const { result, retrievedKeys, flushPromises } = await buildLookupViewUpdate();

            await saveValues(result, { slug: "new" }, flushPromises);
            // The route update reaches the view after the submission has ended.
            props.pk = "new";
            await flushPromises();

            expect(retrievedKeys).toEqual(["old", "new"]);
            expect(result.currentPk.value).toBe("new");
            expect(result.instance.combinedError).toBeFalsy();
        });

        scopedIt("saves to the saved lookup value on the next save", async () => {
            const { result, updatedKeys, flushPromises } = await buildLookupViewUpdate();

            await saveValues(result, { slug: "new" }, flushPromises);
            await saveValues(result, { name: "Renamed" }, flushPromises);

            expect(updatedKeys).toEqual(["old", "new"]);
        });

        scopedIt("loads the record that a later pk change names and resets the form", async () => {
            const { result, retrievedKeys, flushPromises } = await buildLookupViewUpdate();
            await saveValues(result, { slug: "new" }, flushPromises);
            const reset = vi.spyOn(result.formContext, "reset");

            props.pk = "other";
            await flushPromises();

            expect(retrievedKeys).toEqual(["old", "new", "other"]);
            expect(result.currentPk.value).toBe("other");
            expect(result.formInitialValue).toMatchObject({ slug: "other", name: "Gadget" });
            expect(reset).toHaveBeenCalled();
        });

        scopedIt("keeps the requested lookup value after a save that leaves it unchanged", async () => {
            const { result, retrievedKeys, updatedKeys, flushPromises } = await buildLookupViewUpdate();

            await saveValues(result, { name: "Renamed" }, flushPromises);

            expect(updatedKeys).toEqual(["old"]);
            expect(retrievedKeys).toEqual(["old", "old"]);
            expect(result.currentPk.value).toBe("old");
        });
    });

    describe("real composition: reverse foreign key submission", () => {
        const itemsDetail = {
            label: "Items",
            many: true,
            readOnly: false,
            typeSerializer: "ManyRelatedField",
            typeModel: "ForeignKey",
        };
        const items = [{ id: 1, sku: "A-1", count: 2 }];

        /**
         * Wires the real useDetailView(), useForm(), useObjectForm(), and useObject() for an order whose
         * `items` is a reverse foreign key. The stubs record the `e` parameter of the retrieve and of each
         * save, and the save body.
         */
        const buildReverseForeignKeyViewUpdate = async (config) => {
            setActivePinia(createPinia());
            const { useDetailView: realUseDetailView } = await vi.importActual("@vueda/use/useDetailView.js");
            const { useObjectForm: realUseObjectForm } = await vi.importActual("@vueda/use/useObjectForm.js");
            const { useForm: realUseForm } = await vi.importActual("@vueda/use/useForm.js");
            const { useObject: realUseObject } = await vi.importActual("@arrai-innovations/reactive-helpers");

            Object.assign(mockModelConfig.config, {
                displayFields: ["quantity", "items"],
                fetchFields: ["quantity", "items"],
                submitFields: ["quantity", "items"],
                fieldDetails: { quantity: { label: "Quantity", many: false }, items: itemsDetail },
                ...config,
            });
            useModelConfig.mockReturnValue(mockModelConfig);
            useIsActive.mockReturnValue(ref(true));
            useFilteredActions.mockReturnValue(reactive({ actions: [] }));
            useObject404.mockReturnValue(undefined);
            useDetailView.mockImplementation(realUseDetailView);
            useObjectForm.mockImplementation(realUseObjectForm);
            useForm.mockImplementation(realUseForm);

            const retrieves = [];
            const retrieve = vi.fn(({ params }) => {
                retrieves.push({ expand: params[EXPAND_PARAM] });
                return Promise.resolve({ id: "42", quantity: 1, items: cloneDeep(items) });
            });
            const saves = [];
            const update = vi.fn(({ object, params }) => {
                saves.push({
                    body: cloneDeep(object),
                    nestedWrites: params[NESTED_WRITE_PARAM],
                    expand: params[EXPAND_PARAM],
                });
                return Promise.resolve({ ...object });
            });
            let callCount = 0;
            useObject.mockImplementation((options) => {
                callCount += 1;
                return callCount === 1
                    ? realUseObject({ ...options, handlers: { retrieve } })
                    : realUseObject({ ...options, handlers: { update } });
            });

            const { default: flushPromises } = await import("flush-promises");
            const result = await withSetup(() => useViewUpdate(props));
            await flushPromises();
            result.formContext.registerIsModifiedHook("quantity", () => true);
            result.formContext.updateValue("quantity", 2);
            await flushPromises();
            await result.objectForm.submit();
            await flushPromises();
            return { retrieves, saves };
        };

        scopedIt("leaves an unexpanded reverse foreign key out of the default body", async () => {
            const { retrieves, saves } = await buildReverseForeignKeyViewUpdate({ expand: [] });

            expect(retrieves[0].expand).toEqual([]);
            expect(saves).toHaveLength(1);
            expect(saves[0].body).toEqual({ quantity: 2, id: "42" });
            expect(saves[0].nestedWrites).toEqual([]);
        });

        for (const [source, setUp] of [
            ["the expand prop", () => (props.expand = ["items"])],
            ["the formProps prop", () => (props.formProps = { expand: ["items"] })],
            ["the model config's formProps", () => (mockModelConfig.config.formProps = { expand: ["items"] })],
            ["the model config's expand", () => (mockModelConfig.config.expand = ["items"])],
        ]) {
            scopedIt(`fetches, submits, and saves with an expand that ${source} names`, async () => {
                setUp();
                const { retrieves, saves } = await buildReverseForeignKeyViewUpdate({});

                expect(retrieves[0].expand).toEqual(["items"]);
                expect(saves).toHaveLength(1);
                expect(saves[0].body).toEqual({ quantity: 2, items, id: "42" });
                expect(saves[0].nestedWrites).toEqual(["items"]);
                expect(saves[0].expand).toBeUndefined();
            });
        }

        scopedIt("prefers the expand prop over the model config's expand", async () => {
            props.expand = [];
            const { retrieves, saves } = await buildReverseForeignKeyViewUpdate({ expand: ["items"] });

            expect(retrieves[0].expand).toEqual([]);
            expect(saves[0].body).toEqual({ quantity: 2, id: "42" });
            expect(saves[0].nestedWrites).toEqual([]);
        });

        scopedIt("sends a reverse foreign key that the submitFields prop names", async () => {
            props.submitFields = ["quantity", "items"];
            const { saves } = await buildReverseForeignKeyViewUpdate({ expand: [] });

            expect(saves[0].body).toEqual({ quantity: 2, items, id: "42" });
            expect(saves[0].nestedWrites).toEqual([]);
        });
    });
});
