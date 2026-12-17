/**
 * @module utils/urls
 * @description Provides URL templates and builder functions for all VUEDA API endpoints.
 */
import { unwrapNested } from "@arrai-innovations/reactive-helpers";
import { getServerRoutePart, memoizedSnakeCase } from "@vueda/utils/case.js";
import { httpOrHttpsHostname } from "@vueda/utils/connectionHostname.js";

const defaultUrls = {
    activateTOTPDevice: "/routes/vueda.user/totpdevice/activate/",
    changePassword: "/routes/vueda.user/change_password/",
    checkReauthentication: "/routes/vueda.user/totpdevice/check_reauthentication/",
    forgotPassword: "/routes/vueda.user/forgot-password/",
    getTOTPCode: "/routes/vueda.user/totp_code/",
    historyWorkflowStateHistory: "/routes/vueda.history/workflow-state-history/:app/:model/:pk/",
    infoModelInfo: "/routes/vueda.info/model_info/",
    infoModelInfoChoices: "/routes/vueda.info/model_info_choices/",
    infoModelInfoFilterChoices: "/routes/vueda.info/model_info_filter_choices/",
    infoRouteNames: "/routes/vueda.info/route_names/",
    infoServer: "/routes/vueda.info/server_info/",
    // storeUser fills {pk} and {token} from the reset link; the server reads them from the query string.
    isResetLinkValid: "/routes/vueda.user/reset-password/?pk={pk}&token={token}",
    modelAction: "/routes/:app/:model/:action_name/",
    modelDetail: "/routes/:app/:model/:pk/",
    modelDetailAction: "/routes/:app/:model/:pk/:action_name/",
    modelList: "/routes/:app/:model/",
    reauthenticate: "/routes/vueda.user/reauthenticate/",
    recoveryCodes: "/routes/vueda.user/2fa/recovery-codes/",
    resetPassword: "/routes/vueda.user/reset-password/",
    setupTOTPDevice: "/routes/vueda.user/totpdevice/setup/",
    twoFactorAuthenticate: "/routes/vueda.user/2fa/authenticate/",
    twoFactorReauthenticate: "/routes/vueda.user/2fa/reauthenticate/",
    userCurrentUser: "/routes/vueda.user/who-is/",
    userLogin: "/routes/vueda.user/login/",
    userLogout: "/routes/vueda.user/logout/",
    workflowExecuteTransition: "/routes/vueda.workflow/workflows/:app/:model/execute-transition/",
    workflowList: "/routes/vueda.workflow/workflows/",
    workflowRetrieveTransition: "/routes/vueda.workflow/workflows/",
    workflowUserPermittedTransitions: "/routes/vueda.workflow/workflows/:app/:model/permitted_transitions/",
};

const customUrls = {};

/**
 * Sets a custom URL for a key.
 *
 * @param {string} key - the key code uses to look up the URL
 * @param {string} url - the routing part of the url, between the hostname and the desired viewset/view
 * @returns {void}
 * @example
 * ```js
 * setCustomUrl('modelList', '/api/v2/:app/:model/');
 * ```
 */
export const setCustomUrl = (key, url) => {
    customUrls[key] = url;
};

/**
 * Gets the URL for a key.
 *
 * @param {string} key - the key code uses to look up the URL
 * @returns {string} - the URL for the key
 */
export const getUrl = (key) => {
    return customUrls[key] || defaultUrls[key];
};

/**
 * Resets all custom URLs.
 *
 * @returns {void}
 */
export const resetCustomUrls = () => {
    for (const key in customUrls) {
        delete customUrls[key];
    }
};

/**
 * Get a VUEDA list or list action URL.
 *
 * A list action URL comes from the `modelAction` template. The action's URL segment replaces the template's
 * `:action_name` placeholder.
 *
 * @param {string} app - The app name.
 * @param {string} model - The model name.
 * @param {string} [action] - The action's URL segment, if any. The URL uses it as given. For an extra action, pass
 *  the `urlPath` that model info reports for it.
 * @param {string} [query] - The query string, if any. If provided, it should start with a "?".
 * @returns {string} - The URL.
 */
export const getListUrl = ({ app, model, action, query = "" }) => {
    const urlTemplate = getUrl(action ? "modelAction" : "modelList");
    let url = urlTemplate.replace(":app", app.toLowerCase()).replace(":model", getServerRoutePart(model));
    if (action) {
        url = url.replace(":action_name", unwrapNested(action));
    }
    return `${httpOrHttpsHostname}${url}${query}`;
};

/**
 * Get the URL of a model field's field choices endpoint, which lists the field's options as `{label, value}` pairs.
 *
 * The URL ends with the slash that the server's route has, so a request does not get a redirect from Django's
 * `APPEND_SLASH`. It carries no query string.
 *
 * @param {object} args
 * @param {string} args.app - The app label of the model that has the field.
 * @param {string} args.model - The name of the model that has the field.
 * @param {string} args.field - The field's name. The URL holds it in snake_case.
 * @returns {string} - The URL.
 */
export const getModelChoicesUrl = ({ app, model, field }) =>
    `${httpOrHttpsHostname}${getUrl("infoModelInfoChoices")}${memoizedSnakeCase(app)}/${memoizedSnakeCase(model)}/${memoizedSnakeCase(field)}/`;

/**
 * Encode a lookup value as one segment of a URL path.
 *
 * A lookup value is the value of the model's lookup field (`lookupField` in model info). It can hold characters that
 * a URL path reserves, such as a space or `?`, so the path carries it percent-encoded.
 *
 * @param {string|number|import('vue').Ref<string|number>} value - The lookup value.
 * @returns {string} The encoded path segment.
 */
export const encodeLookupValue = (value) => encodeURIComponent(unwrapNested(value));

/**
 * Get a VUEDA detail or detail action URL.
 *
 * A detail action URL comes from the `modelDetailAction` template. The action's URL segment replaces the template's
 * `:action_name` placeholder.
 *
 * @param {string} app - The app name.
 * @param {string} model - The model name.
 * @param {string} pk - The lookup value: the value of the model's lookup field (`lookupField` in model info). The URL
 *  carries it as {@link encodeLookupValue} encodes it.
 * @param {string} [action] - The action's URL segment, if any. The URL uses it as given. For an extra action, pass
 *  the `urlPath` that model info reports for it.
 * @param {string} [query] - The query string, if any. If provided, it should start with a "?".
 * @returns {string} - The URL.
 */
export const getDetailUrl = ({ app, model, pk, action, query = "" }) => {
    const urlTemplate = getUrl(action ? "modelDetailAction" : "modelDetail");
    const appStr = app.toLowerCase();
    const modelStr = getServerRoutePart(model);
    const pkStr = encodeLookupValue(pk);
    const actionStr = unwrapNested(action);
    let url = urlTemplate.replace(":app", appStr).replace(":model", modelStr).replace(":pk", pkStr);
    if (actionStr) {
        url = url.replace(":action_name", actionStr);
    }
    return `${httpOrHttpsHostname}${url}${unwrapNested(query)}`;
};
