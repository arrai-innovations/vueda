/**
 * @module stores/storeModelInfo
 * @description Pinia store and supporting types for fetching and caching Django model metadata from the server.
 */
import { trimReactiveObject } from "@arrai-innovations/reactive-helpers";
import { getAppModelDotName, memoizedSnakeCase } from "@vueda/utils/case.js";
import { httpOrHttpsHostname } from "@vueda/utils/connectionHostname.js";
import { EXPAND_PARAM, FIELDS_PARAM } from "@vueda/utils/constants.js";
import { AuthScopeInvalidatedError, FetchError } from "@vueda/utils/errors.js";
import { fetchHelper } from "@vueda/utils/fetchSupport.js";
import { getUrl } from "@vueda/utils/urls.js";
import { defineStore } from "pinia";

/**
 * An error for use in the model info store.
 * Extends the FetchError class to include additional context for model information errors.
 *
 * @extends {FetchError}
 */
export class ModelInfoError extends FetchError {
    /**
     * Creates an instance of ModelInfoError.
     * @param {string} messagePrefix - The prefix for the error message.
     * @param {Response} [response] - The response object associated with the error.
     * @param {object|string} [responseData] - The data returned in the response, could be an object or a string.
     */
    constructor(messagePrefix, response, responseData) {
        super(messagePrefix, response, responseData);
        this.name = "ModelInfoError";
    }
}

const modelInfoUrl = ({ app, model }) =>
    `${httpOrHttpsHostname}${getUrl("infoModelInfo")}${memoizedSnakeCase(app)}/${memoizedSnakeCase(model)}/`;

/**
 * @param {string} key
 * @returns {string}
 */
const camelCaseKey = (key) => key.replace(/_([a-z])/g, (g) => g[1].toUpperCase());

/**
 * A function to convert snake_case properties deeply on an object to be camelCase.
 *
 * @param {unknown} obj - The value to convert.
 * @param {string[]} [skipKeys=[]] - An array of keys to skip when converting.
 * @returns {unknown} The value with all snake_case object keys converted to camelCase, except for the specified keys.
 * @private
 */
const camelCaseObject = (obj, skipKeys = []) => {
    if (typeof obj !== "object" || obj === null) {
        return obj;
    }
    if (Array.isArray(obj)) {
        return obj.map((item) => camelCaseObject(item, skipKeys));
    }
    return Object.fromEntries(
        Object.entries(obj).map(([k, v]) => {
            // Skip conversion if the key is in skipKeys
            if (skipKeys.includes(k)) {
                return [k, v];
            }

            return [camelCaseKey(k), camelCaseObject(v, skipKeys)];
        }),
    );
};

