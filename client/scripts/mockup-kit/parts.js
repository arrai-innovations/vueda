/**
 * Cuts reusable parts out of the rendered snapshots and writes them as
 * templates for the skill's Python helpers (`scripts/vueda_mockups.py`).
 *
 * Each part is the outer HTML of a real element, found by its `data-qa`,
 * `data-slot`, or `data-field` attribute. Values that a mockup changes are
 * replaced with `{{name}}` tokens. The parts come from the same build as the
 * snapshots and the stylesheet, so a rebuild keeps their class names in step.
 */

const INLINE = "view-update-inline-rows.html";
const SECTIONS = "view-update-sections.html";

// FieldSetTabularInline renders its field details as attributes on its root.
// They do nothing on the page, so the template leaves them out.
const LEAKED_FIELD_SET_ATTRIBUTES = [
    "typedb",
    "typemodel",
    "typeserializer",
    "many",
    "applabel",
    "model",
    "tablebreakpoint",
];

/** Marks where a template accepts extra attributes; serialized as `{{attrs}}`. */
const ATTRS_MARKER = "data-mockup-kit-attrs";

/**
 * @param {Element} root
 * @param {string} selector
 * @param {string} where - Names the snapshot in the error message.
 * @returns {Element}
 */
function one(root, selector, where) {
    const element = root.querySelector(selector);
    if (!element) {
        throw new Error(`Mockup kit part: ${where} has no element matching ${selector}.`);
    }
    return element;
}

/**
 * @param {Element} element
 * @returns {string}
 */
function serialize(element) {
    return element.outerHTML.replaceAll(`${ATTRS_MARKER}=""`, "{{attrs}}");
}

/**
 * Replace an element's content with a token.
 *
 * @param {Element} element
 * @param {string} token
 * @returns {void}
 */
function fill(element, token) {
    element.textContent = `{{${token}}}`;
}

/**
 * The view's content without the runtime `<style>` elements that the snapshot
 * step prepends.
 *
 * @param {Element} snapshot
 * @returns {Element}
 */
function viewRoot(snapshot) {
    const copy = snapshot.cloneNode(true);
    copy.querySelectorAll(":scope > style").forEach((node) => node.remove());
    return copy;
}

/**
 * Cut a part from a copy of a snapshot element.
 *
 * @param {Element} snapshot - The snapshot to read; left unchanged.
 * @param {string} where - The snapshot's file name, for error messages.
 * @param {string} selector - Finds the part's root element.
 * @param {(part: Element) => void} tokenize - Replaces the part's values with tokens.
 * @returns {string}
 */
function cut(snapshot, where, selector, tokenize) {
    const part = one(snapshot, selector, where).cloneNode(true);
    tokenize(part);
    return serialize(part);
}

/**
 * Replace the page title and its actions, which every view starts with.
 *
 * @param {Element} view
 * @param {string} where
 * @returns {void}
 */
function tokenizeTitleRow(view, where) {
    fill(one(view, "h1", where), "title");
    fill(one(view, '[data-qa="page-title-actions"]', where), "title_actions");
}

/**
 * @param {Element} view
 * @param {string} where
 * @param {string} buttonsSelector
 * @returns {void}
 */
function tokenizeRecordView(view, where, buttonsSelector) {
    tokenizeTitleRow(view, where);
    fill(one(view, buttonsSelector, where), "actions");
    // The read view has no secondary group; its template takes no `secondary`.
    const secondary = view.querySelector('[data-qa="sticky-bar-secondary"]');
    if (secondary) {
        fill(secondary, "secondary");
    }
    fill(one(view, '[data-qa="record-name"]', where), "record");
    const firstField = one(view, '[data-slot="field"]', where);
    fill(firstField.parentElement, "body");
}

/**
 * Turn a form field wrapper into a template.
 *
 * @param {Element} field
 * @param {string} where
 * @returns {void}
 */
function tokenizeField(field, where) {
    field.setAttribute("data-field", "{{name}}");
    const label = field.querySelector('[data-slot="field-label"]');
    if (label) {
        label.textContent = "{{label}}{{required}}";
    }
    one(field, "a[name]", where).setAttribute("name", "{{name}}");
    const inner = one(field, '[data-qa="field-renderer-field-inner"]', where);
    fill(inner, "widget");
    inner.after("{{message}}");
}

/**
 * Turn an objects grid into a template with header and row tokens.
 *
 * @param {Element} grid
 * @param {string} where
 * @returns {void}
 */
