import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { defineComponent, h, nextTick, ref } from "vue";

const ResponsiveMenuStub = defineComponent({
    name: "ResponsiveMenuStub",
    props: ["label", "triggerQa", "contentQa", "open", "align"],
    emits: ["update:open"],
    setup(props, { slots, emit, expose }) {
        const trigger = ref(null);
        expose({ triggerElement: () => trigger.value });
        return () =>
            h("div", [
                h(
                    "button",
                    { ref: trigger, "data-qa": props.triggerQa, onClick: () => emit("update:open", !props.open) },
                    [props.label, slots.indicator ? slots.indicator() : h("i", { "data-qa": "caret" })],
                ),
                // Like the real dialog, the panel takes focus itself and holds a Close button beside the slotted body.
                props.open
                    ? h("div", { "data-qa": "menu-panel", tabindex: "-1" }, [
                          h("div", { "data-qa": props.contentQa }, slots.default?.()),
                          h("button", { "data-qa": "menu-close", onClick: () => emit("update:open", false) }, "Close"),
                      ])
                    : null,
            ]);
    },
});
const FieldPickerMenuListStub = defineComponent({
    name: "FieldPickerMenuListStub",
    props: ["items", "qa"],
    emits: ["pick"],
    setup(props, { emit }) {
        return () =>
            h(
                "div",
                props.items.map((item) =>
                    h(
                        "button",
                        {
                            "data-qa": `${props.qa}-item`,
                            "data-value": item.value,
                            "data-group": item.group,
                            "aria-disabled": item.disabled ? "true" : undefined,
                            onClick: () => !item.disabled && emit("pick", item.value),
                        },
                        item.label,
                    ),
                ),
            );
    },
});

vi.mock("@vueda/display/responsive-menu/ResponsiveMenu.vue", () => ({ default: ResponsiveMenuStub }));
vi.mock("@vueda/display/field-picker/FieldPickerMenuList.vue", () => ({ default: FieldPickerMenuListStub }));

const { makeUseThemeMock } = await vi.hoisted(() => import("@tests/unit/themeStub.js"));
const mockedUseTheme = makeUseThemeMock({ slotResolver: (key) => key });
vi.mock("@vueda/use/useTheme.js", () => ({
    useTheme: mockedUseTheme,
    THEME_OVERRIDE_PROPS: {},
}));

let BulkActionsMenu;

beforeEach(async () => {
    BulkActionsMenu = (await import("@vueda/display/bulk-actions/BulkActionsMenu.vue")).default;
});

afterEach(() => {
    vi.clearAllMocks();
});

const bulkActions = [{ value: "delete", label: "Delete" }];
const transitions = [{ value: "approve", label: "Approve" }];

function mountMenu(props = {}, options = {}) {
    return mount(BulkActionsMenu, { props: { bulkActions, transitions, ...props }, ...options });
}
const trigger = (wrapper) => wrapper.get('[data-qa="bulk-actions-menu-trigger"]');
const openMenu = async (wrapper) => {
    await trigger(wrapper).trigger("click");
    await nextTick();
};
const items = (wrapper) => wrapper.findAll('[data-qa="bulk-actions-menu-item"]');