/**
 * An information item on a field.
 *
 * @typedef {object} FieldInfo
 * @property {string} name - The name of the field.
 * @property {string} label - The label of the field.
 * @property {string} typeDb - The database type of the field.
 * @property {string} typeModel - The model type of the field.
 * @property {string} typeSerializer - The serializer type of the field.
 * @property {string[]} [typeSerializerAncestors] - The serializer field classes that the `typeSerializer` class
 *  inherits from, nearest first. Type mappings fall back to these names when `typeSerializer` has no entry. The list is
 *  empty, or missing, when the field needs no fallback.
 * @property {boolean} many - A boolean indicating whether the field is a `ListField` or relation with multiple entries.
 * @property {boolean} readOnly - A boolean indicating whether the field is read-only.
 * @property {string[]} [readOnlyActions] - The write actions that cannot set the field, such as
 *  `["update", "partial_update"]`. The server sends this key only when `readOnly` is false and at least one write
 *  action cannot set the field.
 * @property {boolean} required - A boolean indicating whether the field is required.
 * @property {string} [helpText] - The help text for the field.
 * @property {number} [maxValue] - The maximum value allowed for the field.
 * @property {number} [minValue] - The minimum value allowed for the field.
 * @property {number} [maxLength] - The maximum length allowed for the field (for strings).
 * @property {number} [minLength] - The minimum length allowed for the field (for strings).
 * @property {number} [maxDigits] - The maximum number of digits allowed for the field (for decimals).
 * @property {number} [decimalPlaces] - The number of decimal places allowed for the field (for decimals).
 * @property {boolean|LabelValuePair[]} [choices] - Indicates whether the field has choices. If it does, it's an array
 *  of label/value pairs.
 * @property {LabelValuePair[]} [displayChoices] - Read-only display labels for stored values. Does not affect editable
 *  choices.
 * @property {boolean} [pk] - Indicates whether the field is a primary key.
 * @property {boolean} [hidden] - Indicates whether the field is hidden in the UI.
 * @property {string[]} [lookupExprs] - Array of lookup expressions for filtering.
 * @property {string} [inputType] - The input type for the field (e.g., "text", "number").
 * @property {string[]} [inputFormats] - List of acceptable input formats for the field (e.g., date formats).
 * @property {string} [emptyLabel] - Label for an empty choice, if applicable.
 * @property {string|number} [emptyValue] - Value representing an empty selection, if applicable.
 * @property {string} [nullLabel] - Label for a null value, if applicable.
 * @property {string|number} [nullValue] - Value representing null, if applicable.
 * @property {string[]} [suffixes] - Suffixes for query parameters, if applicable.
 * @property {Array<{code: string, message: string}>} [validators] - Array of validators applied to the field.
 * @property {string} [appLabel] - The application label of the related model, for model-based choices and for a
 *  relation that the server marks read-only.
 * @property {string} [model] - The model name of the related model, present with `appLabel`.
 * @property {boolean} [searchable] - Present with model-based choices. Whether the field choices endpoint searches the
 *  field's options.
 * @property {boolean} [opensRelatedRow] - Present with `appLabel` on a relation. Whether the related model's
 *  `retrieve` route can open a row by the field's value, so a read-only label can link to that row.
 * @property {boolean} [labelsFromChoices] - Present with `appLabel` on a relation that the server marks read-only.
 *  Whether the field choices endpoint labels the field's values, which holds for a primary key or slug relation.
 * @property {string} [description] - A description of the field (useful for actions).
 */

/**
 * An action information item.
 *
 * @typedef {object} ActionInfo
 * @property {string} name - The name of the action.
 * @property {string} description - A detailed description of the action.
 * @property {boolean} detail - A boolean indicating whether the action applies to a detail view.
 * @property {boolean} bulk - A boolean indicating whether the action can be applied in bulk.
 * @property {string[]} methodNames - The HTTP methods (e.g., GET, POST) that the current user may call the action with.
 * @property {string} [urlPath] - The URL segment that the server routes an extra action at, such as `mark_paid` or
 *  `settle-up`. Built-in CRUD actions have none.
 * @property {Array<{name: string, type: string, required: boolean, description?: string}>} [parameters] - A list of
 *  parameter objects for the action, including type and optional descriptions.
 * @property {string} [appLabel] - The app label associated with the action, if relevant.
 * @property {string} [model] - The model name the action applies to, if relevant.
 * @property {boolean} [confirm] - A boolean indicating if user confirmation is required before performing the action.
 */

/**
 * An expand information item.
 *
 * @typedef {object} ExpandInfo
 * @property {string} name - The name of the expand field.
 * @property {boolean} readOnly - Whether every write ignores the expanded object.
 * @property {string[]} [readOnlyActions] - The write actions that ignore the expanded object, such as
 *  `["update", "partial_update"]`. The server sends this key only when `readOnly` is false and at least one write
 *  action ignores the expanded object.
 * @property {boolean} many - Whether the expand holds a list of objects.
 * @property {string[]} [fields] - An array of field names that can be expanded.
 * @property {{[fieldName: string]: FieldInfo}} [f] - A mapping of field names to their respective `FieldInfo` objects
 *  for the expanded model.
 * @property {string} [appLabel] - The app label of the expanded (related) model.
 * @property {string} [model] - The model name of the expanded (related) model.
 * @property {boolean} [requiresPermission] - Indicates whether expanding this field requires special permissions.
 * @property {string} [description] - A brief description of what the expanded field represents.
 * @property {string[]} [hidden] - Names of child fields to hide in this expansion.
 */

