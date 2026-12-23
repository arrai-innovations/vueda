/**
 * @module widgets/widgetHtmlConfig
 * @description The Tiptap extensions, toolbar, and preview allowlist that `WidgetHtml` uses, and the functions that
 * change them for a whole site.
 */
import StarterKit from "@tiptap/starter-kit";
import WidgetHtmlLinkPanel from "@vueda/widgets/WidgetHtmlLinkPanel.vue";
import isFunction from "lodash-es/isFunction.js";
import { h } from "vue";

/**
 * One toolbar button. A click runs `command`, or opens and closes `panel` when the item has one.
 *
 * @typedef {object} WidgetHtmlToolbarItem
 * @property {string} key - Identifies the item. Each key appears once in a toolbar.
 * @property {string} title - The button's tooltip and accessible name.
 * @property {import('vue').Component} label - The button's content, as a render function or a component.
 * @property {(editor: import('@tiptap/vue-3').Editor) => boolean} [isActive] - Whether the button shows as pressed.
 *  Omit it for a command that has no on and off state.
 * @property {(editor: import('@tiptap/vue-3').Editor) => void} [command] - Runs when the user clicks the button.
 * @property {import('vue').Component} [panel] - A component that opens below the toolbar when the user clicks the
 *  button. It receives the editor as its `editor` prop and emits `close` to close itself.
 */

/**
 * @typedef {object} WidgetHtmlConfig
 * @property {import('@tiptap/vue-3').AnyExtension[]} extensions - The Tiptap extensions that the editor loads.
 * @property {(WidgetHtmlToolbarItem|'separator')[]} toolbar - The toolbar, in display order. The string `"separator"`
 *  draws a dividing line.
 * @property {string[]} allowedTags - The HTML tags that a template preview keeps.
 * @property {string[]} allowedAttributes - The HTML attributes that a template preview keeps.
 */

/**
 * Receives the config that the earlier layers produced and returns the full config.
 *
 * @typedef {(config: WidgetHtmlConfig) => WidgetHtmlConfig} WidgetHtmlConfigFunction
 */

/**
 * A toolbar item that adds, edits, and removes a link. The default toolbar does not include it. The Link extension
 * decides which addresses the item accepts.
 *
 * @type {WidgetHtmlToolbarItem}
 */
export const linkToolbarItem = {
    key: "link",
    title: "Link",
    label: () => "Link",
    isActive: (editor) => editor.isActive("link"),
    panel: WidgetHtmlLinkPanel,
};

/** @type {(WidgetHtmlToolbarItem|'separator')[]} */
const defaultToolbar = [
    {
        key: "bold",
        title: "Bold",
        label: () => h("strong", "B"),
        isActive: (editor) => editor.isActive("bold"),
        command: (editor) => editor.chain().focus().toggleBold().run(),
    },
    {
        key: "italic",
        title: "Italic",
        label: () => h("em", "I"),
        isActive: (editor) => editor.isActive("italic"),
        command: (editor) => editor.chain().focus().toggleItalic().run(),
    },
    {
        key: "underline",
        title: "Underline",
        label: () => h("u", "U"),
        isActive: (editor) => editor.isActive("underline"),
        command: (editor) => editor.chain().focus().toggleUnderline().run(),
    },
    {
        key: "strike",
        title: "Strikethrough",
        label: () => h("s", "S"),
        isActive: (editor) => editor.isActive("strike"),
        command: (editor) => editor.chain().focus().toggleStrike().run(),
    },
    "separator",
    {
        key: "heading1",
        title: "Heading 1",
        label: () => "H1",
        isActive: (editor) => editor.isActive("heading", { level: 1 }),
        command: (editor) => editor.chain().focus().toggleHeading({ level: 1 }).run(),
    },
    {
        key: "heading2",
        title: "Heading 2",
        label: () => "H2",
        isActive: (editor) => editor.isActive("heading", { level: 2 }),
        command: (editor) => editor.chain().focus().toggleHeading({ level: 2 }).run(),
    },
    "separator",
    {
        key: "bulletList",
        title: "Bullet list",
        label: () => "\u2022",
        isActive: (editor) => editor.isActive("bulletList"),
        command: (editor) => editor.chain().focus().toggleBulletList().run(),
    },
    {
        key: "orderedList",
        title: "Ordered list",
        label: () => "1.",
        isActive: (editor) => editor.isActive("orderedList"),
        command: (editor) => editor.chain().focus().toggleOrderedList().run(),
    },
    "separator",
    {
        key: "blockquote",
        title: "Blockquote",
        label: () => "\u201c",
        isActive: (editor) => editor.isActive("blockquote"),
        command: (editor) => editor.chain().focus().toggleBlockquote().run(),
    },
    {
        key: "codeBlock",
        title: "Code block",
        label: () => "</>",
        isActive: (editor) => editor.isActive("codeBlock"),
        command: (editor) => editor.chain().focus().toggleCodeBlock().run(),
    },
];

