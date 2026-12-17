import { scopedIt } from "@tests/unit/utils.js";
import flushPromises from "flush-promises";

// Runs `useResolvedLookupObject` under the real `useLookupContext`. Only the list and object managers that the context
// sends requests through are replaced.
let listCancelSpies;
let retrieveSpies;
let pendingRetrievePks;
let releaseRetrieves;
let releaseLists;
let useLookupContext;
let useResolvedLookupObject;
let vue;

beforeEach(async () => {
    vi.useFakeTimers();
    vi.resetModules();
    vi.clearAllMocks();
    listCancelSpies = [];
    retrieveSpies = [];
    pendingRetrievePks = new Set();
    releaseRetrieves = [];
    releaseLists = [];

    vi.doMock("@vueda/stores/storeModelInfo.js", () => ({
        storeModelInfo: () => ({
            fetchModelInfo: () => Promise.resolve({ pk: "id" }),
        }),
    }));

    vi.doMock("@arrai-innovations/reactive-helpers", async () => {
        const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
        const { reactive } = await vi.importActual("vue");
        const crudArgs = (props) => ({ app: props.target.app, model: props.target.model, pkKey: props.pkKey });
        return {
            __esModule: true,
            ...actual,
            useObject: ({ props }) => {
                const state = reactive({ crud: { args: crudArgs(props) }, params: props.params, object: {} });
                const retrieve = vi.fn(() => {
                    // A pending retrieve settles when the test calls its entry in `releaseRetrieves`, as an aborted
                    // fetch settles some time after its cancel. Like reactive-helpers, a cancelled retrieve resolves
                    // `false` and assigns no object.
                    if (pendingRetrievePks.has(props.pk)) {
                        const pk = props.pk;
                        let cancelled = false;
                        const promise = new Promise((resolve) => {
                            releaseRetrieves.push(() => {
                                if (!cancelled) {
                                    state.object = { id: Number(pk), formatted_name: `Object ${pk}` };
                                }
                                resolve(!cancelled);
                            });
                        });
                        return actual.CancellablePromise(
                            promise,
                            vi.fn(() => {
                                cancelled = true;
                                return Promise.resolve();
                            }),
                        );
                    }
                    state.object = { id: Number(props.pk), formatted_name: `Object ${props.pk}` };
                    return actual.CancellablePromise(Promise.resolve(true), vi.fn());
                });
                retrieveSpies.push(retrieve);
                const clear = vi.fn(() => {
                    state.object = {};
                    state.error = null;
                });
                return { state, retrieve, clear };
            },
            // Each list request settles when the test calls its entry in `releaseLists`.
            useList: ({ props }) => {
                const state = reactive({ crud: { args: crudArgs(props) }, params: props.params, objects: {} });
                const list = vi.fn(() => {
                    const pks = [...props.params.id];
                    const cancel = vi.fn(() => Promise.resolve());
                    listCancelSpies.push(cancel);
                    const promise = new Promise((resolve) => {
                        releaseLists.push(() => {
                            for (const pk of pks) {
                                state.objects[pk] = { id: Number(pk), formatted_name: `Object ${pk}` };
                            }
                            resolve(true);
                        });
                    });
                    return actual.CancellablePromise(promise, cancel);
                });
                return { state, list, clearList: vi.fn() };
            },
        };
    });

    vue = await vi.importActual("vue");
    useLookupContext = (await import("@vueda/use/useLookupContext.js")).useLookupContext;
    useResolvedLookupObject = (await import("@vueda/use/useResolvedLookupObject.js")).useResolvedLookupObject;
});

afterEach(() => {
    vi.useRealTimers();
});

