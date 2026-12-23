<script setup>
import ActionSet from "@vueda/controls/action-set/ActionSet.vue";
import Checkbox from "@vueda/controls/checkbox/Checkbox.vue";
import InputGroup from "@vueda/controls/input-group/InputGroup.vue";
import InputGroupButton from "@vueda/controls/input-group/InputGroupButton.vue";
import InputGroupInput from "@vueda/controls/input-group/InputGroupInput.vue";
import BulkActionsMenu from "@vueda/display/bulk-actions/BulkActionsMenu.vue";
import ConstraintsBar from "@vueda/display/constraints-bar/ConstraintsBar.vue";
import ErrorDisplay from "@vueda/display/error-display/ErrorDisplay.vue";
import FieldPickerMenuList from "@vueda/display/field-picker/FieldPickerMenuList.vue";
import ResponsiveMenu from "@vueda/display/responsive-menu/ResponsiveMenu.vue";
import ScopeGroup from "@vueda/display/scope/ScopeGroup.vue";
import SortControl from "@vueda/display/sort/SortControl.vue";
import SortGroup from "@vueda/display/sort/SortGroup.vue";
import FilterGroup from "@vueda/form/filter/FilterGroup.vue";
import FormMessage from "@vueda/form/form-model/FormMessage.vue";
import LinkModelView from "@vueda/navigation/link-model-view/LinkModelView.vue";
import PaginationFooter from "@vueda/navigation/pagination/PaginationFooter.vue";
import ObjectsGrid from "@vueda/objects-grid/ObjectsGrid.vue";
import ObjectsGridBodyCell from "@vueda/objects-grid/ObjectsGridBodyCell.vue";
import PageActions from "@vueda/shell/page-title/PageActions.vue";
import StickyChrome from "@vueda/shell/sticky/StickyChrome.vue";
import "@vueda/theme/vueda-tailwind/views/ViewList.theme.js";
import { ICON_OVERRIDE_PROPS, useIcons } from "@vueda/use/useIcons.js";
import { usePageTitle } from "@vueda/use/usePageTitle.js";
import { useSlotNameResolver } from "@vueda/use/useSlotNameResolver.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { useViewList } from "@vueda/use/useViewList.js";
import { groupEmphasis } from "@vueda/utils/actionVariant.js";
import { getCRUDName } from "@vueda/utils/case.js";
import { availableColumns } from "@vueda/utils/columnLookups.js";
import { DEFAULT_PAGE_SIZE, DEFAULT_PAGE_SIZE_OPTIONS } from "@vueda/utils/constants.js";
import { lookupFieldOf, lookupValueOf } from "@vueda/utils/lookupValues.js";
import omit from "lodash-es/omit.js";
import {
    computed,
    nextTick,
    onMounted,
    reactive,
    readonly,
    ref,
    toRef,
    toRefs,
    useSlots,
    useTemplateRef,
    watch,
} from "vue";
import { useRoute } from "vue-router";

/**
 * Full-page list view for a Django model. Renders a paginated, sortable, and searchable data grid with support
 * for column hiding, filter groups, bulk actions, targetless actions, workflow transitions, column totals, and
 * switching between paginated and show-all display. Persists sort order, visible columns, and active filters
 * across page visits via the list preference store.
 *
 * Bulk actions and workflow transitions follow the grid's layout. The table layout shows them as buttons in a bar
 * below the grid while rows are selected. The card layout lists them in a
 * {@api vue:component:BulkActionsMenu} in the toolbar, after Sort.
 */

defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    ...ICON_OVERRIDE_PROPS,
    /** Django app label that owns the model. */
    app: {
        type: String,
        required: true,
    },
    /** Django model name used to resolve API endpoints and configuration. */
    model: {
        type: String,
        required: true,
    },
    /**
     * Field names to fetch. When empty, the list fetches the `displayFields` names. When those are empty too, it
     * fetches the model config's `fetchFields`.
     */
    fetchFields: {
        type: Array,
        default: () => [],
    },
    /** Field names to show as columns, in order. When empty, the model config's `displayFields` apply. */
    displayFields: {
        type: Array,
        default: () => [],
    },
    /**
     * Per-field overrides by field name, such as `{ status: { label: "State" } }`. Each field's details
     * are its model config `fieldDetails` entry with this entry laid on top, so a key set here replaces
     * the model config's value for that key. The columns and the sort controls both use these details.
     */
    fieldDetails: {
        type: Object,
        default: () => ({}),
    },
    /**
     * Per-field list column adapter overrides. Each value is a component, a
     * `() => component` function, or a string key into `availableColumns`. Takes
     * precedence over `modelConfig.config.columnComponents` and type defaults;
     * a consumer `#field(<col>)` slot still wins over both.
     */
    columnComponents: {
        type: Object,
        default: () => ({}),
    },
    /** Per-field props forwarded to the resolved list column adapter. */
    columnProps: {
        type: Object,
        default: () => ({}),
    },
    /** Rules mapping related object keys to fetch data alongside each list row. */
    relatedObjectsRules: {
        type: Object,
        default: () => ({}),
    },
    /** Rules mapping calculated object keys to derive computed data alongside each list row. */
    calculatedObjectsRules: {
        type: Object,
        default: () => ({}),
    },
    /** Additional query parameters merged into every API request. */
    params: {
        type: Object,
        default: () => ({}),
    },
    /**
     * Declares which `params` keys are shown as scopes in the constraints band, keyed by `params` key:
     * `{ [key]: { label?, clearable? } }`. A declared key is shown while `params` carries a value for
     * it. `label` defaults to the filter's metadata label (or the key) with its value; `clearable`
     * defaults to true. Clearing emits `clear-scope`; the caller removes those keys from `params`.
     * Undeclared `params` keys stay plain request parameters.
     */
    scopes: {
        type: Object,
        default: () => ({}),
    },
    // as long as there are no collisions, $attrs can be used to pass through any other props to objects-grid
    /** Tailwind breakpoint at which the layout switches from card to table view. */
    tableBreakpoint: {
        type: String,
        default: "lg",
    },
    /** Extra synthetic field objects appended to the field list (e.g. the `selected_` checkbox column). */
    extraFieldObjects: {
        type: Array,
        default: () => [
            {
                name: `selected_`,
                extra: true,
                label: "Selected",
            },
        ],
    },
    /** List of field names to show as filters; overrides the server-provided list when set. */
    filterables: {
        type: Array,
        default: undefined,
    },
    /** Per-field filter detail overrides merged with server-provided configuration. */
    filterableDetails: {
        type: Object,
        default: () => ({}),
    },
    /** Rows-per-page options offered by the pagination footer; the final `"all"` entry loads every page at once. */
    pageSizeOptions: {
        type: Array,
        default: () => [...DEFAULT_PAGE_SIZE_OPTIONS],
    },
    /** Initial rows-per-page when no preference is stored (a number, or `"all"`). A stored preference overrides it. */
    defaultPageSize: {
        type: [Number, String],
        default: DEFAULT_PAGE_SIZE,
    },
    /**
     * When true, displays the total record count in the pagination bar. Overrides the model
     * config's `showTotalRecordNum`; when unset, the model config decides, defaulting to true.
     */
    showTotalRecordNum: {
        type: Boolean,
        default: undefined,
    },
    /**
     * When true, shows a Columns menu in the toolbar so users can hide individual columns.
     * Overrides the model config's `allowColumnHiding`; when unset, the model config decides,
     * defaulting to false.
     */
    allowColumnHiding: {
        type: Boolean,
        default: undefined,
    },
    /** Action names promoted to the filled hero CTA in the page title; defaults to the `create` action. */
    primaryActions: {
        type: Array,
        default: undefined,
    },
    ...THEME_OVERRIDE_PROPS,
});

const { modelConfig, list, actions, search, sort, columns, pagination, filter, scope } = useViewList(props);

// Contribute the page title and loading state to the layout's PageTitle display.
usePageTitle(() => ({ title: list.titleStr, loading: list.instanceList.state.loading }));

const slots = useSlots();
const icon = useIcons("ViewList", props);

