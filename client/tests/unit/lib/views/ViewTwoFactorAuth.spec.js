import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { RateLimitedError } from "@vueda/utils/errors.js";
import flushPromises from "flush-promises";
import { defineComponent, h, nextTick, reactive, ref } from "vue";

const { makeUseThemeMock } = await vi.hoisted(() => import("@tests/unit/themeStub.js"));

const formValues = reactive({});
const updateFormValue = vi.fn((name, value) => {
    formValues[name] = value;
});
const formContext = {
    state: { values: formValues },
    updateValue: updateFormValue,
};

const AuthorizingFormStub = defineComponent({
    name: "AuthorizingFormStub",
    emits: ["form-object", "form-context"],
    props: ["runAction", "formProps"],
    setup(props, { slots, emit }) {
        emit("form-object", ref(formValues));
        emit("form-context", formContext);
        return () =>
            h("div", { "data-qa": "authorizing-form" }, [
                slots["action-form-inner"] ? slots["action-form-inner"]({}) : null,
                slots["action-bar"]
                    ? slots["action-bar"]({
                          loading: false,
                          method: undefined,
                          code: undefined,
                          handleSendCode: vi.fn(),
                          cooldownSeconds: ref(60),
                          cooldown: false,
                      })
                    : null,
            ]);
    },
});

const FormFieldStub = defineComponent({
    name: "FormFieldStub",
    props: ["label", "name", "validation", "hidden"],
    setup(props, { slots }) {
        return () =>
            h("div", { "data-qa": "form-field", "data-name": props.name }, slots.default ? slots.default() : null);
    },
});

const WidgetSelectDropdownStub = defineComponent({
    name: "WidgetSelectDropdownStub",
    props: ["options"],
    setup(props, { slots }) {
        return () =>
            h(
                "select",
                { "data-qa": "widget-select-dropdown", "data-options": JSON.stringify(props.options || []) },
                slots.default ? slots.default() : null,
            );
    },
});

const WidgetTextInputStub = defineComponent({
    name: "WidgetTextInputStub",
    setup(props, { slots }) {
        return () => h("input", { "data-qa": "widget-text-input" }, slots.default ? slots.default() : null);
    },
});

const ButtonStub = defineComponent({
    name: "ButtonStub",
    props: ["loading"],
    emits: ["click"],
    setup(_, { emit, slots }) {
        return () =>
            h(
                "button",
                {
                    "data-qa": "prime-button",
                    onClick: () => emit("click"),
                },
                slots.default?.(),
            );
    },
});
const FeedbackSpinnerStub = defineComponent({
    name: "FeedbackSpinnerStub",
    setup() {
        return () => h("div", { "data-qa": "feedback-spinner" });
    },
});

const useIsActiveMock = vi.fn();
const storeUserMock = vi.fn();
let UnauthorizedErrorClass;
const toastMock = {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
    loading: vi.fn(),
    message: vi.fn(),
};
const routerPush = vi.fn();
const routeMock = reactive({ query: {} });
const whoIsLoading = () => ({ loading: true, error: null, errored: false });
const whoIsSucceeded = () => ({ loading: false, error: null, errored: false });
const whoIsFailed = (error) => ({ loading: false, error, errored: true });

const WidgetOTPInputStub = defineComponent({
    name: "WidgetOTPInputStub",
    props: ["maxlength"],
    setup() {
        return () => h("div", { "data-qa": "widget-otp-input" });
    },
});

