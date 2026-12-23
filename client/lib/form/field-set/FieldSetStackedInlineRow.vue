<script setup>
import Button from "@vueda/controls/button/Button.vue";
import Toggle from "@vueda/controls/toggle/Toggle.vue";
import FieldSetInlineActionButton from "@vueda/form/field-set/FieldSetInlineActionButton.vue";
import FieldRenderer from "@vueda/form/form-model/FieldRenderer.vue";
import "@vueda/theme/vueda-tailwind/form/FieldSetStackedInlineRow.theme.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { useSlotNameResolver } from "@vueda/use/useSlotNameResolver.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { FieldContextSymbol, FormModelSymbol } from "@vueda/utils/symbols.js";
import WidgetCheckbox from "@vueda/widgets/WidgetCheckbox.vue";
import uniqueId from "lodash-es/uniqueId.js";
import { computed, inject, unref, useSlots } from "vue";

/**
 * Renders a single row within a stacked inline field set, including all
 * non-action fields and a row-level action bar. The action bar comes first in
 * the DOM, on the row's leading edge, so keyboard focus reaches it before the
 * fields. The action bar shows a delete button for editable new (unsaved) rows, even without a destroy action.
 * Editable existing rows offer the parent inline's destroy action. That action
 * is a "Delete?" checkbox, or a toggle button when `savedRowRemoval` is
 * `"toggle"`. Slot overrides are available for each.
 *
 * The `field(fieldName)fields` slot replaces the row's fields and leaves the action bar in place. Its `fields` binding
 * holds the props that render each field in this row, so a layout can place each one with `FormModelField`.
 */
defineOptions({});

const props = defineProps({
    /** Zero-based position of this row within the inline field set. */
    index: {
        type: Number,
        default: undefined,
    },
    /** Primary key of the existing record this row represents; absent for new (unsaved) rows. */
    pk: {
        type: [String, Number],
        default: undefined,
    },
    /** Name of the parent field set field that owns this inline row. */
    fieldName: {
        type: String,
        required: true,
    },
    /** Theme variant to apply to this row's layout. */
    variant: {
        type: String,
        default: "default",
    },
    /** When true, all fields in the row are rendered in read-only mode. */
    readOnly: {
        type: Boolean,
        default: false,
    },
    /**
     * Shared context object provided by the parent field set, containing field objects, actions, and selection state.
     */
    fieldSetContextState: {
        type: Object,
        required: true,
    },
    /** When false, the row shows no Delete button, destroy checkbox, or destroy toggle. */
    removable: {
        type: Boolean,
        default: true,
    },
    /**
     * The control that a saved row uses for the destroy action. `"checkbox"` shows a "Delete?" checkbox that emits
     * `update:selected`. `"toggle"` shows a toggle button that emits `update:markedForRemoval`.
     */
    savedRowRemoval: {
        type: String,
        default: "checkbox",
        validator: (value) => ["checkbox", "toggle"].includes(value),
    },
    /** Whether the destroy toggle is pressed. The row reads this prop only when `savedRowRemoval` is `"toggle"`. */
    markedForRemoval: {
        type: Boolean,
        default: false,
    },
    ...THEME_OVERRIDE_PROPS,
    ...ICON_OVERRIDE_PROPS,
});
const formModel = inject(FormModelSymbol, null);
/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldSetContext = inject(FieldContextSymbol, null);
// The destroy checkbox id has to be unique on the whole page. useId() restarts in each Vue app, and a page can run
// several.
const destroyCheckboxId = uniqueId("vueda-inline-destroy-");
const theme = useTheme("FieldSetStackedInlineRow", props);
const icon = useIcons("FieldSetStackedInlineRow", props);

const emit = defineEmits(["destroy-row", "update:selected", "update:model-value", "update:markedForRemoval"]);
const onDelete = () => emit("destroy-row", props.index);
const rowValueName = computed(() => (props.index == null ? props.fieldName : `${props.fieldName}[${props.index}]`));

