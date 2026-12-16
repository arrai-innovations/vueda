// @vitest-environment node
import vue from "@vitejs/plugin-vue";
import { vuedaViteConfig } from "@vueda/vite.js";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createServer } from "vite";

const clientRoot = path.resolve(import.meta.dirname, "../../../");
const overridesSource = path.join(clientRoot, "lib/utils/projectViewOverrides.js");

/**
 * @param {string} fixtureRoot
 * @param {string|null} packagePath
 * @param {object} extraAliases
 * @returns {Promise<string>}
 */
const transformProjectViewList = async (fixtureRoot, packagePath, extraAliases = {}) => {
    const overridesPath = packagePath
        ? path.join(fixtureRoot, "node_modules", packagePath, "lib/utils/projectViewOverrides.js")
        : overridesSource;
    if (packagePath) {
        fs.mkdirSync(path.dirname(overridesPath), { recursive: true });
        fs.copyFileSync(overridesSource, overridesPath);
    }
    const vueda = vuedaViteConfig({
        root: fixtureRoot,
        enableDedupe: false,
        enableRuntimeAliases: false,
        extraAliases: { "@vueda": path.join(clientRoot, "lib"), ...extraAliases },
    });
    const server = await createServer({
        root: fixtureRoot,
        configFile: false,
        plugins: [vue()],
        ...vueda,
        optimizeDeps: { noDiscovery: true },
        server: { fs: { allow: [clientRoot] }, middlewareMode: true },
    });
    try {
        return (await server.transformRequest(`/@fs${overridesPath}`)).code;
    } finally {
        await server.close();
    }
};

/**
 * @param {string} viewsDir
 * @returns {void}
 */
const writeProjectView = (viewsDir) => {
    fs.mkdirSync(viewsDir, { recursive: true });
    fs.writeFileSync(
        path.join(viewsDir, "ViewActionCatalogInventoryrecordReplenish.vue"),
        "<template>Custom action</template>",
    );
};

describe("lib/vite.js", () => {
    let fixtureRoot;

    afterEach(() => {
        if (fixtureRoot) {
            fs.rmSync(fixtureRoot, { recursive: true, force: true });
            fixtureRoot = undefined;
        }
    });

    it.each([
        ["registry-style path", ".pnpm/@arrai-innovations+vueda@3.0.0/node_modules/@arrai-innovations/vueda"],
        ["file-style path", ".pnpm/@arrai-innovations+vueda@file+client/node_modules/@arrai-innovations/vueda"],
        ["direct checkout source", null],
    ])("lists the project's src/views/vueda files from a %s through the default @ alias", async (_, packagePath) => {
        fixtureRoot = fs.mkdtempSync(path.join(clientRoot, ".project-views-vite-"));
        writeProjectView(path.join(fixtureRoot, "src/views/vueda"));
        const code = await transformProjectViewList(fixtureRoot, packagePath);
        expect(code).toContain('import("/src/views/vueda/ViewActionCatalogInventoryrecordReplenish.vue")');
    });

    it("does not list an ordinary page directly in src/views", async () => {
        fixtureRoot = fs.mkdtempSync(path.join(clientRoot, ".project-views-vite-"));
        writeProjectView(path.join(fixtureRoot, "src/views"));
        const code = await transformProjectViewList(fixtureRoot, null);
        expect(code).not.toContain("ViewActionCatalogInventoryrecordReplenish.vue");
    });

    it("lists the project's view files from the directory that the project's @ alias names", async () => {
        fixtureRoot = fs.mkdtempSync(path.join(clientRoot, ".project-views-vite-"));
        writeProjectView(path.join(fixtureRoot, "main/views/vueda"));
        const code = await transformProjectViewList(fixtureRoot, null, { "@": path.join(fixtureRoot, "main") });
        expect(code).toContain('import("/main/views/vueda/ViewActionCatalogInventoryrecordReplenish.vue")');
    });

    it("lists no files for a project without a views directory", async () => {
        fixtureRoot = fs.mkdtempSync(path.join(clientRoot, ".project-views-vite-"));
        const code = await transformProjectViewList(fixtureRoot, null);
        expect(code).toContain("Object.assign({})");
    });

    it.each(["vue-router", "pinia"])("resolves the %s alias to the package's import entry", async (packageName) => {
        const packageDir = fs.realpathSync(path.join(clientRoot, "node_modules", packageName));
        const packageJson = JSON.parse(fs.readFileSync(path.join(packageDir, "package.json"), "utf-8"));
        const vueda = vuedaViteConfig({ root: clientRoot, enableDedupe: false });
        const server = await createServer({
            root: clientRoot,
            configFile: false,
            ...vueda,
            optimizeDeps: { noDiscovery: true },
            server: { middlewareMode: true },
        });
        try {
            const resolved = await server.pluginContainer.resolveId(packageName);
            expect(resolved.id).toBe(path.join(packageDir, packageJson.exports["."].import));
        } finally {
            await server.close();
        }
    });

    it("sets @ to the project's src directory", () => {
        const config = vuedaViteConfig({ root: "/project", enableDedupe: false });
        expect(config.resolve.alias["@"]).toBe(path.resolve("/project", "src"));
    });

    it("lets the project's @ alias replace the default", () => {
        const config = vuedaViteConfig({
            root: "/project",
            enableDedupe: false,
            extraAliases: { "@": "/project/main" },
        });
        expect(config.resolve.alias["@"]).toBe("/project/main");
    });
});

