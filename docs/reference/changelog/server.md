---
title: Server
type: reference
audience: integrator
status: draft
---

# Server Changelog

Integrator-facing changes for the `vueda` Python package.

Use this page for changes that affect server package consumers: Django apps, settings, serializers, viewsets, permissions, metadata responses, management commands, migrations, REST behavior, and compatibility notes.

<!-- towncrier release notes start -->

## v3.0.0b7 (2026-12-24)

### Breaking Changes

#### Model metadata and data loading

- **Field lists of `expandable_fields` entries on reads** ([#965](https://github.com/arrai-innovations/vueda/issues/965)):
    - An expand whose `Meta.expandable_fields` entry passes its own `f` list returns only the fields in that list, by default and for a wildcard such as `f=owner.*`. When the list leaves out `group` and `formatted_name`, the nested expand `e=owner.group` and the field name `f=owner.formatted_name` each return a `400`. See [Multi-level Field and Expand Data](../../core-concepts/field-and-expand-semantics.md#multi-level-field-and-expand-data).
      _Add each field and nested relation that a client reads from an expanded object to the entry's `f` list. Include `formatted_name`, which VUEDA's client shows as the label of an expanded object. Include `formatted_name` in each serializer's `Meta.fields` too, because a request that names it returns a `400` when the serializer leaves it out._

#### Auth and users

- **The forgot password form sends a link to a user who has no password and has never signed in** ([#953](https://github.com/arrai-innovations/vueda/issues/953)):
    - An active user who has no usable password and has never signed in, such as a user whose welcome link expired, now gets a link. The system user no longer gets a link. The new `can_request_password_reset` method on `AbstractVUEDAUser` decides which active users get a link.
      _If your project creates single sign-on accounts before their first sign-in, or accounts that use only API tokens, override the method to refuse them. [Choose Who Receives a Link](../../guides/build-auth-views.md#choose-who-receives-a-link) shows how._
- **`ResendWelcomeEmailView` is removed** ([#953](https://github.com/arrai-innovations/vueda/issues/953)):
    - `vueda.user.urls` did not include a route for this view.
      _If your project routes it, add `SendPasswordResetActionViewSetMixin` to your user viewset and use its `send_password_reset` action. [Send Account Emails](../../guides/send-account-emails.md) gives the steps._
- **CSRF check on the sign-in and two-factor routes (`login/`, `2fa/authenticate/`, `reauthenticate/`, `2fa/reauthenticate/`, `2fa/recovery-codes/`)** ([GHSA-3gm5-35w8-f7g5](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-3gm5-35w8-f7g5)):
    - These routes now refuse a request without a valid CSRF token with `403`, as Django's CSRF middleware refuses any other form. Before, they accepted cross-site requests, so another site could sign a visitor in to the attacker's account. `who-is` now sets the CSRF cookie for a visitor who has not signed in, so that the first sign-in request can carry the token.
      _A client other than VUEDA's own must read the CSRF cookie and send it in the `X-CSRFToken` header on these routes, and read it again after signing in. Over HTTPS, a client outside a browser must also send an `Origin` or `Referer` header._

#### VDQ

- **VDQ message content (`vueda_vdq.read_standard_content`, `vueda_vdq.read_security_content`, `vueda.vdq.registry`)** ([GHSA-7fpv-277r-27wc](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-7fpv-277r-27wc)):
    - A user who may list or read queue items and sent items no longer sees a message's content (an email's text, HTML, and attachments, or an SMS body) without the permission that the message's new email category names. Password reset, welcome, and sign-in code messages are in the `security` category, and so is every message that was queued before the upgrade or whose email code is not registered. When the link or sign-in code in one of VUEDA's own messages expires, VDQ stops showing, sending, and resending that message, and a Celery beat task deletes its content.
      _Run `migrate`: without it, the forgot password form answers `204` and sends no email. Register the code of each ordinary email in the `standard` category with `register_email`, and pass it to `add_email` and `add_sms` as `email_code`. Grant `vueda_vdq.read_standard_content` to the roles that read ordinary messages, together with `vueda_vdq.list_anymailqueueitem` or `vueda_vdq.list_smsqueueitem`. Grant `vueda_vdq.read_security_content` only to roles that may already change any user's password. Run Celery beat even without Twilio. [Review Authorization Changes](../../guides/upgrade-from-v2.md#review-authorization-changes) describes each step._

### Features

#### Auth and users

- **`SendPasswordResetActionViewSetMixin` lets staff send users a password reset link by email** ([#955](https://github.com/arrai-innovations/vueda/issues/955)):
    - The mixin adds a `send_password_reset` action for one row or several, on a viewset for the user model or for a model that links to a user. The action needs the `send_password_reset_<model>` permission, which `update_<model>` does not cover. [Send Account Emails](../../guides/send-account-emails.md) covers the methods to override and the new `password_reset` email template.
      _To use the action, declare the permission in the model's `Meta.permissions` and migrate. If your user adapter replaces `template_prefix_mapping`, add a `password_reset` entry._

### Fixes

#### Auth and users

- **Forgot password email address (`forgot-password/`, `validate_ascii_email_local_part`)** ([GHSA-jvw8-xj6q-r3xr](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-jvw8-xj6q-r3xr)):
    - The forgot password email now goes to the address stored on the account, not to the address as typed. Before, some look-alike addresses matched the account, such as one with U+017F (long s) for `s` or with `ß` for `ss` in the domain, so the reset link could go to a different mailbox. VUEDA now also refuses a non-ASCII character before the `@` in the forgot password form and in `UserSerializer`, while internationalized domain names still work.
- **Forgot password response time (`forgot-password/`, `VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS`)** ([GHSA-wxjq-pmj8-36v3](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-wxjq-pmj8-36v3)):
    - The forgot password endpoint now answers no sooner than `VUEDA_FORGOT_PASSWORD_MIN_RESPONSE_SECONDS` after a request arrives, 1 second by default. Before, building and sending the email made a request for an existing account answer later than one for an unknown address, which revealed which addresses have accounts. Without VDQ, a request whose email cannot be sent now answers `204` and logs the error, where it answered `500` before.
      _If your mail server can take longer than the minimum, send email through VDQ, or raise the setting. If you watch for `500` responses to notice mail failures, watch the server log instead._

## v3.0.0b6 (2026-12-22)

### Breaking Changes

#### Permissions

- **Related rows that an expand returns** ([GHSA-w6cq-49fp-x22w](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-w6cq-49fp-x22w)) ([#813](https://github.com/arrai-innovations/vueda/issues/813)):
    - An expand (`e`) returns a related row's fields only to a user who may list that row on the related model, under the rule that writes use for the rows that they link. A to-one or generic foreign key expand of any other row returns its primary key in place of the object, and a to-many expand leaves the row out. The rule applies at each level of a dotted expand, on `list`, `retrieve`, and write responses.
      _Give `list` on each related model to the roles that read its fields through an expand. In your own client code, accept a primary key where an expanded object was. [Related Rows That an Expand Returns](../../core-concepts/field-and-expand-semantics.md#related-rows-that-an-expand-returns) describes the rule._
- **Nested writes and the rows that a user may not list** ([GHSA-5qgf-34xp-3qgq](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-5qgf-34xp-3qgq)) ([#942](https://github.com/arrai-innovations/vueda/issues/942)):
    - A nested write changes, unlinks, or removes only the related rows that the user may list on the related model. Every other related row keeps its data and its link, even when the body leaves the row out or sends `null` for a reverse one-to-one relation. A child row whose primary key matches none of the parent's rows that the user may list answers `400`, where it created a new row before.
      _Give `list` on each child model to the roles that edit its rows inside a parent. Leave the primary key out of a row that a client wants to create. Move an override of drf-writable-nested's `delete_reverse_relations_if_need` to `perform_nested_delete_or_update`. [Rows That the User May Not List](../../core-concepts/nested-write-compatibility.md#rows-that-the-user-may-not-list) describes the rule and how a field can opt out of it._

#### Auth and users

- **`UserSerializer` checks passwords against the account, and the default validators are stricter** ([#978](https://github.com/arrai-innovations/vueda/issues/978)):
    - `UserSerializer.validate` now runs `AUTH_PASSWORD_VALIDATORS` with the email and name that the write leaves, and compares `password_confirm` with `password`. VUEDA's default list adds `UserAttributeSimilarityValidator` and `NumericPasswordValidator`, so new passwords that resemble the email or name, or that hold only digits, fail. Existing passwords keep working.
      _A subclass that overrides `validate` must call `super().validate(attrs)`, or its writes skip these checks. `validate_password` and `validate_password_confirm` remain as hooks that return the value. Remove any use of `UserSerializer.TEMPORARY_PASSWORD`, which is gone. If your project sets its own `AUTH_PASSWORD_VALIDATORS`, add `UserAttributeSimilarityValidator` with `"OPTIONS": {"user_attributes": ("email", "name")}` to get the similarity check._
- **Creating a user, setting a password, or changing an email through `UserSerializer` requires a recent reauthentication** ([#982](https://github.com/arrai-innovations/vueda/issues/982)):
    - A user signed in through a session who creates a user, sets a password, or changes the email address of an existing user through `UserSerializer` must have reauthenticated within `ACCOUNT_REAUTHENTICATION_TIMEOUT`. Otherwise the write answers `401` with `Reauthentication required`, or `403` for a user who has to set their own password first. A user who changes their own password this way now stays signed in, and their other sessions end.
      _Upgrade the client together with the server: VUEDA's create and update forms then ask for the reauthentication. Any other client that writes users this way must send the user to reauthenticate when it receives that response, then send the write again. A `UserSerializer` subclass that refused self-service password changes for this reason can drop that rule._

### Features

#### Field types

- **Labels of relation fields marked `read_only=True`** ([#622](https://github.com/arrai-innovations/vueda/issues/622)):
    - Model info reports `labels_from_choices` and `opens_related_row` for each relation field marked `read_only=True` that names its related model. `labels_from_choices` is `true` for a primary key or slug relation. The field choices endpoint then labels the values that a request passes in `value`, from the related rows that the user may list.

### Fixes

#### Auth and users

- **A welcome-email user write no longer stores a known placeholder password** ([GHSA-8wvc-6mj5-g8vp](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-8wvc-6mj5-g8vp)) ([#978](https://github.com/arrai-innovations/vueda/issues/978)):
    - A user write that set `send_welcome_email_on_create` and sent no password could store `TEMPORARY_DUMMY_PASSWORD` as a working password. That happened in a create or update of a nested user, such as a customer form that also writes its user, and in a `many=True` create. Such a write now sets no password, so a new user has an unusable password until they follow the welcome email.
      _Upgrading does not repair an account that already has the placeholder. If your project writes users through a nested serializer or with `many=True`, run the script in the advisory. It finds each affected account and replaces its password. Then ask those users to reset their passwords._

## v3.0.0b5 (2026-12-17)

### Breaking Changes

#### Forms and validation

- **Nested writes respect the declared fields** ([#424](https://github.com/arrai-innovations/vueda/issues/424)):
    - A nested `VuedaSerializer` rejects unknown keys with a `400` at the row's path. A row can still use `pk` to identify an existing record. When `expandable_fields` limits a nested serializer's fields, the write validates and saves only those fields.
      _Remove extra keys from nested rows. Include each field that the client needs to write in the relation's field list._
- **Use `nw` for nested writes and `e` for the response** ([#688](https://github.com/arrai-innovations/vueda/issues/688)):
    - A write reads nested objects only for relations that `nw` (`NESTED_WRITE_PARAM`) names. It accepts top-level entries in `Meta.expandable_fields` that the action permits. Sending an object for another expandable relation returns `400`.
      _Upgrade the client to `3.0.0-beta.5` or [name nested relations in `nw`](../../core-concepts/field-and-expand-semantics.md#sparse-fields-and-expand-on-writes) in your own requests. Use `nw=groups` when setting `UserSerializer.groups`. Keep only response expansions in `e`._
- **Relation field types in model info** ([#753](https://github.com/arrai-innovations/vueda/issues/753)):
    - `VuedaSerializer` builds undeclared relations as `VuedaPrimaryKeyRelatedField` or, for a foreign key with `to_field`, `VuedaSlugRelatedField`. Model info reports the VUEDA class in `type_serializer`.
      _Code that matches `PrimaryKeyRelatedField` or `SlugRelatedField` should also check `type_serializer_ancestors`._
- **Order and labels of relation options** ([#753](https://github.com/arrai-innovations/vueda/issues/753)):
    - For labels from `get_formatted_name()`, the field choices endpoint follows the field's queryset order and breaks ties by primary key. If the model also has a `formatted_name` column, that column supplies the label.
      _To order by label, set `formatted_name_lookup_expression` or order the field's queryset by the columns that make up the label._

#### Model metadata and data loading

- **OpenAPI error schemas and model info examples** ([#413](https://github.com/arrai-innovations/vueda/issues/413)):
    - Model info and workflow endpoints share the `VuedaError` schema. `MODEL_INFO_DETAIL_EXAMPLES` in `vueda.info.schema` is now a list of `OpenApiExample` objects.
      _Replace imports of `WorkflowErrorSerializer` with `VuedaErrorSerializer` from `vueda.core.schema`. Find examples by their `name` attribute._
- **Custom OpenAPI request and response schemas** ([#413](https://github.com/arrai-innovations/vueda/issues/413)):
    - The schema generator ignores `customize_schema_request_data` and `customize_schema_response_data` on serializers. The `vueda.core.open_api` module drops `get_components_by_ref`, `recursive_replace_refs` and `replace_refs_with_schema`.
      _Declare schemas and examples on the view with drf-spectacular's `extend_schema` or `extend_schema_view`._
- **Generated field and filter labels use sentence case** ([#911](https://github.com/arrai-innovations/vueda/issues/911)):
    - Model info now generates labels such as “Last login” and “ID is in”. Explicit serializer and filter labels keep their spelling.
      _Update tests, snapshots and code that match generated list headers, form labels or filter names._

#### Permissions

- **VDQ email attachment downloads** ([GHSA-rc6x-jw9g-2f33](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-rc6x-jw9g-2f33)):
    - Any signed-in user could download any stored email attachment by ID. The server now requires read access to at least one linked queue item or sent item. A denied download returns the same `404` as a missing attachment.
      _Review [download access](../../core-concepts/vdq-and-background-work.md#attachment-downloads) and [check for past exposure](../../guides/upgrade-from-v2.md#assess-v2-security-exposure)._
- **Related rows that a write may link** ([#466](https://github.com/arrai-innovations/vueda/issues/466), [#780](https://github.com/arrai-innovations/vueda/issues/780)):
    - Relation fields, nested writes that link existing rows and generic foreign keys now accept only rows that the user may list on the target model. Field choices apply the same rule within the field's queryset, including workflow grants of `list`. Existing links can stay unchanged.
      _Give roles `list` on the models they need to link and check their row rules. Replace fields that `vueda_info.E020` reports with VUEDA relation fields. Use `links_any_row=True` on a relation field or `ContentTypeField` only where the [list restriction](../../core-concepts/permission-model.md#related-rows-that-a-write-links) should not apply._
- **Unknown models on model info and workflow endpoints** ([#836](https://github.com/arrai-innovations/vueda/issues/836)):
    - A user without the required permission gets the same `403` for an unknown model as for a forbidden one. This also covers unregistered models in model info and unknown fields or filters on choices endpoints. Users with the required model permission still get `404` for missing models.
      _Handle `403` where you used `404` to detect missing models. See [Why Refused Requests Fail Differently](../../core-concepts/permission-model.md#why-refused-requests-fail-differently)._
- **OpenAPI schema access** ([#837](https://github.com/arrai-innovations/vueda/issues/837)):
    - With drf-spectacular installed, `get_defaults()` requires `auth.list_permission` for the debug schema at `vueda.info/schema/` and for a `SpectacularAPIView` that your project mounts.
      _Grant that permission to schema readers. To [serve a public schema](../../guides/serve-the-openapi-schema.md#mount-the-schema-view-yourself), set `SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"] = ["rest_framework.permissions.AllowAny"]` after applying the defaults._

#### Routing and navigation

- **Dots in detail URLs** ([#786](https://github.com/arrai-innovations/vueda/issues/786)):
    - `VuedaViewSet` and `VuedaReadOnlyViewSet` accept lookup values such as `v1.2` or an email address. A detail URL such as `/customer/4.json` now looks up `4.json`.
      _If you use `format_suffix_patterns`, select the format with the `Accept` header. On viewsets whose keys never contain dots, [set the lookup pattern](../../core-concepts/pk-and-identifier-discipline.md#lookup-field-and-lookup-value) to `lookup_value_regex = "[^/.]+"` to keep format suffixes._

#### Workflow

- **Migrations that `updatevuedamigrations` skips** ([#741](https://github.com/arrai-innovations/vueda/issues/741)):
    - The command rewrites every generated migration except those that `VUEDA_MIGRATIONS_NOT_UPDATED` names. The setting accepts app labels and `app_label.migration_name` entries.
      _Before upgrading, [exclude](../../guides/manage-workflows.md#migrations-the-command-must-not-rewrite) every workflow migration that v2 generated or that runs before `vueda_workflow.0008`, plus any other generated migrations you need to preserve._
- **Transitions cannot target a source state** ([#754](https://github.com/arrai-innovations/vueda/issues/754)):
    - The workflow editor and `makevuedamigrations` reject a transition whose target is also a source, including an ignored source.
      _[Remove the matching source or change the target](../../guides/manage-workflows.md#transition-sources-and-targets) before generating migrations._
- **Bulk transitions commit each object separately** ([#756](https://github.com/arrai-innovations/vueda/issues/756)):
    - A failed write rolls back only that object's transition. A mixed result returns `207` with the outcome for each object in `objects`. A bulk `400` means that no object moved.
      _[Check the bulk response](../../guides/transition-ux-and-redirects.md#read-a-bulk-response) for partial success. Use a custom action if all the objects must move in one transaction._

#### Setup and dependencies

- **Removal of `django-private-storage`** ([#556](https://github.com/arrai-innovations/vueda/issues/556)):
    - The server drops the dependency, the `private_storage` app and the default `PRIVATE_STORAGE_ROOT` and `PRIVATE_STORAGE_AUTH_FUNCTION` settings. The previous defaults let any signed-in user download private files and stored them under `MEDIA_ROOT`.
      _If you use `PrivateFileField`, [configure private storage](../../guides/upgrade-from-v2.md#update-settings) outside `MEDIA_ROOT`, install the package and register its app. Set an access rule or keep the library's `allow_superuser` default._

### Features

#### Forms and validation

- **Search relation options** ([#753](https://github.com/arrai-innovations/vueda/issues/753)):
    - The field choices endpoint accepts `s` and searches the field's `search_fields` or the related row's formatted name. Model info reports `searchable` for each relation field.
      _If `manage.py check` reports `vueda_info.W003`, [configure search](../../guides/choices-and-lookups.md#search-a-relation-field-s-options) or set `used_without_search=True`. Correct any field paths that `vueda_info.E021` reports._

#### Field types

- **`opens_related_row` in model info** ([#729](https://github.com/arrai-innovations/vueda/issues/729)):
    - Model info now tells clients when a writable relation field can link to a detail view. The field must hold primary keys in their original form, and the related model must have a registered viewset that supports retrieval by primary key.

#### Model metadata and data loading

- **OpenAPI examples for paginated lists** ([#413](https://github.com/arrai-innovations/vueda/issues/413)):
    - A list action that uses `VUEDAPageNumberPagination` accepts a list of items as an example's `value`, including an empty list. VUEDA supplies the pagination fields and totals for those items.

### Fixes

#### Forms and validation

- **Nested data in `many=True` writes** ([#698](https://github.com/arrai-innovations/vueda/issues/698)):
    - Each row in a list write now saves the nested relations that `nw` names. A failure in any row rolls back the entire write.
- **Optional unique fields** ([#912](https://github.com/arrai-innovations/vueda/issues/912)):
    - A create or `PUT` through `VuedaSerializer` can omit a nullable unique field without a `500`. An explicit `null` also passes when another row holds `NULL`.

#### Field types

- **Required files on full updates** ([#917](https://github.com/arrai-innovations/vueda/issues/917)):
    - A `PUT` that omits a required file or image keeps the stored file, including on nested rows that the body identifies by primary key. New rows and rows without a stored file still require one. An explicit `null` still fails.
      _You can remove `required=False` and custom create checks that worked around this problem._

#### Model metadata and data loading

- **OpenAPI request bodies and response descriptions** ([#413](https://github.com/arrai-innovations/vueda/issues/413)):
    - The schema describes the request fields for sign-in, reauthentication, two-factor authentication and the Twilio status callback. Operations that accept no body, including logout and recovery code retrieval, omit the empty JSON body. Responses retain their declared descriptions after the status phrase.
- **Choices for a `ListField` of `ChoiceField` values** ([#701](https://github.com/arrai-innovations/vueda/issues/701)):
    - Model info now lists the child's choices as `{label, value}` entries. Forms can show a multi-select `WidgetCombobox` and submit the selected values.

#### VDQ

- **Email origins with large primary keys** ([#778](https://github.com/arrai-innovations/vueda/issues/778)):
    - `add_email` accepts an `origin` with an `AutoField` or `BigAutoField` value above 32767. Migration `vueda_vdq.0008` widens `QueueItem.object_id` and the corresponding history column.
      _Allow time for PostgreSQL to rewrite both tables during the upgrade._
- **Field selection for queue items and sent items** ([#948](https://github.com/arrai-innovations/vueda/issues/948)):
    - Requests such as `f=id,anymail.subject&e=anymail` now return the selected fields without a `500`. Dotted paths in `f` limit the fields of expanded `anymail`, `sms`, `sender` and `receiver` objects. The field check also accepts plain Django models that project serializers expand.

#### Setup and dependencies

- **The `vueda` command on Windows** ([#892](https://github.com/arrai-innovations/vueda/issues/892)):
    - Both `vueda` and `python -m vueda` start on Windows. Prompts in `vueda update` read single keys from the Windows console and report an error if input comes from a pipe.

## v3.0.0b4 (2026-12-10)

### Breaking Changes

#### Forms and validation

- **`vueda.core.validators` is removed** ([#501](https://github.com/arrai-innovations/vueda/issues/501)):
    - The module's only class, `UniqueTogetherWithPkValidator`, skipped most of the checks that DRF's `UniqueTogetherValidator` makes. For example, a create request that left out one of the fields got a `500` instead of a `required` error.
      _Replace `UniqueTogetherWithPkValidator` with `rest_framework.validators.UniqueTogetherValidator`. Its error does not include the pk of the conflicting row._
- **`exclude_partial_update_fields` on `ExcludeFieldsSerializerMixin`** ([#685](https://github.com/arrai-innovations/vueda/issues/685)):
    - A `PATCH` now reads only the new `Meta.exclude_partial_update_fields` list, and `Meta.exclude_update_fields` applies only to a `PUT`. Each per-action setting now applies only to its own action, as `permit_<action>_expands` and `<action>_serializer_class` already did. The new `vueda_core.W002` system check warns about each `update` setting that has no `partial_update` setting.
      _To keep `PATCH` the same as `PUT`, add `exclude_partial_update_fields = exclude_update_fields` to each serializer `Meta` that the warning names. See [Hide Fields per Write Action](../../guides/hide-fields-per-write-action.md)._

#### Permissions

- **`UserSerializer` limits which users and groups a user may change** ([GHSA-8356-47pq-5ph8](https://github.com/arrai-innovations/vueda/security/advisories/GHSA-8356-47pq-5ph8)):
    - Only a superuser may update a superuser. Any other user may update another user only when that user holds no permission that they lack. Otherwise the update returns a `403`.
    - A user may add or remove a group only when they hold every permission that the group or its workflow state rules name. Otherwise the write returns a `400` under `groups`.
      _Give a role that manages users the permissions of the users and groups that it manages. See [Assess v2 Security Exposure](../../guides/upgrade-from-v2.md#assess-v2-security-exposure)._

### Fixes

#### Setup and dependencies

- **`vueda update` backs up the database that `DATABASE_URL` names** ([#615](https://github.com/arrai-innovations/vueda/issues/615)):
    - The `backup` step passes the host, port, user, and password from `DATABASE_URL` to `pg_dump`, so it backs up a database on another server. `pg_dump` reads the password from a temporary file that only the current user can read. The password does not appear in the printed command. A `DATABASE_URL` without a host or user still connects through the local socket as the operating system user. See [Backup Files](../../guides/update-a-deployment.md#backup-files).

## v3.0.0b3 (2026-12-09)

### Breaking Changes

#### Model metadata and data loading

- **Detail action parameters follow the viewset's lookup URL keyword** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - Each detail action in `model_actions` lists `parameters` that start with the viewset's lookup URL keyword, `lookup_url_kwarg` or `lookup_field`, followed by the arguments that an extra action's `url_path` captures. `VuedaViewSet.detail_args` and `VuedaReadOnlyViewSet.detail_args` are removed. `VuedaViewSet.history_list` and the `activate` and `deactivate` actions of `DeactivateActionViewSetMixin` take the URL keyword through `**kwargs` instead of a `pk` argument.
      _Remove any `detail_args` override, and pass the URL keyword by name when an override calls one of these methods through `super()`._
- **System checks for lookup fields, primary keys, and the `lookup` filter name** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - `vueda_info.E017` rejects a canonical viewset whose `lookup_field` is not unique, allows null or an empty string, or is missing from its serializer. It also rejects a viewset with a custom `lookup_field` whose filterset is not a `LookupInFilterSet`. `vueda_info.E019` rejects a canonical serializer that does not return the model's primary key. `vueda_info.E018` rejects a subclass of `LookupInFilterSet`, such as a `VuedaFilterSet` subclass, that declares, removes, or replaces the `lookup` filter, including through `Meta.fields` or `Meta.exclude` on a model field named `lookup`.
      _Return the primary key and any custom lookup field from each canonical serializer, and make a custom lookup field unique and non-null. Build the filterset of a viewset with a custom `lookup_field` on `VuedaFilterSet`. In every `VuedaFilterSet` subclass, rename a filter named `lookup`, and keep a model field named `lookup` out of `Meta.fields`._
- **Bulk warning and workflow transition keys for a composite primary key** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - `WarningConfirmationMixin.get_warnings` keys each bulk warning by the new `vueda.core.utils.serialized_pk`. For a composite primary key, the key is the JSON array string that a serialized row holds, such as `["1", "42"]`, so the client shows the warning beside its object. A bulk workflow transition also keys each entry of its response `objects` and its warnings by `serialized_pk`, where v3.0.0b2 used text such as `(1, 42)`.
      _For a model with a composite primary key, key the result of a `get_warnings` override by `serialized_pk(obj)` instead of `str(obj.pk)`._

#### Permissions

- **Model info access** ([#637](https://github.com/arrai-innovations/vueda/issues/637)):
    - Model info answers a signed-in user who may perform at least one action on the model, and the model list holds only those models. It needs no `contenttypes` permission and no longer runs the classes in `DEFAULT_PERMISSION_CLASSES`, including any that a project added. A user who holds only the `contenttypes` read and list permissions gets `403` and an empty list.
      _If a project relies on a default permission class, such as a tenant or IP check, to restrict model info, check its model info access before upgrading._

#### Auth and users

- **Reauthentication for `recent_auth_required`** ([#735](https://github.com/arrai-innovations/vueda/issues/735)):
    - A sign-in no longer counts as a recent reauthentication. A user who has just signed in confirms their password or second factor once before a guarded request, and `auth_pending_flow` names that flow. A user with a two-factor device can reauthenticate only with a code, so the `reauthenticate` endpoint answers `403` for that user. The server refuses every guarded request, including two-factor device setup, from a user with neither a usable password nor a device. `ACCOUNT_REAUTHENTICATION_METHODS` now defaults to `password` and `mfa`, and `vueda.core.reauthentication.RECORD_METHOD_BY_FLOW` is removed.
      _If you built your own reauthentication view, send a user with a two-factor device to the code form, as [Build a Re-Authentication View](../../guides/build-auth-views.md#build-a-re-authentication-view) describes._
- **Two-factor codes sent by email or SMS** ([#760](https://github.com/arrai-innovations/vueda/issues/760)):
    - `totp_code/` and `totpdevice/setup/` send a random code that works once, for `VUEDA_MFA_SENT_CODE_TIMEOUT` seconds (300 by default), and only in the session that asked for it. `MFA_TOTP_TOLERANCE` now defaults to 1, so the server accepts an authenticator app code only from the current 30-second step or one step on either side. `vueda.user.utils.get_current_totp_code` is removed.
      _If your settings raise `MFA_TOTP_TOLERANCE` to keep emailed codes valid, remove that override and set `VUEDA_MFA_SENT_CODE_TIMEOUT` instead, as [Two-Factor Code Lifetimes](../../guides/configure-cache-and-sessions.md#two-factor-code-lifetimes) describes._

#### Workflow

- **Bulk execute-transition responses hold each object under `objects`** ([#201](https://github.com/arrai-innovations/vueda/issues/201)):
    - The `200`, the `409`, and the `400` for a refused object now hold `target_state` and `objects`. `objects` holds each object's `state` before the run, keyed by object id, with the result in a `200` and `errors` in a `400`. An unknown `transition_code` now returns `400` with a `transition_code` error instead of an error for each object.
      _Code that reads a bulk response or a bulk `400` by object id at the top level must read `objects` instead. See [Read a Bulk Response](../../guides/transition-ux-and-redirects.md#read-a-bulk-response)._
- **Workflow models no longer show an empty "Valid Transitions" row** ([#552](https://github.com/arrai-innovations/vueda/issues/552)):
    - `valid_transitions` now sets `style={"hidden": True}`, so model info reports it as `hidden` and the client's default read and update views leave it out. The detail views still request it for their transition buttons. Default list requests no longer fetch it either.
      _Custom list code that reads `valid_transitions` from list rows must name the field in that view's `fetchFields`._
- **`makevuedamigrations` replaces `makegroupmigrations` and `makeworkflowmigrations`** ([#727](https://github.com/arrai-innovations/vueda/issues/727)):
    - One command writes group and workflow migrations in the order of your changes, and each migration depends on the ones before it. It checks every app, so it takes no app labels, and `--debug` is now `--workflow-debug`. A new migration's name ends in 8 random hex characters instead of a date, such as `0005_workflow_migrations_3f9a2c71`.
      _Replace both commands with `makevuedamigrations` in your scripts and docs. See [Generating Workflow Migrations](../../guides/manage-workflows.md#generating-workflow-migrations)._
- **The `--import-instead` option is removed** ([#727](https://github.com/arrai-innovations/vueda/issues/727)):
    - A migration made with `--import-instead` imports its functions from the removed `makegroupmigrations` and `makeworkflowmigrations` command modules, so `migrate` and `makemigrations` fail with `ModuleNotFoundError`. The option was meant for VUEDA's own tests, not for project migrations.
      _Run `updatevuedamigrations`, which replaces those imports with copies of the functions. For a workflow migration that runs before `vueda_workflow` `0008`, the command names the file instead: replace each import with a copy of the function as it was when the migration was made._
- **Workflow migrations that run before `vueda_workflow` `0008` are skipped** ([#736](https://github.com/arrai-innovations/vueda/issues/736)):
    - `updatevuedamigrations` reports such a migration as skipped and leaves it unchanged, because it has to keep the functions that it was written with. A skipped migration does not change the exit status, where `updateworkflowmigrations` counted it as a failure.
      _If a script relied on that failure, check the command's `Skipping:` lines instead._
- **`updatevuedamigrations` replaces `updategroupmigrations` and `updateworkflowmigrations`** ([#736](https://github.com/arrai-innovations/vueda/issues/736)):
    - One command refreshes every generated group and workflow migration with the functions and imports that `makevuedamigrations` writes now. It takes no app labels, and it never rewrites an app installed as a package. It replaces each import of a function that it copies, such as `create_group_change`, with the copy, and removes unused imports of VUEDA names that no longer exist. It reports a migration that still uses such a name and leaves it unchanged.
      _Replace both commands with `updatevuedamigrations` in your scripts and docs. See [Updating Existing Workflow Migrations](../../guides/manage-workflows.md#updating-existing-workflow-migrations)._

#### Setup and dependencies

- **`vueda update` installs packages before it imports settings, and `--dev` chooses development packages** ([#733](https://github.com/arrai-innovations/vueda/issues/733)):
    - The steps now run `pull`, `install`, `backup`, `static`, `migrate`, `post`, and the steps after `install` run in a new process with the installed packages. New settings that need the VUEDA release in your lock file therefore import after that release installs. `install` installs production packages unless you pass `--dev`, and no longer reads `DEBUG`.
      _Add `--dev` where you run `vueda update` on a development checkout, and check scripts that pass a first step or `--only`. When the deployment has server 3.0.0b2 or earlier installed, install the locked packages before you run `vueda update`. See [Upgrade From VUEDA 3.0.0b2 or Earlier](../../guides/update-a-deployment.md#upgrade-from-vueda-3-0-0b2-or-earlier), and [Update a Deployment](../../guides/update-a-deployment.md) for the other changes._
- **`django-allauth` version** ([#735](https://github.com/arrai-innovations/vueda/issues/735)):
    - The server package now requires `django-allauth[mfa]==65.23.0` instead of any release from 65.14.1. This release includes allauth's security fixes up to 65.23.0, including the fix that stops a TOTP code from being reused within the tolerance window.
      _Remove other `django-allauth` version constraints from your project, or set them to 65.23.0._

### Features

#### Model metadata and data loading

- **Model info reports per-action write locks** ([#638](https://github.com/arrai-innovations/vueda/issues/638)):
    - A `model_fields` or `model_expands` entry carries `read_only_actions` when `exclude_create_fields` or `exclude_update_fields` locks it for some write actions. The key lists those actions, such as `["update", "partial_update"]`. A serializer registered with `register_serializer` reports no locks, because it has no ViewSet to receive a write.
- **Viewsets with a custom `lookup_field`** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - Model info reports the `lookup_field` of a viewset that addresses objects by a field other than the primary key. The detail routes, including `history-list`, `activate`, `deactivate`, and single-object delete, accept the viewset's own URL keyword. `VuedaFilterSet` and `VuedaCompositePrimaryKeyFilterSet` add a hidden `lookup` filter that matches the lookup values that a request repeats, as in `?lookup=A&lookup=B`. Bulk `pks` bodies, bulk errors and warnings, single-object `activate` and `deactivate` errors, and the workflow endpoints identify objects by primary key. [Primary Key and Identifier Discipline](../../core-concepts/pk-and-identifier-discipline.md#lookup-field-and-lookup-value) describes the contract.

#### Workflow

- **Bulk transition refusals say which objects need no change or can retry** ([#201](https://github.com/arrai-innovations/vueda/issues/201)):
    - `check_transition` raises `AlreadyInTargetStateError`, a subclass of `InvalidTransitionError`, when it refuses an object that is already in the transition's target state for no other reason. A bulk execute-transition `400` adds `already_in_target_state: true` to that object's entry, and `locked: true` to the entry of an object whose row lock another request held. The default refusal messages now name the transition and states, such as "Pack Order is not available from the Shipped state."

### Fixes

#### Forms and validation

- **`null` for an expanded single-object relation** ([#633](https://github.com/arrai-innovations/vueda/issues/633)):
    - A write that names a reverse one-to-one relation in `e` now accepts `null` and removes the saved child, by the same `on_delete` rules as a row left out of a list. A forward foreign key or one-to-one field with `null=True` accepts `null` through its expand as well, and clears the link. Before, the nested serializer rejected `null` with "This field may not be null.".

#### Model metadata and data loading

- **Multi-table inheritance models in model info** ([#728](https://github.com/arrai-innovations/vueda/issues/728)):
    - Model info marks the serializer field that returns a multi-table inheritance child's primary key, such as `id`, as the child's primary key. The client then loads the child model instead of failing with `no pk field found`.

#### Permissions

- **Group migrations replay after you delete a model** ([#524](https://github.com/arrai-innovations/vueda/issues/524)):
    - A group migration that grants a permission on a model that the project has since deleted now skips that grant. It no longer stops with `ContentType.DoesNotExist` when it runs on an empty database. It still creates or renames the group.
      _Existing group migrations carry their own copy of the old code. Run `python manage.py updatevuedamigrations` to replace it, then review and commit the rewritten migrations. See [Updating Existing Group Migrations](../../guides/manage-groups.md#updating-existing-group-migrations)._

#### Workflow

- **Generated workflow migrations name a state permission's group as the write recorded it** ([#388](https://github.com/arrai-innovations/vueda/issues/388)):
    - A generated workflow migration now names each state permission's group by the name that the group had at that write. Before, a migration generated after a group rename put the group's new name in `group_id`, even for writes made under the old name. Applying such a migration can fail to find the group, or can match a different group that holds that name.
      _If you renamed a group after writing state permissions for it, check the workflow migrations that you generated since then. Each `group_id` name should match the `historical_group_name` beside it._
- **Object states follow every change to a workflow's initial state** ([#727](https://github.com/arrai-innovations/vueda/issues/727)):
    - Generated workflow migrations and `backfillworkflowstates` read objects through the model's base manager, so a default manager that hides rows no longer leaves objects without a state. An object state that was created in the initial state of that moment, and that nobody has moved since, now follows every change to the initial state, and `backfillworkflowstates` moves it too. An object state created in another state, such as by an import, stays there.
- **Workflow migrations replay rows moved to another state or transition** ([#727](https://github.com/arrai-innovations/vueda/issues/727)):
    - A generated workflow migration failed with `TypeError` when it held a state permission moved to another state, or a transition permission or transition source moved to another transition. It now finds each moved row by the state or transition that it has at that moment, in both directions.
      _Migrations generated before this release copy the old functions. Refresh them with `updatevuedamigrations` to get the fix._

## v3.0.0b2 (2026-11-12)

### Breaking Changes

#### Forms and validation

- **`e` on writes that send nested objects** ([#682](https://github.com/arrai-innovations/vueda/issues/682)):
    - With a permit list, `e=*` on a `POST`, `PUT`, or `PATCH` now reads each permitted relation in the body as a primary key instead of a nested object, because only the first level of a name that `e` lists makes the body read that relation as a nested object. An expand-only name in the body, such as an alias with its own `source`, answers `400` instead of becoming a field of the body. A custom action that calls `is_valid()` answers `400` for an `e` name that its permit list leaves out, instead of dropping the name.
      _Name each relation that the body sends as a nested object in `e`, as in `e=customer,*`, and send a custom action only the names that its permit list holds._

#### Permissions

- **Expands of `editable=False` fields** ([#678](https://github.com/arrai-innovations/vueda/issues/678)):
    - A write that named an `editable=False` model field, or the reverse relation of one, in `e` could set the field through its expand. The expand now ignores that field's data, as the plain field already does. A create that filled a not-null `editable=False` foreign key this way now fails on insert.
      _If a form sets an `editable=False` field through its expand, set `read_only: False` in the expand's options, or set the field in server code. If inline children stop saving, check whether their foreign key to the parent has `editable=False`, and set `read_only: False` on the parent's expand of them._

#### Workflow

- **`update_object_state` takes only the state** ([#527](https://github.com/arrai-innovations/vueda/issues/527)):
    - `update_object_state(state)` no longer accepts `user` or `change_reason`. The write joins the open action, which records the acting user.
      _Remove the `user` and `change_reason` arguments from calls to `update_object_state`._
- **`workflow_state_filter` takes the model** ([#624](https://github.com/arrai-innovations/vueda/issues/624)):
    - `vueda.workflow.filtersets.workflow_state_filter(model)` now requires the model that the filterset lists, and its filter accepts only that model's workflow states. `narrow_workflow_state_filter` is removed.
      _Pass the filterset's model to `workflow_state_filter`. Remove calls to `narrow_workflow_state_filter`._

#### Models

- **`vueda_info.E016` requires `formatted_name` to come from a `CharField`** ([#538](https://github.com/arrai-innovations/vueda/issues/538)):
    - The check reports a `formatted_name` column, a `formatted_name_lookup_expression`, or the `source` of a serializer's own `formatted_name` field when it ends at a field other than a `CharField`, a `TextField` included. A generated column is judged by its `output_field`.
      _If `manage.py check` reports `vueda_info.E016`, point the lookup expression or the field's `source` at a `CharField`, give the generated column `output_field=CharField()`, or compute the name in `get_formatted_name()`._

#### VDQ

- **VDQ queue item and sent item `formatted_name` is hidden** ([#538](https://github.com/arrai-innovations/vueda/issues/538)):
    - `DefaultQueueItemSerializer` and `DefaultSentItemSerializer` now serve `formatted_name` as a hidden field, as the field that `VuedaSerializer` builds is, so the client's default lists no longer show it as a column.
      _To show it again, point `QUEUE_ITEM_SERIALIZER` or `SENT_ITEM_SERIALIZER` at a serializer that declares `formatted_name = FormattedNameField(style={"hidden": False})`._

### Features

#### Field types

- **Value filter on the field choices endpoint** ([#585](https://github.com/arrai-innovations/vueda/issues/585)):
    - `model_info_choices/<app_label>/<model>/<field>/` accepts a repeatable `value` parameter that returns only the matching options, and a related field applies it before reading any rows. A many-related `SlugRelatedField` now keys its options by the slug, as its single-valued form does, instead of by the primary key.

#### Model metadata and data loading

- **`url_path` in `model_actions`** ([#635](https://github.com/arrai-innovations/vueda/issues/635)):
    - Each extra action's entry in `model_actions` now reports `url_path`, the URL segment that the router serves the action at. The value is the `url_path` argument of `@action`, or the method name when the action sets none. [Metadata Sections](../../core-concepts/server-client-metadata-contract.md#metadata-sections) lists every key of an entry.
- **Serializer class ancestry in model info** ([#650](https://github.com/arrai-innovations/vueda/issues/650)):
    - Each `model_fields` entry, and each field entry under an expand, now has `type_serializer_ancestors`: the serializer field classes that the `type_serializer` class inherits from, nearest first. The client uses it to give a project's subclass of a stock serializer field the stock field's widget, column, and initial value. See [Customize Model Info Metadata](../../guides/customize-model-info-metadata.md).
      _A `get_field_model_info` override that changes `type_serializer` to a different class should also set `type_serializer_ancestors`, usually to an empty list._

#### History

- **`history-list` includes workflow state changes** ([#527](https://github.com/arrai-innovations/vueda/issues/527)):
    - On a workflow-enabled model, an object's history includes its workflow state changes as events with `relation: "state"`. A transition's state change and the writes of its `on_transition` hook appear as one action, labelled with the transition code, such as `approve`. A custom history view can label these events by checking for `relation: "state"`.
    - [Model History Response](../../core-concepts/model-history-response.md) describes which events the response includes and how they group.

#### Live updates

- **Websocket subscriptions (`vueda.streams`)** ([#672](https://github.com/arrai-innovations/vueda/issues/672)):
    - The `streams` extra and `get_defaults(env, use_streams=True)` add an optional websocket at `/ws/streams/` that signs in with the session cookie and tells a client when a record that it can read changes. A model opts in to change capture with `class Vueda: class Streams: enabled = True`, and `register_viewset()` lets clients subscribe to it.
    - [Set Up Websocket Subscriptions](../../guides/set-up-websocket-subscriptions.md) covers the channel layer, ASGI routing, the `object_streams_listen` process, outbox pruning, and the proxy.

### Fixes

#### Forms and validation

- **`many=True` writes through a `VuedaSerializer`** ([#682](https://github.com/arrai-innovations/vueda/issues/682)):
    - A write that validated a list of rows with `many=True`, such as one in a custom action, answered `500` once the rows' fields validated, because the extra-field check read the whole list as each row's body. Each row's check now reads that row, and a row with an unknown key answers `400` with `Invalid field.`. A row that sends a nested object still cannot be saved.
- **Wildcards and dotted names in `e` on writes** ([#682](https://github.com/arrai-innovations/vueda/issues/682)):
    - A `POST`, `PUT`, or `PATCH` checks `e` with the rules and messages of a read, and its response expands each name as a read does. Before, a write answered `400` with `Invalid expands.` for a dotted name such as `e=customer.user`, and for `e=*` or `e=~all` when the write action had no permit list.

#### Model metadata and data loading

- **`vueda_info.E014` with `register_serializer`** ([#586](https://github.com/arrai-innovations/vueda/issues/586)):
    - `manage.py check` no longer crashes with `AttributeError` when a model is registered with `register_serializer` and has no viewset. The crash also stopped `migrate` and every other command that runs the system checks. E014 now skips a registration without a viewset, because that model has no search endpoint to check.
      _If you registered a viewset that you did not need, or ran commands with `--skip-checks`, to avoid this crash, remove that workaround._
- **`model_fields` for read-only reverse relations** ([#607](https://github.com/arrai-innovations/vueda/issues/607)):
    - A read-only serializer field backed by a reverse relation now reports the related model's `app_label` and `model` in model info. It previously reported the serializer's own model. [Metadata Sections](../../core-concepts/server-client-metadata-contract.md#metadata-sections) describes these keys.
      _If your client overrides these keys or builds its own link for such a field to reach the right model, remove that workaround._
- **`model_fields` for relations that override `get_queryset()`** ([#621](https://github.com/arrai-innovations/vueda/issues/621)):
    - Model info now describes a writable relation field that overrides `get_queryset()` instead of passing `queryset`, in `model_fields` and in the fields of each `model_expands` entry. It reports `choices: true` and the related model's `app_label` and `model`, the same as a relation that passes `queryset`. Building model info for such a field previously raised an exception, so the info request failed.
      _If you passed a `queryset` to such a field or made it read-only only to keep model info working, you can remove that workaround._
- **`model_fields` for read-only choice fields** ([#636](https://github.com/arrai-innovations/vueda/issues/636)):
    - A read-only serializer field with static choices now reports its `{label, value}` list in `choices`, the same as a writable field. It previously reported `choices: false`, so read-only views showed the stored value instead of its label. [Metadata Sections](../../core-concepts/server-client-metadata-contract.md#metadata-sections) describes these keys.
      _If you set `field_display_choices` only to repeat a field's declared choices, remove that entry._
- **Model info reports a `MultipleChoiceField` as `many`** ([#650](https://github.com/arrai-innovations/vueda/issues/650)):
    - A `model_fields` entry for a `MultipleChoiceField` now has `many: true`, because the field's value is a list of choices. Over a model `ArrayField`, its `type_model` and `type_db` now name the array's base field, as they do for a `ListField`.
- **`read_only` on the expand of an `editable=False` field** ([#678](https://github.com/arrai-innovations/vueda/issues/678)):
    - A `model_expands` descriptor reports `read_only: true` when the model field that the expand writes has `editable=False`, and the expand's options set no `read_only`. An expand of a reverse relation reports it when the forward field that declares the relation has `editable=False`. A write ignores that expand's data, so the client renders its inline fieldset read-only.

#### Permissions

- **`get_allowed_extra_actions` during creates and updates** ([#634](https://github.com/arrai-innovations/vueda/issues/634)):
    - Validating a `POST`, `PUT`, or `PATCH` no longer passes the request body `dict` to `get_allowed_extra_actions` as `instance`. Before, an override that read an attribute of `instance`, as the example in [Offer Extra Actions per User or Object](../../guides/control-action-availability.md#offer-extra-actions-per-user-or-object) does, turned every create and update for the model into a `500`. A serializer that renders its `validated_data` instead of a saved object now leaves `available_actions` out of the response.
      _If you guarded `get_allowed_extra_actions` against a `dict` `instance`, remove the guard._
- **Extra actions in `model_actions` and `available_actions`** ([#673](https://github.com/arrai-innovations/vueda/issues/673)):
    - The default `get_allowed_extra_actions` on `VuedaViewSet` and `VuedaReadOnlyViewSet` now offers an extra action only when the user passes the permission classes that the action's endpoint uses. An extra action's `method_names` in `model_actions` lists only the HTTP methods that the user passes. Built-in actions in both lists are now checked against the classes that a `get_permissions` override returns for that action, as [Action Contract and Availability](../../core-concepts/action-contract-and-availability.md#model-scope-action-metadata) describes.
      _An extra action's own `permission_classes` now also run while the server builds model info and `available_actions`. Model info carries no URL kwargs, and a list response carries no `pk`, so read URL kwargs in those classes with `view.kwargs.get()`._
- **Expands of fields that a write excludes** ([#678](https://github.com/arrai-innovations/vueda/issues/678)):
    - A write that named a field in `e` could set it, even when `exclude_create_fields` or `exclude_update_fields` locked the field for that write. The expand now ignores the field's data on that write. `Meta.read_only_fields` still locks only the plain field, so a relation's rows can still be written through its expand.
      _If a form sets an excluded field through its expand, remove the field from the exclusion list._

#### Workflow

- **Transitions on models whose formatted name crosses a nullable relation** ([#603](https://github.com/arrai-innovations/vueda/issues/603)):
    - A transition now succeeds on a workflow-enabled model whose `formatted_name_lookup_expression` or `formatted_name_select_related` goes through a nullable `ForeignKey` or a reverse `OneToOneField`. Before, every transition that wasn't a dry run failed with a 500 on these models, because the row lock also tried to lock the joined related table.
- **`workflow_state` filter accepts states that no listed row is in** ([#624](https://github.com/arrai-innovations/vueda/issues/624)):
    - A list request whose `workflow_state` names a state in the model's workflow now returns 200 with the matching rows. Before, it returned 400 when none of the rows being filtered were in that state, including rows that a search had already left out. A saved list URL that names a state now keeps working after the last row leaves that state.
    - The filter now rejects a state from another model's workflow with 400. Before, it accepted one when the list had no rows.

#### Models

- **`vueda_info.W001` checks a serializer field's own `source`** ([#538](https://github.com/arrai-innovations/vueda/issues/538)):
    - The check now walks any serializer field's own `source`, even when the model has a `<field>_lookup_expression` or a `get_<field>()` method, because the field reads its `source` and not those. A serializer that passed before may now get this warning.
      _If `manage.py check` reports `vueda_info.W001`, fix the field's `source` so that it names a model field. A field that is not backed by a model field can override `get_field_model_info` instead._
- **`formatted_name_select_related` joins only for `get_formatted_name()`** ([#538](https://github.com/arrai-innovations/vueda/issues/538)):
    - Querysets and to-one expands now skip the declared joins on a model with no `get_formatted_name()` method, or one with a lookup expression. Nothing read the joined rows there, so the joins only slowed the query down.
      _A project that declared `formatted_name_select_related` to join a relation for some other purpose must call `select_related()` on its own querysets instead._
- **`VuedaSerializer` builds `formatted_name` for every model** ([#538](https://github.com/arrai-innovations/vueda/issues/538)):
    - Serializers of `get_formatted_name()` models no longer need a `formatted_name = serializers.SerializerMethodField()` declaration, and no longer return `null` without one. An instance loaded without the lookup-expression annotation, such as one returned from a create, now gets its label too. After an update, the label follows the lookup expression on the updated row instead of the annotation that was read before the write.
- **Nested expands under a viewset's own `Prefetch`** ([#546](https://github.com/arrai-innovations/vueda/issues/546)):
    - A nested expand now keeps its query plan when the viewset prefetches the relation with a `Prefetch` queryset of its own, so the nested relation loads in one query instead of one query per row. A nested model with a `formatted_name_lookup_expression` returns its name instead of `null`, and the viewset's `Prefetch` no longer needs `_base_manager` to avoid that `null`. [Query Cost of List and Retrieve Expansion](../../core-concepts/field-and-expand-semantics.md#query-cost-of-list-and-retrieve-expansion) describes which viewset prefetches this covers.

#### Setup and dependencies

- **psycopg dependency and install command** ([#560](https://github.com/arrai-innovations/vueda/issues/560)):
    - `vueda` now declares psycopg 3 as a dependency, because VUEDA imports it when Django loads its settings. Without a driver, a project failed at startup with `No module named 'psycopg2'`. The install command now selects the prerelease with a version range, so no other package resolves to a prerelease.
      _Add VUEDA with `uv add "vueda>=3.0.0b2,<4" "psycopg[binary]"`, or use `psycopg[c]` for a build compiled against the system client library._
- **Sentry reporting from `debug_stack_exception_handler`** ([#613](https://github.com/arrai-innovations/vueda/issues/613), [#623](https://github.com/arrai-innovations/vueda/issues/623)):
    - `debug_stack_exception_handler` now sends Sentry one event for each exception that it answers with a 5xx status, such as a `RuntimeError`, an `ImproperlyConfigured`, or a bare `APIException`, and Sentry marks the event as unhandled, as it marks a 500 from a plain Django view. Before, Sentry received no event for these errors. The handler sends no event for a 4xx response, such as a validation, permission, or confirmation error, where it sent validation errors before.
      _Expect new Sentry issues for API errors that went unreported before, and review alert rules that count unhandled errors. Move alerts that rely on Sentry events for validation errors to another signal._

## v3.0.0b1 (2026-10-21)

This is the first public beta of the VUEDA v3 server. It adds REST endpoints, permissions, metadata, history, and workflow to a Django project, and the VUEDA client builds its screens from that metadata. A project on server v2.3.3 upgrades with [Upgrade from VUEDA v2](../../guides/upgrade-from-v2.md), which also covers the matching client upgrade. That guide lists v2 security defects that may need a review of existing data.

### Installation and Requirements

Install the beta from the public PyPI index. Prereleases need an explicit opt-in:

```bash
uv add --prerelease allow vueda
```

The server requires:

- Python 3.12 to 3.14.
- Django 6.1 and Django REST framework 3.18 or later.
- PostgreSQL. History uses database triggers.
- A cache that every worker process shares, named by `CACHE_URL`. Install the `redis` extra for a Redis cache. [Configure the Cache and Sessions](../../guides/configure-cache-and-sessions.md) describes the choices.

`get_defaults()` builds the Django settings from your environment. [Configuration Reference](../configuration.md) lists every key that it reads.

### Capabilities

- **History.** Every VUEDA model records its changes through database triggers unless it opts out. History responses group events by the user action that caused them, and `audited_action` groups writes outside a request. [History and Workflow](../../core-concepts/model-feature-policy.md#history-and-workflow) describes the policy, and [Purge Model History Rows](../../guides/purge-model-history.md) covers retention.
- **Workflow.** A model opts into workflow with `class Vueda.Workflow`. State permissions layer over model permissions, and transitions can ask the user to confirm warnings. [Workflow Permission Overlay](../../core-concepts/workflow-permission-overlay.md) describes the rules, and [Manage Workflows and Generate Workflow Migrations](../../guides/manage-workflows.md) covers the tooling.
- **Write confirmation.** Serializers, viewsets, and custom actions return warnings that the client confirms before the write. [Require Confirmation Before a Write](../../guides/require-write-confirmation.md) covers each hook.
- **Ordering and filtering.** Ordering and filter names cross relations with dots. A model can place nulls in requested sorts, order by a database function by default, and order or filter by a related `formatted_name`. Ordering, filter, and column total paths may end in a transform, such as `created__year`. Model info reports the default ordering. [Declare List Ordering](../../guides/declare-list-ordering.md) shows each option.
- **Column totals.** A list response sums the columns that the request asks for. [Expose Aggregates in `list` Responses](../../guides/list-column-totals.md) describes the contract.
- **Composite primary keys.** Models with a composite primary key get list, detail, and write endpoints. [Set Up CRUD for a Composite Primary Key Model](../../guides/composite-primary-keys.md) shows the setup.
- **File fields.** File and image columns serialize as `{name, url}`. A `blank=True` column accepts `null`, which saves no file or clears the stored one. Saves that carry files go as multipart with a manifest.
- **Nested writes.** Nested writes check the related model's permissions, keep child rows under their own parent, and accept files at any depth. [Nested Write Compatibility](../../core-concepts/nested-write-compatibility.md) describes the contract.
- **Auth endpoints.** VUEDA routes forgot-password, reset-password, and two-factor reauthentication, and rate-limits code sends and password attempts. [Rate-Limited Auth Endpoints](../../guides/configure-cache-and-sessions.md#rate-limited-auth-endpoints) lists the limits.
- **Optional apps.** A project can leave out `vueda.workflow` and `vueda.vdq`. [Django App Boundaries](../../core-concepts/architecture-overview.md#django-app-boundaries) describes what each app adds.
- **VDQ tracking.** The VDQ queue matches provider status updates to queue items that have no stored provider ID. [VDQ and Background Work Model](../../core-concepts/vdq-and-background-work.md) describes the matching.
- **System checks.** `manage.py check` reports configuration that would fail at request time, such as orderings that name no field and column totals that cannot be summed.

### Known Limitations

- An upgrade from v2 does not convert django-simple-history records into v3 history ([#511](https://github.com/arrai-innovations/vueda/issues/511)). Archive the `Historical*` tables before you migrate.
- `updateworkflowmigrations` cannot rewrite workflow migrations that v2 generated. The reverse code of those migrations deletes the object states of every workflow ([#510](https://github.com/arrai-innovations/vueda/issues/510)).
- A write can link any related row whose primary key the user knows. The link ignores row-level rules on the related model ([#466](https://github.com/arrai-innovations/vueda/issues/466)).
- A nested row drops an unknown key without an error ([#424](https://github.com/arrai-innovations/vueda/issues/424)).
- Choice endpoints return the first 200 rows and have no search ([#381](https://github.com/arrai-innovations/vueda/issues/381)).
- The permissions overview cannot delete a group ([#423](https://github.com/arrai-innovations/vueda/issues/423)).
- A workflow cannot be retired from a model that has objects ([#431](https://github.com/arrai-innovations/vueda/issues/431)).
- Object transition lists ignore `allow_transition` overrides, so the client can offer a transition that fails ([#430](https://github.com/arrai-innovations/vueda/issues/430)).
- A VDQ queue item stays in `queued` or `sending` when its worker stops mid-task ([#436](https://github.com/arrai-innovations/vueda/issues/436)).
- Any signed-in user can download any VDQ email attachment by its ID. [Known Limitations](../../guides/vdq-email-anymail.md#known-limitations) describes the boundary.

## Public Baseline

VUEDA server versions before v3.0.0b1 were private releases or prereleases. This page starts the public history at v3.0.0b1.
