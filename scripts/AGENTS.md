# AGENTS.md

## Scope

This file applies to scripts in this directory. The Joplin-specific guidance
below applies to `pull-joplin.py`; do not assume the other scripts use the same
runtime or conventions.

## Joplin puller

`pull-joplin.py` copies selected notes from Joplin Desktop into local Markdown
files. It talks to the REST API exposed by the Web Clipper service on the host.
It does not use Joplin CLI, open a Joplin profile, write back to Joplin, or
synchronize a directory in both directions.

Related files:

- `../joplin-notes.toml`: persistent note ID to output path mappings.
- `../.env.example`: names and documents the environment variables.
- `../README.md`: user-facing setup and usage.
- `../justfile`: provides the host-side `joplin-list` and `joplin-pull` recipes.

Run the puller on the host. The default API URL is
`http://127.0.0.1:41184`, which normally cannot reach Joplin Desktop from the
devcontainer.

## Commands

The script is a standalone PEP 723 uv tool, so it needs no project virtual
environment or `requirements.txt`.

```sh
export JOPLIN_TOKEN='token from Joplin Web Clipper settings'

just joplin-list
just joplin-list --search "part of a title"
just joplin-pull                       # dry run
just joplin-pull --no-dry-run          # write configured notes
```

A mapping in `joplin-notes.toml` looks like this:

```toml
[[notes]]
id = "0123456789abcdef0123456789abcdef"
path = "src/content/posts/example.md"
```

Paths in the config and in `--note NOTE_ID=OUTPUT_PATH` are resolved from the
repository root, even when the command is started elsewhere. Absolute output
paths are allowed. Destinations must end in `.md` or `.mdx`, and two notes may
not target the same path.

## Export behavior

Keep these rules unless the workflow is intentionally redesigned:

- Pulling is dry-run by default. Writing requires `--no-dry-run`.
- The Joplin note body is copied without adding or changing frontmatter. The
  script only adds a final newline when one is missing.
- A note written under `src/content/posts/` must already contain frontmatter
  accepted by the Astro posts schema in `src/content.config.ts`.
- Attached resources referenced as `:/<resource-id>` are downloaded to a sibling
  `<output-stem>.assets/` directory. Resource filenames use the Joplin resource
  ID plus a safe extension.
- Joplin uses the same `:/<id>` syntax for links to other notes. Only IDs returned
  by `/notes/:id/resources` are treated as files. Other Joplin links remain in
  the Markdown and produce a warning.
- Existing files are compared before replacement. Changed files are written
  atomically so a failed write does not leave a partial destination.
- The puller does not remove output files or resources that disappeared from a
  note. Deletion needs an explicit ownership or manifest scheme before it can be
  safe.
- List endpoints must remain paginated. Do not assume a Joplin library contains
  fewer than 100 notes or resources.

## Secrets and API errors

`JOPLIN_TOKEN` is required and must stay in the environment. Never put it in
`joplin-notes.toml`, source code, logs, fixtures, or committed shell examples.
`JOPLIN_BASE_URL` is optional and defaults to the desktop Web Clipper address.

Joplin requires the token as a query parameter. HTTP client exceptions can
therefore contain it in their request URL. Keep network error handling sanitized:
log the configured base URL and endpoint path, not the complete request URL or
raw exception. Do not enable HTTP request debug logging in normal operation.

The API is read-only from this script's point of view. Adding POST, PUT, or DELETE
requests requires a separate command, a dry-run design, and explicit user
approval.

## Implementation conventions

- Keep `pull-joplin.py` executable with the uv shebang and inline dependencies.
- Use Typer for the command group, RichHandler for logging, and httpx for API
  calls. Do not move these dependencies into `package.json`.
- Keep at least the `list` and `pull` commands so invoking the script without a
  command shows useful help.
- Report expected failures through `PullError` and `typer.Exit`, without a Python
  traceback.
- Continue pulling other configured notes after one API failure, then exit
  nonzero if anything failed.
- Never log note bodies, attachment contents, or the API token.
- Preserve deterministic resource paths. Changing their naming scheme can break
  links in already exported posts and leave orphaned files behind.

## Validation

Run the script checks on the host:

```sh
./scripts/pull-joplin.py --help
./scripts/pull-joplin.py pull --help
uvx ruff format --check scripts/pull-joplin.py
uvx ruff check --target-version py311 scripts/pull-joplin.py
git diff --check
```

Before a real pull, run the default dry run and inspect every destination:

```sh
just joplin-pull
just joplin-pull --no-dry-run
```

When changing link or resource handling, test at least one attachment and one
Joplin note-to-note link. Confirm that the attachment becomes a relative local
path while the note link remains unchanged. Error-path tests must also confirm
that output never includes the token.

After source files have been pulled into an Astro collection, run the normal
project gate in the devcontainer:

```sh
just ci-container
```

The Joplin API itself is not part of that gate because it belongs to the running
desktop session on the host.
