import { scopedIt, withSetup } from "@tests/unit/utils.js";
import { DETAIL_VIEW_CRUD_NAME, NON_FIELD_ERRORS_KEY, VALIDATION_SUMMARY_ANCHOR } from "@vueda/utils/constants.js";
import {
    ConfirmationRequiredError,
    FetchError,
    FormValidationError,
    ServerFeedbackError,
} from "@vueda/utils/errors.js";
import flushPromises from "flush-promises";
import { reactive, ref } from "vue";

const mockUseLeaveUnload = vi.fn();
vi.mock("@vueda/use/useLeaveUnload.js", () => ({
    useLeaveUnload: mockUseLeaveUnload,
}));

const toastMock = {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
    loading: vi.fn(),
    message: vi.fn(),
    dismiss: vi.fn(),
};
vi.mock("@arrai-innovations/vue-sonner", () => ({ toast: toastMock }));

const mockUserStore = { loggedIn: true, authPendingFlow: null, fetchCurrentUser: vi.fn() };
vi.mock("@vueda/stores/storeUser.js", () => ({ storeUser: () => mockUserStore }));

const routerPush = vi.fn();
const routerHasRoute = vi.fn(() => true);
// an update that stays on the page reads the current route, so the mock router has one. it is not a detail route, so
//  the route sync after a save leaves it alone
const currentRoute = ref({ name: "notice-page", params: {}, query: {}, hash: "" });
vi.mock("vue-router", async () => {
    const actual = await vi.importActual("vue-router");
    return {
        ...actual,
        useRouter: () => ({
            push: routerPush,
            currentRoute,
            hasRoute: routerHasRoute,
            resolve: ({ name }) => ({ href: `/${name}/` }),
        }),
    };
});

const mockLoadingError = {
    loading: ref(false),
    error: ref(null),
    errored: ref(false),
    clearError: vi.fn(),
    setError: vi.fn(),
    setLoading: vi.fn(),
    clearLoading: vi.fn(),
};
vi.mock("@arrai-innovations/reactive-helpers", async () => {
    const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
    return {
        ...actual,
        useLoadingError: () => mockLoadingError,
    };
});

