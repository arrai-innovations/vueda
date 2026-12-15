# Copier Templates

This directory contains starter templates for integrator VUEDA monorepos.

## Available Templates

- `integrator-monorepo`: minimal setup with direct `uv`/`pnpm` workflows.
- `integrator-monorepo-dx`: DX-focused setup with repository automation via `just`.
  Copier prompts for the JavaScript package manager. `pnpm` is the default,
  with `npm` and `yarn` also supported.

## Prerequisites

- [Copier](https://copier.readthedocs.io/)
- [uv](https://docs.astral.sh/uv/)
- [pnpm](https://pnpm.io/) for `integrator-monorepo`, or the JavaScript
  package manager selected for `integrator-monorepo-dx`
- [just](https://just.systems/) for `integrator-monorepo-dx`. On Windows, `just`
  also needs Git's `sh` on `PATH`. See
  [Run `just` on Windows](https://vueda.dev/v3/tutorials/start-building.html#run-just-on-windows).
- Python 3.12+
- Node.js 22+

## Usage

Generate a project from the repository URL:

```console
$ uvx copier copy --prereleases gh:arrai-innovations/vueda <destination-dir>
```

Copier asks which template to use, then asks the questions in the root
`copier.yml`. The generated project records the template version and your
answers in `.copier-answers.yml`. Commit that file.

To move a generated project to the newest template version, commit or stash
your work, then run this command from the project root:

```console
$ uvx copier update --prereleases
```

Copier applies the template changes since your project's version, and marks
any conflicts with your own edits for you to resolve. It does not overwrite an
existing `server/config.local.toml`, which holds your secrets.

## Versions

Each VUEDA release tags its merge commit with the server version and no prefix,
such as `3.0.0b5`. Copier uses the newest of these tags. A release that changes
the templates without a new server version adds a `.postN` suffix, such as
`3.0.0b5.post1`.

Every v3 version so far is a prerelease, and Copier skips prerelease tags unless
you pass `--prereleases`. Pass it to both `copier copy` and `copier update`
until VUEDA 3.0.0.

Do not pass `--vcs-ref=HEAD` to generate a project. A project generated from a
commit after the newest tag records a version such as `3.0.0.post5`. A later
`copier update` then resolves to the older `3.0.0` tag and fails, because
Copier refuses to downgrade.

## Test Template Changes

To generate a project from your checkout, including uncommitted changes, run:

```console
$ uvx copier copy --vcs-ref=HEAD <checkout> <destination-dir> -d template=integrator-monorepo-dx
```

Omit `-d template=<name>` to answer the template question instead.

## Next Steps After Generation

### `integrator-monorepo`

```console
$ cd <destination-dir>
$ uv sync --all-packages
$ pnpm install
```

Create `server/config.local.toml` and set at least `SECRET_KEY`.

### `integrator-monorepo-dx`

```console
$ cd <destination-dir>
$ just bootstrap
```

Create `server/config.local.toml` and set at least `SECRET_KEY`.

## Template-Specific Docs

Each generated project includes its own `README.md` with run commands.
