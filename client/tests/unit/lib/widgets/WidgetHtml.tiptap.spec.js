import { scopedIt } from "@tests/unit/utils.js";
import TextAlign from "@tiptap/extension-text-align";
import { EditorContent } from "@tiptap/vue-3";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FormField from "@vueda/form/form-model/FormField.vue";
import { useForm } from "@vueda/use/useForm.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import WidgetHtml from "@vueda/widgets/WidgetHtml.vue";
import {
    clearWidgetHtmlConfigOverrides,
    linkToolbarItem,
    overrideWidgetHtmlConfig,
} from "@vueda/widgets/widgetHtmlConfig.js";
import { defineComponent, h, reactive } from "vue";

enableAutoUnmount(afterEach);
afterEach(() => clearWidgetHtmlConfigOverrides());

// jsdom has no layout. ProseMirror measures the cursor when a toolbar command scrolls it into view.
beforeAll(() => {
    Range.prototype.getClientRects = () => [];
    Range.prototype.getBoundingClientRect = () => new DOMRect();
    Element.prototype.getClientRects ??= () => [];
});
afterAll(() => {
    delete Range.prototype.getClientRects;
    delete Range.prototype.getBoundingClientRect;
});

const makeFieldContext = () => ({
    state: reactive({
        fieldId: "test-field-id",
        dependencyValues: {},
        value: "",
        required: false,
        errors: {},
        name: "html",
    }),
    registerDependencyValues: vi.fn(),
    unregisterDependencyValues: vi.fn(),
    setTouched: vi.fn(),
    clearTouched: vi.fn(),
    focus: vi.fn(),
    blur: vi.fn(),
    reportWidgetDisabled: vi.fn(),
});

const mountWidget = async (fieldContext, props = {}) => {
    const wrapper = mount(WidgetHtml, {
        props: { name: "html", ...props },
        global: { provide: { [FieldContextSymbol]: fieldContext } },
    });
    await flushPromises();
    return wrapper;
};

/**
 * Mounts the widget in a real form. `beforeMount` runs in the setup of a sibling that renders after the widget, which
 * is after the widget's setup and before its `onMounted`.
 *
 * @param {object} initialValues
 * @param {{ fieldProps?: object, widgetProps?: object, beforeMount?: (form: object) => void }} [options]
 */
const mountInForm = async (initialValues, { fieldProps = {}, widgetProps = {}, beforeMount } = {}) => {
    let form;
    const BeforeMount = defineComponent({
        setup() {
            beforeMount(form);
            return () => null;
        },
    });
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues }));
                return () => [
                    h(FormField, { name: "html", label: "Html", ...fieldProps }, () => h(WidgetHtml, widgetProps)),
                    beforeMount ? h(BeforeMount) : null,
                ];
            },
        }),
        { attachTo: document.body },
    );
    await flushPromises();
    return { wrapper, form, editor: wrapper.findComponent(EditorContent).props("editor") };
};

