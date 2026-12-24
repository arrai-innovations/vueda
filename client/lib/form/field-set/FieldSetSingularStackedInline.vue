<script setup>
import Button from "@vueda/controls/button/Button.vue";
import FieldSetStackedInlineRow from "@vueda/form/field-set/FieldSetStackedInlineRow.vue";
import Collapsible from "@vueda/shell/collapsible/Collapsible.vue";
import CollapsibleContent from "@vueda/shell/collapsible/CollapsibleContent.vue";
import CollapsibleTrigger from "@vueda/shell/collapsible/CollapsibleTrigger.vue";
import FieldDescription from "@vueda/shell/field/FieldDescription.vue";
import FieldMessage from "@vueda/shell/field/FieldMessage.vue";
import "@vueda/theme/vueda-tailwind/form/FieldSetStackedInline.theme.js";
import { useDevLogger } from "@vueda/use/useDevLogger.js";
import { FIELD_EMITS, useField } from "@vueda/use/useField.js";
import { FIELD_SET_INLINE_PROPS, useFieldSetInline } from "@vueda/use/useFieldSetInline.js";
import { isRelatedKey } from "@vueda/use/useFormModelProps.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { computed, onBeforeUnmount, ref, toRef, watch } from "vue";

/**
 * A stacked inline fieldset for editing a single related object (one-to-one
 * style). Renders a separator with a title, an optional Create button when no
 * value is present, and a single stacked-inline row when a value exists.
 * Supports show/hide toggling.
 *
 * An inline whose field is required starts with an auto-created object, because
 * the relation must hold one. An optional inline starts empty, with its empty
 * state and Create button, unless `autoCreateWhenEmpty` is set. The field
 * context decides whether the field is required, from the `required` prop and
 * `shouldRequireFn`. A read-only field is never required.
 *
 * A writable inline whose field is not required offers removal of its row. An
 * unsaved row has a Delete button that clears the field. A saved row has a
 * "Delete on save" toggle. The toggle keeps the row visible and makes the form
 * submit the field as `null`, which removes the related object on save. A
 * required inline offers neither control.
 *
 * The server sends only a primary key for a related object that the user may not
 * list. The inline then shows a notice in place of the row, with no control that
 * edits or removes the object.
 */
defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    ...THEME_OVERRIDE_PROPS,
    ...FIELD_SET_INLINE_PROPS,
    /**
     * When true, an optional inline auto-creates an empty object when its field holds none and its field objects are
     * available. A required inline auto-creates its object whatever this prop says.
     */
    autoCreateWhenEmpty: {
        type: Boolean,
        default: false,
    },
});
const emit = defineEmits([...FIELD_EMITS, "update:visible"]);
const fieldSetContext = useField(props, emit);
const logger = useDevLogger({ fieldContext: fieldSetContext });
const theme = useTheme("FieldSetStackedInline", props);
const icon = useIcons("FieldSetSingularStackedInline", props);
const fieldSetInline = useFieldSetInline({
    props,
    emit,
    slotNames: ["create-button", "toggle-button", "field-set-level-chores", "title", "empty-state"],
    fieldSetContext,
    addDestroyAction: true,
});

const holdsOnlyKey = computed(() => isRelatedKey(fieldSetContext.state.value));

// A required relation must always hold an object, so its row offers no removal.
const canRemove = computed(() => !fieldSetContext.state.required);
const markedForRemoval = ref(false);
const setMarkedForRemoval = (marked) => {
    if (marked) {
        fieldSetContext.submitAsNull();
    } else {
        fieldSetContext.removeSubmitAsNull();
    }
    fieldSetContext.blur();
    markedForRemoval.value = !!marked;
};
const clearMark = () => {
    if (markedForRemoval.value) {
        setMarkedForRemoval(false);
    }
};
// Loading a saved value, a field that becomes required, or a value that goes away each
// leaves nothing for the mark to remove.
watch(() => fieldSetContext.state.initialValue, clearMark, { deep: true });
watch(canRemove, (removable) => {
    if (!removable) {
        clearMark();
    }
});
watch(
    () => fieldSetContext.state.value,
    (value) => {
        if (value === null || value === undefined) {
            clearMark();
        }
    },
);
onBeforeUnmount(clearMark);

