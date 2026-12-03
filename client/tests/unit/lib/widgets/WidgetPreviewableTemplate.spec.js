import { scopedIt } from "@tests/unit/utils.js";
import { mount } from "@vue/test-utils";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import flushPromises from "flush-promises";
import { defineComponent, h, reactive } from "vue";

const themeFn = vi.fn((key) => `theme-${key}`);
const mockedUseWidgetTheme = vi.fn(() => themeFn);
vi.mock("@vueda/use/useWidgetTheme.js", () => ({
    useWidgetTheme: mockedUseWidgetTheme,
}));

const widgetStub = (name) =>
    defineComponent({
        name,
        props: ["modelValue", "displayDependencies"],
        emits: ["update:modelValue"],
        setup(props) {
            return () =>
                h("div", {
                    "data-qa": name,
                    "data-deps": JSON.stringify(props.displayDependencies),
                });
        },
    });

const WidgetTextInputStub = widgetStub("WidgetTextInputStub");
const WidgetTextTextareaStub = widgetStub("WidgetTextTextareaStub");
const WidgetHtmlStub = widgetStub("WidgetHtmlStub");
vi.mock("@vueda/widgets/WidgetTextInput.vue", () => ({ default: WidgetTextInputStub }));
vi.mock("@vueda/widgets/WidgetTextTextarea.vue", () => ({ default: WidgetTextTextareaStub }));
vi.mock("@vueda/widgets/WidgetHtml.vue", () => ({ default: WidgetHtmlStub }));

describe("lib/widgets/WidgetPreviewableTemplate.vue", () => {
    let WidgetPreviewableTemplate;
    beforeEach(async () => {
        themeFn.mockClear();
        mockedUseWidgetTheme.mockClear();
        WidgetPreviewableTemplate = (await import("@vueda/widgets/WidgetPreviewableTemplate.vue")).default;
    });

    scopedIt("passes tagsKey into displayDependencies", () => {
        const fc = {
            state: reactive({ dependencyValues: {} }),
            registerDependencyValues: vi.fn(),
            unregisterDependencyValues: vi.fn(),
            setTouched: vi.fn(),
            clearTouched: vi.fn(),
            focus: vi.fn(),
            blur: vi.fn(),
        };
        const wrapper = mount(WidgetPreviewableTemplate, {
            props: { type: "input", displayDependencies: ["a"] },
            global: { provide: { [FieldContextSymbol]: fc } },
        });
        const input = wrapper.getComponent(WidgetTextInputStub);
        expect(JSON.parse(input.attributes("data-deps"))).toEqual(["a", "preview_tag_data"]);
    });

    scopedIt("renders preview with tag replacements and unregisters on unmount", async () => {
        const fc = {
            state: reactive({ dependencyValues: {} }),
            registerDependencyValues: vi.fn().mockReturnValue("id1"),
            unregisterDependencyValues: vi.fn(),
            setTouched: vi.fn(),
            clearTouched: vi.fn(),
            focus: vi.fn(),
            blur: vi.fn(),
        };
        fc.state.value = "Hello $name";
        const wrapper = mount(WidgetPreviewableTemplate, {
            props: { modelValue: "Hello $name" },
            global: { provide: { [FieldContextSymbol]: fc } },
        });
        expect(fc.registerDependencyValues).toHaveBeenCalledTimes(1);
        fc.state.dependencyValues.preview_tag_data = { name: "World" };
        await flushPromises();
        expect(wrapper.get('[data-qa="widget-previewable-template-preview"]').text()).toBe("Hello World");
        await wrapper.unmount();
        expect(fc.unregisterDependencyValues).toHaveBeenCalledWith("id1");
    });

    for (const [label, value, expected] of [
        ["null", null, ""],
        ["undefined", undefined, ""],
        ["a number", 42, "42"],
    ]) {
        scopedIt(`renders the preview of ${label} as "${expected}" when tag data is present`, async () => {
            const fc = {
                state: reactive({ dependencyValues: { preview_tag_data: { name: "World" } } }),
                registerDependencyValues: vi.fn().mockReturnValue("id4"),
                unregisterDependencyValues: vi.fn(),
                setTouched: vi.fn(),
                clearTouched: vi.fn(),
                focus: vi.fn(),
                blur: vi.fn(),
            };
            fc.state.value = value;
            const wrapper = mount(WidgetPreviewableTemplate, {
                props: { modelValue: value },
                global: { provide: { [FieldContextSymbol]: fc } },
            });
            await flushPromises();

            expect(wrapper.get('[data-qa="widget-previewable-template-preview"]').text()).toBe(expected);
        });
    }

    scopedIt("previews entity-encoded template text as literal characters", async () => {
        const fc = {
            state: reactive({ dependencyValues: {} }),
            registerDependencyValues: vi.fn().mockReturnValue("id2"),
            unregisterDependencyValues: vi.fn(),
            setTouched: vi.fn(),
            clearTouched: vi.fn(),
            focus: vi.fn(),
            blur: vi.fn(),
        };
        const template = "Use &lt;b&gt;bold&lt;/b&gt; for Smith &amp; Sons";
        fc.state.value = template;
        const wrapper = mount(WidgetPreviewableTemplate, {
            props: { modelValue: template },
            global: { provide: { [FieldContextSymbol]: fc } },
        });
        await flushPromises();

        // The author wrote the tag names to be read, not applied.
        const preview = wrapper.get('[data-qa="widget-previewable-template-preview"]');
        expect(preview.text()).toBe("Use <b>bold</b> for Smith & Sons");
        expect(preview.find("b").exists()).toBe(false);
    });

    scopedIt("previews allowlisted markup as markup and drops the rest", async () => {
        const fc = {
            state: reactive({ dependencyValues: {} }),
            registerDependencyValues: vi.fn().mockReturnValue("id3"),
            unregisterDependencyValues: vi.fn(),
            setTouched: vi.fn(),
            clearTouched: vi.fn(),
            focus: vi.fn(),
            blur: vi.fn(),
        };
        const template = "<b>bold</b><script>alert(1)</scr" + "ipt>";
        fc.state.value = template;
        const wrapper = mount(WidgetPreviewableTemplate, {
            props: { modelValue: template },
            global: { provide: { [FieldContextSymbol]: fc } },
        });
        await flushPromises();

        const preview = wrapper.get('[data-qa="widget-previewable-template-preview"]');
        expect(preview.find("b").exists()).toBe(true);
        expect(preview.find("script").exists()).toBe(false);
        expect(preview.text()).toBe("bold");
    });
});