describe("vuedaViteConfig optimizeDeps", () => {
    const VUEDA = "@arrai-innovations/vueda";
    const HELPERS = "@arrai-innovations/reactive-helpers";
    const tempDirs = [];

    const makeTempDir = () => {
        const dir = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "vueda-vite-optimize-")));
        tempDirs.push(dir);
        return dir;
    };

    /**
     * @param {string} dir
     * @param {object} manifest
     * @param {{[file: string]: string}} [files]
     */
    const writePackage = (dir, manifest, files = {}) => {
        fs.mkdirSync(dir, { recursive: true });
        fs.writeFileSync(path.join(dir, "package.json"), JSON.stringify(manifest));
        for (const [file, contents] of Object.entries(files)) {
            fs.mkdirSync(path.dirname(path.join(dir, file)), { recursive: true });
            fs.writeFileSync(path.join(dir, file), contents);
        }
    };

    const link = (target, linkPath) => {
        fs.mkdirSync(path.dirname(linkPath), { recursive: true });
        fs.symlinkSync(target, linkPath, "junction");
    };

    /**
     * Lay out VUEDA the way pnpm installs it from a registry: the package and its dependencies sit side by side
     * in one `.pnpm` directory, and the project's `node_modules` holds a symlink to the package.
     *
     * @param {string} root
     * @param {object} options
     * @param {{[file: string]: string}} options.lib - VUEDA's source files, relative to its `lib` directory.
     * @param {{[name: string]: {manifest: object, files?: object}|null}} [options.dependencies] - VUEDA's
     *   dependencies. A null value leaves the dependency uninstalled.
     * @param {string[]} [options.peers] - The names in VUEDA's `peerDependencies`.
     */
    const installVuedaWithPnpm = (root, { lib, dependencies = {}, peers = [] }) => {
        const storeModules = path.join(root, "node_modules/.pnpm/@arrai-innovations+vueda@3.0.0/node_modules");
        const vuedaDir = path.join(storeModules, VUEDA);
        writePackage(
            vuedaDir,
            {
                name: VUEDA,
                version: "3.0.0",
                dependencies: Object.fromEntries(Object.keys(dependencies).map((name) => [name, "*"])),
                peerDependencies: Object.fromEntries(peers.map((name) => [name, "*"])),
            },
            Object.fromEntries(Object.entries(lib).map(([file, source]) => [`lib/${file}`, source])),
        );
        for (const [name, dependency] of Object.entries(dependencies)) {
            if (dependency) {
                writePackage(path.join(storeModules, name), { name, ...dependency.manifest }, dependency.files);
            }
        }
        link(vuedaDir, path.join(root, "node_modules", VUEDA));
    };

    /**
     * Install a peer in the project's own `node_modules`.
     *
     * @param {string} root
     * @param {string} name
     * @param {object} manifest
     * @param {{[file: string]: string}} [files]
     */
    const installPeer = (root, name, manifest, files) => {
        writePackage(path.join(root, "node_modules", name), { name, ...manifest }, files);
    };

    const pluralize = { manifest: { main: "pluralize.js" }, files: { "pluralize.js": "" } };

    const config = (root, options = {}) =>
        vuedaViteConfig({ root, enableDedupe: false, enableRuntimeAliases: false, ...options });

    afterEach(() => {
        for (const dir of tempDirs.splice(0)) {
            fs.rmSync(dir, { recursive: true, force: true });
        }
    });

    it("keeps an installed VUEDA out of pre-bundling and pre-bundles the dependencies that it imports", () => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, {
            lib: {
                "utils/a.js": 'import pluralize from "pluralize";\nimport gt from "semver/functions/gt.js";',
                "views/View.vue": '<script setup>\nimport { Root } from "reka-ui";\n</script>',
            },
            dependencies: {
                pluralize,
                "reka-ui": { manifest: { exports: { ".": { types: "./index.d.ts", import: "./index.js" } } } },
                semver: { manifest: { main: "index.js" }, files: { "index.js": "", "functions/gt.js": "" } },
                unused: pluralize,
            },
        });
        expect(config(root).optimizeDeps).toEqual({
            include: [`${VUEDA} > pluralize`, `${VUEDA} > reka-ui`, `${VUEDA} > semver/functions/gt.js`],
            exclude: ["@vueda", VUEDA],
        });
    });

    it("pre-bundles the peer imports of an installed VUEDA from the project", () => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, {
            lib: {
                "utils/a.js": [
                    'import omit from "lodash-es/omit.js";',
                    'export { DateTime } from "luxon";',
                    'const load = () => import("vue-draggable-next");',
                    'import "@arrai-innovations/vue-sonner/style.css";',
                    'import { icon } from "@fortawesome/free-solid-svg-icons";',
                ].join("\n"),
            },
            peers: [
                "lodash-es",
                "luxon",
                "vue-draggable-next",
                "@arrai-innovations/vue-sonner",
                "@fortawesome/free-solid-svg-icons",
            ],
        });
        installPeer(root, "lodash-es", { module: "lodash.js" }, { "lodash.js": "", "omit.js": "" });
        installPeer(root, "luxon", { exports: { ".": { import: "./src/luxon.js" } } });
        installPeer(root, "vue-draggable-next", { module: "./dist/index.mjs" }, { "dist/index.mjs": "" });
        installPeer(root, "@arrai-innovations/vue-sonner", { main: "index.js" }, { "index.js": "", "style.css": "" });
        expect(config(root).optimizeDeps.include).toEqual(["lodash-es/omit.js", "luxon", "vue-draggable-next"]);
    });

    it("skips a peer that the project links from outside node_modules", () => {
        const root = makeTempDir();
        const checkouts = makeTempDir();
        installVuedaWithPnpm(root, { lib: { "a.js": 'import { DateTime } from "luxon";' }, peers: ["luxon"] });
        writePackage(path.join(checkouts, "luxon"), { name: "luxon", main: "luxon.js" }, { "luxon.js": "" });
        link(path.join(checkouts, "luxon"), path.join(root, "node_modules/luxon"));
        expect(config(root).optimizeDeps.include).toBeUndefined();
    });

    it("ignores imports in comments, relative imports, VUEDA aliases, and packages that VUEDA does not declare", () => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, {
            lib: {
                "a.js": [
                    "/** @type {import('semver').SemVer} */",
                    '// import pluralize from "pluralize";',
                    'import { b } from "./b.js";',
                    'import { c } from "@vueda/utils/c.js";',
                    'import fs from "fs";',
                    'const url = "https://example.com"; import "reka-ui";',
                ].join("\n"),
            },
            dependencies: {
                pluralize,
                semver: { manifest: { main: "index.js" }, files: { "index.js": "" } },
                "reka-ui": { manifest: { main: "index.js" }, files: { "index.js": "" } },
            },
        });
        expect(config(root).optimizeDeps.include).toEqual([`${VUEDA} > reka-ui`]);
    });

    it("finds the dependencies of a VUEDA installed in a flat node_modules", () => {
        const root = makeTempDir();
        writePackage(
            path.join(root, "node_modules", VUEDA),
            { name: VUEDA, dependencies: { semver: "*" } },
            { "lib/a.js": 'import semver from "semver";' },
        );
        writePackage(path.join(root, "node_modules/semver"), { name: "semver", main: "index.js" }, { "index.js": "" });
        expect(config(root).optimizeDeps.include).toEqual([`${VUEDA} > semver`]);
    });

    it.each([
        ["an exports string to a .js file", { exports: "./main.js" }, {}, true],
        ["an exports subpath map with an import condition", { exports: { ".": { import: "./a.mjs" } } }, {}, true],
        ["an exports conditions object", { exports: { require: "./a.cjs", default: "./a.js" } }, {}, true],
        ["an exports array of fallbacks", { exports: [{ browser: "./a.js" }] }, {}, true],
        [
            "an exports entry under a browser condition nested in another",
            { exports: { ".": { development: { import: "./a.js" } } } },
            {},
            true,
        ],
        [
            "an exports entry that is only CSS",
            { exports: { ".": { style: "./a.css", default: "./a.css" } } },
            {},
            false,
        ],
        ["an exports entry with only a types condition", { exports: { ".": { types: "./a.d.ts" } } }, {}, false],
        ["exports with no . entry", { exports: { "./prefix": "./prefix.js" } }, {}, false],
        ["a module field", { module: "./esm/index.mjs" }, { "esm/index.mjs": "" }, true],
        ["a browser field string", { browser: "./browser.js" }, { "browser.js": "" }, true],
        ["a main field to a .js file that does not exist", { main: "./gone.js" }, {}, false],
        ["a main field to a CSS file", { main: "./dist/style.css" }, {}, false],
        ["a main field without an extension", { main: "lib/index" }, { "lib/index.js": "" }, true],
        ["a main field to a directory", { main: "lib" }, { "lib/index.js": "" }, true],
        ["a main field without an extension that names no file", { main: "lib/missing" }, {}, false],
        ["no entry fields and an index.js", {}, { "index.js": "" }, true],
        ["no entry fields and no index.js", {}, {}, false],
    ])("decides from %s whether to pre-bundle a bare import", (_, manifest, files, included) => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, {
            lib: { "a.js": 'import dep from "dep";' },
            dependencies: { dep: { manifest, files } },
        });
        const { include } = config(root).optimizeDeps;
        if (included) {
            expect(include).toEqual([`${VUEDA} > dep`]);
        } else {
            expect(include).toBeUndefined();
        }
    });

    it.each([
        ["an exact exports key", "dep/date", { exports: { "./date": { import: "./dist/date.js" } } }, {}, true],
        ["an exports pattern", "dep/fp/omit", { exports: { "./fp/*": "./dist/fp/*.js" } }, {}, true],
        ["an exports pattern to CSS", "dep/themes/dark", { exports: { "./themes/*": "./themes/*.css" } }, {}, false],
        [
            "a file that exports does not map",
            "dep/use/a.js",
            { exports: { ".": "./index.js" } },
            { "use/a.js": "" },
            true,
        ],
        ["a file without exports", "dep/functions/gt.js", {}, { "functions/gt.js": "" }, true],
        ["a CSS file", "dep/style.css", {}, { "style.css": "" }, false],
        ["a missing file", "dep/gone.js", {}, {}, false],
    ])("decides from %s whether to pre-bundle a deep import", (_, specifier, manifest, files, included) => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, {
            lib: { "a.js": `import x from "${specifier}";` },
            dependencies: { dep: { manifest, files } },
        });
        const { include } = config(root).optimizeDeps;
        if (included) {
            expect(include).toEqual([`${VUEDA} > ${specifier}`]);
        } else {
            expect(include).toBeUndefined();
        }
    });

    it("skips an import whose package does not resolve, such as an optional peer that the project lacks", () => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, {
            lib: { "a.js": 'import "missing";\nimport "@fortawesome/vue-fontawesome";\nimport "pluralize";' },
            dependencies: { missing: null, pluralize },
            peers: ["@fortawesome/vue-fontawesome"],
        });
        expect(config(root).optimizeDeps.include).toEqual([`${VUEDA} > pluralize`]);
    });

    it("merges the caller's include and exclude with the computed lists", () => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, { lib: { "a.js": 'import "pluralize";' }, dependencies: { pluralize } });
        const { optimizeDeps } = config(root, {
            optimizeDeps: { include: ["luxon"], exclude: ["some-lib", VUEDA], force: true },
        });
        expect(optimizeDeps).toEqual({
            include: ["luxon", `${VUEDA} > pluralize`],
            exclude: ["some-lib", VUEDA, "@vueda"],
            force: true,
        });
    });

    it("leaves pre-bundling of an installed VUEDA to Vite when manageInstalledOptimizeDeps is false", () => {
        const root = makeTempDir();
        installVuedaWithPnpm(root, { lib: { "a.js": 'import "pluralize";' }, dependencies: { pluralize } });
        expect(config(root, { manageInstalledOptimizeDeps: false }).optimizeDeps).toBeUndefined();
    });

    it("excludes a linked VUEDA and pre-bundles a linked reactive-helpers", () => {
        const root = makeTempDir();
        const checkouts = makeTempDir();
        writePackage(
            path.join(checkouts, "vueda"),
            { name: VUEDA, dependencies: { pluralize: "*" } },
            { "lib/a.js": 'import "pluralize";' },
        );
        writePackage(
            path.join(checkouts, "vueda/node_modules/pluralize"),
            { name: "pluralize", main: "p.js" },
            { "p.js": "" },
        );
        writePackage(path.join(checkouts, "reactive-helpers"), { name: HELPERS });
        link(path.join(checkouts, "vueda"), path.join(root, "node_modules", VUEDA));
        link(path.join(checkouts, "reactive-helpers"), path.join(root, "node_modules", HELPERS));
        expect(config(root).optimizeDeps).toEqual({ include: [HELPERS], exclude: [VUEDA] });
        expect(config(root, { manageInstalledOptimizeDeps: false }).optimizeDeps).toEqual({
            include: [HELPERS],
            exclude: [VUEDA],
        });
    });

    it("returns no optimizeDeps when the project's node_modules has no VUEDA", () => {
        const root = makeTempDir();
        expect(config(root).optimizeDeps).toBeUndefined();
    });
});
