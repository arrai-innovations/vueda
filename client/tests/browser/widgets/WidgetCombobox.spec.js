import { enableAutoUnmount, mount } from "@vue/test-utils";
import WidgetCombobox from "@vueda/widgets/WidgetCombobox.vue";
import { createPinia } from "pinia";
import { userEvent } from "vitest/browser";
import { h, ref } from "vue";

// A failing test still unmounts, so its popup never leaks into the next test.
enableAutoUnmount(afterEach);

const LONG_LABEL = "Apex Components and Precision Fasteners Pty Ltd of Greater Western Sydney";
const OPTION_COUNT = 200;

// Every seventh label is long enough to wrap onto several lines in a 240px list.
const OPTIONS = Array.from({ length: OPTION_COUNT }, (_, index) => ({
    value: `option-${index}`,
    label: index % 7 === 3 ? `${index} ${LONG_LABEL}` : `Option ${index}`,
}));

// Sub-pixel rounding can put adjacent boxes a fraction of a pixel apart.
const TOLERANCE = 0.5;

const mountCombobox = (modelValue = null) => {
    const value = ref(modelValue);
    return mount(
        {
            render: () =>
                h("div", { style: { width: "240px", margin: "40px" } }, [
                    h(WidgetCombobox, {
                        contextless: true,
                        options: OPTIONS,
                        optionLabel: "label",
                        optionValue: "value",
                        modelValue: value.value,
                        "onUpdate:modelValue": (next) => {
                            value.value = next;
                        },
                    }),
                ]),
        },
        { attachTo: document.body, global: { plugins: [createPinia()] } },
    );
};

const nextFrame = () => new Promise((resolve) => requestAnimationFrame(() => resolve()));

// Two frames let the virtualizer measure the options it rendered and lay them out again.
const settle = async () => {
    await nextFrame();
    await nextFrame();
};

const virtualizer = () => document.querySelector("[data-reka-virtualizer]");
const viewport = () => virtualizer().parentElement;

// The rendered options in list order, each with its index and its box.
const renderedOptions = () =>
    [...virtualizer().querySelectorAll("[role=option]")]
        .map((element) => ({
            element,
            index: Number(element.dataset.index),
            rect: element.getBoundingClientRect(),
        }))
        .sort((a, b) => a.index - b.index);

const open = async (wrapper) => {
    await userEvent.click(wrapper.find("[data-qa=widget-combobox]").element);
    await vi.waitFor(() => expect(virtualizer()?.querySelector("[role=option]")).toBeTruthy());
    await settle();
};

const scrollViewportTo = async (top) => {
    viewport().scrollTop = top;
    viewport().dispatchEvent(new Event("scroll"));
    await settle();
    await settle();
};

// Each option starts where the previous one ends: no overlap and no gap. Reka UI keeps the
// highlighted option rendered after it scrolls out of view, so the rendered indices can skip.
// Only options with consecutive indices are neighbours.
const expectStacked = (options) => {
    let pairs = 0;
    for (let i = 1; i < options.length; i++) {
        const previous = options[i - 1];
        const current = options[i];
        if (current.index !== previous.index + 1) {
            continue;
        }
        pairs++;
        expect(
            Math.abs(current.rect.top - previous.rect.bottom),
            `option ${current.index} starts where option ${previous.index} ends`,
        ).toBeLessThanOrEqual(TOLERANCE);
    }
    expect(pairs, "adjacent options rendered").toBeGreaterThan(1);
};

// The highlighted option's index, and whether it lies fully inside the visible part of the list.
const highlightedOption = () => {
    const highlighted = virtualizer().querySelector("[data-highlighted]");
    if (!highlighted) {
        return null;
    }
    const optionRect = highlighted.getBoundingClientRect();
    const viewportRect = viewport().getBoundingClientRect();
    return {
        index: Number(highlighted.dataset.index),
        visible: optionRect.top >= viewportRect.top - TOLERANCE && optionRect.bottom <= viewportRect.bottom + TOLERANCE,
    };
};

