/**
 * @module utils/submittedPaths
 * @description Maps the field paths in a server response from the submitted list indexes to the displayed list
 *  indexes.
 */
import get from "lodash-es/get.js";
import isPlainObject from "lodash-es/isPlainObject.js";
import { toRaw } from "vue";

const ARRAY_ITEM_PATH = /^(.*)\[(\d+)\]$/;
const ARRAY_INDEX = /\[(\d+)\]/g;

/**
 * The rows that one request submitted, with methods that map the server's feedback for that request to the rows
 * that the form shows when the response arrives.
 *
 * @typedef {object} SubmittedRows
 * @property {(feedback: {[path: string]: any}) => {[path: string]: any}} toCurrentPaths - Returns the server's errors
 *  or messages keyed by each row's current path in the form's values. Each array index in a key names the row that
 *  the request submitted at that index. The key moves to that row's current index in the same list, from the
 *  outermost list inward. The result leaves out each entry whose row, or a row that contains it, is no longer in its
 *  list. A key with no array index keeps its value unchanged. In a list of values that are not objects, such as
 *  numbers or strings, an index moves past the ignored items only.
 * @property {() => boolean} anyRemoved - Returns whether any row that the request submitted is no longer in its list.
 *  A resubmission of the same body would send those rows again.
 */

/**
 * Records the rows of each array that a request submits.
 *
 * @param {object} root - The object that holds the arrays.
 * @param {string} rootPath - The displayed path of `root`. It is an empty string for the form's values.
 * @param {{[path: string]: boolean}} ignored - The form's `state.ignored`.
 * @returns {Map<string, object[]>} The submitted entries of each array, keyed by the array's path relative to `root`.
 *  Each entry holds the row, the row's displayed index when the request was built, and the row's own arrays.
 * @private
 */
function recordArrays(root, rootPath, ignored) {
    const arrays = new Map();
    const fullPath = (relativePath) => [rootPath, relativePath].filter(Boolean).join(".");
    const visit = (value, relativePath) => {
        if (Array.isArray(value)) {
            const entries = [];
            value.forEach((item, index) => {
                const itemPath = `${fullPath(relativePath)}[${index}]`;
                if (ignored[itemPath] === true) {
                    return;
                }
                const row = toRaw(item);
                const isRow = row !== null && typeof row === "object";
                entries.push({ row, index, arrays: isRow ? recordArrays(row, itemPath, ignored) : new Map() });
            });
            arrays.set(relativePath, entries);
        } else if (isPlainObject(value)) {
            for (const [key, child] of Object.entries(value)) {
                const childPath = relativePath ? `${relativePath}.${key}` : key;
                if (ignored[fullPath(childPath)] !== true) {
                    visit(toRaw(child), childPath);
                }
            }
        }
    };
    visit(toRaw(root), "");
    return arrays;
}

/**
 * Finds a submitted entry's current index in a list.
 *
 * @param {object} entry - An entry that `recordArrays` returned.
 * @param {*} list - The list's current value.
 * @returns {number} The entry's current index. It is -1 when the row is no longer in the list.
 * @private
 */
function currentIndex(entry, list) {
    if (entry.row === null || typeof entry.row !== "object") {
        return entry.index;
    }
    return Array.isArray(list) ? list.findIndex((item) => toRaw(item) === entry.row) : -1;
}

/**
 * Maps one submitted path to the current path.
 *
 * @param {string} path - A path that the server reported, such as `rows[1].q`.
 * @param {Map<string, object[]>} arrays - The submitted entries of each array in the form's values.
 * @param {object} values - The form's current values.
 * @returns {string|null} The path of the same row in the current values. It is null when the row is gone.
 * @private
 */
function toCurrentPath(path, arrays, values) {
    let current = "";
    let consumed = 0;
    let container = toRaw(values);
    for (const match of path.matchAll(ARRAY_INDEX)) {
        const between = path.slice(consumed, match.index);
        const relativePath = between.startsWith(".") ? between.slice(1) : between;
        const entry = arrays.get(relativePath)?.[Number(match[1])];
        if (!entry) {
            // The request held no such row, so the rest of the path stays as the server sent it.
            return current + path.slice(consumed);
        }
        const list = toRaw(relativePath ? get(container, relativePath) : container);
        const index = currentIndex(entry, list);
        if (index === -1) {
            return null;
        }
        current += `${between}[${index}]`;
        consumed = match.index + match[0].length;
        container = Array.isArray(list) ? toRaw(list[index]) : undefined;
        arrays = entry.arrays;
    }
    return current + path.slice(consumed);
}

/**
 * Reports whether a submitted row, or a row inside it, is no longer in its list.
 *
 * @param {Map<string, object[]>} arrays - The submitted entries of each array in `container`.
 * @param {*} container - The current value that holds those arrays.
 * @returns {boolean}
 * @private
 */
function anyRowRemoved(arrays, container) {
    for (const [relativePath, entries] of arrays) {
        const list = toRaw(relativePath ? get(container, relativePath) : container);
        for (const entry of entries) {
            if (entry.row === null || typeof entry.row !== "object") {
                continue;
            }
            const index = currentIndex(entry, list);
            if (index === -1 || anyRowRemoved(entry.arrays, toRaw(list[index]))) {
                return true;
            }
        }
    }
    return false;
}

/**
 * Records which row of the form's values stands behind each index of each list that a request submits.
 *
 * Call this when you build the request from `submittingValues`. The server names a row by its index in the list that
 * it received. That list leaves out the ignored array items, and the user can add, remove, mark, or clear rows before
 * the response arrives. The record identifies each row by its object, so the row's feedback reaches it at its index
 * when the response arrives. A form reset replaces every row object, so after a reset the record finds no row.
 *
 * @param {object} values - The form's `state.values`. The record keeps this object and reads its rows each time a
 *  method runs.
 * @param {{[path: string]: boolean}} ignored - The form's `state.ignored`.
 * @returns {SubmittedRows} The record of the submitted rows.
 * @example
 * const rows = recordSubmittedRows(formContext.state.values, formContext.state.ignored);
 * await save(formContext.state.submittingValues);
 * // The user removes rows[0] during the save. The server rejects submitted row 1.
 * rows.toCurrentPaths({ "rows[1].q": ["bad"] });
 * // { "rows[0].q": ["bad"] }
 */
export function recordSubmittedRows(values, ignored) {
    const arrays = recordArrays(values, "", ignored ?? {});
    return {
        toCurrentPaths(feedback) {
            if (!feedback) {
                return feedback;
            }
            const mapped = {};
            for (const [path, value] of Object.entries(feedback)) {
                const current = toCurrentPath(path, arrays, values);
                if (current !== null) {
                    mapped[current] = value;
                }
            }
            return mapped;
        },
        anyRemoved() {
            return anyRowRemoved(arrays, toRaw(values));
        },
    };
}

/**
 * Lists the array items that a form leaves out of its submitted values.
 *
 * `useForm`'s `submittingValues` removes each ignored array item and closes the gap, so the items after it move to
 * lower indexes. Call this when you build the request. The result describes that request even if the user marks or
 * unmarks rows before the response arrives.
 *
 * @deprecated Use {@link recordSubmittedRows}. This function does not account for rows that the user adds or removes
 *  while the request runs.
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
 * @deprecated Use {@link recordSubmittedRows}. This function does not account for rows that the user adds or removes
 *  while the request runs.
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
