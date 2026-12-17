/**
 * @module utils/listCrud
 * @description VUEDA-specific list CRUD adaptors for single-page, all-page, bulk-delete, and execute-action operations.
 */
import { CancellablePromise, cancellableFetch, deepUnref, setListCrud } from "@arrai-innovations/reactive-helpers";
import { COLUMN_TOTALS_PARAM, LOOKUP_PARAM, PAGE_PARAM, SEARCH_PARAM } from "@vueda/utils/constants.js";
import { FetchError, ListFilterError } from "@vueda/utils/errors.js";
import { actionRequestHeaders, getJsonOrText, readActionResponse } from "@vueda/utils/fetchSupport.js";
import { getDetailUrl, getListUrl } from "@vueda/utils/urls.js";
import isObject from "lodash-es/isObject.js";
import omit from "lodash-es/omit.js";
import pLimit from "p-limit";

/**
 * Request parameters that are never a filter, so a `400` naming one is not a filter error.
 *
 * A `400` keyed by a filter name belongs to the filter form, which renders the message against the
 * widget that produced it -- that is what `ListFilterError` is for, and why `useViewList` leaves it
 * out of the view's own error state. A parameter with no widget behind it has nowhere to render, so
 * classifying one as a filter error hides it completely: the list comes back empty and nothing says
 * why. The totals parameter is the case that matters, since a viewset can reject a total name the
 * client asked for -- an overridden `totalables`, or a viewset narrowing its totals per request.
 *
 * @type {string[]}
 */
const NON_FILTER_PARAMS = [PAGE_PARAM, SEARCH_PARAM, COLUMN_TOTALS_PARAM];

/**
 * Returns whether a list request sends each element of the array param `key` under its own repeated key.
 *
 * The `lookup` filter's lookup values always repeat, because a lookup value can contain a comma. Any other key repeats
 * when `repeatedParams` names it.
 *
 * @param {string} key - The param name.
 * @param {string[]} repeatedParams - Further keys whose array elements repeat.
 * @returns {boolean} Whether the param's array elements repeat.
 */
const isRepeatedParam = (key, repeatedParams) => key === LOOKUP_PARAM || repeatedParams.includes(key);

/**
 * Make a search params string from the given search params object.
 *
 * An array value is sent as one comma-separated value, the form DRF's ordering, the expand and omit
 * parameters, and django-filter's CSV-based `in` filters read. A key listed in `repeatedParams` sends
 * each array element under its own repeated key instead, the form Django's `SelectMultiple` widget
 * reads, which keeps an element that contains a comma intact. The `lookup` filter's lookup values are
 * always sent as repeated keys.
 *
 * @param {object} searchParams - The search params object.
 * @param {string[]} [repeatedParams] - Keys whose array elements are each sent as a repeated key.
 * @returns {string} - The search params string.
 */
export const makeSearchParamsString = (searchParams, repeatedParams = []) => {
    const params = deepUnref(searchParams);
    if (!params) {
        return "";
    }
    const usp = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
        if (Array.isArray(value)) {
            const definedValues = value.filter((v) => v !== undefined);
            if (isRepeatedParam(key, repeatedParams)) {
                definedValues.forEach((v) => usp.append(key, v));
            } else if (definedValues.length) {
                usp.set(key, definedValues.join(","));
            }
        } else if (value !== undefined) {
            usp.set(key, value);
        }
    });
    return `?${usp.toString()}`;
};

/**
 * Encode a list's filter params for an object stream subscription, the way the list request encodes them.
 *
 * The server hands the values to the list's FilterSet, so each value takes the form that the list
 * request's query string gives it. An array is one comma-separated string. The `lookup` filter's lookup values, and a
 * key listed in `repeatedParams`, stay an array of strings. Page, search, and column totals are not filters and are
 * left out.
 *
 * @param {object} params - The list params, without ordering, fields, expand, or page size.
 * @param {string[]} [repeatedParams] - Keys whose array elements the list request sends as repeated keys.
 * @returns {{ [key: string]: string|string[] }} The filters for the subscribe message.
 */
