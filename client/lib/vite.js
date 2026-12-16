/**
 * @module vite
 * @description Exports a Vite configuration helper that sets up aliases and de-duplication so that VUEDA, its
 * peer dependencies, and `@arrai-innovations/reactive-helpers` resolve to a single copy each, whether those
 * packages are installed from the registry or wired in with `pnpm link` / `file:` for local development.
 */
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { searchForWorkspaceRoot } from "vite";

const VUEDA_PACKAGE = "@arrai-innovations/vueda";
const REACTIVE_HELPERS_PACKAGE = "@arrai-innovations/reactive-helpers";

const packageRoot = fileURLToPath(new URL(".", import.meta.url));

const readJson = (filePath) => {
    try {
        return JSON.parse(fs.readFileSync(filePath, "utf-8"));
    } catch {
        return null;
    }
};

const readVuedaPackageVersion = () => {
    const packageJsonPath = path.resolve(packageRoot, "../package.json");
    const pkg = readJson(packageJsonPath);
    if (!pkg) {
        console.warn("[vueda] Could not read package.json version:", packageJsonPath);
        return "";
    }
    return pkg.version || "";
};

/**
 * @typedef {"installed"|"linked"|"absent"} DependencyWiring
 */

/**
 * Determine how a dependency is wired into the consuming project.
 *
 * pnpm symlinks everything, so "is it a symlink" tells us nothing. The reliable discriminator is where the
 * symlink's realpath lands: registry installs and some `file:` installs resolve into a `node_modules` tree
 * (e.g. `<root>/node_modules/.pnpm/vue@x/node_modules/vue`), while a direct checkout link resolves to a
 * source checkout without a `node_modules` segment (e.g. `/home/me/code/vueda/client`).
 *
 * @param {string} packageName - The package to inspect (e.g. `@arrai-innovations/vueda`).
 * @param {string} root - The consuming project root that owns the `node_modules` to inspect.
 * @returns {DependencyWiring} `"installed"`, `"linked"`, or `"absent"`.
 */
const classifyDependency = (packageName, root) => {
    const packagePath = path.resolve(root, "node_modules", packageName);
    let stat;
    try {
        stat = fs.lstatSync(packagePath);
    } catch {
        return "absent";
    }
    // A real directory (npm flat layout, or a hoisted install) is always a normal install.
    if (!stat.isSymbolicLink()) {
        return "installed";
    }
    let real;
    try {
        real = fs.realpathSync(packagePath);
    } catch {
        return "absent";
    }
    const nodeModulesSegment = `${path.sep}node_modules${path.sep}`;
    return `${real}${path.sep}`.includes(nodeModulesSegment) ? "installed" : "linked";
};

/**
 * Resolve the realpath of a linked package's source checkout.
 *
 * A direct checkout link lives outside the consuming project's tree (e.g. `/home/me/code/vueda/client`),
 * so Vite's dev server refuses to serve its files unless that path is on
 * `server.fs.allow`. The path must be the realpath (`fs.allow` is matched against the resolved file, not the
 * `node_modules` symlink). Returns null for absent or registry-installed packages, which need no allow-list
 * entry because they resolve inside `node_modules`.
 *
 * @param {string} packageName - The package to inspect (e.g. `@arrai-innovations/vueda`).
 * @param {string} root - The consuming project root that owns the `node_modules` to inspect.
 * @returns {string|null} The source checkout realpath, or null when not linked.
 */
const linkedPackageRealpath = (packageName, root) => {
    const packagePath = path.resolve(root, "node_modules", packageName);
    let real;
    try {
        real = fs.realpathSync(packagePath);
    } catch {
        return null;
    }
    const nodeModulesSegment = `${path.sep}node_modules${path.sep}`;
    return `${real}${path.sep}`.includes(nodeModulesSegment) ? null : real;
};

/**
 * Collect the union of `peerDependencies` keys declared by a set of package.json files.
 *
 * Peer dependencies are, by definition, packages that must be a single shared instance across the dependency
 * graph (shared Vue reactivity, a single Pinia, one copy of the reactive-helpers classes, etc.), which makes
 * them exactly the set that needs de-duplication. Deriving the list from the manifests keeps it correct as the
 * declared peers evolve, instead of hard-coding names that drift out of date.
 *
 * @param {string[]} packageJsonPaths - Absolute paths to package.json files.
 * @returns {string[]} Sorted, de-duplicated peer dependency names.
 */
