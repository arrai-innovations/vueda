/**
 * @module utils/case
 * @description Memoized case-conversion utilities for deriving route parts, CRUD names, and display titles from app and
 *  model names.
 */
import { unwrapNested } from "@arrai-innovations/reactive-helpers";
import camelCase from "lodash-es/camelCase.js";
import lowerCase from "lodash-es/lowerCase.js";
import memoize from "lodash-es/memoize.js";
import snakeCase from "lodash-es/snakeCase.js";
import startCase from "lodash-es/startCase.js";
import upperFirst from "lodash-es/upperFirst.js";
import pluralize from "pluralize";

/**
 * Get the server route app part in snake_case for a given app.
 * This is useful for generating server routes in snake_case format, for use in VUEDA urls.
 *
 * @param {string} appOrModel - The app or model name.
 * @returns {string} The app or model name in lowercase & snake_case.
 */
export const getServerRoutePart = memoize((appOrModel) => {
    return `${snakeCase(appOrModel).toLowerCase()}`;
}, unwrapNested);

/**
 * Get the PascalCase name for a given model.
 * This is useful for generating class names or file names in PascalCase format.
 *
 * @param {string} model - The model name.
 * @returns {string} The PascalCase name.
 */
export const getPascalCaseName = memoize((model) => {
    return `${startCase(model).replace(/ /g, "")}`;
}, unwrapNested);

/**
 * Get the client route part in snake_case for a given model.
 *
 * @param {string} appOrModel - The app or model name.
 * @returns {string} The app or model name in lowercase & snake_case.
 */
export const getClientRoutePart = memoize((appOrModel) => {
    return `${snakeCase(appOrModel).toLowerCase()}`;
}, unwrapNested);

/**
 * Get the lower case title for a given model.
 *
 * @param {string} model - The model name.
 * @returns {string} The lower case title.
 */
export const getLowerTitle = memoize((model) => {
    return `${lowerCase(model)}`;
}, unwrapNested);

/**
 * Puts a name in sentence case: capitalizes its first letter and keeps the rest of the name as written.
 *
 * Use it for text that starts a title, a label, or a sentence. A name that a project supplies, such as a model's
 * verbose name or a transition's display name, keeps its own capitals and punctuation, so "SKU count" and "Re-open"
 * stay as they are.
 *
 * @param {string} text - The name.
 * @returns {string} The name with its first letter capitalized. The result is empty when `text` is empty.
 */
export const sentenceCase = memoize((text) => {
    return upperFirst(text ?? "");
}, unwrapNested);

/**
 * Puts a name in the case that it takes in the middle of a sentence: lower-cases its first letter and keeps the rest
 * of the name as written.
 *
 * A name that starts with an acronym, such as "SKU recount", keeps its first letter. Only the first letter changes, so
 * "Re-open" becomes "re-open".
 *
 * @param {string} text - The name.
 * @returns {string} The name for use mid-sentence. The result is empty when `text` is empty.
 */
export const midSentenceCase = memoize((text) => {
    const value = text ?? "";
    return /^\p{Lu}\p{Lu}/u.test(value) ? value : value.charAt(0).toLowerCase() + value.slice(1);
}, unwrapNested);

/**
 * Turns a code name, such as an action name or a field name, into a title in sentence case.
 *
 * The code name splits into lower-case words, and the first word is capitalized: `partial_update` becomes
 * "Partial update", and `sendReminderEmail` becomes "Send reminder email". Use it only for names that come from code.
 * Use {@link sentenceCase} for a name that a project supplies, so that the name keeps its casing and punctuation.
 *
 * @param {string} name - The code name.
 * @returns {string} The title. The result is empty when `name` is empty.
 */
export const getSentenceTitle = memoize((name) => {
    return sentenceCase(getLowerTitle(name ?? ""));
}, unwrapNested);

