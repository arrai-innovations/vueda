/**
 * @module utils/submittedPaths
 * @description Maps the field paths in a server response to the paths that the form's fields read: list indexes
 *  written as object keys become `[n]` indexes, and submitted list indexes become displayed list indexes.
 */
import get from "lodash-es/get.js";
import isPlainObject from "lodash-es/isPlainObject.js";
import { toRaw } from "vue";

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
 * @property {(path: string) => string|null} toSavedPath - Returns where a field is after the save succeeds. `path` is
 *  the field's path in the form when the request was built. Each array index moves to the index that the same row has
 *  in the form's current values. A row that the server already held is found by its `id`. A new row is found at its
 *  position in the submitted list. The result is null when the request left the row out, or when the row cannot be
 *  found, such as when the server returned the rows in another order. A path in a list that the request did not send
 *  stays unchanged.
 * @property {() => boolean} anyRemoved - Returns whether any row that the request submitted is no longer in its list.
 *  A resubmission of the same body would send those rows again.
 */

/**
 * Reports whether a request sends the value at a path, or a value inside it.
 *
 * @param {string} path - A dotted path under the form's values.
 * @param {string[]} [fields] - The field paths that the request sends. When omitted, it sends every value.
 * @returns {boolean}
 * @private
 */
function isSent(path, fields) {
    return (
        !fields ||
        fields.some(
            (field) =>
                field === path ||
                path.startsWith(`${field}.`) ||
                field.startsWith(`${path}.`) ||
                field.startsWith(`${path}[`),
        )
    );
}

/**
 * Records the rows of each array that a request submits.
 *
 * @param {object} root - The object that holds the arrays.
 * @param {string} rootPath - The displayed path of `root`. It is an empty string for the form's values.
 * @param {{[path: string]: boolean}} ignored - The form's `state.ignored`.
 * @param {string[]} [fields] - The field paths under `root` that the request sends. When omitted, it sends them all.
 * @returns {Map<string, object[]>} The submitted entries of each array, keyed by the array's path relative to `root`.
 *  Each entry holds the row, the row's displayed index when the request was built, and the row's own arrays.
 * @private
 */
function recordArrays(root, rootPath, ignored, fields) {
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
                if (ignored[fullPath(childPath)] !== true && isSent(childPath, fields)) {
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
 * Finds the row that the server reported at a submitted index.
 *
 * @param {object[]} entries - The submitted entries of the list.
 * @param {number} submittedIndex - The row's index in the submitted list.
 * @param {*} list - The list's current value.
 * @returns {{ entry: object, index: number }|undefined} The row's entry and its current index, which is -1 when the
 *  row is gone. It is undefined when the request held no such row.
 * @private
 */
function locateSubmitted(entries, submittedIndex, list) {
    const entry = entries[submittedIndex];
    return entry && { entry, index: currentIndex(entry, list) };
}

/**
 * Finds, after a successful save, the row that the form displayed at an index when the request was built.
 *
 * @param {object[]} entries - The submitted entries of the list.
 * @param {number} displayedIndex - The row's index in the form when the request was built.
 * @param {*} list - The list's current value.
 * @returns {{ entry: object|undefined, index: number }} The row's entry and its current index, which is -1 when the
 *  request left the row out or the row cannot be found.
 * @private
 */
function locateSaved(entries, displayedIndex, list) {
    const submittedIndex = entries.findIndex((entry) => entry.index === displayedIndex);
    const entry = entries[submittedIndex];
    if (!entry || !Array.isArray(list)) {
        return { entry, index: -1 };
    }
    if (entry.row === null || typeof entry.row !== "object") {
        return { entry, index: submittedIndex };
    }
    // A form that the save did not reset still holds the submitted row objects.
    const sameObject = currentIndex(entry, list);
    if (sameObject !== -1) {
        return { entry, index: sameObject };
    }
    if (entry.row.id != null) {
        return { entry, index: list.findIndex((item) => item?.id === entry.row.id) };
    }
    // The server gives a new row its `id`, so only the row's position identifies it. A row there that the server
    // already held shows that the server returned the rows in another order.
    const savedId = list[submittedIndex]?.id;
    const moved = savedId != null && entries.some(({ row }) => row?.id === savedId);
    return { entry, index: submittedIndex < list.length && !moved ? submittedIndex : -1 };
}

/**
 * Moves each array index in a path to the current index of the row that it names.
 *
 * @param {string} path - A field path, such as `rows[1].q`.
 * @param {Map<string, object[]>} arrays - The submitted entries of each array in the form's values.
 * @param {object} values - The form's current values.
 * @param {typeof locateSubmitted|typeof locateSaved} locate - Finds the row that an index in `path` names.
 * @returns {string|null} The path of the same row in the current values. It is null when the row is gone.
 * @private
 */
function toCurrentPath(path, arrays, values, locate) {
    let current = "";
    let consumed = 0;
    let container = toRaw(values);
    for (const match of path.matchAll(ARRAY_INDEX)) {
        const between = path.slice(consumed, match.index);
        const relativePath = between.startsWith(".") ? between.slice(1) : between;
        const entries = arrays.get(relativePath);
        const list = toRaw(relativePath ? get(container, relativePath) : container);
        const located = entries && locate(entries, Number(match[1]), list);
        if (!located) {
            // The request held no such list or row, so the rest of the path stays as given.
            return current + path.slice(consumed);
        }
        const { entry, index } = located;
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
 * when the response arrives. A form reset replaces every row object, so after a reset `toCurrentPaths` finds no row.
 * `toSavedPath` still finds the rows after the reset that follows a successful save.
 *
 * @param {object} values - The form's `state.values`. The record keeps this object and reads its rows each time a
 *  method runs.
 * @param {{[path: string]: boolean}} ignored - The form's `state.ignored`.
 * @param {string[]} [submitFields] - The field paths that the request body holds, such as `useObjectForm`'s
 *  `submitFields`. The record leaves out each list that the body does not send. When omitted, the record covers every
 *  list in `values`.
 * @returns {SubmittedRows} The record of the submitted rows.
 * @example
 * const rows = recordSubmittedRows(formContext.state.values, formContext.state.ignored);
 * await save(formContext.state.submittingValues);
 * // The user removes rows[0] during the save. The server rejects submitted row 1.
 * rows.toCurrentPaths({ "rows[1].q": ["bad"] });
 * // { "rows[0].q": ["bad"] }
 */
export function recordSubmittedRows(values, ignored, submitFields) {
    const arrays = recordArrays(values, "", ignored ?? {}, submitFields);
    return {
        toCurrentPaths(feedback) {
            if (!feedback) {
                return feedback;
            }
            const mapped = {};
            for (const [path, value] of Object.entries(feedback)) {
                const current = toCurrentPath(path, arrays, values, locateSubmitted);
                if (current !== null) {
                    mapped[current] = value;
                }
            }
            return mapped;
        },
        toSavedPath(path) {
            return toCurrentPath(path, arrays, values, locateSaved);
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