const collectPeerDependencies = (packageJsonPaths) => {
    const names = new Set();
    for (const packageJsonPath of packageJsonPaths) {
        const pkg = readJson(packageJsonPath);
        for (const name of Object.keys(pkg?.peerDependencies || {})) {
            names.add(name);
        }
    }
    return [...names].sort();
};

/**
 * Find a dependency's package directory the way Node looks up a bare import from inside another package.
 *
 * Each ancestor of `fromDir` that is not itself a `node_modules` directory is checked for
 * `node_modules/<name>`. Under pnpm's default layout, a package's own dependencies resolve only this way, from the
 * `.pnpm` directory that holds the package.
 *
 * @param {string} name - The dependency's package name.
 * @param {string} fromDir - The realpath of the package that depends on it.
 * @returns {string|null} The dependency's package directory. Null when no ancestor holds it.
 */
const findDependencyDir = (name, fromDir) => {
    let dir = fromDir;
    for (;;) {
        if (path.basename(dir) !== "node_modules") {
            const candidate = path.join(dir, "node_modules", name);
            if (fs.existsSync(path.join(candidate, "package.json"))) {
                return candidate;
            }
        }
        const parent = path.dirname(dir);
        if (parent === dir) {
            return null;
        }
        dir = parent;
    }
};

const JAVASCRIPT_FILE = /\.[cm]?js$/;

// The `exports` conditions that a browser import can match in Vite's dev server.
const BROWSER_EXPORT_CONDITIONS = new Set([
    "browser",
    "default",
    "development",
    "import",
    "module",
    "production",
    "require",
]);

/**
 * Report whether an `exports` target, or any target under a browser condition in it, names a JavaScript file.
 *
 * @param {unknown} target - A string, an array of fallbacks, or an object of conditions.
 * @returns {boolean} True when a reachable target ends in `.js`, `.mjs`, or `.cjs`.
 */
const exportsTargetIsJavaScript = (target) => {
    if (typeof target === "string") {
        return JAVASCRIPT_FILE.test(target);
    }
    if (Array.isArray(target)) {
        return target.some(exportsTargetIsJavaScript);
    }
    if (target && typeof target === "object") {
        return Object.entries(target).some(
            ([condition, value]) => BROWSER_EXPORT_CONDITIONS.has(condition) && exportsTargetIsJavaScript(value),
        );
    }
    return false;
};

/**
 * Report whether a path from a package's manifest leads to a JavaScript file that exists. A path with no
 * extension counts when Node would complete it to a JavaScript file: `<path>.js` or `<path>/index.js`.
 *
 * @param {string} packageDir - The package directory that the path is relative to.
 * @param {string} entry - The path from the package's manifest.
 * @returns {boolean} True when the path leads to a JavaScript file in the package.
 */
const entryIsJavaScript = (packageDir, entry) => {
    const resolved = path.resolve(packageDir, entry);
    if (JAVASCRIPT_FILE.test(entry)) {
        return fs.existsSync(resolved);
    }
    if (path.extname(entry)) {
        return false;
    }
    return fs.existsSync(`${resolved}.js`) || fs.existsSync(path.join(resolved, "index.js"));
};

/**
 * Report whether importing a package by its bare name loads a JavaScript file.
 *
 * The check reads the package's `package.json` in the order that Vite resolves a bare import. When the package
 * declares `exports`, only its `.` entry counts. A package without `exports` uses the first of `browser` (as a
 * string), `module`, `jsnext:main`, `jsnext`, and `main` that it declares. A package that declares none of them
 * counts when it has an `index.js`. A package that ships only CSS, such as `tw-animate-css`, has no JavaScript
 * entry.
 *
 * @param {string} packageDir - The package directory.
 * @returns {boolean} True when the package has a JavaScript entry.
 */
const hasJavaScriptEntry = (packageDir) => {
    const pkg = readJson(path.join(packageDir, "package.json"));
    if (!pkg) {
        return false;
    }
    if (pkg.exports !== undefined) {
        const { exports } = pkg;
        const isSubpathMap =
            exports &&
            typeof exports === "object" &&
            !Array.isArray(exports) &&
            Object.keys(exports)[0]?.startsWith(".");
        return exportsTargetIsJavaScript(isSubpathMap ? exports["."] : exports);
    }
    const mainField = [pkg.browser, pkg.module, pkg["jsnext:main"], pkg.jsnext, pkg.main].find(
        (entry) => typeof entry === "string" && entry,
    );
    return entryIsJavaScript(packageDir, mainField ?? "index.js");
};