/**
 * Every tag that the default extensions write, plus `b` and `i` for markup that was written elsewhere.
 */
const defaultAllowedTags = [
    ...["p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6"],
    ...["strong", "b", "em", "i", "u", "s", "code", "a"],
    ...["ul", "ol", "li", "blockquote", "pre"],
];

const defaultAllowedAttributes = ["href", "target", "rel", "start", "type"];

const configKeys = ["extensions", "toolbar", "allowedTags", "allowedAttributes"];

/**
 * Build a new default config, so that a config function that changes an array in place affects only one resolution.
 *
 * @returns {WidgetHtmlConfig}
 */
const getDefaultConfig = () => ({
    // A click on a link places the cursor instead of opening a new tab.
    extensions: [StarterKit.configure({ link: { openOnClick: false } })],
    toolbar: [...defaultToolbar],
    allowedTags: [...defaultAllowedTags],
    allowedAttributes: [...defaultAllowedAttributes],
});

/** @type {WidgetHtmlConfigFunction[]} */
let overrides = [];

/**
 * Change the config of every `WidgetHtml` that mounts after this call. Call it while the application starts.
 * Functions apply in the order in which they were registered.
 *
 * @param {WidgetHtmlConfigFunction} configFunction - Receives the config so far and returns the full config.
 * @returns {void}
 * @throws {TypeError} When `configFunction` is not a function.
 */
export function overrideWidgetHtmlConfig(configFunction) {
    if (!isFunction(configFunction)) {
        throw new TypeError("overrideWidgetHtmlConfig needs a function that receives the config and returns it.");
    }
    overrides.push(configFunction);
}

/**
 * Remove every function that `overrideWidgetHtmlConfig` registered. Use it to reset the config between tests.
 *
 * @returns {void}
 */
export function clearWidgetHtmlConfigOverrides() {
    overrides = [];
}

/**
 * Resolve the config for one editor. The layers apply in this order: the defaults, the functions that
 * `overrideWidgetHtmlConfig` registered, then `editorConfig`.
 *
 * @param {WidgetHtmlConfigFunction} [editorConfig] - The config function for one field.
 * @returns {WidgetHtmlConfig} The resolved config.
 * @throws {TypeError} When a config function does not return all four arrays.
 */
export function resolveWidgetHtmlConfig(editorConfig) {
    const layers = editorConfig ? [...overrides, editorConfig] : overrides;
    return layers.reduce((config, layer) => {
        const next = layer(config);
        const missing = configKeys.filter((key) => !Array.isArray(next?.[key]));
        if (missing.length) {
            throw new TypeError(
                `A WidgetHtml config function must return the full config. Missing arrays: ${missing.join(", ")}. ` +
                    "Start from the config that the function receives: (config) => ({ ...config, toolbar: [...] }).",
            );
        }
        return next;
    }, getDefaultConfig());
}