export const subscriptionFilters = (params, repeatedParams = []) => {
    const query = new URLSearchParams(
        makeSearchParamsString(omit(deepUnref(params) || {}, NON_FILTER_PARAMS), repeatedParams),
    );
    /** @type {{ [key: string]: string|string[] }} */
    const filters = {};
    for (const key of new Set(query.keys())) {
        filters[key] = isRepeatedParam(key, repeatedParams) ? query.getAll(key) : query.get(key);
    }
    return filters;
};

/**
 * The VUEDA specific implementation for reactive-helper's list crud function, for a specific page.
 * Supports fetching from a standard list or a custom detail action.
 *
 * @param {object} args - The arguments object.
 * @param {{
 *     app: string,
 *     model: string,
 *     pk?: string,
 *     action?: string,
 *     resultsKey?: string,
 * }} args.target - The arguments for the CRUD operation. If `pk` and `action` are provided, the detail action url will
 *     be used. Otherwise, the non-detail list url will be used. `resultsKey` is the response key holding the array of
 *     objects (defaults to `"results"`); it is supplied via the registered crud `args` (see `setupDefaultListCrud`).
 * @param {object} args.params - The arguments for the list operation.
 * @param {string[]} [args.repeatedParams] - Params whose array elements are each sent as a repeated key; see
 *  {@link makeSearchParamsString}.
 * @param {Function} args.pushObjects - Callback to append fetched objects to the current list.
 * @param {Function} args.clearObjects - Callback to clear existing objects when loading a new set.
 * @param {import('vue').Ref<boolean>} args.isCancelled - Reactive flag indicating the request was cancelled.
 * @param {Function} args.setPaginateInfo - Callback to update pagination metadata.
 * @param {Function} args.setColumnTotals - Callback to update column totals metadata.
 * @returns {import('@arrai-innovations/reactive-helpers').CancellablePromise<void>} A cancellable promise.
 */
export function singlePagePaginatedListCrudAdaptor({
    target,
    params,
    repeatedParams,
    pushObjects,
    clearObjects,
    isCancelled,
    setPaginateInfo,
    setColumnTotals,
}) {
    // ### This function cannot be async, or we'll lose the ability to cancel the request. ###
    const { app, model, pk, action, resultsKey = "results" } = target;
    const query = makeSearchParamsString(params, repeatedParams);
    const url = pk ? getDetailUrl({ app, model, pk, action, query }) : getListUrl({ app, model, action, query });
    if (!params?.[PAGE_PARAM] || params?.[PAGE_PARAM] === 1) {
        clearObjects();
    }
    return cancellableFetch(url, { method: "GET", credentials: "include" }, async (response) => {
        const responseData = await getJsonOrText(response);

        if (response.status !== 200) {
            if (isObject(responseData)) {
                const filterParams = Object.keys(omit(params || {}, NON_FILTER_PARAMS));
                if (filterParams.some((key) => key in responseData)) {
                    throw new ListFilterError(response, responseData);
                }
            }
            throw new FetchError("Failed to fetch page list", response, responseData);
        }

        if (isCancelled.value) {
            return;
        }

        setPaginateInfo({
            totalRecords: responseData.totalRecords,
            totalPages: responseData.totalPages,
            perPage: responseData.perPage,
            page: params?.[PAGE_PARAM] || 1,
        });
        setColumnTotals(responseData.columnTotals);
        pushObjects(responseData[resultsKey]);
    });
}

