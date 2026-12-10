/**
 * @module utils/submittedPaths
 * @description Maps the field paths in a server response to the paths that the form's fields read: list indexes
 *  written as object keys become `[n]` indexes, and submitted list indexes become displayed list indexes.
 */

const ARRAY_ITEM_PATH = /^(.*)\[(\d+)\]$/;
const ARRAY_INDEX = /\[(\d+)\]/g;
const PATH_SEGMENT = /\[(\d+)\]|\.?([^.[\]]+)/g;
const INDEX_KEY = /^(?:0|[1-9]\d*)$/;
const DOTTED_INDEX = /\.\d/;

/**
 * Rewrites each `.n` segment that names an item of a list in `values` as `[n]`.
 *
 * @param {string} path - A path that the server reported, such as `rows.1.q`.
 * @param {object} values - The values that the path refers to.
 * @returns {string} The path with list indexes in brackets, such as `rows[1].q`.
 * @private
 */
function toListIndexPath(path, values) {
    if (!DOTTED_INDEX.test(path)) {
        return path;
    }
    let result = "";
    let value = values;
    for (const [, bracketIndex, key] of path.matchAll(PATH_SEGMENT)) {
        const index = bracketIndex ?? (Array.isArray(value) && INDEX_KEY.test(key) ? key : undefined);
        if (index !== undefined) {
            result += `[${index}]`;
            value = Array.isArray(value) ? value[Number(index)] : undefined;
        } else {
            result += result ? `.${key}` : key;
            value = value !== null && typeof value === "object" && Object.hasOwn(value, key) ? value[key] : undefined;
        }
    }
    return result;
}

/**
 * Writes the list indexes in the keys of server feedback as `[n]`.
 *
 * While DRF validates the parent, it reports the errors of a nested list as an object keyed by row index, such as
 * `{"rows": {"1": {"q": [...]}}}`. Flattened, that gives the path `rows.1.q`, but a field in a row reads
 * `rows[1].q`. This function writes a key segment that is a non-negative integer as `[n]` when the value at the
 * path so far is a list in `values`. It checks each nesting level the same way. Every other segment keeps its form.
 * An error on the list itself, such as `rows.non_field_errors`, and a numeric key under an object keep their paths.
 *
 * The function changes path syntax only. Each index keeps the number that the server sent. Pass the values that the
 * server received, so that each list matches the list that the server checked. Under an index past the end of a
 * list, the function cannot tell which values are lists, so the rest of the path keeps its dot form. A key that
 * already uses `[n]` keeps it, so a second call returns the same keys.
 *
 * @param {{[path: string]: any}} feedback - Server errors or messages keyed by path.
 * @param {object} values - The values that the paths refer to.
 * @returns {{[path: string]: any}} The same values keyed by paths with bracketed list indexes.
 * @example
 * toListIndexPaths({ "rows.1.q": ["bad"] }, { rows: [{ q: "a" }, { q: "b" }] });
 * // { "rows[1].q": ["bad"] }
 */
export function toListIndexPaths(feedback, values) {
    if (!feedback) {
        return feedback;
    }
    return Object.fromEntries(Object.entries(feedback).map(([path, value]) => [toListIndexPath(path, values), value]));
}

/**
 * Lists the array items that a form leaves out of its submitted values.
 *
 * `useForm`'s `submittingValues` removes each ignored array item and closes the gap, so the items after it move to
 * lower indexes. Call this when you build the request. The result describes that request even if the user marks or
 * unmarks rows before the response arrives.
 *
 * @param {{[path: string]: boolean}} ignored - The form's `state.ignored`.
 * @returns {string[]} The displayed paths of the ignored array items, such as `rows[0]`.
 */
export function ignoredArrayItems(ignored) {
    return Object.entries(ignored ?? {})
        .filter(([path, value]) => value === true && ARRAY_ITEM_PATH.test(path))
        .map(([path]) => path);
}

/**
 * Builds a map from each array's displayed path to the ascending indexes of its ignored items.
 *
 * @param {string[]} ignoredItems - Paths that `ignoredArrayItems` returned.
 * @returns {Map<string, number[]>} The ignored indexes for each array.
 * @private
 */
function ignoredIndexesByArray(ignoredItems) {
    const byArray = new Map();
    for (const path of ignoredItems) {
        const [, arrayPath, index] = path.match(ARRAY_ITEM_PATH);
        if (!byArray.has(arrayPath)) {
            byArray.set(arrayPath, []);
        }
        byArray.get(arrayPath).push(Number(index));
    }
    for (const indexes of byArray.values()) {
        indexes.sort((a, b) => a - b);
    }
    return byArray;
}

/**
 * Maps one submitted path to the displayed path.
 *
 * @param {string} path - A path that the server reported, such as `rows[1].q`.
 * @param {Map<string, number[]>} byArray - The ignored indexes for each array, keyed by displayed path.
 * @returns {string} The path of the same item in the displayed values.
 * @private
 */
function toDisplayedPath(path, byArray) {
    let displayed = "";
    let consumed = 0;
    for (const match of path.matchAll(ARRAY_INDEX)) {
        displayed += path.slice(consumed, match.index);
        consumed = match.index + match[0].length;
        let index = Number(match[1]);
        // The ignored indexes are displayed indexes in ascending order. Each one at or below the item's
        // displayed index was skipped when the list closed its gaps.
        for (const ignoredIndex of byArray.get(displayed) ?? []) {
            if (ignoredIndex <= index) {
                index += 1;
            }
        }
        displayed += `[${index}]`;
    }
    return displayed + path.slice(consumed);
}

/**
 * Maps the keys of server feedback from submitted list indexes to displayed list indexes.
 *
 * Each array index in a key moves past the ignored items at or below it in the same list. The mapping runs from
 * the outermost list inward, so an ignored item in a nested list shifts only that nested list. A key with no array
 * index keeps its value unchanged. When `ignoredItems` is empty, the function returns `feedback` itself.
 *
 * @param {{[path: string]: any}} feedback - Server errors or messages keyed by the submitted path.
 * @param {string[]} ignoredItems - Paths that `ignoredArrayItems` returned when the request was built.
 * @returns {{[path: string]: any}} The same values keyed by the displayed path.
 * @example
 * toDisplayedPaths({ "rows[1].q": ["bad"] }, ["rows[0]"]);
 * // { "rows[2].q": ["bad"] }
 */
export function toDisplayedPaths(feedback, ignoredItems) {
    if (!ignoredItems?.length || !feedback) {
        return feedback;
    }
    const byArray = ignoredIndexesByArray(ignoredItems);
    return Object.fromEntries(Object.entries(feedback).map(([path, value]) => [toDisplayedPath(path, byArray), value]));
}
