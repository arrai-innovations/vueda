import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import Toggle from "@vueda/controls/toggle/Toggle.vue";

// Reka UI's Toggle renders a Fragment (the button, and a hidden input for a named toggle in a
// form), so the button is not the component's root element.
const button = (wrapper) => wrapper.find("button");

describe("lib/controls/toggle/Toggle.vue", () => {
    describe("pressed state", () => {
        scopedIt("reflects controlled pressed changes and emits the requested next value", async () => {
            const wrapper = mount(Toggle, { props: { pressed: true } });
            expect(button(wrapper).attributes("data-state")).toBe("on");
            expect(button(wrapper).attributes("aria-pressed")).toBe("true");

            await button(wrapper).trigger("click");
            expect(wrapper.emitted("update:pressed")).toEqual([[false]]);
            expect(button(wrapper).attributes("data-state")).toBe("on");

            await wrapper.setProps({ pressed: false });
            expect(button(wrapper).attributes("data-state")).toBe("off");
            expect(button(wrapper).attributes("aria-pressed")).toBe("false");
        });

        scopedIt("starts from defaultPressed and toggles without a controlled prop", async () => {
            const wrapper = mount(Toggle, { props: { defaultPressed: true } });
            expect(button(wrapper).attributes("data-state")).toBe("on");
            await button(wrapper).trigger("click");
            expect(button(wrapper).attributes("data-state")).toBe("off");
            await button(wrapper).trigger("click");
            expect(button(wrapper).attributes("data-state")).toBe("on");
            expect(wrapper.emitted("update:pressed")).toEqual([[false], [true]]);
        });

        scopedIt("preserves a disabled pressed value without emitting a change", async () => {
            const wrapper = mount(Toggle, { props: { defaultPressed: true, disabled: true } });
            expect(button(wrapper).attributes("data-state")).toBe("on");
            await button(wrapper).trigger("click");
            expect(button(wrapper).attributes("data-state")).toBe("on");
            expect(wrapper.emitted("update:pressed")).toBeUndefined();
        });
    });

    describe("rendering", () => {
        scopedIt("always has data-slot=toggle", () => {
            const wrapper = mount(Toggle);
            expect(button(wrapper).attributes("data-slot")).toBe("toggle");
        });

        scopedIt("applies default variant and size classes", () => {
            const wrapper = mount(Toggle);
            expect(button(wrapper).classes()).toContain("inline-flex");
            expect(button(wrapper).classes()).toContain("h-vueda-control");
        });

        scopedIt("applies outline variant classes", () => {
            const wrapper = mount(Toggle, { props: { variant: "outline" } });
            expect(button(wrapper).classes()).toContain("hairline");
            expect(button(wrapper).classes()).toContain("hairline-border-strong");
            expect(button(wrapper).classes()).toContain("hover:hairline-foreground");
        });

        scopedIt("applies sm size classes", () => {
            const wrapper = mount(Toggle, { props: { size: "sm" } });
            expect(button(wrapper).classes()).toContain("h-vueda-control-sm");
        });

        scopedIt("applies lg size classes", () => {
            const wrapper = mount(Toggle, { props: { size: "lg" } });
            expect(button(wrapper).classes()).toContain("h-vueda-control-lg");
        });

        scopedIt("merges custom class while preserving base classes", () => {
            const wrapper = mount(Toggle, { props: { class: "my-custom-class" } });
            expect(button(wrapper).classes()).toContain("my-custom-class");
            expect(button(wrapper).classes()).toContain("inline-flex");
        });

        scopedIt("renders slot content", () => {
            const wrapper = mount(Toggle, { slots: { default: "Toggle me" } });
            expect(wrapper.text()).toBe("Toggle me");
        });
    });
});