/**
 * The VUEDA specific implementation for reactive-helper's list crud function, for all pages.
 *
 * @param {object} args - The arguments object.
 * @param {{
 *     app?: string,
 *     model?: string,
 *     pk?: string,
 *     action?: string,
 *     url?: string,
 *     resultsKey?: string,
 * }} args.target - VUEDA specific arguments for the CRUD operation. `app`, `model`, `pk`, and `action` name a model
 *     route. `url` names any other paginated endpoint, such as a field choices endpoint, without a query string; the
 *     adaptor then ignores the other four. `resultsKey` is the response key holding the array of objects (defaults to
 *     `"results"`); it is supplied via the registered crud `args` (see `setupDefaultListCrud`).
 * @param {{ [p]: number }} args.params - The querystring parameters for the list operation.
 * @param {string[]} [args.repeatedParams] - Params whose array elements are each sent as a repeated key; see
 *  {@link makeSearchParamsString}.
 * @param {Function} args.pushObjects - Callback to append fetched objects to the current list.
 * @param {Function} args.clearObjects - Callback to clear existing objects when loading a new set.
 * @param {import('vue').Ref<boolean>} args.isCancelled - Reactive flag indicating the request was cancelled.
 * @param {Function} args.setPaginateInfo - Callback to update pagination metadata.
 * @param {Function} args.setColumnTotals - Callback to update column totals metadata.
 * @returns {import('@arrai-innovations/reactive-helpers').CancellablePromise<void>} - A cancellable promise.
 */
export function allPagePaginatedListCrudAdaptor({
    target,
    params,
    repeatedParams,
    pushObjects,
    clearObjects,
    isCancelled,
    setPaginateInfo,
    setColumnTotals,
}) {
    const { app, model, pk, action, url, resultsKey = "results" } = target;
    let baseUrl = url;
    if (!baseUrl) {
        baseUrl = pk ? getDetailUrl({ app, model, pk, action }) : getListUrl({ app, model, action });
    }
    clearObjects();
    const controller = new AbortController();
    const limit = pLimit(4);
    const running = [];
    const fetchPages = async () => {
        const ourParams = { [PAGE_PARAM]: 1, ...omit(params || {}, PAGE_PARAM) };
        const firstUrl = `${baseUrl}${makeSearchParamsString(ourParams, repeatedParams)}`;

        const firstResp = await fetch(firstUrl, {
            method: "GET",
            credentials: "include",
            signal: controller.signal,
        });

        const firstData = await getJsonOrText(firstResp);
        if (firstResp.status !== 200) {
            if (isObject(firstData)) {
                const filterParams = Object.keys(omit(params || {}, NON_FILTER_PARAMS));
                if (filterParams.some((key) => key in firstData)) {
                    throw new ListFilterError(firstResp, firstData);
                }
            }
            throw new FetchError("Failed to fetch all page list", firstResp, firstData);
        }

        if (isCancelled.value) {
            return;
        }
        pushObjects(firstData[resultsKey]);

        const totalPages = firstData.totalPages ?? 1;
        setPaginateInfo({
            totalRecords: firstData.totalRecords,
            totalPages,
            perPage: firstData.perPage,
            page: 1,
        });
        setColumnTotals(firstData.columnTotals);
        if (totalPages > 1) {
            // Totals are asked for once, on the first page. The server aggregates over the whole
            // filtered set rather than the rows of one page, so every page would come back carrying
            // the same numbers -- at the cost of a `SUM` per requested total, per page. Only
            // `firstData.columnTotals` is read above, so the later pages ask for none.
            const laterPageParams = omit(ourParams, COLUMN_TOTALS_PARAM);
            for (let page = 2; page <= totalPages; page++) {
                laterPageParams[PAGE_PARAM] = page;
                const nextUrl = `${baseUrl}${makeSearchParamsString(laterPageParams, repeatedParams)}`;

                running.push(
                    limit(async () => {
                        const resp = await fetch(nextUrl, {
                            method: "GET",
                            credentials: "include",
                            signal: controller.signal,
                        });
                        const data = await getJsonOrText(resp);
                        if (resp.status !== 200 || !isObject(data)) {
                            throw new FetchError("Failed to fetch additional page", resp, data);
                        }
                        if (!isCancelled.value) {
                            pushObjects(data[resultsKey]);
                            setPaginateInfo({
                                totalRecords: data.totalRecords,
                                totalPages: data.totalPages,
                                perPage: data.perPage,
                                page,
                            });
                        }
                    }),
                );
            }
            await Promise.all(running);
        }
    };

    return CancellablePromise(fetchPages(), async () => {
        controller.abort();
        await Promise.allSettled(running).catch(() => {});
    });
}