describe("lib/widgets/WidgetHtml.vue", () => {
    describe("With the Tiptap editor", () => {
        scopedIt("keeps a loaded value as saved", async () => {
            const fieldContext = makeFieldContext();
            await mountWidget(fieldContext);

            fieldContext.state.value = "saved text";
            await flushPromises();

            expect(fieldContext.state.value).toBe("saved text");
        });

        scopedIt("keeps a loaded value as saved when the widget becomes enabled", async () => {
            const fieldContext = makeFieldContext();
            const wrapper = await mountWidget(fieldContext, { disabled: true });

            fieldContext.state.value = "saved text";
            await flushPromises();
            await wrapper.setProps({ disabled: false });
            await flushPromises();

            expect(fieldContext.state.value).toBe("saved text");
        });

        scopedIt("updates the value when the user edits the content", async () => {
            const fieldContext = makeFieldContext();
            const wrapper = await mountWidget(fieldContext);

            fieldContext.state.value = "saved text";
            await flushPromises();
            wrapper.findComponent(EditorContent).props("editor").commands.insertContent(" more");
            await flushPromises();

            expect(fieldContext.state.value).toBe("<p>saved text more</p>");
        });

        scopedIt("reports an empty value when the user clears the content", async () => {
            const { form, editor } = await mountInForm({ html: "<p>saved text</p>" });

            editor.commands.clearContent(true);
            await flushPromises();

            expect(form.state.values.html).toBe("");
        });

        scopedIt("keeps a field that loaded empty unmodified after the user types and clears", async () => {
            const { form, editor } = await mountInForm({ html: "" });

            editor.commands.insertContent("typed");
            await flushPromises();
            expect(form.state.modified.html).toBe(true);
            editor.commands.clearContent(true);
            await flushPromises();

            expect(form.state.values.html).toBe("");
            expect(form.state.modified.html).toBeFalsy();
        });

        scopedIt("fails the required check when the user clears a required field", async () => {
            const { form, editor } = await mountInForm(
                { html: "<p>saved text</p>" },
                { fieldProps: { required: true } },
            );

            editor.commands.clearContent(true);
            form.setTouched("html");
            await flushPromises();

            expect(form.state.errors.html?.required).toBe("This field is required.");
        });

        scopedIt("keeps an empty editor empty when the value becomes null", async () => {
            const { form, editor } = await mountInForm({ html: "" });
            const onTransaction = vi.fn();
            editor.on("transaction", onTransaction);

            form.updateValue("html", null);
            await flushPromises();

            expect(onTransaction).not.toHaveBeenCalled();
            expect(editor.isEmpty).toBe(true);
        });

        scopedIt("disables the toolbar buttons while the widget is disabled", async () => {
            const { wrapper } = await mountInForm({ html: "<p>saved text</p>" }, { widgetProps: { disabled: true } });

            const buttons = wrapper.findAll('[data-qa="widget-html-toolbar"] button');
            expect(buttons.length).toBeGreaterThan(0);
            buttons.forEach((button) => expect(button.attributes("disabled")).toBeDefined());
        });

        scopedIt("leaves a disabled field's value unchanged when the user clicks a toolbar button", async () => {
            const { wrapper, form, editor } = await mountInForm(
                { html: "<p>saved text</p>" },
                { widgetProps: { disabled: true } },
            );

            editor.commands.selectAll();
            await wrapper.get('button[title="Bold"]').trigger("click");
            await flushPromises();

            expect(form.state.values.html).toBe("<p>saved text</p>");
        });

        scopedIt("shows a value that changed between setup and mount", async () => {
            const { form, editor } = await mountInForm(
                { html: "<p>setup value</p>" },
                { beforeMount: (f) => f.updateValue("html", "<p>changed before mount</p>") },
            );

            expect(form.state.values.html).toBe("<p>changed before mount</p>");
            expect(editor.getHTML()).toBe("<p>changed before mount</p>");
        });

        describe("Default config", () => {
            scopedIt("renders the default toolbar", async () => {
                const { wrapper } = await mountInForm({ html: "<p>saved text</p>" });

                const items = [...wrapper.get('[data-qa="widget-html-toolbar"]').element.children].map((element) =>
                    element.tagName === "BUTTON"
                        ? [element.title, element.innerHTML.trim(), element.getAttribute("aria-pressed")]
                        : element.getAttribute("role"),
                );

                expect(items).toEqual([
                    ["Bold", "<strong>B</strong>", "false"],
                    ["Italic", "<em>I</em>", "false"],
                    ["Underline", "<u>U</u>", "false"],
                    ["Strikethrough", "<s>S</s>", "false"],
                    "separator",
                    ["Heading 1", "H1", "false"],
                    ["Heading 2", "H2", "false"],
                    "separator",
                    ["Bullet list", "•", "false"],
                    ["Ordered list", "1.", "false"],
                    "separator",
                    ["Blockquote", "“", "false"],
                    ["Code block", "&lt;/&gt;", "false"],
                ]);
            });

            [
                ["Bold", "<p><strong>text</strong></p>"],
                ["Italic", "<p><em>text</em></p>"],
                ["Underline", "<p><u>text</u></p>"],
                ["Strikethrough", "<p><s>text</s></p>"],
                ["Heading 1", "<h1>text</h1>"],
                ["Heading 2", "<h2>text</h2>"],
                ["Bullet list", "<ul><li><p>text</p></li></ul>"],
                ["Ordered list", "<ol><li><p>text</p></li></ol>"],
                ["Blockquote", "<blockquote><p>text</p></blockquote>"],
                ["Code block", "<pre><code>text</code></pre>"],
            ].forEach(([title, html]) => {
                scopedIt(`saves the ${title} button's markup and shows the button as pressed`, async () => {
                    const { wrapper, form, editor } = await mountInForm({ html: "<p>text</p>" });
                    const button = wrapper.get(`button[title="${title}"]`);

                    editor.commands.setTextSelection({ from: 1, to: 5 });
                    await button.trigger("click");
                    await flushPromises();

                    expect(form.state.values.html.replace(/<p><\/p>$/, "")).toBe(html);
                    // Tiptap publishes its editor state on an animation frame.
                    await vi.waitFor(() => expect(button.attributes("aria-pressed")).toBe("true"));
                });
            });

            scopedIt("keeps a link and its attributes when the user edits the content", async () => {
                const { form, editor } = await mountInForm({
                    html: '<p>See <a href="https://example.com">the site</a></p>',
                });

                editor.commands.insertContentAt(1, "Please ");
                await flushPromises();

                expect(form.state.values.html).toBe(
                    '<p>Please See <a target="_blank" rel="noopener noreferrer nofollow" href="https://example.com">the site</a></p>',
                );
            });
        });

        describe("Site-wide config", () => {
            scopedIt("keeps an existing alignment when the user edits the content", async () => {
                overrideWidgetHtmlConfig((config) => ({
                    ...config,
                    extensions: [...config.extensions, TextAlign.configure({ types: ["heading", "paragraph"] })],
                }));
                const { form, editor } = await mountInForm({ html: '<p style="text-align: center">text</p>' });

                editor.commands.insertContentAt(1, "saved ");
                await flushPromises();

                expect(form.state.values.html).toBe('<p style="text-align: center;">saved text</p>');
            });

            scopedIt("disables a configured item while the widget is disabled", async () => {
                const command = vi.fn();
                overrideWidgetHtmlConfig((config) => ({
                    ...config,
                    toolbar: [{ key: "stamp", title: "Stamp", label: () => "Stamp", command }],
                }));
                const { wrapper, editor } = await mountInForm({ html: "" });
                const button = wrapper.get('button[title="Stamp"]');

                await button.trigger("click");
                expect(command).toHaveBeenCalledExactlyOnceWith(editor);
                expect(button.attributes("aria-pressed")).toBeUndefined();

                const { wrapper: disabled } = await mountInForm({ html: "" }, { widgetProps: { disabled: true } });
                expect(disabled.get('button[title="Stamp"]').attributes("disabled")).toBeDefined();
            });
        });

        describe("Link item", () => {
            const LINK = 'target="_blank" rel="noopener noreferrer nofollow"';
            const mountWithLink = async (html, widgetProps = {}) => {
                overrideWidgetHtmlConfig((config) => ({ ...config, toolbar: [...config.toolbar, linkToolbarItem] }));
                const mounted = await mountInForm({ html }, { widgetProps });
                const { wrapper } = mounted;
                const panel = () => wrapper.find('[data-qa="widget-html-link-panel"]');
                const part = (name) => wrapper.find(`[data-qa="widget-html-link-panel-${name}"]`);
                const open = () => wrapper.get('button[title="Link"]').trigger("click");
                const applyAddress = async (address) => {
                    await part("input").setValue(address);
                    await part("input").trigger("keydown", { key: "Enter" });
                    await flushPromises();
                };
                return { ...mounted, panel, part, open, applyAddress };
            };

            scopedIt("adds a link to the selected text and closes the panel", async () => {
                const { form, editor, panel, open, applyAddress } = await mountWithLink("<p>See the site</p>");

                editor.commands.setTextSelection({ from: 5, to: 13 });
                await open();
                await applyAddress("https://example.com");

                expect(form.state.values.html).toBe(`<p>See <a ${LINK} href="https://example.com">the site</a></p>`);
                expect(panel().exists()).toBe(false);
            });

            scopedIt("inserts the address as linked text when no text is selected", async () => {
                const { form, editor, open, applyAddress } = await mountWithLink("<p>See</p>");

                editor.commands.setTextSelection(4);
                await open();
                await applyAddress("$reset_link");
                editor.commands.insertContent(" now");
                await flushPromises();

                expect(form.state.values.html).toBe(`<p>See<a ${LINK} href="$reset_link">$reset_link</a> now</p>`);
            });

            scopedIt("edits the whole link at the cursor", async () => {
                const { form, editor, part, open, applyAddress } = await mountWithLink(
                    '<p>See <a href="https://example.com/old">the site</a></p>',
                );

                editor.commands.setTextSelection(8);
                await open();
                expect(part("input").element.value).toBe("https://example.com/old");
                await applyAddress("https://example.com/new");

                expect(form.state.values.html).toBe(
                    `<p>See <a ${LINK} href="https://example.com/new">the site</a></p>`,
                );
            });

            scopedIt("removes the whole link at the cursor", async () => {
                const { form, editor, part, open } = await mountWithLink(
                    '<p>See <a href="https://example.com">the site</a></p>',
                );

                editor.commands.setTextSelection(8);
                await open();
                await part("remove").trigger("click");
                await flushPromises();

                expect(form.state.values.html).toBe("<p>See the site</p>");
            });

            [
                ["example.com/a", "https://example.com/a"],
                ["help@domain.invalid", "mailto:help@domain.invalid"],
                ["mailto:$support_email", "mailto:$support_email"],
                ["$login_url", "$login_url"],
                ["/faq", "/faq"],
                ["#top", "#top"],
            ].forEach(([typed, saved]) => {
                scopedIt(`saves the address ${typed} as ${saved}`, async () => {
                    const { form, editor, open, applyAddress } = await mountWithLink("<p>text</p>");

                    editor.commands.selectAll();
                    await open();
                    await applyAddress(typed);

                    expect(form.state.values.html).toBe(`<p><a ${LINK} href="${saved}">text</a></p>`);
                });
            });

            scopedIt("rejects an address that Link's isAllowedUri refuses", async () => {
                const { form, editor, part, open, applyAddress } = await mountWithLink("<p>text</p>");

                editor.commands.selectAll();
                await open();
                await applyAddress("javascript:alert(1)");

                expect(form.state.values.html).toBe("<p>text</p>");
                expect(part("error").text()).toContain("Address is not allowed.");
                expect(part("input").attributes("aria-invalid")).toBe("true");
                expect(part("input").attributes("aria-describedby")).toBe(part("error").attributes("id"));

                await part("input").setValue("https://example.com");
                expect(part("error").exists()).toBe(false);
            });

            scopedIt("rejects a link inside a code block", async () => {
                const { form, editor, part, open, applyAddress } = await mountWithLink(
                    "<pre><code>text</code></pre><p>after</p>",
                );

                editor.commands.setTextSelection(2);
                await open();
                await applyAddress("https://example.com");

                expect(form.state.values.html).toBe("<pre><code>text</code></pre><p>after</p>");
                expect(part("error").text()).toContain("Links are not available here.");
            });

            scopedIt("closes the panel and disables the button when the widget becomes disabled", async () => {
                const widgetProps = reactive({ disabled: false });
                const { wrapper, panel, open } = await mountWithLink("<p>text</p>", widgetProps);

                await open();
                expect(panel().exists()).toBe(true);
                expect(wrapper.get('button[title="Link"]').attributes("aria-expanded")).toBe("true");
                widgetProps.disabled = true;
                await flushPromises();

                expect(panel().exists()).toBe(false);
                expect(wrapper.get('button[title="Link"]').attributes("disabled")).toBeDefined();

                widgetProps.disabled = false;
                await flushPromises();
                expect(panel().exists()).toBe(false);
            });
        });

        describe("Field wiring", () => {
            const editable = (wrapper) => wrapper.get('[contenteditable="true"]');

            scopedIt(
                "marks the field touched and shows the required message after the user leaves the editor",
                async () => {
                    const { wrapper, form, editor } = await mountInForm(
                        { html: "<p>saved text</p>" },
                        { fieldProps: { required: true } },
                    );

                    editable(wrapper).element.focus();
                    editor.commands.clearContent(true);
                    await flushPromises();
                    expect(form.state.focused).toBe("html");
                    expect(form.state.touched.html).toBeFalsy();
                    expect(wrapper.text()).not.toContain("This field is required.");

                    editable(wrapper).element.blur();
                    await flushPromises();

                    expect(form.state.focused).toBeNull();
                    expect(form.state.touched.html).toBe(true);
                    expect(wrapper.text()).toContain("This field is required.");
                },
            );

            scopedIt("keeps the field focused and untouched when the user moves to a toolbar button", async () => {
                const { wrapper, form } = await mountInForm({ html: "" }, { fieldProps: { required: true } });

                editable(wrapper).element.focus();
                wrapper.get('button[title="Bold"]').element.focus();
                await flushPromises();

                expect(form.state.focused).toBe("html");
                expect(form.state.touched.html).toBeFalsy();
            });

            scopedIt("marks the invalid state on the inner frame", async () => {
                const { wrapper, form, editor } = await mountInForm(
                    { html: "<p>saved text</p>" },
                    { fieldProps: { required: true } },
                );
                const inner = wrapper.get('[data-qa="widget-html-inner"]');
                expect(inner.attributes("data-invalid")).toBeUndefined();

                editor.commands.clearContent(true);
                form.setTouched("html");
                await flushPromises();

                expect(inner.attributes("data-invalid")).toBe("true");
            });

            scopedIt("marks the disabled state on the inner frame", async () => {
                const { wrapper } = await mountInForm({ html: "" }, { widgetProps: { disabled: true } });

                expect(wrapper.get('[data-qa="widget-html-inner"]').attributes("data-disabled")).toBe("true");
            });

            scopedIt("puts the field id and ARIA attributes on the editable element", async () => {
                const { wrapper } = await mountInForm({ html: "" }, { fieldProps: { required: true } });
                const label = wrapper.get("label");
                const element = editable(wrapper);

                expect(element.attributes("id")).toBe(label.attributes("for"));
                expect(element.attributes("role")).toBe("textbox");
                expect(element.attributes("aria-multiline")).toBe("true");
                expect(element.attributes("aria-required")).toBe("true");
                expect(element.attributes("aria-invalid")).toBeUndefined();
                expect(label.attributes("id")).toBeTruthy();
                expect(element.attributes("aria-labelledby")).toBe(label.attributes("id"));
                expect(element.attributes("aria-label")).toBeUndefined();
                const wrapperElement = wrapper.get('[data-qa="widget-html-editor"]');
                expect(wrapperElement.attributes("id")).toBeUndefined();
                expect(wrapperElement.attributes("aria-required")).toBeUndefined();
            });

            scopedIt("updates the ARIA attributes when the field state changes", async () => {
                // The form's render function reads these props, so changing them re-renders the field.
                const fieldProps = reactive({ required: true });
                const { wrapper, form, editor } = await mountInForm({ html: "<p>saved text</p>" }, { fieldProps });

                editor.commands.clearContent(true);
                form.setTouched("html");
                await flushPromises();
                expect(editable(wrapper).attributes("aria-invalid")).toBe("true");

                fieldProps.required = false;
                await flushPromises();
                expect(editable(wrapper).attributes("aria-invalid")).toBeUndefined();
                expect(editable(wrapper).attributes("aria-required")).toBeUndefined();
            });

            scopedIt("names the editor with the label text when the field hides its label", async () => {
                const { wrapper } = await mountInForm({ html: "" }, { fieldProps: { hideLabel: true } });

                expect(wrapper.find("label").exists()).toBe(false);
                expect(editable(wrapper).attributes("aria-label")).toBe("Html");
                expect(editable(wrapper).attributes("aria-labelledby")).toBeUndefined();
            });

            scopedIt("focuses the editor when the user clicks the field label", async () => {
                const { wrapper } = await mountInForm({ html: "" });

                await wrapper.get("label").trigger("click");

                expect(document.activeElement).toBe(editable(wrapper).element);
            });
        });

        scopedIt("registers each extension once", async () => {
            const warn = vi.spyOn(console, "warn");

            await mountInForm({ html: "" });

            expect(warn).not.toHaveBeenCalledWith(expect.stringContaining("Duplicate extension names"));
            warn.mockRestore();
        });
    });
});
