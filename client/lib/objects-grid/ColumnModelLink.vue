<script setup>
import LinkModelView from "@vueda/navigation/link-model-view/LinkModelView.vue";
import { useModelConfig } from "@vueda/use/useModelConfig.js";
import { relatedLookupValueOf } from "@vueda/utils/lookupValues.js";
import { computed } from "vue";

/**
 * Foreign-key list column adapter. Renders the related object as a link to its
 * detail view via {@link LinkModelView}. The link carries the related object's
 * lookup value, the value of the related model's lookup field (`lookupField` in
 * model info). An expanded object carries that value. A scalar value is a primary
 * key, which is the lookup value only when the lookup field is the primary key
 * field. The label renders as plain text when the link target or the lookup value
 * is unavailable, or when the viewer cannot open the linked view. A scalar also
 * renders as plain text when model info reports `opensRelatedRow: false`, such as
 * for a slug relation, because the scalar is then not a primary key. Collapses the hand-written FK-link
 * boilerplate (target/pk/label resolution + no-pk guard) that consuming list
 * views previously repeated per column.
 *
 * Receives the ObjectsGrid `value` slot props. Note the cell's `pk` slot prop is
 * the *row* primary key, not the FK target; the target pk is derived from
 * `value`, so `pk` is intentionally not consumed here. `inheritAttrs` is
 * disabled so surplus cell-context props are not leaked as DOM attributes.
 *
 * Target resolution prefers the field's own related-model identity (populated by
 * the server for writable relations) and falls back to `app`/`model` supplied
 * via `columnProps`, then to label-only text.
 */
defineOptions({
    inheritAttrs: false,
});

const props = defineProps({
    /** Raw FK value: a scalar pk, or an object carrying `id`/`pk` and an optional label. */
    value: {
        type: [String, Number, Object, Array],
        default: undefined,
    },
    /**
     * The cell's display value; the label when it is a string or number. A list cell passes the
     * raw value here when the field does not name a formatted path, so an expanded object is skipped.
     */
    formatted: {
        type: [String, Number, Object, Array],
        default: "",
    },
    /** The column's field descriptor; read for the related model's `appLabel`/`model`. */
    field: {
        type: Object,
        default: () => ({}),
    },
    /** Related model's app label; `columnProps` fallback when the field omits it. */
    app: {
        type: String,
        default: undefined,
    },
    /** Related model name; `columnProps` fallback when the field omits it. */
    model: {
        type: String,
        default: undefined,
    },
    /**
     * Named view to link to. An array names views in order of preference, such as
     * `["update", "read"]`. The link targets the first view that the viewer can open, and the label
     * renders as plain text when the viewer can open none of them.
     */
    view: {
        type: [String, Array, Object],
        default: "read",
    },
    /** Explicit label override; otherwise derived from `formatted`/`value`. */
    label: {
        type: [String, Number],
        default: undefined,
    },
    /** Render the link as a standard button instead of a link-styled button. */
    button: {
        type: Boolean,
        default: false,
    },
});

// Related-model identity: the field's own metadata (model-info supplies a
// camelCased `appLabel`/`model`), then the `columnProps` app/model fallback.
const targetApp = computed(() => props.field?.appLabel ?? props.app);
const targetModel = computed(() => props.field?.model ?? props.model);

// The link carries the related object's lookup value. An expanded object carries it under the related model's
// lookup field. A scalar value is a primary key, which is the lookup value only when the lookup field is the
// primary key field.
const targetModelConfig = useModelConfig(targetApp, targetModel, "list");
const targetPk = computed(() => {
    const isScalar = props.value === null || typeof props.value !== "object";
    if (Array.isArray(props.value) || (isScalar && props.field?.opensRelatedRow === false)) {
        return undefined;
    }
    return relatedLookupValueOf(targetModelConfig.info, props.value);
});

const hasTarget = computed(() => !!(targetApp.value && targetModel.value));
const hasPk = computed(() => targetPk.value != null && targetPk.value !== "" && !Array.isArray(props.value));
const showLink = computed(() => hasTarget.value && hasPk.value);

const labelText = computed(() => {
    if (props.label != null && props.label !== "") {
        return props.label;
    }
    const formatted = props.formatted;
    if ((typeof formatted === "string" && formatted !== "") || typeof formatted === "number") {
        return formatted;
    }
    const value = props.value;
    if (value && typeof value === "object" && !Array.isArray(value)) {
        return value.formatted_name ?? value.name ?? value.id ?? value.pk ?? "";
    }
    return value ?? "";
});
</script>
<template>
    <link-model-view v-if="showLink" :app="targetApp" :model="targetModel" :pk="targetPk" :view="view" :button="button">
        {{ labelText }}
    </link-model-view>
    <span v-else>{{ labelText }}</span>
</template>
