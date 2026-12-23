/**
 * @module theme/vueda-tailwind/widgets/WidgetHtmlLinkPanel.theme
 *
 * Per-component theme registration for WidgetHtmlLinkPanel. Imported as a side effect by
 * WidgetHtmlLinkPanel.vue.
 */
import { patchTheme } from "@vueda/theme/vueda-tailwind/registry.js";

patchTheme({
    /**
     * The address row that opens below the {@api theme-key:WidgetHtml.toolbar} for its Link item.
     */
    WidgetHtmlLinkPanel: {
        /** The row continues the toolbar's muted strip and bottom divider. */
        root: {
            class: ["flex flex-row flex-wrap items-center gap-1.5", "border-b-hairline bg-muted/50 p-1.5"],
        },
        /** The address input takes the width that the buttons leave. */
        input: {
            class: ["h-vueda-control-sm w-auto min-w-40 flex-1"],
        },
        /** The error message sits on its own line below the input. */
        error: {
            class: ["basis-full text-xs text-destructive"],
        },
    },
});
