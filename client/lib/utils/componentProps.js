/**
 * @module utils/componentProps
 * @description Reads the prop names that a component declares, including a component behind a
 *  `defineAsyncComponent` wrapper.
 */
import { camelize } from "vue";

/**
 * The component that an async wrapper loads, or the component itself when it is not an async wrapper.
 * Returns `undefined` for an async wrapper that has not loaded yet.
 *
 * Vue does not export a public way to read this. A `defineAsyncComponent` wrapper carries the internal
 * `__asyncLoader` and `__asyncResolved` fields. Vue's own runtime code reads them: hydration reads
 * `__asyncLoader`, and template refs and `KeepAlive` read `__asyncResolved`.
 *
 * @param {import('vue').Component} component
 * @returns {import('vue').Component|undefined}
 */
function unwrapAsync(component) {
    return component?.__asyncLoader ? component.__asyncResolved : component;
}

/**
 * @param {import('vue').Component} component
 * @param {Set<string>} names
 * @returns {void}
 */
function collectPropNames(component, names) {
    if (!component) {
        return;
    }
    if (component.extends) {
        collectPropNames(component.extends, names);
    }
    for (const mixin of component.mixins ?? []) {
        collectPropNames(mixin, names);
    }
    const declared = Array.isArray(component.props) ? component.props : Object.keys(component.props ?? {});
    for (const name of declared) {
        names.add(camelize(name));
    }
}

/**
 * The camelCase names of the props that a component declares, from its own `props` and from its
 * `extends` and `mixins`. Global mixins are not included.
 *
 * Returns `null` when the declared props are unknown or when the component accepts every prop:
 *
 * - a value that is not a component definition, such as a registered component's name;
 * - an async wrapper that has not loaded yet;
 * - a functional component with no `props` option, which receives all of its attrs as props.
 *
 * @param {import('vue').Component|null|undefined} component - The component, or a `defineAsyncComponent` wrapper.
 * @returns {Set<string>|null} The declared prop names, or `null` when every prop should pass.
 */
export function getDeclaredPropNames(component) {
    const resolved = unwrapAsync(component);
    if (!resolved || !["object", "function"].includes(typeof resolved)) {
        return null;
    }
    if (typeof resolved === "function" && !resolved.props) {
        return null;
    }
    const names = new Set();
    collectPropNames(resolved, names);
    return names;
}

/**
 * A promise that settles when an async wrapper finishes loading its component. Returns `null` when the
 * component is not an async wrapper or has already loaded.
 *
 * The promise never rejects. The wrapper reports its own load errors.
 *
 * @param {import('vue').Component|null|undefined} component - The component, or a `defineAsyncComponent` wrapper.
 * @returns {Promise<void>|null} A promise that settles after loading, or `null` when there is nothing to wait for.
 */
export function whenComponentLoaded(component) {
    if (!component?.__asyncLoader || component.__asyncResolved) {
        return null;
    }
    return component.__asyncLoader().then(
        () => {},
        () => {},
    );
}
