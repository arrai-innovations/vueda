/**
 * @module theme/vueda-tailwind/registry
 * @description Registers Tailwind conflict rules before any built-in defaults.
 * A merger that the application registers with `setClassMerger` takes precedence.
 * Every component theme uses this entry point, including themes loaded through
 * a family import or a lazy route. Core and other themes do not import it.
 */
import { mergeClasses } from "./classMerger.js";
import { setDefaultClassMerger } from "@vueda/use/themeRegistry.js";

setDefaultClassMerger(mergeClasses);

export { patchTheme } from "@vueda/use/themeRegistry.js";
