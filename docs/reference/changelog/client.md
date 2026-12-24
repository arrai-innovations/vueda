---
title: Client
type: reference
audience: integrator
status: draft
---

# Client Changelog

Integrator-facing changes for the `@arrai-innovations/vueda` npm package.

Use this page for changes that affect client package consumers: public Vue components, composables, routes, stores, theme behavior, build integration, dependency expectations, and migration notes.

<!-- towncrier release notes start -->

## v3.0.0-beta.7 (2026-12-24)

### Breaking Changes

#### Lists and querying

- **`ViewList` card layout offers bulk actions from a toolbar `BulkActionsMenu`** ([#888](https://github.com/arrai-innovations/vueda/issues/888)):
    - In the card layout, `ViewList` renders no bulk actions bar: a `BulkActionsMenu` after Sort lists the bulk actions and workflow transitions before any row is selected, shows the selection count once rows are, and opens the same views as the bar's buttons. The table layout keeps the bar, and `tableBreakpoint` decides which of the two a list shows. [ViewList](../components/views-crud.md#viewlist) describes the menu.
      _The card layout has no replacement for custom button content: `bulk-action-button` and `workflow-action-button` slot content no longer renders there, and a `button` slot no longer replaces bulk or workflow buttons there. Either accept the menu's own items, or set `tableBreakpoint="xs"` to keep the table layout, its bar, and its slots at every width. Code that looks up the `view-list-bulk-actions` element in the card layout, such as an end-to-end test, must look up `bulk-actions-menu-trigger` instead._

### Features

#### Lists and querying

- **`useViewList` reports when its selection actions have loaded (`actions.settled`)** ([#888](https://github.com/arrai-innovations/vueda/issues/888)):
    - `actions.settled` is true once both the permitted actions and the workflow transitions have loaded, and false while either loads. A custom list shell can wait for it to show the full set of bulk actions and transitions at once.

#### Forms and validation

- **Row layouts in stacked inlines** ([#346](https://github.com/arrai-innovations/vueda/issues/346)):
    - Fill the `field(<relation>)fields` slot of a form or view to arrange the fields of each row in a stacked or singular inline, with sections, `FormGrid` columns, and per-field widths. Fill `fieldset-fields` to use one layout for every such inline in the form. [Arrange the Fields in Each Row](../../guides/render-relations-as-inlines.md#arrange-the-fields-in-each-row) shows an example.

#### Components and theming

- **`BulkActionsMenu` component** ([#888](https://github.com/arrai-innovations/vueda/issues/888)):
    - A toolbar menu of the bulk actions and workflow transitions that apply to selected rows, which `ViewList` uses in its card layout. It takes `bulkActions`, `transitions`, and `selectedCount`, plus a prop for each piece of its text, and emits `pick` with the chosen action's name. [ViewList](../components/views-crud.md#viewlist) describes how it behaves.
- **`ResponsiveMenu` trigger indicator and grouped, unavailable `FieldPickerMenuList` rows** ([#888](https://github.com/arrai-innovations/vueda/issues/888)):
    - `ResponsiveMenu` takes an `indicator` slot that replaces the caret at the end of its trigger, and exposes `triggerElement()`. `FieldPickerMenuList` items take a `group`, which renders the rows under a heading per group, and `disabled`, which marks a row `aria-disabled="true"` and keeps it focusable without emitting `pick`.

### Fixes

#### Forms and validation

- **Buttons that submitted the form around them (`ClickToCopyText`, `WidgetFile`, `WidgetImage`, `ViewTwoFactorAuth`)** ([#898](https://github.com/arrai-innovations/vueda/issues/898)):
    - The copy button, **Remove file**, **Remove image**, and the button that sends a two-factor code no longer submit the enclosing form. On an update form, a click on **Remove file** or **Remove image** could save the record before the user chose to save it.
- **Action forms open without field errors (`ActionForm`, `ModelActionForm`, `ViewAction`)** ([#935](https://github.com/arrai-innovations/vueda/issues/935)):
    - An empty required field shows its error after the user submits the form, instead of when the form opens. The confirm button is therefore enabled when the form opens. Without `hasInput`, the first submit sends the action even when a required field is empty.
      _Pass `has-input` to each action form that has required fields, so that the form checks them before it sends the action. Also pass `:require-modified="false"` if the user may submit the form without changing a field._

#### Field types

- **Date and time limits through `widgetProps`** ([#1006](https://github.com/arrai-innovations/vueda/issues/1006)):
    - A `minValue` or `maxValue` in `widgetProps` now limits a date, date range, time, or time range field, from model config or from a view prop. Any class instance in `widgetProps` or `fieldProps` now reaches the component with its methods.
      _Remove any wrapper widget whose only purpose is to set these limits, and set them in `widgetProps`._
- **Sample values and descriptions in `preview_tag_data` (`WidgetPreviewableTemplate`, `WidgetTemplateLegend`)** ([#1007](https://github.com/arrai-innovations/vueda/issues/1007)):
    - An entry can hold both a description and a sample value, as in `{"name": {"description": "Customer name", "value": "Ana"}}`. The legend shows the description, and the preview inserts the value. A plain value such as `{"name": "Ana"}` still works, and the legend then shows the tag alone.
      _Add a `value` to each entry that has a `description`, so that the preview shows sample text for the tag._

## v3.0.0-beta.6 (2026-12-22)

### Breaking Changes

#### Field types

- **Read-only labels of relation fields marked `read_only=True` (`WidgetModelReadOnly`)** ([#622](https://github.com/arrai-innovations/vueda/issues/622)):
    - A primary key or slug relation field that the serializer marks `read_only=True` loads its labels from the field choices endpoint instead of the related model's routes, so the related model needs no viewset and a slug value shows its label. A label links to its related row only when model info reports `opens_related_row` for the field. A user who may read the related model but not list it now sees the raw value, such as `42`.
      _Give each role that views these labels `list` permission on the related model and `read` permission on the form's model. Move a `widget-read-only(<name>)link-item` slot override to the `text-item` slot when `opens_related_row` is `false` for the field. See [Show a Choice-Backed Value Read-Only](../../guides/choices-and-lookups.md#show-a-choice-backed-value-read-only)._
- **Decimal and float inputs keep their fraction digits (`WidgetDecimalInput`, `WidgetNumberInput`)** ([#929](https://github.com/arrai-innovations/vueda/issues/929)):
    - `DecimalField` and `PositiveDecimalField` now edit through `WidgetDecimalInput`, a text input without increment or decrement buttons that keeps the value a string and shows the field's `decimal_places` digits. It never rounds, so the server validates a value with too many digits. `FloatField` keeps `WidgetNumberInput`, which no longer rounds a typed fraction to a whole number or shows thousands separators.
      _Remove number input `widgetProps`, such as `step`, `min`, `max`, and `formatOptions`, from decimal fields, or set the field's `widgetComponents` entry to `"WidgetNumberInput"` to keep the number input._

### Features

#### Auth and users

- **Create and update forms handle a save that needs a reauthentication** ([#982](https://github.com/arrai-innovations/vueda/issues/982)):
    - The server refuses a write that creates a user, sets a password, or changes an email address until the user reauthenticates. `ViewCreate`, `ViewUpdate`, and other forms built on `useObjectForm` then keep their values and show a toast that opens the `reauthenticate` route in a new tab. The user confirms their identity there and saves again.
      _Define a `reauthenticate` route if your project has none. [Save a Form That Needs a Reauthentication](../../guides/build-auth-views.md#save-a-form-that-needs-a-reauthentication) describes the flow._

### Fixes

#### Permissions

- **Singular inlines for a related object that the user may not list** ([#813](https://github.com/arrai-innovations/vueda/issues/813)):
    - `FieldSetSingularStackedInline` shows a notice in place of the object's fields when the server sends only the object's primary key, and the update form saves that key unchanged. The server sends the key when the user may not list the related object, as [Related Rows That an Expand Returns](../../core-concepts/field-and-expand-semantics.md#related-rows-that-an-expand-returns) describes.
      _Upgrade the client together with the server. An older client sends the key as a nested object, and the save fails with a `400`._

## v3.0.0-beta.5 (2026-12-17)

### Breaking Changes

#### Forms and validation

- **Inline saves use `nw`** ([#688](https://github.com/arrai-innovations/vueda/issues/688)):
    - `useViewCreate` and `useViewUpdate` name nested relations in `NESTED_WRITE_PARAM` (`nw`) and omit `EXPAND_PARAM` (`e`). The saved object in `objectForm.state.object` and the object that `redirectAfter` receives contain no expanded relations.
      _Upgrade the server to `3.0.0b5` and pass `NESTED_WRITE_PARAM` through custom CRUD handlers. Read expanded relations from the object that the update view retrieves._
- **Options and labels for relation fields** ([#753](https://github.com/arrai-innovations/vueda/issues/753), [#729](https://github.com/arrai-innovations/vueda/issues/729)):
    - `WidgetCombobox` and `WidgetModelReadOnly` use the [field choices endpoint](../../guides/choices-and-lookups.md) by default, so the related model needs no viewset. Users need `read` on the form's model and `list` on the related model to see labels. For an inline, the form's model is the row's model and its registered serializer must include the field.
      _Compare selected keys as strings, such as `"7"`. Set `search_fields` on the serializer field and use its `get_queryset()` to narrow options based on the parameters that `getExtraParams` sends. For grouping, extra columns or custom ordering through the related viewset, set `relatedModelRoutes: true` in `widgetProps` only on primary key relations._
- **Default fields in inline rows** ([#818](https://github.com/arrai-innovations/vueda/issues/818)):
    - Inlines without dotted `displayFields` entries omit the primary key and fields that model info marks `hidden`. The form still submits the key of each saved row.
      _To show an omitted field, list it with the other fields in `displayFields`, for example `["lines", "lines.id", "lines.variant"]`._

#### Field types

- **Field names and links for relation labels** ([#729](https://github.com/arrai-innovations/vueda/issues/729)):
    - `storeModelChoices` and `useModelChoices` send field names unchanged, so `contact1` stays `contact1`. `WidgetModelReadOnly` links a label only when model info reports `opens_related_row`. A user without permission to list the related row sees its raw value.
      _Use the exact name from model info, such as `state_province`. For [labels without a link](../../guides/choices-and-lookups.md#show-a-choice-backed-value-read-only), move `widget-read-only(<name>)link-item` overrides to the `text-item` slot._

#### Routing and navigation

- **Project view overrides move to `src/views/vueda`** ([#670](https://github.com/arrai-innovations/vueda/issues/670)):
    - `ViewActionRouter` and `findProjectView` load overrides only from `@/views/vueda`. In development, a file there whose name matches no registered action or transition causes [a routing error](../../core-concepts/routing-and-view-resolution-model.md#development-check-of-view-file-names) on every route.
      _Move each override into `src/views/vueda` and keep its name. Leave ordinary pages in `src/views`._

#### Workflow

- **Partial success in bulk transitions** ([#756](https://github.com/arrai-innovations/vueda/issues/756)):
    - When the server returns `207`, `executeTransition` rejects with `PartialTransitionError`, a subclass of `FormValidationError`. Its `movedPks` lists the objects that moved, and its errors use the refused objects' primary keys. `ViewExecuteTransition` stays on the confirmation page and retries only the objects that did not move.
      _Check for `PartialTransitionError` before treating `FormValidationError` as a failure of the whole batch._

#### Components and theming

- **Button colors and emphasis** ([#569](https://github.com/arrai-innovations/vueda/issues/569)):
    - Neutral fill buttons use a stronger `--secondary` color, and dark mode sets `--secondary-foreground` to white. Chips, secondary badges, the close button in an open `SheetContent` and toast cancel buttons use `--muted`. Buttons in the `extra-buttons` slot of `ViewRead`, `ViewUpdate` and `DetailView` default to an outline.
      _Update themes that used `--secondary` for chips or badges. Set `emphasis="fill"` on slot buttons that should stay solid, or `emphasis="outline"` or `"ghost"` on bare buttons that need less emphasis._

### Features

#### Forms and validation

- **Form errors and fields that fail to render** ([#197](https://github.com/arrai-innovations/vueda/issues/197), [#715](https://github.com/arrai-innovations/vueda/issues/715)):
    - In `ViewCreate` and `ViewUpdate`, `FormValidationSummary` lists save errors for which [`isErrorShownInPlace(path)`](../../guides/form-validation-and-errors.md) returns `false`. These forms and `ActionForm` also list fields that failed to render and still allow submission. When a field fails to render, the form context sets `state.renderErrored` to `true`, records each failure by path in `state.renderFailures` and exposes the first error in `state.renderError`.
      _Include `FormValidationSummary` if you replace the default `form-level-chores` slot in `FormModel`. Update tests that expect raw field keys in `ActionForm` summaries._
- **Mapping server feedback to inline rows** ([#773](https://github.com/arrai-innovations/vueda/issues/773), [#777](https://github.com/arrai-innovations/vueda/issues/777)):
    - Custom submit handlers can call `recordSubmittedRows(values, ignored, submitFields)` when building the request, then use the result's `toCurrentPaths` to place feedback after rows change. `toListIndexPaths` converts paths such as `rows.1.q` to `rows[1].q` using the submitted body.
      _Replace the deprecated `ignoredArrayItems` and `toDisplayedPaths` helpers in `utils/submittedPaths`._

#### Field types

- **Labels for custom widgets** ([#617](https://github.com/arrai-innovations/vueda/issues/617)):
    - `useField` exposes `state.labelId` for controls such as editable HTML that use `aria-labelledby`. A custom field that renders its own label can pass `hasLabel` to `useField` and use `labelId` as the label's ID.
- **Labels beside `WidgetToggle`** ([#815](https://github.com/arrai-innovations/vueda/issues/815)):
    - Create and update forms show “Yes” or “No” beside the switch, or the matching `displayChoices` label. Filters keep the bare switch.
      _Set `trueLabel` and `falseLabel` in the `BooleanField` mapping's `widgetProps` to change the words, or `showValueLabel: false` to hide them._
- **Telephone inputs** ([#913](https://github.com/arrai-innovations/vueda/issues/913)):
    - Forms render `PhoneNumberField` from django-phonenumber-field as `type="tel"` for both model and serializer fields.
      _Remove any `CharField` and `PhoneNumberField` mapping that you added solely to make the input render._

#### Components and theming

- **`ActionSet` groups action buttons** ([#569](https://github.com/arrai-innovations/vueda/issues/569)):
    - `Button` and `LinkModelView` use a neutral fill beside a primary action and an outline otherwise. An explicit `emphasis` wins. Action button slots receive the resolved `emphasis`, and slots that support a promoted action also receive `primary`.

### Fixes

#### Lists and querying

- **Filter popover widths** ([#655](https://github.com/arrai-innovations/vueda/issues/655)):
    - `FilterChip` and `FilterMenu` give filter controls 20rem of space when the screen allows it. Themes can set `FilterMenu.popover`, `ResponsiveMenu.popover` and `FilterFieldForm.selectTrigger`.
      _Check overrides of `FilterChip.popover`, which now sets a fixed width._
- **Table columns in `ObjectsGrid` and tabular inlines** ([#817](https://github.com/arrai-innovations/vueda/issues/817)):
    - Columns fit their content, and a trailing cell takes the spare width. Text inputs in tabular inlines start at 144 px.
      _To widen an inline column, set `tableFieldClasses` in the relation's `fieldProps`, for example `{ lines: { tableFieldClasses: { description: "w-64" } } }`._

#### Forms and validation

- **Stacked inline row actions** ([#345](https://github.com/arrai-innovations/vueda/issues/345)):
    - `FieldSetStackedInlineRow` puts actions above the fields on narrow layouts and to their left on wide layouts.
      _Move the divider in overrides of `FieldSetStackedInlineRow.actionBarOuter` to the bottom edge._
- **Inline errors and warnings stay with their rows** ([#773](https://github.com/arrai-innovations/vueda/issues/773), [#777](https://github.com/arrai-innovations/vueda/issues/777)):
    - Forms place nested errors from parent validation on the affected rows, even when the rows change during a save. They discard feedback for removed rows. If a user removes a submitted row during a save, a `409` prompts a fresh save so a retry cannot restore the row.
- **Grid cell props in `FieldSetTabularInline`** ([#783](https://github.com/arrai-innovations/vueda/issues/783)):
    - Fields and widgets receive grid cell values only for props that they declare.
      _Declare `rowIndex`, `pk`, `isTableLayout` or `doCreate` as props if your component reads them from attributes._
- **Stored files in inline rows** ([#918](https://github.com/arrai-innovations/vueda/issues/918)):
    - An update form that loads a saved file in an inline row now starts unmodified. Replacing or removing the file still counts as a change.

#### Field types

- **Virtualized combobox options** ([#654](https://github.com/arrai-innovations/vueda/issues/654)):
    - Wrapped labels fit their rows, and an ungrouped `WidgetCombobox` opens at the selected option. `ComboboxVirtualizer` uses `estimateSize` only until it measures an option.
      _If your project depends directly on `reka-ui`, raise it to `^2.12.0` so that it shares VUEDA's copy._
- **Labels for selections across multiple pages** ([#729](https://github.com/arrai-innovations/vueda/issues/729)):
    - `storeModelChoices.fetchChoiceLabels` reads every page of labels, including when the number of selected values exceeds `MAX_PAGE_SIZE`.

#### Routing and navigation

- **Navigation follows `routeActions`** ([#793](https://github.com/arrai-innovations/vueda/issues/793)):
    - The menu and `LinkModelView` omit model actions that `routeActions` excludes. A model disappears from the menu when none of its configured actions remain. Workflow transitions stay available.

#### Setup and dependencies

- **Vite reloads on the first visit to a view** ([#904](https://github.com/arrai-innovations/vueda/issues/904)):
    - For npm installations, `vuedaViteConfig` excludes VUEDA from dependency pre-bundling and pre-bundles its startup dependencies. This prevents the dev server from reloading the page as each view opens.
      _Remove `optimizeDeps` workarounds for these reloads, or set `manageInstalledOptimizeDeps: false` to manage the entries yourself._

## v3.0.0-beta.4 (2026-12-10)

### Breaking Changes

#### Forms and validation

- **Default view titles, action labels, and action prompts and toasts use sentence case** ([#581](https://github.com/arrai-innovations/vueda/issues/581)):
    - Generated titles, labels, and toasts capitalize only their first letter and keep verbose names as written: "Update purchase order", "Partial update".
    - Workflow transition buttons on the read, update, and list views show the transition's display name: "Re-open". A transition without a display name shows its code split into words.
    - The default action prompt and toasts start with the action name and leave out the model: "Send reminder email?", "Send reminder email failed".
      _Update end-to-end tests that match the old default text. Pass `confirmMessage`, `actionSuccessSummary`, `actionErrorSummary`, `bannerTitle`, or `title` to keep other wording._

### Features

#### Forms and validation

- **`form-col-*` span classes for fields in `FormGrid`** ([#340](https://github.com/arrai-innovations/vueda/issues/340)):
    - The default theme adds `form-col-3`, `form-col-4`, `form-col-6`, `form-col-8`, `form-col-9`, and `form-col-12`, which give a direct child of `FormGrid` that many of its twelve columns at the same grid width as `data-col`. Put one on `FormModelField` in a `FormModel` `#fields` layout to size a field with no wrapper element. Any other span value has no effect.

### Fixes

#### Forms and validation

- **Warning confirmation on a create no longer reports an error** ([#563](https://github.com/arrai-innovations/vueda/issues/563)):
    - When the server answers a create with warnings that need confirmation, the create view no longer logs `ConfirmationRequiredError` or sends it to Sentry. Before, the view passed the 409 to `ErrorDisplay` for one render before it opened the "Confirm save" dialog. A 409 that carries no warnings digest still shows as a submission error.
    - `useViewCreate`'s `combinedError` now reads `objectForm.state.error` and not the submit instance's error, in the same way as `useViewUpdate`. `useObjectForm` moves each error that its hooks do not handle onto `objectForm.state.error`.

#### Field types

- **Datetime values with a time zone offset in `WidgetDateField` and `WidgetDateRangeField`** ([#595](https://github.com/arrai-innovations/vueda/issues/595)):
    - A datetime value with `Z` or a numeric offset now shows in the browser's time zone. The server sends such values when `USE_TZ` is on.
    - When the user edits a datetime in a form or a filter, the widget sends the UTC instant with a `Z` suffix, such as `2026-01-15T14:00:00.000Z`. Date-only values keep the `YYYY-MM-DD` format.
      _If your project sets `USE_TZ = False`, DRF saves an edited datetime as its UTC time. Set `USE_TZ = True` to save the time that the user entered._
- **`WidgetCombobox` labels for static options** ([#596](https://github.com/arrai-innovations/vueda/issues/596)):
    - A field with `choices` and `many` now shows its choices' labels in the closed combobox and in the option list. Typing in the search box filters the choices by label. This covers a `MultipleChoiceField` and a `ListField` of `ChoiceField`.
    - With static `options` and no `optionLabel`, `WidgetCombobox` now reads each label from `label`. In API mode, the default stays `formatted_name`.
      _If you pass static options with labels in `formatted_name` and no `optionLabel`, set `option-label="formatted_name"`._

#### Routing and navigation

- **Partial Update opens the update view** ([#579](https://github.com/arrai-innovations/vueda/issues/579)):
    - The detail action bar on `ViewRead`, `ViewUpdate`, and `DetailView` offers no "Partial Update" button. The button opened a confirmation page whose request always failed with a `404`.
    - A detail route that names `partial_update` redirects to the `update` route for the same record. The redirect applies to a navigation by path or by name.
      _A view that the application registers for `partial_update` with `setCrudComponents` no longer renders. Give that view a route of its own._

## v3.0.0-beta.3 (2026-12-09)

### Breaking Changes

#### Forms and validation

- **An optional singular inline starts empty** ([#681](https://github.com/arrai-innovations/vueda/issues/681)):
    - `FieldSetSingularStackedInline` now starts an optional relation empty, with its empty state and Create button. This applies to a create form, and to an update form for a parent without a related object. Saving without clicking Create sends the relation as `null`, and the parent saves without a related object. Before, the inline auto-created an empty object, and the save failed validation or created an empty related row unless the user deleted it first. `autoCreateWhenEmpty` now defaults to `false`.
    - A required relation still starts with an auto-created object. The inline reads the field context's required state, so `shouldRequireFn` counts, and a read-only inline no longer auto-creates an object. Model info reports a reverse one-to-one as required unless the parent serializer makes its plain field optional, such as through `Meta.extra_kwargs`.
      _To keep the auto-created object on an optional inline, set `autoCreateWhenEmpty: true` in the relation's `fieldProps`, such as `fieldProps: { profile: { autoCreateWhenEmpty: true } }`._

- **`FormGrid` column spans follow the grid's own width** ([#802](https://github.com/arrai-innovations/vueda/issues/802)):
    - A `data-col` child of `FormGrid` now takes its span when the grid itself is at least 48rem (768 px) wide. Before, spans applied at a 720 px window width.
    - A column span class on a child, such as `@3xl/form-grid:col-span-4`, now overrides the full-width default.
      _`FormGrid` is now a size container, so a parent that sizes to its content (such as an auto-width flex item) collapses it. Give that parent a width._

#### Field types

- **Email and URL fields as links in read views and lists (`EmailDisplay`, `UrlDisplay`)** ([#657](https://github.com/arrai-innovations/vueda/issues/657)):
    - `WidgetEmailReadOnly` and `ColumnEmail` show an email address as a `mailto:` link, and `WidgetUrlReadOnly` and `ColumnUrl` show an `http` or `https` URL as a link. Any other value shows as text, and an empty value shows a dash. These columns render their own link, so a list whose `detailLinkField` names an email or URL column no longer has a row link.
      _To keep a row link on such a list, point `detailLinkField` at another column._

#### Routing and navigation

- **Update requests from `useObjectForm`** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - An update takes its URL from the object instance's `pk`, which `defaultObjectUpdate` reads from its new `pk` argument. The request body holds the form values, or the values that `submitFields` selects, plus the primary key when the caller passes the new `primaryKeyField` and `primaryKey` props, as `ViewUpdate` does.
      _Read the URL value from `pk` in a custom update adapter. Pass `primaryKeyField` and `primaryKey` to `useObjectForm` when an update body must carry the primary key._
- **Delete, action, and transition views load their rows by lookup value** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - For a model whose viewset sets `lookup_field`, `ViewDestroy`, `ViewSelectedObjectsAction`, and `ModelActionForm` load the rows that a route names with one `lookup` query value per lookup value. `ModelActionForm` shows the error of its own row request. When the rows load but a route value has no row, `ModelActionForm` names that value and disables its confirm button, including for a `fetchState` that a host passes.
      _Upgrade the `vueda` server package to 3.0.0b3 or later, which adds the `lookup` filter. Build the filterset of each viewset that sets `lookup_field` on `VuedaFilterSet`. A host that passes `fetchState` must hold every targeted row in its `objectsMap`, keyed by primary key._
- **`LinkModelView` links by lookup value** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - The `pk` prop of `LinkModelView` takes the object's lookup value, the value of `ModelInfo.lookupField`. A `ViewList` or `ObjectsGrid` `field(...)` slot receives the row's lookup value as `lookupValue`, next to `pk`, which stays the primary key.
      _In a list field slot that links to its row, pass `lookupValue` instead of `pk` to `LinkModelView`._

#### Workflow

- **`executeTransition` resolves a bulk run to `target_state` and `objects`** ([#201](https://github.com/arrai-innovations/vueda/issues/201)):
    - A bulk run resolves to the transition's `target_state` and an `objects` map keyed by primary key, which holds each object's state before the run and its result. Its `FormValidationError` still keys each refused object's errors by primary key, and `responseData` keeps the whole body.
      _Code that reads a bulk result by primary key at the top level must read `objects` instead._

### Features

#### Forms and validation

- **`redirectAfter` on `ViewCreate` and `ViewUpdate`** ([#641](https://github.com/arrai-innovations/vueda/issues/641)):
    - `redirectAfter` accepts a route location object, such as `{ name: "notice" }`, and the view opens that location after a save.
    - It also accepts a function that receives the saved object and `{ isUpdate }`. The function returns a view name, a route location object, or `null`, which the view handles in the same way as the prop value. A `null` result keeps the user on the page, and the view awaits a returned promise. Any other result keeps the user on the page and shows an error toast.
- **`ignoredArrayItems` and `toDisplayedPaths` in `utils/submittedPaths`** ([#649](https://github.com/arrai-innovations/vueda/issues/649)):
    - A custom submit flow can now map server feedback to the rows that the form shows. Call `ignoredArrayItems` when you build the request, then pass the server's errors or messages through `toDisplayedPaths`. `useObjectForm` now applies this mapping before it calls its hooks.
- **`initialValue` on the widget context** ([#651](https://github.com/arrai-innovations/vueda/issues/651)):
    - `useWidget` now gives the widget context an `initialValue` state property, which holds the field's initial value from the field context. It is `undefined` when the widget has no field context or is contextless.

#### Model metadata and data loading

- **Default create and update forms follow per-action write locks** ([#638](https://github.com/arrai-innovations/vueda/issues/638)):
    - The default create form leaves out a field that model info reports as locked for `create`. The default update form shows a field locked for `update` with its read-only widget, and neither form submits a locked field. A form that expands a locked relation renders the relation's inline and its rows read-only.
      _If you set `submitFields`, or the create view's `displayFields`, with `setConfig` only to leave out these fields, you can remove those overrides._

#### Routing and navigation

- **Models whose viewset sets `lookup_field`** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - Detail URLs and client routes, including the routes of a list selection, carry the value of `ModelInfo.lookupField`. The read, update, delete, action, and transition views load their rows by that value. They send each row's primary key in bulk bodies, update bodies, and workflow requests, and the read and update views keep live updates. `WidgetReadOnly`, the read-only `WidgetCombobox`, `ColumnModelLink`, and `ColumnModelLinks` link an object, including a related object, to its read view by its lookup value.

#### Workflow

- **`ViewExecuteTransition` names the states and skips refused records** ([#201](https://github.com/arrai-innovations/vueda/issues/201)):
    - The banner names the transition's target state and the states that the selected records are in. The view skips a record that the server refuses instead of blocking the confirm. It does not skip a record that the server refuses only for a held row lock. A confirm refused for a record that moved after the page opened saves nothing, and a warning toast says so and names the record. `ModelActionForm` takes the new `skippedPks` and `pkNotices` props, and labels the confirm button with the count of records that it runs on, such as "Approve (2 of 3)". It shows the message for a record that is already in the target state through the new `info` severity of `FieldMessage`, as muted text after an info icon.

### Fixes

#### Lists and querying

- **`ViewList` shows model config errors** ([#770](https://github.com/arrai-innovations/vueda/issues/770)):
    - When the model config fails to load, `ViewList` now shows an alert that says "There was an error while getting model information." Before, the view rendered an empty list, and the error appeared only in the browser console. `useViewList` returns the model config error in `list.error` and `list.errored`, and adds `list.whileText` to describe which request failed.
      _A custom list view that composes `useViewList` can pass `list.whileText` to its `ErrorDisplay`._

#### Forms and validation

- **Rows of a read-only inline are read-only on create and update forms** ([#536](https://github.com/arrai-innovations/vueda/issues/536)):
    - When `expandable_fields` declares a relation `read_only`, or `fieldProps` sets `readOnly: true` on an inline, every input in the inline's rows now renders read-only. Before, the rows stayed editable, and the server dropped the edited values without an error. This holds for the stacked, singular stacked, and tabular layouts.
      _To keep one sub-field editable inside a read-only inline, set `readOnly: false` on its dotted name, such as `fieldProps: { "lines.note": { readOnly: false } }`._
- **Removing a singular inline object when `submitFields` narrows it** ([#633](https://github.com/arrai-innovations/vueda/issues/633)):
    - When a model config's `submitFields` names a relation by a dotted entry, such as `address.city`, a saved singular inline object marked "Delete on save" now sends the relation as `null`. Before, the save left the relation out of the body, and the object stayed.
- **Saving a form whose singular inline holds no object** ([#680](https://github.com/arrai-innovations/vueda/issues/680)):
    - A create or update form now saves when an optional singular inline holds no object. The request names the relation in `e` and sends `null`, so the parent saves without a related object. Before, the server rejected that `null` with a `400` or `500` unless the serializer listed the relation in `Meta.read_only_fields`.
    - A create or update request names an inline relation in `e` only when the request body sends that relation. A relation that `submitFields` leaves out, such as one whose plain field is read-only, stays out of `e` too. The server requires each relation that `e` names, so it rejected such a request with a `400`.

#### Field types

- **Relation fields that the server marks read-only show a linked label** ([#700](https://github.com/arrai-innovations/vueda/issues/700)):
    - A foreign key or many-to-many field that the serializer declares `read_only=True` now shows each related object's label as a link, instead of its primary key. The related model needs a registered viewset.
      _If you customized a widget or a slot to show these labels as links, you can remove that customization._
- **`WidgetPreviewableTemplate` preview styling** ([#795](https://github.com/arrai-innovations/vueda/issues/795)):
    - VUEDA now depends on `@tailwindcss/typography` and loads it in `base.css`, so the template preview has typography styles.
    - The `preview` theme key uses the new `prose-vueda` utility, which colors `prose` content with VUEDA's color tokens in both light and dark mode, and sets the text in VUEDA's 14px reading size.
      _If your stylesheet loads `@plugin "@tailwindcss/typography"` itself, remove that line, since a second load compiles the typography styles twice._

#### Model metadata and data loading

- **`setConfig` after views render** ([#639](https://github.com/arrai-innovations/vueda/issues/639)):
    - A `setConfig` call now rebuilds each built, running, or failed config of that model, and leaves other models' configs cached. A view on screen keeps its current config until the rebuild succeeds, then shows the new overrides. Before, the view's `config` read `undefined`, so a list lost its column config, and detail and create views threw a `TypeError`.

#### Routing and navigation

- **`ViewNotFound` names the CRUD URL that a route guard refused** ([#289](https://github.com/arrai-innovations/vueda/issues/289)):
    - When `makeCRUDRoutes` refuses a model or action, the redirect to `actionRedirect` now carries the refused path as a `redirect` query value. `ViewNotFound` describes that path as "Page unavailable" instead of describing `/` as an unmatched route. The "Action Not Found" toast now reads "Action Unavailable", because the client cannot tell a missing action from one the user may not use.
      _Update tests or custom pages that match the "Action Not Found" text._
- **`useNavigation` lists only the models and actions that the user can open** ([#716](https://github.com/arrai-innovations/vueda/issues/716)):
    - A model entry lists a configured action only when the model's model info or workflow transitions include it. A model drops out of the menu when the server refuses its model info with a `403`, or when the user can open none of its configured actions.
    - Other failures to load a model now set `error` and `errored`, which never changed before, and `useModelConfig` no longer logs a `403` refusal.

## v3.0.0-beta.2 (2026-11-12)

### Breaking Changes

#### Lists and querying

- **`ViewList` `displayFields`, `fieldDetails`, and `fetchFields` props** ([#671](https://github.com/arrai-innovations/vueda/issues/671)):
    - The `displayFields` prop takes a list of field names, the same shape as the model config's `displayFields`, and the new `fieldDetails` prop takes overrides by field name. Each column and sort label is built from the field's model info with the `fieldDetails` entry on top, so a column from the prop renders the same way as one from the model config. The `fetchFields` prop replaces `listFields`.
      _Replace an object passed to `displayFields` with its keys, and move each entry's keys into `fieldDetails` under the same name. Rename `listFields` to `fetchFields`. A list shell that calls `useViewList` directly makes the same changes to its `displayFields` and `listFields` options._

#### Forms and validation

- **Action confirmation views laid out as pages** ([#578](https://github.com/arrai-innovations/vueda/issues/578)):
    - `ViewAction`, `ViewExecuteTransition`, `ViewActivate`, `ViewDeactivate`, and `ViewDestroy` now place the confirm button in the sticky action bar under the page title and their content in the page gutter, as `ViewRead` and `ViewUpdate` do, and the confirm button names the action instead of reading "Yes, continue". `ActionForm` and `ModelActionForm` gain a `page` prop for this layout, and selected-record chips show formatted names without primary keys.
      _Overrides of the removed `ViewDestroy.card` and `ViewDestroy.body` theme keys no longer apply; restyle the destroy page through the `ModelActionForm` and `ActionForm` keys instead._
- **Action views send extra actions to their routed URL with a method that the action accepts** ([#635](https://github.com/arrai-innovations/vueda/issues/635)):
    - `ModelActionForm` and the action views built on it send an extra action to the `urlPath` that model info reports, with a write method that the action's `methodNames` lists. The form sends `PUT` when `methodNames` lists it and otherwise the first listed write method, and the `requestMethod` prop chooses another listed method in place of that default. When the action has no such method, `ModelActionForm`, `ViewAction`, `ViewDestroy`, `ViewActivate`, and `ViewDeactivate` disable the confirm button, tell the user that only viewing is permitted, and send no request.
      _A host that renders `ModelActionForm` for an endpoint missing from model info, such as a route without `@action`, must pass `run-action` to send the request._

#### Field types

- **Read-only `SlugRelatedField` fields show their choice label** ([#585](https://github.com/arrai-innovations/vueda/issues/585)):
    - The `SlugRelatedField` type mapping now names the new `WidgetModelReadOnly` as its read-only widget. It reads the label from the field choices endpoint, the same source as the edit options of `WidgetModel`, so the related model needs no viewset and a slug value shows its label. The value is shown as text, not as a link to the related record.
      _A `widget-read-only(<name>)link-item` slot override on such a field no longer renders; move it to the `text-item` slot._
- **`WidgetReadOnly` renders its prefix and suffix around a `link-item` or `text-item` slot override** ([#652](https://github.com/arrai-innovations/vueda/issues/652)):
    - A `link-item` override now replaces only each linked label, and a `text-item` override replaces only the plain-text value. The widget's `prefix` and `suffix` props render around the override, as they render around the default content.
      _A project whose `link-item` or `text-item` override renders its own prefix or suffix must remove that text, or stop passing the `prefix` and `suffix` props._

#### Model metadata and data loading

- **Action URLs use the action segment as given** ([#635](https://github.com/arrai-innovations/vueda/issues/635)):
    - `getDetailUrl`, `getListUrl`, and the CRUD adapters put `action` into the URL as given, so dashes no longer become underscores. `getServerActionName` is removed. `defaultObjectExecuteAction` and `defaultListExecuteAction` take an optional `urlPath` for the URL segment, which defaults to `action`.
      _Pass the routed segment as `action`, such as `mark_paid`. For an extra action, that segment is the `urlPath` that model info reports for it. Remove imports of `getServerActionName`._

#### Routing and navigation

- **Project views in `src/views` replace VUEDA's views** ([#658](https://github.com/arrai-innovations/vueda/issues/658)):
    - Each built-in action, such as `list`, now renders the project's `@/views/View<Name><App><Model>.vue`, then `@/views/View<Name>.vue`, before VUEDA's view, and a custom action or transition without its own view renders `@/views/ViewAction.vue` or `@/views/ViewExecuteTransition.vue` first. `vuedaViteConfig` now sets the `@` alias to the project's `src` directory, and a project's own `@` in `extraAliases` replaces it. [View Component Resolution Order](../../core-concepts/routing-and-view-resolution-model.md#view-component-resolution-order) lists every file name and how a `setCrudComponents` entry replaces this lookup.
      _Rename any existing `src/views` file that matches one of these names but is not meant to replace a VUEDA view, such as `ViewList.vue` or `ViewAction.vue`._

#### Setup and dependencies

- **`@tiptap/extension-underline` removed from the client dependencies** ([#616](https://github.com/arrai-innovations/vueda/issues/616)):
    - The client no longer installs `@tiptap/extension-underline`. `WidgetHtml` gets the Underline extension from `@tiptap/starter-kit`.
      _An application that imports `@tiptap/extension-underline` directly must add it to its own dependencies._

### Features

#### Lists and querying

- **Choice labels in list columns** ([#645](https://github.com/arrai-innovations/vueda/issues/645)):
    - `ColumnText` shows a choice field's stored value as its [choice label](../../guides/customize-list-column-rendering.md), such as `Office` for `office`, and joins the labels of a many-valued field with `, `. The labels come from the field's `displayChoices`. When the field has none, they come from its `choices`, if those are a static list.
      _A project can remove a `field(<col>)` slot or column override that it added only to show choice labels._
- **To-many list columns show linked labels** ([#646](https://github.com/arrai-innovations/vueda/issues/646)):
    - A new default column, `ColumnModelLinks`, renders many-to-many fields and reverse foreign keys. An expanded relation shows the first three related labels, each linked when the viewer can open its view, and a "+N more" button opens a popover with the rest. An unexpanded relation shows its count, such as "3 items", in place of a `JSON` array of pks.
      _To show labels, expand the relation in the list request. See [Link a To-Many Column](../../guides/customize-list-column-rendering.md#link-a-to-many-column)._

#### Forms and validation

- **Record name heading on read and update views** ([#574](https://github.com/arrai-innovations/vueda/issues/574)):
    - `ViewRead`, `ViewUpdate`, and `DetailView` now show a heading above the fields that names the record by its formatted name, and they request `formatted_name` when the view's field lists leave it out. The `record-name` slot and the `recordName` and `recordNameSkeleton` theme keys customize the heading.
      _A serializer that shows `formatted_name` as a visible field now shows the name twice. Set `style={"hidden": True}` on that field to remove the field row._
- **Remove a saved `FieldSetSingularStackedInline` row** ([#610](https://github.com/arrai-innovations/vueda/issues/610)):
    - A writable singular stacked inline whose field is not required now shows a "Delete on save" toggle on its saved row. A pressed toggle keeps the row visible and makes the form submit the field as `null`, so saving removes the related object. The `destroy-toggle` slot and the `FieldSetStackedInlineRow.destroyToggle` theme key customize the toggle, and the singular inline no longer renders the `destroy-checkbox` slot.
- **Submit a form field as `null` without changing its value** ([#610](https://github.com/arrai-innovations/vueda/issues/610)):
    - `FormContext.submitAsNull(path)` and `FieldContext.submitAsNull()` make `submittingValues` hold `null` at a path while `values` keeps what the widgets show. `removeSubmitAsNull` sends the value again. Unlike an ignored field, the field still counts as modified.
- **Form props on `ViewRead` and `ViewCreate`** ([#611](https://github.com/arrai-innovations/vueda/issues/611)):
    - `ViewRead` now accepts `fetchFields` and the same form props as `ViewUpdate` and `DetailView`, such as `fields`, `expand`, `fieldProps`, and `formProps`. `ViewCreate` now also accepts `fields`, `fieldDetails`, `expand`, and `expandDetails` as its own props. Before, both views rendered these props as HTML attributes and ignored them.

#### Permissions

- **Model links show only views that the viewer can open** ([#643](https://github.com/arrai-innovations/vueda/issues/643)):
    - `LinkModelView` and the components that render through it, such as `ColumnModelLink`, render a link only when the target model's info or its workflow transitions list the view's action. Otherwise the label renders as plain text. The `view` prop of `LinkModelView` and `ColumnModelLink` accepts an ordered array, such as `["update", "read"]`, and links to the first view that the viewer can open.
- **Page-title actions render as buttons** ([#643](https://github.com/arrai-innovations/vueda/issues/643)):
    - The page-title actions in `DetailView`, `ViewRead`, `ViewUpdate`, `ViewCreate`, and `ViewList` now render as buttons instead of links, so they no longer offer "open in new tab" or a link preview.
      _Update end-to-end tests that select these page-title actions as `a` elements or by their `href` so that they select buttons instead._

#### History

- **`ViewHistoryList` shows workflow state changes** ([#527](https://github.com/arrai-innovations/vueda/issues/527)):
    - An event with `relation: "state"` reads "Workflow state" in the Model cell, and its `changes` show the old and new state. The cell carries `data-relation="state"` for theming.

#### Live updates

- **Live updates (`setupObjectStreams`)** ([#672](https://github.com/arrai-innovations/vueda/issues/672)):
    - After `setupObjectStreams()`, read and list views fetch again when a record changes on the server, and an update view shows a notice with a Reload button instead of changing the form. `ViewUpdate` adds a `change-notice` slot and `ViewRead` a `deleted-notice` slot.
    - [Set Up Websocket Subscriptions](../../guides/set-up-websocket-subscriptions.md) covers the server setup that it needs.

### Fixes

#### Forms and validation

- **Stacked inline row actions in narrow layouts** ([#598](https://github.com/arrai-innovations/vueda/issues/598)):
    - In `FieldSetStackedInline` and `FieldSetSingularStackedInline`, a row's action bar becomes a full-width footer below the row's fields when the row list is narrower than the `md` container size (28rem by default). In wider lists, the action bar stays beside the fields at the top end of the row.
- **`WidgetHtml` keeps a loaded record's HTML as saved** ([#612](https://github.com/arrai-innovations/vueda/issues/612)):
    - Since `client-v3.0.0-beta.1`, saving an update form wrote back each `WidgetHtml` value as the editor had rewritten it on load, even when the user changed nothing. The rewrite drops markup that the editor does not support, such as inline styles, classes, tables, and images. A loaded value now stays exactly as saved.
      _Check `WidgetHtml` values that have such markup and that were saved through an update form since `client-v3.0.0-beta.1`. Restore lost markup from a backup or from model history._
- **`FieldSetSingularStackedInline` keeps a saved object on update forms** ([#679](https://github.com/arrai-innovations/vueda/issues/679)):
    - Since `client-v3.0.0-beta.1`, an update form could replace a singular inline's saved object with an empty row when the inline's field objects loaded or changed after the record. Saving the form then sent the empty object in place of the saved one. The inline now auto-creates an empty object only when its field holds none, such as on a create form for an inline that is required or has `autoCreateWhenEmpty`.

#### Field types

- **`WidgetHtml` values match what the user did** ([#616](https://github.com/arrai-innovations/vueda/issues/616)):
    - Clearing the editor now sets the field to `""` instead of `<p></p>`, so a required field that the user clears fails the required check. A field that loaded empty and that the user clears again stays unmodified.
- **Read-only to-many fields show a linked label for each related object** ([#652](https://github.com/arrai-innovations/vueda/issues/652)):
    - `WidgetReadOnly` in lookup mode shows each related object of a many-to-many field as its `formatted_name`, separated by commas. An expanded value needs no request, and an unexpanded value loads its objects in one request. An empty relation shows the empty value.
      _A project that added a widget override or a slot only to show these labels can remove it, when the related model has a registered viewset and the view or model config makes the field read-only._
- **Labels for boolean fields in read views and lists** ([#665](https://github.com/arrai-innovations/vueda/issues/665)):
    - `WidgetBooleanReadOnly` and `ColumnBoolean` show a boolean field's [display labels](../../guides/customize-model-info-metadata.md#add-display-only-value-labels) in place of "Yes" and "No". A boolean field with static `choices` shows their labels too. A null value with a label shows that label in place of the dash.

#### Model metadata and data loading

- **`MultipleChoiceField` renders a multi-select** ([#650](https://github.com/arrai-innovations/vueda/issues/650)):
    - An editable form shows a `MultipleChoiceField` with the multi-select `WidgetCombobox` and submits a list of choices. Before, the form failed with "No widget component found".
      _Upgrade the server to 3.0.0b2, whose model info reports a `MultipleChoiceField` as `many`._
- **Serializer field subclasses use their ancestor's mappings** ([#650](https://github.com/arrai-innovations/vueda/issues/650)):
    - A project's own serializer field subclass now renders with the widget, column, props, and initial value of its nearest ancestor class that has a type mapping. Before, an editable form failed with "No widget component found" for such a field. A reverse foreign key declared with a `ManyRelatedField` subclass now renders read-only.
      _Upgrade the server to 3.0.0b2, whose model info lists each field's serializer ancestors in `type_serializer_ancestors`._

## v3.0.0-beta.1 (2026-10-21)

This is the first public beta of the VUEDA v3 client. It builds list, detail, form, action, and workflow screens from the metadata that the VUEDA server publishes. A project on client v2.0.4 upgrades with [Upgrade from VUEDA v2](../../guides/upgrade-from-v2.md), which also covers the matching server upgrade.

### Installation and Requirements

Install the beta from the public npm registry by its `beta` tag:

```bash
pnpm add @arrai-innovations/vueda@beta
```

The client requires:

- Node 22 or later.
- Vue 3.5, Vue Router 4.5, and Pinia 3.
- The peer dependencies in `package.json`, including `@arrai-innovations/reactive-helpers` 25, `@vueuse/core` 14, and `@arrai-innovations/vue-sonner` 2.0.11.
- Tailwind CSS 4 with `@tailwindcss/vite` for the default theme.
- A v3 VUEDA server. The client reads metadata shapes that only the v3 server sends.

[Client Plugin Prerequisites](../../guides/client-plugin-prerequisites.md) lists the setup that the application performs before it mounts.

### Capabilities

- **Controls and theme.** VUEDA ships its own controls, built on Reka UI, and a default theme of Tailwind classes and CSS tokens. You can restyle one instance, one component, a family of components, or the whole brand. [Theming and Customization](../../core-concepts/theming-and-customization.md) describes the four scopes.
- **Icons.** Components resolve icons through a registry. A Font Awesome Free preset fills it. [Register the Icons](../../guides/client-plugin-prerequisites.md#register-the-icons) shows the setup.
- **Layout.** The application layout owns the page title, page actions, and sticky bars, and views contribute to them. [Place the Page Title and Page Actions](../../guides/place-page-title-and-actions.md) shows the setup.
- **Lists.** List views sort by several fields through chips and keep the sort in the URL. They filter through chips with typed inputs, open scoped lists, and link rows to detail views. Columns render by field type and can show server column totals. [Configure `list`/`read`/`create`/`update` Views](../../guides/configure-crud-views.md) covers the options.
- **Forms.** Forms confirm server warnings before a write, upload files at any depth of a nested form, and render read-only values formatted by field type. A read-only file field shows a link to the stored file, and a user can clear an optional file field. [Require Confirmation Before a Write](../../guides/require-write-confirmation.md) covers the confirmation step.
- **Routing.** `makeCRUDRoutes` opens a route for each workflow transition by its code, rechecks access when the signed-in user changes, and honors the `routeActions` allowlist. [Routing and View Resolution Model](../../core-concepts/routing-and-view-resolution-model.md) describes the guard chain.
- **Auth views.** Default sign-in, forgot-password, reset-password, and reauthentication views cover two-factor sign-in and code-based reauthentication. [Build Auth Views](../../guides/build-auth-views.md) shows the routes that they expect. `AuthForm` keeps its reauthentication and sign-in redirects. Pass its `onSubmissionErrorHandler` prop to handle its other submission errors, as [Build a Form for a Signed-In Operation](../../guides/build-auth-views.md#build-a-form-for-a-signed-in-operation) describes.
- **User changes.** Stores clear metadata, configuration, choices, and workflow data when the signed-in user changes. [When the Signed-In User Changes](../../core-concepts/reactive-data-flow.md#when-the-signed-in-user-changes) lists what clears.
- **Build integration.** `vuedaViteConfig()` sets up the `@vueda` alias and deduplicates peer packages. When you pass your `src` directory as its `@` alias, it also finds convention-named action views.

### Known Limitations

- `useVersion().newClientAvailable` stays false unless the project defines `VITE_PACKAGE_VERSION` itself, because `vuedaViteConfig()` does not define it ([#300](https://github.com/arrai-innovations/vueda/issues/300)).
- Relation selects built on `WidgetModel` load only the first 200 options and have no search. List filter dropdowns have the same limit ([#381](https://github.com/arrai-innovations/vueda/issues/381)). `WidgetCombobox`, the default relation widget, searches the list endpoint and does not have this limit.
- A form does not report fields that failed to render. A user can submit a form with a field that they never saw ([#197](https://github.com/arrai-innovations/vueda/issues/197)).
- The client uses fixed query parameter names. A server that renames `o`, `s`, the page parameters, or `ct` needs a matching client change ([#301](https://github.com/arrai-innovations/vueda/issues/301)).
- A built-in theme module that loads after the application calls `setClassMerger` replaces the application's class merger ([#467](https://github.com/arrai-innovations/vueda/issues/467)).
- The design review of the default theme is incomplete, so default styles may change between betas ([#248](https://github.com/arrai-innovations/vueda/issues/248)).

## Public Baseline

VUEDA client versions before v3.0.0-beta.1 were private releases or prereleases. This page starts the public history at v3.0.0-beta.1.
