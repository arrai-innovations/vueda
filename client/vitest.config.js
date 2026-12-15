import viteConfig from "./vite.config.js";
import { configDefaults, defineConfig, mergeConfig } from "vitest/config";

export default defineConfig((configEnv) => {
    const testViteConfig = viteConfig(configEnv);
    // Unit tests need Vue SFC transforms, but not Tailwind generation or the
    // Rollup-only circular dependency check from the development/build config.
    testViteConfig.plugins = testViteConfig.plugins.flat().filter((plugin) => plugin?.name === "vite:vue");

    return mergeConfig(
        testViteConfig,
        defineConfig({
            test: {
                testTimeout: 60000,
                watch: false,
                globals: true,
                environment: "jsdom",
                // vitest.browser.config.js runs these in a real browser.
                exclude: [...configDefaults.exclude, "tests/browser/**"],
                // vmThreads builds the jsdom environment once per worker and
                // still runs each spec file in its own VM context. The default
                // pool builds jsdom again for every file, which took about half
                // of the suite's run time. Specs must not replace the global
                // window or document, because a VM context makes them
                // read-only. Spy on their methods instead.
                pool: "vmThreads",
                // A VM context leaks memory, so Vitest restarts a worker
                // whose memory use passes this limit. The default limit is
                // total memory divided by the worker count, so the workers
                // can fill all of a CI container's memory before any of them
                // restarts.
                vmMemoryLimit: "512MiB",
                coverage: {
                    reportOnFailure: true,
                    provider: "istanbul",
                    all: true,
                    include: ["lib/**/*.js", "lib/**/*.ts", "lib/**/*.vue"],
                    exclude: [
                        "lib/theme", // mostly static configuration, even though contained in .js files
                        "lib/utils/dev.js", // only used in dev mode, basically a no-op
                        "lib/utils/fieldMappings.js", // static configuration
                    ],
                    reporter: ["text", "json-summary", "html", "lcov"],
                },
                setupFiles: ["tests/unit/vitest-setup.js"],
            },
        }),
    );
});
