import { CalendarDate, Time } from "@internationalized/date";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";
import { storeModelInfo } from "@vueda/stores/storeModelInfo.js";
import { getAppModelDotName } from "@vueda/utils/case.js";
import ViewCreate from "@vueda/views/ViewCreate.vue";
import { createPinia, setActivePinia } from "pinia";
import { userEvent } from "vitest/browser";
import { ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

enableAutoUnmount(afterEach);

// A calendar opens at the current month, so pin it to the month of the limit.
beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date(2031, 2, 15, 12) });
});
afterEach(() => {
    vi.useRealTimers();
});

const BOOKING = { app: "shop", model: "booking" };
const LIMIT = new CalendarDate(2031, 3, 15);
const BEFORE = "2031-03-10";
const AFTER = "2031-03-20";
const ROUTES = ["model config", "the view prop"];

const field = (label, typeSerializer, typeModel = typeSerializer) => ({
    label,
    typeSerializer,
    typeModel,
    many: false,
    required: false,
    readOnly: false,
});

const bookingInfo = {
    appLabel: "shop",
    model: "booking",
    verboseName: "Booking",
    verboseNamePlural: "Bookings",
    pk: "id",
    lookupField: "id",
    fields: {
        starts_on: field("Starts on", "DateField"),
        stay: field("Stay", "RangeField", "DateRangeField"),
        arrives_at: field("Arrives at", "TimeField"),
        lines: { ...field("Lines", "ManyRelatedField"), many: true },
    },
    expand: [
        {
            name: "lines",
            appLabel: "shop",
            model: "line",
            many: true,
            readOnly: false,
            f: { due_on: field("Due on", "DateField") },
        },
    ],
    actions: [{ name: "create", detail: false, bulk: false, methodNames: ["post"] }],
    permissions: [],
};

const renderError = () => document.querySelector("[data-qa=field-renderer-error]");

/**
 * Mounts the real create view with the real model config store. Only the model info is preset.
 *
 * @param {object} options
 * @param {string} options.route - The entry of `ROUTES` that carries `widgetProps`.
 * @param {object} options.widgetProps - The widget props by field name.
 * @param {string[]} [options.fields] - The fields that the form shows.
 * @param {object} [options.values] - The form values to set once the form has its initial values.
 * @param {string} [options.widget] - The `data-qa` of the widget to wait for.
 * @param {object} [options.config] - Extra model config.
 */
const mountCreate = async ({
    route,
    widgetProps,
    fields = ["starts_on"],
    values = {},
    widget = "widget-date-field",
    config = {},
}) => {
    const pinia = createPinia();
    setActivePinia(pinia);
    storeModelInfo().infos[getAppModelDotName(BOOKING)] = bookingInfo;
    const fromConfig = route === "model config";
    storeModelConfig().setConfig(BOOKING, { fields, ...config, ...(fromConfig ? { widgetProps } : {}) });
    const router = createRouter({
        history: createMemoryHistory(),
        routes: [{ path: "/:path(.*)*", component: { render: () => null } }],
    });
    const wrapper = mount(ViewCreate, {
        props: { ...BOOKING, ...(fromConfig ? {} : { widgetProps }) },
        attachTo: document.body,
        global: { plugins: [pinia, router] },
    });
    const formContext = wrapper.emitted("form-context")[0][0];
    // The form takes its initial values from the built config, so wait for that before setting values.
    await vi.waitFor(() => expect(storeModelConfig().builtConfigs).not.toEqual({}));
    await flushPromises();
    for (const [name, value] of Object.entries(values)) {
        formContext.updateValue(name, value);
    }
    // A widget loads on first use. A field that cannot render shows its error in place of the widget.
    await vi.waitFor(() => expect(document.querySelector(`[data-qa=${widget}]`) ?? renderError()).toBeTruthy());
    await flushPromises();
    return wrapper;
};

const calendarDay = (date) => document.querySelector(`[data-reka-calendar-cell-trigger][data-value="${date}"]`);

const openCalendar = async (trigger = "widget-date-field-trigger") => {
    await userEvent.click(document.querySelector(`[data-qa=${trigger}]`));
    await vi.waitFor(() => expect(document.querySelector("[data-reka-calendar-cell-trigger]")).toBeTruthy());
};

const expectDisabledDays = ({ disabled, enabled }) => {
    expect(calendarDay(disabled).hasAttribute("data-disabled")).toBe(true);
    expect(calendarDay(LIMIT.toString()).hasAttribute("data-disabled")).toBe(false);
    expect(calendarDay(enabled).hasAttribute("data-disabled")).toBe(false);
};

describe.each(ROUTES)("date limits from %s", (route) => {
    describe.each([
        { limit: "minValue", disabled: BEFORE, enabled: AFTER },
        { limit: "maxValue", disabled: AFTER, enabled: BEFORE },
    ])("$limit", ({ limit, disabled, enabled }) => {
        const widgetProps = { starts_on: { [limit]: LIMIT } };

        it("renders a value outside the limit and disables the days outside it", async () => {
            const wrapper = await mountCreate({ route, widgetProps, values: { starts_on: disabled } });

            expect(renderError()).toBeNull();
            expect(wrapper.findComponent({ name: "WidgetDateField" }).props(limit)).toBeInstanceOf(CalendarDate);
            await openCalendar();
            expect(calendarDay(disabled).hasAttribute("data-selected")).toBe(true);
            expectDisabledDays({ disabled, enabled });
        });

        it("opens the calendar of an empty field", async () => {
            await mountCreate({ route, widgetProps });

            expect(renderError()).toBeNull();
            await openCalendar();
            expectDisabledDays({ disabled, enabled });
        });
    });

    it("unwraps a ref inside the widget props", async () => {
        const wrapper = await mountCreate({ route, widgetProps: { starts_on: { granularity: ref("minute") } } });

        expect(wrapper.findComponent({ name: "WidgetDateField" }).props("granularity")).toBe("minute");
    });

    it("limits a date range field", async () => {
        await mountCreate({
            route,
            fields: ["stay"],
            widget: "widget-date-range-field",
            widgetProps: { stay: { minValue: LIMIT } },
            values: { stay: { lower: AFTER, upper: "2031-03-22" } },
        });

        expect(renderError()).toBeNull();
        await openCalendar("widget-date-range-field-trigger");
        expectDisabledDays({ disabled: BEFORE, enabled: AFTER });
    });

    it("limits a time field", async () => {
        const wrapper = await mountCreate({
            route,
            fields: ["arrives_at"],
            widget: "widget-time-field",
            widgetProps: { arrives_at: { minValue: new Time(9) } },
            values: { arrives_at: "08:00:00" },
        });

        expect(renderError()).toBeNull();
        expect(wrapper.findComponent({ name: "WidgetTimeField" }).props("minValue")).toBeInstanceOf(Time);
        expect(document.querySelector("[data-qa=widget-time-field]").hasAttribute("data-invalid")).toBe(true);
    });

    it("limits a date field in an inline row", async () => {
        await mountCreate({
            route,
            fields: ["lines"],
            config: { expand: ["lines"] },
            widgetProps: { "lines.due_on": { minValue: LIMIT } },
            values: { lines: [{ due_on: BEFORE }] },
        });

        expect(renderError()).toBeNull();
        await openCalendar();
        expectDisabledDays({ disabled: BEFORE, enabled: AFTER });
    });
});
