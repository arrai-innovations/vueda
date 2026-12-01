/**
 * @module utils/submittedPaths
 * @description Maps the field paths in a server response from the submitted list indexes to the displayed list
 *  indexes.
 */

const ARRAY_ITEM_PATH = /^(.*)\[(\d+)\]$/;
const ARRAY_INDEX = /\[(\d+)\]/g;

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