// Only known display-only adapters can be wrapped. Relation links and custom
// adapters may contain interactive controls and must keep their own navigation.
const detailLinkAdapters = new Set([
    availableColumns.ColumnText,
    availableColumns.ColumnBoolean,
    availableColumns.ColumnDateTime,
    availableColumns.ColumnDuration,
    availableColumns.ColumnJson,
]);

/**
 * @param {string} name
 * @param {import('@vueda/utils/resolveColumnComponents.js').ResolvedColumn} resolved
 * @param {{obj?: {available_actions?: string[]}}} cell
 * @returns {'update'|'read'|null}
 */
const detailLinkView = (name, resolved, cell) => {
    if (
        name !== modelConfig.config.detailLinkField ||
        !detailLinkAdapters.has(resolved.component) ||
        lookupValueOf(modelConfig.info, cell.obj) == null
    ) {
        return null;
    }
    const available = cell.obj?.available_actions;
    if (!Array.isArray(available)) {
        return null;
    }
    return available.includes("update") ? "update" : available.includes("retrieve") ? "read" : null;
};

// Teleport target in the under-actions bar that the FilterGroup's add-filter
// trigger teleports into, so the trigger sits in the toolbar while its popover
// state stays owned by FilterGroup.
const filterTriggerZone = ref(null);

// The shared constraints band hosts the scope chips, the filter chips, and the
// sort chips. `hasScopes`, `hasFilters`, and `hasSorts` drive band visibility and
// the dividers. Each group owns its own clear control.
const hasScopes = computed(() => scope.scopes.length > 0);
const hasFilters = computed(() => (filter.state.addedFilters?.length || 0) > 0);
const hasSorts = computed(() => (sort.sorting.state.sorted?.length || 0) > 0);

// The default `selected_` column only has content when the list offers something to do with a
// selection. Without bulk actions or transitions, and without a consumer `field(selected_)` slot,
// its card-layout label and value are hidden so each card does not open with an empty row.
const hasSelectableActions = computed(() => actions.bulkActions.size > 0 || actions.availableTransitions.size > 0);
const hideEmptySelectionCard = computed(() => !hasSelectableActions.value && !slots["field(selected_)"]);

// The card layout offers the selection actions from the toolbar's BulkActionsMenu. The menu appears once
// both sources of actions first settle for the current app and model, so it shows its full set from the
// start. A later reload of either source, such as a user-store request during navigation, leaves it in place.
const actionsLoaded = ref(false);
watch(
    () => actions.settled,
    (settled) => {
        if (settled) {
            actionsLoaded.value = true;
        }
    },
    { immediate: true },
);
watch([() => props.app, () => props.model], () => {
    actionsLoaded.value = false;
});
const showBulkActionsMenu = computed(() => !sort.isTable && actionsLoaded.value && hasSelectableActions.value);
const actionMenuEntries = (names) =>
    [...names].map((name) => ({ value: name, label: actions.buttonSlotProps[name]?.label }));
const bulkActionMenuEntries = computed(() => actionMenuEntries(actions.bulkActions));
const transitionMenuEntries = computed(() => actionMenuEntries(actions.availableTransitions));
const pickBulkAction = (name) => actions.buttonSlotProps[name]?.click();

// A layout switch swaps the BulkActionsMenu for the bulk actions bar, or back. The selection lives in
// `useViewList` and carries over, the menu closes as it unmounts, and focus that was on one control
// moves to the one that replaces it. The watcher runs before the render, while the old control still
// holds focus.
const actionsMenu = useTemplateRef("actionsMenu");
const bulkActionsBar = useTemplateRef("bulkActionsBar");
watch(
    () => sort.isTable,
    async (isTable) => {
        const focusWasOnMenu = Boolean(actionsMenu.value?.hasFocus());
        const focusWasOnBar = Boolean(bulkActionsBar.value?.contains(document.activeElement));
        await nextTick();
        if (isTable && focusWasOnMenu) {
            bulkActionsBar.value?.querySelector('[data-qa="view-list-action-buttons"] button')?.focus();
        } else if (!isTable && focusWasOnBar) {
            actionsMenu.value?.focus();
        }
    },
);

