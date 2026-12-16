/**
 * @module use/useNavigation
 * @description Builds and reactively maintains a navigation tree from a user configuration by fetching model info and
 *  config for each app and model.
 */
import { useLoadingError } from "@arrai-innovations/reactive-helpers";
import { storeModelConfig } from "@vueda/stores/storeModelConfig.js";
import { ModelInfoError, storeModelInfo } from "@vueda/stores/storeModelInfo.js";
import { storeUser } from "@vueda/stores/storeUser.js";
import { WorkflowPermissionDeniedError, storeWorkflow } from "@vueda/stores/storeWorkflow.js";
import { AuthScopeInvalidatedError } from "@vueda/utils/errors.js";
import { isRouteActionAllowed } from "@vueda/utils/routeAllowlist.js";
import { computed, reactive, watch } from "vue";

/**
 * A navigation item.
 *
 * @typedef {object} NavigationItem
 * @property {string} name - The name of the navigation item.
 * @property {string|null} link - The link for the navigation item.
 * @property {NavigationItem[]} children - The children of the navigation item.
 */

/**
 * The raw instance of the navigation data.
 *
 * @typedef {object} NavigationRawInstance
 * @property {Readonly<import('vue').Ref<boolean|undefined>>} loading - Whether the navigation data is loading.
 * @property {Readonly<import('vue').Ref<Error|null>>} error - The error that occurred while loading the navigation
 *  data.
 * @property {Readonly<import('vue').Ref<boolean>>} errored - Whether an error occurred while loading the navigation
 * @property {NavigationItem[]} navigation - The navigation data.
 */

/**
 * The instance of the navigation data.
 *
 * @typedef {import('vue').UnwrapNestedRefs<NavigationRawInstance>} NavigationInstance
 */

/**
 * The user configuration for the navigation.
 *
 * @typedef {object} UserConfig
 * @property {object[]} apps - The apps to build navigation for.
 * @property {string} apps[].name - The app name.
 * @property {string} apps[].link - The app link.
 * @property {object[]} apps[].models - The models for the app.
 * @property {string} apps[].models[].name - The model name.
 * @property {string} apps[].models[].link - The model link.
 * @property {string[]} apps[].models[].actions - The model actions.
 * @property {object[]} customRoutes - Custom routes to add to the navigation.
 * @property {string} customRoutes[].name - The custom route name.
 * @property {string} customRoutes[].link - The custom route link.
 */

/**
 * Composition function to provide navigation data for a given configuration.
 *
 * The menu shows only the models and actions that the user can open:
 *
 * - A model appears only when its model info loads. When the server refuses the model info with a `403`, the model
 *   does not appear, and nothing logs. The route guard refuses that model's routes for the same reason.
 * - A model entry lists a configured action when the model's `actionDetails` include that action and the model-wide
 *   `routeActions` name it. The entry also lists an action that is one of the model's workflow transitions, whatever
 *   `routeActions` names. The route guard reads the same model-wide `routeActions`, so a `routeActions` value in a
 *   view-specific config changes neither the menu nor the guard. `getActionName` maps a view name such as `read` to
 *   its action name, `retrieve`, before the check. When the server refuses workflow discovery with a `403`, the model
 *   has no transitions.
 * - A model whose configuration names actions does not appear when the user can open none of them.
 *
 * Any other failure to load a model's metadata is an error. The model does not appear, and the error is logged to
 * the console. The first such error sets `error` and `errored`, and the menu still shows the models that loaded.
 *
 * The menu decides only what the user sees. The server and the route guards still enforce access on each route.
 * The menu rebuilds when the authenticated user changes.
 *
 * @param {import('vue').UnwrapNestedRefs<UserConfig>} userConfig - The user configuration.
 * @returns {NavigationInstance} - An object containing reactive navigation data.
 */
