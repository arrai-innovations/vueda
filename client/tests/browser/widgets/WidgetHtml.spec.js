import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FormField from "@vueda/form/form-model/FormField.vue";
import { useForm } from "@vueda/use/useForm.js";
import WidgetHtml from "@vueda/widgets/WidgetHtml.vue";
import { linkToolbarItem } from "@vueda/widgets/widgetHtmlConfig.js";
import { createPinia } from "pinia";
import { page, userEvent } from "vitest/browser";
import { defineComponent, h, reactive } from "vue";

enableAutoUnmount(afterEach);

const mountEditor = async (html) => {
    let form;
    const submit = vi.fn((event) => event.preventDefault());
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues: { html } }));
                return () =>
                    h("form", { onSubmit: submit }, [
                        h(FormField, { name: "html", label: "Html" }, () =>
                            h(WidgetHtml, {
                                editorConfig: (config) => ({
                                    ...config,
                                    toolbar: [...config.toolbar, "separator", linkToolbarItem],
                                }),
                            }),
                        ),
                        h("button", { type: "submit" }, "Save"),
                    ]);
            },
        }),
        { attachTo: document.body, global: { plugins: [createPinia()] } },
    );
    await flushPromises();
    const find = (selector) => wrapper.element.querySelector(selector);
    return { form, submit, find, editable: find("[contenteditable]") };
};

describe("WidgetHtml in a browser", () => {
    it("keeps a link closed when the user clicks it while editing", async () => {
        const open = vi.spyOn(window, "open").mockReturnValue(null);
        const { find } = await mountEditor('<p>See <a href="https://example.com">the site</a></p>');

        await userEvent.click(find("[contenteditable] a"));
        await flushPromises();

        expect(open).not.toHaveBeenCalled();
        open.mockRestore();
    });

    it("adds a link from the keyboard without submitting the form or blurring the field", async () => {
        const { form, submit, find, editable } = await mountEditor("");

        await userEvent.click(editable);
        await userEvent.keyboard("See ");
        await userEvent.click(find('button[title="Link"]'));
        const input = find('[data-qa="widget-html-link-panel-input"]');
        expect(document.activeElement).toBe(input);
        await userEvent.keyboard("example.com{Enter}");
        await vi.waitFor(() => expect(find('[data-qa="widget-html-link-panel"]')).toBeNull());
        expect(document.activeElement).toBe(editable);
        await userEvent.keyboard(" now");
        await flushPromises();

        expect(editable.querySelector("a").getAttribute("href")).toBe("https://example.com");
        expect(editable.querySelector("a").textContent).toBe("example.com");
        expect(editable.textContent).toBe("See example.com now");
        expect(submit).not.toHaveBeenCalled();
        expect(form.state.focused).toBe("html");
        expect(form.state.touched.html).toBeFalsy();
    });

    it("closes the panel on Escape and returns focus to the editor", async () => {
        const { form, find, editable } = await mountEditor("<p>text</p>");

        await userEvent.click(editable);
        await userEvent.click(find('button[title="Link"]'));
        await userEvent.keyboard("{Escape}");
        await flushPromises();

        expect(find('[data-qa="widget-html-link-panel"]')).toBeNull();
        expect(document.activeElement).toBe(editable);
        expect(form.state.touched.html).toBeFalsy();
    });

    it("keeps the link panel inside the editor frame on a phone", async () => {
        await page.viewport(390, 844);
        const { find } = await mountEditor('<p><a href="https://example.com">the site</a></p>');

        await userEvent.click(find("[contenteditable] a"));
        await userEvent.click(find('button[title="Link"]'));
        await vi.waitFor(() => expect(find('[data-qa="widget-html-link-panel-remove"]')).not.toBeNull());

        const frame = find('[data-qa="widget-html-inner"]').getBoundingClientRect();
        for (const part of ["input", "apply", "remove"]) {
            const box = find(`[data-qa="widget-html-link-panel-${part}"]`).getBoundingClientRect();
            expect(box.left).toBeGreaterThanOrEqual(frame.left);
            expect(box.right).toBeLessThanOrEqual(frame.right);
        }
        await page.viewport(1280, 800);
    });
});
