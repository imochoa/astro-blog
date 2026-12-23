#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "httpx>=0.27",
#     "rich>=13",
#     "typer>=0.12",
# ]
# ///
"""Pull selected Joplin notes into local Markdown files.

The script reads JOPLIN_TOKEN from the environment and talks to the REST API
provided by Joplin Desktop's Web Clipper service. Configure persistent note to
path mappings in joplin-notes.toml, or pass them with --note.

    ./scripts/pull-joplin.py list --search "draft title"
    ./scripts/pull-joplin.py pull
    ./scripts/pull-joplin.py pull --no-dry-run
    ./scripts/pull-joplin.py pull --note NOTE_ID=notes/example.md --no-dry-run
"""

from __future__ import annotations

import logging
import mimetypes
import os
import re
import tempfile
import tomllib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import httpx
import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

log = logging.getLogger("pull-joplin")
app = typer.Typer(add_completion=False, help=__doc__, no_args_is_help=True)
console = Console()
log_console = Console(stderr=True)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = Path("joplin-notes.toml")
DEFAULT_BASE_URL = "http://127.0.0.1:41184"
NOTE_ID_RE = re.compile(r"^[0-9a-f]{32}$", re.IGNORECASE)
JOPLIN_LINK_RE = re.compile(r":/([0-9a-f]{32})", re.IGNORECASE)


class PullError(RuntimeError):
    """An expected, user-facing pull failure."""


@dataclass(frozen=True)
class NoteTarget:
    note_id: str
    path: Path


@dataclass(frozen=True)
class PullResult:
    note_changed: bool
    resources_changed: int
    resources_unchanged: int


