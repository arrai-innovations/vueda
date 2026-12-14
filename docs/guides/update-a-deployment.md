---
title: Update a Deployment
type: how-to
audience: integrator
status: draft
---

# Update a Deployment with `vueda update`

`vueda update` brings a checked-out project up to date. It pulls the code, installs the locked packages, backs up the database, collects static files, and migrates. This guide runs it on a server and on a development checkout.

Run the command from anywhere inside the project's git repository, through the project's environment:

```console
uv run --no-sync vueda update
```

With pipenv, run `pipenv run vueda update`. The command finds `manage.py` in the repository root or in a `server/`, `src/`, `backend/`, `app/`, or `django_app/` directory. It imports the settings module that `DJANGO_SETTINGS_MODULE` names, or `config.settings.local` when the variable is unset.

## Choose Production or Development Packages

`vueda update` installs production packages unless you pass `--dev`:

```console
uv run --no-sync vueda update --dev
```

`--dev` installs the development dependency groups (`uv sync --frozen --dev`, or `pipenv sync --dev`). `--no-dev` is the default, and installs `uv sync --frozen --no-dev`, or `pipenv sync`. The project's `DEBUG` setting does not choose the packages, because `vueda update` installs them before it imports the settings.

`--dev` also changes the tag prompt, which [The Steps](#the-steps) describes.

## The Steps

The steps run in this order. Pass a step name to start there, and add `--only` to run that step alone.

| Step      | What it does                                                                                                                                                                                                   |
| --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pull`    | On `main` or a detached `HEAD`, fetches and asks which tag to check out. The prompt defaults to the latest tag, or to `HEAD` with `--dev`. On any other branch, runs `git pull --rebase --stat`.               |
| `install` | Runs `uv sync --frozen` from the repository root, or `pipenv sync` from the `manage.py` directory. In a uv workspace, it syncs the package that holds `manage.py`. With pipenv, it then offers `pipenv clean`. |
| `backup`  | Deletes this database's dumps older than seven days from `DATABASE_BACKUP_DIR`, then writes a new dump with `pg_dump`. Each step asks first.                                                                   |
| `static`  | Runs `collectstatic` when `DEBUG` is off.                                                                                                                                                                      |
| `migrate` | Runs `migrate`, then `remove_stale_contenttypes`.                                                                                                                                                              |
| `post`    | Does nothing. It remains as a step name.                                                                                                                                                                       |

`pull` and `install` do not import the project's settings. New settings can therefore depend on a VUEDA release that the lock file pins, and `install` installs that release before any step imports them.

After `install`, `vueda update` replaces its process with `uv run --no-sync vueda update backup`, or `pipenv run vueda update backup`. The new process runs the remaining steps with the packages that `install` installed, including the new VUEDA's own update steps. With `--only`, nothing runs after `install`, so the process does not restart.

## Run Without Prompts

`--non-interactive` (`-n`) answers every prompt with its default, so it cleans old dumps, writes a dump, and runs `pipenv clean`. On `main` or a detached `HEAD`, the tag prompt's non-interactive answer is `HEAD`, so `pull` fetches and keeps the current checkout. Check out the release first in that case:

```console
git fetch --tags
git checkout v3.0.0
uv run --no-sync vueda update install --non-interactive
```

## Backup Files

`backup` writes `<DATABASE_BACKUP_DIR>/<database>_<YYYY-MM-DD_HHMM>@<revision>.pg`, a `pg_dump` custom-format file. `<revision>` is the abbreviated commit hash that the repository had checked out before `pull`. The database still matches that code when `backup` runs, so restore the dump with that revision checked out. When the run starts at `install` or `backup`, nothing pulled, and the name holds the current commit.

`pg_dump` connects to the database that `DATABASE_URL` names, with its host, port, and user. When `DATABASE_URL` has no host, `pg_dump` connects through the local Unix socket. When it has no user, `pg_dump` connects as the operating system user. `backup` writes the dump file to `DATABASE_BACKUP_DIR` on the machine that runs `vueda update`, even when the database is on another server.

If `DATABASE_URL` holds a password, `backup` writes it to a temporary file that only the current user can read. `backup` deletes that file when `pg_dump` exits. The password does not appear in the printed command or in the process arguments. Without a password, `pg_dump` uses `~/.pgpass` or the server's other authentication methods.

## Upgrade From VUEDA 3.0.0b2 or Earlier

A deployment runs the `vueda update` that it already has installed. Server 3.0.0b2 and earlier back up the database first, and import the settings before they install packages. If the checked-out code needs a newer VUEDA, its settings can fail to import in that older `vueda update`. Install the locked packages first, then run the update:

```console
uv sync --frozen --no-dev
uv run --no-sync vueda update
```