describe("lib/use/useResolvedLookupObject.js with the lookup context", () => {
    // Mounts a parent that provides the lookup context and one child per pk, each resolving its pk through the context.
    const mountUnderLookupContext = (pks) => {
        const pkRefs = pks.map((pk) => vue.ref(pk));
        const results = [];
        const children = pkRefs.map((pkRef) =>
            vue.defineComponent({
                setup() {
                    results.push(useResolvedLookupObject("app", "model", pkRef, ["formatted_name"], []));
                    return () => null;
                },
            }),
        );
        const Parent = vue.defineComponent({
            setup() {
                useLookupContext();
                return () => children.map((child) => vue.h(child));
            },
        });
        const app = vue.createApp(Parent);
        app.mount(document.createElement("div"));
        onTestFinished(() => app.unmount());
        return { pkRefs, results };
    };

    const settle = async () => {
        await vi.advanceTimersByTimeAsync(250);
        await flushPromises();
    };

    const retrieveCalls = () => retrieveSpies.reduce((count, spy) => count + spy.mock.calls.length, 0);

    scopedIt("keeps another consumer's request in the batch when one consumer's value becomes empty", async () => {
        const {
            pkRefs: [firstPk],
            results: [first, second],
        } = mountUnderLookupContext([13, 1]);
        await settle();
        expect(releaseLists).toHaveLength(1);

        firstPk.value = null;
        await flushPromises();
        expect(first.loading).toBe(false);

        releaseLists[0]();
        await flushPromises();

        expect(listCancelSpies[0]).not.toHaveBeenCalled();
        expect(first.object).toEqual({});
        expect(second.object).toMatchObject({ id: 1, formatted_name: "Object 1" });
        expect(second.loading).toBe(false);
    });

    scopedIt("resolves a new pk after cancelling the in-flight request for the previous pk", async () => {
        pendingRetrievePks.add("13");
        const {
            pkRefs: [pk],
            results: [result],
        } = mountUnderLookupContext([13]);
        await settle();
        expect(retrieveCalls()).toBe(1);

        pk.value = 1;
        await settle();

        expect(retrieveCalls()).toBe(2);
        expect(result.object).toMatchObject({ id: 1, formatted_name: "Object 1" });
        expect(result.loading).toBe(false);
    });

    scopedIt("resolves a consumer when another consumer of the same pk moves to a different pk", async () => {
        pendingRetrievePks.add("13");
        const {
            pkRefs: [firstPk],
            results: [first, second],
        } = mountUnderLookupContext([13, 13]);
        await settle();
        expect(releaseRetrieves).toHaveLength(1);

        firstPk.value = 1;
        await settle();
        releaseRetrieves[0]();
        await flushPromises();

        expect(first.object).toMatchObject({ id: 1, formatted_name: "Object 1" });
        expect(second.object).toMatchObject({ id: 13, formatted_name: "Object 13" });
        expect(second.loading).toBe(false);
    });

    scopedIt("requests a pk again when its cancelled request settled before the pk came back", async () => {
        pendingRetrievePks.add("13");
        const {
            pkRefs: [pk],
            results: [result],
        } = mountUnderLookupContext([13]);
        await settle();
        pk.value = 1;
        await settle();
        releaseRetrieves[0]();
        await flushPromises();

        pendingRetrievePks.delete("13");
        pk.value = 13;
        await settle();

        expect(retrieveCalls()).toBe(3);
        expect(result.object).toMatchObject({ id: 13, formatted_name: "Object 13" });
        expect(result.loading).toBe(false);
    });

    scopedIt("resolves a pk again when its cancelled request settles after the new request for it", async () => {
        pendingRetrievePks.add("13");
        const {
            pkRefs: [pk],
            results: [result],
        } = mountUnderLookupContext([13]);
        await settle();
        pk.value = 1;
        await settle();
        pk.value = 13;
        await settle();
        expect(retrieveCalls()).toBe(3);

        releaseRetrieves[0]();
        await flushPromises();
        releaseRetrieves[1]();
        await flushPromises();

        expect(result.object).toMatchObject({ id: 13, formatted_name: "Object 13" });
        expect(result.loading).toBe(false);
    });
});
