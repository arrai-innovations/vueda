<script setup>
import "@vueda/theme/vueda-tailwind/form/FormGrid.theme.js";
import { THEME_OVERRIDE_PROPS, useTheme } from "@vueda/use/useTheme.js";

/**
 * 12-column form-field grid for `ViewCreate`/`ViewUpdate` long-form
 * layouts. Each direct child spans the full width by default. A child with
 * `data-col="3|4|6|8|9"` claims that many columns once the grid reaches the
 * width that the theme sets. The default theme measures the grid's own
 * width, so a narrow grid in a dialog or beside a sidebar keeps one column
 * on a wide window. A span class on a child overrides the full-width default.
 *
 * The default theme's `form-col-3|4|6|8|9|12` classes apply a span at the same
 * width as `data-col`. Use them on `FormModelField` in a `FormModel` `#fields`
 * layout. A `data-col` attribute on `FormModelField` does not reach the
 * field's root element, but its `class` does.
 */
defineOptions({});

const props = defineProps({
    ...THEME_OVERRIDE_PROPS,
    /**
     * Additional CSS classes applied to the grid root.
     *
     * @type {import('vue').HTMLAttributes['class']}
     */
    class: { type: [String, Array, Object], default: undefined },
});

const theme = useTheme("FormGrid", props);
</script>

<template>
    <div
        data-slot="form-grid"
        :class="[theme('root'), props.class]"
        :style="theme.hideStyle?.value"
        data-qa="form-grid"
    >
        <slot />
    </div>
</template>
