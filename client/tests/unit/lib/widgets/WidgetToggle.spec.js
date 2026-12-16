import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, reactive } from "vue";

const QA = "widget-toggle";
const QA_SEL = `[data-qa='${QA}']`;
const WORD_SEL = "[data-qa='widget-toggle-value-label']";

const ControlSwitchStub = defineComponent({
    name: "ControlSwitchStub",
    props: ["modelValue", "id", "disabled", "name"],
    emits: ["update:modelValue", "focus", "blur"],
    setup(props, { emit, attrs }) {
        return () =>
            h("button", {
                id: props.id,
                disabled: props.disabled,
                name: props.name,
                role: "switch",
                "aria-checked": String(!!props.modelValue),
                ...attrs,
                onFocus: () => emit("focus"),
                onBlur: () => emit("blur"),
                onClick: () => emit("update:modelValue", !props.modelValue),
            });
    },
});
vi.mock("@vueda/controls/switch/Switch.vue", () => ({ default: ControlSwitchStub }));

let widgetContext;
const mockedUseWidget = vi.fn(() => {
    widgetContext = {
        state: reactive({
            combinedValue: false,
            disabled: false,
            validationState: reactive({ invalid: false }),
            combinedName: "test-name",
            required: false,
        }),
        blur: vi.fn(),
        focus: vi.fn(),
    };
    return widgetContext;
});
vi.mock("@vueda/use/useWidget.js", () => ({
    WIDGET_EMITS: ["update:modelValue"],
    WIDGET_PROPS: {},
    useWidget: mockedUseWidget,
}));

const importComponent = () => import("@vueda/widgets/WidgetToggle.vue");

describe("lib/widgets/WidgetToggle.vue", () => {
    let WidgetToggle;

    beforeEach(async () => {
        WidgetToggle = (await importComponent()).default;
        mockedUseWidget.mockClear();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe("Rendering", () => {
        scopedIt("renders a Switch element", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).element.tagName).toBe("BUTTON");
        });

        scopedIt("sets data-qa attribute on the root control", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).exists()).toBe(true);
        });
    });

    describe("Field context integration", () => {
        scopedIt("applies fieldId from field context to the control id", async () => {
            const fc = { state: reactive({ fieldId: "field-123" }) };
            const wrapper = mount(WidgetToggle, {
                global: { provide: { [FieldContextSymbol]: fc } },
            });
            expect(wrapper.get(QA_SEL).attributes("id")).toBe("field-123");
        });

        scopedIt("renders without field context (id is undefined)", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("id")).toBeUndefined();
        });
    });

    describe("Widget state bindings", () => {
        scopedIt("binds v-model to widgetContext.state.combinedValue", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("aria-checked")).toBe("false");
            widgetContext.state.combinedValue = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("aria-checked")).toBe("true");
        });

        scopedIt("applies disabled state", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("disabled")).toBeUndefined();
            widgetContext.state.disabled = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).element.disabled).toBe(true);
        });

        scopedIt("applies combinedName to name attribute", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("name")).toBe("test-name");
        });
    });

    describe("Accessibility attributes", () => {
        scopedIt("applies aria-invalid when validation fails", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBeUndefined();
            widgetContext.state.validationState.invalid = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBe("true");
        });

        scopedIt("does not render aria-invalid='false' when valid", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBeUndefined();
        });

        scopedIt("applies aria-required when required", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBeUndefined();
            widgetContext.state.required = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBe("true");
        });

        scopedIt("does not render aria-required='false' when not required", async () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBeUndefined();
        });
    });

    describe("Events", () => {
        scopedIt("calls widgetContext.blur on blur event", async () => {
            const wrapper = mount(WidgetToggle);
            await wrapper.get(QA_SEL).trigger("blur");
            expect(widgetContext.blur).toHaveBeenCalledTimes(1);
        });

        scopedIt("calls widgetContext.focus on focus event", async () => {
            const wrapper = mount(WidgetToggle);
            await wrapper.get(QA_SEL).trigger("focus");
            expect(widgetContext.focus).toHaveBeenCalledTimes(1);
        });
    });

    describe("Value word", () => {
        const mountInField = (rendersShell, options = {}) =>
            mount(WidgetToggle, {
                ...options,
                global: {
                    provide: { [FieldContextSymbol]: { state: reactive({ fieldId: "field-1", rendersShell }) } },
                },
            });

        scopedIt("shows No when off and Yes after the switch flips on", async () => {
            const wrapper = mountInField(true);
            expect(wrapper.get(WORD_SEL).text()).toBe("No");
            await wrapper.get(QA_SEL).trigger("click");
            expect(widgetContext.state.combinedValue).toBe(true);
            expect(wrapper.get(WORD_SEL).text()).toBe("Yes");
        });

        scopedIt("shows the off word for an unset value", async () => {
            const wrapper = mountInField(true);
            widgetContext.state.combinedValue = null;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(WORD_SEL).text()).toBe("No");
        });

        scopedIt("hides the word from assistive technology and keeps it out of the switch", () => {
            const wrapper = mountInField(true);
            const word = wrapper.get(WORD_SEL);
            expect(word.attributes("aria-hidden")).toBe("true");
            expect(wrapper.get(QA_SEL).element.contains(word.element)).toBe(false);
        });

        scopedIt("shows the words from trueLabel and falseLabel", async () => {
            const wrapper = mountInField(true, { props: { trueLabel: "On", falseLabel: "Off" } });
            expect(wrapper.get(WORD_SEL).text()).toBe("Off");
            await wrapper.get(QA_SEL).trigger("click");
            expect(wrapper.get(WORD_SEL).text()).toBe("On");
        });

        scopedIt("shows the label of the option that matches the value", async () => {
            const options = [
                { value: true, label: "Submitted" },
                { value: false, label: "Draft" },
            ];
            const wrapper = mountInField(true, { props: { options } });
            expect(wrapper.get(WORD_SEL).text()).toBe("Draft");
            await wrapper.get(QA_SEL).trigger("click");
            expect(wrapper.get(WORD_SEL).text()).toBe("Submitted");
        });

        scopedIt("renders the bare switch when showValueLabel is false", () => {
            const wrapper = mountInField(true, { props: { showValueLabel: false } });
            expect(wrapper.find(WORD_SEL).exists()).toBe(false);
            expect(wrapper.element).toBe(wrapper.get(QA_SEL).element);
        });

        scopedIt("renders the bare switch when the field renders no shell", () => {
            const wrapper = mountInField(false);
            expect(wrapper.find(WORD_SEL).exists()).toBe(false);
            expect(wrapper.element).toBe(wrapper.get(QA_SEL).element);
        });

        scopedIt("shows the word without a field context", () => {
            const wrapper = mount(WidgetToggle);
            expect(wrapper.get(WORD_SEL).text()).toBe("No");
        });
    });

    describe("Attribute passthrough", () => {
        scopedIt("passes through non-class attrs via v-bind=$attrs", async () => {
            const wrapper = mount(WidgetToggle, {
                attrs: { "aria-label": "toggle field", "data-testid": "my-toggle" },
            });
            const el = wrapper.get(QA_SEL);
            expect(el.attributes("aria-label")).toBe("toggle field");
            expect(el.attributes("data-testid")).toBe("my-toggle");
        });
    });
});
