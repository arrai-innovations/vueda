import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import FormField from "@vueda/form/form-model/FormField.vue";
import { useForm } from "@vueda/use/useForm.js";
import { ConfirmationRequiredError } from "@vueda/utils/errors.js";
import ActionForm from "@vueda/views/ActionForm.vue";
import WidgetTextInput from "@vueda/widgets/WidgetTextInput.vue";
import { createPinia } from "pinia";
import { page, userEvent } from "vitest/browser";
import { defineComponent, h, reactive } from "vue";

// A failing test still unmounts, so its dialog never leaks into the next test.
enableAutoUnmount(afterEach);

const MRR_WARNING = "MRR dropped by more than half.";
const ACCOUNT_WARNING = "This account has open invoices.";

// Every run answers like a server that needs the warnings confirmed: a 409 with one warning on each field.
const warnOnEveryRun = () =>
    Promise.reject(
        new ConfirmationRequiredError({
            confirmation_required: true,
            digest: "warnings-digest",
            warnings: { mrr: [MRR_WARNING], account: [ACCOUNT_WARNING] },
        }),
    );

/**
 * Mounts a real ActionForm with two text fields, so the field widgets, the Enter key's form submission, and
 * FormConfirmDialog's focus handling all run as they do in an application.
 */
const mountForm = async () => {
    const wrapper = mount(
        defineComponent({
            setup() {
                useForm(reactive({ initialValues: { mrr: "1200", account: "Acme" } }));
                return () =>
                    h(
                        ActionForm,
                        { runAction: warnOnEveryRun, hasInput: true },
                        {
                            "action-form-inner": () => [
                                h(FormField, { name: "mrr", label: "MRR" }, () => h(WidgetTextInput)),
                                h(FormField, { name: "account", label: "Account" }, () => h(WidgetTextInput)),
                            ],
                        },
                    );
            },
        }),
        { attachTo: document.body, global: { plugins: [createPinia()] } },
    );
    await flushPromises();
    return wrapper;
};

// A required field's label ends with its required marker, so the label matches by prefix.
const input = (label) => page.getByLabelText(label, { exact: false });
// The text of the field's whole block: its label, input, and the messages under it.
const fieldText = (label) => input(label).element().closest('[data-qa="form-field"]').textContent;
const dialog = () => page.getByRole("alertdialog");

describe("confirmation warnings on form fields", () => {
    it("keeps the warning on the field that submitted with Enter while the dialog is open", async () => {
        await mountForm();
        await userEvent.fill(input("MRR"), "500");
        await userEvent.keyboard("{Enter}");

        await expect.element(dialog()).toBeVisible();
        await expect.poll(() => dialog().element().contains(document.activeElement)).toBe(true);
        await expect.poll(() => dialog().element().textContent).toContain(MRR_WARNING);
        await expect.poll(() => fieldText("MRR")).toContain(MRR_WARNING);
        await expect.poll(() => fieldText("Account")).toContain(ACCOUNT_WARNING);
    });

    it("keeps every field's warning when the submit button is clicked", async () => {
        await mountForm();
        await userEvent.fill(input("MRR"), "500");
        await userEvent.click(page.getByRole("button", { name: "Yes, continue" }));

        await expect.element(dialog()).toBeVisible();
        await expect.poll(() => fieldText("MRR")).toContain(MRR_WARNING);
        await expect.poll(() => fieldText("Account")).toContain(ACCOUNT_WARNING);
    });

    it("keeps a field's warning when the user focuses the field and leaves it unchanged", async () => {
        await mountForm();
        await userEvent.fill(input("MRR"), "500");
        await userEvent.keyboard("{Enter}");
        await expect.element(dialog()).toBeVisible();
        await userEvent.click(dialog().element().querySelector('[data-qa="form-confirm-cancel"]'));
        await expect.element(dialog()).not.toBeInTheDocument();

        await userEvent.click(input("MRR"));
        await expect.poll(() => document.activeElement).toBe(input("MRR").element());
        await userEvent.click(input("Account"));
        await expect.poll(() => document.activeElement).toBe(input("Account").element());
        await userEvent.keyboard("{Tab}");
        await expect.poll(() => document.activeElement).not.toBe(input("Account").element());

        expect(fieldText("MRR")).toContain(MRR_WARNING);
        expect(fieldText("Account")).toContain(ACCOUNT_WARNING);
    });

    it("clears a field's warning when the user edits the field and leaves it", async () => {
        await mountForm();
        await userEvent.fill(input("MRR"), "500");
        await userEvent.keyboard("{Enter}");
        await expect.element(dialog()).toBeVisible();
        await userEvent.click(dialog().element().querySelector('[data-qa="form-confirm-cancel"]'));
        await expect.element(dialog()).not.toBeInTheDocument();
        await expect.poll(() => fieldText("MRR")).toContain(MRR_WARNING);

        await userEvent.fill(input("MRR"), "800");
        await userEvent.keyboard("{Tab}");

        await expect.poll(() => fieldText("MRR")).not.toContain(MRR_WARNING);
        await expect.poll(() => fieldText("Account")).toContain(ACCOUNT_WARNING);
    });
});
