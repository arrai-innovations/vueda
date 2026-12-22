<script setup>
import InputGroup from "@vueda/controls/input-group/InputGroup.vue";
import InputGroupAddon from "@vueda/controls/input-group/InputGroupAddon.vue";
import InputGroupInput from "@vueda/controls/input-group/InputGroupInput.vue";
import Input from "@vueda/controls/input/Input.vue";
import { WIDGET_EMITS, WIDGET_PROPS, useWidget } from "@vueda/use/useWidget.js";
import { FieldContextSymbol } from "@vueda/utils/symbols.js";
import { inject, ref, watch } from "vue";

/**
 * A text input for a decimal value, such as a `DecimalField`. The value stays a string from load to submit, so it
 * keeps every digit that the server sends or the user types.
 *
 * The input shows a value with at least `decimalPlaces` fraction digits, padding it with zeros. It accepts only
 * digits, one decimal point, and a leading minus sign. When the user leaves an input that they edited, the widget pads
 * the typed number to `decimalPlaces` digits. It never rounds: a value with more digits than the field allows reaches
 * the server as typed, and the server's validation error names the limit. Focusing and leaving the input without
 * typing leaves the value unchanged.
 */
defineOptions({
    inheritAttrs: false,
});
const props = defineProps({
    ...WIDGET_PROPS,
    /**
     * The number of fraction digits that the input shows and pads a typed value to. The form sets it from the
     * field's `decimal_places`. When it is unset, the input shows the value's own digits.
     */
    decimalPlaces: { type: Number, default: undefined },
    /** Unit label displayed as a suffix addon (e.g. "CAD", "kg"). */
    unit: { type: String, default: undefined },
});
const emit = defineEmits([...WIDGET_EMITS]);
/** @type {import('@vueda/use/useField.js').FieldContext|null} */
const fieldContext = inject(FieldContextSymbol, null);
const widgetContext = useWidget(props, emit);

const PARTIAL_DECIMAL = /^-?\d*\.?\d*$/;
const COMPLETE_DECIMAL = /^-?(\d+\.?\d*|\.\d+)$/;

/**
 * Pad a decimal string with zeros to `decimalPlaces` fraction digits. A value that already has that many digits or
 * more, or that is not a complete decimal, comes back unchanged.
 *
 * @param {string} text - The decimal string.
 * @returns {string} The padded string.
 */
function padFraction(text) {
    if (!COMPLETE_DECIMAL.test(text)) {
        return text;
    }
    const [whole, fraction = ""] = text.split(".");
    const sign = whole.startsWith("-") ? "-" : "";
    const digits = sign ? whole.slice(1) : whole;
    const places = props.decimalPlaces ?? 0;
    const padded = fraction.length < places ? fraction.padEnd(places, "0") : fraction;
    return `${sign}${digits || "0"}${padded ? `.${padded}` : ""}`;
}

/**
 * Turn a form value into the text that the input shows.
 *
 * @param {*} value - The form value.
 * @returns {string} The display text. It is empty for a missing value.
 */
function toText(value) {
    if (value === null || value === undefined || value === "") {
        return "";
    }
    return padFraction(String(value));
}

const text = ref(toText(widgetContext.state.combinedValue));
/** The value that this widget last wrote, so that its own writes do not reformat the text while the user types. */
let written;
/** Whether the user typed since the input gained focus. */
let edited = false;

watch(
    () => widgetContext.state.combinedValue,
    (value) => {
        if (value !== written) {
            text.value = toText(value);
        }
    },
);

/**
 * Write the input's text to the form value. Empty text writes `null`.
 *
 * @param {string} value - The input's text.
 */
function writeText(value) {
    const trimmed = value.trim();
    written = trimmed === "" ? null : trimmed;
    widgetContext.state.combinedValue = written;
}

/**
 * Reject a keystroke or paste that would make the text anything other than a partial decimal.
 *
 * @param {InputEvent} event - The `beforeinput` event.
 */
function onBeforeInput(event) {
    if (event.isComposing || !event.data) {
        return;
    }
    const target = /** @type {HTMLInputElement} */ (event.target);
    const next =
        target.value.slice(0, target.selectionStart ?? undefined) +
        event.data +
        target.value.slice(target.selectionEnd ?? undefined);
    if (!PARTIAL_DECIMAL.test(next.trim())) {
        event.preventDefault();
    }
}

/**
 * @param {string} value - The input's new text.
 */
function onUpdate(value) {
    edited = true;
    text.value = value;
    writeText(value);
}

function onFocus() {
    edited = false;
    widgetContext.focus();
}

function onBlur() {
    if (edited) {
        const padded = padFraction(text.value.trim());
        if (padded !== text.value) {
            text.value = padded;
            writeText(padded);
        }
        edited = false;
    }
    widgetContext.blur();
}
</script>
<template>
    <InputGroup v-if="unit">
        <InputGroupInput
            :id="fieldContext?.state.fieldId"
            :model-value="text"
            type="text"
            inputmode="decimal"
            autocomplete="off"
            :disabled="widgetContext.state.disabled"
            :aria-invalid="widgetContext.state.validationState.invalid || undefined"
            :data-warning="widgetContext.state.validationState.warning || undefined"
            :aria-required="widgetContext.state.required || undefined"
            :name="widgetContext.state.combinedName"
            v-bind="$attrs"
            data-qa="widget-decimal-input"
            @update:model-value="onUpdate"
            @beforeinput="onBeforeInput"
            @blur="onBlur"
            @focus="onFocus"
        />
        <InputGroupAddon align="inline-end">
            {{ unit }}
        </InputGroupAddon>
    </InputGroup>
    <Input
        v-else
        :id="fieldContext?.state.fieldId"
        :model-value="text"
        type="text"
        inputmode="decimal"
        autocomplete="off"
        :disabled="widgetContext.state.disabled"
        :aria-invalid="widgetContext.state.validationState.invalid || undefined"
        :data-warning="widgetContext.state.validationState.warning || undefined"
        :aria-required="widgetContext.state.required || undefined"
        :name="widgetContext.state.combinedName"
        v-bind="$attrs"
        data-qa="widget-decimal-input"
        @update:model-value="onUpdate"
        @beforeinput="onBeforeInput"
        @blur="onBlur"
        @focus="onFocus"
    />
</template>
