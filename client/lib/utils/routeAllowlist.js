/**
 * @module utils/routeAllowlist
 * @description Decides whether the action allowlist of route admission lets a model route open. The route
 * guard, the navigation menu, and model view links share this check, so the menu and links offer only the routes that
 * the guard opens.
 */
import { getActionName } from "@vueda/utils/actionMap.js";

/**
 * Reports whether the action allowlist lets a route for an action open.
 *
 * The allowlist holds the model actions that `routeActions` names, plus every transition code. When `routeActions`
 * is not an array, the allowlist holds every model action. `routeActions` never removes a transition code. The check
 * maps a view name such as `read` to its action name, `retrieve`, with `getActionName` before it compares names.
 *
 * Pass the `routeActions` of the model-wide config, because the route guard reads only that config.
 *
 * @param {string} action - The view name or action name, such as `read`, `retrieve`, or a transition code.
 * @param {object} allowlist - The inputs of the allowlist.
 * @param {Iterable<string>} allowlist.modelActions - The names of the user's model actions.
 * @param {string[]} [allowlist.routeActions] - The model-wide `routeActions`. Any value other than an array keeps
 *  every model action.
 * @param {Iterable<string>} [allowlist.transitionCodes] - The codes of the user's permitted transitions.
 * @returns {boolean} `true` when the allowlist includes the action.
 */
export const isRouteActionAllowed = (action, { modelActions, routeActions, transitionCodes = [] }) => {
    const actionName = getActionName(action);
    const isModelAction = new Set(modelActions).has(actionName);
    if (isModelAction && (!Array.isArray(routeActions) || routeActions.includes(actionName))) {
        return true;
    }
    return new Set(transitionCodes).has(actionName);
};
