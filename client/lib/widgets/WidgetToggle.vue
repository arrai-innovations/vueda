<script setup>
import Switch from "@vueda/controls/switch/Switch.vue";
import BooleanDisplay from "@vueda/display/boolean-display/BooleanDisplay.vue";
import "@vueda/theme/vueda-tailwind/widgets/WidgetToggle.theme.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";
import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { computed, inject } from "vue";

/**
 * A boolean toggle widget that renders a Switch with form field integration.
 * Used for BooleanField when paired with FormField.
 *
 * Beside the switch, the widget shows the word for the current value: `trueLabel` when the switch is on, and
 * `falseLabel` when it is off. When an entry in `options` matches the value, that entry's label replaces the word.
 * `buildForm` passes the field's `displayChoices` as `options`, so the form shows the same word that
 * {@link WidgetBooleanReadOnly} shows in the read view.
 *
 * The word sits outside the switch and carries `aria-hidden="true"`. The switch already reports its state to assistive
 * technology, and its accessible name stays the field label.
 *
 * The widget shows no word when `showValueLabel` is false. It also shows no word when its field renders no layout
 * shell, such as a `FormField` with `hidden`, because the word would then have no field label beside it. Filter fields
 * render that way.
 *
 * `fieldMappings` supplies these props through `widgetProps`, so a project that says "On" and "Off", or that wants no
 * word, sets that once in its own mapping rather than per field.
 */
defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    ...THEME_OVERRIDE_PROPS,
    ...WIDGET_PROPS,
    /** Word shown beside the switch when it is on. */
    trueLabel: {
        type: String,
        default: "Yes",
    },
    /** Word shown beside the switch when it is off. */
    falseLabel: {
        type: String,
        default: "No",
    },
    /** Whether to show the word for the current value beside the switch. */
    showValueLabel: {
        type: Boolean,
        default: true,
    },
    /**
     * Labels for stored values, as `{ label, value }` entries. A matching entry's label replaces the word.
     * `false` means the field has no labels. `buildForm` passes `false` for a field without `displayChoices`.
     */
    options: {
        type: [Array, Boolean],
        default: false,
    },
});
const emit = defineEmits([...WIDGET_EMITS]);
/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldContext = inject(FieldContextSymbol, null);
const widgetContext = useWidget(props, emit);
const theme = useTheme("WidgetToggle", props);

const showsWord = computed(() => props.showValueLabel && fieldContext?.state.rendersShell !== false);
const choiceOptions = computed(() => (Array.isArray(props.options) ? props.options : []));
// An unset value shows the switch off, so the word says off too, rather than the read view's empty-value dash.
const wordValue = computed(() => widgetContext.state.combinedValue ?? false);
</script>
<template>
    <span v-if="showsWord" :class="theme('root')" data-qa="widget-toggle-row">
        <Switch
            :id="fieldContext?.state.fieldId"
            v-model="widgetContext.state.combinedValue"
            :disabled="widgetContext.state.disabled"
            :aria-invalid="widgetContext.state.validationState.invalid || undefined"
            :aria-required="widgetContext.state.required || undefined"
            :name="widgetContext.state.combinedName"
            v-bind="$attrs"
            data-qa="widget-toggle"
            @blur="widgetContext.blur"
            @focus="widgetContext.focus"
        />
        <BooleanDisplay
            :class="theme('valueLabel')"
            :false-label="falseLabel"
            :options="choiceOptions"
            :true-label="trueLabel"
            :value="wordValue"
            aria-hidden="true"
            data-qa="widget-toggle-value-label"
            inline
        />
    </span>
    <Switch
        v-else
        :id="fieldContext?.state.fieldId"
        v-model="widgetContext.state.combinedValue"
        :disabled="widgetContext.state.disabled"
        :aria-invalid="widgetContext.state.validationState.invalid || undefined"
        :aria-required="widgetContext.state.required || undefined"
        :name="widgetContext.state.combinedName"
        v-bind="$attrs"
        data-qa="widget-toggle"
        @blur="widgetContext.blur"
        @focus="widgetContext.focus"
    />
</template>
