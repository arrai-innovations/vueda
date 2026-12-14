<script setup>
import { useList } from "@arrai-innovations/reactive-helpers";
import Button from "@vueda/controls/button/Button.vue";
import LoadingSpinnerBlock from "@vueda/display/loading/LoadingSpinnerBlock.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import { useIsActive } from "@vueda/use/useIsActive.js";
import { useLookupContext } from "@vueda/use/useLookupContext.js";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { getSentenceTitle } from "@vueda/utils/case.js";
import { allPagePaginatedListCrudAdaptor } from "@vueda/utils/listCrud.js";
import { lookupValuesListParams } from "@vueda/utils/lookupValues.js";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import ModelActionForm from "@vueda/views/ModelActionForm.vue";
import isEmpty from "lodash-es/isEmpty.js";
import { computed, inject, reactive, toRef, useSlots } from "vue";
import { useRouter } from "vue-router";

/**
 * Shared body of ViewActivate and ViewDeactivate: loads the selected objects,
 * contributes the page title, teleports a "Go Back" action into the title action zone, and runs
 * the action through ModelActionForm with a PATCH request. Every attribute, such as `tone` or
 * `confirmText`, and every slot passes through to ModelActionForm. The wrapping view owns the
 * root element, its theme key, and the action's defaults.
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
    /** Django model name whose instances the action targets. */
    model: {
        type: String,
        required: true,
    },
    /**
     * Lookup value or array of lookup values naming the instances to act on: the value of the model's lookup field
     * (`lookupField` in model info).
     */
    pk: {
        type: [String, Array],
        required: true,
    },
    /** Action name sent to the server, such as `"activate"`. */
    action: {
        type: String,
        required: true,
    },
    /**
     * Page title override, contributed to the layout's PageTitle display. The default title is the action name split
     * into words, with its first letter capitalized, followed by the model's verbose name as written. When `pk` lists
     * more than one object, the default uses the verbose plural name. The default is empty until the verbose name is
     * known, so the layout shows a skeleton.
     */
    title: {
        type: String,
        default: undefined,
    },
});

const slots = useSlots();
const isActive = useIsActive();
const validAndActive = computed(
    () => !!(isActive.value && props.app && props.model && props.pk && modelConfig.loading === false),
);
const modelConfig = useModelConfig(toRef(props, "app"), toRef(props, "model"));

if (!inject(LookupContextSymbol, null)) {
    useLookupContext();
}

const instanceListProps = reactive({
    target: {
        app: toRef(props, "app"),
        model: toRef(props, "model"),
    },
    pkKey: computed(() => modelConfig.info?.pk ?? "id"),
    // The route's `pk` holds lookup values. For a model with a custom lookup field, the loaded rows carry the primary
    // keys that a bulk request sends.
    params: computed(() => lookupValuesListParams(modelConfig.info, Array.isArray(props.pk) ? props.pk : [props.pk])),
    intendToList: validAndActive,
});

const instanceList = useList({
    props: instanceListProps,
    handlers: {
        list: allPagePaginatedListCrudAdaptor,
    },
    keepOldPages: false,
    clearListOnListIntentTriggered: false,
});

// Empty until the model's verbose name is known, so PageTitle shows a skeleton instead of a
// guessed label.
const titleText = computed(() => {
    if (props.title?.length > 0) {
        return props.title;
    }
    const bulk = Array.isArray(props.pk) && props.pk.length > 1;
    const verboseName = bulk ? modelConfig.config?.verboseNamePlural : modelConfig.config?.verboseName;
    return verboseName ? `${getSentenceTitle(props.action)} ${verboseName}` : "";
});
// Contribute the page title to the layout's PageTitle display.
usePageTitle(() => ({ title: titleText.value }));

const router = useRouter();
const handleReturnClick = () => {
    router.back();
};
</script>

<template>
    <!-- The "Go Back" action teleports into the layout's PageTitle action zone. -->
    <page-actions>
        <slot label="Go Back" name="return-button" @click="handleReturnClick">
            <Button emphasis="outline" @click="handleReturnClick">Go Back</Button>
        </slot>
    </page-actions>
    <div v-if="!isEmpty(modelConfig.info)">
        <model-action-form
            :action="action"
            :app="app"
            :model="model"
            :objects="instanceList.state.objects"
            :pk="pk"
            :fetch-state="instanceList.state"
            :instance-list="instanceList"
            page
            v-bind="$attrs"
        >
            <template v-for="(_, slot) in slots" #[slot]="slotProps">
                <slot :name="slot" v-bind="slotProps || {}" />
            </template>
        </model-action-form>
    </div>
    <div v-else><loading-spinner-block /></div>
</template>
