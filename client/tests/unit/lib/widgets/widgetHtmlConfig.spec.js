import { Editor } from "@tiptap/vue-3";
import {
    clearWidgetHtmlConfigOverrides,
    linkToolbarItem,
    overrideWidgetHtmlConfig,
    resolveWidgetHtmlConfig,
} from "@vueda/widgets/widgetHtmlConfig.js";

afterEach(() => clearWidgetHtmlConfigOverrides());

const append =
    (...tags) =>
    (config) => ({ ...config, allowedTags: [...config.allowedTags, ...tags] });

describe("lib/widgets/widgetHtmlConfig.js", () => {
    it("applies the registered functions in order, then the editor's own function", () => {
        overrideWidgetHtmlConfig(append("first"));
        overrideWidgetHtmlConfig(append("second"));

        const { allowedTags } = resolveWidgetHtmlConfig(append("field"));

        expect(allowedTags.slice(-3)).toEqual(["first", "second", "field"]);
        expect(allowedTags[0]).toBe("p");
    });

    it("returns to the defaults when the overrides are cleared", () => {
        const defaults = resolveWidgetHtmlConfig().allowedTags;
        overrideWidgetHtmlConfig(append("first"));

        clearWidgetHtmlConfigOverrides();

        expect(resolveWidgetHtmlConfig().allowedTags).toEqual(defaults);
    });

    it("keeps a config function that changes an array in place out of later configs", () => {
        const defaults = resolveWidgetHtmlConfig().toolbar;

        resolveWidgetHtmlConfig((config) => {
            config.toolbar.length = 0;
            return config;
        });

        expect(resolveWidgetHtmlConfig().toolbar).toEqual(defaults);
    });

    it("rejects a function that returns part of the config", () => {
        expect(() => resolveWidgetHtmlConfig(({ extensions, toolbar }) => ({ extensions, toolbar }))).toThrow(
            /Missing arrays: allowedTags, allowedAttributes/,
        );
        expect(() => resolveWidgetHtmlConfig(() => undefined)).toThrow(TypeError);
        expect(() => overrideWidgetHtmlConfig({ toolbar: [] })).toThrow(TypeError);
    });

    it("leaves the Link item out of the default toolbar", () => {
        expect(resolveWidgetHtmlConfig().toolbar).not.toContain(linkToolbarItem);
    });

    it("keeps links closed on click after a project reconfigures StarterKit", () => {
        const { extensions } = resolveWidgetHtmlConfig((config) => ({
            ...config,
            extensions: config.extensions.map((extension) =>
                extension.name === "starterKit" ? extension.configure({ heading: { levels: [1, 2, 3] } }) : extension,
            ),
        }));
        const editor = new Editor({ extensions });
        const optionsOf = (name) => editor.extensionManager.extensions.find((e) => e.name === name).options;

        expect(optionsOf("link").openOnClick).toBe(false);
        expect(optionsOf("heading").levels).toEqual([1, 2, 3]);
        editor.destroy();
    });

    it("allows every tag that the default extensions write", () => {
        const { extensions, allowedTags, allowedAttributes } = resolveWidgetHtmlConfig();
        const headings = [1, 2, 3, 4, 5, 6].map((level) => `<h${level}>h</h${level}>`).join("");
        const editor = new Editor({
            extensions,
            content:
                `${headings}<p><strong>b</strong><em>i</em><u>u</u><s>s</s><code>c</code><br>x` +
                '<a href="https://example.com">l</a></p><blockquote><p>q</p></blockquote><pre><code>p</code></pre>' +
                '<hr><ul><li><p>u</p></li></ul><ol start="3" type="a"><li><p>o</p></li></ol>',
        });
        const elements = [...new DOMParser().parseFromString(editor.getHTML(), "text/html").body.querySelectorAll("*")];
        const tags = new Set(elements.map((element) => element.localName));
        const attributes = new Set(elements.flatMap((element) => element.getAttributeNames()));

        expect(tags.size).toBeGreaterThan(18);
        expect([...tags].filter((tag) => !allowedTags.includes(tag))).toEqual([]);
        expect([...attributes].sort()).toEqual([...allowedAttributes].sort());
        editor.destroy();
    });
});