const hasChoresContent = computed(
    () =>
        !!fieldSetContext.state.help ||
        Object.keys(fieldSetContext.state.errors).length > 0 ||
        Object.keys(fieldSetContext.state.messages).length > 0,
);

const addInline = () => {
    if (!fieldSetInline.state.internalVisible) {
        fieldSetInline.setVisibility(true);
    }
    fieldSetContext.state.value = fieldSetInline.getEmptyFieldObject();
    fieldSetContext.blur();
};

watch(
    [
        toRef(props, "autoCreateWhenEmpty"),
        toRef(fieldSetContext.state, "required"),
        toRef(fieldSetInline.state, "fieldObjects"),
    ],
    ([autoCreateWhenEmpty, required, fieldObjects]) => {
        if ((autoCreateWhenEmpty || required) && !fieldSetContext.state.value && fieldObjects?.length) {
            fieldSetContext.updateInitialValue(fieldSetInline.getEmptyFieldObject());
            addInline();
        }
    },
);

const clearField = () => {
    fieldSetContext.state.value = null;
    fieldSetContext.blur();
};

/* todo: this field seems very copy and pasted from FieldSetStackedInline, could
         `singular` just a prop on that component?
*/
watch(
    () => fieldSetContext.state.value,
    (value) => {
        if (value === null || value === undefined) {
            return; // OK: allow null/undefined
        }
        if (isRelatedKey(value)) {
            return; // OK: the user may not list the related object
        }
        if (typeof value !== "object" || Array.isArray(value)) {
            logger.warn(`Expected value to be a plain object (single inline object), got:`, value);
        }
    },
    { immediate: true },
);
</script>

