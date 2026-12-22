<script setup>
import "@vueda/theme/vueda-tailwind/form/FormValidationSummary.theme.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { getSentenceTitle } from "@vueda/utils/case.js";
import { RENDER_FAILURE_MESSAGE, VALIDATION_SUMMARY_ANCHOR } from "@vueda/utils/constants.js";
import { FormContextSymbol } from "@vueda/utils/symbols.js";
import { computed, inject } from "vue";

/**
 * Lists the field errors in the injected form context that no rendered field shows beside itself.
 *
 * `FormModel` renders the summary between the non-field errors and the non-field warnings, and `ActionForm` renders it
 * in the same place. A form that replaces `FormModel`'s `form-level-chores` slot can render it there.
 *
 * Each rendered field reports through `useField` whether the reader can see its own error messages. The summary
 * leaves out every error that `formContext.isErrorShownInPlace` reports as shown: an error under a field that shows
 * it, and the non-field errors that `FormMessage` shows. Every other error stays in the list. That covers a field
 * rendered with `hidden`, a field inside a collapsed inline field set, and a key that the form does not render at all.
 *
 * The list also names each field that failed to render (`formContext.state.renderFailures`), from the moment it fails.
 * Such a field shows no error messages of its own, so its save errors join its entry. While every entry is a render
 * failure with no save errors, the title and description say that the fields could not be shown, not that the save
 * failed, because the form still saves. When save errors and render failures appear together, the description also
 * says that the form submits the current value of a field that could not be shown.
 *
 * Each entry is `{ field, label, messages: string[], renderFailed: boolean }`. `label` is the label the rendered field
 * registered (`formContext.state.labels`), then the label of the field's render failure, then the `fieldDetails`
 * label, then the key split into words with its first letter capitalized. A render failure adds
 * `RENDER_FAILURE_MESSAGE` before the field's save errors in `messages`.
 *
 * While it shows, the summary renders a scroll anchor named `VALIDATION_SUMMARY_ANCHOR`, so a failed save can scroll
 * to it when no rendered field shows the first error. The default slot replaces the alert and keeps the anchor.
 */
const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    /**
     * Parent theme resolver, usually returned from `useTheme(...)`, for a parent that owns the `validation*` keys.
     * Without it, the summary resolves the `FormValidationSummary` entry.
     */
    theme: {
        type: Function,
        default: undefined,
    },
    /** Parent icon resolver, usually returned from `useIcons(...)`. Without it, the summary resolves its own. */
    icon: {
        type: Function,
        default: undefined,
    },
    /** Start of the alert title, before the count of fields, such as `Cannot save`. */
    heading: {
        type: String,
        default: "Cannot save",
    },
    /** Map of field name to field metadata (`{ label }`), used to label a field that registered no label. */
    fieldDetails: {
        type: Object,
        default: () => ({}),
    },
    /** QA hook prefix. The root, title, description, list, item, and field name append to it. */
    qa: {
        type: String,
        default: "form-validation-summary",
    },
});

/** @type {import("@vueda/use/useForm.js").FormContext|null} */
const formContext = inject(FormContextSymbol, null);
const ownTheme = useTheme("FormValidationSummary", props);
const ownIcon = useIcons("FormValidationSummary", props);
const theme = computed(() => props.theme ?? ownTheme);
const icon = computed(() => props.icon ?? ownIcon);
const iconEntry = computed(() => icon.value("triangleExclamation"));

const entries = computed(() => {
    const errors = formContext?.state?.errors || {};
    const labels = formContext?.state?.labels || {};
    const renderFailures = formContext?.state?.renderFailures || {};
    const getLabel = (field) =>
        labels[field] || renderFailures[field]?.label || props.fieldDetails?.[field]?.label || getSentenceTitle(field);
    const result = [];
    for (const [field, codes] of Object.entries(errors)) {
        if (!codes || typeof codes !== "object" || formContext.isErrorShownInPlace(field)) {
            continue;
        }
        const messages = Object.values(codes).filter(Boolean);
        if (messages.length === 0) {
            continue;
        }
        const renderFailed = !!renderFailures[field];
        result.push({
            field,
            label: getLabel(field),
            messages: renderFailed ? [RENDER_FAILURE_MESSAGE, ...messages] : messages,
            renderFailed,
        });
    }
    const listed = new Set(result.map((entry) => entry.field));
    for (const [field, failure] of Object.entries(renderFailures)) {
        if (!failure || listed.has(field)) {
            continue;
        }
        result.push({ field, label: getLabel(field), messages: [RENDER_FAILURE_MESSAGE], renderFailed: true });
    }
    return result;
});

const show = computed(
    () => !!(formContext?.state?.anyError || formContext?.state?.renderErrored) && entries.value.length > 0,
);
const count = computed(() => entries.value.length);
// True while the only entries are fields that failed to render, which do not stop a save.
const onlyRenderFailures = computed(() =>
    entries.value.every((entry) => entry.renderFailed && entry.messages.length === 1),
);
const title = computed(() => {
    const n = count.value;
    if (n === 0) {
        return props.heading;
    }
    if (onlyRenderFailures.value) {
        return `${n} ${n === 1 ? "field" : "fields"} could not be shown`;
    }
    return `${props.heading} — ${n} ${n === 1 ? "field needs" : "fields need"} attention`;
});
const RENDER_FAILURE_DESCRIPTION = "The form still submits the current value of a field that could not be shown.";
const description = computed(() => {
    if (onlyRenderFailures.value) {
        return RENDER_FAILURE_DESCRIPTION;
    }
    const saveErrors = "These errors are not shown beside a field. Resolve them, then try again.";
    // The reader cannot resolve a field that failed to render, so say what happens to it.
    return entries.value.some((entry) => entry.renderFailed)
        ? `${saveErrors} ${RENDER_FAILURE_DESCRIPTION}`
        : saveErrors;
});
</script>

<template>
    <template v-if="show">
        <!-- Scroll target for a failed save whose first error no rendered field shows. -->
        <a :name="VALIDATION_SUMMARY_ANCHOR" />
        <!-- @slot default Replace the alert; the anchor stays. Receives `entries` (each `{ field, label, messages, renderFailed }`), `count`, `title`, and `description`. -->
        <slot :entries="entries" :count="count" :title="title" :description="description">
            <div :class="theme('validation')" role="alert" data-tone="danger" :data-qa="qa">
                <div v-if="iconEntry" :class="theme('validationIcon')" aria-hidden="true">
                    <component :is="iconEntry.component" v-bind="iconEntry.props" aria-hidden="true" />
                </div>
                <div :class="theme('validationBody')">
                    <div :class="theme('validationTitle')" :data-qa="`${qa}-title`">
                        {{ title }}
                    </div>
                    <p :class="theme('validationDesc')" :data-qa="`${qa}-desc`">
                        {{ description }}
                    </p>
                    <ul :class="theme('validationList')" :data-qa="`${qa}-list`">
                        <li
                            v-for="entry in entries"
                            :key="entry.field"
                            :class="theme('validationListItem')"
                            :data-qa="`${qa}-item`"
                        >
                            <span :class="theme('validationField')" :data-qa="`${qa}-field`">
                                {{ entry.label }}
                            </span>
                            <span :class="theme('validationMsg')">
                                {{ entry.messages.join(" ") }}
                            </span>
                        </li>
                    </ul>
                </div>
            </div>
        </slot>
    </template>
</template>
