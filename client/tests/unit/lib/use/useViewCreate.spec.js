import { useObject } from "@arrai-innovations/reactive-helpers";
import * as Sentry from "@sentry/vue";
import { scopedIt, withSetup } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import ErrorDisplay from "@vueda/display/error-display/ErrorDisplay.vue";
import { useFilteredActions } from "@vueda/use/useFilteredActions.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { useModelInitialValues } from "@vueda/use/useModelInitialValues.js";
import { useViewCreate } from "@vueda/use/useViewCreate.js";
import { EXPAND_PARAM, FIELDS_PARAM, NESTED_WRITE_PARAM } from "@vueda/utils/constants.js";
import { ConfirmationRequiredError, FormValidationError } from "@vueda/utils/errors.js";
import flushPromises from "flush-promises";
import cloneDeep from "lodash-es/cloneDeep.js";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, reactive, readonly, ref } from "vue";

vi.mock("@arrai-innovations/reactive-helpers", async () => {
    const actual = await vi.importActual("@arrai-innovations/reactive-helpers");
    return { ...actual, useObject: vi.fn() };
});
vi.mock("@vueda/use/useModelConfig.js", async () => {
    const actual = await vi.importActual("@vueda/use/useModelConfig.js");
    return { ...actual, useModelConfig: vi.fn() };
});
vi.mock("@vueda/use/useFilteredActions.js", async () => {
    const actual = await vi.importActual("@vueda/use/useFilteredActions.js");
    return { ...actual, useFilteredActions: vi.fn() };
});
vi.mock("@vueda/use/useModelInitialValues.js", async () => {
    const actual = await vi.importActual("@vueda/use/useModelInitialValues.js");
    return { ...actual, useModelInitialValues: vi.fn() };
});
vi.mock("@vueda/use/useLeaveUnload.js", () => ({ useLeaveUnload: vi.fn() }));
vi.mock("vue-router", async () => ({ ...(await vi.importActual("vue-router")), useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@arrai-innovations/vue-sonner", () => ({
    toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn(), loading: vi.fn(), message: vi.fn() },
}));
vi.mock("@sentry/vue", () => ({ captureException: vi.fn() }));