const slots = useSlots();
const slotNames = [
    "before-fields",
    "after-fields",
    "destroy-button",
    "destroy-checkbox",
    "destroy-toggle",
    "item-action-button",
];
const fieldSetSlotNames = slotNames.reduce((acc, name) => {
    acc[name] = useSlotNameResolver(
        computed(() => [`fieldset-${name}`, name]),
        slots,
    );
    return acc;
}, {});
// Slot names use the inline's form model name, which differs from its value path when the name holds a dot.
const fieldsSlot = useSlotNameResolver(
    computed(() => [
        `field(${fieldSetContext?.state.formModelName ?? props.fieldName})fields`,
        "fieldset-fields",
        "fields",
    ]),
    slots,
);
const remainingSlotNames = computed(() => {
    const slotNames = Object.keys(slots);
    const knownSlotNames = ["default", ...slotNames.flatMap((name) => unref(fieldSetSlotNames?.[name]?.possibleNames))];
    return slotNames.filter((slotName) => !knownSlotNames.includes(slotName));
});

const rowFields = computed(() => props.fieldSetContextState.fieldObjects.filter((field) => !field.action));
// Inside a field set, `FieldRenderer` hides a field unless it receives `hidden: false`.
const getRowFieldProps = (field) => ({
    formModel,
    formModelName: field.name,
    fieldsetStackedInlineProps: { index: props.index },
    hidden: false,
});
const rowFieldProps = computed(() =>
    Object.fromEntries(rowFields.value.map((field) => [field.fieldName ?? field.name, getRowFieldProps(field)])),
);

const isUnsaved = computed(() => props.pk === undefined || props.pk === null);
const canRemove = computed(() => isUnsaved.value && !props.readOnly && props.removable);
const destroyAction = computed(() =>
    props.fieldSetContextState.actions.find((action) => action.fieldName === "destroy"),
);
const canDestroySaved = computed(() => !isUnsaved.value && !props.readOnly && props.removable && !!destroyAction.value);
const showDestroyCheckbox = computed(() => canDestroySaved.value && props.savedRowRemoval === "checkbox");
const showDestroyToggle = computed(() => canDestroySaved.value && props.savedRowRemoval === "toggle");
const otherActions = computed(() =>
    props.fieldSetContextState.actions.filter((action) => action.fieldName !== "destroy"),
);
const showActionBar = computed(() => canRemove.value || canDestroySaved.value || otherActions.value.length > 0);