// The column menu lists every column and checks the visible ones. It stays open while the reader picks.
const columnMenuItems = computed(() =>
    columns.columnOptions.map((option) => ({ ...option, checked: columns.columns.includes(option.value) })),
);
const toggleColumn = (name) => {
    columns.columns = columns.columns.includes(name)
        ? columns.columns.filter((column) => column !== name)
        : [...columns.columns, name];
};

const targetlessActionButtonSlotName = useSlotNameResolver(["targetless-action-button", "button"]);
const bulkActionButtonSlotName = useSlotNameResolver(["bulk-action-button", "button"]);
const workflowActionButtonSlotName = useSlotNameResolver(["workflow-action-button", "button"]);

const themeOverride = computed(() => props.themeOverride?.["ViewList"]);
const theme = useTheme(
    "ViewList",
    props,
    reactive({
        ...toRefs(props),
        loading: computed(() => list.loading),
        errored: computed(() => list.errored),
        error: computed(() => list.error),
    }),
);

// Whether the page-title group holds a primary action. The bulk-selection bar never does.
const targetlessHasPrimary = computed(() => actions.primaryActions.size > 0);

// Share placement sizing, emphasis, and theme classes with both default buttons and slot replacements.
const themedButtonSlotProps = computed(() => {
    const result = {};
    for (const [key, value] of Object.entries(actions.buttonSlotProps)) {
        const isBulk = actions.bulkActions.has(key) || actions.availableTransitions.has(key);
        let emphasis;
        if (isBulk) {
            emphasis = groupEmphasis(false);
        } else if (actions.primaryActions.has(key)) {
            emphasis = "fill";
        } else {
            emphasis = groupEmphasis(targetlessHasPrimary.value);
        }
        result[key] = {
            ...value,
            ...(isBulk ? { size: "sm" } : {}),
            primary: actions.primaryActions.has(key),
            emphasis,
            class: isBulk ? theme("bulkActionButton") : theme("targetlessActionButton"),
        };
    }
    return result;
});

const themedSearchSlotProps = computed(() => ({
    ...search.searchSlotProps,
    searchInputClass: theme("searchInput"),
}));

const emit = defineEmits([
    /** Emitted once on mount with a live ref to the selected rows' lookup values (`actions.selectedObjects`). */
    "selected",
    /** Emitted once on mount with a live ref to the active sort order (`sort.sorting.state.sorted`). */
    "sorted",
    /** Emitted once on mount with a live ref to the raw fetched objects (`list.instanceList.state.objects`). */
    "objects",
    /** Emitted once on mount with a live ref to the current object ordering (`list.instanceList.state.order`). */
    "order",
    /** Emitted once on mount with a live ref to the combined loading state (`list.loading`). */
    "loading",
    /** Emitted once on mount with a live ref to the fetched related objects. */
    "related-objects",
    /** Emitted once on mount with a live ref to the fetched calculated objects. */
    "calculated-objects",
    /** Emitted once on mount with a live ref to the active-filter list (`filter.state.addedFilters`). */
    "filtered",
    /** Emitted once on mount with a live ref to the current route query. */
    "query-change",
    /** Forwarded from FilterGroup when a filter form popover should close. */
    "hide-filter-form",
    /**
     * Emitted with `{ name, keys }` when the reader clears a `params` key declared through the `scopes` prop.
     * The prop is left unchanged: the caller removes `keys` from `params`, which removes the scope
     * from the request and the constraints band.
     */
    "clear-scope",
]);

const route = useRoute();

// URL scopes are removed from the route here; params scopes belong to the caller, which is asked
// to remove their keys from `params`. A scope declared with `clearable: false` stays in place.
const clearScopes = (scopes) => {
    const clearable = scopes.filter((s) => s.clearable);
    const urlScopeNames = clearable.filter((s) => s.source === "url").map((s) => s.name);
    if (urlScopeNames.length) {
        scope.clearUrlScopes(urlScopeNames);
    }
    for (const s of clearable) {
        if (s.source === "params") {
            emit("clear-scope", { name: s.name, keys: [...s.keys] });
        }
    }
};

