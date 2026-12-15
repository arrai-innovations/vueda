<script setup>
import FormModel from "@vueda/form/form-model/FormModel.vue";
import { storeModelInfo } from "@vueda/stores/storeModelInfo.js";
import { useForm } from "@vueda/use/useForm.js";
import { getAppModelDotName } from "@vueda/utils/case.js";

const props = defineProps({
    /** The relation to render: `contacts` holds a list, and `address` holds one object. */
    field: {
        type: String,
        required: true,
        validator: (value) => ["contacts", "address"].includes(value),
    },
    /** The relation's starting value. A row with an `id` renders as saved. */
    value: {
        type: [Array, Object],
        default: null,
    },
    /** A field component name that replaces the default inline layout. */
    fieldComponent: {
        type: String,
        default: undefined,
    },
    /** Props for the inline fieldset. */
    fieldProps: {
        type: Object,
        default: () => ({}),
    },
});

// All editing stays in the local form context.
useForm({ initialValues: { [props.field]: props.value } });

const fieldDetails = {
    contacts: { name: "contacts", label: "Contacts", many: true, readOnly: false, typeSerializer: "ListSerializer" },
    address: {
        name: "address",
        label: "Mailing address",
        many: false,
        required: false,
        readOnly: false,
        typeSerializer: "AddressSerializer",
    },
};
const expansions = [
    {
        name: "contacts",
        // Row values use row-local paths; FormModel qualifies the field names.
        f: {
            name: { value: "name", label: "Name", typeSerializer: "CharField", required: true },
            email: { value: "email", label: "Email", typeSerializer: "EmailField", required: true },
        },
    },
    {
        name: "address",
        f: {
            street: { value: "street", label: "Street", typeSerializer: "CharField", required: true },
            city: { value: "city", label: "City", typeSerializer: "CharField", required: true },
        },
    },
];

// Cache a separate model so these examples resolve offline without changing other demos.
const demoModel = { app: "showcase", model: "supplier" };
storeModelInfo().infos[getAppModelDotName(demoModel)] = {
    appLabel: demoModel.app,
    model: demoModel.model,
    verboseName: "Supplier",
    verboseNamePlural: "Suppliers",
    pk: "id",
    fields: fieldDetails,
    expand: expansions,
    actions: [{ name: "update", detail: true, bulk: false, methodNames: ["put"] }],
    permissions: [],
};
const fieldComponents = props.fieldComponent ? { [props.field]: props.fieldComponent } : {};
const fieldProps = { [props.field]: { hiddenByDefault: "never", ...props.fieldProps } };
</script>

<template>
    <form @submit.prevent>
        <FormModel
            v-bind="demoModel"
            view="update"
            :fields="[field]"
            :expand="[field]"
            :field-components="fieldComponents"
            :field-props="fieldProps"
        />
    </form>
</template>