function tokenizeGrid(grid, where) {
    fill(one(grid, '[data-qa="objects-grid-header-row"]', where), "headers");
    fill(one(grid, '[role="rowgroup"]:not([data-qa="objects-grid-header-row-group"])', where), "rows");
}

/**
 * Header, row, and cell templates for one grid.
 *
 * @param {Element} snapshot
 * @param {string} where
 * @param {string} field - The column to copy the header and cell from.
 * @returns {{header: string, row: string, cell: string}}
 */
function gridCells(snapshot, where, field) {
    const cell = one(snapshot, `[role="cell"][data-field="${field}"]`, where);
    const row = cell.parentElement.cloneNode(true);
    fill(row, "cells");
    return {
        header: cut(snapshot, where, `[role="columnheader"][data-header="${field}"]`, (part) => {
            part.setAttribute("data-header", "{{key}}");
            fill(one(part, '[data-qa="objects-grid-table-header-label"]', where), "label");
        }),
        row: serialize(row),
        cell: cut(snapshot, where, `[role="cell"][data-field="${field}"]`, (part) => {
            part.setAttribute("data-field", "{{key}}");
            fill(part, "value");
        }),
    };
}

/**
 * Buttons with a text label, one per tone, emphasis, and size.
 *
 * @param {Map<string, Element>} snapshots
 * @returns {{[key: string]: string}}
 */
function buttons(snapshots) {
    const found = {};
    for (const snapshot of snapshots.values()) {
        for (const button of snapshot.querySelectorAll('button[data-slot="button"][data-tone][data-emphasis]')) {
            if (button.children.length || !button.textContent.trim()) {
                continue;
            }
            const key = [
                button.getAttribute("data-tone"),
                button.getAttribute("data-emphasis"),
                button.getAttribute("data-size") ?? "default",
            ].join("/");
            if (key in found) {
                continue;
            }
            const part = button.cloneNode(true);
            for (const name of ["form", "type", "data-qa", "aria-label", "title", "disabled"]) {
                part.removeAttribute(name);
            }
            part.setAttribute(ATTRS_MARKER, "");
            fill(part, "label");
            found[key] = serialize(part);
        }
    }
    return Object.fromEntries(Object.entries(found).sort(([a], [b]) => a.localeCompare(b)));
}

/**
 * @param {Map<string, Element>} snapshots - Snapshot root elements by file name.
 * @returns {object} The templates, by part name.
 */
