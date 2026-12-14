import { CalendarDate, CalendarDateTime, resetLocalTimeZone, setLocalTimeZone } from "@internationalized/date";
import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { defineComponent, h, reactive } from "vue";

const QA = "widget-date-range-field";
const QA_SEL = `[data-qa='${QA}']`;
const QA_TRIGGER_SEL = `[data-qa='${QA}-trigger']`;

const ControlDateRangeFieldStub = defineComponent({
    name: "ControlDateRangeFieldStub",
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
                slots.default
                    ? slots.default({
                          segments: {
                              start: [{ part: "day", value: "1" }],
                              end: [{ part: "day", value: "2" }],
                          },
                      })
                    : undefined,
            );
    },
});

const ControlDateRangeFieldInputStub = defineComponent({
    name: "ControlDateRangeFieldInputStub",
    props: ["part", "type"],
    setup(props, { attrs }) {
        return () => h("span", { "data-part": props.part, "data-type": props.type, ...attrs });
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

const ControlRangeCalendarStub = defineComponent({
    name: "ControlRangeCalendarStub",
    props: ["modelValue", "minValue", "maxValue", "locale", "disabled"],
    emits: ["update:modelValue"],
    setup(props, { attrs }) {
        return () => h("div", { "data-range-calendar": "true", ...attrs });
    },
});

vi.mock("@vueda/controls/date-range-field/DateRangeField.vue", () => ({ default: ControlDateRangeFieldStub }));
vi.mock("@vueda/controls/date-range-field/DateRangeFieldInput.vue", () => ({
    default: ControlDateRangeFieldInputStub,
}));

vi.mock("@vueda/shell/popover/Popover.vue", () => ({ default: ShellPopoverStub }));
vi.mock("@vueda/shell/popover/PopoverContent.vue", () => ({ default: ShellPopoverContentStub }));
vi.mock("@vueda/shell/popover/PopoverTrigger.vue", () => ({ default: ShellPopoverTriggerStub }));

vi.mock("@vueda/controls/range-calendar/RangeCalendar.vue", () => ({ default: ControlRangeCalendarStub }));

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

const importComponent = () => import("@vueda/widgets/WidgetDateRangeField.vue");

describe("lib/widgets/WidgetDateRangeField.vue", () => {
    let WidgetDateRangeField;

    beforeEach(async () => {
        WidgetDateRangeField = (await importComponent()).default;
        mockedUseWidget.mockClear();
        setLocalTimeZone("America/Edmonton");
    });

    afterEach(() => {
        resetLocalTimeZone();
        vi.clearAllMocks();
    });

    describe("Rendering", () => {
        scopedIt("renders a DateRangeField element", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).element.tagName).toBe("DIV");
        });

        scopedIt("sets data-qa attribute on the root control", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).exists()).toBe(true);
        });

        scopedIt("renders calendar trigger button", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_TRIGGER_SEL).exists()).toBe(true);
        });
    });

    describe("Field context integration", () => {
        scopedIt("applies fieldId from field context to the control id", async () => {
            const fc = { state: reactive({ fieldId: "field-456" }) };
            const wrapper = mount(WidgetDateRangeField, {
                global: { provide: { [FieldContextSymbol]: fc } },
            });
            expect(wrapper.get(QA_SEL).attributes("id")).toBe("field-456");
        });

        scopedIt("renders without field context (id is undefined)", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).attributes("id")).toBeUndefined();
        });
    });

    describe("Widget state bindings", () => {
        scopedIt("applies disabled state", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).attributes("disabled")).toBeUndefined();
            widgetContext.state.disabled = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("disabled")).toBe("true");
        });

        scopedIt("applies combinedName to name attribute", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).attributes("name")).toBe("test-name");
        });
    });

    describe("Accessibility attributes", () => {
        scopedIt("applies aria-invalid when validation fails", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBeUndefined();
            widgetContext.state.validationState.invalid = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBe("true");
        });

        scopedIt("does not render aria-invalid='false' when valid", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).attributes("aria-invalid")).toBeUndefined();
        });

        scopedIt("applies aria-required when required", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBeUndefined();
            widgetContext.state.required = true;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBe("true");
        });

        scopedIt("does not render aria-required='false' when not required", async () => {
            const wrapper = mount(WidgetDateRangeField);
            expect(wrapper.get(QA_SEL).attributes("aria-required")).toBeUndefined();
        });
    });

    describe("Events", () => {
        scopedIt("calls widgetContext.blur on blur event", async () => {
            const wrapper = mount(WidgetDateRangeField);
            await wrapper.get(QA_SEL).trigger("blur");
            expect(widgetContext.blur).toHaveBeenCalledTimes(1);
        });

        scopedIt("calls widgetContext.focus on focus event", async () => {
            const wrapper = mount(WidgetDateRangeField);
            await wrapper.get(QA_SEL).trigger("focus");
            expect(widgetContext.focus).toHaveBeenCalledTimes(1);
        });
    });

    describe("Value conversion", () => {
        const controlValue = (wrapper) => wrapper.getComponent(ControlDateRangeFieldStub).props("modelValue");

        const setCombinedValue = async (raw) => {
            widgetContext.state.combinedValue = raw;
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
        };

        scopedIt("converts range object with lower/upper to rangeValue with start/end", async () => {
            const wrapper = mount(WidgetDateRangeField);
            await setCombinedValue({ lower: "2025-03-30", upper: "2025-04-05" });
            const { start, end } = controlValue(wrapper);
            expect(start).toBeInstanceOf(CalendarDate);
            expect(start.toString()).toBe("2025-03-30");
            expect(end.toString()).toBe("2025-04-05");
        });

        scopedIt("converts null combinedValue to undefined rangeValue", async () => {
            const wrapper = mount(WidgetDateRangeField);
            await setCombinedValue(null);
            expect(controlValue(wrapper)).toBeUndefined();
        });

        scopedIt("converts datetime range strings without an offset at the same wall-clock time", async () => {
            const wrapper = mount(WidgetDateRangeField, { props: { granularity: "minute" } });
            await setCombinedValue({ lower: "2025-03-30T14:30", upper: "2025-04-05T16:00" });
            const { start, end } = controlValue(wrapper);
            expect(start).toBeInstanceOf(CalendarDateTime);
            expect(start.toString()).toBe("2025-03-30T14:30:00");
            expect(end.toString()).toBe("2025-04-05T16:00:00");
        });

        scopedIt("shows datetime range bounds with Z and a numeric offset in the local time zone", async () => {
            const wrapper = mount(WidgetDateRangeField, { props: { granularity: "minute" } });
            await setCombinedValue({ lower: "2026-01-15T14:00:00Z", upper: "2026-01-16T14:00:00-04:00" });
            const { start, end } = controlValue(wrapper);
            expect(start.toString()).toBe("2026-01-15T07:00:00");
            expect(end.toString()).toBe("2026-01-16T11:00:00");
        });

        scopedIt("writes loaded datetime range bounds back as the same instants", async () => {
            const lower = "2026-01-15T14:00:00Z";
            const upper = "2026-01-16T14:00:00-07:00";
            const wrapper = mount(WidgetDateRangeField, { props: { granularity: "minute" } });
            await setCombinedValue({ lower, upper });
            const ctrl = wrapper.getComponent(ControlDateRangeFieldStub);
            ctrl.vm.$emit("update:modelValue", controlValue(wrapper));
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(new Date(widgetContext.state.combinedValue.lower).getTime()).toBe(new Date(lower).getTime());
            expect(new Date(widgetContext.state.combinedValue.upper).getTime()).toBe(new Date(upper).getTime());
        });

        scopedIt("setting rangeValue updates combinedValue back to lower/upper", async () => {
            const wrapper = mount(WidgetDateRangeField);
            const ctrl = wrapper.getComponent(ControlDateRangeFieldStub);
            ctrl.vm.$emit("update:modelValue", {
                start: new CalendarDate(2025, 6, 1),
                end: new CalendarDate(2025, 6, 15),
            });
            const { nextTick } = await vi.importActual("vue");
            await nextTick();
            expect(widgetContext.state.combinedValue).toEqual({
                lower: "2025-06-01",
                upper: "2025-06-15",
            });
        });
    });

    describe("Attribute passthrough", () => {
        scopedIt("passes through non-class attrs via v-bind=$attrs", async () => {
            const wrapper = mount(WidgetDateRangeField, {
                attrs: { "aria-label": "date range field", "data-testid": "my-range" },
            });
            const el = wrapper.get(QA_SEL);
            expect(el.attributes("aria-label")).toBe("date range field");
            expect(el.attributes("data-testid")).toBe("my-range");
        });
    });
});