/**
 * The VUEDA specific implementation for reactive-helper's list bulk delete crud function.
 *
 * @param {object} args - The arguments object.
 * @param {{
 *    app: string,
 *    model: string,
 *    action?: string,
 * }} args.target - The arguments for the CRUD operation.
 * @param {string[]} args.pks - The PKs of the objects to delete.
 * @param {object} [args.formData] - Extra fields submitted alongside the delete, merged into the request body.
 * @param {boolean} [args.dryRun] - When true, sends the request in dry-run mode. The server answers a valid dry run
 *  `200`, so that status is a success here only while `dryRun` is set; a `200` on a real delete stays a fault.
 * @param {string} [args.acknowledgeWarnings] - Warnings digest from a prior 409, sent as the
 *  `Acknowledge-Warnings` header so the server lets the gated delete proceed.
 * @returns {import('@arrai-innovations/reactive-helpers').CancellablePromise<void>} - A cancellable promise.
 */
export function defaultObjectsDelete({ target, pks, formData, dryRun, acknowledgeWarnings }) {
    // ### This function cannot be async, or we'll lose the ability to cancel the request. ###
    const { app, model, action } = target;
    const url = getListUrl({ app, model, action });
    return cancellableFetch(
        url,
        {
            method: "DELETE",
            credentials: "include",
            headers: actionRequestHeaders({ dryRun, acknowledgeWarnings }),
            // VUEDA's bulk functionality customization of destroy always take pks, regardless of the name of the pk key
            // reactive-helpers provides the pkKey in our args, but we ignore it.
            body: JSON.stringify({ pks, ...(formData || {}) }),
        },
        async (response) =>
            readActionResponse(response, {
                messagePrefix: "Failed to delete object",
                successStatuses: dryRun ? new Set([200, 204]) : new Set([204]),
                bulk: true,
            }),
    );
}

/**
 * The VUEDA specific implementation for reactive-helper's list executeAction crud function. Sends a named action to
 * the model's list action url with the targeted pks in the body.
 *
 * @param {object} args - The arguments object.
 * @param {{
 *    app: string,
 *    model: string,
 * }} args.target - The arguments for the CRUD operation.
 * @param {string[]} args.pks - The PKs of the objects to act on.
 * @param {string} args.action - The action name, as model info reports it.
 * @param {string} [args.urlPath] - The url's action segment. `useModelAction` passes the `urlPath` that model info
 *  reports for the action. Defaults to `action`.
 * @param {string} [args.requestMethod] - The HTTP method for the request. Defaults to `"PUT"`.
 * @param {object} [args.formData] - Form values submitted with the action, merged into the request body.
 * @param {boolean} [args.dryRun] - When true, sends the request in dry-run mode.
 * @param {string} [args.acknowledgeWarnings] - Warnings digest from a prior 409, sent as the
 *  `Acknowledge-Warnings` header so the server lets the gated action proceed.
 * @returns {import('@arrai-innovations/reactive-helpers').CancellablePromise<object|string|undefined>} - A cancellable
 *  promise.
 */
export function defaultListExecuteAction({
    target,
    pks,
    action,
    urlPath = action,
    requestMethod = "PUT",
    formData,
    dryRun,
    acknowledgeWarnings,
}) {
    // ### This function cannot be async, or we'll lose the ability to cancel the request. ###
    const { app, model } = target;
    const url = getListUrl({ app, model, action: urlPath });
    return cancellableFetch(
        url,
        {
            method: requestMethod,
            credentials: "include",
            headers: actionRequestHeaders({ dryRun, acknowledgeWarnings }),
            body: JSON.stringify({ pks, ...(formData || {}) }),
        },
        async (response) => readActionResponse(response, { messagePrefix: "Failed to execute action", bulk: true }),
    );
}

/**
 * Installs the default list CRUD adaptors (single-page paginated list, bulk delete, and executeAction).
 */
export function setupDefaultListCrud() {
    setListCrud({
        list: singlePagePaginatedListCrudAdaptor,
        bulkDelete: defaultObjectsDelete,
        executeAction: defaultListExecuteAction,
        args: {
            resultsKey: "results", // all of our current APIs use this key
        },
    });
}