describe("lib/use/useObjectForm.js", () => {
    let useObjectForm,
        defaultOnSubmitNotAnyModified,
        defaultOnSubmitAnyError,
        defaultOnSubmissionSuccess,
        defaultOnSubmissionError;

    beforeEach(async () => {
        const mod = await import("@vueda/use/useObjectForm.js");
        useObjectForm = mod.useObjectForm;
        defaultOnSubmitNotAnyModified = mod.defaultOnSubmitNotAnyModified;
        defaultOnSubmitAnyError = mod.defaultOnSubmitAnyError;
        defaultOnSubmissionSuccess = mod.defaultOnSubmissionSuccess;
        defaultOnSubmissionError = mod.defaultOnSubmissionError;
        vi.clearAllMocks();
    });

    scopedIt("resets a reused form even when model defaults are equal and clears submission failure", async () => {
        const { useForm } = await import("@vueda/use/useForm.js");
        const props = reactive({ app: "catalog", model: "category" });
        const instanceObject = { state: reactive({ pk: null }), clearError: vi.fn() };
        const { formContext, objectForm } = await withSetup(() => {
            const formContext = useForm(reactive({ initialValues: { name: "" } }));
            return { formContext, objectForm: useObjectForm({ props, formContext, instanceObject }) };
        });
        formContext.updateValue("name", "old draft");
        formContext.updateError("name", "validate", "Invalid");
        expect(formContext.state.values.name).toBe("old draft");
        expect(formContext.state.errors.name).toBeDefined();
        formContext.setAllTouched();
        objectForm.state.submitErrored = true;
        props.model = "warehouse";
        await flushPromises();
        expect(objectForm.state.submitErrored).toBe(false);
        expect(formContext.state.values).toEqual({ name: "" });
        expect(formContext.state.errors).toEqual({});
        expect(formContext.state.submitted).toBe(false);
        expect(instanceObject.clearError).toHaveBeenCalled();
        objectForm.state.submitErrored = true;
        instanceObject.state.pk = "2";
        await flushPromises();
        expect(objectForm.state.submitErrored).toBe(false);
    });

    scopedIt("accepts a form context that does not offer trackSubmitting", async () => {
        const { useForm } = await import("@vueda/use/useForm.js");
        const objectForm = await withSetup(() => {
            const { trackSubmitting: _, ...formContext } = useForm(reactive({ initialValues: { name: "" } }));
            const instanceObject = { state: reactive({ pk: null }), clearError: vi.fn() };
            return useObjectForm({ props: reactive({}), formContext, instanceObject });
        });
        expect(objectForm.submit).toBeTypeOf("function");
    });

    scopedIt("shares the save's loading state with widgets as submitting on the form context", async () => {
        const { useForm } = await import("@vueda/use/useForm.js");
        const formContext = await withSetup(() => {
            const formContext = useForm(reactive({ initialValues: { name: "" } }));
            const instanceObject = { state: reactive({ pk: null }), clearError: vi.fn() };
            useObjectForm({ props: reactive({}), formContext, instanceObject });
            return formContext;
        });
        expect(formContext.state.submitting).toBe(false);
        mockLoadingError.loading.value = true;
        expect(formContext.state.submitting).toBe(true);
        mockLoadingError.loading.value = false;
        expect(formContext.state.submitting).toBe(false);
    });

    scopedIt("ignores a save completion after changing its target", async () => {
        let resolveSave;
        const request = new Promise((resolve) => {
            resolveSave = resolve;
        });
        request.cancel = vi.fn();
        const props = reactive({ app: "catalog", model: "category" });
        const formContext = {
            state: { anyModified: true, anyError: false, submittingValues: {} },
            setAllTouched: vi.fn(),
            reset: vi.fn(),
        };
        const instanceObject = {
            state: reactive({ pk: "1", pkKey: "id", object: { id: "1" } }),
            update: vi.fn(() => request),
            clearError: vi.fn(),
        };
        const objectForm = useObjectForm({ props, formContext, instanceObject });
        objectForm.onSubmissionSuccess = vi.fn();
        const submission = objectForm.submit();
        await flushPromises();
        instanceObject.state.pk = "2";
        await flushPromises();
        resolveSave();
        await submission;
        expect(request.cancel).toHaveBeenCalled();
        expect(objectForm.onSubmissionSuccess).not.toHaveBeenCalled();
    });

    describe("a save that needs a reauthentication", () => {
        const refusal = (status = 401) =>
            new FetchError("Failed to save object", { status }, { detail: "Reauthentication required" });

        /** The who-is refetch reports the flow only after the refusal, as the server does. */
        const whoIs = ({ loggedIn = true, authPendingFlow = "reauthenticate" } = {}) => {
            mockUserStore.fetchCurrentUser.mockImplementation(async () => {
                Object.assign(mockUserStore, { loggedIn, authPendingFlow });
            });
        };

        const buildForm = async ({ isUpdate = true, errors = [refusal()] } = {}) => {
            const { useForm } = await import("@vueda/use/useForm.js");
            const props = reactive({ app: "people", model: "user", verboseName: "user", redirectAfter: null });
            const save = vi.fn(async () => {
                const error = errors.shift() ?? null;
                Object.assign(instanceObject.state, { error, errored: !!error });
            });
            const instanceObject = {
                state: reactive({ pkKey: "id", pk: isUpdate ? "1" : "", object: {}, errored: false, error: null }),
                create: save,
                update: save,
                clearError: vi.fn(() => Object.assign(instanceObject.state, { error: null, errored: false })),
            };
            const { formContext, objectForm } = await withSetup(() => {
                const formContext = useForm(reactive({ initialValues: { password: "" } }));
                return { formContext, objectForm: useObjectForm({ props, formContext, instanceObject }) };
            });
            objectForm.onSubmissionError = vi.fn(async () => false);
            objectForm.onSubmissionSuccess = vi.fn();
            // Only mounted fields mark a value as modified, and this form has none.
            objectForm.onSubmitNotAnyModified = async () => false;
            formContext.updateValue("password", "a-new-password");
            return { props, formContext, objectForm, save };
        };

        beforeEach(() => {
            Object.assign(mockUserStore, { loggedIn: true, authPendingFlow: null });
            mockUserStore.fetchCurrentUser.mockReset();
            routerHasRoute.mockReturnValue(true);
        });

        it.each([
            { label: "an update", isUpdate: true, authPendingFlow: "reauthenticate" },
            { label: "a create", isUpdate: false, authPendingFlow: "mfa_reauthenticate" },
        ])("keeps the values of $label and saves them after the user comes back", async (options) => {
            whoIs(options);
            const open = vi.spyOn(window, "open").mockImplementation(() => null);
            const { formContext, objectForm, save } = await buildForm(options);

            await objectForm.submit();

            expect(toastMock.warning).toHaveBeenCalledOnce();
            const [, { action, duration }] = toastMock.warning.mock.calls[0];
            expect(duration).toBe(Infinity);
            action.onClick();
            expect(open).toHaveBeenCalledExactlyOnceWith("/reauthenticate/", "_blank");
            expect(routerPush).not.toHaveBeenCalled();
            expect(formContext.state.values.password).toBe("a-new-password");
            expect(objectForm.onSubmissionError).not.toHaveBeenCalled();
            expect(objectForm.state.submitErrored).toBe(true);
            expect(mockLoadingError.setError).not.toHaveBeenCalled();

            await objectForm.submit();

            expect(toastMock.dismiss).toHaveBeenCalledOnce();
            expect(save).toHaveBeenCalledTimes(2);
            expect(save.mock.calls[1][0].object.password).toBe("a-new-password");
            expect(objectForm.onSubmissionSuccess).toHaveBeenCalledOnce();
            // The confirmation happened in another tab, so this tab reloads the user before it redirects.
            expect(mockUserStore.fetchCurrentUser).toHaveBeenCalledTimes(2);
            expect(mockUserStore.fetchCurrentUser.mock.invocationCallOrder[1]).toBeLessThan(
                objectForm.onSubmissionSuccess.mock.invocationCallOrder[0],
            );

            await objectForm.submit();

            expect(mockUserStore.fetchCurrentUser).toHaveBeenCalledTimes(2);
            open.mockRestore();
        });

        it.each([
            { label: "a signed-out user", state: { loggedIn: false, authPendingFlow: null } },
            {
                label: "a sign-in that waits for a code",
                state: { loggedIn: false, authPendingFlow: "mfa_authenticate" },
            },
            { label: "a user who owes no flow", state: { loggedIn: true, authPendingFlow: null } },
        ])("passes a 401 for $label to onSubmissionError", async ({ state }) => {
            whoIs(state);
            const { objectForm } = await buildForm();

            await objectForm.submit();

            expect(toastMock.warning).not.toHaveBeenCalled();
            expect(objectForm.onSubmissionError).toHaveBeenCalledOnce();
        });

        scopedIt("does not refetch the user for a 403", async () => {
            const { objectForm } = await buildForm({ errors: [refusal(403)] });

            await objectForm.submit();

            expect(mockUserStore.fetchCurrentUser).not.toHaveBeenCalled();
            expect(objectForm.onSubmissionError).toHaveBeenCalledOnce();
        });

        scopedIt("passes the error on when the current-user request fails", async () => {
            mockUserStore.fetchCurrentUser.mockRejectedValue(new Error("offline"));
            const { objectForm } = await buildForm();

            await objectForm.submit();

            expect(toastMock.warning).not.toHaveBeenCalled();
            expect(objectForm.onSubmissionError).toHaveBeenCalledOnce();
        });

        scopedIt("passes the error on and warns when the router has no reauthenticate route", async () => {
            whoIs();
            routerHasRoute.mockReturnValue(false);
            const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
            const { objectForm } = await buildForm();

            await objectForm.submit();

            expect(warn).toHaveBeenCalledWith(expect.stringContaining("no `reauthenticate` route"));
            expect(objectForm.onSubmissionError).toHaveBeenCalledOnce();
            warn.mockRestore();
        });

        scopedIt("dismisses the prompt when the form moves to another record", async () => {
            whoIs();
            const { props, objectForm } = await buildForm();
            await objectForm.submit();
            expect(toastMock.dismiss).not.toHaveBeenCalled();

            props.model = "group";
            await flushPromises();

            expect(toastMock.dismiss).toHaveBeenCalledOnce();
        });
    });

    describe("onLookupValueChange after an update", () => {
        /**
         * An update form whose lookup field is `slug`. The update handler stores `savedObject` on the instance, as the
         * object instance stores a save's response. `onLookupValueChange` sets the instance's `pk`, as useViewUpdate
         * does.
         */
        const buildUpdateForm = ({ savedObject, isUpdate = true } = {}) => {
            const props = reactive({ app: "catalog", model: "product", verboseName: "product", redirectAfter: null });
            const formContext = {
                state: reactive({
                    anyModified: true,
                    anyError: false,
                    submittingValues: { slug: savedObject.slug },
                    errors: {},
                }),
                setAllTouched: vi.fn(),
                reset: vi.fn(),
            };
            const instanceObject = {
                state: reactive({
                    pkKey: "slug",
                    pk: isUpdate ? "old" : "",
                    object: {},
                    errored: false,
                    error: null,
                }),
                create: vi.fn(async () => {
                    instanceObject.state.object = { ...savedObject };
                }),
                update: vi.fn(async () => {
                    instanceObject.state.object = { ...savedObject };
                }),
                clearError: vi.fn(),
            };
            const onLookupValueChange = vi.fn((lookupValue) => {
                instanceObject.state.pk = lookupValue;
            });
            const objectForm = useObjectForm({ props, formContext, instanceObject, onLookupValueChange });
            return { objectForm, formContext, instanceObject, onLookupValueChange };
        };

        scopedIt(
            "passes the saved lookup value after the success hook, which still sees the requested one",
            async () => {
                const { objectForm, onLookupValueChange } = buildUpdateForm({ savedObject: { id: 7, slug: "new" } });
                const seenInHook = [];
                objectForm.onSubmissionSuccess = vi.fn(({ state }) => {
                    seenInHook.push({ pk: state.pk, followed: onLookupValueChange.mock.calls.length > 0 });
                });

                await objectForm.submit();

                expect(seenInHook).toEqual([{ pk: "old", followed: false }]);
                expect(onLookupValueChange).toHaveBeenCalledExactlyOnceWith("new");
            },
        );

        scopedIt("passes the saved lookup value as a string", async () => {
            const { objectForm, onLookupValueChange } = buildUpdateForm({ savedObject: { id: 7, slug: 12 } });
            objectForm.onSubmissionSuccess = vi.fn();

            await objectForm.submit();

            expect(onLookupValueChange).toHaveBeenCalledExactlyOnceWith("12");
        });

        scopedIt("passes the saved lookup value when the success hook throws", async () => {
            const { objectForm, onLookupValueChange } = buildUpdateForm({ savedObject: { id: 7, slug: "new" } });
            objectForm.onSubmissionSuccess = vi.fn(() => {
                throw new Error("hook failed");
            });

            await objectForm.submit();

            expect(onLookupValueChange).toHaveBeenCalledExactlyOnceWith("new");
        });

        scopedIt("is not called after an update that keeps the lookup value", async () => {
            const { objectForm, onLookupValueChange } = buildUpdateForm({ savedObject: { id: 7, slug: "old" } });
            objectForm.onSubmissionSuccess = vi.fn();

            await objectForm.submit();

            expect(onLookupValueChange).not.toHaveBeenCalled();
        });

        scopedIt("is not called after a create", async () => {
            const { objectForm, onLookupValueChange } = buildUpdateForm({
                savedObject: { id: 7, slug: "new" },
                isUpdate: false,
            });
            objectForm.onSubmissionSuccess = vi.fn();

            await objectForm.submit();

            expect(onLookupValueChange).not.toHaveBeenCalled();
        });

        scopedIt("keeps the form through the pk change to the saved lookup value", async () => {
            const { objectForm, formContext, instanceObject } = buildUpdateForm({
                savedObject: { id: 7, slug: "new" },
            });
            objectForm.onSubmissionSuccess = vi.fn();

            await objectForm.submit();
            await flushPromises();

            expect(instanceObject.state.pk).toBe("new");
            expect(formContext.reset).not.toHaveBeenCalled();
        });

        scopedIt("keeps the form when the success hook moves the pk to the saved lookup value", async () => {
            const { objectForm, formContext, instanceObject, onLookupValueChange } = buildUpdateForm({
                savedObject: { id: 7, slug: "new" },
            });
            // A hook that moves the key itself, as a parent that passes the view's pk can.
            objectForm.onSubmissionSuccess = vi.fn(async () => {
                instanceObject.state.pk = "new";
                await flushPromises();
            });

            await objectForm.submit();
            await flushPromises();

            expect(formContext.reset).not.toHaveBeenCalled();
            expect(onLookupValueChange).toHaveBeenCalledExactlyOnceWith("new");
        });

        scopedIt("resets the form when the pk later changes to another record", async () => {
            const { objectForm, formContext, instanceObject } = buildUpdateForm({
                savedObject: { id: 7, slug: "new" },
            });
            objectForm.onSubmissionSuccess = vi.fn();
            await objectForm.submit();
            await flushPromises();

            instanceObject.state.pk = "other";
            await flushPromises();

            expect(formContext.reset).toHaveBeenCalledOnce();
        });
    });

    scopedIt("defaultOnSubmitNotAnyModified shows toast and returns true", async () => {
        const result = await defaultOnSubmitNotAnyModified({ toast: toastMock });
        expect(result).toBe(true);
        expect(toastMock.info).toHaveBeenCalledWith("No Changes Detected", {
            description: "Please modify the fields before submitting.",
            duration: 15000,
        });
    });

    scopedIt("defaultOnSubmitAnyError ignores when only server errors", async () => {
        const formContext = {
            state: {
                anyIgnored: false,
                ignored: {},
                errors: { field: { server: "bad" } },
            },
        };
        const state = { firstErrorField: "field" };
        const result = await defaultOnSubmitAnyError({ state, formContext, toast: toastMock });
        expect(result).toBe(false);
        expect(toastMock.warning).not.toHaveBeenCalled();
    });

    scopedIt("defaultOnSubmitAnyError skips errors on a path submitted as null and its children", async () => {
        const formContext = {
            state: {
                anyIgnored: false,
                ignored: {},
                submittedAsNull: { contact: true },
                errors: { contact: { validate: "bad" }, "contact.note": { required: "missing" } },
            },
        };
        const state = { firstErrorField: "contact.note" };
        const result = await defaultOnSubmitAnyError({ state, formContext, toast: toastMock });
        expect(result).toBe(false);
        expect(toastMock.warning).not.toHaveBeenCalled();
    });

    scopedIt("defaultOnSubmissionSuccess pushes router", async () => {
        const state = reactive({
            redirectAfter: "list",
            verboseName: "model",
            app: "app",
            model: "model",
            pkKey: "id",
            object: { id: 1 },
        });
        await defaultOnSubmissionSuccess({
            isUpdate: false,
            state,
            toast: toastMock,
            router: { push: routerPush },
        });
        expect(toastMock.success).toHaveBeenCalled();
        expect(routerPush).toHaveBeenCalled();
    });

    describe("defaultOnSubmissionSuccess after an update that stays on the page", () => {
        const runUpdateSuccess = async ({
            requestedValue,
            savedValue,
            route,
            pkKey = "invoice_sage_id",
            redirectAfter = null,
        }) => {
            const state = reactive({
                redirectAfter,
                verboseName: "invoice",
                app: "billing",
                model: "invoice",
                pkKey,
                pk: requestedValue,
                object: { id: 5, [pkKey]: savedValue },
            });
            const router = {
                push: routerPush,
                replace: vi.fn().mockResolvedValue(undefined),
                currentRoute: ref(route),
            };
            await defaultOnSubmissionSuccess({ isUpdate: true, state, toast: toastMock, router });
            return router;
        };
        const detailRoute = (pk) => ({
            name: DETAIL_VIEW_CRUD_NAME,
            params: { app: "billing", model: "invoice", action: "update", pk },
            query: { tab: "lines" },
        });

        scopedIt("moves a detail route to the saved lookup value when the save changed it", async () => {
            const router = await runUpdateSuccess({
                requestedValue: "SAGE-1",
                savedValue: "SAGE-2",
                route: detailRoute("SAGE-1"),
            });
            expect(router.replace).toHaveBeenCalledWith({
                name: DETAIL_VIEW_CRUD_NAME,
                params: { ...detailRoute("SAGE-1").params, pk: "SAGE-2" },
                query: { tab: "lines" },
                hash: undefined,
            });
            expect(routerPush).not.toHaveBeenCalled();
        });

        scopedIt(
            "moves a detail route to the saved lookup value when a function returns an unknown value",
            async () => {
                const logSpy = vi.spyOn(console, "error").mockImplementation(() => {});
                const router = await runUpdateSuccess({
                    requestedValue: "SAGE-1",
                    savedValue: "SAGE-2",
                    route: detailRoute("SAGE-1"),
                    redirectAfter: () => "/invoices",
                });
                expect(toastMock.error).toHaveBeenCalledOnce();
                expect(router.replace).toHaveBeenCalledWith({
                    name: DETAIL_VIEW_CRUD_NAME,
                    params: { ...detailRoute("SAGE-1").params, pk: "SAGE-2" },
                    query: { tab: "lines" },
                    hash: undefined,
                });
                expect(routerPush).not.toHaveBeenCalled();
                logSpy.mockRestore();
            },
        );

        scopedIt("percent-encodes a saved lookup value in the new URL", async () => {
            const { createMemoryHistory, createRouter } = await vi.importActual("vue-router");
            const router = createRouter({
                history: createMemoryHistory(),
                routes: [{ path: "/:app/:model/:action/:pk", name: DETAIL_VIEW_CRUD_NAME, component: {} }],
            });
            await router.push("/billing/invoice/update/SAGE-1?tab=lines#totals");
            const state = reactive({
                redirectAfter: null,
                verboseName: "invoice",
                app: "billing",
                model: "invoice",
                pkKey: "invoice_sage_id",
                pk: "SAGE-1",
                object: { id: 5, invoice_sage_id: "SAGE 2?#%" },
            });

            await defaultOnSubmissionSuccess({ isUpdate: true, state, toast: toastMock, router });

            expect(router.currentRoute.value.fullPath).toBe(
                "/billing/invoice/update/SAGE%202%3F%23%25?tab=lines#totals",
            );
            expect(router.currentRoute.value.params.pk).toBe("SAGE 2?#%");
        });

        scopedIt("keeps the route when the lookup value is unchanged", async () => {
            const router = await runUpdateSuccess({
                requestedValue: "SAGE-1",
                savedValue: "SAGE-1",
                route: detailRoute("SAGE-1"),
            });
            expect(router.replace).not.toHaveBeenCalled();
        });

        scopedIt("keeps the route of a composite key that the row spells differently", async () => {
            const router = await runUpdateSuccess({
                requestedValue: "[1, 42]",
                savedValue: '["1", "42"]',
                route: detailRoute("[1, 42]"),
                pkKey: "pk",
            });
            expect(router.replace).not.toHaveBeenCalled();
        });

        scopedIt("keeps a route that names a different object", async () => {
            const router = await runUpdateSuccess({
                requestedValue: "SAGE-1",
                savedValue: "SAGE-2",
                route: detailRoute("SAGE-9"),
            });
            expect(router.replace).not.toHaveBeenCalled();
        });

        scopedIt("keeps a detail route of another model that names the same lookup value", async () => {
            const route = detailRoute("SAGE-1");
            const router = await runUpdateSuccess({
                requestedValue: "SAGE-1",
                savedValue: "SAGE-2",
                route: { ...route, params: { ...route.params, model: "payment" } },
            });
            expect(router.replace).not.toHaveBeenCalled();
        });

        scopedIt("keeps a route that is not a detail route", async () => {
            const router = await runUpdateSuccess({
                requestedValue: "SAGE-1",
                savedValue: "SAGE-2",
                route: { name: "dashboard", params: {}, query: {} },
            });
            expect(router.replace).not.toHaveBeenCalled();
        });
    });

    scopedIt("submit calls create and success path", async () => {
        const props = reactive({
            app: "app",
            model: "model",
            verboseName: "model",
            redirectAfter: "list",
            firstErrorField: "name",
        });
        const formContext = {
            state: reactive({
                anyModified: true,
                anyError: false,
                submittingValues: { name: "test" },
                errors: {},
                anyIgnored: false,
                ignored: {},
            }),
            setAllTouched: vi.fn(),
            handleServerFormValidationError: vi.fn(),
        };
        const instanceObject = {
            state: reactive({
                pkKey: "id",
                pk: "",
                object: {},
                errored: false,
                error: null,
            }),
            create: vi.fn().mockResolvedValue(),
            update: vi.fn().mockResolvedValue(),
            clearError: vi.fn(),
        };
        const { state, submit } = useObjectForm({ props, formContext, instanceObject });
        await submit();
        await flushPromises();
        expect(formContext.setAllTouched).toHaveBeenCalled();
        expect(instanceObject.create).toHaveBeenCalledWith({ object: { name: "test" } });
        expect(mockLoadingError.setLoading).toHaveBeenCalled();
        expect(mockLoadingError.clearLoading).toHaveBeenCalled();
        expect(state.submitErrored).toBe(false);
        expect(routerPush).toHaveBeenCalled();
    });

    describe("defaultOnSubmissionError scroll target", () => {
        afterEach(() => {
            document.body.innerHTML = "";
        });

        const addAnchor = (name) => {
            const anchor = document.createElement("a");
            anchor.setAttribute("name", name);
            anchor.scrollIntoView = vi.fn();
            document.body.appendChild(anchor);
            return anchor;
        };

        const runSubmissionError = async ({ errors, firstErrorField, showsErrors = {} }) => {
            const formContext = {
                state: reactive({ errors: {}, showsErrors }),
                handleServerFormValidationError: vi.fn(),
                isErrorShownInPlace: (path) => path === NON_FIELD_ERRORS_KEY || !!showsErrors[path],
            };
            const error = new ServerFeedbackError("Save failed", { errors });
            const handled = await defaultOnSubmissionError({
                state: { firstErrorField },
                error,
                formContext,
                toast: toastMock,
            });
            expect(handled).toBe(true);
            return toastMock.warning.mock.calls.at(-1);
        };

        scopedIt("scrolls to the first error when a rendered field shows it", async () => {
            const fieldAnchor = addAnchor("email");
            const summaryAnchor = addAnchor(VALIDATION_SUMMARY_ANCHOR);
            const [title, options] = await runSubmissionError({
                errors: { email: ["Enter a valid email address."] },
                firstErrorField: "email",
                showsErrors: { email: true },
            });
            expect(title).toBe("Save Validation Failed");
            expect(options.description).toBe(
                "Please review the new error displayed. You have been scrolled to the first error.",
            );
            expect(fieldAnchor.scrollIntoView).toHaveBeenCalled();
            expect(summaryAnchor.scrollIntoView).not.toHaveBeenCalled();
        });

        scopedIt("scrolls to the non-field error alert when the first error is a non-field error", async () => {
            const nonFieldAnchor = addAnchor(NON_FIELD_ERRORS_KEY);
            const [, options] = await runSubmissionError({
                errors: { [NON_FIELD_ERRORS_KEY]: ["These dates overlap."] },
                firstErrorField: NON_FIELD_ERRORS_KEY,
            });
            expect(options.description).toBe(
                "Please review the new error displayed. You have been scrolled to the first error.",
            );
            expect(nonFieldAnchor.scrollIntoView).toHaveBeenCalled();
        });

        scopedIt("scrolls to the summary when no displayed field has the error", async () => {
            const summaryAnchor = addAnchor(VALIDATION_SUMMARY_ANCHOR);
            const [, options] = await runSubmissionError({
                errors: { owner: ["This field is required."], code: ["Too long."] },
                firstErrorField: null,
            });
            expect(options.description).toBe("Please review the errors listed at the top of the form.");
            expect(options.description).not.toMatch(/scrolled/);
            expect(summaryAnchor.scrollIntoView).toHaveBeenCalled();
        });

        scopedIt("scrolls to the summary when the first error's field does not show it", async () => {
            const fieldAnchor = addAnchor("rows[2].q");
            const summaryAnchor = addAnchor(VALIDATION_SUMMARY_ANCHOR);
            const [, options] = await runSubmissionError({
                errors: { "rows[2].q": ["Enter a whole number."] },
                firstErrorField: "rows[2].q",
                showsErrors: { "rows[2].q": false },
            });
            expect(options.description).toBe("Please review the error listed at the top of the form.");
            expect(fieldAnchor.scrollIntoView).not.toHaveBeenCalled();
            expect(summaryAnchor.scrollIntoView).toHaveBeenCalled();
        });

        scopedIt("claims no scroll when the page has neither anchor", async () => {
            const [, options] = await runSubmissionError({
                errors: { owner: ["This field is required."] },
                firstErrorField: "owner",
                showsErrors: { owner: true },
            });
            expect(options.description).toBe("Please review the new error displayed.");
        });
    });

    describe("submit body", () => {
        const buildSubmit = (pk, submitFields = ["name"], { pkKey = "id", submittingValues, ...extraProps } = {}) => {
            const props = reactive({
                app: "app",
                model: "model",
                verboseName: "model",
                redirectAfter: null,
                submitFields,
                ...extraProps,
            });
            const formContext = {
                state: reactive({
                    anyModified: true,
                    anyError: false,
                    submittingValues: submittingValues ?? { id: "9", name: "test", notes: "packed" },
                    errors: {},
                    anyIgnored: false,
                    ignored: {},
                }),
                setAllTouched: vi.fn(),
                handleServerFormValidationError: vi.fn(),
            };
            const instanceObject = {
                state: reactive({
                    pkKey,
                    pk,
                    // A submit instance holds no object until its first save returns one.
                    object: {},
                    errored: false,
                    error: null,
                }),
                create: vi.fn().mockResolvedValue(),
                update: vi.fn().mockResolvedValue(),
                clearError: vi.fn(),
            };
            const { submit } = useObjectForm({ props, formContext, instanceObject });
            return { instanceObject, submit };
        };

        scopedIt("limits a create body to submitFields", async () => {
            const { instanceObject, submit } = buildSubmit("");
            await submit();
            await flushPromises();
            expect(instanceObject.create).toHaveBeenCalledWith({ object: { name: "test" } });
        });

        scopedIt("adds the primary key to an update body under primaryKeyField", async () => {
            const { instanceObject, submit } = buildSubmit("7", ["name"], { primaryKeyField: "id", primaryKey: 7 });
            await submit();
            await flushPromises();
            expect(instanceObject.update).toHaveBeenCalledWith({ object: { name: "test", id: 7 }, pk: "7" });
        });

        scopedIt("keeps the passed primary key when submitFields names a different form value", async () => {
            const { instanceObject, submit } = buildSubmit("7", ["id", "name"], {
                primaryKeyField: "id",
                primaryKey: 7,
            });
            await submit();
            await flushPromises();
            expect(instanceObject.update).toHaveBeenCalledWith({ object: { name: "test", id: 7 }, pk: "7" });
        });

        scopedIt("sends only the form values when the caller passes no primary key", async () => {
            const { instanceObject, submit } = buildSubmit("SAGE-1", ["sage_id", "name"], {
                pkKey: "sage_id",
                submittingValues: { sage_id: "SAGE-9", name: "test" },
            });
            await submit();
            await flushPromises();
            // The route value stays out of the body, so the edited lookup value is saved.
            expect(instanceObject.update).toHaveBeenCalledWith({
                object: { sage_id: "SAGE-9", name: "test" },
                pk: "SAGE-1",
            });
        });

        scopedIt("sends the route's lookup value as the URL value and the primary key in the body", async () => {
            const { instanceObject, submit } = buildSubmit("SAGE-1", ["sage_id", "name"], {
                pkKey: "sage_id",
                primaryKeyField: "id",
                primaryKey: 7,
                submittingValues: { sage_id: "SAGE-9", name: "test" },
            });
            await submit();
            await flushPromises();
            // The edited lookup value stays in the body, so the save stores it.
            expect(instanceObject.update).toHaveBeenCalledWith({
                object: { sage_id: "SAGE-9", name: "test", id: 7 },
                pk: "SAGE-1",
            });
        });
    });

    describe("redirect after a save", () => {
        const savedObject = { id: 5, title: "Maintenance" };
        const buildSave = (pk, redirectAfter) => {
            const props = reactive({ app: "app", model: "notice", verboseName: "notice", redirectAfter });
            const formContext = {
                state: reactive({
                    anyModified: true,
                    anyError: false,
                    submittingValues: { title: "Maintenance" },
                    errors: {},
                    anyIgnored: false,
                    ignored: {},
                }),
                setAllTouched: vi.fn(),
                handleServerFormValidationError: vi.fn(),
            };
            const instanceObject = {
                state: reactive({ pkKey: "id", pk, object: savedObject, errored: false, error: null }),
                create: vi.fn().mockResolvedValue(),
                update: vi.fn().mockResolvedValue(),
                clearError: vi.fn(),
            };
            return useObjectForm({ props, formContext, instanceObject });
        };
        const saves = [
            { label: "create", pk: "", isUpdate: false, title: "Notice successfully created" },
            { label: "update", pk: "5", isUpdate: true, title: "Notice successfully updated" },
        ];

        for (const { label, pk, isUpdate, title } of saves) {
            describe(`after a ${label}`, () => {
                scopedIt("pushes a route location object as given, with no toast description", async () => {
                    const location = { name: "notice-page", query: { tab: "current" } };
                    await buildSave(pk, location).submit();
                    expect(toastMock.success).toHaveBeenCalledWith(title, { description: "", duration: 15000 });
                    expect(routerPush).toHaveBeenCalledExactlyOnceWith(location);
                });

                scopedIt("pushes the location that a function returns, with no toast description", async () => {
                    const redirectAfter = vi.fn(() => ({ path: "/notices" }));
                    await buildSave(pk, redirectAfter).submit();
                    expect(redirectAfter).toHaveBeenCalledExactlyOnceWith(savedObject, { isUpdate });
                    expect(toastMock.success).toHaveBeenCalledWith(title, { description: "", duration: 15000 });
                    expect(routerPush).toHaveBeenCalledExactlyOnceWith({ path: "/notices" });
                });

                scopedIt("awaits an async function before it shows the toast and pushes", async () => {
                    let resolveLocation;
                    const redirectAfter = vi.fn(
                        () =>
                            new Promise((resolve) => {
                                resolveLocation = resolve;
                            }),
                    );
                    const saved = buildSave(pk, redirectAfter).submit();
                    await flushPromises();
                    expect(redirectAfter).toHaveBeenCalledOnce();
                    expect(toastMock.success).not.toHaveBeenCalled();
                    expect(routerPush).not.toHaveBeenCalled();
                    resolveLocation({ name: "notice-page" });
                    await saved;
                    expect(toastMock.success).toHaveBeenCalledWith(title, { description: "", duration: 15000 });
                    expect(routerPush).toHaveBeenCalledExactlyOnceWith({ name: "notice-page" });
                });

                scopedIt("stays on the page when a function returns null", async () => {
                    await buildSave(pk, () => null).submit();
                    expect(mockLoadingError.setError).not.toHaveBeenCalled();
                    expect(toastMock.success).toHaveBeenCalledWith(title, { description: "", duration: 15000 });
                    expect(routerPush).not.toHaveBeenCalled();
                });

                scopedIt("stays on the page when an async function resolves to null", async () => {
                    await buildSave(pk, async () => null).submit();
                    expect(mockLoadingError.setError).not.toHaveBeenCalled();
                    expect(toastMock.success).toHaveBeenCalledWith(title, { description: "", duration: 15000 });
                    expect(routerPush).not.toHaveBeenCalled();
                });

                const unknownResults = [
                    { case: "a path string", redirectAfter: () => "/notices", named: '"/notices"', value: "/notices" },
                    { case: "no value", redirectAfter: () => {}, named: "undefined", value: undefined },
                    { case: "an array", redirectAfter: async () => ["list"], named: "an array", value: ["list"] },
                ];
                for (const { case: returned, redirectAfter, named, value } of unknownResults) {
                    scopedIt(
                        `saves, stays on the page, and reports an error when a function returns ${returned}`,
                        async () => {
                            const logSpy = vi.spyOn(console, "error").mockImplementation(() => {});
                            await buildSave(pk, redirectAfter).submit();
                            const message =
                                `The redirectAfter function returned ${named}. ` +
                                'It must return "list", "read", "update", a route location object, or null.';
                            expect(mockLoadingError.setError).not.toHaveBeenCalled();
                            expect(toastMock.success).toHaveBeenCalledWith(title, { description: "", duration: 15000 });
                            expect(toastMock.error).toHaveBeenCalledExactlyOnceWith("Unknown Redirect", {
                                description: message,
                                duration: 15000,
                            });
                            expect(logSpy).toHaveBeenCalledExactlyOnceWith(`useObjectForm: ${message}`, value);
                            expect(routerPush).not.toHaveBeenCalled();
                            logSpy.mockRestore();
                        },
                    );
                }
            });
        }

        describe("named views", () => {
            scopedIt("opens the model's list view for list", async () => {
                await buildSave("5", "list").submit();
                expect(toastMock.success).toHaveBeenCalledWith("Notice successfully updated", {
                    description: "Returning to the list view.",
                    duration: 15000,
                });
                expect(routerPush).toHaveBeenCalledExactlyOnceWith({
                    name: "actionrouter.listview",
                    params: { app: "app", model: "notice", action: "list" },
                });
            });

            scopedIt("opens the saved object's read view for read", async () => {
                await buildSave("5", "read").submit();
                expect(toastMock.success).toHaveBeenCalledWith("Notice successfully updated", {
                    description: "Redirecting to read view.",
                    duration: 15000,
                });
                expect(routerPush).toHaveBeenCalledExactlyOnceWith({
                    name: "actionrouter.detailview",
                    params: { app: "app", model: "notice", action: "read", pk: 5 },
                });
            });

            scopedIt("opens the saved object's update view for update", async () => {
                await buildSave("", "update").submit();
                expect(toastMock.success).toHaveBeenCalledWith("Notice successfully created", {
                    description: "Redirecting to update view.",
                    duration: 15000,
                });
                expect(routerPush).toHaveBeenCalledExactlyOnceWith({
                    name: "actionrouter.detailview",
                    params: { app: "app", model: "notice", action: "update", pk: 5 },
                });
            });

            scopedIt("stays on the page for null", async () => {
                await buildSave("5", null).submit();
                expect(mockLoadingError.setError).not.toHaveBeenCalled();
                expect(toastMock.success).toHaveBeenCalledWith("Notice successfully updated", {
                    description: "",
                    duration: 15000,
                });
                expect(routerPush).not.toHaveBeenCalled();
            });
        });
    });

    scopedIt("submit ingests custom server feedback errors from adapter overrides", async () => {
        class CustomServerFeedbackError extends ServerFeedbackError {
            constructor() {
                super("Custom validation failed", { errors: { name: ["Use a different name."] } });
                this.name = "CustomServerFeedbackError";
            }
        }

        const props = reactive({
            app: "app",
            model: "model",
            verboseName: "model",
            redirectAfter: "list",
            firstErrorField: "name",
        });
        const formContext = {
            state: reactive({
                anyModified: true,
                anyError: false,
                submittingValues: { name: "test" },
                errors: {},
                anyIgnored: false,
                ignored: {},
            }),
            setAllTouched: vi.fn(),
            handleServerFormValidationError: vi.fn((error) => {
                for (const [name, message] of Object.entries(error.errors)) {
                    formContext.state.errors[name] = { server: message };
                }
            }),
            isErrorShownInPlace: vi.fn(() => false),
        };
        const error = new CustomServerFeedbackError();
        const instanceObject = {
            state: reactive({
                pkKey: "id",
                pk: "",
                object: {},
                errored: false,
                error: null,
            }),
            create: vi.fn(() => {
                instanceObject.state.errored = true;
                instanceObject.state.error = error;
                return Promise.resolve();
            }),
            update: vi.fn().mockResolvedValue(),
            clearError: vi.fn(() => {
                instanceObject.state.errored = false;
                instanceObject.state.error = null;
            }),
        };
        const { state, submit } = useObjectForm({ props, formContext, instanceObject });

        await submit();
        await flushPromises();

        expect(formContext.handleServerFormValidationError).toHaveBeenCalledWith(error);
        expect(formContext.state.errors).toEqual({ name: { server: ["Use a different name."] } });
        expect(toastMock.warning).toHaveBeenCalledWith("Save Validation Failed", {
            // The page renders no anchor for the field, so the toast does not claim a scroll.
            description: "Please review the new error displayed.",
            duration: 15000,
        });
        expect(instanceObject.clearError).toHaveBeenCalled();
        expect(state.submitErrored).toBe(true);
        expect(routerPush).not.toHaveBeenCalled();
        // A recognized, ingested error must not also become the form's generic visible error.
        expect(mockLoadingError.setError).not.toHaveBeenCalled();
    });

    scopedIt("clears the submission's error before the submission-error hook runs", async () => {
        // While the instance holds the error, the view's ErrorDisplay renders it above the form. A hook that scrolls
        // to the first error would measure that layout.
        const props = reactive({ app: "app", model: "model", verboseName: "model", redirectAfter: "list" });
        const formContext = {
            state: reactive({
                anyModified: true,
                anyError: false,
                submittingValues: { name: "" },
                errors: {},
                anyIgnored: false,
                ignored: {},
            }),
            setAllTouched: vi.fn(),
            handleServerFormValidationError: vi.fn(),
        };
        const error = new FormValidationError({ name: ["Required."] });
        const instanceObject = {
            state: reactive({ pkKey: "id", pk: "", object: {}, errored: false, error: null }),
            create: vi.fn(() => {
                instanceObject.state.errored = true;
                instanceObject.state.error = error;
                return Promise.resolve();
            }),
            update: vi.fn().mockResolvedValue(),
            clearError: vi.fn(() => {
                instanceObject.state.errored = false;
                instanceObject.state.error = null;
            }),
        };
        const objectForm = useObjectForm({ props, formContext, instanceObject });
        let errorDuringHook;
        objectForm.onSubmissionError = vi.fn(async ({ error: received }) => {
            errorDuringHook = instanceObject.state.error;
            expect(received).toBe(error);
            return true;
        });

        await objectForm.submit();
        await flushPromises();

        expect(objectForm.onSubmissionError).toHaveBeenCalled();
        expect(errorDuringHook).toBe(null);
        expect(mockLoadingError.setError).not.toHaveBeenCalled();
    });

    scopedIt(
        "submit surfaces an error the submission hook does not recognize (e.g. a 403) as the form's visible error",
        async () => {
            class PermissionDeniedError extends Error {
                constructor() {
                    super("Failed to update object: 403 Forbidden");
                    this.name = "FetchError";
                    this.responseData = { detail: "You do not have permission to perform this action." };
                }
            }

            const props = reactive({
                app: "app",
                model: "model",
                verboseName: "model",
                redirectAfter: "list",
                firstErrorField: "name",
            });
            const formContext = {
                state: reactive({
                    anyModified: true,
                    anyError: false,
                    submittingValues: { name: "test" },
                    errors: {},
                    anyIgnored: false,
                    ignored: {},
                }),
                setAllTouched: vi.fn(),
                handleServerFormValidationError: vi.fn(),
            };
            const error = new PermissionDeniedError();
            const instanceObject = {
                state: reactive({
                    pkKey: "id",
                    pk: "7",
                    object: { id: "7" },
                    errored: false,
                    error: null,
                }),
                create: vi.fn().mockResolvedValue(),
                update: vi.fn(() => {
                    instanceObject.state.errored = true;
                    instanceObject.state.error = error;
                    return Promise.resolve();
                }),
                clearError: vi.fn(() => {
                    instanceObject.state.errored = false;
                    instanceObject.state.error = null;
                }),
            };
            const { state, submit } = useObjectForm({ props, formContext, instanceObject });

            await submit();
            await flushPromises();

            // Not a recognized form error: the default hook leaves it unhandled.
            expect(formContext.handleServerFormValidationError).not.toHaveBeenCalled();
            expect(toastMock.warning).not.toHaveBeenCalled();
            // Retains the submit instance's clean slate for the next attempt...
            expect(instanceObject.clearError).toHaveBeenCalled();
            // ...but the failure still reaches the form's own visible error state.
            expect(mockLoadingError.setError).toHaveBeenCalledWith(error);
            expect(state.submitErrored).toBe(true);
            expect(routerPush).not.toHaveBeenCalled();
        },
    );

    const buildConfirmationScenario = () => {
        const props = reactive({
            app: "app",
            model: "model",
            verboseName: "model",
            redirectAfter: "list",
            firstErrorField: "name",
        });
        const formContext = {
            state: reactive({
                anyModified: true,
                anyError: false,
                submittingValues: { name: "test" },
                errors: {},
                anyIgnored: false,
                ignored: {},
            }),
            setAllTouched: vi.fn(),
            handleServerFormValidationError: vi.fn(),
            clearServerErrors: vi.fn(),
        };
        const confirmationError = new ConfirmationRequiredError(
            { confirmation_required: true, digest: "d1", warnings: { count: ["unusual"] } },
            {},
        );
        const instanceObject = {
            state: reactive({ pkKey: "id", pk: "", object: {}, errored: false, error: null }),
            create: vi.fn(({ acknowledgeWarnings }) => {
                if (acknowledgeWarnings) {
                    instanceObject.state.errored = false;
                    instanceObject.state.error = null;
                } else {
                    instanceObject.state.errored = true;
                    instanceObject.state.error = confirmationError;
                }
                return Promise.resolve();
            }),
            update: vi.fn().mockResolvedValue(),
            clearError: vi.fn(() => {
                instanceObject.state.errored = false;
                instanceObject.state.error = null;
            }),
        };
        return { props, formContext, instanceObject, confirmationError };
    };

    scopedIt("submit opens confirmation on 409 and retries with the digest when confirmed", async () => {
        const { props, formContext, instanceObject } = buildConfirmationScenario();
        const objectForm = useObjectForm({ props, formContext, instanceObject });
        objectForm.confirmation.register();

        const submitPromise = objectForm.submit();
        await flushPromises();

        // Warnings surfaced and the dialog is open, awaiting the user.
        expect(formContext.handleServerFormValidationError).toHaveBeenCalled();
        expect(objectForm.confirmation.open).toBe(true);
        expect(objectForm.confirmation.messages).toEqual({ count: ["unusual"] });
        expect(objectForm.confirmation.bulk).toBe(false);
        expect(instanceObject.create).toHaveBeenCalledTimes(1);

        objectForm.confirmation.confirm();
        await flushPromises();
        await submitPromise;

        // Retried once, acknowledging the warnings, then succeeded.
        expect(instanceObject.create).toHaveBeenCalledTimes(2);
        expect(instanceObject.create).toHaveBeenLastCalledWith({ object: { name: "test" }, acknowledgeWarnings: "d1" });
        expect(objectForm.confirmation.open).toBe(false);
        expect(objectForm.state.submitErrored).toBe(false);
        expect(routerPush).toHaveBeenCalled();
        // The warnings already rendered into the form via the confirmation dialog; no duplicate
        // generic error should also appear.
        expect(mockLoadingError.setError).not.toHaveBeenCalled();
    });

    scopedIt("submit leaves the form unsaved when confirmation is cancelled", async () => {
        const { props, formContext, instanceObject } = buildConfirmationScenario();
        const objectForm = useObjectForm({ props, formContext, instanceObject });
        objectForm.confirmation.register();

        const submitPromise = objectForm.submit();
        await flushPromises();
        expect(objectForm.confirmation.open).toBe(true);

        objectForm.confirmation.cancel();
        await flushPromises();
        await submitPromise;

        // No retry, no success redirect, form marked as not saved.
        expect(instanceObject.create).toHaveBeenCalledTimes(1);
        expect(objectForm.confirmation.open).toBe(false);
        expect(objectForm.state.submitErrored).toBe(true);
        expect(routerPush).not.toHaveBeenCalled();
        // The warnings stay visible in the dialog/form; no duplicate generic error should appear.
        expect(mockLoadingError.setError).not.toHaveBeenCalled();
    });

    scopedIt("fails closed when a 409 arrives with no confirmation consumer registered", async () => {
        const { props, formContext, instanceObject } = buildConfirmationScenario();
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const objectForm = useObjectForm({ props, formContext, instanceObject });

        // Settles instead of wedging: treated as a cancel, with a console pointer at the missing dialog.
        await objectForm.submit();
        await flushPromises();

        expect(instanceObject.create).toHaveBeenCalledTimes(1);
        expect(objectForm.confirmation.open).toBe(false);
        expect(objectForm.state.submitErrored).toBe(true);
        expect(mockLoadingError.clearLoading).toHaveBeenCalled();
        expect(routerPush).not.toHaveBeenCalled();
        expect(warnSpy).toHaveBeenCalledTimes(1);
        expect(warnSpy.mock.calls[0][0]).toContain("FormConfirmDialog");
        // The warnings still render on the form, and the set is recorded for the next round's clearing.
        expect(formContext.handleServerFormValidationError).toHaveBeenCalled();
        expect(objectForm.confirmation.messages).toEqual({ count: ["unusual"] });
        // No duplicate generic error alongside the warnings already rendered on the form.
        expect(mockLoadingError.setError).not.toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    scopedIt("fails closed again once the last consumer unregisters", async () => {
        const { props, formContext, instanceObject } = buildConfirmationScenario();
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const objectForm = useObjectForm({ props, formContext, instanceObject });
        objectForm.confirmation.register();
        objectForm.confirmation.unregister();

        await objectForm.submit();
        await flushPromises();

        expect(objectForm.confirmation.open).toBe(false);
        expect(objectForm.state.submitErrored).toBe(true);
        expect(warnSpy).toHaveBeenCalledTimes(1);
        // Same "fails closed" treatment as above: no duplicate generic error.
        expect(mockLoadingError.setError).not.toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    scopedIt("does not enter the confirmation loop when a 409 carries no digest", async () => {
        const { props, formContext } = buildConfirmationScenario();
        const noDigestError = new ConfirmationRequiredError(
            { confirmation_required: true, warnings: { count: ["unusual"] } },
            {},
        );
        const instanceObject = {
            state: reactive({ pkKey: "id", pk: "", object: {}, errored: false, error: null }),
            create: vi.fn(() => {
                instanceObject.state.errored = true;
                instanceObject.state.error = noDigestError;
                return Promise.resolve();
            }),
            update: vi.fn().mockResolvedValue(),
            clearError: vi.fn(),
        };
        const objectForm = useObjectForm({ props, formContext, instanceObject });

        await objectForm.submit();
        await flushPromises();

        // Falls through to the error path instead of prompting/retrying forever.
        expect(instanceObject.create).toHaveBeenCalledTimes(1);
        expect(objectForm.confirmation.open).toBe(false);
        expect(objectForm.state.submitErrored).toBe(true);
        expect(formContext.handleServerFormValidationError).not.toHaveBeenCalled();
        expect(routerPush).not.toHaveBeenCalled();
        // No dialog and no field messages render for this fallthrough case, so it must reach the
        // form's generic visible error like any other unhandled submission failure.
        expect(mockLoadingError.setError).toHaveBeenCalledWith(noDigestError);
    });

    scopedIt("clears the previous round's warnings when a re-prompt carries a changed set", async () => {
        const { props, formContext } = buildConfirmationScenario();
        const round1 = new ConfirmationRequiredError(
            { confirmation_required: true, digest: "d1", warnings: { count: ["round one"] } },
            {},
        );
        const round2 = new ConfirmationRequiredError(
            { confirmation_required: true, digest: "d2", warnings: { name: ["round two"] } },
            {},
        );
        const instanceObject = {
            state: reactive({ pkKey: "id", pk: "", object: {}, errored: false, error: null }),
            create: vi.fn(({ acknowledgeWarnings }) => {
                if (acknowledgeWarnings === "d1") {
                    instanceObject.state.errored = true;
                    instanceObject.state.error = round2;
                } else if (acknowledgeWarnings === "d2") {
                    instanceObject.state.errored = false;
                    instanceObject.state.error = null;
                } else {
                    instanceObject.state.errored = true;
                    instanceObject.state.error = round1;
                }
                return Promise.resolve();
            }),
            update: vi.fn().mockResolvedValue(),
            clearError: vi.fn(() => {
                instanceObject.state.errored = false;
                instanceObject.state.error = null;
            }),
        };
        const objectForm = useObjectForm({ props, formContext, instanceObject });
        objectForm.confirmation.register();

        const submitPromise = objectForm.submit();
        await flushPromises();
        expect(objectForm.confirmation.messages).toEqual({ count: ["round one"] });

        objectForm.confirmation.confirm();
        await flushPromises();
        // Re-prompted with the new set; the previous round's field was cleared first.
        expect(formContext.clearServerErrors).toHaveBeenCalledWith("count");
        expect(objectForm.confirmation.messages).toEqual({ name: ["round two"] });

        objectForm.confirmation.confirm();
        await flushPromises();
        await submitPromise;

        expect(instanceObject.create).toHaveBeenCalledTimes(3);
        expect(routerPush).toHaveBeenCalled();
        // Both rounds of warnings rendered into the form; no duplicate generic error alongside them.
        expect(mockLoadingError.setError).not.toHaveBeenCalled();
    });
    describe("server feedback for list rows", () => {
        const rows = () => [
            { id: 1, q: "a" },
            { id: 2, q: "b" },
            { id: 3, q: "c" },
            { id: 4, q: "d" },
        ];
        const props = (submitFields) =>
            reactive({ app: "app", model: "model", verboseName: "model", redirectAfter: "list", submitFields });

        // A real form whose update answers with each response in turn. The update records each body it sends.
        // Each function in `duringSave` runs while the matching update request is in flight, as a user action would.
        const buildRowsScenario = async (responses, { initialValues, duringSave = [], submitFields } = {}) => {
            const { useForm } = await import("@vueda/use/useForm.js");
            const current = {};
            const instanceObject = {
                state: reactive({ pkKey: "id", pk: 7, object: {}, errored: false, error: null }),
                create: vi.fn().mockResolvedValue(),
                update: vi.fn(() => {
                    duringSave.shift()?.(current.form);
                    const error = responses.shift() ?? null;
                    instanceObject.state.errored = !!error;
                    instanceObject.state.error = error;
                    return Promise.resolve();
                }),
                clearError: vi.fn(() => {
                    instanceObject.state.errored = false;
                    instanceObject.state.error = null;
                }),
            };
            const { formContext, objectForm } = await withSetup(() => {
                const formContext = useForm(reactive({ initialValues: initialValues ?? { name: "n", rows: rows() } }));
                return {
                    formContext,
                    objectForm: useObjectForm({ props: props(submitFields), formContext, instanceObject }),
                };
            });
            current.form = formContext;
            // No field components register here, so the form tracks no modified fields. Let the save proceed.
            objectForm.onSubmitNotAnyModified = async () => false;
            return { formContext, objectForm, instanceObject };
        };

        scopedIt("holds the saved rows after a save succeeds, until the next submission starts", async () => {
            const { formContext, objectForm } = await buildRowsScenario([
                new FormValidationError({ name: ["bad"] }),
                null,
                new FormValidationError({ name: ["bad"] }),
            ]);
            formContext.ignore("rows[0]");

            await objectForm.submit();
            expect(objectForm.savedRows).toBeNull();

            formContext.clearServerErrors("name");
            await objectForm.submit();
            formContext.updateValue("rows", rows().slice(1));
            expect(objectForm.savedRows.toSavedPath("rows[2].q")).toBe("rows[1].q");

            const nextSubmission = objectForm.submit();
            expect(objectForm.savedRows).toBeNull();
            await nextSubmission;
            expect(objectForm.savedRows).toBeNull();
        });

        scopedIt("shows a 400 error on the displayed row below a marked row", async () => {
            const { formContext, objectForm, instanceObject } = await buildRowsScenario([
                new FormValidationError({ rows: [{}, { q: ["bad"] }] }),
            ]);
            formContext.ignore("rows[0]");

            await objectForm.submit();

            expect(instanceObject.update.mock.calls[0][0].object.rows.map((row) => row.id)).toEqual([2, 3, 4]);
            expect(Object.keys(formContext.state.errors)).toEqual(["rows[2].q"]);
            expect(formContext.state.errors["rows[2].q"].server).toEqual(["bad"]);
        });

        scopedIt("shows a 400 error keyed by row index on the displayed row below a marked row", async () => {
            const { formContext, objectForm } = await buildRowsScenario([
                new FormValidationError({ rows: { 1: { q: ["bad"] } } }),
            ]);
            formContext.ignore("rows[0]");

            await objectForm.submit();

            expect(Object.keys(formContext.state.errors)).toEqual(["rows[2].q"]);
            expect(formContext.state.errors["rows[2].q"].server).toEqual(["bad"]);
        });

        scopedIt("passes a 400 error keyed by row index to the error hook with a bracketed index", async () => {
            const { objectForm } = await buildRowsScenario([new FormValidationError({ rows: { 1: { q: ["bad"] } } })]);
            const onSubmissionError = vi.fn(async () => true);
            objectForm.onSubmissionError = onSubmissionError;

            await objectForm.submit();

            expect(onSubmissionError.mock.calls[0][0].error.errors).toEqual({ "rows[1].q": ["bad"] });
        });

        scopedIt("skips every marked row at or above the error's row", async () => {
            const { formContext, objectForm } = await buildRowsScenario([
                new FormValidationError({ rows: [{}, { q: ["bad"] }] }),
            ]);
            formContext.ignore("rows[0]");
            formContext.ignore("rows[2]");

            await objectForm.submit();

            expect(Object.keys(formContext.state.errors)).toEqual(["rows[3].q"]);
        });

        scopedIt("keeps each server path when no row is marked", async () => {
            const { formContext, objectForm } = await buildRowsScenario([
                new FormValidationError({ name: ["bad name"], rows: [{}, { q: ["bad"] }] }),
            ]);

            await objectForm.submit();

            expect(Object.keys(formContext.state.errors).sort()).toEqual(["name", "rows[1].q"]);
        });

        scopedIt("shows a 409 warning on the displayed row in the form and in the confirmation", async () => {
            const warning = new ConfirmationRequiredError(
                { confirmation_required: true, digest: "d1", warnings: { "rows[1].q": ["unusual"] } },
                {},
            );
            const { formContext, objectForm } = await buildRowsScenario([warning]);
            formContext.ignore("rows[0]");
            objectForm.confirmation.register();

            const submitPromise = objectForm.submit();
            await flushPromises();

            expect(objectForm.confirmation.open).toBe(true);
            expect(objectForm.confirmation.messages).toEqual({ "rows[2].q": ["unusual"] });
            expect(Object.keys(formContext.state.messages)).toEqual(["rows[2].q"]);

            objectForm.confirmation.cancel();
            await submitPromise;
        });

        scopedIt("maps the confirmed retry's errors by the rows marked when the request was built", async () => {
            const { formContext, objectForm, instanceObject } = await buildRowsScenario([
                new ConfirmationRequiredError(
                    { confirmation_required: true, digest: "d1", warnings: { name: ["unusual"] } },
                    {},
                ),
                new FormValidationError({ rows: [{}, { q: ["bad"] }] }),
            ]);
            formContext.ignore("rows[0]");
            objectForm.confirmation.register();

            const submitPromise = objectForm.submit();
            await flushPromises();
            // The user unmarks the row while the dialog is open. The retry still sends the body without it.
            formContext.removeIgnore("rows[0]");
            objectForm.confirmation.confirm();
            await submitPromise;

            expect(instanceObject.update).toHaveBeenCalledTimes(2);
            expect(instanceObject.update.mock.calls[1][0].object.rows.map((row) => row.id)).toEqual([2, 3, 4]);
            expect(formContext.state.errors["rows[2].q"].server).toEqual(["bad"]);
            expect(formContext.state.errors["rows[1].q"]).toBeUndefined();
        });

        scopedIt("shows a 400 error on the submitted row after the user removes a row above it", async () => {
            const { formContext, objectForm, instanceObject } = await buildRowsScenario(
                [new FormValidationError({ rows: [{}, {}, { q: ["bad"] }] })],
                { duringSave: [(form) => form.removeArrayItem("rows", 1)] },
            );

            await objectForm.submit();

            expect(instanceObject.update.mock.calls[0][0].object.rows.map((row) => row.id)).toEqual([1, 2, 3, 4]);
            expect(formContext.state.values.rows.map((row) => row.id)).toEqual([1, 3, 4]);
            expect(Object.keys(formContext.state.errors)).toEqual(["rows[1].q"]);
            expect(formContext.state.errors["rows[1].q"].server).toEqual(["bad"]);
        });

        scopedIt("drops a 400 error for the row that the user removed during the save", async () => {
            const { formContext, objectForm } = await buildRowsScenario(
                [new FormValidationError({ rows: [{}, { q: ["bad"] }] })],
                { duringSave: [(form) => form.removeArrayItem("rows", 1)] },
            );

            await objectForm.submit();

            expect(formContext.state.errors).toEqual({});
            expect(objectForm.state.submitErrored).toBe(true);
            expect(toastMock.warning).toHaveBeenCalledWith(
                "Save Validation Failed",
                expect.objectContaining({ description: expect.stringContaining("no longer in the form") }),
            );
            expect(mockLoadingError.setError).not.toHaveBeenCalled();
        });

        scopedIt("shows a nested row's 400 error on that row only", async () => {
            const { formContext, objectForm } = await buildRowsScenario(
                [new FormValidationError({ rows: [{}, { lines: [{}, {}, { n: ["bad"] }] }] })],
                {
                    initialValues: {
                        rows: [
                            { id: 1, lines: [{ n: 1 }, { n: 2 }, { n: 3 }] },
                            { id: 2, lines: [{ n: 4 }, { n: 5 }, { n: 6 }] },
                        ],
                    },
                    duringSave: [(form) => form.removeArrayItem("rows[1].lines", 0)],
                },
            );

            await objectForm.submit();

            expect(Object.keys(formContext.state.errors)).toEqual(["rows[1].lines[1].n"]);
            expect(formContext.state.values.rows[1].lines[1].n).toBe(6);
        });

        scopedIt("opens the confirmation with a 409 warning on the submitted row after rows are added", async () => {
            const warning = new ConfirmationRequiredError(
                { confirmation_required: true, digest: "d1", warnings: { "rows[1].q": ["unusual"] } },
                {},
            );
            const { formContext, objectForm } = await buildRowsScenario([warning], {
                duringSave: [(form) => form.updateValue("rows", [{ id: 0, q: "new" }, ...form.state.values.rows])],
            });
            objectForm.confirmation.register();

            const submitPromise = objectForm.submit();
            await flushPromises();

            expect(objectForm.confirmation.open).toBe(true);
            expect(objectForm.confirmation.messages).toEqual({ "rows[2].q": ["unusual"] });
            expect(Object.keys(formContext.state.messages)).toEqual(["rows[2].q"]);

            objectForm.confirmation.cancel();
            await submitPromise;
        });

        scopedIt("stops a 409 without the confirmation after the user removes a row during the save", async () => {
            const warning = new ConfirmationRequiredError(
                { confirmation_required: true, digest: "d1", warnings: { "rows[2].q": ["unusual"] } },
                {},
            );
            const { formContext, objectForm, instanceObject } = await buildRowsScenario([warning], {
                duringSave: [(form) => form.removeArrayItem("rows", 1)],
            });
            objectForm.confirmation.register();

            await objectForm.submit();

            expect(objectForm.confirmation.open).toBe(false);
            expect(instanceObject.update).toHaveBeenCalledTimes(1);
            expect(Object.keys(formContext.state.messages)).toEqual(["rows[1].q"]);
            expect(objectForm.state.submitErrored).toBe(true);
            expect(toastMock.warning).toHaveBeenCalledWith("Rows Changed During Save", expect.any(Object));
            expect(routerPush).not.toHaveBeenCalled();
        });

        scopedIt("opens the confirmation after a row leaves a list that the body does not send", async () => {
            const warning = new ConfirmationRequiredError(
                { confirmation_required: true, digest: "d1", warnings: { name: ["unusual"] } },
                {},
            );
            const { objectForm, instanceObject } = await buildRowsScenario([warning], {
                submitFields: ["name"],
                duringSave: [(form) => form.removeArrayItem("rows", 0)],
            });
            objectForm.confirmation.register();

            const submitPromise = objectForm.submit();
            await flushPromises();

            expect(instanceObject.update.mock.calls[0][0].object).toEqual({ name: "n" });
            expect(objectForm.confirmation.open).toBe(true);
            expect(toastMock.warning).not.toHaveBeenCalledWith("Rows Changed During Save", expect.any(Object));

            objectForm.confirmation.cancel();
            await submitPromise;
        });

        scopedIt("replaces the confirmed prompt's warnings when the retry stops after a removal", async () => {
            const { formContext, objectForm, instanceObject } = await buildRowsScenario(
                [
                    new ConfirmationRequiredError(
                        { confirmation_required: true, digest: "d1", warnings: { "rows[1].q": ["first"] } },
                        {},
                    ),
                    new ConfirmationRequiredError(
                        { confirmation_required: true, digest: "d2", warnings: { "rows[2].q": ["second"] } },
                        {},
                    ),
                ],
                { duringSave: [() => {}, (form) => form.removeArrayItem("rows", 3)] },
            );
            objectForm.confirmation.register();

            const submitPromise = objectForm.submit();
            await flushPromises();
            expect(Object.keys(formContext.state.messages)).toEqual(["rows[1].q"]);
            objectForm.confirmation.confirm();
            await submitPromise;

            expect(instanceObject.update).toHaveBeenCalledTimes(2);
            expect(objectForm.confirmation.open).toBe(false);
            expect(Object.keys(formContext.state.messages)).toEqual(["rows[2].q"]);
            expect(formContext.state.messages["rows[2].q"].server).toEqual(["second"]);
            expect(toastMock.warning).toHaveBeenCalledWith("Rows Changed During Save", expect.any(Object));
        });

        scopedIt("does not resend the body after the user removes a row while the confirmation is open", async () => {
            const warning = new ConfirmationRequiredError(
                { confirmation_required: true, digest: "d1", warnings: { "rows[2].q": ["unusual"] } },
                {},
            );
            const { formContext, objectForm, instanceObject } = await buildRowsScenario([warning]);
            objectForm.confirmation.register();

            const submitPromise = objectForm.submit();
            await flushPromises();
            expect(objectForm.confirmation.open).toBe(true);
            formContext.removeArrayItem("rows", 0);
            objectForm.confirmation.confirm();
            await submitPromise;

            expect(instanceObject.update).toHaveBeenCalledTimes(1);
            expect(objectForm.state.submitErrored).toBe(true);
            expect(toastMock.warning).toHaveBeenCalledWith("Rows Changed During Save", expect.any(Object));
            expect(routerPush).not.toHaveBeenCalled();
        });
    });
});
