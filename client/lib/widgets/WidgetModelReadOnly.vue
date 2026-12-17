<script setup>
import { storeModelChoices } from "@vueda/stores/storeModelChoices.js";
import { storeUser } from "@vueda/stores/storeUser.js";
import { useIsActive } from "@vueda/use/useIsActive.js";
import { AuthScopeInvalidatedError } from "@vueda/utils/errors.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import WidgetReadOnly from "@vueda/widgets/WidgetReadOnly.vue";
import omit from "lodash-es/omit.js";
import { computed, inject, ref, unref, useAttrs, watch } from "vue";

/**
 * Read-only presentation for a relation field, which edits with {@link WidgetCombobox}. The type
 * mappings of primary key, slug, and to-many relations select it as the field's read-only widget. Wraps
 * {@link WidgetReadOnly}, so the row keeps its label association and theme slots.
 *
 * The label comes from the field choices endpoint, which also supplies the options of `WidgetCombobox` on a form, so
 * it matches the label that the combobox shows for the same value. The related model needs no
 * viewset, and the value can be any key that the choices endpoint uses, such as a `slug_field`.
 * A to-many value shows one label for each related row, separated by commas.
 *
 * With `opensRelatedRow`, each label links to the read view of its related row. The form passes the value that
 * model info reports for the field. The value then supplies the link, so the widget sends no request to the
 * related model's routes. A value without a label does not link.
 *
 * When the field's complete option list is already loaded, the label comes from that list.
 * Otherwise `storeModelChoices.fetchChoiceLabels` fetches it. That request is shared with other
 * widgets that show values of the same field. A label that the store already holds shows while
 * the request runs. A value with no matching option shows the raw value.
 *
 * The form passes `fieldApp`, `fieldModel`, and `fieldName` for a field with `choices: true`, and for a relation
 * that the server marks read-only and reports with `labelsFromChoices: true`. A field that sends
 * `displayChoices` gets none of them. Without the three props, this widget passes the display props to
 * `WidgetReadOnly` unchanged, so such a field renders as it does with `WidgetReadOnly`. It does the same for an
 * expanded value, which holds the related objects themselves.
 *
 * With `relatedModelRoutes`, `WidgetReadOnly` loads the label from the related model's routes and links to the
 * row. `WidgetCombobox` reads the same routes with that prop, so a form and a read view show the same label. The
 * prop works only for a primary key relation, because those routes find a row by its primary key.
 *
 * With `foreignKeyObj`, `WidgetReadOnly` takes the label and the link from that object.
 */
defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    /** Django app label for the model whose choices supply the label. */
    fieldApp: {
        type: String,
        default: undefined,
    },
    /** Django model name used to resolve the choices endpoint. */
    fieldModel: {
        type: String,
        default: undefined,
    },
    /** Field name on the model whose choices supply the label. */
    fieldName: {
        type: String,
        default: undefined,
    },
    /** Django app label of the related model, which a link opens. */
    app: {
        type: String,
        default: undefined,
    },
    /** Django model name of the related model, which a link opens. */
    model: {
        type: String,
        default: undefined,
    },
    /** Whether each label links to its related row, because the related model's routes can open a row by the value. */
    opensRelatedRow: {
        type: Boolean,
        default: false,
    },
    /**
     * Whether the label comes from the related model's routes instead of the field choices endpoint. A field's
     * `widgetProps` in model config sets it for the edit widget and this widget together. Set it only for a primary
     * key relation.
     */
    relatedModelRoutes: {
        type: Boolean,
        default: false,
    },
    /** The related object, when the page already holds it. It supplies the label and the link of a single value. */
    foreignKeyObj: {
        type: Object,
        default: undefined,
    },
    /**
     * Read the value from `modelValue` even inside a field, as every widget does with this prop.
     * The prop is passed on to `WidgetReadOnly`.
     */
    contextless: {
        type: Boolean,
        default: false,
    },
    /** The value to show. A many-related field passes an array, and its labels are joined. */
    modelValue: {
        // the same types as WIDGET_PROPS, so the fallback accepts what WidgetReadOnly accepts
        type: [String, Number, Boolean, Array, Object],
        default: undefined,
    },
});
const attrs = useAttrs();
// The inner WidgetReadOnly sets up the widget context. This widget only reads the value, the same
// way that context does: from the field when there is one and the widget is not contextless,
// otherwise from `modelValue`.
/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldContext = inject(FieldContextSymbol, null);
const modelChoicesStore = storeModelChoices();
const userStore = storeUser();
const isActive = useIsActive();
const loading = ref(false);