/**
 * An ordering information item.
 *
 * @typedef {object} OrderInfo
 * @property {string} name - The name of the ordering field.
 * @property {string} type - The type of the ordering field (e.g., "alpha", "numeric", "boolean", "date").
 * @property {boolean} [ascending] - Whether this field sorts ascending by default. Only present when this field's
 *  name also appears in `OrderingInfo.default`; absent for every other field.
 */

/**
 * The ordering metadata for a model: every field available for ordering, plus the field
 * names the server applies by default when no client sort is specified.
 *
 * @typedef {object} OrderingInfo
 * @property {string[]} default - Field names sorted on by default, in priority order. Each name must match
 *  an entry in `fields` carrying a boolean `ascending`, which determines the default's direction.
 * @property {OrderInfo[]} fields - The fields available for ordering the model.
 */

/**
 * @typedef {(
 *     "exact"|"iexact"|"contains"|"icontains"|"gt"|"gte"|"lt"|"lte"|"in"|"startswith"|
 *     "istartswith"|"endswith"|"iendswith"|"range"|"isnull"|"search"|"regex"|"iregex"
 * )} LookupExpr
 */

/**
 * @typedef {[label:string, value:string]} LabelValuePair
 */

/**
 * A filter information object.
 *
 * @typedef {object} FilterInfo
 *
 * Basic filter information.
 * @property {string} label - The label of the filter.
 * @property {string} fieldClass - The django-filters FilterField class for the filter.
 * @property {string} inputType - The django-filters determined HTML input type for the filter, derived from the widget
 *  associated with the field.
 * @property {string} [helpText] - The help text for the filter, may be absent.
 * @property {boolean} hidden - Indicates whether the filter is hidden.
 * @property {boolean} required - Indicates whether the filter is required.
 * @property {boolean|LabelValuePair[]} [choices] - Indicates whether the filter has choices. If it does, it's an array
 *  of label/value pairs.
 * @property {string} typeDb - The database type of the field.
 * @property {string} typeModel - The model type of the field.
 * @property {string} typeFilter - The filter type of the field.
 *
 * Validation and constraints.
 * @property {number} [maxValue] - The maximum value for the filter.
 * @property {number} [minValue] - The minimum value for the filter.
 * @property {number} [maxLength] - The maximum length for the filter.
 * @property {number} [minLength] - The minimum length for the filter.
 * @property {number} [maxDigits] - The maximum number of digits for the filter.
 * @property {number} [decimalPlaces] - The number of decimal places for the filter.
 * @property {string[]} [inputFormats] - The input formats for the filter, such as date formats, if applicable.
 * @property {object[]} [validators] - Array of validator objects applied to the filter.
 *
 * Error handling.
 * @property {{[code: string]: string}} errorMessages - A map of server-side error codes to their corresponding
 *  messages.
 *
 * Lookup expressions.
 * @property {LookupExpr[]} lookupExprs - The Django filter lookup expressions available for the filter.
 * @property {string[]} [suffixes] - The Django filter suffixes for the filter.
 *
 * Associations and relationships.
 * @property {string} [model] - The model associated with the filter.
 * @property {string} [appLabel] - The app label associated with the filter.
 * @property {string} [filterName] - The Django filter name for the filter.
 * @property {string} [filtersetName] - The Django filter set name for the filter.
 *
 * Labels and special values.
 * @property {string|number} [emptyValue] - Indicates whether the filter has an empty value.
 * @property {string} [emptyLabel] - The empty label for the filter.
 * @property {string} [nullLabel] - The null label for the filter.
 * @property {string} [nullValue] - The null value for the filter.
 *
 * Additional metadata.
 * @property {string} [description] - A brief description of the filter's functionality.
 * @property {string[]} [tags] - Optional tags for categorizing or grouping filters.
 * @property {boolean} [nullable] - Indicates whether the filter accepts `null` values.
 */

