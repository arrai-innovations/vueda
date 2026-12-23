import { scopedIt } from "@tests/unit/utils.js";
import TextAlign from "@tiptap/extension-text-align";
import { EditorContent } from "@tiptap/vue-3";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FormModel from "@vueda/form/form-model/FormModel.vue";
import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";
import { useForm } from "@vueda/use/useForm.js";
import { clearWidgetHtmlConfigOverrides, overrideWidgetHtmlConfig } from "@vueda/widgets/widgetHtmlConfig.js";
import { createPinia, setActivePinia } from "pinia";
import { defineComponent, h, reactive } from "vue";

// Only the model info request is stubbed. The model config store, the form, and Tiptap are real.
const fetchModelInfo = vi.hoisted(() => vi.fn());
vi.mock("@vueda/stores/storeModelInfo.js", () => ({ storeModelInfo: () => ({ fetchModelInfo }) }));

enableAutoUnmount(afterEach);
afterEach(() => clearWidgetHtmlConfigOverrides());

const textField = (label) => ({
    label,
    many: false,
    readOnly: false,
    required: false,
    typeSerializer: "CharField",
    typeModel: "TextField",
});

const mountForm = async ({ modelConfig = {}, formProps = {}, initialValues = {} } = {}) => {
    const pinia = createPinia();
    setActivePinia(pinia);
    fetchModelInfo.mockResolvedValue({
        appLabel: "faq",
        model: "entry",
        verboseName: "entry",
        verboseNamePlural: "entries",
        pk: "id",
        fields: { question: textField("Question"), answer: textField("Answer") },
        actions: [{ name: "update", detail: true, bulk: false, methodNames: ["put"], parameters: ["pk"] }],
        expand: [],
    });
    storeModelConfig().setConfig(
        { app: "faq", model: "entry" },
        {
            fields: ["question", "answer"],
            widgetComponents: { question: "WidgetHtml", answer: "WidgetHtml" },
            ...modelConfig,
        },
    );
    let form;
    const wrapper = mount(
        defineComponent({
            setup() {
                form = useForm(reactive({ initialValues: { question: "", answer: "", ...initialValues } }));
                return () => h(FormModel, { app: "faq", model: "entry", view: "update", ...formProps });
            },
        }),
        { attachTo: document.body, global: { plugins: [pinia] } },
    );
    // Field widgets load as async components.
    await vi.waitFor(() => expect(wrapper.findAll('[data-qa="widget-html-toolbar"]')).toHaveLength(2));
    const toolbars = wrapper
        .findAll('[data-qa="widget-html-toolbar"]')
        .map((toolbar) => toolbar.findAll("button").map((button) => button.attributes("title")));
    const editors = wrapper.findAllComponents(EditorContent).map((content) => content.props("editor"));
    return { form, toolbars, editors };
};

const without =
    (...keys) =>
    (config) => ({ ...config, toolbar: config.toolbar.filter((item) => !keys.includes(item.key)) });

describe("lib/widgets/WidgetHtml.vue", () => {
    describe("Config from the model config store", () => {
        scopedIt("changes one field's toolbar and leaves the other field's toolbar alone", async () => {
            const { toolbars } = await mountForm({
                modelConfig: { widgetProps: { answer: { editorConfig: without("heading1") } } },
            });

            expect(toolbars[0]).toContain("Heading 1");
            expect(toolbars[1]).toEqual(toolbars[0].filter((title) => title !== "Heading 1"));
        });

        scopedIt("replaces the model config function with the one from the view", async () => {
            const { toolbars } = await mountForm({
                modelConfig: { widgetProps: { answer: { editorConfig: without("heading1") } } },
                formProps: { widgetProps: { answer: { editorConfig: without("bold") } } },
            });

            expect(toolbars[1]).toContain("Heading 1");
            expect(toolbars[1]).not.toContain("Bold");
        });

        scopedIt("applies the site-wide function before the field's function", async () => {
            overrideWidgetHtmlConfig(without("bold"));

            const { toolbars } = await mountForm({
                modelConfig: { widgetProps: { answer: { editorConfig: without("heading1") } } },
            });

            expect(toolbars[0]).not.toContain("Bold");
            expect(toolbars[0]).toContain("Heading 1");
            expect(toolbars[1]).not.toContain("Bold");
            expect(toolbars[1]).not.toContain("Heading 1");
        });

        scopedIt("gives the editor an extension that a model config function returns, with its methods", async () => {
            const { form, editors } = await mountForm({
                modelConfig: {
                    widgetProps: {
                        answer: {
                            editorConfig: (config) => ({
                                ...config,
                                extensions: [...config.extensions, TextAlign.configure({ types: ["paragraph"] })],
                            }),
                        },
                    },
                },
                initialValues: { answer: '<p style="text-align: center">Text</p>' },
            });

            const extension = editors[1].options.extensions.find(({ name }) => name === "textAlign");
            expect(extension.configure).toBeTypeOf("function");
            editors[1].commands.insertContentAt(1, "More ");
            await flushPromises();
            expect(form.state.values.answer).toBe('<p style="text-align: center;">More Text</p>');
        });
    });
});