class JoplinApi:
    def __init__(self, base_url: str, token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(
            base_url=self.base_url,
            params={"token": token},
            timeout=httpx.Timeout(30.0),
            follow_redirects=False,
        )

    def close(self) -> None:
        self.client.close()

    def get_json(
        self, path: str, params: dict[str, str | int] | None = None
    ) -> dict[str, Any]:
        response = self._get(path, params)
        try:
            value = response.json()
        except ValueError as exc:
            raise PullError(
                f"Joplin returned invalid JSON for {path} (HTTP {response.status_code})"
            ) from exc
        if not isinstance(value, dict):
            raise PullError(f"Joplin returned an unexpected response for {path}")
        return value

    def get_bytes(self, path: str) -> bytes:
        return self._get(path).content

    def get_all(
        self, path: str, fields: tuple[str, ...], extra: dict[str, str] | None = None
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            params: dict[str, str | int] = {
                "fields": ",".join(fields),
                "limit": 100,
                "page": page,
            }
            if extra:
                params.update(extra)
            payload = self.get_json(path, params)
            page_items = payload.get("items")
            if not isinstance(page_items, list):
                raise PullError(f"Joplin returned an unexpected item list for {path}")
            items.extend(item for item in page_items if isinstance(item, dict))
            if not payload.get("has_more"):
                return items
            page += 1

    def _get(
        self, path: str, params: dict[str, str | int] | None = None
    ) -> httpx.Response:
        try:
            response = self.client.get(path, params=params)
        except httpx.RequestError as exc:
            # The exception's request URL contains the API token, so do not log it.
            raise PullError(
                f"Cannot reach Joplin at {self.base_url} while requesting {path}"
            ) from exc

        if response.is_success:
            return response

        detail = response.text.strip().replace("\n", " ")[:300]
        suffix = f": {detail}" if detail else ""
        raise PullError(
            f"Joplin returned HTTP {response.status_code} for {path}{suffix}"
        )


def _setup_logging(log_level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(message)s",
        datefmt="[%H:%M:%S]",
        handlers=[
            RichHandler(
                console=log_console,
                rich_tracebacks=True,
                show_path=False,
                markup=False,
                keywords=[],
            )
        ],
    )


def _api() -> JoplinApi:
    token = os.environ.get("JOPLIN_TOKEN", "").strip()
    if not token:
        raise PullError("JOPLIN_TOKEN is not set")
    base_url = os.environ.get("JOPLIN_BASE_URL", DEFAULT_BASE_URL).strip()
    if not base_url:
        raise PullError("JOPLIN_BASE_URL cannot be empty")
    return JoplinApi(base_url, token)


def _resolve_from_root(path: Path) -> Path:
    path = path.expanduser()
    return path.resolve() if path.is_absolute() else (REPO_ROOT / path).resolve()


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _validate_target(note_id: str, path_value: str, source: str) -> NoteTarget:
    note_id = note_id.strip().lower()
    if not NOTE_ID_RE.fullmatch(note_id):
        raise PullError(f"Invalid Joplin note ID in {source}: {note_id!r}")

    path_value = path_value.strip()
    if not path_value:
        raise PullError(f"Missing output path in {source}")
    path = _resolve_from_root(Path(path_value))
    if path.suffix.lower() not in {".md", ".mdx"}:
        raise PullError(
            f"Output path must end in .md or .mdx in {source}: {path_value}"
        )
    return NoteTarget(note_id=note_id, path=path)


def _load_targets(config_path: Path, specs: list[str]) -> list[NoteTarget]:
    targets: list[NoteTarget] = []
    config_path = _resolve_from_root(config_path)

    if config_path.exists():
        try:
            data = tomllib.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise PullError(f"Cannot read {_display_path(config_path)}: {exc}") from exc

        entries = data.get("notes", [])
        if not isinstance(entries, list):
            raise PullError(
                f"'notes' must be an array of tables in {_display_path(config_path)}"
            )
        for index, entry in enumerate(entries, start=1):
            source = f"{_display_path(config_path)} notes entry {index}"
            if not isinstance(entry, dict):
                raise PullError(f"Invalid {source}")
            note_id = entry.get("id")
            path_value = entry.get("path")
            if not isinstance(note_id, str) or not isinstance(path_value, str):
                raise PullError(f"{source} requires string 'id' and 'path' values")
            targets.append(_validate_target(note_id, path_value, source))
    elif not specs:
        raise PullError(f"Config file not found: {_display_path(config_path)}")

    for spec in specs:
        if "=" not in spec:
            raise PullError(
                f"Invalid --note value {spec!r}; expected NOTE_ID=OUTPUT_PATH"
            )
        note_id, path_value = spec.split("=", 1)
        targets.append(_validate_target(note_id, path_value, "--note"))

    if not targets:
        raise PullError(
            "No notes configured; add [[notes]] entries to joplin-notes.toml "
            "or pass --note NOTE_ID=OUTPUT_PATH"
        )

    seen_paths: dict[Path, str] = {}
    for target in targets:
        previous = seen_paths.get(target.path)
        if previous:
            raise PullError(
                f"Notes {previous} and {target.note_id} use the same output path: "
                f"{_display_path(target.path)}"
            )
        seen_paths[target.path] = target.note_id
    return targets


def _resource_suffix(resource: dict[str, Any]) -> str:
    extension = str(resource.get("file_extension") or "").strip().lstrip(".")
    if not extension:
        extension = Path(str(resource.get("filename") or "")).suffix.lstrip(".")
    if not extension:
        extension = (
            mimetypes.guess_extension(str(resource.get("mime") or "")) or ""
        ).lstrip(".")
    if extension and re.fullmatch(r"[A-Za-z0-9]{1,12}", extension):
        return f".{extension.lower()}"
    return ""


def _atomic_write(path: Path, content: bytes) -> bool:
    if path.exists() and path.read_bytes() == content:
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary_path = Path(handle.name)
            handle.write(content)
        os.replace(temporary_path, path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
    return True


def _pull_note(
    api: JoplinApi, target: NoteTarget, include_resources: bool, dry_run: bool
) -> PullResult:
    note = api.get_json(
        f"/notes/{target.note_id}",
        {"fields": "id,title,body,user_created_time,user_updated_time"},
    )
    title = str(note.get("title") or target.note_id)
    body = note.get("body")
    if not isinstance(body, str):
        raise PullError(f"Note {target.note_id} has no Markdown body")

    resource_payloads: dict[Path, bytes] = {}
    resource_count = 0
    referenced_ids = {match.lower() for match in JOPLIN_LINK_RE.findall(body)}

    if include_resources and referenced_ids:
        resources = api.get_all(
            f"/notes/{target.note_id}/resources",
            ("id", "title", "filename", "file_extension", "mime"),
        )
        resources_by_id = {
            str(resource.get("id", "")).lower(): resource for resource in resources
        }
        assets_dir = target.path.with_suffix(".assets")
        resource_links: dict[str, str] = {}

        for resource_id in sorted(referenced_ids & resources_by_id.keys()):
            resource = resources_by_id[resource_id]
            resource_path = assets_dir / f"{resource_id}{_resource_suffix(resource)}"
            relative_path = resource_path.relative_to(target.path.parent).as_posix()
            resource_links[resource_id] = relative_path
            resource_count += 1
            if not dry_run:
                resource_payloads[resource_path] = api.get_bytes(
                    f"/resources/{resource_id}/file"
                )

        body = JOPLIN_LINK_RE.sub(
            lambda match: resource_links.get(match.group(1).lower(), match.group(0)),
            body,
        )

        unresolved = referenced_ids - resources_by_id.keys()
        if unresolved:
            log.warning(
                "%s contains %d Joplin note link(s) that were not rewritten",
                title,
                len(unresolved),
            )

    if not body.endswith("\n"):
        body += "\n"
    note_content = body.encode("utf-8")

    if dry_run:
        action = "update" if target.path.exists() else "create"
        log.info(
            "WOULD %s %s from %s (%d resource(s))",
            action,
            _display_path(target.path),
            title,
            resource_count,
        )
        return PullResult(False, 0, 0)

    resources_changed = 0
    resources_unchanged = 0
    for resource_path, content in resource_payloads.items():
        if _atomic_write(resource_path, content):
            resources_changed += 1
        else:
            resources_unchanged += 1

    note_changed = _atomic_write(target.path, note_content)
    log.info(
        "%s %s from %s (%d resource(s) written, %d unchanged)",
        "Updated" if note_changed else "Unchanged",
        _display_path(target.path),
        title,
        resources_changed,
        resources_unchanged,
    )
    return PullResult(note_changed, resources_changed, resources_unchanged)


def _format_time(value: Any) -> str:
    if not isinstance(value, (int, float)) or not value:
        return ""
    return datetime.fromtimestamp(value / 1000).astimezone().strftime("%Y-%m-%d %H:%M")


@app.command("list")
def list_notes(
    search: Annotated[
        str | None,
        typer.Option("--search", "-s", help="Case-insensitive title filter."),
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="Maximum notes to display.")
    ] = 50,
    log_level: Annotated[
        str, typer.Option("--log-level", help="Python logging level.")
    ] = "INFO",
) -> None:
    """List note IDs and titles so they can be added to the pull config."""
    _setup_logging(log_level)
    api: JoplinApi | None = None
    try:
        api = _api()
        notes = api.get_all(
            "/notes",
            ("id", "title", "user_updated_time"),
            {"order_by": "user_updated_time", "order_dir": "DESC"},
        )
    except PullError as exc:
        log.error("%s", exc)
        raise typer.Exit(code=1) from exc
    finally:
        if api:
            api.close()

    if search:
        needle = search.casefold()
        notes = [
            note for note in notes if needle in str(note.get("title", "")).casefold()
        ]
    notes = notes[:limit]

    table = Table(title=f"Joplin notes ({len(notes)} shown)")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Updated", no_wrap=True)
    table.add_column("Title")
    for note in notes:
        table.add_row(
            str(note.get("id", "")),
            _format_time(note.get("user_updated_time")),
            str(note.get("title", "")),
        )
    console.print(table)


@app.command()
def pull(
    note: Annotated[
        list[str] | None,
        typer.Option(
            "--note",
            "-n",
            help="Extra NOTE_ID=OUTPUT_PATH mapping; may be repeated.",
        ),
    ] = None,
    config: Annotated[
        Path,
        typer.Option(
            "--config",
            "-c",
            help="TOML file containing note mappings; relative to repository root.",
        ),
    ] = DEFAULT_CONFIG,
    resources: Annotated[
        bool,
        typer.Option(
            "--resources/--no-resources",
            help="Download attached resources and rewrite their Joplin links.",
        ),
    ] = True,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run/--no-dry-run",
            help="Show what would be pulled without writing files. Default: on.",
        ),
    ] = True,
    log_level: Annotated[
        str, typer.Option("--log-level", help="Python logging level.")
    ] = "INFO",
) -> None:
    """Pull configured notes. The default dry run does not write files."""
    _setup_logging(log_level)
    try:
        targets = _load_targets(config, note or [])
        api = _api()
    except PullError as exc:
        log.error("%s", exc)
        raise typer.Exit(code=1) from exc

    succeeded = 0
    failed = 0
    notes_changed = 0
    resources_changed = 0
    try:
        for target in targets:
            try:
                result = _pull_note(api, target, resources, dry_run)
                succeeded += 1
                notes_changed += int(result.note_changed)
                resources_changed += result.resources_changed
            except PullError as exc:
                failed += 1
                log.error("Failed to pull %s: %s", target.note_id, exc)
    finally:
        api.close()

    if dry_run:
        log.info("Dry run complete: %d note(s) inspected, %d failed", succeeded, failed)
    else:
        log.info(
            "Pull complete: %d note(s), %d note file(s) changed, "
            "%d resource file(s) changed, %d failed",
            succeeded,
            notes_changed,
            resources_changed,
            failed,
        )
    if failed:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
