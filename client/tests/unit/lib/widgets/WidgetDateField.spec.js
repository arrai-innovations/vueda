import { CalendarDate, CalendarDateTime, resetLocalTimeZone, setLocalTimeZone } from "@internationalized/date";
import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, reactive } from "vue";

const QA = "widget-date-field";
const QA_SEL = `[data-qa='${QA}']`;
const QA_TRIGGER_SEL = `[data-qa='${QA}-trigger']`;

const ControlDateFieldStub = defineComponent({
    name: "ControlDateFieldStub",
    props: ["modelValue", "id", "disabled", "name", "granularity"],
    emits: ["update:modelValue", "focus", "blur"],
    setup(props, { emit, attrs, slots }) {
        return () =>
            h(
                "div",
                {
                    id: props.id,
                    disabled: props.disabled || undefined,
                    name: props.name,
                    "data-granularity": props.granularity,
                    ...attrs,
                    onFocus: () => emit("focus"),
                    onBlur: () => emit("blur"),
                },
                slots.default ? slots.default({ segments: [{ part: "day", value: "1" }] }) : undefined,
            );
    },
});

const ControlDateFieldInputStub = defineComponent({
    name: "ControlDateFieldInputStub",
    props: ["part"],
    setup(props, { attrs }) {
        return () => h("span", { "data-part": props.part, ...attrs });
    },
});

const ShellPopoverStub = defineComponent({
    name: "ShellPopoverStub",
    props: ["open"],
    emits: ["update:open"],
    setup(_, { slots }) {
        return () => h("div", {}, slots.default ? slots.default() : undefined);
    },
});

const ShellPopoverContentStub = defineComponent({
    name: "ShellPopoverContentStub",
    setup(_, { slots }) {
        return () => h("div", {}, slots.default ? slots.default() : undefined);
    },
});

const ShellPopoverTriggerStub = defineComponent({
    name: "ShellPopoverTriggerStub",
    props: ["asChild"],
    setup(_, { slots }) {
        return () => h("div", {}, slots.default ? slots.default() : undefined);
    },
});

const ControlCalendarStub = defineComponent({
    name: "ControlCalendarStub",
    props: ["modelValue", "minValue", "maxValue", "locale", "disabled"],
    emits: ["update:modelValue"],
    setup(props, { attrs }) {
        return () => h("div", { "data-calendar": "true", ...attrs });
    },
});

vi.mock("@vueda/controls/date-field/DateField.vue", () => ({ default: ControlDateFieldStub }));
vi.mock("@vueda/controls/date-field/DateFieldInput.vue", () => ({ default: ControlDateFieldInputStub }));

vi.mock("@vueda/shell/popover/Popover.vue", () => ({ default: ShellPopoverStub }));
vi.mock("@vueda/shell/popover/PopoverContent.vue", () => ({ default: ShellPopoverContentStub }));
vi.mock("@vueda/shell/popover/PopoverTrigger.vue", () => ({ default: ShellPopoverTriggerStub }));

vi.mock("@vueda/controls/calendar/Calendar.vue", () => ({ default: ControlCalendarStub }));