/**
 * List the `optimizeDeps.include` entries that pre-bundle an installed VUEDA's runtime dependencies.
 *
 * Each entry uses Vite's nested form, `@arrai-innovations/vueda > <dependency>`, so that Vite resolves the
 * dependency from VUEDA's own package directory. The list leaves out a dependency that has no JavaScript entry,
 * and a dependency that does not resolve.
 *
 * @param {string} vuedaDir - The realpath of the installed VUEDA package directory.
 * @returns {string[]} The include entries, in the order of VUEDA's `dependencies`.
 */
const installedVuedaIncludes = (vuedaDir) => {
    const pkg = readJson(path.join(vuedaDir, "package.json"));
    return Object.keys(pkg?.dependencies || {})
        .filter((name) => {
            const dependencyDir = findDependencyDir(name, vuedaDir);
            return dependencyDir !== null && hasJavaScriptEntry(dependencyDir);
        })
        .map((name) => `${VUEDA_PACKAGE} > ${name}`);
};

/**
 * Returns a Vite config fragment for vueda, covering `define`, `resolve.alias`, `resolve.dedupe`, and
 * (optionally) `optimizeDeps` and `server.fs.allow`. Spread the result into
 * your Vite `defineConfig` or merge it with `mergeConfig`.
 *
 * The fragment guarantees a single copy of VUEDA, reactive-helpers, and their shared peer dependencies by
 * listing them in `resolve.dedupe`, which forces every bare import (from any importer, including a linked
 * package's own internal imports) to resolve from this project's root. This works regardless of whether the
 * packages are installed or linked, and regardless of pnpm's symlinked/hoisted store layout.
 *
 * When vueda resolves to an external checkout, its source lives outside the consuming project, which Vite's
 * dev server will not serve unless the path is on `server.fs.allow`. In that case the fragment returns a
 * `server.fs.allow` listing the workspace root plus the linked vueda source realpath. The list mirrors Vite's
 * default (the workspace root) so it is safe to spread; but if you also declare your own `server` block,
 * spreading both will let the later one win and drop this allow-list. Merge instead: either wrap with
 * `mergeConfig(vuedaViteConfig(...), { server: { ... } })`, or inside your `server` block preserve
 * `fs.allow` (e.g. `fs: { allow: [...(vueda.server?.fs?.allow ?? []), ...yourEntries] }`).
 *
 * The returned `optimizeDeps` depends on how the project gets VUEDA. Vite's dev server pre-bundles the
 * dependencies that it finds under `node_modules`. When it finds a new one after the page has loaded, it bundles
 * again and reloads the page.
 *
 * - Installed, so that VUEDA's real path lies under a `node_modules` directory, as with a registry install or a
 *   packed tarball: VUEDA loads its views, widgets, and columns lazily, so Vite would
 *   find its modules one view at a time and reload the page on the first visit to each. The fragment adds `@vueda`
 *   and `@arrai-innovations/vueda` to `optimizeDeps.exclude`, and Vite serves VUEDA as separate modules. The
 *   fragment also adds each VUEDA runtime dependency that has a JavaScript entry to `optimizeDeps.include`, as
 *   `@arrai-innovations/vueda > <dependency>`. Vite then pre-bundles those dependencies at startup, including the
 *   CommonJS ones that a browser cannot load unbundled. `manageInstalledOptimizeDeps: false` turns this off.
 * - Linked from a source checkout: Vite serves VUEDA from the checkout, with hot module replacement. The fragment
 *   adds `@arrai-innovations/vueda` to `optimizeDeps.exclude`. When reactive-helpers is also linked, the fragment
 *   adds it to `optimizeDeps.include`, so that every import of it loads one module instance.
 *   `manageLinkedOptimizeDeps: false` turns this off.
 * - Absent from the project's `node_modules`: the fragment adds nothing for VUEDA.
 *
 * @param {object} [options] - Configuration options.
 * @param {string} [options.root] - The project root directory. Defaults to process.cwd().
 * @param {boolean} [options.enableDedupe] - Whether to de-duplicate shared peer dependencies. Defaults to true.
 * @param {boolean} [options.enableRuntimeAliases] - Whether to pin vue/pinia/vue-router to their bundler builds.
 *  Defaults to true.
 * @param {string[]} [options.excludeFromDedupe] - Peer dependency names to leave out of `resolve.dedupe`.
 * @param {string[]} [options.extraDedupe] - Additional package names to add to `resolve.dedupe`.
 * @param {object} [options.extraAliases] - Additional aliases to include. An alias here replaces the fragment's
 *   alias of the same name. The fragment sets `@` to the project's `src` directory. `ViewActionRouter` finds the
 *   project's view files in `@/views/vueda`, and these files replace VUEDA's views for built-in actions, custom
 *   actions, and transitions. Pass `@` to point it at another directory.
 * @param {boolean} [options.manageLinkedOptimizeDeps] - Manage dep pre-bundling for linked packages: pre-bundle
 *   linked reactive-helpers (single instance) and keep linked VUEDA as source. Defaults to true.
 * @param {boolean} [options.manageInstalledOptimizeDeps] - Whether to manage dependency pre-bundling for an
 *   installed VUEDA. When true, the fragment keeps VUEDA out of pre-bundling and pre-bundles VUEDA's runtime
 *   dependencies that have a JavaScript entry. Defaults to true.
 * @param {object} [options.optimizeDeps] - Vite optimizeDeps overrides (merged with the computed include/exclude).
 * @param {boolean} [options.debug] - Log the resolved wiring and dedupe strategy. Defaults to false.
 * @returns {import('vite').UserConfig} A partial Vite config fragment.
 */