const rawValues = computed(() => {
    const fc = props.contextless ? null : unref(fieldContext);
    const value = fc ? fc.state.value : props.modelValue;
    return (Array.isArray(value) ? value : [value]).filter(
        (item) => item !== null && item !== undefined && item !== "",
    );
});
// An expanded value holds the related objects, which carry their own labels.
const isExpandedValue = computed(() => rawValues.value.some((item) => typeof item === "object"));
const usesChoicesEndpoint = computed(
    () =>
        !!(props.fieldApp && props.fieldModel && props.fieldName) &&
        !props.relatedModelRoutes &&
        !props.foreignKeyObj &&
        !isExpandedValue.value,
);
const values = computed(() => (usesChoicesEndpoint.value ? rawValues.value.map((item) => String(item)) : []));
// `undefined` means that the store does not know the label yet, and `null` that no option matches.
const storedLabels = computed(() =>
    values.value.map((value) => ({
        value,
        label: modelChoicesStore.getChoiceLabel(props.fieldApp, props.fieldModel, props.fieldName, value),
    })),
);
// Every value gets an option, so a value without a label shows as itself, and the values of a
// many-related field join with commas even when no label is known. Only a value with a label gets a
// `pk`: the user may not list the row of a value without one, so its link could open nothing.
const options = computed(() =>
    storedLabels.value.map(({ value, label }, index) => ({
        value,
        label: label ?? value,
        pk: label == null ? undefined : rawValues.value[index],
    })),
);
// A refresh keeps showing what the store already knows, so only a value with an unknown label waits
// for the request.
const showLoading = computed(() => loading.value && storedLabels.value.some(({ label }) => label === undefined));

let latestRequest = 0;
watch(
    [
        () => props.fieldApp,
        () => props.fieldModel,
        () => props.fieldName,
        () => values.value.join("\u0000"),
        // the store drops its labels when the authenticated user changes, so fetch under the new one
        () => userStore.identityGeneration,
        // a view that KeepAlive caches fetches when it is shown again, not while it is hidden
        isActive,
    ],
    async () => {
        if (!isActive.value || !usesChoicesEndpoint.value) {
            return;
        }
        const request = ++latestRequest;
        if (!values.value.length) {
            loading.value = false;
            return;
        }
        loading.value = true;
        try {
            await modelChoicesStore.fetchChoiceLabels(props.fieldApp, props.fieldModel, props.fieldName, values.value);
        } catch (e) {
            // an AuthScopeInvalidatedError means the authenticated user changed mid-fetch; the watch
            // fetches again under the new user
            if (!(e instanceof AuthScopeInvalidatedError)) {
                console.error("[WidgetModelReadOnly] Failed to fetch choice labels:", e);
            }
        } finally {
            if (request === latestRequest) {
                loading.value = false;
            }
        }
    },
    { immediate: true },
);

// `app` and `model` without `optionLink` would put `WidgetReadOnly` in lookup mode, so they go only with it.
const linkProps = computed(() =>
    props.opensRelatedRow ? { app: props.app, model: props.model, optionLink: "pk" } : {},
);

// A field's `widgetProps` override applies on read views too. These `WidgetCombobox` and `WidgetModel` props mean
// nothing here, and `WidgetReadOnly` would write them to the page as HTML attributes.
const EDIT_WIDGET_PROPS = [
    "editable",
    "extraParams",
    "getExtraParams",
    "groupBy",
    "grouped",
    "isFilter",
    "modelExpandFields",
    "modelFields",
    "modelOrdering",
    "multiple",
    "placeholder",
    "searchable",
    "selectedOptionLabel",
    "type",
];
const childAttrs = computed(() => omit(attrs, EDIT_WIDGET_PROPS));
</script>

<template>
    <!-- The option keys come after childAttrs, so an edit widget's optionLabel or optionValue cannot
         redirect WidgetReadOnly away from the options built here. -->
    <widget-read-only
        v-if="usesChoicesEndpoint"
        v-bind="{ ...childAttrs, ...linkProps }"
        :contextless="contextless"
        :loading="showLoading"
        :model-value="modelValue"
        option-label="label"
        option-value="value"
        :options="options"
    >
        <template v-for="slotName in Object.keys($slots)" #[slotName]="slotProps">
            <slot :name="slotName" v-bind="slotProps || {}" />
        </template>
    </widget-read-only>
    <widget-read-only
        v-else
        v-bind="childAttrs"
        :app="app"
        :contextless="contextless"
        :foreign-key-obj="foreignKeyObj"
        :model="model"
        :model-value="modelValue"
    >
        <template v-for="slotName in Object.keys($slots)" #[slotName]="slotProps">
            <slot :name="slotName" v-bind="slotProps || {}" />
        </template>
    </widget-read-only>
</template>
