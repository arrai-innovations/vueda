import strip from "@rollup/plugin-strip";
import tailwindcss from "@tailwindcss/vite";
import Vue from "@vitejs/plugin-vue";
import fs from "fs";
import { URL, fileURLToPath } from "url";
import { defineConfig } from "vite";
import circleDependency from "vite-plugin-circular-dependency";

export default () => {
    let https;
    if (fs.existsSync("/etc/pki/tls/private/arrai.com.key")) {
        https = {
            key: fs.readFileSync("/etc/pki/tls/private/arrai.com.key"),
            cert: fs.readFileSync("/etc/pki/tls/certs/arrai.com.crt"),
        };
    }
    return defineConfig({
        plugins: [tailwindcss(), Vue(), circleDependency({})],
        build: {
            rollupOptions: {
                plugins: [
                    strip({
                        // Remove attributes with the "data-qa" prefix
                        pattern: /data-qa-.*/g,
                    }),
                ],
            },
        },
        server: {
            host: true,
            port: 8880,
            strictPort: true,
            https,
        },
        preview: {
            host: true,
            port: 8880,
            strictPort: true,
            https,
        },
        resolve: {
            alias: {
                "@vueda": fileURLToPath(new URL("./lib/", import.meta.url)),
                "@tests": fileURLToPath(new URL("./tests", import.meta.url)),
                // ViewActionRouter lists project views through `@/views/vueda`. This package has no project views.
                "@": fileURLToPath(new URL("./src", import.meta.url)),
            },
        },
    });
};
