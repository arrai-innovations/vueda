import { mockProvideInject, scopedIt } from "@tests/unit/utils.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import flushPromises from "flush-promises";

const { provideStore, mockedInject } = mockProvideInject(vi);
vi.mock("vue", async () => {
    const original = await vi.importActual("vue");
    return {
        __esModule: true,
        ...original,
        inject: mockedInject,
    };
});

let loadingErrorInstance;
let mockedUseLoadingError;
vi.mock("@arrai-innovations/reactive-helpers", async () => {
    const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
    const vue = await vi.importActual("vue");
    const loading = vue.ref(false);
    const error = vue.ref(null);
    const errored = vue.ref(false);
    loadingErrorInstance = {
        loading,
        error,
        errored,
        clearError: vi.fn(() => {
            error.value = null;
            errored.value = false;
        }),
        setError: vi.fn((err) => {
            error.value = err;
            errored.value = true;
        }),
        setLoading: vi.fn(() => {
            loading.value = true;
        }),
        clearLoading: vi.fn(() => {
            loading.value = false;
        }),
    };
    mockedUseLoadingError = vi.fn(() => loadingErrorInstance);
    return {
        __esModule: true,
        ...actual,
        useLoadingError: mockedUseLoadingError,
    };
});

describe("lib/use/useResolvedLookupObject.js", () => {
    let useResolvedLookupObject, vue;
    beforeEach(async () => {
        vue = await vi.importActual("vue");
        useResolvedLookupObject = (await import("@vueda/use/useResolvedLookupObject.js")).useResolvedLookupObject;
        provideStore.clear();
        vi.clearAllMocks();
        loadingErrorInstance.loading.value = false;
        loadingErrorInstance.error.value = null;
        loadingErrorInstance.errored.value = false;
    });

    scopedIt("fetches object when params are valid", async () => {
        const lookup = {
            requestObject: vi.fn(() => Promise.resolve({ id: 1 })),
        };
        provideStore.set(LookupContextSymbol, lookup);

        let result;
        const es = vue.effectScope();
        es.run(() => {
            result = useResolvedLookupObject(
                vue.ref("app"),
                vue.ref("model"),
                vue.ref("1"),
                vue.ref(["id"]),
                vue.ref([]),
            );
        });
        await flushPromises();

        expect(lookup.requestObject).toHaveBeenCalledWith("app", "model", "1", ["id"], []);
        expect(result.object).toEqual({ id: 1 });
        expect(mockedUseLoadingError).toHaveBeenCalled();
        expect(loadingErrorInstance.setLoading).toHaveBeenCalled();
        expect(loadingErrorInstance.clearLoading).toHaveBeenCalled();
        es.stop();
    });

    scopedIt("skips fetch when app, model, or pk is missing", async () => {
        const lookup = { requestObject: vi.fn() };
        provideStore.set(LookupContextSymbol, lookup);

        let result;
        const es = vue.effectScope();
        es.run(() => {
            result = useResolvedLookupObject(vue.ref("app"), vue.ref("model"), vue.ref(""), vue.ref([]), vue.ref([]));
        });
        await flushPromises();

        expect(lookup.requestObject).not.toHaveBeenCalled();
        expect(result.object).toEqual({});
        es.stop();
    });

    scopedIt("clears object when lookup returns non-object", async () => {
        const lookup = { requestObject: vi.fn(() => Promise.resolve(null)) };
        provideStore.set(LookupContextSymbol, lookup);

        let result;
        const es = vue.effectScope();
        es.run(() => {
            result = useResolvedLookupObject(vue.ref("app"), vue.ref("model"), vue.ref("1"), vue.ref([]), vue.ref([]));
        });
        await flushPromises();

        expect(result.object).toEqual({});
        es.stop();
    });

    scopedIt("sets error state when lookup fails", async () => {
        const error = new Error("fail");
        const lookup = { requestObject: vi.fn(() => Promise.reject(error)) };
        provideStore.set(LookupContextSymbol, lookup);

        const es = vue.effectScope();
        es.run(() => {
            useResolvedLookupObject(vue.ref("app"), vue.ref("model"), vue.ref("1"), vue.ref([]), vue.ref([]));
        });
        await flushPromises();

        expect(loadingErrorInstance.setError).toHaveBeenCalledWith(error);
        es.stop();
    });

    describe("Request triggers", () => {
        const mountLookup = (refs) => {
            const lookup = { requestObject: vi.fn(() => Promise.resolve({ id: 1 })) };
            provideStore.set(LookupContextSymbol, lookup);
            const es = vue.effectScope();
            es.run(() => useResolvedLookupObject(refs.app, refs.model, refs.pk, refs.fields, refs.expand));
            return { lookup, es };
        };

        scopedIt("fetches on mount when fields and expand are not given", async () => {
            const refs = {
                app: vue.ref("app"),
                model: vue.ref("model"),
                pk: vue.ref("1"),
                fields: vue.ref(undefined),
                expand: vue.ref(undefined),
            };
            const { lookup, es } = mountLookup(refs);
            await flushPromises();

            expect(lookup.requestObject).toHaveBeenCalledWith("app", "model", "1", undefined, undefined);
            es.stop();
        });

        scopedIt("does not refetch when fields and expand are replaced with equal arrays", async () => {
            const refs = {
                app: vue.ref("app"),
                model: vue.ref("model"),
                pk: vue.ref("1"),
                fields: vue.ref(["id"]),
                expand: vue.ref(["owner"]),
            };
            const { lookup, es } = mountLookup(refs);
            await flushPromises();

            refs.fields.value = ["id"];
            refs.expand.value = ["owner"];
            await flushPromises();

            expect(lookup.requestObject).toHaveBeenCalledTimes(1);
            es.stop();
        });

        scopedIt("refetches when the pk changes while fields and expand keep their contents", async () => {
            const refs = {
                app: vue.ref("app"),
                model: vue.ref("model"),
                pk: vue.ref("1"),
                fields: vue.ref(["id"]),
                expand: vue.ref(["owner"]),
            };
            const { lookup, es } = mountLookup(refs);
            await flushPromises();

            refs.pk.value = "2";
            refs.fields.value = ["id"];
            refs.expand.value = ["owner"];
            await flushPromises();

            expect(lookup.requestObject).toHaveBeenLastCalledWith("app", "model", "2", ["id"], ["owner"]);
            expect(lookup.requestObject).toHaveBeenCalledTimes(2);
            es.stop();
        });
    });

    describe("Superseded, cancelled, and failed requests", () => {
        // A request that settles only when the test settles it. Like a cancelled request from the lookup context, a
        // cancelled one never settles.
        const deferred = () => {
            let resolve, reject;
            const promise = new Promise((_resolve, _reject) => {
                resolve = _resolve;
                reject = _reject;
            });
            promise.cancel = vi.fn(() => Promise.resolve());
            return { promise, resolve, reject };
        };

        const mountWithRequests = (pk, requestFor) => {
            const pkRef = vue.ref(pk);
            const lookup = { requestObject: vi.fn((app, model, id) => requestFor(id)) };
            provideStore.set(LookupContextSymbol, lookup);
            let result;
            const es = vue.effectScope();
            es.run(() => {
                result = useResolvedLookupObject(vue.ref("app"), vue.ref("model"), pkRef, vue.ref([]), vue.ref([]));
            });
            onTestFinished(() => es.stop());
            return { pkRef, lookup, result };
        };

        scopedIt("shows the new pk's object when the previous pk's response settles last", async () => {
            const requests = { 1: deferred(), 2: deferred() };
            const { pkRef, result } = mountWithRequests("1", (id) => requests[id].promise);
            await flushPromises();

            pkRef.value = "2";
            await flushPromises();
            expect(requests[1].promise.cancel).toHaveBeenCalledTimes(1);

            requests[2].resolve({ id: 2 });
            await flushPromises();
            requests[1].resolve({ id: 1 });
            await flushPromises();

            expect(result.object).toEqual({ id: 2 });
            expect(result.loading).toBe(false);
        });

        scopedIt("shows A after selecting A, B, then A when A is cached and B's response arrives last", async () => {
            const requestB = deferred();
            const { pkRef, result } = mountWithRequests("A", (id) =>
                id === "A" ? Promise.resolve({ id: "A" }) : requestB.promise,
            );
            await flushPromises();
            expect(result.object).toEqual({ id: "A" });

            pkRef.value = "B";
            await flushPromises();
            pkRef.value = "A";
            await flushPromises();
            requestB.resolve({ id: "B" });
            await flushPromises();

            expect(result.object).toEqual({ id: "A" });
            expect(result.loading).toBe(false);
        });

        scopedIt("keeps a newer request's state when an older request settles first", async () => {
            const requests = { 1: deferred(), 2: deferred() };
            const { pkRef, result } = mountWithRequests("1", (id) => requests[id].promise);
            await flushPromises();

            pkRef.value = "2";
            await flushPromises();
            requests[1].resolve({ id: 1 });
            await flushPromises();
            expect(result.loading).toBe(true);
            expect(result.object).toEqual({});

            pkRef.value = "";
            await flushPromises();
            expect(requests[2].promise.cancel).toHaveBeenCalledTimes(1);
        });

        scopedIt("clears loading when the value becomes empty during a request, then fetches normally", async () => {
            const request1 = deferred();
            const { pkRef, lookup, result } = mountWithRequests("1", (id) =>
                id === "1" ? request1.promise : Promise.resolve({ id: Number(id) }),
            );
            await flushPromises();
            expect(result.loading).toBe(true);

            pkRef.value = "";
            await flushPromises();
            expect(request1.promise.cancel).toHaveBeenCalledTimes(1);
            expect(result.loading).toBe(false);
            expect(result.object).toEqual({});

            pkRef.value = "2";
            await flushPromises();
            expect(lookup.requestObject).toHaveBeenLastCalledWith("app", "model", "2", [], []);
            expect(result.object).toEqual({ id: 2 });
            expect(result.loading).toBe(false);
        });

        scopedIt("shows no object when the request for a new pk fails", async () => {
            const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
            const error = new Error("not found");
            const { pkRef, result } = mountWithRequests("1", (id) =>
                id === "1" ? Promise.resolve({ id: 1 }) : Promise.reject(error),
            );
            await flushPromises();
            expect(result.object).toEqual({ id: 1 });

            pkRef.value = "2";
            await flushPromises();

            expect(result.object).toEqual({});
            expect(result.error).toBe(error);
            expect(result.loading).toBe(false);
            consoleError.mockRestore();
        });

        scopedIt("ignores a failure of a superseded request", async () => {
            const requests = { 1: deferred(), 2: deferred() };
            const { pkRef, result } = mountWithRequests("1", (id) => requests[id].promise);
            await flushPromises();

            pkRef.value = "2";
            await flushPromises();
            requests[2].resolve({ id: 2 });
            await flushPromises();
            requests[1].reject(new Error("late failure"));
            await flushPromises();

            expect(result.object).toEqual({ id: 2 });
            expect(result.errored).toBe(false);
        });
    });
});
