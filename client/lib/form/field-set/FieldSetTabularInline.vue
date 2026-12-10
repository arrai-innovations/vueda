<script setup>
import { combineClasses } from "@arrai-innovations/reactive-helpers";
import Button from "@vueda/controls/button/Button.vue";
import FieldSetInlineActionButton from "@vueda/form/field-set/FieldSetInlineActionButton.vue";
import FieldRenderer from "@vueda/form/form-model/FieldRenderer.vue";
import ObjectsGrid from "@vueda/objects-grid/ObjectsGrid.vue";
import Collapsible from "@vueda/shell/collapsible/Collapsible.vue";
import CollapsibleContent from "@vueda/shell/collapsible/CollapsibleContent.vue";
import CollapsibleTrigger from "@vueda/shell/collapsible/CollapsibleTrigger.vue";
import FieldDescription from "@vueda/shell/field/FieldDescription.vue";
import FieldMessage from "@vueda/shell/field/FieldMessage.vue";
import "@vueda/theme/vueda-tailwind/form/FieldSetTabularInline.theme.js";
import { useDevLogger } from "@vueda/use/useDevLogger.js";
import {
    FIELD_SET_TABULAR_INLINE_EMITS,
    FIELD_SET_TABULAR_INLINE_PROPS,
    useFieldSetTabularInline,
} from "@vueda/use/useFieldSetTabularInline.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import WidgetCheckbox from "@vueda/widgets/WidgetCheckbox.vue";
import omit from "lodash-es/omit.js";
import uniqueId from "lodash-es/uniqueId.js";
import { computed, watch } from "vue";

const logger = useDevLogger();

/**
 * A tabular inline fieldset for editing a list of related objects in a
 * grid layout. Renders rows through an `ObjectsGrid`, adapts between table
 * and card views based on breakpoint, and provides Create, Delete, and
 * custom item-action buttons alongside optional show/hide toggling.
 */

defineOptions({
    inheritAttrs: false,
});
const props = defineProps({ ...FIELD_SET_TABULAR_INLINE_PROPS, ...ICON_OVERRIDE_PROPS });
const emit = defineEmits([...FIELD_SET_TABULAR_INLINE_EMITS]);
// Destroy checkbox ids have to be unique on the whole page. useId() restarts in each Vue app, and a page can run
// several.
const destroyCheckboxIdPrefix = uniqueId("vueda-inline-destroy-");
const fieldSetTabularInline = useFieldSetTabularInline({
    props,
    emit,
    slotNames: [
        "title",
        "toggle-button",
        "create-button",
        "create-button-inline",
        "destroy-button",
        "destroy-checkbox",
        // todo: implement action-button for non item actions
        // "action-button",
        "item-action-button",
        "field-set-level-chores",
        "empty-state",
    ],
});
const icon = useIcons("FieldSetTabularInline", props);

const destroyAction = computed(() =>
    fieldSetTabularInline.state.actions.find((action) => action.fieldName === "destroy"),
);

/**
 * @param {string|number|null|undefined} pk
 * @returns {boolean}
 */
const canRemoveRow = (pk) =>
    (pk === null || pk === undefined) && !props.readOnly && !fieldSetTabularInline.state.computedFieldProps.readOnly;

const hasChoresContent = computed(
    () =>
        !!fieldSetTabularInline.fieldSetContext.state.help ||
        Object.keys(fieldSetTabularInline.fieldSetContext.state.errors).length > 0 ||
        Object.keys(fieldSetTabularInline.fieldSetContext.state.messages).length > 0,
);

const isEmpty = computed(() => {
    const value = fieldSetTabularInline.fieldSetContext.state.value;
    return !Array.isArray(value) || value.length === 0;
});

const showEmptyState = computed(
    () =>
        isEmpty.value &&
        // In card mode the inline create row already provides an invitation
        // when a Create CTA is available; avoid stacking two affordances.
        !(
            !fieldSetTabularInline.state.isTable &&
            !fieldSetTabularInline.state.computedFieldProps.readOnly &&
            fieldSetTabularInline.state.showCreateButton
        ),
);

const rowAttrsFn = (_obj, rowIndex) =>
    fieldSetTabularInline.state.selected.includes(rowIndex) ? { "data-state": "marked-destroy" } : null;