<template>
    <Collapsible
        :class="theme('root')"
        :style="theme.hideStyle?.value"
        :model-value="fieldSetInline.state.internalVisible"
        :unmount-on-hide="false"
        data-vueda-fieldset
        v-bind="$attrs"
        @update:model-value="fieldSetInline.setVisibility"
    >
        <div :class="theme('inner')">
            <div :class="theme('titleBar')">
                <component
                    :is="fieldSetInline.state.hidable ? CollapsibleTrigger : 'div'"
                    :class="[theme('titleTrigger'), fieldSetInline.state.hidable ? theme('titleBarToggle') : '']"
                    data-qa="field-set-singular-stacked-inline-title-bar"
                >
                    <span
                        v-if="fieldSetInline.state.hidable"
                        :class="[theme('toggleIndicator'), { '-rotate-90': !fieldSetInline.state.internalVisible }]"
                        data-qa="field-set-singular-stacked-inline-header-toggle"
                        aria-hidden="true"
                    >
                        <!-- @slot [toggle-button, fieldset-toggle-button, field(fieldName)toggle-button] Replaces the disclosure indicator inside the title bar. The bar itself drives the toggle. -->
                        <slot
                            :class="theme('toggleButton')"
                            :field-props="fieldSetInline.state.computedFieldProps"
                            :label="fieldSetInline.state.internalVisible ? 'Hide' : 'Show'"
                            :name="fieldSetInline.resolvedSlotNames['toggle-button'].name"
                        >
                            <component
                                :is="icon('chevronDown').component"
                                v-if="icon('chevronDown')"
                                v-bind="icon('chevronDown').props"
                            />
                        </slot>
                    </span>
                    <span :class="theme('title')" data-qa="field-set-singular-stacked-inline-title">
                        <!-- @slot [title, fieldset-title, field(fieldName)title] Replaces the fieldset title/label. -->
                        <slot :name="fieldSetInline.resolvedSlotNames['title'].name">
                            {{ fieldSetContext.state.label }}
                        </slot>
                    </span>
                </component>
                <div :class="theme('actionBar')" data-qa="field-set-singular-stacked-inline-action-bar">
                    <!-- @slot [create-button, fieldset-create-button, field(fieldName)create-button] Button to add a new inline row. -->
                    <slot
                        v-if="fieldSetInline.state.showCreateButton && !fieldSetContext.state.value"
                        :class="theme('createButton')"
                        :field-props="fieldSetInline.state.computedFieldProps"
                        label="Create"
                        :name="fieldSetInline.resolvedSlotNames['create-button'].name"
                        @click="addInline"
                    >
                        <Button
                            type="button"
                            emphasis="outline"
                            size="sm"
                            :class="theme('createButton')"
                            @click="addInline"
                        >
                            Create
                        </Button>
                    </slot>
                </div>
            </div>
            <CollapsibleContent data-qa="field-set-singular-stacked-inline-inline-rows">
                <div
                    v-if="holdsOnlyKey"
                    :class="theme('emptyState')"
                    data-qa="field-set-singular-stacked-inline-key-only"
                >
                    <p :class="theme('emptyStateTitle')">{{ fieldSetContext.state.label }} is set</p>
                    <p :class="theme('emptyStateDesc')">You do not have permission to see its details.</p>
                </div>
                <div
                    v-else-if="fieldSetContext.state.value"
                    :class="theme('inlineRows')"
                    data-qa="field-set-singular-stacked-inline-inline-row"
                >
                    <field-set-stacked-inline-row
                        :field-name="fieldSetContext.state.name"
                        :field-set-context-state="fieldSetInline.state"
                        :pk="fieldSetContext.state.value.id"
                        :read-only="props.readOnly"
                        :removable="canRemove"
                        saved-row-removal="toggle"
                        :marked-for-removal="markedForRemoval"
                        @destroy-row="clearField"
                        @update:marked-for-removal="setMarkedForRemoval"
                    >
                        <template v-for="slotName in fieldSetInline.state.remainingSlotNames" #[slotName]="slotProps">
                            <slot :name="slotName" v-bind="slotProps" />
                        </template>
                    </field-set-stacked-inline-row>
                </div>
                <!-- @slot [empty-state, fieldset-empty-state, field(fieldName)empty-state] Replaces the dashed-border empty-state block shown when no value is present. -->
                <slot v-else :class="theme('emptyState')" :name="fieldSetInline.resolvedSlotNames['empty-state'].name">
                    <div :class="theme('emptyState')" data-qa="field-set-singular-stacked-inline-empty-state">
                        <component
                            :is="icon('empty').component"
                            v-if="icon('empty')"
                            :class="theme('emptyStateIcon')"
                            v-bind="icon('empty').props"
                            aria-hidden="true"
                        />
                        <p :class="theme('emptyStateTitle')">No {{ fieldSetContext.state.label }} yet</p>
                        <p v-if="fieldSetInline.state.showCreateButton" :class="theme('emptyStateDesc')">
                            Click Create to add one.
                        </p>
                    </div>
                </slot>
            </CollapsibleContent>
            <div
                v-if="hasChoresContent || fieldSetInline.resolvedSlotNames['field-set-level-chores'].exists"
                :class="theme('choresPanel')"
                data-qa="field-set-singular-stacked-inline-chores"
            >
                <!-- @slot [field-set-level-chores, fieldset-field-set-level-chores, field(fieldName)field-set-level-chores] Replaces the validation block for this fieldset. -->
                <slot :name="fieldSetInline.resolvedSlotNames['field-set-level-chores'].name">
                    <FieldDescription v-if="fieldSetContext.state.help">
                        {{ fieldSetContext.state.help }}
                    </FieldDescription>
                    <FieldMessage :messages="Object.values(fieldSetContext.state.errors)" />
                    <FieldMessage
                        v-if="Object.keys(fieldSetContext.state.messages).length"
                        severity="warning"
                        :messages="Object.values(fieldSetContext.state.messages)"
                    />
                </slot>
            </div>
        </div>
    </Collapsible>
</template>
