import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { defineComponent, h } from "vue";

const { isMobileState } = await vi.hoisted(async () => {
    const { ref: vueRef } = await import("vue");
    return { isMobileState: vueRef(false) };
});

const PassThroughStub = (name) =>
    defineComponent({
        name,
        inheritAttrs: false,
        setup(_, { slots, attrs }) {
            return () => h("div", { ...attrs }, slots.default ? slots.default() : null);
        },
    });

const ButtonStub = defineComponent({
    name: "ButtonStub",
    inheritAttrs: false,
    emits: ["click"],
    setup(_, { emit, slots, attrs }) {
        return () => h("button", { ...attrs, onClick: () => emit("click") }, slots.default ? slots.default() : null);
    },
});

const DialogStub = defineComponent({
    name: "DialogStub",
    inheritAttrs: false,
    props: ["open"],
    emits: ["update:open"],
    setup(_, { slots, attrs }) {
        return () => h("div", { ...attrs }, slots.default ? slots.default() : null);
    },
});

vi.mock("@vueda/controls/button/Button.vue", () => ({ default: ButtonStub }));
vi.mock("@vueda/shell/popover/Popover.vue", () => ({ default: PassThroughStub("PopoverStub") }));
vi.mock("@vueda/shell/popover/PopoverContent.vue", () => ({ default: PassThroughStub("PopoverContentStub") }));
vi.mock("@vueda/shell/popover/PopoverTrigger.vue", () => ({ default: PassThroughStub("PopoverTriggerStub") }));
vi.mock("@vueda/shell/dialog/Dialog.vue", () => ({ default: DialogStub }));
vi.mock("@vueda/shell/dialog/DialogContent.vue", () => ({ default: PassThroughStub("DialogContentStub") }));
vi.mock("@vueda/shell/dialog/DialogHeader.vue", () => ({ default: PassThroughStub("DialogHeaderStub") }));
vi.mock("@vueda/shell/dialog/DialogTitle.vue", () => ({ default: PassThroughStub("DialogTitleStub") }));
vi.mock("@vueda/shell/dialog/DialogTrigger.vue", () => ({ default: PassThroughStub("DialogTriggerStub") }));
const CaretStub = defineComponent({
    name: "CaretStub",
    setup() {
        return () => h("i", { "data-qa": "caret" });
    },
});
vi.mock("@vueda/use/useIcons.js", () => ({
    ICON_OVERRIDE_PROPS: {},
    useIcons: () => (name) => (name === "caretDown" ? { component: CaretStub, props: {} } : null),
}));

vi.mock("@vueuse/core", async (importOriginal) => {
    const actual = await importOriginal();
    return { ...actual, useBreakpoints: () => ({ smaller: () => isMobileState }) };
});

const { makeUseThemeMock } = await vi.hoisted(() => import("@tests/unit/themeStub.js"));
const mockedUseTheme = makeUseThemeMock({ slotResolver: (key) => key });
vi.mock("@vueda/use/useTheme.js", () => ({
    useTheme: mockedUseTheme,
    THEME_OVERRIDE_PROPS: {},
}));

let ResponsiveMenu;

beforeEach(async () => {
    isMobileState.value = false;
    ResponsiveMenu = (await import("@vueda/display/responsive-menu/ResponsiveMenu.vue")).default;
});

afterEach(() => {
    vi.clearAllMocks();
});

function mountMenu(props = {}) {
    return mount(ResponsiveMenu, {
        props: { label: "Sort", triggerQa: "sort-control-trigger", contentQa: "sort-control-content", ...props },
        slots: { default: () => h("div", { "data-qa": "menu-body" }, "body") },
    });
}

describe("lib/display/responsive-menu/ResponsiveMenu.vue", () => {
    scopedIt("renders the popover shell on desktop and not the dialog", () => {
        isMobileState.value = false;
        const wrapper = mountMenu();
        expect(wrapper.findComponent({ name: "PopoverStub" }).exists()).toBe(true);
        expect(wrapper.findComponent({ name: "DialogStub" }).exists()).toBe(false);
        expect(wrapper.find('[data-qa="menu-body"]').exists()).toBe(true);
    });

    scopedIt("renders the full-screen dialog shell on mobile and not the popover", () => {
        isMobileState.value = true;
        const wrapper = mountMenu();
        expect(wrapper.findComponent({ name: "DialogStub" }).exists()).toBe(true);
        expect(wrapper.findComponent({ name: "PopoverStub" }).exists()).toBe(false);
        expect(wrapper.findComponent({ name: "DialogContentStub" }).classes()).toContain("dialog");
        expect(wrapper.find('[data-qa="menu-body"]').exists()).toBe(true);
    });

    scopedIt("teleports the trigger into the provided target element", () => {
        const target = document.createElement("div");
        document.body.appendChild(target);
        mountMenu({ triggerTarget: target });
        expect(target.querySelector('[data-qa="sort-control-trigger"]')).not.toBeNull();
        target.remove();
    });

    scopedIt("opens the dialog when the mobile trigger is clicked", async () => {
        isMobileState.value = true;
        const wrapper = mountMenu();
        expect(wrapper.findComponent({ name: "DialogStub" }).props("open")).toBe(false);
        await wrapper.find('[data-qa="sort-control-trigger"]').trigger("click");
        expect(wrapper.findComponent({ name: "DialogStub" }).props("open")).toBe(true);
    });

    for (const isMobile of [false, true]) {
        scopedIt(`replaces the caret with the indicator slot in the ${isMobile ? "dialog" : "popover"} trigger`, () => {
            isMobileState.value = isMobile;
            const wrapper = mount(ResponsiveMenu, {
                props: { label: "Actions", triggerQa: "actions-trigger" },
                slots: { indicator: () => h("span", { "data-qa": "indicator" }, "3") },
            });
            expect(wrapper.get('[data-qa="actions-trigger"] [data-qa="indicator"]').text()).toBe("3");
            expect(wrapper.find('[data-qa="caret"]').exists()).toBe(false);
        });
    }

    scopedIt("ends the trigger with the caret by default", () => {
        const wrapper = mountMenu();
        expect(wrapper.find('[data-qa="sort-control-trigger"] [data-qa="caret"]').exists()).toBe(true);
    });

    for (const isMobile of [false, true]) {
        scopedIt(`replaces the label with the label slot in the ${isMobile ? "dialog" : "popover"} trigger`, () => {
            isMobileState.value = isMobile;
            const wrapper = mount(ResponsiveMenu, {
                props: { label: "Columns", triggerQa: "columns-trigger" },
                slots: { label: () => "Fields" },
            });
            expect(wrapper.get('[data-qa="columns-trigger"]').text()).toBe("Fields");
        });
    }

    scopedIt("heads the dialog with the title, then the label slot, then the label", () => {
        isMobileState.value = true;
        const heading = (props, slots) =>
            mount(ResponsiveMenu, { props: { label: "Columns", ...props }, slots })
                .findComponent({ name: "DialogTitleStub" })
                .text();
        expect(heading({ title: "Pick columns" }, { label: () => "Fields" })).toBe("Pick columns");
        expect(heading({}, { label: () => "Fields" })).toBe("Fields");
        expect(heading({}, {})).toBe("Columns");
    });

    scopedIt("returns the trigger element from its exposed triggerElement()", () => {
        const wrapper = mountMenu();
        expect(wrapper.vm.triggerElement()).toBe(wrapper.get('[data-qa="sort-control-trigger"]').element);
    });
});