export function useNavigation(userConfig) {
    // fetching many model info and configs, so useModelInfo and useModelConfig would have excessive overhead
    const modelConfigStore = storeModelConfig();
    const modelInfoStore = storeModelInfo();
    const workflowStore = storeWorkflow();
    const userStore = storeUser();

    const loadingError = useLoadingError();
    const navigationData = reactive(
        /** @type {NavigationRawInstance} */ {
            loading: loadingError.loading,
            error: loadingError.error,
            errored: loadingError.errored,
            navigation: [],
        },
    );

    const fetchTransitionCodes = async ({ app, model }) => {
        try {
            const transitions = await workflowStore.fetchWorkflowTransition(app, model);
            return (transitions || []).map((transition) => transition.code);
        } catch (e) {
            if (e instanceof WorkflowPermissionDeniedError) {
                // workflow discovery grants transitions only, so its refusal leaves the CRUD actions
                return [];
            }
            throw e;
        }
    };

    /**
     * Loads the metadata that decides whether a model appears in the menu, and with which actions.
     *
     * @param {{app: string, model: string}} args - The app and model.
     * @returns {Promise<{allowlist: object}|{refused: true}|{error: Error}>} The inputs that decide which actions the
     *  user may open. The result marks a model info `403` as `refused`, and any other failure as `error`.
     * @private
     */
    const fetchModelData = async (args) => {
        try {
            await modelInfoStore.fetchModelInfo(args);
            const modelConfig = await modelConfigStore.getConfig(args);
            const transitionCodes = await fetchTransitionCodes(args);
            return {
                allowlist: {
                    modelActions: Object.keys(modelConfig.actionDetails || {}),
                    routeActions: modelConfig.routeActions,
                    transitionCodes,
                },
            };
        } catch (e) {
            if (e instanceof AuthScopeInvalidatedError) {
                // the authenticated user changed mid-build, and the rebuild for the new user replaces this one
                throw e;
            }
            if (e instanceof ModelInfoError && e.response?.status === 403) {
                return { refused: true };
            }
            console.error(`Error fetching model data for ${args.app}.${args.model}:`, e);
            return { error: e };
        }
    };

    /**
     * Builds the navigation data based on the user configuration.
     *
     * @param {object} config - The user configuration.
     * @property {object[]} config.apps - The apps to build navigation for.
     * @property {string} config.apps[].name - The app name.
     * @property {string} config.apps[].link - The app link.
     * @property {object[]} config.apps[].models - The models for the app.
     * @property {string} config.apps[].models[].name - The model name.
     * @property {string} config.apps[].models[].link - The model link.
     * @property {string[]} config.apps[].models[].actions - The model actions.
     * @returns {Promise<{navItems: object[], error: Error|null}>} The navigation data, and the first error from a
     *  model that failed to load. The error is `null` when no model failed.
     * @private
     */
    const buildNavigation = async (config) => {
        const navItems = [];
        let error = null;

        for (const appConfig of config.apps) {
            const appNav = {
                name: appConfig.name,
                link: appConfig.link || null,
                children: [],
            };

            const allModelData = await Promise.all(
                appConfig.models.map((modelConfig) =>
                    fetchModelData({
                        app: appConfig.name,
                        model: modelConfig.name,
                    }),
                ),
            );

            appConfig.models.forEach((modelConfig, index) => {
                const modelData = allModelData[index];
                if (modelData.error) {
                    error ??= modelData.error;
                    return;
                }
                if (modelData.refused) {
                    return;
                }
                const actions = modelConfig.actions.filter((action) =>
                    isRouteActionAllowed(action, modelData.allowlist),
                );
                if (modelConfig.actions.length && !actions.length) {
                    return;
                }
                appNav.children.push({
                    name: modelConfig.name,
                    link: modelConfig.link || null,
                    actions: actions.map((action) => ({
                        name: action,
                        link: modelConfig.link ? `${modelConfig.link}/${action}` : null,
                    })),
                });
            });

            navItems.push(appNav);
        }

        return { navItems, error };
    };

    const customRoutes = computed(() => {
        return userConfig.customRoutes.map((route) => ({
            name: route.name,
            link: route.link,
        }));
    });

    watch(
        // the stores drop their caches when the authenticated user changes, so rebuild the navigation
        // from what the new user is permitted to see
        [() => userStore.identityGeneration, userConfig],
        async ([, newConfig], _oldValue, onCleanup) => {
            let invalidated = false;
            onCleanup(() => {
                invalidated = true;
            });
            loadingError.setLoading();
            try {
                const { navItems, error } = await buildNavigation(newConfig);
                if (!invalidated) {
                    navigationData.navigation = [...navItems, ...customRoutes.value];
                    if (error) {
                        loadingError.setError(error);
                    } else {
                        loadingError.clearError();
                    }
                }
            } catch (e) {
                if (!invalidated) {
                    loadingError.setError(e);
                }
            } finally {
                if (!invalidated) {
                    loadingError.clearLoading();
                }
            }
        },
        { immediate: true, deep: true },
    );

    return navigationData;
}