onMounted(() => {
    emit(
        "objects",
        toRef(() => list.instanceList.state.objects),
    );
    emit(
        "order",
        toRef(() => list.instanceList.state.order),
    );
    emit(
        "sorted",
        toRef(() => sort.sorting.state.sorted),
    );
    emit(
        "filtered",
        toRef(() => filter.state.addedFilters),
    );
    emit(
        "query-change",
        toRef(() => route.query),
    );
    emit("selected", readonly(toRef(actions, "selectedObjects")));
    emit("loading", list.loading);
    emit("related-objects", readonly(list.instanceList.state.relatedObjects));
    emit("calculated-objects", readonly(list.instanceList.state.calculatedObjects));
});
</script>
<template>
    <div :style="theme.hideStyle?.value">
        <!-- Targetless (list-level) actions teleport into the layout's PageTitle action zone. -->
        <page-actions>
            <action-set :has-primary="targetlessHasPrimary">
                <slot name="targetless-action-buttons" :targetless-actions="actions.targetlessActions">
                    <template
                        v-for="actionName in actions.targetlessActions"
                        :key="getCRUDName({ app: app, model: model, view: actionName })"
                    >
                        <!-- @slot [targetless-action-button, button] Replaces an individual targetless action button. The slot props include the resolved `emphasis`, and `primary` for a promoted action such as Create. `primary` is a `LinkModelView` prop: binding the slot props onto `LinkModelView` renders the same button as the default. -->
                        <slot :name="targetlessActionButtonSlotName.name" v-bind="themedButtonSlotProps[actionName]">
                            <link-model-view button v-bind="themedButtonSlotProps[actionName]" />
                        </slot>
                    </template>
                </slot>
            </action-set>
        </page-actions>
        <!-- Under-actions toolbar: teleports into the sticky-stack top zone (reveals on scroll up)
             when a StickyStackProvider is present, otherwise renders inline here. In the card layout
             it holds the BulkActionsMenu trigger and its selection count, so it stays revealed
             while rows are selected. -->
        <sticky-chrome
            zone="top"
            :reveal="!sort.isTable && actions.selectedObjects.length > 0 ? 'always' : 'scroll-up'"
        >
            <div :class="theme('underActionsBar')" data-qa="view-list-under-actions">
                <div :class="theme('filterControls')" data-qa="view-list-filter-controls">
                    <!-- FilterGroup's add-filter trigger teleports into this zone. -->
                    <div
                        ref="filterTriggerZone"
                        :class="theme('filterTriggerZone')"
                        data-qa="view-list-filter-trigger"
                    />
                    <sort-control
                        v-if="sort.canShowSorter"
                        :field-details="sort.fieldDetails"
                        :sortables="sort.sortablesList"
                        :sorted="sort.sorting.state.sorted"
                        @update:sorted="sort.sorting.updateSorted"
                    >
                        <template v-for="(_, slot) in slots" #[slot]="slotProps">
                            <slot :name="slot" v-bind="slotProps || {}" />
                        </template>
                    </sort-control>
                    <bulk-actions-menu
                        v-if="showBulkActionsMenu"
                        ref="actionsMenu"
                        :bulk-actions="bulkActionMenuEntries"
                        :transitions="transitionMenuEntries"
                        :selected-count="actions.selectedObjects.length"
                        @pick="pickBulkAction"
                    />
                </div>
                <div :class="theme('listControlBar')">
                    <slot name="search" v-bind="themedSearchSlotProps">
                        <InputGroup>
                            <InputGroupInput
                                :class="theme('searchInput')"
                                :model-value="search.searchSlotProps.listSearch"
                                name="search"
                                placeholder="Search"
                                type="search"
                                @search="search.filterList"
                                @update:model-value="search.searchSlotProps.updateListSearch"
                            />
                            <InputGroupButton @click="search.filterList"> Search </InputGroupButton>
                        </InputGroup>
                    </slot>
                    <slot
                        v-if="allowColumnHiding ?? modelConfig.config?.allowColumnHiding ?? false"
                        name="columns-select"
                        :columns="columns.columns"
                        :options="columns.columnOptions"
                        :loading="list.loading"
                    >
                        <responsive-menu
                            icon="columns"
                            align="end"
                            trigger-qa="view-list-columns-trigger"
                            content-qa="view-list-columns-content"
                        >
                            <template #label>
                                <!-- @slot Replaces the "Columns" label of the column menu, on its trigger and in the heading of the full-screen dialog that opens below the `md` breakpoint. -->
                                <slot name="columns-select-value-label">Columns</slot>
                            </template>
                            <field-picker-menu-list
                                :items="columnMenuItems"
                                qa="view-list-columns"
                                @pick="toggleColumn"
                            />
                        </responsive-menu>
                    </slot>
                </div>
            </div>
        </sticky-chrome>
        <!-- Active-constraints band: scope, filter, and sort chips share one sticky strip, told apart
             by tint. The filter and sort groups teleport their add/edit triggers into the toolbar
             zone above; all chips render here, hosted bare so the band owns the chrome. The band
             collapses when nothing is active; each group owns its own clear control. -->
        <sticky-chrome zone="top" reveal="scroll-up">
            <constraints-bar :scopes-active="hasScopes" :filters-active="hasFilters" :sorts-active="hasSorts">
                <template #scopes>
                    <scope-group hosted :scopes="scope.scopes" @clear="clearScopes">
                        <template v-for="(_, slot) in slots" #[slot]="slotProps">
                            <slot :name="slot" v-bind="slotProps || {}" />
                        </template>
                    </scope-group>
                </template>
                <template #filters>
                    <filter-group
                        v-model="filter.state.addedFilters"
                        hosted
                        :app="props.app"
                        :model="props.model"
                        :view="'list'"
                        :error="list.instanceList.state.error"
                        :errored="list.instanceList.state.errored"
                        :filterables="filter.filterables"
                        :filterable-details="filter.filterableDetails"
                        :valid-filterables="filter.validFilterables"
                        :trigger-target="filterTriggerZone"
                        @hide-filter-form="emit('hide-filter-form', $event)"
                    >
                        <template v-for="(_, slot) in slots" #[slot]="slotProps">
                            <slot :name="slot" v-bind="slotProps || {}" />
                        </template>
                    </filter-group>
                </template>
                <template #sort>
                    <sort-group
                        v-if="sort.canShowSorter"
                        hosted
                        :sorted="sort.sorting.state.sorted"
                        :default-sorted="sort.defaultSorted"
                        :field-details="sort.fieldDetails"
                        @update:sorted="sort.sorting.updateSorted"
                    >
                        <template v-for="(_, slot) in slots" #[slot]="slotProps">
                            <slot :name="slot" v-bind="slotProps || {}" />
                        </template>
                    </sort-group>
                </template>
            </constraints-bar>
        </sticky-chrome>

        <slot name="additional-errors" />
        <error-display
            :error="list.error"
            :errored="list.errored"
            :while-text="list.whileText"
            @dismiss-error="list.dismissError"
        />
        <error-display
            :error="list.columnErrors"
            :errored="list.columnErrors.length > 0"
            data-qa="view-list-column-error"
            while-text="rendering the list columns"
        />
        <slot name="before-list">
            <!-- FormMessage renders only a comment when it has nothing to show; empty:hidden keeps the
                 padding from leaving an 8px strip between the constraints band and the grid. -->
            <div class="max-w-full overflow-x-auto p-1 flex flex-col gap-2 empty:hidden">
                <form-message type="error" />
                <form-message type="message" />
            </div>
        </slot>
        <objects-grid
            v-bind="$attrs"
            :calculated-objects="list.instanceList.state.calculatedObjects"
            :class="theme('objectsGrid')"
            :field-classes="{
                ...($attrs.fieldClasses || {}),
                selected_: theme('selectedCheckbox'),
            }"
            :card-field-classes="{
                ...($attrs.cardFieldClasses || {}),
                ...(hideEmptySelectionCard ? { selected_: 'hidden' } : {}),
            }"
            :card-header-classes="{
                ...($attrs.cardHeaderClasses || {}),
                ...(hideEmptySelectionCard ? { selected_: 'hidden' } : {}),
            }"
            :field-props="{
                pkKey: modelConfig.info?.pk ?? 'id',
                modelInfo: modelConfig.info,
                modelConfig: modelConfig.config,
            }"
            :fields="list.computedFieldObjects"
            :loading="list.loading"
            :objects-in-order="list.instanceList.state.objectsInOrder"
            :pk-key="list.pkKey"
            :lookup-key="lookupFieldOf(modelConfig.info)"
            :related-objects="list.instanceList.state.relatedObjects"
            :table-breakpoint="tableBreakpoint"
            :theme-override="themeOverride"
            @update:is-table="sort.isTable = $event"
        >
            <template
                v-for="slot in Object.keys(slots).filter(
                    (slot) => !list.specialSlots.includes(slot) && !list.columnSlots.includes(slot),
                )"
                #[slot]="slotProps"
            >
                <slot :name="slot" v-bind="slotProps || {}"></slot>
            </template>
            <!-- Type-aware column adapters: inject a default `field(<col>)` per
                 display column. The inner <slot> renders the consumer's own
                 `field(<col>)` slot when provided (highest precedence), else the
                 resolved adapter. Covers both table and card layouts because
                 ObjectsGrid maps `field(<col>)` into both cell types. -->
            <template v-for="(resolved, name) in list.columnComponents" :key="name" #[`field(${name})`]="slotProps">
                <!-- A column whose override failed resolves to a null component, which renders
                     nothing; the column error display above names it. -->
                <slot :name="`field(${name})`" v-bind="slotProps">
                    <link-model-view
                        v-if="detailLinkView(name, resolved, slotProps)"
                        :app="app"
                        :model="model"
                        :pk="String(lookupValueOf(modelConfig.info, slotProps.obj))"
                        :view="detailLinkView(name, resolved, slotProps)"
                    >
                        <component :is="resolved.component" v-bind="{ ...slotProps, ...resolved.props }" />
                    </link-model-view>
                    <component :is="resolved.component" v-else v-bind="{ ...slotProps, ...resolved.props }" />
                </slot>
            </template>
            <template v-for="field in extraFieldObjects" :key="field.name" #[`header(${field.name})`]="slotProps">
                <slot :name="`field(${field.name})`" v-bind="slotProps">
                    <div :class="slotProps.class" :data-card-header="field.name">
                        {{ slotProps.isCardLayout && hasSelectableActions ? field.label : "" }}
                    </div>
                </slot>
            </template>
            <template v-for="field in extraFieldObjects" :key="field.name" #[`field(${field.name})`]="slotProps">
                <slot
                    v-bind="slotProps"
                    :has-selectable-actions="actions.bulkActions.size || actions.availableTransitions.size"
                    :name="`field(${field.name})`"
                >
                    <Checkbox
                        v-if="actions.bulkActions.size || actions.availableTransitions.size"
                        :id="`selected-row-${slotProps.pk}`"
                        :model-value="actions.selectedObjects.includes(lookupValueOf(modelConfig.info, slotProps.obj))"
                        name="selected"
                        @update:model-value="
                            actions.toggleSelectedObject(lookupValueOf(modelConfig.info, slotProps.obj))
                        "
                    />
                </slot>
            </template>
            <template #row-after-objects="slotProps">
                <slot name="row-after-objects" v-bind="slotProps" :column-totals="list.columnTotals">
                    <div
                        v-if="sort.isTable && Object.keys(list.columnTotals).length"
                        :class="slotProps.class"
                        role="row"
                    >
                        <objects-grid-body-cell
                            v-for="(field, index) in list.computedFieldObjects"
                            :key="field.name"
                            :field="field"
                            :obj="{}"
                            :related-object="{}"
                            :calculated-object="{}"
                            :row-index="0"
                            :column-index="index"
                            :row-count="1"
                            :column-count="list.computedFieldObjects.length"
                            :pk-key="list.pkKey"
                            :class="theme('columnTotalCell')"
                        >
                            <template #value>
                                <slot :name="`field(${field.name})totals`" :value="list.columnTotals[field.name]">
                                    {{ list.columnTotals[field.name] ?? "" }}
                                </slot>
                            </template>
                        </objects-grid-body-cell>
                    </div>
                </slot>
            </template>
        </objects-grid>
        <!-- Bulk-actions bar, table layout only: the card layout offers these actions from the toolbar's
             BulkActionsMenu. Teleports into the sticky-stack bottom zone (order -1, so it stacks
             just above the always-pinned pagination footer) when a StickyStackProvider is present,
             otherwise renders inline here below the grid. Living in the bottom zone means selecting
             the first row only grows the document at the bottom (a small scrollbar change) instead
             of shoving the grid down. -->
        <sticky-chrome
            v-if="sort.isTable && actions.selectedObjects.length > 0"
            zone="bottom"
            :order="-1"
            reveal="always"
        >
            <div ref="bulkActionsBar" :class="theme('bulkActionsBar')" data-qa="view-list-bulk-actions">
                <!-- Selection read-out: leads the strip with the live count of selected rows, so the
                     band reads as an active selection even before the eye reaches the action buttons. -->
                <span :class="theme('selectionCount')" data-qa="view-list-selection-count">
                    <component
                        :is="icon('check').component"
                        v-if="icon('check')"
                        v-bind="icon('check').props"
                        :class="theme('selectionCountIcon')"
                        aria-hidden="true"
                    />
                    <strong :class="theme('selectionCountValue')">{{ actions.selectedObjects.length }}</strong>
                    selected
                </span>
                <div :class="theme('actionButtonGroupBar')" data-qa="view-list-action-buttons">
                    <action-set :has-primary="false">
                        <template v-for="actionName in actions.bulkActions" :key="actionName">
                            <!-- @slot [bulk-action-button, button] Replaces an individual bulk action button in the table layout's bulk actions bar. -->
                            <slot :name="bulkActionButtonSlotName.name" v-bind="themedButtonSlotProps[actionName]">
                                <link-model-view
                                    button
                                    :pk="themedButtonSlotProps[actionName].selectedObjects"
                                    v-bind="omit(themedButtonSlotProps[actionName], ['selectedObjects'])"
                                />
                            </slot>
                        </template>
                        <template v-for="actionName in actions.availableTransitions" :key="actionName">
                            <!-- @slot [workflow-action-button, button] Replaces an individual workflow/transition action button in the table layout's bulk actions bar. -->
                            <slot :name="workflowActionButtonSlotName.name" v-bind="themedButtonSlotProps[actionName]">
                                <link-model-view
                                    button
                                    :pk="themedButtonSlotProps[actionName].selectedObjects"
                                    v-bind="omit(themedButtonSlotProps[actionName], ['selectedObjects'])"
                                />
                            </slot>
                        </template>
                    </action-set>
                </div>
            </div>
        </sticky-chrome>
        <!-- Pagination footer: teleports into the sticky-stack bottom zone (always shown) when a
             StickyStackProvider is present, otherwise renders inline here. -->
        <sticky-chrome v-if="pagination.paginateInfo?.totalRecords > 0" zone="bottom" reveal="always">
            <pagination-footer
                v-model:current-page="list.listState.currentPage"
                v-model:per-page="list.listState.perPage"
                :class="theme('paginationFooter')"
                :loading="list.instanceList.state.loading"
                :rows="pagination.paginateInfo?.perPage"
                :total-records="pagination.paginateInfo?.totalRecords"
                :is-table="sort.isTable"
                :page-size-options="pageSizeOptions"
                :show-total-record-num="showTotalRecordNum ?? modelConfig.config?.showTotalRecordNum ?? true"
                data-qa="view-list-pagination"
            >
                <template v-for="(_, slot) in slots" #[slot]="slotProps">
                    <slot :name="slot" v-bind="slotProps || {}" />
                </template>
            </pagination-footer>
        </sticky-chrome>
    </div>
</template>
