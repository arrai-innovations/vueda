import { scopedIt } from "@tests/unit/utils.js";
import TextAlign from "@tiptap/extension-text-align";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import WidgetPreviewableTemplate from "@vueda/widgets/WidgetPreviewableTemplate.vue";
import { clearWidgetHtmlConfigOverrides, overrideWidgetHtmlConfig } from "@vueda/widgets/widgetHtmlConfig.js";
import { reactive } from "vue";

enableAutoUnmount(afterEach);
afterEach(() => clearWidgetHtmlConfigOverrides());

const mountTemplate = async (value, { props = {}, tagData } = {}) => {
    const wrapper = mount(WidgetPreviewableTemplate, {
        props: { modelValue: value, ...props },
        global: {
            provide: {
                [FieldContextSymbol]: {
                    state: reactive({
                        fieldId: "test-field-id",
                        name: "body",
                        value,
                        required: false,
                        errors: {},
                        dependencyValues: { preview_tag_data: tagData },
                    }),
                    registerDependencyValues: vi.fn(),
                    unregisterDependencyValues: vi.fn(),
                    setTouched: vi.fn(),
                    clearTouched: vi.fn(),
                    focus: vi.fn(),
                    blur: vi.fn(),
                    reportWidgetDisabled: vi.fn(),
                },
            },
        },
    });
    await flushPromises();
    const preview = wrapper.get('[data-qa="widget-previewable-template-preview"]').element;
    const editable = wrapper.find("[contenteditable]");
    return { wrapper, preview, editable };
};

const withAlignment = (config) => ({
    ...config,
    extensions: [...config.extensions, TextAlign.configure({ types: ["paragraph"] })],
    allowedAttributes: [...config.allowedAttributes, "style"],
});
const CENTERED = '<p style="text-align: center;">text</p>';

describe("lib/widgets/WidgetPreviewableTemplate.vue", () => {
    describe("Preview allowlist", () => {
        scopedIt("keeps every format that the default editor offers", async () => {
            const html =
                "<h1>one</h1><h2>two</h2><p><strong>b</strong><em>i</em><u>u</u><s>s</s><code>c</code><br>line</p>" +
                "<ul><li><p>u</p></li></ul><ol><li><p>o</p></li></ol><blockquote><p>q</p></blockquote>" +
                "<pre><code>code</code></pre><hr><p>end</p>";

            const { preview, editable } = await mountTemplate(html);

            expect(editable.exists()).toBe(true);
            expect(preview.innerHTML).toBe(html);
        });

        scopedIt("drops scripts, event handlers, and styles by default", async () => {
            const { preview } = await mountTemplate(
                '<p onclick="alert(1)" style="color: red">text</p><script>alert(1)</scr' + 'ipt><img src="x">',
            );

            expect(preview.innerHTML).toBe("<p>text</p>");
        });

        scopedIt("keeps markup that a site-wide extension adds, in the editor and in the preview", async () => {
            overrideWidgetHtmlConfig(withAlignment);

            const { preview, editable } = await mountTemplate(CENTERED);

            expect(preview.innerHTML).toBe(CENTERED);
            expect(editable.get("p").attributes("style")).toBe("text-align: center;");
        });

        scopedIt("keeps markup that the field's editorConfig adds, in the editor and in the preview", async () => {
            const { preview, editable } = await mountTemplate(CENTERED, { props: { editorConfig: withAlignment } });

            expect(preview.innerHTML).toBe(CENTERED);
            expect(editable.get("p").attributes("style")).toBe("text-align: center;");
        });

        ["input", "textarea"].forEach((type) => {
            scopedIt(`keeps editorConfig off the ${type} type and applies it to the preview`, async () => {
                const { wrapper, preview } = await mountTemplate(CENTERED, {
                    props: { type, editorConfig: withAlignment },
                });

                expect(wrapper.get(type).element.getAttributeNames().join(" ")).not.toMatch(/config/i);
                expect(wrapper.html()).not.toMatch(/editor-?config/i);
                expect(preview.innerHTML).toBe(CENTERED);
            });
        });
    });

    describe("Template tags in links", () => {
        const LINK = '<p><a href="$reset_link">Reset</a></p>';

        scopedIt("previews a link with the tag's sample value", async () => {
            const { preview } = await mountTemplate(LINK, {
                tagData: { reset_link: { description: "Reset link", value: "https://example.com/reset" } },
            });

            expect(preview.querySelector("a").getAttribute("href")).toBe("https://example.com/reset");
        });

        scopedIt("drops an address that runs a script", async () => {
            const { preview } = await mountTemplate(LINK, { tagData: { reset_link: "javascript:alert(1)" } });

            expect(preview.querySelector("a").hasAttribute("href")).toBe(false);
        });
    });
});