describe("lib/display/bulk-actions/BulkActionsMenu.vue", () => {
    scopedIt("lists the bulk actions, then the transitions, under their headings", async () => {
        const wrapper = mountMenu();
        await openMenu(wrapper);
        expect(items(wrapper).map((item) => [item.text(), item.attributes("data-group")])).toEqual([
            ["Delete", "Bulk actions"],
            ["Approve", "Workflow"],
        ]);
    });

    scopedIt("asks for a selection and lists every item as unavailable while nothing is selected", async () => {
        const wrapper = mountMenu();
        expect(trigger(wrapper).find('[data-qa="caret"]').exists()).toBe(true);
        await openMenu(wrapper);
        expect(wrapper.get('[data-qa="bulk-actions-menu-status"]').text()).toBe("Select rows to use these actions.");
        expect(items(wrapper).every((item) => item.attributes("aria-disabled") === "true")).toBe(true);
        await items(wrapper)[0].trigger("click");
        expect(wrapper.emitted("pick")).toBeUndefined();
    });

    scopedIt("shows the count on the trigger and in the menu once rows are selected", async () => {
        const wrapper = mountMenu({ selectedCount: 3 });
        const count = trigger(wrapper).get('[data-qa="bulk-actions-menu-count"]');
        expect(count.text()).toBe("3 selected");
        expect(count.get(".countLabel").text()).toBe("selected");
        expect(trigger(wrapper).find('[data-qa="caret"]').exists()).toBe(false);
        await openMenu(wrapper);
        expect(wrapper.get('[data-qa="bulk-actions-menu-status"]').text()).toBe("3 selected");
        expect(items(wrapper).every((item) => item.attributes("aria-disabled") === undefined)).toBe(true);
    });

    scopedIt("takes every text that it shows from its props", async () => {
        const wrapper = mountMenu({
            label: "Aktionen",
            bulkActionsHeading: "Massenaktionen",
            workflowHeading: "Ablauf",
            emptySelectionText: "Zeilen auswählen.",
            countLabel: "ausgewählt",
        });
        await openMenu(wrapper);
        expect(trigger(wrapper).text()).toBe("Aktionen");
        expect(wrapper.get('[data-qa="bulk-actions-menu-status"]').text()).toBe("Zeilen auswählen.");
        expect(items(wrapper).map((item) => item.attributes("data-group"))).toEqual(["Massenaktionen", "Ablauf"]);

        await wrapper.setProps({ selectedCount: 2 });
        expect(trigger(wrapper).get('[data-qa="bulk-actions-menu-count"]').text()).toBe("2 ausgewählt");
        expect(wrapper.get('[data-qa="bulk-actions-menu-status"]').text()).toBe("2 ausgewählt");
    });

    scopedIt("emits pick with the action's name and closes when an item is chosen", async () => {
        const wrapper = mountMenu({ selectedCount: 1 });
        await openMenu(wrapper);
        await items(wrapper)[1].trigger("click");
        await nextTick();
        expect(wrapper.emitted("pick")).toEqual([["approve"]]);
        expect(wrapper.find('[data-qa="bulk-actions-menu-content"]').exists()).toBe(false);
    });

    scopedIt("keeps its items fixed while the menu is open", async () => {
        const wrapper = mountMenu();
        await openMenu(wrapper);
        await wrapper.setProps({ transitions: [...transitions, { value: "reject", label: "Reject" }] });
        expect(items(wrapper).map((item) => item.attributes("data-value"))).toEqual(["delete", "approve"]);

        await openMenu(wrapper); // closes
        await openMenu(wrapper);
        expect(items(wrapper).map((item) => item.attributes("data-value"))).toEqual(["delete", "approve", "reject"]);
    });

    scopedIt("moves focus to its trigger and reports focus on the trigger or inside the menu", async () => {
        const wrapper = mountMenu({}, { attachTo: document.body });
        expect(wrapper.vm.hasFocus()).toBe(false);
        wrapper.vm.focus();
        expect(document.activeElement).toBe(trigger(wrapper).element);
        expect(wrapper.vm.hasFocus()).toBe(true);

        await openMenu(wrapper);
        items(wrapper)[0].element.focus();
        expect(wrapper.vm.hasFocus()).toBe(true);
        wrapper.unmount();
    });

    scopedIt("reports focus on the parts of the open menu around its body", async () => {
        const wrapper = mountMenu({}, { attachTo: document.body });
        await openMenu(wrapper);
        for (const qa of ["menu-panel", "menu-close"]) {
            const part = wrapper.get(`[data-qa="${qa}"]`);
            part.element.focus();
            expect(document.activeElement).toBe(part.element);
            expect(wrapper.vm.hasFocus()).toBe(true);
        }

        await wrapper.get('[data-qa="menu-close"]').trigger("click");
        await nextTick();
        expect(wrapper.vm.hasFocus()).toBe(false);
        wrapper.unmount();
    });
});