let widgetContext;
const mockedUseWidget = vi.fn(() => {
    widgetContext = {
        state: reactive({
            combinedValue: null,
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

const importComponent = () => import("@vueda/widgets/WidgetDateField.vue");

describe("lib/widgets/WidgetDateField.vue", () => {
    let WidgetDateField;

    beforeEach(async () => {
        WidgetDateField = (await importComponent()).default;
        mockedUseWidget.mockClear();
        setLocalTimeZone("America/Edmonton");
    });

    afterEach(() => {
        resetLocalTimeZone();
        vi.clearAllMocks();
    });

    describe("Rendering", () => {
        scopedIt("renders a DateField element", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).element.tagName).toBe("DIV");
        });

        scopedIt("sets data-qa attribute on the root control", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).exists()).toBe(true);
        });

        scopedIt("renders calendar trigger button", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_TRIGGER_SEL).exists()).toBe(true);
        });
    });

    describe("Field context integration", () => {
        scopedIt("applies fieldId from field context to the control id", async () => {
            const fc = { state: reactive({ fieldId: "field-123" }) };
            const wrapper = mount(WidgetDateField, {
                global: { provide: { [FieldContextSymbol]: fc } },
            });
            expect(wrapper.get(QA_SEL).attributes("id")).toBe("field-123");
        });

        scopedIt("renders without field context (id is undefined)", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).attributes("id")).toBeUndefined();
        });
    });

    describe("Widget state bindings", () => {
        scopedIt("applies disabled state", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).attributes("disabled")).toBeUndefined();
            widgetContext.state.disabled = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("disabled")).toBe("true");
        });

        scopedIt("applies combinedName to name attribute", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).attributes("name")).toBe("test-name");
        });
    });

    describe("Accessibility attributes", () => {
        scopedIt("applies aria-invalid when validation fails", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBeUndefined();
            widgetContext.state.validationState.invalid = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBe("true");
        });

        scopedIt("does not render aria-invalid='false' when valid", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBeUndefined();
        });

        scopedIt("applies aria-required when required", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBeUndefined();
            widgetContext.state.required = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBe("true");
        });

        scopedIt("does not render aria-required='false' when not required", async () => {
            const wrapper = mount(WidgetDateField);
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBeUndefined();
        });
    });

    describe("Events", () => {
        scopedIt("calls widgetContext.blur on blur event", async () => {
            const wrapper = mount(WidgetDateField);
            await wrapper.get(QA_SEL).trigger("blur");
            expect(widgetContext.blur).toHaveBeenCalledTimes(1);
        });

        scopedIt("calls widgetContext.focus on focus event", async () => {
            const wrapper = mount(WidgetDateField);
            await wrapper.get(QA_SEL).trigger("focus");
            expect(widgetContext.focus).toHaveBeenCalledTimes(1);
        });
    });

    describe("Value conversion", () => {
        const controlValue = (wrapper) => wrapper.getComponent(ControlDateFieldStub).props("modelValue");

        const setCombinedValue = async (raw) => {
            widgetContext.state.combinedValue = raw;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
        };

        scopedIt("passes a date-only value to the control as a CalendarDate", async () => {
            const wrapper = mount(WidgetDateField);
            await setCombinedValue("2025-03-30");
            expect(controlValue(wrapper)).toBeInstanceOf(CalendarDate);
            expect(controlValue(wrapper).toString()).toBe("2025-03-30");
        });

        scopedIt("passes undefined to the control for a null value", async () => {
            const wrapper = mount(WidgetDateField);
            await setCombinedValue(null);
            expect(controlValue(wrapper)).toBeUndefined();
        });

        scopedIt("passes undefined to the control for an empty string", async () => {
            const wrapper = mount(WidgetDateField);
            await setCombinedValue("");
            expect(controlValue(wrapper)).toBeUndefined();
        });

        scopedIt("passes a datetime without an offset to the control at the same wall-clock time", async () => {
            const wrapper = mount(WidgetDateField, { props: { granularity: "minute" } });
            await setCombinedValue("2025-03-30T14:30");
            expect(controlValue(wrapper)).toBeInstanceOf(CalendarDateTime);
            expect(controlValue(wrapper).toString()).toBe("2025-03-30T14:30:00");
        });

        scopedIt("shows a datetime with Z in the local time zone", async () => {
            const wrapper = mount(WidgetDateField, { props: { granularity: "minute" } });
            await setCombinedValue("2026-01-15T14:00:00Z");
            expect(controlValue(wrapper).toString()).toBe("2026-01-15T07:00:00");
        });

        scopedIt("shows a datetime with a numeric offset in the local time zone", async () => {
            const wrapper = mount(WidgetDateField, { props: { granularity: "minute" } });
            await setCombinedValue("2026-01-15T14:00:00-04:00");
            expect(controlValue(wrapper).toString()).toBe("2026-01-15T11:00:00");
        });

        for (const raw of ["2026-01-15T14:00:00Z", "2026-01-15T14:00:00-07:00"]) {
            scopedIt(`writes the loaded value ${raw} back as the same instant`, async () => {
                const wrapper = mount(WidgetDateField, { props: { granularity: "minute" } });
                await setCombinedValue(raw);
                const ctrl = wrapper.getComponent(ControlDateFieldStub);
                ctrl.vm.$emit("update:modelValue", controlValue(wrapper));
                const { nextTick } = await vi.importActual("vue");
                await nextTick();
                expect(new Date(widgetContext.state.combinedValue).getTime()).toBe(new Date(raw).getTime());
            });
        }

        scopedIt("writes an edited datetime as the UTC instant for the local time zone", async () => {
            const wrapper = mount(WidgetDateField, { props: { granularity: "minute" } });
            const ctrl = wrapper.getComponent(ControlDateFieldStub);
            ctrl.vm.$emit("update:modelValue", new CalendarDateTime(2026, 1, 15, 9, 30));
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(widgetContext.state.combinedValue).toBe("2026-01-15T16:30:00.000Z");
        });

        scopedIt("writes an edited date as YYYY-MM-DD", async () => {
            const wrapper = mount(WidgetDateField);
            const ctrl = wrapper.getComponent(ControlDateFieldStub);
            ctrl.vm.$emit("update:modelValue", new CalendarDate(2025, 6, 1));
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(widgetContext.state.combinedValue).toBe("2025-06-01");
        });
    });

    describe("Attribute passthrough", () => {
        scopedIt("passes through non-class attrs via v-bind=$attrs", async () => {
            const wrapper = mount(WidgetDateField, {
                attrs: { "aria-label": "date field", "data-testid": "my-date" },
            });
            const el = wrapper.get(QA_SEL);
            expect(el.attributes("aria-label")).toBe("date field");
            expect(el.attributes("data-testid")).toBe("my-date");
        });
    });
});