vi.mock("@vueda/views/AuthorizingForm.vue", () => ({ default: AuthorizingFormStub }));
vi.mock("@vueda/form/form-model/FormField.vue", () => ({ default: FormFieldStub }));
vi.mock("@vueda/widgets/WidgetSelectDropdown.vue", () => ({ default: WidgetSelectDropdownStub }));
vi.mock("@vueda/widgets/WidgetTextInput.vue", () => ({ default: WidgetTextInputStub }));
vi.mock("@vueda/controls/button/Button.vue", () => ({ default: ButtonStub }));
vi.mock("@vueda/widgets/WidgetOTPInput.vue", () => ({ default: WidgetOTPInputStub }));
vi.mock("@vueda/display/loading/LoadingSpinnerInline.vue", () => ({ default: FeedbackSpinnerStub }));
vi.mock("@vueda/use/useIcons.js", () => ({ ICON_OVERRIDE_PROPS: {}, useIcons: () => () => null }));
vi.mock("@vueda/use/useIsActive.js", () => ({ useIsActive: () => useIsActiveMock() }));
vi.mock("@vueda/use/useTheme.js", () => ({
    useTheme: makeUseThemeMock({ slotResolver: (part) => part }),
    THEME_OVERRIDE_PROPS: {},
}));
vi.mock("@arrai-innovations/vue-sonner", () => ({ toast: toastMock }));
vi.mock("@vueda/stores/storeUser.js", async () => {
    const actual = await vi.importActual("@vueda/stores/storeUser.js");
    UnauthorizedErrorClass = actual.UnauthorizedError;
    return {
        ...actual,
        storeUser: () => storeUserMock(),
    };
});

vi.mock("vue-router", () => ({
    useRouter: () => ({ push: routerPush }),
    useRoute: () => routeMock,
}));

let ViewTwoFactorAuth;
let activeRef;
let userStore;