describe("lib/use/useViewCreate.js", () => {
    describe("real composition: submission and response field selection", () => {
        let props, mockModelConfig;

        beforeEach(() => {
            setActivePinia(createPinia());
            props = reactive({ app: "shop", model: "order", submitFields: undefined, redirectAfter: null });
            mockModelConfig = reactive({
                info: { pk: "id" },
                config: {
                    displayFields: ["quantity", "total"],
                    fetchFields: ["quantity", "unit_price", "total"],
                    submitFields: ["quantity"],
                    verboseName: "order",
                    expand: [],
                    formProps: {},
                    actionDetails: {},
                    fieldDetails: {},
                },
                loading: false,
                error: null,
            });
        });

        afterEach(() => {
            vi.clearAllMocks();
        });

        /**
         * Wires the real useViewCreate(), useObjectForm(), useForm(), and useObject(). The seeded
         * initial values stand in for useModelInitialValues(), which seeds one value per displayed
         * field. The server stub records each save's body and its `f` and `e` parameters, and computes `total`.
         */
        const buildSelectionViewCreate = async (initialValues, createImpl) => {
            useModelConfig.mockReturnValue(mockModelConfig);
            useFilteredActions.mockReturnValue(reactive({ actions: [] }));
            useModelInitialValues.mockReturnValue(readonly(ref(initialValues)));

            const { useObject: realUseObject } = await vi.importActual("@arrai-innovations/reactive-helpers");
            const saves = [];
            const create = vi.fn(
                createImpl ??
                    (({ object, params }) => {
                        saves.push({
                            body: cloneDeep(object),
                            fields: [...params[FIELDS_PARAM]],
                            nestedWrites: params[NESTED_WRITE_PARAM],
                            expand: params[EXPAND_PARAM],
                        });
                        return Promise.resolve({ id: 7, ...object, unit_price: 5, total: 5 * object.quantity });
                    }),
            );
            useObject.mockImplementation((options) => realUseObject({ ...options, handlers: { create } }));

            const result = await withSetup(() => useViewCreate(props));
            await flushPromises();
            return { result, saves };
        };

        const editAndSubmit = async (result, name, value) => {
            result.formContext.registerIsModifiedHook(name, () => true);
            result.formContext.updateValue(name, value);
            await flushPromises();
            await result.objectForm.submit();
            await flushPromises();
        };

        scopedIt("titleStr is empty until the model verbose name is known", async () => {
            mockModelConfig.config.verboseName = "";
            const { result } = await buildSelectionViewCreate({ quantity: 1, total: null });
            expect(result.instance.titleStr).toBe("");

            mockModelConfig.config.verboseName = "order";
            await flushPromises();
            expect(result.instance.titleStr).toBe("Create order");
        });

        scopedIt("submits only submitFields, leaving a displayed read-only field out of the body", async () => {
            const { result, saves } = await buildSelectionViewCreate({ quantity: 1, total: null });

            await editAndSubmit(result, "quantity", 2);

            expect(saves).toHaveLength(1);
            expect(saves[0].body).toEqual({ quantity: 2 });
        });

        scopedIt("requests fetchFields in the save response and exposes them on the save result", async () => {
            const { result, saves } = await buildSelectionViewCreate({ quantity: 1, total: null });

            await editAndSubmit(result, "quantity", 2);

            expect(saves[0].fields).toEqual(expect.arrayContaining(["id", "quantity", "unit_price", "total"]));
            expect(result.objectForm.state.object).toMatchObject({ id: 7, quantity: 2, unit_price: 5, total: 10 });
        });

        scopedIt("uses the submitFields prop over the model config", async () => {
            props.submitFields = ["quantity", "total"];
            const { result, saves } = await buildSelectionViewCreate({ quantity: 1, total: null });

            await editAndSubmit(result, "quantity", 2);

            expect(saves[0].body).toEqual({ quantity: 2, total: null });
        });

        scopedIt("points the first-error scroll at the first displayed field the server rejected", async () => {
            const reject = () =>
                Promise.reject(new FormValidationError({ quantity: ["Must be positive."] }, new Response()));
            const { result } = await buildSelectionViewCreate({ quantity: 1, total: null }, reject);

            await editAndSubmit(result, "quantity", -1);

            expect(result.objectForm.state.firstErrorField).toBe("quantity");
        });

        scopedIt("keeps falsy submitted values", async () => {
            mockModelConfig.config.displayFields = ["quantity", "active", "note", "tags"];
            mockModelConfig.config.submitFields = ["quantity", "active", "note", "tags"];
            const { result, saves } = await buildSelectionViewCreate({
                quantity: 1,
                active: false,
                note: null,
                tags: [],
            });

            await editAndSubmit(result, "quantity", 0);

            expect(saves[0].body).toEqual({ quantity: 0, active: false, note: null, tags: [] });
        });

        describe("warning confirmation", () => {
            const warningsResponse = (digest) => ({
                confirmation_required: true,
                digest,
                warnings: { quantity: ["Unusually large quantity."] },
            });

            /**
             * Mounts the real ErrorDisplay on the view's combined error, the way ViewCreate does. The create handler
             * answers 409 until a request acknowledges `digest`. A `digest` of undefined stands for a 409 that carries
             * no digest.
             */
            const mountWithErrorDisplay = async (digest) => {
                const create = ({ object, acknowledgeWarnings }) =>
                    digest !== undefined && acknowledgeWarnings === digest
                        ? Promise.resolve({ id: 7, ...object })
                        : Promise.reject(new ConfirmationRequiredError(warningsResponse(digest), new Response()));
                useModelConfig.mockReturnValue(mockModelConfig);
                useFilteredActions.mockReturnValue(reactive({ actions: [] }));
                useModelInitialValues.mockReturnValue(readonly(ref({ quantity: 1, total: null })));
                const { useObject: realUseObject } = await vi.importActual("@arrai-innovations/reactive-helpers");
                const handler = vi.fn(create);
                useObject.mockImplementation((options) => realUseObject({ ...options, handlers: { create: handler } }));

                let result;
                const Host = defineComponent({
                    setup() {
                        result = useViewCreate(props);
                        return () =>
                            h(ErrorDisplay, {
                                error: result.instance.combinedError,
                                errored: result.instance.combinedErrored,
                                ignoreFormValidationErrors: true,
                                whileText: result.instance.combinedWhileText,
                            });
                    },
                });
                const wrapper = mount(Host, { global: { stubs: { RouterLink: true } } });
                onTestFinished(() => wrapper.unmount());
                await flushPromises();
                return { result, handler };
            };

            scopedIt("confirms and saves without reporting the 409 as an error", async () => {
                const consoleError = vi.spyOn(console, "error");
                const { result, handler } = await mountWithErrorDisplay("digest-1");
                result.objectForm.confirmation.register();
                result.formContext.registerIsModifiedHook("quantity", () => true);
                result.formContext.updateValue("quantity", 900);
                await flushPromises();

                const submitted = result.objectForm.submit();
                await flushPromises();
                expect(result.objectForm.confirmation.open).toBe(true);
                expect(result.instance.combinedError).toBeNull();

                result.objectForm.confirmation.confirm();
                await submitted;
                await flushPromises();

                expect(handler).toHaveBeenCalledTimes(2);
                expect(handler.mock.calls[1][0].acknowledgeWarnings).toBe("digest-1");
                expect(result.objectForm.state.submitErrored).toBe(false);
                expect(result.instance.combinedError).toBeNull();
                expect(consoleError).not.toHaveBeenCalled();
                expect(Sentry.captureException).not.toHaveBeenCalled();
            });

            scopedIt("shows a 409 without a digest as a submission error", async () => {
                const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
                const { result, handler } = await mountWithErrorDisplay(undefined);
                result.objectForm.confirmation.register();
                result.formContext.registerIsModifiedHook("quantity", () => true);
                result.formContext.updateValue("quantity", 900);
                await flushPromises();

                await result.objectForm.submit();
                await flushPromises();

                expect(handler).toHaveBeenCalledTimes(1);
                expect(result.objectForm.confirmation.open).toBe(false);
                expect(result.instance.combinedError).toBeInstanceOf(ConfirmationRequiredError);
                expect(result.instance.combinedWhileText).toBe("submitting form");
                expect(Sentry.captureException).toHaveBeenCalledWith(result.instance.combinedError);
                expect(consoleError).toHaveBeenCalledWith(result.instance.combinedError);
            });
        });

        describe("reverse foreign key submission", () => {
            const items = [{ sku: "A-1", count: 2 }];

            beforeEach(() => {
                Object.assign(mockModelConfig.config, {
                    displayFields: ["quantity", "items"],
                    submitFields: ["quantity", "items"],
                    fieldDetails: {
                        quantity: { label: "Quantity", many: false },
                        items: {
                            label: "Items",
                            many: true,
                            readOnly: false,
                            typeSerializer: "ManyRelatedField",
                            typeModel: "ForeignKey",
                        },
                    },
                });
            });

            scopedIt("leaves an unexpanded reverse foreign key out of the default body", async () => {
                const { result, saves } = await buildSelectionViewCreate({ quantity: 1, items: [] });

                await editAndSubmit(result, "quantity", 2);

                expect(saves[0].body).toEqual({ quantity: 2 });
                expect(saves[0].nestedWrites).toEqual([]);
            });

            for (const [source, setUp] of [
                ["the expand option", () => (props.expand = ["items"])],
                ["the formProps option", () => (props.formProps = { expand: ["items"] })],
                ["the model config's formProps", () => (mockModelConfig.config.formProps = { expand: ["items"] })],
                ["the model config's expand", () => (mockModelConfig.config.expand = ["items"])],
            ]) {
                scopedIt(`submits and saves with an expand that ${source} names`, async () => {
                    setUp();
                    const { result, saves } = await buildSelectionViewCreate({ quantity: 1, items: cloneDeep(items) });

                    await editAndSubmit(result, "quantity", 2);

                    expect(saves[0].body).toEqual({ quantity: 2, items });
                    expect(saves[0].nestedWrites).toEqual(["items"]);
                    expect(saves[0].expand).toBeUndefined();
                });
            }

            scopedIt("sends a reverse foreign key that the submitFields option names", async () => {
                props.submitFields = ["quantity", "items"];
                const { result, saves } = await buildSelectionViewCreate({ quantity: 1, items: [] });

                await editAndSubmit(result, "quantity", 2);

                expect(saves[0].body).toEqual({ quantity: 2, items: [] });
                expect(saves[0].nestedWrites).toEqual([]);
            });
        });
    });
});