export function extractParts(snapshots) {
    const get = (file) => {
        const snapshot = snapshots.get(file);
        if (!snapshot) {
            throw new Error(`Mockup kit part: no snapshot named ${file}.`);
        }
        return snapshot;
    };
    const update = get("view-update.html");
    const read = get("view-read.html");
    const list = get("view-list-table.html");
    const fieldsUpdate = get("fields-update.html");
    const inline = get("view-update-inline-rows.html");
    const sections = get(SECTIONS);

    const formView = viewRoot(update);
    tokenizeRecordView(formView, "view-update.html", '[data-qa="update-action-buttons"]');

    const readView = viewRoot(read);
    tokenizeRecordView(readView, "view-read.html", '[data-qa="read-action-buttons"]');

    const listView = viewRoot(list);
    tokenizeTitleRow(listView, "view-list-table.html");
    one(listView, '[data-qa="constraints-bar"]', "view-list-table.html").replaceWith("{{constraints}}");
    one(listView, '[data-qa="objects-grid-root"]', "view-list-table.html").replaceWith("{{grid}}");
    const meta = one(listView, '[data-slot="pagination-meta"]', "view-list-table.html").querySelectorAll("span");
    fill(meta[0], "range");
    fill(meta[1], "total");

    return {
        views: {
            form: serialize(formView).replace(/^<body[^>]*>|<\/body>$/g, ""),
            read: serialize(readView).replace(/^<body[^>]*>|<\/body>$/g, ""),
            list: serialize(listView).replace(/^<body[^>]*>|<\/body>$/g, ""),
        },
        field: cut(update, "view-update.html", '[data-slot="field"][data-field="domain"]', (part) =>
            tokenizeField(part, "view-update.html"),
        ),
        read_field: cut(read, "view-read.html", '[data-slot="field"][data-field="account"]', (part) =>
            tokenizeField(part, "view-read.html"),
        ),
        required_marker: one(update, '[data-field="account"] [data-slot="field-label"] > span', "view-update.html")
            .outerHTML,
        field_message: cut(inline, "view-update-inline-rows.html", '[data-slot="field-message"]', (part) =>
            fill(part, "message"),
        ),
        widgets: {
            text_input: cut(update, "view-update.html", '[data-field="account"] input[data-slot="input"]', (part) => {
                part.removeAttribute("aria-required");
                part.setAttribute("name", "{{name}}");
                part.setAttribute("value", "{{value}}");
                part.setAttribute(ATTRS_MARKER, "");
            }),
            // The kit's only editable integer field is an inline row's quantity.
            number_input: cut(
                inline,
                INLINE,
                '[role="cell"][data-field="lines.quantity"] [data-slot="number-field"]',
                (part) => {
                    // The tabular row passes its cell context to the widget, which renders it as attributes.
                    for (const { name } of [...part.attributes]) {
                        if (!["data-slot", "class", "role"].includes(name)) {
                            part.removeAttribute(name);
                        }
                    }
                    const input = one(part, '[data-qa="widget-number-input"]', INLINE);
                    for (const name of ["aria-valuenow", "aria-valuemin", "aria-valuemax", "aria-required", "id"]) {
                        input.removeAttribute(name);
                    }
                    input.setAttribute("value", "{{value}}");
                    input.setAttribute(ATTRS_MARKER, "");
                    // The hidden input carries the submitted name and value.
                    const hidden = one(part, "input[data-hidden]", INLINE);
                    hidden.setAttribute("aria-label", "{{name}}");
                    hidden.setAttribute("name", "{{name}}");
                    hidden.setAttribute("value", "{{value}}");
                },
            ),
            decimal_input: cut(
                update,
                "view-update.html",
                '[data-field="mrr"] [data-qa="widget-decimal-input"]',
                (part) => {
                    part.removeAttribute("aria-required");
                    part.setAttribute("name", "{{name}}");
                    part.setAttribute("value", "{{value}}");
                    part.setAttribute(ATTRS_MARKER, "");
                },
            ),
            textarea: cut(update, "view-update.html", '[data-qa="widget-text-textarea"]', (part) => {
                part.setAttribute("name", "{{name}}");
                part.setAttribute(ATTRS_MARKER, "");
                fill(part, "value");
            }),
            select: cut(update, "view-update.html", '[data-qa="widget-select-dropdown"]', (part) => {
                part.setAttribute(ATTRS_MARKER, "");
                fill(one(part, '[data-slot="select-value"]', "view-update.html"), "value");
            }),
            toggle: cut(update, "view-update.html", '[data-qa="widget-toggle-row"]', (part) => {
                const control = one(part, '[data-qa="widget-toggle"]', "view-update.html");
                control.setAttribute("aria-checked", "{{checked}}");
                for (const element of [control, ...control.querySelectorAll("[data-state]")]) {
                    element.setAttribute("data-state", "{{state}}");
                }
                fill(one(part, '[data-qa="boolean-display-value"]', "view-update.html"), "word");
            }),
            date: cut(fieldsUpdate, "fields-update.html", '[data-qa="widget-date-field"]', (part) => {
                part.removeAttribute("aria-required");
                part.setAttribute(ATTRS_MARKER, "");
                for (const segment of ["month", "day", "year"]) {
                    const element = one(part, `[data-reka-date-field-segment="${segment}"]`, "fields-update.html");
                    element.removeAttribute("aria-valuenow");
                    element.removeAttribute("aria-valuetext");
                    element.removeAttribute("data-placeholder");
                    fill(element, segment);
                }
            }),
            combobox: cut(fieldsUpdate, "fields-update.html", '[data-slot="combobox"]', (part) => {
                const trigger = one(part, '[data-slot="combobox-trigger"]', "fields-update.html");
                trigger.setAttribute(ATTRS_MARKER, "");
                fill(one(trigger, "span", "fields-update.html"), "value");
            }),
            radio_group: cut(fieldsUpdate, "fields-update.html", '[data-qa="widget-radio-group"]', (part) => {
                part.removeAttribute("aria-required");
                fill(part, "options");
            }),
            radio_option_checked: cut(
                fieldsUpdate,
                "fields-update.html",
                '[data-qa="widget-radio-group-option"]:has([aria-checked="true"])',
                (part) => tokenizeRadioOption(part),
            ),
            radio_option: cut(
                fieldsUpdate,
                "fields-update.html",
                '[data-qa="widget-radio-group-option"]:has([aria-checked="false"])',
                (part) => tokenizeRadioOption(part),
            ),
            checkbox: cut(inline, "view-update-inline-rows.html", '[data-qa="widget-checkbox"]', (part) => {
                for (const name of ["aria-required", "id", "size"]) {
                    part.removeAttribute(name);
                }
                part.setAttribute("aria-label", "{{label}}");
                part.setAttribute(ATTRS_MARKER, "");
                part.querySelectorAll("input").forEach((input) => input.remove());
            }),
            read_only: cut(read, "view-read.html", '[data-field="account"] [data-qa="widget-read-only-root"]', (part) =>
                fill(one(part, '[data-qa="widget-read-only-value"]', "view-read.html"), "value"),
            ),
        },
        buttons: buttons(snapshots),
        list: {
            constraints: cut(list, "view-list-table.html", '[data-qa="constraints-bar"]', (part) =>
                fill(one(part, '[data-qa="sort-group-draggable"]', "view-list-table.html"), "chips"),
            ),
            sort_chip: cut(list, "view-list-table.html", '[data-qa="sort-chip"]', (part) => {
                const toggle = one(part, '[data-qa="sort-chip-toggle"]', "view-list-table.html");
                toggle.setAttribute("aria-label", "{{aria_label}}");
                fill(one(toggle, "span", "view-list-table.html"), "label");
                const icon = one(toggle, "svg", "view-list-table.html");
                icon.setAttribute("class", icon.getAttribute("class").replace(/\s*rotate-180\b/, "") + "{{rotate}}");
            }),
            grid: cut(list, "view-list-table.html", '[data-qa="objects-grid-root"]', (part) =>
                tokenizeGrid(part, "view-list-table.html"),
            ),
            ...gridCells(list, "view-list-table.html", "account"),
        },
        layout: {
            section: cut(sections, SECTIONS, '[data-qa="form-section"]:has([data-qa="form-section-aside"])', (part) => {
                fill(one(part, '[data-qa="form-section-title"]', SECTIONS), "title");
                one(part, '[data-qa="form-section-aside"]', SECTIONS).replaceWith("{{aside}}");
                one(part, '[data-qa="form-grid"]', SECTIONS).replaceWith("{{body}}");
            }),
            section_aside: cut(sections, SECTIONS, '[data-qa="form-section-aside"]', (part) => fill(part, "aside")),
            grid: cut(sections, SECTIONS, '[data-qa="form-grid"]', (part) => fill(part, "cells")),
            // A wrapper element carries each field's span, until a field can carry it itself.
            cell: cut(sections, SECTIONS, '[data-qa="form-grid"] > [data-col]', (part) => {
                part.setAttribute("data-col", "{{span}}");
                fill(part, "field");
            }),
            full_cell: cut(sections, SECTIONS, '[data-qa="form-grid"] > :not([data-col])', (part) =>
                fill(part, "field"),
            ),
        },
        inline: {
            field_set: cut(inline, INLINE, '[data-qa="field-set-tabular-inline-root"]', (part) => {
                for (const name of LEAKED_FIELD_SET_ATTRIBUTES) {
                    part.removeAttribute(name);
                }
                fill(one(part, '[data-qa="field-set-tabular-inline-title"]', INLINE), "label");
                fill(one(part, '[data-qa="field-set-tabular-inline-action-bar"]', INLINE), "actions");
                fill(one(part, '[data-qa="field-set-tabular-inline-body"]', INLINE), "grid");
            }),
            grid: cut(inline, INLINE, '[data-qa="objects-grid-root"]', (part) => tokenizeGrid(part, INLINE)),
            ...gridCells(inline, INLINE, "lines.description"),
            create_button: one(inline, '[data-qa="field-set-tabular-inline-action-bar"] > button', INLINE).outerHTML,
            field: cut(inline, INLINE, '[role="cell"][data-field="lines.quantity"] [data-slot="field"]', (part) => {
                tokenizeField(part, INLINE);
                part.querySelector('[data-qa="field-renderer-field-inner"] ~ [data-slot="field-message"]')?.remove();
            }),
        },
    };
}

/**
 * @param {Element} option
 * @returns {void}
 */
function tokenizeRadioOption(option) {
    const item = one(option, '[data-slot="radio-group-item"]', "fields-update.html");
    item.setAttribute("value", "{{value}}");
    item.setAttribute("aria-label", "{{label}}");
    item.removeAttribute("data-active");
    fill(one(option, '[data-qa="widget-radio-group-label"]', "fields-update.html"), "label");
}