export const vuedaViteConfig = (options = {}) => {
    const {
        root = process.cwd(),
        enableDedupe = true,
        enableRuntimeAliases = true,
        excludeFromDedupe = [],
        extraDedupe = [],
        extraAliases = {},
        manageLinkedOptimizeDeps = true,
        manageInstalledOptimizeDeps = true,
        optimizeDeps,
        debug = false,
    } = options;

    const topNodeModulesPath = path.resolve(root, "node_modules");
    const vuedaVersion = readVuedaPackageVersion();

    const vuedaWiring = classifyDependency(VUEDA_PACKAGE, root);
    const reactiveHelpersWiring = classifyDependency(REACTIVE_HELPERS_PACKAGE, root);

    // A linked vueda source checkout lives outside the consuming project, so Vite's dev server refuses to
    // serve its files (e.g. ColumnText.vue pulled through the `@vueda` alias) until its realpath is on
    // `server.fs.allow`. Include the workspace root too so this stays additive to Vite's default allow-list
    // rather than narrowing it. Registry/workspace installs resolve inside `node_modules` and need nothing.
    const vuedaSourceRealpath = vuedaWiring === "linked" ? linkedPackageRealpath(VUEDA_PACKAGE, root) : null;
    const server = vuedaSourceRealpath
        ? { fs: { allow: [...new Set([searchForWorkspaceRoot(root), vuedaSourceRealpath])] } }
        : undefined;

    // Build the dedupe set from the actual declared peers of vueda + reactive-helpers, plus the packages
    // themselves. vueda is consumed through the `@vueda` alias (a path), but bare imports of it are pinned
    // here too for completeness.
    const excludeSet = new Set(excludeFromDedupe);
    const dedupe = enableDedupe
        ? [
              ...new Set([
                  VUEDA_PACKAGE,
                  REACTIVE_HELPERS_PACKAGE,
                  ...collectPeerDependencies([
                      path.resolve(packageRoot, "../package.json"),
                      path.resolve(topNodeModulesPath, REACTIVE_HELPERS_PACKAGE, "package.json"),
                  ]),
                  ...extraDedupe,
              ]),
          ].filter((name) => !excludeSet.has(name))
        : [];

    const alias = {
        "@vueda": path.resolve(topNodeModulesPath, VUEDA_PACKAGE, "lib"),
        [REACTIVE_HELPERS_PACKAGE]: path.resolve(topNodeModulesPath, REACTIVE_HELPERS_PACKAGE),
        ...(enableRuntimeAliases
            ? {
                  vue: path.resolve(topNodeModulesPath, "vue/dist/vue.runtime.esm-bundler.js"),
                  // Package directories, not dist files: Vite resolves each entry through the package's
                  // `exports`. `pinia.esm-browser.js` is pinia's development build, with no
                  // `process.env.NODE_ENV` guards, so production bundles kept its dev-only code. vue-router
                  // renames its bundler build between releases, 4.6.0 ships no `vue-router.esm-bundler.js`,
                  // and later 4.6 releases keep that file only as a shim that logs a deprecation warning on
                  // every page load.
                  pinia: path.resolve(topNodeModulesPath, "pinia"),
                  "vue-router": path.resolve(topNodeModulesPath, "vue-router"),
              }
            : {}),
        "@": path.resolve(root, "src"),
        ...extraAliases,
    };

    // Keep linked packages as single module instances in dev. The two arrai packages need OPPOSITE treatment:
    //
    // reactive-helpers (include / pre-bundle): served as source, its bare-specifier entry (the form vueda
    //   imports) receives Vite's `?v=` dependency stamp while its own relative internal imports do not, so the
    //   same file loads under two URLs -> two module instances -> a split crud registry (handlers registered in
    //   one copy are invisible to the other: "Crud method ... is not implemented", missing crud target args).
    //   Pre-bundling collapses every import path into one optimized chunk -> one instance. Editing the linked
    //   source triggers a Vite re-optimize + reload rather than instant HMR (correct over fast).
    //
    // vueda (exclude / keep as source): consumed exclusively through the `@vueda` alias (a path, never a bare
    //   specifier), so it is already a single instance, and source-serving preserves instant HMR while
    //   customizing components.
    const linkedIncludes =
        manageLinkedOptimizeDeps && reactiveHelpersWiring === "linked" ? [REACTIVE_HELPERS_PACKAGE] : [];
    const linkedExcludes = manageLinkedOptimizeDeps && vuedaWiring === "linked" ? [VUEDA_PACKAGE] : [];

    // An installed vueda resolves under `node_modules`, so Vite would pre-bundle it. Its views, widgets, and
    // columns load through dynamic imports that the startup scan does not follow, so each first visit would find
    // new modules, bundle again, and reload the page. Serving vueda as separate modules avoids that. Its runtime
    // dependencies still need pre-bundling, and the nested `vueda > dep` form resolves them from vueda's own
    // directory, where pnpm puts them.
    const manageInstalled = manageInstalledOptimizeDeps && vuedaWiring === "installed";
    const installedIncludes = manageInstalled
        ? installedVuedaIncludes(fs.realpathSync(path.resolve(topNodeModulesPath, VUEDA_PACKAGE)))
        : [];
    const installedExcludes = manageInstalled ? ["@vueda", VUEDA_PACKAGE] : [];

    const include = [...new Set([...(optimizeDeps?.include || []), ...linkedIncludes, ...installedIncludes])];
    const exclude = [...new Set([...(optimizeDeps?.exclude || []), ...linkedExcludes, ...installedExcludes])];
    const mergedOptimizeDeps =
        optimizeDeps || include.length || exclude.length
            ? {
                  ...optimizeDeps,
                  ...(include.length ? { include } : {}),
                  ...(exclude.length ? { exclude } : {}),
              }
            : undefined;

    const define = vuedaVersion
        ? {
              __VUEDA_CLIENT_VERSION__: JSON.stringify(vuedaVersion),
          }
        : {};

    if (debug) {
        console.info(
            "[vueda] vite config:\n" +
                `  ${VUEDA_PACKAGE}: ${vuedaWiring}\n` +
                `  ${REACTIVE_HELPERS_PACKAGE}: ${reactiveHelpersWiring}\n` +
                `  resolve.dedupe (${dedupe.length}): ${dedupe.join(", ") || "(none)"}\n` +
                `  optimizeDeps.include: ${mergedOptimizeDeps?.include?.join(", ") || "(none)"}\n` +
                `  optimizeDeps.exclude: ${mergedOptimizeDeps?.exclude?.join(", ") || "(none)"}\n` +
                `  server.fs.allow: ${server?.fs?.allow?.join(", ") || "(default)"}`,
        );
    }

    return {
        define,
        resolve: {
            alias,
            ...(dedupe.length ? { dedupe } : {}),
        },
        ...(mergedOptimizeDeps ? { optimizeDeps: mergedOptimizeDeps } : {}),
        ...(server ? { server } : {}),
    };
};
