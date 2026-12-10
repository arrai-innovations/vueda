<script setup>
import Button from "@vueda/controls/button/Button.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import "@vueda/theme/vueda-tailwind/views/ViewAction.theme.js";
import { useForm } from "@vueda/use/useForm.js";
import { useLookupContext } from "@vueda/use/useLookupContext.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { getSentenceTitle } from "@vueda/utils/case.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import ModelActionForm from "@vueda/views/ModelActionForm.vue";
import omit from "lodash-es/omit.js";
import { computed, inject, toRef, useSlots, watch } from "vue";
import { useRouter } from "vue-router";

/**
 * Full-page view for executing a model action. Renders a page title with a "Go Back" button and embeds a
 * ModelActionForm for the specified app, model, and action. Accepts an optional primary key and initial form
 * values to pre-populate the form.
 */

defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    /** Django app label that owns the model. */
    app: {
        type: String,
        required: true,
    },
    /** Django model name the action belongs to. */
    model: {
        type: String,
        required: true,
    },
    /**
     * Lookup value(s) of the object(s) to act on: the value of the model's lookup field (`lookupField` in model info).
     * Pass an array for multi-object actions.
     */
    pk: {
        type: [String, Number, Array],
        default: undefined,
    },
    /** Name of the action to execute. */
    action: {
        type: String,
        required: true,
    },
    /**
     * Page title override. The default title is the action name split into words, with its first letter capitalized,
     * followed by the model's verbose name as written, such as "Partial update purchase order". When `pk` lists more
     * than one object, the default uses the verbose plural name. The default is empty until the verbose name is known,
     * so the layout shows a skeleton.
     */
    title: {
        type: String,
        default: undefined,
    },
    /** Initial field values pre-populated into the action form. */
    initialFormValues: {
        type: Object,
        default: undefined,
    },
    ...THEME_OVERRIDE_PROPS,
});
if (!inject(LookupContextSymbol, null)) {
    useLookupContext();
}
const slots = useSlots();
const modelConfig = useModelConfig(toRef(props, "app"), toRef(props, "model"));
// Empty until the model's verbose name is known, so PageTitle shows a skeleton instead of a
// guessed label.
const actionTitleText = computed(() => {
    if (props.title?.length > 0) {
        return props.title;
    }
    const bulk = Array.isArray(props.pk) && props.pk.length > 1;
    const verboseName = bulk ? modelConfig.config?.verboseNamePlural : modelConfig.config?.verboseName;
    return verboseName ? `${getSentenceTitle(props.action)} ${verboseName}` : "";
});
// Contribute the page title to the layout's PageTitle display.
usePageTitle(() => ({ title: actionTitleText.value }));
const router = useRouter();
const initialValues = computed(() => {
    if (props.initialFormValues) {
        return props.initialFormValues;
    }
    const initialValues = {};
    if (Array.isArray(props.pk)) {
        props.pk.forEach((pk) => {
            initialValues[pk] = null;
        });
    } else if (props.pk) {
        initialValues[props.pk] = null;
    }
    return initialValues;
});
const formContext = useForm({
    initialValues,
});

watch(
    () => JSON.stringify([props.app, props.model, props.action, props.pk]),
    () => {
        formContext.reset();
    },
);

const handleReturnClick = () => {
    router.back();
};
const theme = useTheme("ViewAction", props);
</script>

<template>
    <div :class="theme('root')" :style="theme.hideStyle?.value" v-bind="$attrs" data-qa="view-action-root">
        <!-- Page actions teleport into the layout's PageTitle action zone. -->
        <page-actions>
            <slot label="Go Back" name="return-button" @click="handleReturnClick">
                <Button emphasis="outline" @click="handleReturnClick">Go Back</Button>
            </slot>
        </page-actions>
        <slot :action="action" :app="app" :form-context="formContext" :model="model" :pk="pk">
            <model-action-form
                :action="action"
                :app="app"
                :model="model"
                :pk="pk"
                page
                v-bind="omit($attrs, ['class'])"
            >
                <template v-for="(_, slot) in omit(slots, ['before-list'])" #[slot]="slotProps">
                    <slot :name="slot" v-bind="slotProps || {}" />
                </template>
            </model-action-form>
        </slot>
    </div>
</template>