describe("WidgetCombobox virtualized options", () => {
    it("makes every option as wide as the list", async () => {
        const wrapper = mountCombobox();
        await open(wrapper);

        const listRect = virtualizer().getBoundingClientRect();
        for (const option of renderedOptions()) {
            expect(Math.abs(option.rect.left - listRect.left), `option ${option.index} left edge`).toBeLessThanOrEqual(
                TOLERANCE,
            );
            expect(
                Math.abs(option.rect.right - listRect.right),
                `option ${option.index} right edge`,
            ).toBeLessThanOrEqual(TOLERANCE);
        }
    });

    it("puts the check mark at the trailing edge of the option", async () => {
        const wrapper = mountCombobox("option-1");
        await open(wrapper);

        // The indicator ends at the option's right padding, measured from the list's edge.
        const checked = virtualizer().querySelector("[role=option][data-state=checked]");
        const indicator = checked.querySelector("svg");
        const paddingRight = Number.parseFloat(getComputedStyle(checked).paddingRight);
        const listRight = virtualizer().getBoundingClientRect().right;
        expect(Math.abs(indicator.getBoundingClientRect().right - (listRight - paddingRight))).toBeLessThanOrEqual(
            TOLERANCE,
        );
    });

    it("stacks one-line and wrapped options without overlap or gaps", async () => {
        const wrapper = mountCombobox();
        await open(wrapper);

        const options = renderedOptions();
        const wrapped = options.find((option) => option.index === 3);
        const oneLine = options.find((option) => option.index === 2);
        expect(wrapped.rect.height, "the long label wraps").toBeGreaterThan(oneLine.rect.height * 1.5);
        expectStacked(options);
    });

    it("keeps options of mixed heights stacked while the list scrolls", async () => {
        const wrapper = mountCombobox();
        await open(wrapper);

        expect(viewport().scrollHeight, "the list overflows its maximum height").toBeGreaterThan(
            viewport().clientHeight,
        );

        await scrollViewportTo(viewport().scrollHeight / 2);
        expectStacked(renderedOptions());

        await scrollViewportTo(viewport().scrollHeight);
        const options = renderedOptions();
        expectStacked(options);
        const last = options.at(-1);
        expect(last.index, "the last option renders at the end of the list").toBe(OPTION_COUNT - 1);
        expect(Math.abs(last.rect.bottom - virtualizer().getBoundingClientRect().bottom)).toBeLessThanOrEqual(
            TOLERANCE,
        );
    });

    it("moves the highlight through options of mixed heights with the arrow keys", async () => {
        const wrapper = mountCombobox();
        await open(wrapper);

        // Past several wrapped options and beyond the first screen of the list.
        const steps = 30;
        for (let i = 0; i < steps; i++) {
            await userEvent.keyboard("{ArrowDown}");
        }
        await settle();
        expect(highlightedOption()).toEqual({ index: steps, visible: true });

        for (let i = 0; i < 10; i++) {
            await userEvent.keyboard("{ArrowUp}");
        }
        await settle();
        expect(highlightedOption()).toEqual({ index: steps - 10, visible: true });
    });

    it("highlights the first matching option after typing a search", async () => {
        const wrapper = mountCombobox();
        await open(wrapper);

        await userEvent.keyboard("Option 15");
        await settle();
        const options = renderedOptions();
        expect(options.map((option) => option.element.textContent.trim())).toContain("Option 151");
        expectStacked(options);
        expect(virtualizer().querySelector("[data-highlighted]")?.textContent.trim()).toBe("Option 15");
    });

    it("opens on a selected option far down the list and highlights it", async () => {
        const selected = 150;
        const wrapper = mountCombobox(`option-${selected}`);
        await open(wrapper);
        await settle();

        expect(highlightedOption()).toEqual({ index: selected, visible: true });
    });
});
