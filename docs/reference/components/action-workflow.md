---
title: Action & Workflow Views
status: draft
audience: designer
type: reference
---

<script setup>
import { demoResponse } from "../../.vitepress/theme/fixtures/demoApi.js";
import { customerScenario } from "../../.vitepress/theme/fixtures/showcaseRecords.js";

// One scenario per live demo. Route registration is global and first-match-wins, so demos
// that need different responses for the same model take different app labels.
const archiveScenario = customerScenario({ app: "showcaseaction", actions: [{ name: "archive" }] });
const duplicateScenario = customerScenario({ app: "showcaseduplicate", actions: [{ name: "duplicate" }] });
const activateScenario = customerScenario({
    app: "showcaseactivate",
    actions: [{ name: "activate", method: "PATCH" }],
});
const deactivateScenario = customerScenario({
    app: "showcasedeactivate",
    actions: [{ name: "deactivate", method: "PATCH" }],
});
const historyScenario = customerScenario({ app: "showcasehistory" });
const emptyHistoryScenario = customerScenario({ app: "showcasehistoryempty", history: [] });
// Rejects the pre-flight the way a server does when some records cannot take the action:
// a 400 keyed by primary key. The confirmed request would succeed.
const billScenario = customerScenario({
    app: "showcasebill",
    actions: [
        {
            name: "bill_now",
            handler: ({ headers }) =>
                headers?.get("Dry-Run")?.toLowerCase() === "true"
                    ? demoResponse(400, {
                          11: ["No payment method on file."],
                          23: ["Subscription is paused; resume it before billing."],
                      })
                    : demoResponse(200, { detail: "Billed 3 customers." }),
        },
    ],
});
</script>

# Action & Workflow Views