/**
 * The column totals a `list` request may ask for.
 *
 * Totals are opt-in: a `list` request that names none gets an empty `columnTotals` back and costs
 * the server no aggregation query, so a client asks for the totals its visible columns can render
 * and nothing more. They are requested under `COLUMN_TOTALS_PARAM` from `@vueda/utils/constants.js`,
 * which the server does not report; this section says which totals exist, not how to ask for them.
 *
 * @typedef {object} ColumnTotalsInfo
 * @property {string[]} fields - The total names a client may request, in declaration order. Each is also the key its
 *  value comes back under in the paginated response's `columnTotals`, and is named after the column it renders under
 *  rather than after the field path the server sums for it.
 */

/**
 * A permission information item.
 *
 * @typedef {object} PermissionInfo
 * @property {string} codename - The codename of the permission.
 * @property {string} name - The human-readable name of the permission.
 * @property {string} [appLabel] - The app label associated with the permission (e.g., "auth").
 * @property {string} [model] - The model associated with the permission, if applicable.
 * @property {string} [description] - A brief description of what the permission allows.
 * @property {boolean} [global] - Indicates whether the permission applies globally or is scoped to specific objects.
 */

/**
 * The information provided on a Django model, including fields, actions, expand, ordering, filtering, and permissions.
 *
 * @typedef {object} ModelInfo
 * @property {string} appLabel - The app label of the model (e.g., "auth").
 * @property {string} model - The Python model class name in lowercase (e.g., "user").
 * @property {string} verboseName - The human-readable, singular name of the model.
 * @property {string} verboseNamePlural - The human-readable, plural name of the model.
 * @property {boolean} workflowEnabled - Whether the model enables workflow on the server. The workflow store
 *  requests transitions, states, and history only for a model that reports `true`. The workflow endpoints
 *  still decide what the user may see and do.
 * @property {string} pk - The primary key field of the model. Each row carries its primary key under this name. The
 *  client sends that value in bulk `pks` bodies, update bodies, workflow requests, and live-update subscriptions.
 *  Detail URLs, including detail actions such as `history_list`, carry the object's lookup value instead.
 * @property {string|null} lookupField - The field whose value addresses an object in the model's detail URLs and
 *  client routes: the `lookup_field` of the model's registered viewset. Rows carry the value under this field name. It
 *  is `null` when the viewset addresses objects by primary key. The client then uses the `pk` field. Read the field
 *  name through `lookupFieldOf` in `utils/lookupValues.js`, which covers both cases.
 * @property {{[fieldName: string]: FieldInfo}} fields - A mapping of field names to their respective `FieldInfo`
 *  objects.
 * @property {ActionInfo[]} actions - The actions that can be performed on the model.
 * @property {ExpandInfo[]} expand - The expandable fields of the model.
 * @property {OrderingInfo} ordering - The fields available for ordering the model, plus the server's default sort.
 * @property {{[filterName: string]: FilterInfo}} filtering - The fields available for filtering the model.
 * @property {ColumnTotalsInfo} columnTotals - The column totals a `list` request may ask for, and the parameter that
 *  asks for them.
 * @property {PermissionInfo[]} permissions - The permissions available for the model.
 * @property {string[]} [methods] - The HTTP methods supported by the model (e.g., ["GET", "POST"]).
 * @property {string[]} [requiredFields] - A list of field names that are required for creating or updating the model.
 * @property {string} [description] - A brief description of the model's purpose.
 * @property {boolean} [readOnly] - Indicates if the model is read-only.
 * @property {boolean} [abstract] - Indicates if the model is abstract and not directly instantiable.
 */

