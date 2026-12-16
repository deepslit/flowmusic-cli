"""Use the single-request ledger for every generated asset in a video project."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .api import Api
from .auth import Row
from .delivery import package
from .errors import Problem, invalid
from .lease import lease
from .library import resolve
from .manifest import (
    Manifest,
    Track,
    load_manifest,
    local,
    manifest_path,
    save_new,
    template,
    variations,
)
from .media import available, safe_path
from .presets import STYLES
from .preview import preview
from .recovery import request_key
from .service import Service, prepare, problem
from .sound import binary, inspect, mix
from .store import Store, digest


@dataclass
class Entry:
    track: Track
    path: Path
    params: Row
    prior: Row | None = None

    @property
    def action(self) -> str:
        if not self.params:
            return "local"
        if not self.prior:
            return "generate"
        if self.prior["status"] != "DONE" or self.prior["info"].get("settlement_pending"):
            return "resume"
        return "reuse"

    @property
    def spent(self) -> float:
        if not self.prior:
            return 0
        if self.prior["tokens_after"] is None:
            return float(self.prior["info"].get("confirmed_tokens", 60))
        return max(0.0, float(self.prior["tokens_before"] - self.prior["tokens_after"]))

    def describe(self) -> Row:
        return {
            "track": self.track.id,
            "path": str(self.path),
            "action": self.action,
            "operation": self.prior["id"] if self.prior else None,
            "estimated_new_credits": 5 if self.action == "generate" else 0,
        }


def entries(api: Api, doc: Manifest, folder: Path, parent: Path, root: Path | None) -> list[Entry]:
    result: list[Entry] = []
    db = None
    for t in doc.tracks:
        if t.source or t.asset:
            source = (
                resolve(api.cfg.directory, t.asset, root)
                if t.asset
                else local(t.source or "", parent, root)
            )
            inspect(source)
            result.append(Entry(t, source, {}))
            continue
        path = local(t.id + ".wav", folder, root)
        target = path.relative_to(root) if root else path
        name = doc.project.name
        rid = hashlib.sha256(json.dumps([name, t.id]).encode()).hexdigest()
        args: Row = {
            "prompt": t.prompt,
            "instrumental": True,
            "duration": t.duration,
            "bpm": t.bpm,
            "title": name + "-" + t.id,
            "format": "wav",
            "out_file": str(target),
            "model": "lyria4",
            "provider": "flowmusic",
            "request_id": "score-" + rid,
            "public": False,
            "trim": False,
            "max_credits": 5,
        }
        prepare(api, "generate", args, root)
        if db is None and (api.cfg.directory / "catalog.sqlite").exists():
            db = Store(api.cfg.directory, readonly=True)
        prior = db.previous(request_key("generate", args)) if db else None
        entry = Entry(t, path, args, prior)
        if entry.action == "reuse":
            if not prior or str(path) not in prior["files"]:
                raise invalid("Missing delivery record. Reconcile before proceeding.")
            if db:
                db.verify(prior["id"], path)
            inspect(path)
        elif entry.action == "generate" and (path.exists() or path.is_symlink()):
            raise invalid("Untracked output exists. Use source to reuse an existing file.")
        result.append(entry)
    return result


def summary(doc: Manifest, items: list[Entry], batch: bool) -> Row:
    new = sum(t.action == "generate" for t in items) * 5
    reserved = sum(t.spent for t in items) / 12
    return {
        "project": doc.project.name,
        "seconds": doc.project.seconds,
        "tracks": [t.describe() for t in items],
        "estimated_new_credits": new,
        "prior_or_reserved_credits": reserved,
        "estimated_total_credits": new + reserved,
        "cues": [] if batch else doc.timeline(),
        "beat_source": "target BPM, not detected",
    }


def deliver(api: Api, items: list[Entry], p: Row, root: Path | None, report: Row) -> None:
    cap = p.get("max_credits", 0) * 12
    pending = [t for t in items if t.action == "resume"]
    new = [t for t in items if t.action == "generate"]
    if pending and not p.get("resume"):
        raise Problem(
            "incomplete",
            "Review the operation, then use --resume.",
            operation=(pending[0].prior or {})["id"],
        )
    if new and cap < report["estimated_total_credits"] * 12:
        raise invalid("Provide --max-credits covering the total project estimate.")
    for entry in new:
        available(entry.path)
    service = Service(api)
    for entry in pending + new:
        if entry.prior:
            op = entry.prior["id"]
            args: Row = {"operation": op}
            prepare(api, "data_resume", args, root)
            service.process("data_resume", args)
        else:
            if unsettled := service.store.unsettled():
                raise Problem(
                    "pending",
                    "Reconcile the pending balance before the next track.",
                    operation=unsettled,
                )
            remaining = cap - sum(t.spent for t in items)
            if remaining < 60:
                raise invalid("Project budget reached.")
            entry.params["max_credits"] = 5
            op = service.process("generate", entry.params)["operation"]
        report["last_operation"] = op
        entry.prior = service.store.find(op)
        if entry.action == "resume":
            raise Problem("pending", "Settlement pending. Stop and reconcile.", operation=op)
        if cap and sum(t.spent for t in items) > cap:
            raise Problem("budget", "Observed project cost exceeds budget.", operation=op)
        if entry.spent > 60:
            raise Problem("budget", "Cost above estimate. Review before continuing.", operation=op)
        inspect(entry.path)
    report["tracks"] = [t.describe() for t in items]
    report["project_confirmed_tokens"] = sum(
        t.spent for t in items if t.prior and "confirmed_tokens" in t.prior["info"]
    )
    report["project_observed_tokens"] = sum(
        t.spent for t in items if t.prior and t.prior["tokens_after"] is not None
    )


def export(
    doc: Manifest,
    items: list[Entry],
    voice: Path | None,
    wav: Path,
    sidecar: Path,
    report: Row,
    *,
    check_only: bool = False,
) -> Row:
    files = {t.track.id: t.path for t in items}
    fingerprint = hashlib.sha256(
        json.dumps(
            [
                doc.model_dump(),
                [digest(path) for path in files.values()],
                digest(voice) if voice else None,
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    if wav.exists() or sidecar.exists():
        if wav.is_file() and sidecar.is_file() and sidecar.stat().st_size < 1024 * 1024:
            old = json.loads(sidecar.read_bytes())
            if old.get("fingerprint") == fingerprint and old.get("wav_sha256") == digest(wav):
                return report | {
                    "audio": inspect(wav) | {"path": str(wav), "rate": 48000, "channels": 2},
                    "ducking": bool(voice),
                    "reused_mix": True,
                    "timeline": str(sidecar),
                }
        raise invalid("Different mix already exists. Choose another output directory.")
    if check_only:
        raise invalid("Expected an existing mix.")
    result = mix(doc, files, voice, wav)
    metadata = {
        "project": doc.project.name,
        "seconds": doc.project.seconds,
        "fingerprint": fingerprint,
        "wav_sha256": digest(wav),
        "cues": doc.timeline(),
        "beat_source": report["beat_source"],
        "ducking": bool(voice),
    }
    save_new(sidecar, json.dumps(metadata, ensure_ascii=False, indent=2).encode())
    return report | {"audio": result, "timeline": str(sidecar), "ducking": bool(voice)}


def produce(api: Api, kind: str, p: Row, root: Path | None, file: Path, doc: Manifest) -> Row:
    batch = kind == "batch_run"
    name = doc.project.name
    folder = (
        safe_path(p["out_dir"], root)
        if "out_dir" in p
        else local(name, root or api.cfg.output, root)
    )
    if folder.exists() and not folder.is_dir():
        raise invalid("Expected output directory.")
    if p.get("music_only"):
        doc = doc.model_copy(deep=True)
        doc.project.voice = None
        name += "-music"
    if "version" in p:
        if not re.fullmatch("[a-zA-Z0-9_-]{1,32}", p["version"]):
            raise invalid("Use a short version label with letters, digits, - or _.")
        name += "-" + p["version"]
    cuts = variations(doc, p["lengths"]) if kind in {"score_cuts", "score_pack"} else []
    voice = None
    if doc.project.voice and not batch:
        voice = local(doc.project.voice, file.parent, root)
        shortest = min((c.project.seconds for c in cuts), default=doc.project.seconds)
        if inspect(voice)["duration"] > shortest:
            raise invalid("Voice is longer than the video. Adjust the edit first.")
    items = entries(api, doc, folder, file.parent, root)
    report = summary(doc, items, batch)
    wav = local(name + "-mix.wav", folder, root)
    sidecar = local(name + "-timeline.json", folder, root)
    if not batch and any(t.path == wav for t in items):
        raise invalid("Mix destination collides with a track.")
    if p.get("dry_run"):
        return report | {"dry_run": True}
    if not batch:
        binary()
    todo = any(t.action in {"generate", "resume"} for t in items)
    if todo:
        if kind in {"score_export", "score_cuts", "score_pack"}:
            raise invalid("Offline export needs existing settled audio.")
        if not batch:
            available(wav)
            available(sidecar)
    try:
        if todo:
            deliver(api, items, p, root, report)
        if batch:
            return report
        if cuts:
            outputs: list[Row] = []
            for cut in cuts:
                base = f"{name}-{cut.project.seconds}s"
                out = local(base + "-mix.wav", folder, root)
                info = local(base + "-timeline.json", folder, root)
                outputs.append(export(cut, items, voice, out, info, summary(cut, items, False)))
            page = local(
                name + "-" + "-".join(str(c.project.seconds) for c in cuts) + ".html", folder, root
            )
            label = STYLES[doc.project.style].name + " · " + name
            bundle: Row = {
                "cuts": outputs,
                "estimated_new_credits": 0,
                "preview": preview(page, label, outputs),
            }
            if kind == "score_pack":
                bundle.update(package(bundle, safe_path(p["out_file"], root)))
            return bundle
        return export(doc, items, voice, wav, sidecar, report)
    except Exception as exc:
        err = problem(exc)
        if report.get("last_operation") and (err.charged == "no" or not err.operation):
            err.operation = report["last_operation"]
            err.charged = "maybe"
            err.next_action = "reconcile"
            err.retryable = False
            err.remediation_hint = "Check the delivered tracks before continuing this project."
        raise err from None


def dispatch(api: Api, kind: str, p: Row, root: Path | None) -> Row:
    if kind == "score_styles":
        return {"styles": [{"style": k, **v._asdict()} for k, v in STYLES.items()]}
    if kind == "score_pack":
        zip_path = safe_path(p["out_file"], root)
        if zip_path.suffix.lower() != ".zip" or zip_path.exists():
            raise invalid("Use a new .zip output path.")
    file = manifest_path(p["file"], root)
    if kind == "score_template":
        name = file.stem
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name):
            name = "short-" + hashlib.sha256(name.encode()).hexdigest()[:12]
        p.setdefault("name", name)
        for key in ("source", "voice"):
            if key in p:
                local(p[key], file.parent, root)
        if "asset" in p:
            resolve(api.cfg.directory, p["asset"], root)
        raw = template(p)
        save_new(file, raw.encode())
        return {"manifest": str(file), "style": p["style"], "seconds": p["seconds"]}
    doc = load_manifest(file, kind == "batch_run")
    if (
        not p.get("dry_run")
        and kind in {"score_run", "batch_run"}
        and any(t.prompt for t in doc.tracks)
    ):
        with lease(api.cfg.directory / "operation.lock", timeout=1):
            return produce(api, kind, p, root, file, doc)
    return produce(api, kind, p, root, file, doc)
