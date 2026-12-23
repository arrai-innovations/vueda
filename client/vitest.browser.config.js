import viteConfig from "./vite.config.js";
import { playwright } from "@vitest/browser-playwright";
import { defineConfig, mergeConfig } from "vitest/config";

// Browser tests check layout that jsdom cannot compute, such as element sizes and overlap. They run
// in headless Chromium through Playwright, with the theme's real Tailwind stylesheet.
export default defineConfig((configEnv) => {
    const testViteConfig = viteConfig(configEnv);
    // Keep the Tailwind plugin so the theme classes produce real CSS. Drop the Rollup-only circular
    // dependency check.
    testViteConfig.plugins = testViteConfig.plugins
        .flat()
        .filter((plugin) => plugin?.name === "vite:vue" || plugin?.name?.startsWith("@tailwindcss/vite"));

    return mergeConfig(
        testViteConfig,
        defineConfig({
            // Specs that mount a whole view use the docs fixtures, which resolve these from docs/. One copy of each
            // keeps the fixtures and the view in one app.
            resolve: { dedupe: ["vue", "pinia", "vue-router"] },
            test: {
                watch: false,
                globals: true,
                include: ["tests/browser/**/*.spec.js"],
                setupFiles: ["tests/browser/vitest-setup.js"],
                browser: {
                    enabled: true,
                    headless: true,
                    provider: playwright(),
                    instances: [{ browser: "chromium" }],
                    viewport: { width: 1280, height: 800 },
                },
            },
        }),
    );
});