/**
 * Builds the button label for a workflow transition.
 *
 * The label is the transition's display name in sentence case, so "Re-open" stays "Re-open". When the transition has
 * no display name, the label is its code split into words in sentence case: `re_open` becomes "Re open".
 *
 * @param {{code: string, name?: string}} transition - A workflow transition, as `valid_transitions` lists it.
 * @returns {string} The label.
 */
export function getTransitionLabel(transition) {
    return transition?.name ? sentenceCase(transition.name) : getSentenceTitle(transition?.code);
}

/**
 * Get the primary key route part in camelCase for a given model.
 *
 * @param {string} model - The model name.
 * @returns {string} The primary key route part.
 */
export const getClientPkRoutePart = memoize((model) => {
    return `${camelCase(model)}`;
}, unwrapNested);

/**
 * Get the pluralized title for a given model.
 *
 * @param {string} model - The model name.
 * @returns {string} The pluralized title.
 */
export const getPluralizedTitle = memoize((model) => {
    const words = model.split(" ");
    words.push(pluralize(words.pop()));
    return words.join(" ");
}, unwrapNested);

/**
 * Get the normalized key (lowercase without spaces) for a given app, model or view identifier.
 *
 * @param {string} idx - The identifier.
 * @returns {string} The normalized key.
 */
export const getNormalizedKey = memoize((idx) => {
    return `${lowerCase(idx).replace(/ /g, "")}`;
}, unwrapNested);

/**
 * Get the app model dot name for a given app and model.
 *
 * @param {object} params - The parameters.
 * @param {string} params.app - The app name.
 * @param {string} params.model - The model name.
 * @returns {string} The app model dot name.
 */
export const getAppModelDotName = memoize(
    ({ app, model }) => {
        return `${getNormalizedKey(app)}.${getNormalizedKey(model)}`;
    },
    ({ app, model }) => {
        return unwrapNested(app) + "." + unwrapNested(model);
    },
);

/**
 * Get the app model view dot name for a given app, model, and view.
 * Keys for one model are the getAppModelDotName() key alone or followed by "-", so filter them with
 * startsWith() on that key plus "-", not on the bare key, which also matches models with longer names.
 * @param {object} params - The parameters.
 * @param {string} params.app - The app name.
 * @param {string} params.model - The model name.
 * @param {string} params.view - The view name.
 * @returns {string} The app model view dot name.
 */
export const getAppModelViewDotName = memoize(
    ({ app, model, view }) => {
        return `${getAppModelDotName({ app, model })}-${getNormalizedKey(view)}`;
    },
    ({ app, model, view }) => unwrapNested(app) + "." + unwrapNested(model) + "-" + unwrapNested(view),
);

/**
 * Get the CRUD name for a given model and view.
 *
 * @param {object} params - The parameters.
 * @param {string} params.app - The app name.
 * @param {string} params.model - The model name.
 * @param {string} params.view - The view name.
 * @returns {string} The CRUD name.
 */
export const getCRUDName = memoize(
    ({ app, model, view, bulk }) => {
        const name = `${getClientRoutePart(app)}.${getClientRoutePart(model)}-${view}`;
        return bulk ? `${name}-bulk` : name;
    },
    ({ app, model, view, bulk }) =>
        unwrapNested(app) + "." + unwrapNested(model) + "-" + unwrapNested(view) + (bulk ? "-bulk" : ""),
);

/**
 * For turning various `dev_strs` or `DevStrs` or `devStrs` into a human-readable titles (`Dev Strs`).
 *
 * @param {string} model - The model name.
 * @returns {string} The human-readable title.
 */
export const memoizedStartCase = memoize(startCase, unwrapNested);
/**
 * For turning various `dev_strs` or `DevStrs` or `devStrs` into a human-readable titles (`Dev Strs`).
 *
 * @param {string} model - The model name.
 * @returns {string} The human-readable title.
 */
export const memoizedSnakeCase = memoize(snakeCase, unwrapNested);
