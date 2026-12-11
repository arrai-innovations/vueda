<script setup>
import DiagnosticStrip from "@vueda/display/system-message/DiagnosticStrip.vue";
import SystemMessageCard from "@vueda/display/system-message/SystemMessageCard.vue";
import "@vueda/theme/vueda-tailwind/views/ViewProjectViewNameError.theme.js";
import { ICON_OVERRIDE_PROPS, useIconsOverride } from "@vueda/use/useIcons.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { computed, toRef } from "vue";
import { useRoute } from "vue-router";

/**
 * Development error view that {@api vue:component:ViewActionRouter} renders in place of every route while a file in
 * the project's `@/views/vueda/` directory has a name that the router will never look up. It lists each failing
 * file, the problem, and the file names that would match. Production builds never render it.
 */
defineOptions({ inheritAttrs: false });

const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    /**
     * The failing files, as `checkProjectViewNames` in `utils/projectViewOverrides.js` returns them.
     *
     * @type {import("@vueda/utils/projectViewOverrides.js").ProjectViewNameFailure[]}
     */
    failures: { type: Array, required: true },
});

const route = useRoute();
const theme = useTheme("ViewProjectViewNameError", props);
useIconsOverride(toRef(props, "iconOverride"));

const matchesLabel = (failure) =>
    failure.problem === "ambiguous" ? "Models whose routes match" : "File names that would match";

const diagnosticRows = computed(() => [{ label: "route", value: route?.fullPath || "" }]);
</script>

<template>
    <div :class="theme('root')" :style="theme.hideStyle?.value" data-qa="view-project-view-name-error-root">
        <system-message-card
            tone="danger"
            icon-name="warning"
            :icon-override="props.iconOverride"
            data-qa="view-project-view-name-error-card"
        >
            <template #crest-eyebrow>Development check</template>
            <template #crest-kind>Project view file names</template>
            <template #crest-code>{{ failures.length }}</template>

            <p :class="theme('blurb')" data-qa="view-project-view-name-error-blurb">
                Every file in src/views/vueda/ replaces a VUEDA view. The router will never use the files below. Rename
                each file, or move a page that does not replace a VUEDA view to src/views/.
            </p>

            <ul :class="theme('list')" data-qa="view-project-view-name-error-list">
                <li
                    v-for="failure in failures"
                    :key="failure.fileName"
                    :class="theme('item')"
                    data-qa="view-project-view-name-error-item"
                >
                    <code :class="theme('fileName')" data-qa="view-project-view-name-error-file">{{
                        failure.fileName
                    }}</code>
                    <p :class="theme('message')">{{ failure.message }}</p>
                    <template v-if="failure.matches.length">
                        <span :class="theme('matchesLabel')">{{ matchesLabel(failure) }}</span>
                        <ul :class="theme('matches')">
                            <li
                                v-for="match in failure.matches"
                                :key="match"
                                :class="theme('match')"
                                data-qa="view-project-view-name-error-match"
                            >
                                {{ match }}
                            </li>
                        </ul>
                    </template>
                </li>
            </ul>

            <diagnostic-strip :rows="diagnosticRows" data-qa="view-project-view-name-error-diagnostics" />
        </system-message-card>
    </div>
</template>