/**
 * Fetches the model information for the given app and model.
 * If the information is already cached in `infos`, it returns it directly.
 * Otherwise, it fetches from the server and caches the result.
 *
 * @function FetchModelInfo
 * @param {{ app: string, model: string }} args - The arguments for fetching model info.
 * @returns {import('@vueda/utils/fetchSupport.js').MaybeCancellablePromise<ModelInfo>} A promise that resolves to the
 *  model information.
 * @throws {ModelInfoError} Throws an error if the fetch operation fails.
 */

/**
 * A store for model information.
 */
export const storeModelInfo = defineStore("modelInfo", {
    state: () => ({
        /**
         * Fetched model info, keyed by app and model dot name. Field names and filter names keep the
         * server's spelling; all other keys are camelCase.
         *
         * @type {{[appModelDotName: string]: ModelInfo}}
         */
        infos: {},
        /**
         * The in-flight `fetchModelInfo` requests, keyed by app and model dot name. A request removes
         * its entry when it settles.
         *
         * @type {{[appModelDotName: string]: import('@vueda/utils/fetchSupport.js').MaybeCancellablePromise<ModelInfo>}}
         */
        promises: {},
        /**
         * The error from each failed `fetchModelInfo` request, keyed by app and model dot name. Later
         * calls for that model reject with this error instead of asking the server again.
         *
         * @type {{[appModelDotName: string]: Error}}
         */
        errors: {},
        /**
         * Incremented by `clearAuthScoped`. Fetches capture it before issuing and discard their
         * response if it changed while the request was in flight.
         *
         * @type {number}
         */
        authScopeGeneration: 0,
    }),
    actions: {
        /**
         * Drops everything this store caches, because it is all permission-filtered for the
         * previously authenticated user.
         *
         * Keys are deleted in place so `toRef` handles consumers hold into `infos` keep reading the
         * live container. Never replace a container here (that is what `$reset` does, and it detaches
         * every held handle).
         *
         * @returns {void}
         */
        clearAuthScoped() {
            this.authScopeGeneration += 1;
            trimReactiveObject(this.infos, {});
            trimReactiveObject(this.errors, {});
            trimReactiveObject(this.promises, {});
        },
        /**
         * Fetches the model info for an app and model, and caches it in `infos`.
         *
         * A cached result resolves at once, and a cached error rejects at once. A request already in
         * flight for the same model is shared. The response keys are converted to camelCase, and `pk`
         * is set to the name of the primary key field.
         *
         * @param {object} args - The model to fetch info for.
         * @param {string} args.app - Django app label.
         * @param {string} args.model - Model name.
         * @returns {import('@vueda/utils/fetchSupport.js').MaybeCancellablePromise<ModelInfo>} A promise for
         *  the model info. It rejects with `ModelInfoError` when the request fails, and with
         *  `AuthScopeInvalidatedError` if the authenticated user changes while it is in flight. It rejects
         *  with a plain `Error` when `app` or `model` is missing or when the response has no primary
         *  key field.
         */
        fetchModelInfo(args) {
            if (!args.app || !args.model) {
                return Promise.reject(new Error("storeModelInfo.fetchModelInfo: app and model must be provided"));
            }
            const key = getAppModelDotName(args);
            const generation = this.authScopeGeneration;
            const isCurrentAuthScope = () => this.authScopeGeneration === generation;
            const existing = this.infos[key];
            const cachedError = this.errors[key];
            if (existing) {
                return Promise.resolve(existing);
            }
            if (cachedError) {
                // prevent us from self-DDoSing the server
                return Promise.reject(cachedError);
            }
            if (!this.promises[key]) {
                const params = {
                    [FIELDS_PARAM]: [
                        "app_label",
                        "model",
                        "verbose_name",
                        "verbose_name_plural",
                        "workflow_enabled",
                        "lookup_field",
                        "model_fields",
                        "model_actions",
                        "model_expands",
                        "model_ordering",
                        "model_filtering",
                        "model_column_totals",
                        "model_permissions",
                    ],
                    [EXPAND_PARAM]: [
                        "model_fields",
                        "model_actions",
                        "model_expands",
                        "model_ordering",
                        "model_filtering",
                        "model_column_totals",
                        "model_permissions",
                    ],
                };
                this.promises[key] = fetchHelper(
                    // @ts-ignore - URLSearchParams is fine with an object whose values are arrays of
                    //  strings: it stringifies each array into one comma-separated value rather than
                    //  repeating the key, which is the form the server splits and the same form
                    //  `makeSearchParamsString` sends list params in.
                    modelInfoUrl(args) + `?${new URLSearchParams(params).toString()}`,
                    {
                        method: "GET",
                    },
                    "Failed to fetch model info",
                    ModelInfoError,
                )
                    // server is serving all the expanded fields as model_ to avoid server side conflicts
                    // that is just noise client side, so we'll clean it up here
                    .then((data) => {
                        // Process the data
                        data = Object.fromEntries(
                            Object.entries(data).map(([k, v]) => {
                                let key = k;
                                if (key.startsWith("model_")) {
                                    key = k.slice(6);
                                }
                                // In client code, we consistently use `expand` (not `expands`), matching `omit` not
                                // `omits`
                                if (key === "expands") {
                                    key = "expand";
                                }
                                key = camelCaseKey(key);
                                // `fields` and `filtering` map field names (server lookup keys) to
                                // descriptors: keep the field names and camelCase each descriptor.
                                if (key === "fields" || key === "filtering") {
                                    return [
                                        key,
                                        Object.fromEntries(Object.entries(v).map(([k, v]) => [k, camelCaseObject(v)])),
                                    ];
                                }
                                if (key === "expand") {
                                    // camelCase each expand descriptor's own keys
                                    // (e.g. app_label -> appLabel) so they match
                                    // field details. `f` is a mapping of field
                                    // names to FieldInfo objects: preserve its
                                    // field-name keys (server lookup keys) while
                                    // camelCasing each FieldInfo value.
                                    return [
                                        key,
                                        v.map((expand) => {
                                            const { [FIELDS_PARAM]: f, ...rest } = expand;
                                            return {
                                                ...camelCaseObject(rest),
                                                [FIELDS_PARAM]: f
                                                    ? Object.fromEntries(
                                                          Object.entries(f).map(([k, v]) => [k, camelCaseObject(v)]),
                                                      )
                                                    : undefined,
                                            };
                                        }),
                                    ];
                                }
                                return [key, camelCaseObject(v)];
                            }),
                        );

                        const pkEntry = Object.entries(data.fields).find(([, v]) => v.pk);
                        if (pkEntry) {
                            data.pk = pkEntry[0];
                        }
                        if (!data.pk) {
                            throw new Error(`storeModelInfo.fetchModelInfo: no pk field found for ${key}`);
                        }

                        if (!isCurrentAuthScope()) {
                            // the authenticated user changed while this was in flight: this payload was
                            // filtered for the previous principal, so it must not be cached or returned.
                            throw new AuthScopeInvalidatedError("storeModelInfo.fetchModelInfo", key);
                        }
                        this.infos[key] = data;

                        return data;
                    })
                    .catch((e) => {
                        if (isCurrentAuthScope()) {
                            this.errors[key] = e;
                        }
                        throw e;
                    })
                    .finally(() => {
                        if (isCurrentAuthScope()) {
                            // a changed generation means `clearAuthScoped` already removed this entry,
                            // and anything now at this key belongs to a newer fetch.
                            delete this.promises[key];
                        }
                    });
            }

            return this.promises[key];
        },
    },
});