watch(
    () => fieldSetTabularInline.fieldSetContext.state.value,
    (value) => {
        if (value === null || value === undefined) {
            return;
        }
        if (!Array.isArray(value)) {
            logger.warn(`Expected value to be an array of objects, got:`, value);
            return;
        }
        const invalidElement = value.find((item) => typeof item !== "object" || item === null || Array.isArray(item));
        if (invalidElement) {
            logger.warn(`Array contains non-object elements:`, invalidElement);
        }
    },
    { immediate: true, deep: true },
);
</script>

<template>
    <Collapsible
        :class="fieldSetTabularInline.theme('root')"
        :style="fieldSetTabularInline.theme.hideStyle?.value"
        :model-value="fieldSetTabularInline.state.internalVisible"
        :unmount-on-hide="false"
        data-vueda-fieldset
        data-qa="field-set-tabular-inline-root"
        v-bind="$attrs"
        @update:model-value="fieldSetTabularInline.setVisibility"
    >
        <div :class="fieldSetTabularInline.theme('inner')" data-qa="field-set-tabular-inline-inner">
            <div :class="fieldSetTabularInline.theme('titleBar')">
                <component
                    :is="fieldSetTabularInline.state.hidable ? CollapsibleTrigger : 'div'"
                    :class="[
                        fieldSetTabularInline.theme('titleTrigger'),
                        fieldSetTabularInline.state.hidable ? fieldSetTabularInline.theme('titleBarToggle') : '',
                    ]"
                    data-qa="field-set-tabular-inline-title-bar"
                >
                    <span
                        v-if="fieldSetTabularInline.state.hidable"
                        :class="[
                            fieldSetTabularInline.theme('toggleIndicator'),
                            { '-rotate-90': !fieldSetTabularInline.state.internalVisible },
                        ]"
                        data-qa="field-set-tabular-inline-header-toggle"
                        aria-hidden="true"
                    >
                        <!-- @slot [toggle-button, fieldset-toggle-button, field(fieldName)toggle-button] Replaces the disclosure indicator inside the title bar. The bar itself drives the toggle. -->
                        <slot
                            :class="fieldSetTabularInline.theme('toggleButton')"
                            :field-props="fieldSetTabularInline.state.computedFieldProps"
                            :label="fieldSetTabularInline.state.internalVisible ? 'Hide' : 'Show'"
                            :name="fieldSetTabularInline.resolvedSlotNames['toggle-button'].name"
                        >
                            <component
                                :is="icon('chevronDown').component"
                                v-if="icon('chevronDown')"
                                v-bind="icon('chevronDown').props"
                            />
                        </slot>
                    </span>
                    <span :class="fieldSetTabularInline.theme('title')" data-qa="field-set-tabular-inline-title">
                        <!-- @slot [title, fieldset-title, field(fieldName)title] Replaces the fieldset title/label. -->
                        <slot :name="fieldSetTabularInline.resolvedSlotNames['title'].name">
                            {{ fieldSetTabularInline.fieldSetContext.state.label }}
                        </slot>
                    </span>
                </component>
                <div :class="fieldSetTabularInline.theme('actionBar')" data-qa="field-set-tabular-inline-action-bar">
                    <!-- @slot [create-button, fieldset-create-button, field(fieldName)create-button] Button to add a new tabular inline row, shown in the header. -->
                    <slot
                        v-if="
                            fieldSetTabularInline.state.isTable &&
                            !fieldSetTabularInline.state.computedFieldProps.readOnly &&
                            props.showCreateButton
                        "
                        :class="fieldSetTabularInline.theme('createButton')"
                        :field-props="fieldSetTabularInline.state.computedFieldProps"
                        label="Create"
                        :name="fieldSetTabularInline.resolvedSlotNames['create-button'].name"
                        @click="fieldSetTabularInline.doCreate"
                    >
                        <Button
                            type="button"
                            emphasis="outline"
                            size="sm"
                            :class="fieldSetTabularInline.theme('createButton')"
                            @click="fieldSetTabularInline.doCreate"
                        >
                            Create
                        </Button>
                    </slot>
                </div>
            </div>
            <CollapsibleContent
                :class="fieldSetTabularInline.theme('body')"
                data-flush="true"
                data-qa="field-set-tabular-inline-body"
            >
                <objects-grid
                    :class="fieldSetTabularInline.theme('objectsGrid')"
                    :empty-text="null"
                    :field-classes="{
                        selected_: 'text-center',
                    }"
                    :fields="fieldSetTabularInline.state.computedFieldObjects"
                    :objects-in-order="fieldSetTabularInline.fieldSetContext.state.value"
                    :lookup-key="fieldSetTabularInline.state.lookupKey"
                    :row-attrs="rowAttrsFn"
                    :table-breakpoint="$attrs.tableBreakpoint || 'lg'"
                    v-bind="omit($attrs, ['class', 'hidden'])"
                    @update:is-table="fieldSetTabularInline.handleIsTableUpdate"
                >
                    <template
                        v-for="fieldObj in fieldSetTabularInline.state.fieldObjects"
                        :key="fieldObj.name"
                        #[`header(${fieldObj.name})`]="headerSlotProps"
                    >
                        <!-- @slot [header(fieldName)] Override the header label cell for a specific column. -->
                        <slot :name="`header(${fieldObj.name})`" v-bind="headerSlotProps">
                            <!-- Mirrors the ObjectsGrid header defaults: card layout carries the header class and data-card-header, table layout does not. -->
                            <div
                                v-if="headerSlotProps.isCardLayout"
                                :class="headerSlotProps.class"
                                :data-card-header="headerSlotProps.dataCardHeader"
                            >
                                {{ headerSlotProps.field?.label }}
                            </div>
                            <template v-else>{{ headerSlotProps.field?.label }}</template>
                        </slot>
                    </template>
                    <template #[`field(item-action-bar)`]="objectGridFieldSlotProps">
                        <!-- @slot [item-action-bar] Override the action bar cell rendered in each row. -->
                        <slot name="item-action-bar">
                            <div
                                v-if="
                                    canRemoveRow(objectGridFieldSlotProps.pk) ||
                                    fieldSetTabularInline.state.actions?.length
                                "
                                :class="fieldSetTabularInline.theme('itemActionBar')"
                                data-qa="field-set-tabular-inline-item-action-bar"
                            >
                                <!-- @slot [destroy-button, fieldset-destroy-button, field(fieldName)destroy-button] Button to remove an editable unsaved row. The action prop is undefined when no destroy action is provided. -->
                                <slot
                                    v-if="canRemoveRow(objectGridFieldSlotProps.pk)"
                                    :action="destroyAction"
                                    :label="destroyAction?.label ?? 'Delete'"
                                    :name="fieldSetTabularInline.resolvedSlotNames['destroy-button'].name"
                                    :row-index="objectGridFieldSlotProps.rowIndex"
                                    :selected="
                                        fieldSetTabularInline.state.selected.includes(objectGridFieldSlotProps.rowIndex)
                                    "
                                    :theme="fieldSetTabularInline.theme"
                                    :value="destroyAction?.value"
                                    @click="fieldSetTabularInline.removeObject(objectGridFieldSlotProps.rowIndex)"
                                >
                                    <Button
                                        type="button"
                                        tone="destructive"
                                        emphasis="ghost"
                                        size="sm"
                                        :class="fieldSetTabularInline.theme('destroyButton')"
                                        @click="fieldSetTabularInline.removeObject(objectGridFieldSlotProps.rowIndex)"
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
                                <template v-for="action in fieldSetTabularInline.state.actions">
                                    <template v-if="action.fieldName === 'destroy'">
                                        <!-- @slot [destroy-checkbox, fieldset-destroy-checkbox, field(fieldName)destroy-checkbox] Checkbox to mark an existing tabular inline row for deletion. -->
                                        <slot
                                            v-if="
                                                objectGridFieldSlotProps.pk != null &&
                                                !props.readOnly &&
                                                !fieldSetTabularInline.state.computedFieldProps.readOnly
                                            "
                                            :action="action"
                                            :contextless="true"
                                            label="Destroy?"
                                            :model-value="
                                                fieldSetTabularInline.state.selected.includes(
                                                    objectGridFieldSlotProps.rowIndex,
                                                )
                                            "
                                            :name="fieldSetTabularInline.resolvedSlotNames['destroy-checkbox'].name"
                                            :required="false"
                                            :row-index="objectGridFieldSlotProps.rowIndex"
                                            :theme="fieldSetTabularInline.theme"
                                            :value="action.value"
                                            @update:model-value="
                                                (isSelected) =>
                                                    fieldSetTabularInline.handleSelected(
                                                        isSelected,
                                                        objectGridFieldSlotProps.rowIndex,
                                                    )
                                            "
                                        >
                                            <label :key="action.fieldName">
                                                <widget-checkbox
                                                    :id="`${destroyCheckboxIdPrefix}-${objectGridFieldSlotProps.rowIndex}`"
                                                    :aria-label="`Delete row ${objectGridFieldSlotProps.rowIndex + 1} on save`"
                                                    :contextless="true"
                                                    label="Destroy?"
                                                    :model-value="
                                                        fieldSetTabularInline.state.selected.includes(
                                                            objectGridFieldSlotProps.rowIndex,
                                                        )
                                                    "
                                                    name="destroy-checkbox"
                                                    :required="false"
                                                    size="small"
                                                    :value="String(objectGridFieldSlotProps.rowIndex)"
                                                    @update:model-value="
                                                        (isSelected) =>
                                                            fieldSetTabularInline.handleSelected(
                                                                isSelected,
                                                                objectGridFieldSlotProps.rowIndex,
                                                            )
                                                    "
                                                />
                                                Delete?
                                            </label>
                                        </slot>
                                        <span
                                            v-if="
                                                fieldSetTabularInline.state.selected.includes(
                                                    objectGridFieldSlotProps.rowIndex,
                                                )
                                            "
                                            :key="`destroy-pill-${action.fieldName}-${objectGridFieldSlotProps.rowIndex}`"
                                            :class="fieldSetTabularInline.theme('destroyPill')"
                                            data-qa="field-set-tabular-inline-destroy-pill"
                                            aria-hidden="true"
                                        >
                                            Will destroy
                                        </span>
                                    </template>
                                    <template v-else>
                                        <!-- @slot [item-action-button, fieldset-item-action-button, field(fieldName)item-action-button] Button for a non-destroy row action in the tabular inline. -->
                                        <slot
                                            :name="fieldSetTabularInline.resolvedSlotNames['item-action-button'].name"
                                            v-bind="{
                                                objectGridFieldSlotProps,
                                                action,
                                                fieldSetContextState: fieldSetTabularInline.fieldSetContext.state,
                                                rowValueName: `${fieldSetTabularInline.fieldSetContext.state.name}[${objectGridFieldSlotProps.rowIndex}]`,
                                                doCreate: fieldSetTabularInline.doCreate,
                                            }"
                                        >
                                            <FieldSetInlineActionButton
                                                :action="action"
                                                :action-context="{
                                                    objectGridFieldSlotProps,
                                                    fieldSetContextState: fieldSetTabularInline.fieldSetContext.state,
                                                    rowValueName: `${fieldSetTabularInline.fieldSetContext.state.name}[${objectGridFieldSlotProps.rowIndex}]`,
                                                    doCreate: fieldSetTabularInline.doCreate,
                                                }"
                                            />
                                        </slot>
                                    </template>
                                </template>
                            </div>
                        </slot>
                    </template>
                    <template
                        v-for="(fieldObj, foIndex) in fieldSetTabularInline.state.fieldObjects"
                        :key="`${fieldObj.name}-${objectGridFieldSlotProps.rowIndex}-${objectGridFieldSlotProps.columnIndex}`"
                        #[`field(${fieldObj.name})`]="objectGridFieldSlotProps"
                    >
                        <a
                            v-if="foIndex === 0"
                            :id="`field-set-tabular-inline-anchor-${fieldObj.name}-${objectGridFieldSlotProps.rowIndex}`"
                            :ref="(el) => fieldSetTabularInline.refFn(el)"
                            data-qa="field-set-tabular-inline-anchor"
                            :data-row-index="objectGridFieldSlotProps.rowIndex"
                        />
                        <field-renderer
                            :hidden="false"
                            hide-label
                            :form-model="fieldSetTabularInline.formModel"
                            :form-model-name="fieldObj.name"
                            :object-grid-field-slot-props="{
                                ...objectGridFieldSlotProps,
                                doCreate: fieldSetTabularInline.doCreate,
                            }"
                        >
                            <template
                                v-for="slotName in fieldSetTabularInline.state.remainingSlotNames"
                                #[slotName]="slotProps"
                            >
                                <slot :name="slotName" v-bind="slotProps" />
                            </template>
                        </field-renderer>
                    </template>

                    <template #row-after-objects="slotProps">
                        <div
                            v-if="
                                !fieldSetTabularInline.state.isTable &&
                                !fieldSetTabularInline.state.computedFieldProps.readOnly &&
                                fieldSetTabularInline.state.showCreateButton
                            "
                            key="create-row"
                            :class="combineClasses(fieldSetTabularInline.theme('createButtonCard'), slotProps.class)"
                            data-qa="field-set-tabular-inline-create-row"
                            role="row"
                        >
                            <!-- @slot [create-button-inline, fieldset-create-button-inline, field(fieldName)create-button-inline] Inline create button shown as a card-layout row. -->
                            <slot
                                :class="fieldSetTabularInline.theme('inLineCreateButton')"
                                :field-props="fieldSetTabularInline.state.computedFieldProps"
                                label="Create"
                                :name="fieldSetTabularInline.resolvedSlotNames['create-button-inline'].name"
                                @click="fieldSetTabularInline.doCreate"
                            >
                                <Button
                                    type="button"
                                    emphasis="ghost"
                                    size="sm"
                                    :class="fieldSetTabularInline.theme('inLineCreateButton')"
                                    @click="fieldSetTabularInline.doCreate"
                                >
                                    Create
                                </Button>
                            </slot>
                        </div>
                    </template>
                </objects-grid>
                <!-- @slot [empty-state, fieldset-empty-state, field(fieldName)empty-state] Replaces the dashed-border empty-state block shown when there are no rows. -->
                <slot
                    v-if="showEmptyState"
                    :class="fieldSetTabularInline.theme('emptyState')"
                    :name="fieldSetTabularInline.resolvedSlotNames['empty-state'].name"
                >
                    <div
                        :class="fieldSetTabularInline.theme('emptyState')"
                        data-qa="field-set-tabular-inline-empty-state"
                    >
                        <component
                            :is="icon('empty').component"
                            v-if="icon('empty')"
                            :class="fieldSetTabularInline.theme('emptyStateIcon')"
                            v-bind="icon('empty').props"
                            aria-hidden="true"
                        />
                        <p :class="fieldSetTabularInline.theme('emptyStateTitle')">
                            No {{ fieldSetTabularInline.fieldSetContext.state.label }} yet
                        </p>
                        <p
                            v-if="
                                !fieldSetTabularInline.state.computedFieldProps.readOnly &&
                                fieldSetTabularInline.state.showCreateButton
                            "
                            :class="fieldSetTabularInline.theme('emptyStateDesc')"
                        >
                            Click Create to add one.
                        </p>
                    </div>
                </slot>
            </CollapsibleContent>
            <div
                v-if="hasChoresContent || fieldSetTabularInline.resolvedSlotNames['field-set-level-chores'].exists"
                :class="fieldSetTabularInline.theme('choresPanel')"
                data-qa="field-set-tabular-inline-chores"
            >
                <!-- @slot [field-set-level-chores, fieldset-field-set-level-chores, field(fieldName)field-set-level-chores] Replaces the validation block rendered below the rows. -->
                <slot :name="fieldSetTabularInline.resolvedSlotNames['field-set-level-chores'].name">
                    <FieldDescription v-if="fieldSetTabularInline.fieldSetContext.state.help">
                        {{ fieldSetTabularInline.fieldSetContext.state.help }}
                    </FieldDescription>
                    <FieldMessage :messages="Object.values(fieldSetTabularInline.fieldSetContext.state.errors)" />
                    <FieldMessage
                        v-if="Object.keys(fieldSetTabularInline.fieldSetContext.state.messages).length"
                        severity="warning"
                        :messages="Object.values(fieldSetTabularInline.fieldSetContext.state.messages)"
                    />
                </slot>
            </div>
        </div>
    </Collapsible>
</template>
