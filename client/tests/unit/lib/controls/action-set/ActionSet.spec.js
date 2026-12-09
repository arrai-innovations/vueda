import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import ActionSet from "@vueda/controls/action-set/ActionSet.vue";
import Button from "@vueda/controls/button/Button.vue";
import { h, nextTick, ref } from "vue";

const mountSet = (hasPrimary, buttonProps = {}) =>
    mount({
        setup() {
            return () => h(ActionSet, { hasPrimary: hasPrimary.value }, () => h(Button, buttonProps, () => "Export"));
        },
    });

describe("lib/controls/action-set/ActionSet.vue", () => {
    scopedIt("renders no element of its own", () => {
        const wrapper = mountSet(ref(false));
        expect(wrapper.html()).toMatch(/^<button[^>]*>Export<\/button>$/);
    });

    scopedIt("gives its buttons a neutral fill when the group holds a primary action", () => {
        const button = mountSet(ref(true)).get("button");
        expect(button.attributes("data-tone")).toBe("neutral");
        expect(button.attributes("data-emphasis")).toBe("fill");
        expect(button.classes()).toContain("bg-secondary");
    });

    scopedIt("gives its buttons a neutral outline when the group holds no primary action", () => {
        const button = mountSet(ref(false)).get("button");
        expect(button.attributes("data-tone")).toBe("neutral");
        expect(button.attributes("data-emphasis")).toBe("outline");
        expect(button.classes()).not.toContain("bg-secondary");
    });

    scopedIt("updates its buttons when the primary state changes", async () => {
        const hasPrimary = ref(false);
        const wrapper = mountSet(hasPrimary);
        expect(wrapper.get("button").attributes("data-emphasis")).toBe("outline");
        hasPrimary.value = true;
        await nextTick();
        expect(wrapper.get("button").attributes("data-emphasis")).toBe("fill");
    });

    scopedIt("lets a button's explicit emphasis win over the default", () => {
        const button = mountSet(ref(true), { emphasis: "ghost" }).get("button");
        expect(button.attributes("data-emphasis")).toBe("ghost");
    });

    scopedIt("leaves a button outside any set at the neutral fill default", () => {
        const button = mount(Button).get("button");
        expect(button.attributes("data-emphasis")).toBe("fill");
    });
});
