/**
 * @module utils/projectViewOverrides
 * @description Lists the project's view files for the router, and checks their names in development builds. A
 * project view file replaces a VUEDA view only through its name, so the check fails a name that the router will never
 * look up. That keeps a misnamed file from silently leaving the VUEDA view in place.
 */
import { getViewName, unroutedActionNames } from "@vueda/utils/actionMap.js";
import { getPascalCaseName } from "@vueda/utils/case.js";
import { httpOrHttpsHostname } from "@vueda/utils/connectionHostname.js";
import { fetchHelper } from "@vueda/utils/fetchSupport.js";
import { getUrl } from "@vueda/utils/urls.js";
import { stringSimilarity } from "string-similarity-js";

/**
 * The project's `@/views/vueda/View*.vue` files. Each key is a file name, such as `ViewList.vue`, and each value
 * loads that file. A name that has no key has no file. Files directly in `@/views` are ordinary pages, and the router
 * never loads them. {@api js:function:@arrai-innovations/vueda/vite#vuedaViteConfig} sets `@` to the project's `src`
 * directory unless the project passes its own `@`.
 *
 * @type {{ [fileName: string]: () => Promise<{ default: object }> }}
 */
export const projectViews = Object.fromEntries(
    Object.entries(import.meta.glob("@/views/vueda/View*.vue")).map(([path, load]) => [
        path.slice(path.lastIndexOf("/") + 1),
        load,
    ]),
);

/**
 * The route names of one registered model, as the server's development-only route names endpoint lists them.
 *
 * @typedef {object} ModelRouteNames
 * @property {string} app - The Django app label.
 * @property {string} model - The Django model name.
 * @property {string[]} actions - The name of every action of the model's viewset. The list ignores permissions.
 * @property {string[]} transitions - The code of every transition of the model's workflow. The list ignores
 *   permissions.
 */

/**
 * A project view file whose name fails the development check.
 *
 * @typedef {object} ProjectViewNameFailure
 * @property {string} fileName - The file name, such as `ViewLsit.vue`.
 * @property {"unmatched"|"ambiguous"|"unknown-form"} problem - Why the name fails. `unmatched` means that the name
 *   matches no action or transition of any registered model. `ambiguous` means that the name matches the routes of
 *   more than one model. `unknown-form` means that the name has none of the forms that the router looks up. The
 *   check reports `unknown-form` only when the server does not serve the route names list.
 * @property {string} message - A sentence that names the file and explains the problem.
 * @property {string[]} matches - For `unmatched` and `unknown-form`, the closest file names that would match. For
 *   `ambiguous`, the models whose routes the name matches, as `app.model`.
 */

const PROJECT_WIDE = "*";
const MAX_MATCHES = 5;

/**
 * Split a model's route names into the two file name parts that the router builds from them.
 *
 * An action without a client route, such as `partial_update`, has no name here.
 *
 * - A built-in action, which is an action whose route segment is a registry key, gives a `builtIn` name. The router
 *   looks up `View<Name><App><Model>.vue` for it.
 * - Every other action, and every transition, gives an `actionView` name. The router looks up
 *   `ViewAction<App><Model><Name>.vue` and `ViewAction<Name>.vue` for it.
 *
 * A transition code that equals a registry key gives an `actionView` name, because a transition skips the registry.
 *
 * @param {string[]} actionNames
 * @param {string[]} transitionCodes
 * @param {Set<string>} registryNames - The registry keys in PascalCase.
 * @returns {{ builtIn: string[], actionView: string[] }} Names in PascalCase.
 */
const routeViewNames = (actionNames, transitionCodes, registryNames) => {
    const transitionNames = new Set(transitionCodes.map((code) => getPascalCaseName(code)));
    const actionRouteNames = actionNames
        .filter((name) => !unroutedActionNames.has(name))
        .map((name) => getPascalCaseName(getViewName(name)));
    return {
        builtIn: [...new Set(actionRouteNames.filter((name) => registryNames.has(name) && !transitionNames.has(name)))],
        actionView: [
            ...new Set(
                [...actionRouteNames, ...transitionNames].filter(
                    (name) => !registryNames.has(name) || transitionNames.has(name),
                ),
            ),
        ],
    };
};

/**
 * @param {string} fileName
 * @param {string[]} candidates
 * @returns {string[]} Up to five candidates, the most similar first.
 */
const closestNames = (fileName, candidates) =>
    candidates
        .map((name) => ({ name, score: stringSimilarity(fileName, name) }))
        .sort((a, b) => b.score - a.score || a.name.localeCompare(b.name))
        .slice(0, MAX_MATCHES)
        .map(({ name }) => name);

