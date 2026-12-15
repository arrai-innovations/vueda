/**
 * @module .vitepress/theme/fixtures/showcaseQuote
 *
 * Seeded metadata and endpoints for a quote whose `lines` relation the update view
 * edits as a tabular inline: one table row per line. One line's quantity is over the
 * field's maximum, so the form opens with a validation error inside a table row.
 */
import { modelRoutes } from "./showcaseRecords.js";
import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";
import { storeModelInfo } from "@vueda/stores/storeModelInfo.js";
import { getAppModelDotName } from "@vueda/utils/case.js";

const MODEL = "quote";

/** The largest quantity that one line accepts. */
export const QUOTE_LINE_MAX_QUANTITY = 500;

// As the server sends them, expansion fields carry no `name`: the inline qualifies each one
// with the relation's name.
const LINE_FIELDS = {
    id: {
        label: "ID",
        typeDb: "AutoField",
        typeModel: "AutoField",
        typeSerializer: "IntegerField",
        many: false,
        readOnly: true,
        required: false,
        pk: true,
    },
    description: {
        label: "Description",
        typeDb: "CharField",
        typeModel: "CharField",
        typeSerializer: "CharField",
        many: false,
        readOnly: false,
        required: true,
        maxLength: 120,
    },
    quantity: {
        label: "Quantity",
        typeDb: "IntegerField",
        typeModel: "IntegerField",
        typeSerializer: "IntegerField",
        many: false,
        readOnly: false,
        required: true,
        minValue: 1,
        maxValue: QUOTE_LINE_MAX_QUANTITY,
    },
    unitPrice: {
        label: "Unit price",
        typeDb: "DecimalField",
        typeModel: "DecimalField",
        typeSerializer: "DecimalField",
        many: false,
        readOnly: true,
        required: false,
        maxDigits: 8,
        decimalPlaces: 2,
    },
};

/**
 * @param {string} app - App label the model is registered under.
 * @returns {import('@vueda/stores/storeModelInfo.js').ModelInfo}
 */
export function quoteModelInfo(app) {
    return {
        appLabel: app,
        model: MODEL,
        verboseName: "quote",
        verboseNamePlural: "quotes",
        pk: "id",
        fields: {
            id: {
                name: "id",
                label: "ID",
                typeDb: "AutoField",
                typeModel: "AutoField",
                typeSerializer: "IntegerField",
                many: false,
                readOnly: true,
                required: false,
                pk: true,
            },
            reference: {
                name: "reference",
                label: "Reference",
                typeDb: "CharField",
                typeModel: "CharField",
                typeSerializer: "CharField",
                many: false,
                readOnly: false,
                required: true,
                maxLength: 40,
            },
            lines: {
                name: "lines",
                label: "Lines",
                typeDb: "",
                typeModel: "",
                typeSerializer: "ListSerializer",
                many: true,
                readOnly: false,
                required: false,
            },
        },
        expand: [{ name: "lines", appLabel: app, model: "quoteline", f: LINE_FIELDS }],
        actions: [
            { name: "retrieve", detail: true, bulk: false, methodNames: ["get"] },
            { name: "update", detail: true, bulk: false, methodNames: ["put"] },
            { name: "partial_update", detail: true, bulk: false, methodNames: ["patch"] },
        ],
        ordering: { default: ["id"], fields: [{ name: "id", type: "numeric", ascending: true }] },
        filtering: {},
        permissions: [],
    };
}

/** The quote that the update view opens. The second line's quantity is over the maximum. */
export const QUOTE_RECORDS = [
    {
        id: 1,
        reference: "Q-1042",
        lines: [
            { id: 11, description: "Front print, 10 x 4 in", quantity: 48, unitPrice: "2.31" },
            { id: 12, description: "Sleeve print, 3 x 3 in", quantity: 650, unitPrice: "0.59" },
            { id: 13, description: "Back print, 11 x 11 in", quantity: 120, unitPrice: "6.55" },
        ],
    },
];

/**
 * Build the matched `seed` / `api` pair for the quote update view.
 *
 * @param {object} [options]
 * @param {string} [options.app] - App label the demo mounts under.
 * @returns {{ app: string, model: string, seed: Function, api: object[] }}
 */
export function quoteScenario({ app = "showcasequote" } = {}) {
    return {
        app,
        model: MODEL,
        seed: (pinia) => {
            storeModelInfo(pinia).infos[getAppModelDotName({ app, model: MODEL })] = quoteModelInfo(app);
            storeModelConfig(pinia).setConfig({ app, model: MODEL }, null, {
                update: {
                    displayFields: ["reference", "lines"],
                    expand: ["lines"],
                    fieldComponents: { lines: "FieldSetTabularInline" },
                    // Open the rows on load. jsdom matches no media query, so the table layout
                    // needs the smallest breakpoint.
                    fieldProps: { lines: { hiddenByDefault: "never", tableBreakpoint: "xs" } },
                },
            });
        },
        api: modelRoutes({
            app,
            model: MODEL,
            records: QUOTE_RECORDS,
            availableActions: ["retrieve", "update", "partial_update"],
        }),
    };
}
