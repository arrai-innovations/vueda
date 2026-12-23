# VUEDA Monorepo Agent Guide

This is a monorepo. Start here, then read the package guide for the area
you’re working in:

- Server guide: `server/AGENTS.md`
- Client guide: `client/AGENTS.md`
- Docs guide: `docs/AGENTS.md`
- Docs tooling guide: `docs-tooling/AGENTS.md`
- Copier templates guide: `templates/AGENTS.md`

## Package Managers

This repo uses two workspace managers, both rooted here:

- **Python**: [uv](https://docs.astral.sh/uv/) workspace (`pyproject.toml`). Members: `server/`, `docs-tooling/`. `just bootstrap` runs `uv sync --all-groups --all-packages` to set up all virtual environments. Use `uv run --no-sync` in member packages after bootstrap.
- **JS**: [pnpm](https://pnpm.io/) workspace (`pnpm-workspace.yaml`). Members: `client/`, `docs/`, `docs-tooling/`, `server/`. `just bootstrap` runs `pnpm install` from the root. Lefthook, ESLint, Prettier, and commitlint live in the root package and are available to all members.

## Common Commands (root)

- Bootstrap: `just bootstrap`
- Checks (read-only): `just check`
- Fix (auto-format): `just fix`
- Tests: `just test`
- Coverage: `just coverage`

### Command naming pattern

`test` and `coverage` follow a `<verb>-<package>` pattern: `<verb>` runs all
packages in parallel; `<verb>-<package>` runs one package. For packages that
contain both a JS and a Python component (`docs-tooling`), a further
`<verb>-<package>-js` / `<verb>-<package>-py` split exists.

`check` and `fix` split by tool rather than package: `<verb>-<tool>`.

Packages: `server`, `client`, `docs-tooling` (and its sub-targets `docs-tooling-js`, `docs-tooling-py`).

`test` and `coverage` sub-targets:

| Verb | server | client | client (browser) | docs-tooling-js | docs-tooling-py |
|------|--------|--------|------------------|-----------------|-----------------|
| `test` | `test-server` | `test-client` | `test-client-browser` | `test-docs-tooling-js` | `test-docs-tooling-py` |
| `coverage` | `coverage-server` | `coverage-client` | none | `coverage-docs-tooling-js` | `coverage-docs-tooling-py` |

`test-client` runs the jsdom specs under `client/tests/unit/`.
`test-client-browser` runs the specs under `client/tests/browser/` in headless
Chromium, for checks that need real layout.

`check` and `fix` sub-targets:

| Recipe | Runs |
|--------|------|
| `check-ruff` | `ruff check` (server, docs-tooling, scripts, and skills) |
| `check-eslint` | `eslint` check (client) |
| `check-prettier` | `prettier` check (client) |
| `fix-ruff` | `ruff check --fix` + `ruff format` |
| `fix-eslint` | `eslint --fix` (client) |
| `fix-prettier` | `prettier --write` (client) |

So, for example, `just test-client`, `just coverage-server`,
`just coverage-docs-tooling-py`, and `just check-eslint` are all valid commands.

All per-package `test` and `coverage` recipes accept extra arguments, which are
forwarded to the underlying test runner (vitest or pytest). Paths must be
relative to the package directory, not the repo root.

```bash
just test-server -k test_login
just test-server tests/test_auth.py
just test-client tests/unit/lib/views/ViewActionRouter.spec.js
just test-client-browser tests/browser/widgets/WidgetCombobox.spec.js
just coverage-server --cov-report=html
just test-docs-tooling-py -x --lf
```

## Security Audits

- Python audit: run from the repo root so `pysentry-rs` uses the root
  `uv.lock` workspace resolution:

  ```bash
  uvx pysentry-rs . --config server/pyproject.toml --compact --color never
  ```

  Do not run `uvx pysentry-rs .` from `server/`; that audits direct
  `pyproject.toml` lower bounds and can report false positives that are
  already fixed in `uv.lock`.

- JS audit: run from the repo root:

  ```bash
  pnpm audit
  ```

  Audit ignores and transitive remediation overrides live in
  `pnpm-workspace.yaml`.

## Commit Message Style

We use a custom commitlint configuration based on [Conventional Commits](https://www.conventionalcommits.org/).
Issue titles, pull request titles, and commit messages follow the project rules
in `CONTRIBUTING.md`.

Valid types:

```text
build, ci, chore, content, docs, feat, fix, perf, refactor, remove, revert, style, test, wip
```

Example:

```text
fix(UserSerializer): correct password validation logic
```

Scope should reference the affected filename (sans extension), module, or concern.

Do not start a body line with a single word followed by a colon, such as
`names: the full value`. The commitlint parser reads `token: value` at the
start of a line as a footer trailer, then fails `footer-leading-blank` because
no blank line precedes it. Rewrap the paragraph so the colon falls mid-line.

## Lefthook (Git Hooks)

Configuration lives in `lefthook.yml`. When editing hook commands:

- **No `rg` (ripgrep).** The CI image does not have it. Use `grep` if you
  need shell-level filtering, but prefer lefthook's built-in filtering first.
- **Use lefthook's staged-file features** instead of manual
  `git diff --name-only --cached | grep` pipelines:
  - `glob:` filters staged files by pattern (e.g., `"*.py"`, `"*.{js,ts}"`)
  - `root:` sets the working directory and strips the prefix from file paths
  - `exclude:` removes files by glob list or regex string
  - `{staged_files}` interpolates the filtered file list into `run:`
  - `stage_fixed: true` re-stages files after the command modifies them
- Lefthook skips the command automatically when no files match, so
  `if [ -n "$files" ]` guards are unnecessary.
- **No double quotes in `run:`.** On Windows, lefthook passes the command to
  `sh -c` inside double quotes and does not escape the quotes in the command,
  so `sh` receives a truncated script. Use single quotes, or a relative path in
  place of `"$(git rev-parse --show-toplevel)/..."` (commands run from the
  repository root). Move a script that needs double quotes into a file under
  `scripts/` and run that file.
- **Single-quote `{1}`.** Lefthook inserts a Git hook argument such as `{1}`
  into the command text without escaping it. In a linked worktree, Git passes an
  absolute path, which can contain a space. Write `'{1}'` so that the path
  reaches the command as one argument. A path that contains a single quote
  still breaks the command.

## Documentation Language Guardrails

- Prefer plain language over jargon unless the term is required by the API or domain model.
- On first use of required jargon, define it in one sentence.
- Prefer concrete phrasing (for example, "visible actions" or "route guard blocks navigation") over abstract terms.
- If wording could be misread as authorization behavior, explicitly distinguish UI behavior from server enforcement.
- Optimize for skimmability: short paragraphs, explicit subject/verb structure, and avoid stacked clauses.
- Use "example.com" for email addresses that appear in documentation.

These guardrails also apply to docstrings, JSDoc, and other comments that feed the generated reference pages:

- Keep the words that show how a sentence's parts connect. Write "that" before a clause that describes a noun, especially when the clause's verb can also be read as a noun (records, names, lists, sets, changes). "The fields that the change records" parses on the first read; "the fields the change records" does not.
- Give a fallback or exception its own sentence. "Returns the saved names. The array is empty when none are saved." reads better than "Returns the saved names, or an empty array when none are saved."
- State each item's own facts. Do not describe an item as "like" another entry, especially one further down the page or one that is itself described as like a third. A docstring is read alone, in IDE hover text and at its own anchor on a generated page.
- Treat readability targets as warnings. Never delete connecting words to shorten a sentence; split it instead.

## Test Conventions

- Use "domain.invalid" for email addresses.
- Use "+1800555[0100-0199] for phone numbers.
- Run server tests as users who hold only the permissions that each test needs. "Test conventions" in
  `server/tests/README.md` states when a server test may use a superuser.