/**
 * Check the names of the project's view files against the routes that the router can render.
 *
 * Every file in `@/views/vueda/` claims to replace a VUEDA view, so every name must have one of these forms. `<Name>`
 * is a registry key in PascalCase, such as `List` or `HistoryList`.
 *
 * - `View<Name>.vue` and `View<Name><App><Model>.vue`
 * - `ViewAction.vue` and `ViewExecuteTransition.vue`
 * - `ViewAction<Action>.vue` and `ViewAction<App><Model><Action>.vue`
 *
 * With `routeNames`, the check builds every file name that the router looks up for every model, and a file must
 * match one exactly. A model-specific file name must belong to exactly one model. Two models can build the same
 * name, such as `ViewListRetailShopOrder.vue` for both `retail_shop.order` and `retail.shop_order`. A file with that
 * name fails as ambiguous, because the router would load it for both models.
 *
 * Without `routeNames`, the check knows no app, model, or action names. A file then fails only when its name has
 * none of the forms above.
 *
 * @param {string[]} fileNames - File names of the project's `@/views/vueda/View*.vue` files.
 * @param {object} options
 * @param {ModelRouteNames[]|null} options.routeNames - The route names of every registered model. The value is
 *   `null` when the server does not serve the list.
 * @param {string[]} options.registryKeys - The keys of the view registry, which are route segments.
 * @returns {ProjectViewNameFailure[]} One entry for each failing file, in the order of `fileNames`. The array is
 *   empty when every name passes.
 */
export const checkProjectViewNames = (fileNames, { routeNames, registryKeys }) => {
    const registryNames = new Set(registryKeys.map((key) => getPascalCaseName(key)));
    /** @type {Map<string, Set<string>>} */
    const owners = new Map();
    const claim = (fileName, owner) => {
        if (!owners.has(fileName)) {
            owners.set(fileName, new Set());
        }
        owners.get(fileName).add(owner);
    };
    for (const name of registryNames) {
        claim(`View${name}.vue`, PROJECT_WIDE);
    }
    claim("ViewAction.vue", PROJECT_WIDE);
    claim("ViewExecuteTransition.vue", PROJECT_WIDE);

    if (!routeNames) {
        const projectWideNames = [...owners.keys()];
        const hasForm = (fileName) =>
            owners.has(fileName) ||
            /^ViewAction[A-Z]/.test(fileName) ||
            [...registryNames].some(
                (name) => fileName.startsWith(`View${name}`) && /^[A-Z]/.test(fileName.slice(4 + name.length)),
            );
        return fileNames
            .filter((fileName) => !hasForm(fileName))
            .map((fileName) => ({
                fileName,
                problem: "unknown-form",
                message:
                    `Project view @/views/vueda/${fileName} has none of the file name forms that the router looks up. ` +
                    `Rename the file, or move a page that does not replace a VUEDA view to @/views.`,
                matches: closestNames(fileName, projectWideNames),
            }));
    }

    for (const { app, model, actions, transitions } of routeNames) {
        const appModel = `${getPascalCaseName(app)}${getPascalCaseName(model)}`;
        const { builtIn, actionView } = routeViewNames(actions, transitions, registryNames);
        for (const name of builtIn) {
            claim(`View${name}${appModel}.vue`, `${app}.${model}`);
        }
        for (const name of actionView) {
            claim(`ViewAction${appModel}${name}.vue`, `${app}.${model}`);
            claim(`ViewAction${name}.vue`, PROJECT_WIDE);
        }
    }
    const knownNames = [...owners.keys()];
    const failures = [];
    for (const fileName of fileNames) {
        const fileOwners = owners.get(fileName);
        if (!fileOwners) {
            failures.push({
                fileName,
                problem: "unmatched",
                message:
                    `Project view @/views/vueda/${fileName} matches no action or transition of any registered model. ` +
                    `Rename the file, or move a page that does not replace a VUEDA view to @/views.`,
                matches: closestNames(fileName, knownNames),
            });
        } else if (fileOwners.size > 1) {
            const models = [...fileOwners].map((owner) => (owner === PROJECT_WIDE ? "every model" : owner)).sort();
            failures.push({
                fileName,
                problem: "ambiguous",
                message:
                    `Project view @/views/vueda/${fileName} matches the routes of more than one model, so the router ` +
                    `would load it for each of them. The file name cannot tell these models apart.`,
                matches: models,
            });
        }
    }
    return failures;
};

const reportedFileNames = new Set();

/**
 * Log each failure with `console.error`, once per file for the session.
 *
 * @param {ProjectViewNameFailure[]} failures
 * @returns {void}
 */