describe("lib/views/ViewTwoFactorAuth.vue", () => {
    beforeEach(async () => {
        Object.values(toastMock).forEach((fn) => fn.mockClear());
        routerPush.mockReset();
        routerPush.mockResolvedValue(undefined);
        routeMock.query = {};
        useIsActiveMock.mockReset();
        storeUserMock.mockReset();
        updateFormValue.mockClear();
        formValues.method = undefined;
        activeRef = ref(false);
        useIsActiveMock.mockReturnValue(activeRef);
        userStore = reactive({
            loggedIn: false,
            authPendingFlow: "mfa_authenticate",
            currentUserRequestStatus: { loading: undefined, error: null, errored: false },
            getTwoFactorAuthMethod: vi.fn().mockResolvedValue({ methods: [] }),
            sendTwoFactorAuthenticationCode: vi.fn().mockResolvedValue({}),
            twoFactorAuthenticate: vi.fn().mockResolvedValue({}),
        });
        storeUserMock.mockReturnValue(userStore);
        ViewTwoFactorAuth = (await import("@vueda/views/ViewTwoFactorAuth.vue")).default;
    });

    describe("Method discovery and selection", () => {
        scopedIt("fetches 2fa methods when activated", async () => {
            userStore.getTwoFactorAuthMethod.mockResolvedValue({ methods: ["sms"] });
            const wrapper = mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(userStore.getTwoFactorAuthMethod).toHaveBeenCalled();
            expect(wrapper.vm.methods).toEqual(["sms"]);
            expect(wrapper.vm.computedOptions).toEqual([{ label: "SMS", value: "sms" }]);
        });

        scopedIt("toggleRecovery flips the recovery flag and clears method", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            formValues.method = "sms";
            wrapper.vm.toggleRecovery();
            expect(wrapper.vm.useRecoveryCode).toBe(true);
            expect(wrapper.vm.form.values.method).toBe("recovery");
            expect(updateFormValue).toHaveBeenLastCalledWith("method", "recovery");
            wrapper.vm.toggleRecovery();
            expect(wrapper.vm.useRecoveryCode).toBe(false);
            expect(wrapper.vm.form.values.method).toBeUndefined();
            expect(updateFormValue).toHaveBeenLastCalledWith("method", undefined);
        });

        scopedIt("redirects once when the expired sign-in watch reacts before the methods catch", async () => {
            routeMock.query = { redirect: "/home" };
            userStore.currentUserRequestStatus = whoIsSucceeded();
            userStore.getTwoFactorAuthMethod.mockImplementation(async () => {
                userStore.authPendingFlow = null;
                await nextTick();
                throw new UnauthorizedErrorClass("Unauthorized");
            });
            const wrapper = mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(toastMock.warning).toHaveBeenCalledTimes(1);
            expect(toastMock.warning).toHaveBeenCalledWith("Your sign-in has expired", expect.any(Object));
            expect(toastMock.error).not.toHaveBeenCalled();
            expect(routerPush).toHaveBeenCalledTimes(1);
            expect(routerPush).toHaveBeenCalledWith({ name: "sign-in", query: { redirect: "/home" } });
            expect(wrapper.vm.methods).toEqual([]);
        });

        scopedIt("redirects once when the methods catch reacts before the expired sign-in watch", async () => {
            routeMock.query = { redirect: "/home" };
            userStore.currentUserRequestStatus = whoIsSucceeded();
            userStore.getTwoFactorAuthMethod.mockImplementation(async () => {
                userStore.authPendingFlow = null;
                userStore.currentUserRequestStatus = whoIsLoading();
                throw new UnauthorizedErrorClass("Unauthorized");
            });
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(routerPush).toHaveBeenCalledTimes(1);

            userStore.currentUserRequestStatus = whoIsSucceeded();
            await flushPromises();
            expect(toastMock.warning).toHaveBeenCalledTimes(1);
            expect(toastMock.error).not.toHaveBeenCalled();
            expect(routerPush).toHaveBeenCalledTimes(1);
            expect(routerPush).toHaveBeenCalledWith({ name: "sign-in", query: { redirect: "/home" } });
        });

        scopedIt("redirects a signed-out user after an unauthorized methods fetch whose refetch failed", async () => {
            userStore.currentUserRequestStatus = whoIsSucceeded();
            userStore.getTwoFactorAuthMethod.mockImplementation(async () => {
                userStore.currentUserRequestStatus = whoIsFailed(new Error("Network Error"));
                throw new UnauthorizedErrorClass("Unauthorized");
            });
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(toastMock.warning).toHaveBeenCalledTimes(1);
            expect(toastMock.error).not.toHaveBeenCalled();
            expect(routerPush).toHaveBeenCalledWith({ name: "sign-in" });
        });

        scopedIt("shows an error and stays when a signed-in user's methods fetch is unauthorized", async () => {
            userStore.loggedIn = true;
            userStore.authPendingFlow = "mfa_reauthenticate";
            userStore.currentUserRequestStatus = whoIsSucceeded();
            userStore.getTwoFactorAuthMethod.mockImplementation(async () => {
                userStore.authPendingFlow = null;
                throw new UnauthorizedErrorClass("Unauthorized");
            });
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(toastMock.error).toHaveBeenCalledWith("Error fetching 2FA methods for the user", expect.any(Object));
            expect(toastMock.warning).not.toHaveBeenCalled();
            expect(routerPush).not.toHaveBeenCalled();
        });

        scopedIt("shows an error when the redirect fails, and the next refusal redirects again", async () => {
            userStore.currentUserRequestStatus = whoIsSucceeded();
            userStore.getTwoFactorAuthMethod.mockRejectedValue(new UnauthorizedErrorClass("Unauthorized"));
            routerPush.mockResolvedValueOnce({ type: 4 });
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(routerPush).toHaveBeenCalledTimes(1);
            expect(toastMock.error).toHaveBeenCalledWith("Error fetching 2FA methods for the user", expect.any(Object));

            activeRef.value = false;
            await flushPromises();
            activeRef.value = true;
            await flushPromises();
            expect(routerPush).toHaveBeenCalledTimes(2);
            expect(toastMock.warning).toHaveBeenCalledTimes(2);
            expect(toastMock.error).toHaveBeenCalledTimes(1);
        });

        scopedIt("shows toast on generic fetch error", async () => {
            userStore.getTwoFactorAuthMethod.mockRejectedValue(new Error("boom"));
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(toastMock.error).toHaveBeenCalledWith("Error fetching 2FA methods for the user", expect.any(Object));
        });
    });

    describe("Code delivery", () => {
        scopedIt("handleSendCode triggers cooldown and toast", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            wrapper.vm.form.values = { method: "sms" };
            vi.useFakeTimers();
            await wrapper.vm.handleSendCode();
            expect(userStore.sendTwoFactorAuthenticationCode).toHaveBeenCalledWith({ method: "sms" });
            expect(toastMock.success).toHaveBeenCalledWith(expect.stringContaining("SMS"), expect.any(Object));
            expect(wrapper.vm.timer).not.toBeNull();
            expect(wrapper.vm.cooldownSeconds).toBe(60);
            vi.advanceTimersByTime(1000);
            expect(wrapper.vm.cooldownSeconds).toBe(59);
            vi.clearAllTimers();
            vi.useRealTimers();
        });

        scopedIt("handleSendCode reports a refused send and leaves sending enabled", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            wrapper.vm.form.values = { method: "sms" };
            const error = new RateLimitedError(
                "Too many requests",
                { status: 429, statusText: "Too Many Requests" },
                { detail: "Request was throttled." },
            );
            userStore.sendTwoFactorAuthenticationCode.mockRejectedValueOnce(error);

            await wrapper.vm.handleSendCode();

            expect(toastMock.error).toHaveBeenCalledWith("Failed to send 2FA code", {
                description: error.message,
                duration: 15000,
            });
            expect(wrapper.vm.timer).toBeNull();
            wrapper.vm.form.values = { method: "email" };
            await wrapper.vm.handleSendCode();
            expect(userStore.sendTwoFactorAuthenticationCode).toHaveBeenLastCalledWith({ method: "email" });
            wrapper.unmount();
        });

        scopedIt("the send button requests a code without submitting the form around it", async () => {
            formValues.method = "email";
            const onSubmit = vi.fn((event) => event.preventDefault());
            // The stubbed method select is required and empty, so native validation would block every submit.
            const wrapper = mount(() => h("form", { novalidate: true, onSubmit }, h(ViewTwoFactorAuth)), {
                attachTo: document.body,
            });
            await wrapper.get('[data-qa="view-two-factor-auth-resend"]').trigger("click");
            await flushPromises();
            expect(userStore.sendTwoFactorAuthenticationCode).toHaveBeenCalledTimes(1);
            expect(onSubmit).not.toHaveBeenCalled();
            wrapper.unmount();
        });
    });

    describe("Authentication submission", () => {
        scopedIt("handleSubmit delegates to store", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            await wrapper.vm.handleSubmit({ formValues: { code: "000000" } });
            expect(userStore.twoFactorAuthenticate).toHaveBeenCalledWith({ code: "000000" });
        });

        scopedIt("a run-action attribute replaces the sign-in submit on the form", async () => {
            const runAction = vi.fn();
            const wrapper = mount(ViewTwoFactorAuth, { attrs: { runAction } });
            expect(wrapper.findComponent({ name: "AuthorizingFormStub" }).props("runAction")).toBe(runAction);
        });
    });

    describe("Activation guards", () => {
        scopedIt("does not fetch methods when inactive", async () => {
            mount(ViewTwoFactorAuth);
            activeRef.value = false;
            userStore.getTwoFactorAuthMethod.mockClear();
            await flushPromises();
            expect(userStore.getTwoFactorAuthMethod).not.toHaveBeenCalled();
        });

        scopedIt("does not fetch methods when no second-factor flow is pending", async () => {
            userStore.authPendingFlow = null;
            mount(ViewTwoFactorAuth);
            userStore.loggedIn = true;
            activeRef.value = true;
            userStore.getTwoFactorAuthMethod.mockClear();
            await flushPromises();
            expect(userStore.getTwoFactorAuthMethod).not.toHaveBeenCalled();
        });

        scopedIt("fetches methods for a signed-in user who owes a second-factor reauthentication", async () => {
            userStore.authPendingFlow = null;
            mount(ViewTwoFactorAuth);
            userStore.loggedIn = true;
            activeRef.value = true;
            userStore.getTwoFactorAuthMethod.mockClear();
            userStore.authPendingFlow = "mfa_reauthenticate";
            await flushPromises();
            expect(userStore.getTwoFactorAuthMethod).toHaveBeenCalled();
        });
    });

    describe("Expired sign-in redirect", () => {
        scopedIt("waits for who-is before redirecting an anonymous user with no pending flow", async () => {
            userStore.authPendingFlow = null;
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(routerPush).not.toHaveBeenCalled();
            expect(toastMock.warning).not.toHaveBeenCalled();

            userStore.currentUserRequestStatus = whoIsSucceeded();
            await flushPromises();
            expect(toastMock.warning).toHaveBeenCalledWith("Your sign-in has expired", {
                description: "There is no two-factor sign-in in progress. Sign in again to continue.",
                duration: 10000,
            });
            expect(routerPush).toHaveBeenCalledWith({ name: "sign-in" });
        });

        scopedIt("redirects when a who-is refetch clears the pending flow", async () => {
            userStore.currentUserRequestStatus = whoIsSucceeded();
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(routerPush).not.toHaveBeenCalled();

            userStore.currentUserRequestStatus = whoIsLoading();
            userStore.authPendingFlow = null;
            await flushPromises();
            expect(routerPush).not.toHaveBeenCalled();

            userStore.currentUserRequestStatus = whoIsSucceeded();
            await flushPromises();
            expect(routerPush).toHaveBeenCalledWith({ name: "sign-in" });
        });

        scopedIt("does not redirect after a failed who-is request", async () => {
            userStore.currentUserRequestStatus = whoIsFailed(new Error("Network Error"));
            userStore.authPendingFlow = null;
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(routerPush).not.toHaveBeenCalled();
            expect(toastMock.warning).not.toHaveBeenCalled();
        });

        scopedIt("keeps the redirect query on the way back to sign-in", async () => {
            routeMock.query = { redirect: "/home" };
            userStore.currentUserRequestStatus = whoIsSucceeded();
            userStore.authPendingFlow = null;
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();
            expect(routerPush).toHaveBeenCalledWith({ name: "sign-in", query: { redirect: "/home" } });
        });

        scopedIt("does not redirect a signed-in user whose second factor was just confirmed", async () => {
            userStore.currentUserRequestStatus = whoIsSucceeded();
            mount(ViewTwoFactorAuth);
            activeRef.value = true;
            await flushPromises();

            userStore.loggedIn = true;
            userStore.authPendingFlow = null;
            await flushPromises();
            expect(routerPush).not.toHaveBeenCalled();
            expect(toastMock.warning).not.toHaveBeenCalled();
        });

        scopedIt("does not redirect while inactive", async () => {
            userStore.currentUserRequestStatus = whoIsSucceeded();
            userStore.authPendingFlow = null;
            mount(ViewTwoFactorAuth);
            await flushPromises();
            expect(routerPush).not.toHaveBeenCalled();
        });
    });

    describe("Cooldown behavior", () => {
        scopedIt("handleSendCode sends email and resets cooldown", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            wrapper.vm.form.values = { method: "email" };
            wrapper.vm.cooldownSeconds = 12;
            vi.useFakeTimers();
            await wrapper.vm.handleSendCode();
            expect(userStore.sendTwoFactorAuthenticationCode).toHaveBeenCalledWith({ method: "email" });
            expect(toastMock.success).toHaveBeenCalledWith(expect.stringContaining("email"), expect.any(Object));
            expect(wrapper.vm.cooldownSeconds).toBe(60);
            expect(wrapper.vm.timer).not.toBeNull();
            vi.clearAllTimers();
            vi.useRealTimers();
        });

        scopedIt("successfully called sendTwoFactorAuthenticationCode for recovery method", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            wrapper.vm.form.values = { method: "recovery" };
            vi.useFakeTimers();
            await wrapper.vm.handleSendCode();
            expect(userStore.sendTwoFactorAuthenticationCode).toHaveBeenCalledWith({ method: "recovery" });
            expect(toastMock.success).toHaveBeenCalledWith(expect.stringContaining("recovery"), expect.any(Object));
            vi.clearAllTimers();
            vi.useRealTimers();
        });

        scopedIt("ignores handleSendCode while cooldown active", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            wrapper.vm.form.values = { method: "sms" };
            vi.useFakeTimers();
            await wrapper.vm.handleSendCode();
            await wrapper.vm.handleSendCode();
            expect(userStore.sendTwoFactorAuthenticationCode).toHaveBeenCalledTimes(1);
            expect(wrapper.vm.cooldownSeconds).toBe(60);
            expect(vi.getTimerCount()).toBe(1);
            vi.clearAllTimers();
            vi.useRealTimers();
        });

        scopedIt("clears cooldown timer on unmount", async () => {
            const wrapper = mount(ViewTwoFactorAuth);
            wrapper.vm.form.values = { method: "sms" };
            vi.useFakeTimers();
            await wrapper.vm.handleSendCode();
            expect(vi.getTimerCount()).toBe(1);
            wrapper.unmount();
            expect(vi.getTimerCount()).toBe(0);
            vi.useRealTimers();
        });
    });
});
