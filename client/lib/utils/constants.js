/**
 * @module utils/constants
 * @description Application-wide constants for cookie names, query-string parameters, internal CRUD identifiers, and
 * authentication flow ids.
 */

/**
 * Name of the CSRF cookie, usually injected by the backend into a meta tag or cookie.
 * Used by `getCSRFToken()` for safe POST/PUT/PATCH/DELETE requests.
 */
export const CSRF_COOKIE_NAME = import.meta.env.VITE_CSRF_COOKIE_NAME;

/**
 * Current version of the frontend package, injected via Vite env.
 * Used for runtime version display, telemetry, or cache-busting.
 */
export const VITE_PACKAGE_VERSION = import.meta.env.VITE_PACKAGE_VERSION;

/**
 * Standard key used by Django REST Framework for non-field form errors.
 * Used in `FormValidationError` parsing and form error display.
 */
export const NON_FIELD_ERRORS_KEY = "non_field_errors";

/**
 * Name of the scroll anchor that a form's validation summary renders. A failed save scrolls to it when no rendered
 * field shows the first error.
 */
export const VALIDATION_SUMMARY_ANCHOR = "vueda_validation_summary";

/** Message that a form's validation summary lists for a field that failed to render. */
export const RENDER_FAILURE_MESSAGE = "This field could not be shown.";

/**
 * Query string param used to specify which fields should be included in object/list responses.
 * e.g., `?f=id,name`
 */
export const FIELDS_PARAM = "f";

/**
 * Query string param used to specify related objects to expand (embed) in the response.
 * e.g., `?e=owner,category`
 */
export const EXPAND_PARAM = "e";

/**
 * Query string param used on a save to name the relations whose body value holds nested objects.
 * Each named relation accepts an object, or a list of objects, in the shape of its expanded
 * serializer. Every other relation accepts primary keys. On a save, `EXPAND_PARAM` shapes only the
 * response.
 * e.g., `?nw=lines,contact`
 *
 * Must match the server's `NESTED_WRITE_PARAM` setting. A project that changes that setting needs
 * a matching change here.
 */
export const NESTED_WRITE_PARAM = "nw";

/**
 * Query string param used to omit specific fields from the response.
 * Used for optimization in large object structures.
 * e.g., `?om=metadata,history`
 */
export const OMIT_PARAM = "om";

/**
 * Query string param for ordering results in a list view.
 * e.g., `?o=-created_at,name`
 */
export const ORDERING_PARAM = "o";

/**
 * Query string param used to apply a backend-side search filter.
 * e.g., `?s=widget`
 */
export const SEARCH_PARAM = "s";

/**
 * Query string param used to control the page number for paginated list views.
 * e.g., `?p=3`
 */
export const PAGE_PARAM = "p";

/**
 * Query string param used to specify how many items should be returned per page.
 * e.g., `?ps=50`
 */
export const PAGE_SIZE_PARAM = "ps";

/**
 * Query string param used to request column totals on a list view, naming the totals to compute.
 * A wildcard value (`*` or `~all`) requests every total the model declares; sending the param with
 * no value requests none, which is also what omitting it does.
 * e.g., `?ct=quantity,product_price`
 *
 * Must match the server's `COLUMN_TOTALS_PARAM` setting. A project that changes that setting needs
 * a matching change here, as it does for every param in this file, until parameter-name discovery
 * ships after v3.0.0. Which totals a model offers is discovered from model info; only the name of
 * the param that asks for them lives here.
 */
export const COLUMN_TOTALS_PARAM = "ct";

/**
 * Query string param of the hidden filter that matches lookup values, the values of a model's lookup field.
 * A list request repeats it once for each value, as in `?lookup=SAGE-0042&lookup=SAGE-0043`, so a value that contains
 * a comma stays whole.
 */
export const LOOKUP_PARAM = "lookup";

/**
 * Sentinel page-size value meaning "load every page at once" rather than a fixed
 * number of rows. Selected from the rows-per-page control; drives the all-pages
 * fetch path instead of sending a `ps` query param.
 */
export const ALL_PAGES = "all";

/** Default rows-per-page used when no preference is stored and no override is given. */
export const DEFAULT_PAGE_SIZE = 25;

/** Default rows-per-page option list offered by the pagination footer (last entry loads all pages). */
export const DEFAULT_PAGE_SIZE_OPTIONS = [25, 50, 100, 200, ALL_PAGES];

/**
 * Internal CRUD identifier used to match detail view requests.
 */
export const DETAIL_VIEW_CRUD_NAME = "actionrouter.detailview";

/**
 * Internal CRUD identifier used to match list view requests.
 */
export const LIST_VIEW_CRUD_NAME = "actionrouter.listview";

// ---------------------------------------------------------------------------
// Sidebar constants
// Based on the shadcn-vue sidebar implementation.
// ---------------------------------------------------------------------------

/**
 * Name of the cookie used to persist the sidebar open/collapsed state across page loads.
 * Read by `SidebarProvider` on mount to restore previous state.
 */
export const SIDEBAR_COOKIE_NAME = "sidebar_state";

/**
 * Max-age in seconds for the sidebar state cookie. Defaults to 7 days.
 */
export const SIDEBAR_COOKIE_MAX_AGE = 60 * 60 * 24 * 7;

/**
 * Keyboard shortcut key that, combined with Ctrl/Cmd, toggles the sidebar.
 * Listened for in `SidebarProvider`.
 */
export const SIDEBAR_KEYBOARD_SHORTCUT = "b";

/**
 * django-allauth flow ids the store and auth views act on. The who-is response names the pending one as
 * `auth_pending_flow`, and the store holds it as `authPendingFlow`.
 */
export const AUTH_FLOW = Object.freeze({
    /** Sign-in needs a second factor. */
    MFA_AUTHENTICATE: "mfa_authenticate",
    /** A signed-in user must confirm a second factor before a guarded action. */
    MFA_REAUTHENTICATE: "mfa_reauthenticate",
    /** A signed-in user must confirm their password before a guarded action. */
    REAUTHENTICATE: "reauthenticate",
});

/** The flows that send the user to the reauthenticate route. */
export const REAUTHENTICATION_FLOW_IDS = Object.freeze([AUTH_FLOW.MFA_REAUTHENTICATE, AUTH_FLOW.REAUTHENTICATE]);