export const reportProjectViewNameFailures = (failures) => {
    for (const failure of failures) {
        if (reportedFileNames.has(failure.fileName)) {
            continue;
        }
        reportedFileNames.add(failure.fileName);
        console.error(failure.message, failure.matches);
    }
};

/** @type {Promise<ModelRouteNames[]|null>|undefined} */
let routeNamesRequest;

/**
 * Fetch the route names of every registered model, once for the session.
 *
 * The server serves the list only when `DEBUG` is on, and only to a signed-in user. A `404` response means that the
 * server does not serve the list. The promise then resolves to `null` for the rest of the session. Any other failure
 * also resolves to `null`, but the next call asks again, so a user who signs in later gets the list.
 *
 * @returns {Promise<ModelRouteNames[]|null>}
 */
export const loadRouteNames = () => {
    if (!routeNamesRequest) {
        routeNamesRequest = fetchHelper(
            `${httpOrHttpsHostname}${getUrl("infoRouteNames")}`,
            {},
            "Project view name check could not load route names",
        ).catch((error) => {
            if (error?.response?.status !== 404) {
                routeNamesRequest = undefined;
            }
            return null;
        });
    }
    return routeNamesRequest;
};

const warnedFileNames = new Set();

/**
 * Warn about model-specific project view files whose names match no action or transition of the model.
 *
 * The router calls this only when the server does not serve the route names list. The check then knows only the
 * actions and transitions of the current model that the current user may run, so it can flag a correct name. That
 * is why it warns instead of failing.
 *
 * The check builds the expected file name for each route of the model. An action without a client route, such as
 * `partial_update`, has no expected file name.
 *
 * - A built-in action, which is an action whose route segment is a registry key, expects
 *   `View<Name><App><Model>.vue`. For example, the `list` action on `shop.order` expects `ViewListShopOrder.vue`.
 * - Every other action, and every transition, expects `ViewAction<App><Model><Action>.vue`.
 *
 * A transition code that equals a registry key expects the `ViewAction` form, because a transition skips the
 * registry.
 *
 * The check looks at two kinds of file. A file whose name starts with `ViewAction<App><Model>` is an action view
 * for this model. A file whose name ends with `<App><Model>.vue` is a built-in view for this model. A file of
 * either kind that matches no expected name gets one console warning per session. Each warning lists the
 * expected names.
 *
 * An action view whose name continues with a lowercase letter after `ViewAction<App><Model>` is skipped. Model
 * names are lowercase, so such a file belongs to another model whose name starts with this one, such as
 * `orderline` for `order`.
 *
 * @param {string[]} fileNames - File names of the project's `@/views/vueda/View*.vue` files.
 * @param {object} options - The model to check the file names against.
 * @param {string} options.app - The Django app label.
 * @param {string} options.model - The Django model name.
 * @param {string[]} options.actionNames - The names of the model's actions.
 * @param {string[]} options.transitionCodes - The codes of the model's workflow transitions.
 * @param {string[]} options.registryKeys - The keys of the view registry, which are route segments.
 * @returns {void}
 */
export const warnUnmatchedProjectViews = (fileNames, { app, model, actionNames, transitionCodes, registryKeys }) => {
    const appModel = `${getPascalCaseName(app)}${getPascalCaseName(model)}`;
    const actionPrefix = `ViewAction${appModel}`;
    const builtInSuffix = `${appModel}.vue`;
    const registryNames = new Set(registryKeys.map((key) => getPascalCaseName(key)));
    const { builtIn, actionView } = routeViewNames(actionNames, transitionCodes, registryNames);
    const expected = [
        ...builtIn.map((name) => `View${name}${appModel}.vue`),
        ...actionView.map((name) => `${actionPrefix}${name}.vue`),
    ];
    for (const fileName of fileNames) {
        if (warnedFileNames.has(fileName) || expected.includes(fileName)) {
            continue;
        }
        const isActionView = fileName.startsWith(actionPrefix) && /^[A-Z]/.test(fileName.slice(actionPrefix.length));
        const isBuiltInView =
            !fileName.startsWith("ViewAction") &&
            fileName.endsWith(builtInSuffix) &&
            fileName.length > `View${builtInSuffix}`.length;
        if (!isActionView && !isBuiltInView) {
            continue;
        }
        warnedFileNames.add(fileName);
        console.warn(
            `Project view @/views/vueda/${fileName} matches no action or transition that ${app}.${model} offers the ` +
                `current user. Check the file name. File names that would match:`,
            expected,
        );
    }
};
