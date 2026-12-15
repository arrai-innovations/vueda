/**
 * JavaScript/TypeScript docs extraction via TypeDoc JSON output.
 */
import { Extractor } from "../core.js";
import { execFile } from "node:child_process";
import { mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);
// Run the TypeDoc CLI with this Node binary. Windows cannot spawn the `pnpm`
// command shim without a shell.
const typedocCli = path.join(
    path.dirname(createRequire(import.meta.url).resolve("typedoc/package.json")),
    "bin",
    "typedoc",
);

export class JavaScriptExtractor extends Extractor {
    async extract({
        outputPath,
        entryPoints = ["../client/lib"],
        entryPointStrategy = "expand",
        tsconfig = "typedoc.tsconfig.json",
        typedocConfig = "typedoc.json",
    } = {}) {
        if (!outputPath) {
            throw new Error("outputPath is required");
        }

        const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
        const resolvedOutput = path.isAbsolute(outputPath) ? outputPath : path.join(repoRoot, outputPath);

        await mkdir(path.dirname(resolvedOutput), { recursive: true });

        const args = [typedocCli];
        if (typedocConfig) {
            args.push("--options", typedocConfig);
        } else {
            args.push(
                "--entryPoints",
                ...entryPoints,
                "--entryPointStrategy",
                entryPointStrategy,
                "--tsconfig",
                tsconfig,
            );
        }
        args.push("--json", resolvedOutput);

        await execFileAsync(process.execPath, args, { cwd: path.join(repoRoot, "docs-tooling") });

        return {
            outputPath: resolvedOutput,
        };
    }
}
