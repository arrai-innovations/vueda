---
title: Manage Workflows and Generate Workflow Migrations
type: how-to
audience: integrator
status: draft
---

# Manage Workflows and Generate Workflow Migrations

Build a {@term Workflow} in the workflow management pages, then run [`makevuedamigrations`]{@api py:class:vueda.user.management.commands.makevuedamigrations.Command} to write a {@term Workflow Migration}. The migration applies the same changes in your other environments, so you do not repeat the steps there.

[Add Workflow State and Transition Permissions](workflow-state-permissions.md) describes which permission rows to create. [Workflow as a Permission Overlay](../core-concepts/workflow-permission-overlay.md) describes how VUEDA evaluates them. To audit who holds each workflow permission without editing anything, use the {@term Permissions and Workflow Overview}, described in [Use the Permissions and Workflow Overview](permissions-workflow-overview.md#read-workflow-access).

## Before You Begin

- The server runs with {@api ext:django:setting:DEBUG} on. The workflow management URLs exist only in debug mode.
- `vueda.workflow` is in {@api ext:django:setting:INSTALLED_APPS}.
- The project includes the [`vueda.workflow` URLs]{@api py:module:vueda.workflow.urls} under `routes/`. The template app does not include them; [Wire Up Workflow URLs](../tutorials/add-workflow.md#wire-up-workflow-urls) adds them.
- Your account holds the permissions in the table below through its groups. Add groups to these permissions on the {@term Group Management Page}, described in [Manage Groups and Generate Group Migrations](manage-groups.md).

Each page requires one permission. The `<pk>` in a URL is the primary key of the workflow, state, or transition.

| Page                                                                                  | URL                                            | Permission                         |
| ------------------------------------------------------------------------------------- | ---------------------------------------------- | ---------------------------------- |
| [Workflow overview]{@api py:class:vueda.workflow.views.WorkflowOverviewView}          | `/routes/vueda.workflow/overview/`             | `vueda_workflow.read_workflow`     |
| [Add workflow form]{@api py:class:vueda.workflow.views.WorkflowAddView}               | `/routes/vueda.workflow/add/`                  | `vueda_workflow.create_workflow`   |
| [Workflow edit form]{@api py:class:vueda.workflow.views.WorkflowEditView}             | `/routes/vueda.workflow/edit/<pk>/`            | `vueda_workflow.update_workflow`   |
| [State edit form]{@api py:class:vueda.workflow.views.WorkflowStateEditView}           | `/routes/vueda.workflow/edit/state/<pk>/`      | `vueda_workflow.update_state`      |
| [Transition edit form]{@api py:class:vueda.workflow.views.WorkflowTransitionEditView} | `/routes/vueda.workflow/edit/transition/<pk>/` | `vueda_workflow.update_transition` |
| [Workflow delete]{@api py:class:vueda.workflow.views.WorkflowDeleteView}              | `/routes/vueda.workflow/delete/<pk>/` (POST)   | `vueda_workflow.delete_workflow`   |

An anonymous request redirects to the {@api ext:django:setting:LOGIN_URL} setting. A signed-in user without the page's permission gets `403`.

## Workflow Management UI

### Open the Workflow Overview

1. Sign in to the server. In debug mode, `/routes/vueda.user/dev-login/` serves a Django login form. Add `?next=/routes/vueda.workflow/overview/` to that URL to land on the overview after you sign in.
2. Open `/routes/vueda.workflow/overview/`. On a local template app this is `http://localhost:8000/routes/vueda.workflow/overview/`.

The overview lists every workflow by app. Each workflow shows its workflow permissions, its states with their state permissions, and its transitions with their sources, target, and transition permissions. Each state has an **Edit State** button, and each transition has an **Edit Transition** button.

The overview also warns about two mismatches: a model that enables workflow but has no workflow, and a workflow whose model does not enable workflow.

### Add a Workflow

1. On the overview, select **Add Workflow**, or open `/routes/vueda.workflow/add/`.
2. Fill in the workflow details and select **Save**. The page redirects to the workflow edit form at `/routes/vueda.workflow/edit/<pk>/`.
3. Under **States**, add each state and select **Save**. The form saves valid states even when another section has errors, so the new states appear in the initial state and transition target lists.
4. Under **Initial States**, choose the initial state. Under **Transitions**, add each transition with its target state. Under **Workflow Permissions**, add the permissions that gate the workflow. Select **Save**.
5. Return to the overview. For each state that needs {@term State Permission} rows, select **Edit State**, add the rows under **State Permissions**, and save.
6. For each transition, select **Edit Transition**. Add its source states under **Transition Sources** and its {@term Transition Permission} rows under **Transition Permissions**, then save.

To edit an existing workflow, select **Edit Workflow** on the overview. Each row under a section heading on the edit forms has a **Delete** checkbox. Check it and save to remove the row.

### Transition Sources and Targets

A transition's sources are the states that it can leave from. Its target state cannot be one of its sources, because applying that transition would leave the object in the state that it started in. To run a state's work again, move the object through another state. For example, VDQ's `retry` transition moves an item from `errored` to `queued`, and the next send attempt starts from `queued`.

The rule also covers a source marked **Ignored**. An ignored source is for a transition that can arrive after a different transition has already moved the object on. A fast transition from an ignored source keeps the current state and calls `on_transition_ignored`. Without the ignored source, the fast transition raises an error. For example, VDQ ignores `succeed` from `cancelled`, so a delivery report that arrives after an operator cancels the item leaves the item cancelled. [Ignored Transitions and Late Events](../core-concepts/vdq-and-background-work.md#ignored-transitions-and-late-events) describes how VDQ uses them.

The edit pages enforce the rule. A transition's target list leaves out its sources, and its **Transition Sources** list leaves out its target. The page refuses a save that would make the target one of the sources. That includes a save that changes the target and adds the same state as a source. `makevuedamigrations` also refuses to run while a transition lists its target as a source, as [Generating Workflow Migrations](#generating-workflow-migrations) describes.

### Delete a Workflow

The overview shows **Delete Workflow** only when the workflow has no states, transitions, initial state, workflow permissions, or {@term Object State} rows. A state that any object is in cannot be deleted, so these steps apply to a workflow whose model has no object states.

1. In the model's `class Vueda.Workflow`, set `enabled = False`. While the model enables workflow, saving an object and every workflow request raise [`WorkflowNotConfiguredError`]{@api py:class:vueda.workflow.exceptions.WorkflowNotConfiguredError} once the workflow is gone.
2. For each state with state permissions, select **Edit State**, check **Delete** on every state permission row, and save.
3. For each transition with transition permissions or transition sources, select **Edit Transition**, check **Delete** on each of those rows, and save.
4. Select **Edit Workflow**. Check **Delete** on the workflow permissions, the transitions, and every state except the initial state. Save.
5. Check **Delete** on the initial state row and on the remaining state. Save.
6. Return to the overview and select **Delete Workflow**.

::: warning
Django `Permission` rows have no change history. `Group` rows have history only for changes made on the {@term Group Management Page}. Rolling back a workflow migration cannot restore a permission or group deleted outside that page. Keep the permissions and groups that a workflow uses until every environment has removed the workflow.
:::

## Generating Workflow Migrations

After you change workflows locally, run `makevuedamigrations`. It writes the workflow changes that no workflow migration records yet into the app of each workflow model. A new migration starts each time your changes switch to another app or to group changes, so one app can get several. It always checks every app. It leaves out an app installed as a package, such as VUEDA's own `vueda_vdq`, and names it in a warning, because a project cannot commit a migration into a package.

```console
python manage.py makevuedamigrations
```

The command refuses to run while any transition lists its own target state as a source. It names the workflow, transition, and state of each one and writes no migration. It checks the workflow rows as they are when it runs, so a source that you added and then removed does not stop it.

The same command writes {@term Group Permission Migration}s for the changes made on the {@term Group Management Page}. It writes group and workflow changes in the order that you made them, as [Group Changes and Workflow Migrations](#group-changes-and-workflow-migrations) describes.

### What the Migration Records

The command reads the history that VUEDA records for the workflow models. It skips writes that a workflow migration made. It also skips edits that match a change in an existing workflow migration. The rest go into the new migration in the order they happened, each marked `added`, `changed`, or `deleted`.

The migration identifies each record by code, app label, and model, since primary keys differ between databases. A workflow is named by its code together with the app label and model that it belongs to. When the migration runs, its embedded functions find each record by those names. When the migration runs backwards, it applies the changes in reverse order, with `added` and `deleted` swapped.

The generated file is a standard Django migration with these additions:

- `changed_data`, the list of recorded changes.
- `history_change_reason`, which marks the history that the migration writes.
- `migration_app_label`, the app whose permissions the migration creates before it applies the changes.
- Copies of [`forwards_migrate_workflow`]{@api py:function:vueda.workflow.migration_generation.operations.forwards_migrate_workflow}, [`backwards_migrate_workflow`]{@api py:function:vueda.workflow.migration_generation.operations.backwards_migrate_workflow}, and the functions they call. [How Object States Are Updated](#how-object-states-are-updated) describes the forward behavior. [Reversing a Workflow Migration](#reversing-a-workflow-migration) describes the backwards behavior.
- A comment marker that `makevuedamigrations` and `updatevuedamigrations` use to find workflow migrations. The marker names `makevuedamigrations`. Both commands still recognize the marker that `makeworkflowmigrations` wrote in older migrations.

### How Object States Are Updated

After applying its recorded changes, a workflow migration checks the objects of every workflow. It reads the objects through the model's base manager, so a default manager that hides rows does not hide them. An object without an object state gets its workflow's initial state. An existing object state moves to the current initial state when it is untouched. That holds each time the initial state changes, including a change back. An object state is untouched when both of these statements hold:

- It was created in the workflow's initial state as it stood at that moment. For example, an import that places an object directly in a later state creates it outside the initial state, so the object stays in that later state.
- Nobody has moved the object in that workflow. A move that someone made before a migration's reversal deleted and re-created the object state still counts.

The check records its own moves with `initial_state_sync` in their pghistory context, so a later check does not count them as someone's move. A migration's own writes don't count either. The check reads the initial state at the object state's creation from the workflow's initial state history. An object state created before that history begins stays where it is.

An object state with no events also stays where it is, even when the initial state changes, because its history cannot show whether it moved. An object state carried over from v2 has events when `vueda_workflow` migration `0009` copied its v2 history. A database upgraded with server 3.0.0b1 or earlier has no copied history, so its v2 object states have no events.

`makevuedamigrations` performs the same checks on the local database, even when it detects no workflow changes. Its `--dry-run` leaves object states unchanged. Like a migration, it covers a model whose `class Vueda.Workflow` no longer enables workflow.

Older v3-generated migration files can still reset states with no events because they contain copies of the functions. After upgrading VUEDA, run `python manage.py updatevuedamigrations`, review the changes, and commit them before applying the migrations to an upgraded database. [Updating Existing Workflow Migrations](#updating-existing-workflow-migrations) describes the files that the command skips.

This fix prevents future resets. It does not restore states that an older migration or command already reset.

### How `changed_data` Is Formatted

`makevuedamigrations` and `updatevuedamigrations` format `changed_data` with the Python formatter that your project uses, [black](https://black.readthedocs.io/) or [ruff](https://docs.astral.sh/ruff/), when one is installed. Projects usually install these as development dependencies. `makevuedamigrations` formats a group migration's `changed_data` the same way, as [How `changed_data` Is Formatted](manage-groups.md#how-changed-data-is-formatted) in the group guide describes.

The commands use the first formatter in this list that applies:

1. black, when the `pyproject.toml` at your project root has a `[tool.black]` section, even an empty one. A project can install ruff only to lint, so black configuration comes first. A black configuration in your home directory, such as `~/.config/black`, does not count. One developer's file therefore cannot choose the formatter for the whole project.
2. ruff, when it is installed.
3. black with its default settings, when it is installed but not configured.
4. Python's `pprint` with a narrow width, when neither is installed. Its output uses single quotes and ignores your settings.

If the chosen formatter fails, the commands do not switch to another formatter that would ignore your settings. A formatter fails, for example, when your `pyproject.toml` cannot be read or a setting has the wrong type. The commands print the formatter's error and write `changed_data` with `pprint`. They then ask you to fix the problem and format that migration yourself. `updatevuedamigrations --dry-run` still runs the formatter and reports the same error. It writes nothing, and it says that a run without `--dry-run` would fall back to `pprint`.

With black or ruff, the output has these properties:

- Your project's settings apply. black reads `[tool.black]` from the `pyproject.toml` at your project root. ruff reads the configuration that covers the migration file, such as your `pyproject.toml` or `ruff.toml`, even when that configuration excludes migrations. The list follows your line length and quote style.
- Every change and every key gets its own line. Each dictionary and list ends in a trailing comma, which keeps the formatter from joining the items onto one line. The commands turn the magic trailing comma on even when your configuration turns it off. The `(old, new)` pair of a changed field stays on one line.
- Keys are sorted, as earlier versions of the commands wrote them.

The commands format only `changed_data` this way. They write the rest of the migration, including the embedded functions, in their own layout.

### Command Options

- `--dry-run` runs the same detection and prints the name of each migration it would create, without writing files. A dry run writes no files, so when two migrations would go into one app, both show the same number.
- `--keep-failed-migration` keeps a migration that the command could not fill in, instead of deleting it. Without it, the command deletes the unfinished file, because its placeholder operations would fail when applied, and asks you to run the command again. Read the kept file to find the problem, or attach it to a bug report after you replace any private values. Keep codes such as state and transition codes where you can, because they help find the problem. Delete the file before you run `migrate`.
- `--workflow-debug <app_name>.<model>.<workflow_model>`, or `--workflow-debug all`, prints the existing migration changes that matched history, those that did not, and the history that the new migration adds. `<app_name>` is the app's `AppConfig.name`, and `<workflow_model>` is a workflow model name such as `state`. The list of changes that did not match includes only that model's changes to that workflow model. A change can belong to none of the app's models. This happens when this database never recorded the change's workflow, or when the workflow belongs to a model outside the app. The command lists each such change once per app, under the heading "Changes not belonging to a recorded model", after every model's debug output. Give `--workflow-debug` with no name to list the names that it accepts. Repeat the option to name several.

### Fake the Migration Locally

Your local database already has the changes, so mark the migration as applied without running it:

```console
python manage.py migrate myapp 0005_workflow_migrations_3f9a2c71 --fake
```

Each generated migration's name ends in a random suffix of 8 hex characters. A migration that you delete and generate again gets the same number but a new name. Django then never treats it as the deleted migration, which may still be recorded as applied, and the command never mistakes the deleted migration's run for the new one's.

When the run wrote several migrations, faking the last one fakes the ones that it depends on too. Apply your other migrations before you fake, because a new migration depends on the latest migration of every app in your project. Faking it would also mark an unapplied migration of another app as applied, and that migration would never run. The command warns when your database has such a migration. Other environments run the migration normally.

`makevuedamigrations` treats a faked migration differently from a migration that ran. A faked migration wrote nothing, so the command matches its changes against your hand edits. A migration that ran also recorded its own writes. The command matches its changes only against edits made before it first ran in that environment. So you can roll a faked migration back and apply it again, and an edit made after a migration ran is never mistaken for one of its changes.

### Reversing a Workflow Migration

Reversing a workflow migration changes object states only for the workflows that its `changed_data` names:

- An object in a state that the reversal removes moves back to the most recent state in its history that the workflow still has. An object with no such state gets the workflow's initial state as it stands after the reversal. In both cases the object keeps its object state row, so its history continues. When the workflow has no initial state after the reversal, the object loses its object state.
- A workflow that the reversal removes loses its object states, because it has no state left to give them.
- A workflow that the reversal creates again gives its objects its initial state.
- Every other object state stays as it is.

`migrate` prints one line for each outcome in each workflow whose object states the reversal changed, with a count.

A reversal moves only object states. Anything else that a transition changed, such as a field that it set or a message that it sent, stays as it is.

When reversed, workflow migrations generated before VUEDA added this behavior delete the object states of every workflow in the project. Run `updatevuedamigrations` to give them the current reverse code, as [Updating Existing Workflow Migrations](#updating-existing-workflow-migrations) describes.

Older reverse code can also fail with `ValueError: Cannot query "Workflow object (2)": Must be "Workflow" instance.` This happens when a later migration that changes model options or triggers stays applied, such as one that adds pghistory triggers. Django hands the reverse code models whose relations point at outdated classes ([Django ticket #33586](https://code.djangoproject.com/ticket/33586)). The current reverse code rebuilds those models first, so running `updatevuedamigrations` fixes this failure too.

### Coordinate Changes Between Developers

When two developers change workflows on the same branch, the first developer's migration can miss the second developer's changes. Work in sequence:

1. The first developer finishes their changes, runs `makevuedamigrations`, and pushes the migration.
2. The second developer pulls and runs the migration before making further workflow changes.
3. The second developer runs `makevuedamigrations` to capture only their own changes.

Workflow migrations created on parallel branches can conflict when merged.

### Group Changes and Workflow Migrations

A migration names the group of each state permission by the name that the group had when you made the change. Group migrations create and rename those groups, so `makevuedamigrations` writes group and workflow changes in the order that you made them. Each time your changes switch between the two kinds, or from one app's workflow to another app's, it starts a new migration that depends on the migrations before it. The switch between apps matters because a workflow code is unique across apps. When one app gives up a code and another app takes it, the first must run before the second. For example, suppose you make these changes in this order:

1. Create group A on the {@term Group Management Page}.
2. Give group A a state permission.
3. Rename group A to B.
4. Give group B another state permission.

The command writes four migrations: a group migration, a workflow migration, another group migration, and another workflow migration. On an empty database, the first workflow migration finds group A, because the group migration before it created A. The second finds group B, because the rename ran before it.

After a group is deleted and created again under the same name, the next workflow migration repeats every earlier permission change for that group, including changes that existing migrations already record ([#389](https://github.com/arrai-innovations/vueda/issues/389)). Review the generated `changed_data` after such a change.

Migrations that `makegroupmigrations` and `makeworkflowmigrations` generated in earlier releases keep their dependencies. On an empty database, one of their workflow migrations can still run before the group migration that creates a group it names.

### Squashing Generated Migrations

Django's `squashmigrations` does not keep the `changed_data` of a generated workflow migration. After a squash replaces the generated migrations, `makevuedamigrations` no longer reads their changes, so it treats them as pending and writes them again. `updatevuedamigrations` cannot find them either.

Until VUEDA squashes generated migrations itself, end each squash range before the app's first generated migration. [#734](https://github.com/arrai-innovations/vueda/issues/734) plans that work: a command that suggests which apps to squash, in what order and over which ranges, and a squash that combines generated migrations.

## Enabling Workflow on a Model with Existing Rows

A model that enables `class Vueda.Workflow` needs its workflow before the release that enables it serves traffic. Without one, saving an object and every workflow request fail with `WorkflowNotConfiguredError`. The migration that sets the initial state assigns it to the objects present when it runs, so the order is:

1. In development, enable workflow on the model, create its workflow in the management pages, and run `makevuedamigrations`.
2. Deploy with migrations applied before the new release serves traffic. `migrate` runs VUEDA's [database checks]{@api py:module:vueda.workflow.checks}. `vueda_workflow.W001` warns about an enabled model without a workflow, and `vueda_workflow.W003` warns about a workflow without an initial state.
3. After the new release serves traffic, run [`backfillworkflowstates`]{@api py:class:vueda.workflow.management.commands.backfillworkflowstates.Command}:

    ```console
    python manage.py backfillworkflowstates <app_label>.<ModelName>
    ```

The previous release does not know that the model has workflow. Objects that it creates between the migration and cutover have no object state. They show a null state, drop out of `workflow_state` filters and state grants, and fail on transitions. The backfill gives each of them the initial state, which the new release would have given them. It also moves each untouched object state to the current initial state, as [How Object States Are Updated](#how-object-states-are-updated) describes. Running it again changes nothing.

`python manage.py check --database default` reports `vueda_workflow.W002` while any object of an enabled model has no object state. The warning names the model and the command that fixes it.

## Updating Existing Workflow Migrations

[`updatevuedamigrations`]{@api py:class:vueda.user.management.commands.updatevuedamigrations.Command} replaces the functions and imports that your generated migrations copied with the current versions that `makevuedamigrations` writes. It refreshes group migrations in the same run, as [Updating Existing Group Migrations](manage-groups.md#updating-existing-group-migrations) in the group guide describes. It always covers every app in your project:

```console
python manage.py updatevuedamigrations
```

For each migration, it prints `Updating:` when it rewrote the file, `Already up to date:` when nothing needed to change, or `Skipping:` for a migration that the [`VUEDA_MIGRATIONS_NOT_UPDATED`](../reference/configuration#setting-vueda-migrations-not-updated) setting names. A named migration that imports code that it cannot run as written is reported as `Cannot update` instead. It writes only the files that changed. At the end, it prints how many migrations of each kind it updated, how many were already up to date, how many it skipped, and how many failed. It exits with status 1 if any file fails.

`--dry-run` reports the same lines with `Would update:` and writes nothing. It runs the same checks as an update.

### Which Apps a Run Covers

The command never updates an app installed as a package. An app counts as installed when its migrations folder is inside a directory that Python installs packages into (`site-packages`). These directories include the following:

- The environment's own package directories.
- The base interpreter's package directories, which a virtual environment created with `--system-site-packages` also uses.
- The user directory that `pip install --user` installs into.

VUEDA's own `vueda_vdq` app is one such app. Your project cannot commit a change to those files, and the next reinstall or upgrade of the package puts the original files back. `makevuedamigrations` uses the same rule to leave package apps out.

An app installed in editable mode, such as a uv workspace member, keeps its files in its source tree. The command counts it as part of your project and updates it.

The command still reads migrations from installed packages. It does not rewrite them. It reads them for two reasons:

- Workflow history. A package's migration can be the only record of which app and model a workflow code belonged to, and your project's migrations can refer to that workflow by code. [What the Command Changes](#what-the-command-changes) describes how the command uses that record.
- The migration graph. Before it rewrites a workflow migration, the command checks that the migration is in Django's migration graph. Loading the graph imports every installed app's migrations. If one of those migrations raises an error on import, the command reports it and leaves your workflow migrations unchanged.

A run that finds nothing in your project to update reports that and stops.

### When to Run It

Workflow migrations carry everything they need to run, so you do not need to update them after each VUEDA upgrade. Run the command in these cases:

- The VUEDA release notes say that a fix to the embedded functions needs it.
- Your migrations were generated before `vueda_workflow` migration `0011_object_id_text`, which stores each object's key as text. Their functions compare the model's key with that column in SQL, so they fail when they run after `0011`, as they can on a new database. The current functions work before and after it.
- You have v3-generated migrations whose embedded functions reset object states with no events. Update them before applying them to a database upgraded from v2, as [How Object States Are Updated](#how-object-states-are-updated) describes.
- You are squashing migrations.
- A migration names a workflow by code alone: a workflow reference in its `changed_data` has `code` but no `historical_app_label`. That reference becomes ambiguous once another model takes over the workflow code. The command adds the app label and model that each code meant when the change was recorded. Run it once for your own apps and commit the result.

You can update migrations that other environments have already applied. The change data names the same workflow records either way, so a rewritten migration that runs again produces the same result. The command skips a migration that it cannot rewrite safely, as [Migrations the Command Must Not Rewrite](#migrations-the-command-must-not-rewrite) describes.

### What the Command Changes

Checking dependencies imports every migration, so one import of a VUEDA module or name that no longer exists would stop the check for every file. To build the migration graph, the command loads such a migration from its text without that import, when nothing in the migration uses the name or the refresh copies it in. It writes nothing to do this, so a dry run checks the graph too. Each file's refresh then removes the import for good. A file whose refresh fails, and a file that keeps its functions, keep it. When a migration still needs a name that VUEDA no longer has, the dependency check names that file.

For each workflow migration that passes the dependency check, the command:

- Replaces the embedded functions, matched by name, with the current versions, and adds any that the file lacks.
- Updates the imports that it recognizes, and adds the ones that the current functions need.
- Removes an import of a function that it now copies into the file. The copy replaces the import, so the migration holds every function that it runs.
- Updates stale function names in the `operations` list.
- Adds the app label and model to each workflow that `changed_data` names by code alone.
- Removes functions and imports that earlier versions wrote and the current version does not, such as `add_history_to_data`, when nothing else in the file uses them. The command reports each one that it removes.

It keeps `history_change_reason`, `migration_app_label`, and the rest of the `class Migration` block as written. It also keeps any imports and helper functions that you added under other names.

To add the app and model to a reference, the command works out which workflow the code meant when the change was recorded. It reads the workflow's own changes from every app's generated migrations, including installed packages. It leaves a reference unchanged in two cases:

- No migration that the command reads records the workflow's own change.
- The reference was recorded before every workflow that has held its code, and more than one workflow has held that code. The command cannot tell which of them the reference means.

When it adds to `changed_data`, it writes the whole list back, as [How `changed_data` Is Formatted](#how-changed-data-is-formatted) describes. Comments and formatting inside the list are lost. The values stay the same. Put notes about a change outside the list. A list with nothing to add stays exactly as it was.

The next run overwrites any edit inside the embedded functions. To add behavior, write your own function and reference it from the `operations` list.

If the command cannot read a file's `changed_data`, it reports the file as a failure and leaves it unchanged. It updates the others and exits with status 1. Fix the file by hand and run the command again. A file that stops Django from loading the migration graph also fails the dependency check of every other file.

When the command cannot read the `changed_data` of a migration that it does not rewrite, such as one in an installed package, it reports a warning. It leaves out the workflows that the migration records, and it does not count the migration as a failure. The command then resolves references from the history that remains, so fix the reported fault where you can before you rely on the result.

### Migrations the Command Must Not Rewrite

The current functions need the event models and triggers that `vueda_workflow` migration `0008_initialstateevent_objectstateevent_stateevent_and_more` adds. A workflow migration that runs before `0008` has to keep the functions that it was written with. The command does not check the migration graph for this, so name each such migration in the [`VUEDA_MIGRATIONS_NOT_UPDATED`](../reference/configuration#setting-vueda-migrations-not-updated) setting. Any workflow migration generated with VUEDA v3.0.0a0 or earlier runs before `0008`.

Also name a generated migration that you edited by hand and want to keep as it is. The setting covers group migrations too. Each entry is an app label, which names every migration of that app, or `app_label.migration_name`, which names one migration:

```python
VUEDA_MIGRATIONS_NOT_UPDATED = [
    "billing",
    "orders.0003_workflow_migrations_2025_06_02",
]
```

The command never changes a migration that the setting names. It reports the file as skipped, says that the setting names it, and leaves the file unchanged. A skipped file does not change the exit status. The command still reads the file's workflow history, as [Which Apps a Run Covers](#which-apps-a-run-covers) describes for package migrations. It warns about each entry that names no generated migration, such as a misspelled name or a migration that a squash replaced and that you deleted.

A named migration that imports one of the functions that VUEDA copies into migrations, or imports VUEDA code that no longer exists, would not run as it was written. The command reports it as a failure and leaves it unchanged. Remove each such import that nothing in the migration uses, and replace each other one with a copy of the function as it was when the migration was made, for example from version control. Then run the command again.

The command rewrites a migration that runs before `0008` when the setting does not name it, and the rewritten migration fails on an empty database. Restore such a file from version control, name it in the setting, and run the command again.

For each workflow migration that runs before `0008`:

1. Name it in `VUEDA_MIGRATIONS_NOT_UPDATED`, and keep its functions as they are.
2. Before you change its dependencies, review its schema and its order in the graph. A later dependency can create a cycle, or require a schema that the recorded changes do not match.
3. If a workflow reference in its `changed_data` has `code` but no `historical_app_label`, add `historical_app_label` and `historical_model` by hand from the workflow's recorded identity.
4. Apply your migrations to an empty database.

VUEDA's own `vueda_vdq` workflow migrations already name each workflow by app and model. The command never rewrites them in an installed package. Their dependencies come before `0008`, and `vueda_vdq` migration `0005` must run before `vueda_workflow` migration `0006`, so it cannot depend on `0008`. Their reverse code differs from the code that the current command generates. Reversing `0002` or `0005` deletes the object states of the workflows that the migration added, and it leaves every other object state as it is.

### Before Committing the Rewritten Files

1. Run your formatter and linter on the rewritten files. The command writes the embedded functions in its own layout, and `changed_data` follows your settings only when black or ruff is installed. A rewritten file can fail checks such as `ruff format --check` or `ruff check` until then.
2. Apply your migrations to an empty database, for example by running your test suite.
3. Commit the rewritten files.

Run the command only as a development step. On a deployed checkout, it edits files that are never committed, and the next deploy starts from the unchanged files. A migration being applied at the time is already loaded, so rewriting it does not change that run.