const rowState = computed(() => {
    if (props.fieldSetContextState?.selected?.includes?.(props.index)) {
        return "selected-for-destroy";
    }
    if (showDestroyToggle.value && props.markedForRemoval) {
        return "selected-for-destroy";
    }
    if (isUnsaved.value) {
        return "dirty";
    }
    return null;
});
</script>
<template>
    <div
        v-if="formModel.expand?.length"
        :class="[theme('root'), 'group/row']"
        :style="theme.hideStyle?.value"
        :data-state="rowState ?? undefined"
    >
        <slot name="item-action-bar">
            <div
                v-if="showActionBar"
                :class="theme('actionBarOuter')"
                data-qa="field-set-stacked-inline-row-item-action-bar"
            >
                <!-- @slot [destroy-button, fieldset-destroy-button] Button used to remove an editable unsaved row. The action prop is undefined when no destroy action is provided. -->
                <slot
                    v-if="canRemove"
                    :action="destroyAction"
                    :label="destroyAction?.label ?? 'Delete'"
                    :name="fieldSetSlotNames['destroy-button'].name"
                    :row-index="index"
                    :selected="fieldSetContextState?.selected.includes(index)"
                    :theme="theme"
                    :value="destroyAction?.value"
                    @click="onDelete"
                >
                    <Button
                        type="button"
                        tone="destructive"
                        emphasis="ghost"
                        size="sm"
                        :class="theme('destroyButton')"
                        @click="onDelete"
                    >
                        <component
                            :is="icon('typeDeleted').component"
                            v-if="icon('typeDeleted')"
                            v-bind="icon('typeDeleted').props"
                            aria-hidden="true"
                        />
                        Delete
                    </Button>
                </slot>
                <template v-for="action in fieldSetContextState.actions">
                    <template v-if="action.fieldName === 'destroy'">
                        <!-- @slot [destroy-checkbox, fieldset-destroy-checkbox] Checkbox used to mark an existing inline row for deletion. -->
                        <slot
                            v-if="showDestroyCheckbox"
                            :skip-feedback="true"
                            :action="action"
                            :contextless="true"
                            label="Destroy?"
                            :model-value="fieldSetContextState.selected.includes(index)"
                            :name="fieldSetSlotNames['destroy-checkbox'].name"
                            :required="false"
                            :row-index="index"
                            :theme="theme"
                            :value="action.value"
                            @update:model-value="emit('update:selected', $event)"
                        >
                            <label :key="action.fieldName">
                                <widget-checkbox
                                    :id="destroyCheckboxId"
                                    :aria-label="`Delete row ${index + 1} on save`"
                                    :skip-feedback="true"
                                    :contextless="true"
                                    label="Destroy?"
                                    :model-value="fieldSetContextState?.selected.includes(index)"
                                    name="destroy-checkbox"
                                    :required="false"
                                    size="small"
                                    :value="String(index)"
                                    @update:model-value="emit('update:selected', $event)"
                                />
                                Delete?
                            </label>
                        </slot>
                        <!-- @slot [destroy-toggle, fieldset-destroy-toggle] Toggle button used to mark an existing inline row for deletion on save, when `savedRowRemoval` is `"toggle"`. -->
                        <slot
                            v-if="showDestroyToggle"
                            :action="action"
                            label="Delete on save"
                            :name="fieldSetSlotNames['destroy-toggle'].name"
                            :pressed="markedForRemoval"
                            :theme="theme"
                            @update:pressed="emit('update:markedForRemoval', $event)"
                        >
                            <Toggle
                                :key="action.fieldName"
                                variant="outline"
                                size="sm"
                                :class="theme('destroyToggle')"
                                :pressed="markedForRemoval"
                                @update:pressed="emit('update:markedForRemoval', $event)"
                            >
                                <component
                                    :is="icon('typeDeleted').component"
                                    v-if="icon('typeDeleted')"
                                    v-bind="icon('typeDeleted').props"
                                    aria-hidden="true"
                                />
                                Delete on save
                            </Toggle>
                        </slot>
                    </template>
                    <template v-else>
                        <!-- @slot [item-action-button, fieldset-item-action-button] Button for a non-destroy row action. -->
                        <slot
                            :name="fieldSetSlotNames['item-action-button'].name"
                            v-bind="{
                                action,
                                fieldSetContextState: fieldSetContextState,
                                rowValueName,
                            }"
                            @update:model-value="emit('update:model-value', $event)"
                        >
                            <FieldSetInlineActionButton
                                :action="action"
                                :action-context="{ fieldSetContextState, rowValueName }"
                                @update:model-value="emit('update:model-value', $event)"
                            />
                        </slot>
                    </template>
                </template>
            </div>
        </slot>
        <div v-if="fieldSetSlotNames['before-fields'].name" :class="theme('beforeFields')">
            <slot name="before-fields" />
        </div>
        <div v-bind="$attrs" :class="theme('fields')">
            <!-- @slot [fields, fieldset-fields, field(fieldName)fields] Replaces the row's fields. Render each field with `FormModelField` and its entry in the `fields` binding, which is keyed by the field's name in the related model. The `index` and `pk` bindings identify the row; `pk` is undefined on an unsaved row, and `index` is undefined in a singular inline. -->
            <slot
                :all-widget-props="formModel.widgetProps"
                :field-components="formModel.fieldComponents"
                :field-details="formModel.fieldDetails"
                :field-props="formModel.fieldProps"
                :fields="rowFieldProps"
                :index="index"
                :name="fieldsSlot.name"
                :pk="pk"
                :theme="theme"
                :widget-components="formModel.widgetComponents"
            >
                <template v-for="(fieldObj, foIndex) in rowFields" :key="`${fieldObj.name}-${foIndex}`">
                    <field-renderer v-bind="getRowFieldProps(fieldObj)">
                        <template v-for="slotName in remainingSlotNames" #[slotName]="slotProps">
                            <slot :name="slotName" v-bind="slotProps" />
                        </template>
                    </field-renderer>
                </template>
            </slot>
        </div>
        <div v-if="fieldSetSlotNames['after-fields'].name" :class="theme('afterFields')">
            <slot name="after-fields" />
        </div>
    </div>
</template>

<style scoped></style>
