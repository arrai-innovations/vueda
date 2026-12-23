import { enableAutoUnmount, mount } from "@vue/test-utils";
import FieldSetTabularInline from "@vueda/form/field-set/FieldSetTabularInline.vue";
import { useForm } from "@vueda/use/useForm.js";
import { FormModelSymbol } from "@vueda/utils/symbols.js";
import { createPinia } from "pinia";
import { cdp, page, userEvent } from "vitest/browser";
import { h, provide, reactive } from "vue";

// Keep metadata offline. The rows render the real grid, field renderer, fields, and widgets.
vi.mock("@vueda/use/useModelConfig.js", () => ({
    useModelConfig: () => ({
        config: {
            expand: ["lines"],
            fieldDetails: {
                lines: {
                    label: "Lines",
                    many: true,
                    readOnly: false,
                    required: false,
                    typeSerializer: "ListSerializer",
                },
            },
            expandDetails: {
                lines: {
                    f: {
                        id: { label: "ID", readOnly: true, required: false, typeSerializer: "IntegerField", pk: true },
                        name: { label: "Name", readOnly: false, required: false, typeSerializer: "CharField" },
                    },
                },
            },
        },
    }),
}));

// A failing test still unmounts, so its inline never leaks into the next test.
enableAutoUnmount(afterEach);

const DESKTOP = { width: 1280, height: 800 };
// Below the inline's default `lg` table breakpoint, so the rows render as cards.
const CARDS = { width: 900, height: 700 };

const createCard = () => document.querySelector("[data-qa=field-set-tabular-inline-create-row]");
const recordCard = () => document.querySelector("[data-qa=objects-grid-row]");

const mountCards = async (props = {}) => {
    await page.viewport(CARDS.width, CARDS.height);
    mount(
        {
            setup() {
                useForm(reactive({ initialValues: { lines: [{ id: 11, name: "Bolt" }] } }));
                provide(FormModelSymbol, { fields: ["lines.name"], expand: ["lines"] });
                return () =>
                    h(FieldSetTabularInline, {
                        name: "lines",
                        formModelName: "lines",
                        label: "Lines",
                        required: false,
                        autoCreateWhenEmpty: false,
                        fieldObjects: [{ name: "lines.name", fieldName: "name" }],
                        ...props,
                    });
            },
        },
        { attachTo: document.body, global: { plugins: [createPinia()] } },
    );
    await vi.waitFor(() => expect(createCard()).not.toBeNull());
    if (!createCard().checkVisibility()) {
        await userEvent.click(page.getByText("Lines").first());
    }
    await vi.waitFor(() => expect(createCard().checkVisibility()).toBe(true));
};

describe("FieldSetTabularInline card layout in a browser", () => {
    afterEach(() => page.viewport(DESKTOP.width, DESKTOP.height));

    it("draws a dashed hairline edge on the Create card", async () => {
        await mountCards();

        const style = getComputedStyle(createCard());
        const hairline = getComputedStyle(document.documentElement).getPropertyValue("--vueda-hairline-width");
        for (const side of ["top", "right", "bottom", "left"]) {
            expect(style.getPropertyValue(`border-${side}-style`)).toBe("dashed");
            expect(style.getPropertyValue(`border-${side}-width`)).toBe(hairline);
        }
        expect(style.boxShadow).not.toContain("inset");
    });

    it("keeps the solid hairline edge on record cards", async () => {
        await mountCards();

        const record = getComputedStyle(recordCard());
        expect(record.borderTopWidth).toBe("0px");
        expect(record.boxShadow).toContain("inset");
        // Both cards draw their edge in the same color.
        expect(record.boxShadow).toContain(getComputedStyle(createCard()).borderTopColor);
    });

    it("keeps the Create card dashed in forced colors", async () => {
        const session = cdp();
        await session.send("Emulation.setEmulatedMedia", { features: [{ name: "forced-colors", value: "active" }] });
        try {
            await mountCards();
            expect(matchMedia("(forced-colors: active)").matches).toBe(true);
            expect(getComputedStyle(createCard()).borderTopStyle).toBe("dashed");
            expect(getComputedStyle(recordCard()).borderTopStyle).toBe("solid");
        } finally {
            await session.send("Emulation.setEmulatedMedia", { features: [] });
        }
    });

    it("shows the whole focus ring when the Create button takes keyboard focus", async () => {
        await mountCards();

        const button = createCard().querySelector("button");
        for (let presses = 0; presses < 20 && document.activeElement !== button; presses += 1) {
            await userEvent.keyboard("{Tab}");
        }
        expect(document.activeElement).toBe(button);
        await vi.waitFor(() => expect(getComputedStyle(button).outlineStyle).toBe("solid"));

        // The card clips its overflow at the inside of its border.
        const { outlineWidth, outlineOffset } = getComputedStyle(button);
        const ring = parseFloat(outlineWidth) + parseFloat(outlineOffset);
        expect(parseFloat(outlineWidth)).toBeGreaterThan(0);
        const card = createCard();
        const cardBox = card.getBoundingClientRect();
        const buttonBox = button.getBoundingClientRect();
        expect(buttonBox.left - ring).toBeGreaterThanOrEqual(cardBox.left + card.clientLeft);
        expect(buttonBox.top - ring).toBeGreaterThanOrEqual(cardBox.top + card.clientTop);
        expect(buttonBox.right + ring).toBeLessThanOrEqual(cardBox.left + card.clientLeft + card.clientWidth);
    });

    it("lets a createButtonCard override replace a class from the grid's card", async () => {
        await mountCards({
            themeOverride: { FieldSetTabularInline: { createButtonCard: { class: "bg-transparent" } } },
        });

        expect(createCard().classList).toContain("bg-transparent");
        expect(createCard().classList).not.toContain("bg-card");
        expect(recordCard().classList).toContain("bg-card");
    });
});
