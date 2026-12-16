"""Plan and run a group of independent scores under a single ledger and spending target."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field

from .api import Api
from .auth import Row
from .compose import text_file
from .errors import invalid
from .lease import lease
from .manifest import Manifest, Strict, load_manifest, local, manifest_path
from .media import available, safe_path
from .score import Entry, deliver, entries, export, summary
from .service import problem
from .sound import binary, inspect


class Campaign(Strict):
    projects: list[str] = Field(min_length=1, max_length=30)


@dataclass
class Edit:
    doc: Manifest
    tracks: list[Entry]
    voice: Path | None
    wav: Path
    timeline: Path

    def describe(self) -> Row:
        return summary(self.doc, self.tracks, False) | {"destination": str(self.wav)}

    def render(self, check_only: bool = False) -> Row:
        return export(
            self.doc,
            self.tracks,
            self.voice,
            self.wav,
            self.timeline,
            self.describe(),
            check_only=check_only,
        )


def plan(api: Api, p: Row, root: Path | None) -> list[Edit]:
    file = manifest_path(p["file"], root)
    try:
        projects = Campaign.model_validate(tomllib.loads(text_file(file))).projects
    except (UnicodeError, tomllib.TOMLDecodeError):
        raise invalid("Invalid campaign TOML.") from None
    base = safe_path(p["out_dir"], root) if "out_dir" in p else root or api.cfg.output
    if base.exists() and not base.is_dir():
        raise invalid("Expected a campaign output directory.")
    names: set[str] = set()
    edits: list[Edit] = []
    for name in projects:
        child = local(name, file.parent, root)
        if child.suffix.lower() != ".toml":
            raise invalid("Expected TOML project paths.")
        doc = load_manifest(child, False)
        key = doc.project.name
        if key.lower() in names:
            raise invalid("Each campaign project needs a distinct name.")
        names.add(key.lower())
        folder = local(key, base, root)
        if folder.exists() and not folder.is_dir():
            raise invalid("Invalid project directory.")
        tracks = entries(api, doc, folder, child.parent, root)
        voice = local(doc.project.voice, child.parent, root) if doc.project.voice else None
        if voice and inspect(voice)["duration"] > doc.project.seconds:
            raise invalid("Voice exceeds project length.")
        wav = local(key + "-mix.wav", folder, root)
        side = local(key + "-timeline.json", folder, root)
        if any(t.path == wav for t in tracks):
            raise invalid("Track collides with mix.")
        item = Edit(doc, tracks, voice, wav, side)
        if wav.exists() or side.exists():
            if any(t.action in {"generate", "resume"} for t in tracks):
                raise invalid("Mix already exists before tracks are ready.")
            # Only check existing output in preflight. Never render on dry-run.
            item.render(check_only=True)
        edits.append(item)
    return edits


def execute(api: Api, p: Row, root: Path | None) -> Row:
    edits = plan(api, p, root)
    tracks = [item for edit in edits for item in edit.tracks]
    remaining = sum(t.action == "generate" for t in tracks) * 5
    reserved = sum(t.spent for t in tracks) / 12
    result: Row = {
        "estimated_new_credits": remaining,
        "estimated_total_credits": remaining + reserved,
        "prior_or_reserved_credits": reserved,
        "projects": [e.describe() for e in edits],
    }
    if p["dry_run"]:
        return result | {"dry_run": True}
    binary()
    if remaining and p.get("max_credits", 0) < remaining + reserved:
        raise invalid("Campaign estimate exceeds the supplied total budget.")
    try:
        for edit in edits:
            if not edit.wav.exists():
                available(edit.wav)
                available(edit.timeline)
        if any(t.action in {"generate", "resume"} for t in tracks):
            deliver(api, tracks, p, root, result)
        result["projects"] = [e.render() for e in edits]
        return result
    except Exception as exc:
        err = problem(exc)
        if result.get("last_operation") and (err.charged == "no" or not err.operation):
            err.operation = result["last_operation"]
            err.charged = "maybe"
            err.next_action = "reconcile"
            err.retryable = False
            err.remediation_hint = "Review delivered tracks and preview this campaign again."
        raise err from None


def campaign(api: Api, p: Row, root: Path | None) -> Row:
    if p["dry_run"]:
        return execute(api, p, root)
    with lease(api.cfg.directory / "operation.lock", timeout=1):
        return execute(api, p, root)