This page shows the action confirmation views and the history view in the default theme: {@api vue:component:ViewAction}, {@api vue:component:ViewActivate}, {@api vue:component:ViewDeactivate}, {@api vue:component:ViewExecuteTransition}, and {@api vue:component:ViewHistoryList}. [CRUD Views](./views-crud.md#viewdestroy) shows `ViewDestroy`, which uses the same confirmation layout. [Components](./index.md) describes the rules every component page shares.

[Action Contract and Availability](../../core-concepts/action-contract-and-availability.md) describes which actions a view offers and which actions honor a {@term Dry Run}. [Design Transition UX and Redirects](../../guides/transition-ux-and-redirects.md) describes what an action form does on pre-flight, submit, and cancel, and where it goes afterward.

## Action card

Every action view renders its confirmation in {@api vue:component:ModelActionForm}, with the [`page`]{@api vue:component:ModelActionForm:prop:page} prop set. The page has the same title and gutter as `ViewRead` and `ViewUpdate`, but its action bar follows the body:

- The page title holds the title and a "Go Back" button.
- The page body, in the page gutter, holds the banner, the selected-records panel, the prompt, such as "Send reminder email?", and any fields the action collects.
- The sticky action bar from {@api vue:component:ActionForm} follows the body and holds the confirm button. It joins the bottom of the layout's sticky stack and stays in view, so the user reads what the action targets before reaching the button. Without a sticky stack, the bar renders after the body. The button names the action in sentence case, such as "Archive" or "Submit for approval". The page has no separate cancel button, because "Go Back" leaves the page.

The banner is an icon tile, a title, and a one-line description. The title is the action name followed by the model's verbose name, with only its first letter capitalized, such as "Send reminder email purchase order". Until model info gives the verbose name, the title holds only the action name. The description defaults to "Review the selected records before continuing." The banner is a required part of every action view. It states the action and the records it targets before the user reaches the confirm button, and its tone signals the action's risk.

`ModelActionForm` without `page` renders the same parts as a card for use outside a routed page, such as in a dialog. The card has a bordered edge and a tinted banner, and {@api vue:component:ActionForm}'s actions strip below the body holds the confirm button and a "Cancel, go back" button.

The [`tone`]{@api vue:component:ModelActionForm:prop:tone} prop sets that risk level. The form carries the value as `data-tone`, and the banner icon tile changes with it. On a card, the card edge and the banner fill change too.

| `tone`           | Meaning                                     | Default for                           | Banner icon      |
| ---------------- | ------------------------------------------- | ------------------------------------- | ---------------- |
| `info` (default) | A neutral confirmation                      | `ViewAction`, `ViewExecuteTransition` | Information      |
| `success`        | Activate or restore                         | `ViewActivate`                        | Check mark       |
| `warning`        | An irreversible change that deletes nothing | `ViewDeactivate`                      | Warning triangle |
| `danger`         | A permanent deletion                        | {@api vue:component:ViewDestroy}      | Warning triangle |

At `danger`, the selected-records panel and its chips also take the destructive tint, and the default confirm button takes the destructive button tone. At every other tone, the confirm button keeps the primary tone.

The selected-records panel is headed "Selected" plus the model's verbose name, with an "N of M selected" count. M is the number of selected records, and N is the number that the action runs on. Each record is a chip that shows the record's {@term Formatted Name} as a {@api vue:component:LinkModelView} link. The route names the records by their {@term Lookup Value}. A view can pass the records it fetched as [`fetchState`]{@api vue:component:ModelActionForm:prop:fetchState}, keyed by primary key. Without it, `ModelActionForm` loads the records itself:

- For a model with a custom lookup field, it loads the records through the hidden `lookup` filter. A bulk request sends the primary keys of the loaded records.
- For any other model, it loads the records through the hidden `id` filter. The route's values are the primary keys, so the loaded records give the chips their labels, and the action does not need them for its request. The action can run even when the records fail to load or leave out a route value.

A chip shows the record's lookup value when the record has no formatted name. For a model whose lookup field is its primary key, a chip shows before its record loads, with the primary key as its label. For a model with a custom lookup field, a chip shows once its record has loaded, because the chip is keyed by the primary key that the record carries.

For a model with a custom lookup field, the card needs a record for every route value. When the records load without an error but a route value has no record, the card names that value in the form's error alert, under the form's `non_field_errors` key. That error disables the confirm button until every value has a record. A record is missing when someone deleted it or changed its lookup value, or when the user may not read it. When the records fail to load, the card shows the error and disables the confirm button, because it has no primary keys to send.

For any other model, a failed load that `ModelActionForm` makes shows no error. The error of a `fetchState` that a view passes shows for every model.

Each chip is a {@api vue:component:FormField} named for its record's primary key. {@term Server Feedback} keyed by primary key therefore appears beside the matching chip. A message in [`pkNotices`]{@api vue:component:ModelActionForm:prop:pkNotices} appears under its chip as information, in muted text after an info icon, for a fact that needs no action.

A view can leave some selected records out of the action with [`skippedPks`]{@api vue:component:ModelActionForm:prop:skippedPks}. Those chips stay in the panel, and the count leaves them out. The confirm button adds the count to its label, such as "Approve (2 of 3)". A message below the prompt names how many records the action skips, quotes the button's label, and says that "Go Back" changes the selection. The confirm button is disabled when every selected record is skipped. The view's [`run-action`]{@api vue:component:ModelActionForm:prop:runAction} decides which records the request sends. {@api theme-key:ActionForm.validation} lists, above the card, any error that no rendered field shows.

The card's states:

- **Pre-flight.** When the view opens, the card sends the action as a dry run. Its server feedback appears on the form without a toast.
- **Running.** While a request runs, both buttons are disabled and show a spinner.
- **Server feedback only.** The confirm button stays enabled while only server feedback remains, because the server checks the records again on confirm.
- **Success.** A success toast appears, and the buttons stay disabled until the next page replaces the view.
- **Warnings.** A {@term Warning Confirmation} opens {@api vue:component:FormConfirmDialog}. For an action on several records, the dialog groups the warnings by record, each under the record's link.
- **Failure.** Any other failed confirm shows an error toast.

Theme keys: {@api theme-key:ModelActionForm} for the banner, body, and card, and {@api theme-key:ActionForm} for the action bar, the page gutter, and the validation summary. {@api theme-key:ModelActionForm.card}, {@api theme-key:ModelActionForm.banner}, and {@api theme-key:ModelActionForm.bannerIcon} hold the per-tone treatment and switch on `page`. {@api theme-key:ActionForm.content} sets the page gutter, and {@api theme-key:ActionForm.stickyButtons} lays out the action bar.

## ViewAction

{@api vue:component:ViewAction} is the generic confirmation that {@term Action View Resolution} falls back to for a model action. Its page title is the action name followed by the model's verbose name, and a "Go Back" button sits in the page actions. An action on several records uses the plural verbose name. It passes its [`pk`]{@api vue:component:ViewAction:prop:pk} values to the form, which looks the records up so its chips show their names. It sends the action to the URL segment that model info reports as the action's `urlPath`. When model info reports no `urlPath`, the segment is the action name with dashes turned into underscores. The request method comes from the action's `methodNames`. The form sends `PUT` when `methodNames` lists `put`. Otherwise, it sends the first write method that `methodNames` lists. When `methodNames` lists no write method, or model info does not list the action, the form runs no dry run and disables the confirm button. In place of the confirm prompt, it tells the user that only viewing is permitted and that the action cannot be executed. A host that passes [`run-action`]{@api vue:component:ModelActionForm:prop:runAction} sends the request itself, so the form does not require a method. This is UI behavior. The server still enforces each action's permission check. [`requestMethod`]{@api vue:component:ModelActionForm:prop:requestMethod} chooses among the write methods that `methodNames` lists. When `methodNames` does not list it, the form blocks the action in the same way.

<ClientOnly>
<VuedaDemo class="flex flex-col gap-3">
  <header class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">action="archive" · 4 records · default info tone · live ViewAction</header>
  <ModelDemo
    :view="() => import('@vueda/views/ViewAction.vue')"
    :app="archiveScenario.app"
    :model="archiveScenario.model"
    :pk="['4', '11', '23', '1']"
    action="archive"
    :seed="archiveScenario.seed"
    :api="archiveScenario.api"
    page-title
  />
  <footer class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <span>tone: nothing was passed, so the card carries <code>data-tone="info"</code></span>
    <span>banner: both lines are generated; <code>bannerTitle</code> and <code>bannerDescription</code> replace them</span>
    <span>records: four chips showing primary keys, because <code>ViewAction</code> fetches nothing</span>
    <span>requests: a dry-run pre-flight when the view opens, then the action on confirm</span>
    <span>theme keys: {@api theme-key:ViewAction}, {@api theme-key:ModelActionForm}, {@api theme-key:ActionForm} · source: <code>ViewAction.vue</code></span>
  </footer>
</VuedaDemo>
</ClientOnly>

An action that takes input puts its fields in the [`extra-fields`]{@api vue:component:ModelActionForm:slot:extra-fields} slot, below the prompt panel. For the fields to be validated and sent, the view also takes [`hasInput`]{@api vue:component:ActionForm:prop:hasInput} and [`transformSubmitDataFn`]{@api vue:component:ModelActionForm:prop:transformSubmitDataFn}. The demo below is the real view with the slot filled by a docs-only wrapper. Submit with Reason empty to see the error appear under the field.

<ClientOnly>
<VuedaDemo class="flex flex-col gap-3">
  <header class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">action="duplicate" · 1 record · extra fields · live ViewAction</header>
  <ModelDemo
    :view="() => import('../../.vitepress/theme/components/DemoActionFields.vue')"
    :app="duplicateScenario.app"
    :model="duplicateScenario.model"
    pk="1"
    action="duplicate"
    :seed="duplicateScenario.seed"
    :api="duplicateScenario.api"
    page-title
  />
  <footer class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <span>slot: {@api theme-key:ModelActionForm.extraFields} stacks the rows below the prompt panel on the form field rhythm, so they line up with the field column of a full form</span>
    <span>fields: ordinary <code>FormField</code> rows with the form family's label, help, and error treatment; an error from local validation or from the server appears under its field</span>
    <span>input: the wrapper passes <code>hasInput</code> and <code>transformSubmitDataFn</code>, so the slotted fields join validation and become the request body</span>
  </footer>
</VuedaDemo>
</ClientOnly>

The pre-flight is a real request, so it can fail. Here the endpoint rejects the pre-flight with a message for two of the three records. The response keys each message by primary key, which is how a server reports records that cannot take the action.

<ClientOnly>
<VuedaDemo class="flex flex-col gap-3">
  <header class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">action="bill_now" · 3 records · pre-flight rejected · warning tone</header>
  <ModelDemo
    :view="() => import('@vueda/views/ViewAction.vue')"
    :app="billScenario.app"
    :model="billScenario.model"
    :pk="['4', '11', '23']"
    action="bill_now"
    :seed="billScenario.seed"
    :api="billScenario.api"
    :view-props="{ tone: 'warning' }"
    page-title
  />
  <footer class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <span>tone: <code>tone="warning"</code> passes through <code>ViewAction</code> to the form and switches the banner icon tile</span>
    <span>pre-flight: the 400 lands on the form as server feedback, with no toast</span>
    <span>messages: each appears beside its record's chip, so {@api theme-key:ActionForm.validation} has nothing left to list and stays hidden</span>
    <span>banner: its text stays generated from the action and model names; the pre-flight result shows beside the chips</span>
    <span>confirm: the confirm button in the action bar stays enabled, and the server checks the records again on confirm</span>
    <span>theme keys: {@api theme-key:ActionForm.validation}, {@api theme-key:ModelActionForm} · source: <code>ActionForm.vue</code></span>
  </footer>
</VuedaDemo>
</ClientOnly>

## ViewActivate

{@api vue:component:ViewActivate} confirms the `activate` action in the `success` tone. It fetches the selected records, so each chip shows the record's formatted name as a link. It sends the action as `PATCH`, which the server's `activate` action declares and model info reports in its `methodNames`. The title reads "Activate" followed by the model's verbose name unless you set the [`title`]{@api vue:component:ViewActivate:prop:title} prop. An action on several records uses the plural verbose name.

The server offers the `activate` action only for a model that inherits {@api py:class:vueda.core.models.ActivatableBaseModel}, on a viewset that mixes in {@api py:class:vueda.core.viewsets.DeactivateActionViewSetMixin}. `VuedaViewSet` does not include that mixin. The action sets `is_active` to `true` and rejects a record that is already active.

[ViewDeactivate](#viewdeactivate) shares this body ({@api vue:component:ViewSelectedObjectsAction}) in the `warning` tone.

<ClientOnly>
<VuedaDemo class="flex flex-col gap-3">
  <header class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">action="activate" · 1 record · live ViewActivate</header>
  <ModelDemo
    :view="() => import('@vueda/views/ViewActivate.vue')"
    :app="activateScenario.app"
    :model="activateScenario.model"
    pk="1"
    action="activate"
    :seed="activateScenario.seed"
    :api="activateScenario.api"
    page-title
    toasts
  />
  <footer class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <span>tone: <code>data-tone="success"</code> switches the banner icon tile to the check mark</span>
    <span>banner text: the generated title and the default description; <code>bannerTitle</code> and <code>bannerDescription</code> replace them</span>
    <span>selected records: fetched by primary key; each chip is a {@api vue:component:WidgetReadOnly} link with the formatted name</span>
    <span>prompt: the action name as a question, such as "Activate?"; <code>confirmMessage</code> replaces the wording, and the <code>confirm-message</code> slot replaces the panel's contents</span>
    <span>requests: the same <code>PATCH</code> goes out twice, as a dry run when the view opens and as the action on confirm; the server rolls the dry run back</span>
    <span>PageTitle: supplied here by the docs harness, as an application layout would; the view contributes the title and its "Go Back" button</span>
    <span>theme keys: {@api theme-key:ViewActivate}, {@api theme-key:ModelActionForm}, {@api theme-key:ActionForm} · source: <code>ViewActivate.vue</code></span>
  </footer>
</VuedaDemo>
</ClientOnly>

## ViewDeactivate

{@api vue:component:ViewDeactivate} is the default view for every model's `deactivate` route. It confirms the `deactivate` action in the `warning` tone. Like `ViewActivate`, it fetches the selected records and sends the action as `PATCH`. The title reads "Deactivate" followed by the model's verbose name unless you set the [`title`]{@api vue:component:ViewDeactivate:prop:title} prop. An action on several records uses the plural verbose name.

The server offers the `deactivate` action under the same conditions as `activate`: a model that inherits `ActivatableBaseModel`, on a viewset that mixes in `DeactivateActionViewSetMixin`. The action sets `is_active` to `false` and rejects a record that is already inactive. It changes nothing else, so sessions, tokens, and owned records stay as they are unless your server code changes them.

<ClientOnly>
<VuedaDemo class="flex flex-col gap-3">
  <header class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">action="deactivate" · 1 record · live ViewDeactivate</header>
  <ModelDemo
    :view="() => import('@vueda/views/ViewDeactivate.vue')"
    :app="deactivateScenario.app"
    :model="deactivateScenario.model"
    pk="1"
    action="deactivate"
    :seed="deactivateScenario.seed"
    :api="deactivateScenario.api"
    page-title
  />
  <footer class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <span>tone: <code>data-tone="warning"</code> switches the banner icon tile to the warning triangle</span>
    <span>text: the title, banner, and prompt come from the action and model names, so the same view fits any activatable model</span>
    <span>requests: the same <code>PATCH</code> goes out twice, as a dry run when the view opens and as the action on confirm</span>
    <span>theme keys: {@api theme-key:ViewDeactivate}, {@api theme-key:ModelActionForm}, {@api theme-key:ActionForm} · source: <code>ViewDeactivate.vue</code></span>
  </footer>
</VuedaDemo>
</ClientOnly>

### Self-service account page

A page that lets a signed-in user deactivate their own account can wrap `ViewDeactivate`. This example targets the signed-in user and asks them to type their email address. It also replaces the default prompt with account copy:

```vue
<script setup>
import { storeUser } from "@vueda/stores/storeUser.js";
import ViewDeactivate from "@vueda/views/ViewDeactivate.vue";

const userStore = storeUser();
</script>

<template>
    <ViewDeactivate
        app="accounts"
        model="user"
        :pk="String(userStore.loggedInUser.id)"
        :confirm-text="userStore.loggedInUser.email"
        banner-title="Deactivate your account"
        action-success-summary="Account deactivated"
    >
        <template #confirm-message>
            <p>Deactivate your account? Type your email address below to confirm.</p>
        </template>
    </ViewDeactivate>
</template>
```

- Replace `accounts` and `user` with your user model's app label and model name. The viewset that serves your user model must mix in `DeactivateActionViewSetMixin`.
- [`confirmText`]{@api vue:component:ModelActionForm:prop:confirmText} adds a {@api vue:component:TypedConfirmField}, and the confirm button stays disabled until the typed value matches. The VUEDA user model signs users in by email and requires one, so every account has a value to type.
- [`bannerTitle`]{@api vue:component:ModelActionForm:prop:bannerTitle} and [`actionSuccessSummary`]{@api vue:component:ModelActionForm:prop:actionSuccessSummary} replace the banner title and the success toast. By default, the banner title is the action name followed by the model's verbose name, and the success toast is the action name followed by "succeeded": "Deactivate succeeded".
- The [`confirm-message`]{@api vue:component:ModelActionForm:slot:confirm-message} slot replaces the default prompt.

The prompt describes only the action. Describe other effects, such as ending sessions, only when your server performs them.

## ViewExecuteTransition

{@api vue:component:ViewExecuteTransition} confirms a workflow {@term Transition} when the project supplies neither a view for its code nor its own `src/views/vueda/ViewExecuteTransition.vue`. It renders the same confirmation as `ViewAction`, in the `info` tone, so the `ViewAction` demos above show its layout. Like `ViewAction`, its chips show the records' names from the form's lookup.

The view differs from `ViewAction` in its copy and its request:

- The page title is the transition's `name`, followed by the model's verbose name. Both keep their casing and punctuation, except that the title's first letter is capitalized: a transition named "Re-open" gives "Re-open purchase order". Until the workflow metadata loads, the title uses the transition code split into words. The prompt, the banner title, and the toasts start with the same name.
- Both the pre-flight and the confirm execute the transition. [Design Transition UX and Redirects](../../guides/transition-ux-and-redirects.md) describes the request.

The pre-flight sends the selected records as a list, even when there is one, so the response names the transition's target state and each record's current state. The banner description names the target state and the current states, such as "Moves the selected purchase orders from Draft to Submitted." When the records are in more than one state, it lists them: "Moves the selected purchase orders from Draft or Received to Submitted." Skipped records do not move, so the banner leaves their states out and counts the records that move, as in "Moves 2 of the selected purchase orders from Draft to Submitted." When no record can move, the banner says so, as in "None of the selected purchase orders can move to Submitted." When every record is already in the target state, it says "All of the selected purchase orders are already in the Submitted state." Until a response names the states, the banner keeps its default description. A project can pass its own [`bannerDescription`]{@api vue:component:ModelActionForm:prop:bannerDescription} instead. When the route names one record by a single value rather than a list, the confirm sends that record's primary key alone, so its response keeps the single-object shape. The single-object route runs the same eligibility checks as the list route. It answers a record that the user cannot read with `403`, where the list route answers `404`.

The pre-flight also reports each record that the server refuses. The view passes those records to the form as skipped, and the confirm sends only the other records. A record that is already in the transition's target state shows the server's message as information, in muted text after an info icon. Every other refused record shows its message as an error beside its chip. A bulk confirm that the server refuses, such as for a record that another user moved after the page opened, adds the records that it refuses to the skipped ones. Nothing is written on that attempt. A warning toast says so and names those records, and the user can confirm again. A record that the server refused only because another request held its row lock keeps its message beside its chip, and it stays in the next confirm.

The view reads "already in the target state" only from the server's `already_in_target_state` marker. It does not compare each record's state with the target state itself. [Read a Bulk Response](../../guides/transition-ux-and-redirects.md#read-a-bulk-response) describes the marker.

Fields in the `extra-fields` slot render and validate, but their values are not sent with the transition.

Theme keys: {@api theme-key:ViewExecuteTransition}, {@api theme-key:ModelActionForm}, and {@api theme-key:ActionForm}.

## ViewHistoryList

{@api vue:component:ViewHistoryList} shows the {@term Model History} of one record as the actions that produced it. The page title reads "History of" plus the model's verbose name, and a "Back" button sits in the page actions. Each action groups the events it wrote that touch the record, and each event lists its field changes. A meta strip above the grid switches between table and card layouts, and a {@api vue:component:PaginationFooter} follows the grid.

The Model cell names the row that an event wrote. A related row's model name has its object id beside it. A workflow state event reads "Workflow state". [Model History Response](../../core-concepts/model-history-response.md) describes which events the response includes and how they group.

In the table layout, each field change is one row. The first row of an action carries the action's When, Who, Kind, and Action cells. The first row of each event carries its Model and Type cells. An action's first row has `data-rev-start`, its other rows have `data-rev-child`, and each event's first row has `data-event-start`. {@api theme-key:ViewHistoryList.row} uses `data-rev-child` to remove the dividers inside an action, so a divider shows only between actions. A project theme can style rows through the same attributes.

In the card layout, each event is one card. Every card shows its action's When, Who, Kind, and Action. The event's changes stack in the Old and New cells, each value labeled with its field name.

The demo below is the live component against an offline history endpoint. Use the Table and Cards buttons to switch layouts.

<ClientOnly>
<VuedaDemo class="flex flex-col gap-3">
  <header class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">model="customer" · pk=1 · 5 actions · live ViewHistoryList</header>
  <ModelDemo
    :view="() => import('@vueda/views/ViewHistoryList.vue')"
    :app="historyScenario.app"
    :model="historyScenario.model"
    pk="1"
    action="history_list"
    :seed="historyScenario.seed"
    :api="historyScenario.api"
    page-title
  />
  <footer class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <span>columns: the history response defines them, and the view labels them; the <code>fields</code> prop picks and orders from <code>recorded_at</code>, <code>actor</code>, <code>kind</code>, <code>label</code>, <code>model</code>, <code>relation</code>, <code>type</code>, <code>field</code>, <code>old</code>, and <code>new</code>; the default leaves out <code>relation</code></span>
    <span>diff: {@api theme-key:ViewHistoryList.diff} styles old and new values apart by <code>data-side</code>, and an empty side by <code>data-empty</code></span>
    <span>type pill: <code>created</code>, <code>updated</code>, and <code>deleted</code> each get a tone and an icon; any other type renders as plain text</span>
    <span>kind pill: neutral, with added emphasis for the kinds VUEDA defines; any kind renders as written</span>
    <span>no field changes: the Field cell reads "(created)", "(deleted)", or "(no field changes)"</span>
    <span>references: a field that points at another row shows that row's current name; a row that no longer exists reads "deleted row", and a deleted actor reads "deleted user", each followed by its id when the server sends one</span>
    <span>dates: an absolute date and time, with a relative phrase below it</span>
    <span>layout: the Table and Cards buttons pin a layout; until one is pressed, the <code>tableBreakpoint</code> prop picks it</span>
    <span>theme keys: {@api theme-key:ViewHistoryList}, {@api theme-key:ObjectsGrid} · source: <code>ViewHistoryList.vue</code></span>
  </footer>
</VuedaDemo>
</ClientOnly>

A record with no history shows an empty state in place of the meta strip and the grid. When the history request fails, an {@api vue:component:ErrorDisplay} shows the error instead.

<ClientOnly>
<VuedaDemo class="flex flex-col gap-3">
  <header class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">model="customer" · pk=2 · no history yet</header>
  <ModelDemo
    :view="() => import('@vueda/views/ViewHistoryList.vue')"
    :app="emptyHistoryScenario.app"
    :model="emptyHistoryScenario.model"
    pk="2"
    action="history_list"
    :seed="emptyHistoryScenario.seed"
    :api="emptyHistoryScenario.api"
    page-title
  />
  <footer class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <span>empty state: "No history yet" with a short description; the <code>empty</code> slot replaces its contents</span>
    <span>loading: while the request runs, the grid stays up with its skeleton rows; the empty state appears only after a successful response with no actions</span>
    <span>pagination: the footer stays</span>
  </footer>
</VuedaDemo>
</ClientOnly>

## Customization surface

`ViewAction`, `ViewActivate`, `ViewDeactivate`, and `ViewExecuteTransition` pass their attributes and slots through to `ModelActionForm`, so these props and slots apply to all of them:

- [`bannerTitle`]{@api vue:component:ModelActionForm:prop:bannerTitle} and [`bannerDescription`]{@api vue:component:ModelActionForm:prop:bannerDescription} replace the banner lines. The [`action-banner`]{@api vue:component:ModelActionForm:slot:action-banner} slot replaces the whole banner, and [`banner-meta`]{@api vue:component:ModelActionForm:slot:banner-meta} adds a line below the description.
- [`selected-objects`]{@api vue:component:ModelActionForm:slot:selected-objects} replaces the contents of the selected-records panel, for a project that wants richer rows than a name and a primary key. [`link-item`]{@api vue:component:ModelActionForm:slot:link-item} replaces the link in each chip.
- [`confirmMessage`]{@api vue:component:ModelActionForm:prop:confirmMessage} replaces the prompt wording, and the [`confirm-message`]{@api vue:component:ModelActionForm:slot:confirm-message} slot replaces the prompt panel's contents.
- [`view-only-message`]{@api vue:component:ModelActionForm:slot:view-only-message} replaces the message that the prompt panel shows when the action cannot be executed. The slot receives `message`, the default text.
- `extra-fields` adds fields below the prompt panel.
- [`confirmText`]{@api vue:component:ModelActionForm:prop:confirmText} adds a {@api vue:component:TypedConfirmField} and keeps the confirm button disabled until the typed text matches.
- [`actions-hint`]{@api vue:component:ActionForm:slot:actions-hint} fills the right side of the action bar, for a shortcut or an audit note. [`confirm-button`]{@api vue:component:ModelActionForm:slot:confirm-button} replaces the confirm button, including its label. The slot receives `requestMethod`, which is `null` when the action cannot be executed, so a project can hide the button instead of disabling it. On a page, the [`return-button`]{@api vue:component:ViewAction:slot:return-button} slot replaces the "Go Back" button.
- [`validation-summary`]{@api vue:component:ActionForm:slot:validation-summary} replaces the list of errors that no field shows. [`warning-entry`]{@api vue:component:ModelActionForm:slot:warning-entry} replaces one field's warnings in the confirmation dialog.

The default slot of `ViewAction` replaces the whole confirmation.

`ViewHistoryList` takes [`hideMetaStrip`]{@api vue:component:ViewHistoryList:prop:hideMetaStrip} to hide the meta strip. Its [slots]{@api vue:component:ViewHistoryList:slots} replace the meta strip, add filter chips to it, replace the empty state, and replace the cells of the When, Who, Kind, Model, Type, Old, and New columns.

Theme keys by area:

- {@api theme-key:ModelActionForm}: the card, banner, and icon tile per tone, each with a page variant ({@api theme-key:ModelActionForm.card}, {@api theme-key:ModelActionForm.banner}, {@api theme-key:ModelActionForm.bannerIcon}), the selected-records panel and chips ({@api theme-key:ModelActionForm.selectedObjects}, {@api theme-key:ModelActionForm.listItem}), the prompt panel ({@api theme-key:ModelActionForm.message}), and the warning groups in the confirmation dialog ({@api theme-key:ModelActionForm.confirmWarningGroup}).
- {@api theme-key:ActionForm}: the page gutter ({@api theme-key:ActionForm.content}), the action bar on a page ({@api theme-key:ActionForm.stickyButtons}), the actions strip on a card ({@api theme-key:ActionForm.buttons}), and the validation summary ({@api theme-key:ActionForm.validation}).
- {@api theme-key:ViewHistoryList}: the dividers between actions ({@api theme-key:ViewHistoryList.row}), the diff values ({@api theme-key:ViewHistoryList.diff}), the pills ({@api theme-key:ViewHistoryList.typePill}, {@api theme-key:ViewHistoryList.kindPill}), the meta strip ({@api theme-key:ViewHistoryList.meta}), and the empty state ({@api theme-key:ViewHistoryList.empty}).
- {@api theme-key:ViewAction}, {@api theme-key:ViewActivate}, {@api theme-key:ViewDeactivate}, and {@api theme-key:ViewExecuteTransition}: each view's outer wrapper.

Tokens:

- {@api css-token:info}, {@api css-token:success}, {@api css-token:warning}, and {@api css-token:destructive} color the banner and icon tile of their tone. On a card, the `success`, `warning`, and `danger` tones also color the card edge.
- {@api css-token:primary} draws the card prompt panel's rule.
