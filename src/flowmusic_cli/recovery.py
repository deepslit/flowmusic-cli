import hashlib
import json
import re
import sqlite3
from pathlib import Path

from .auth import Row
from .errors import Problem, invalid
from .jobs import Job
from .media import MAX, safe_path


def request_key(kind: str, p: Row) -> tuple[str, str]:
    ignore = {"max_credits", "request_id", "sandbox", "request"}
    data = {k: v for k, v in p.items() if k not in ignore and not k.startswith("explicit_")}
    if ref := p.get("ref"):
        if not ref.is_file() or ref.stat().st_size > MAX:
            raise invalid("Invalid reference file.")
        with ref.open("rb") as stream:
            data["ref"] = hashlib.file_digest(stream, "sha256").hexdigest()
    raw = json.dumps([kind, data], sort_keys=True, default=str).encode()
    digest = hashlib.sha256(raw).hexdigest()
    if "request_id" not in p:
        return "auto-" + digest, digest
    key = p["request_id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", key):
        raise invalid("Use 1-128 letters, digits, underscores or hyphens for request ID.")
    return "id-" + hashlib.sha256(key.encode()).hexdigest(), digest


def remember(p: Row) -> Row:
    return {
        k: str(p[k]) if isinstance(p[k], Path) else p[k]
        for k in ("format", "out_dir", "out_file", "trim", "duration")
        if k in p
    }


def restore(old: Row, p: Row) -> None:
    p["original_kind"] = old["kind"]
    saved = old["info"].get("delivery", {})
    for key in ("format", "trim", "duration"):
        if key in saved:
            if key == "format" and p["explicit_format"] and p[key] != saved[key]:
                raise invalid("Resume with the original format.")
            p[key] = saved[key]
    if "out_file" in p or p["explicit_dir"]:
        return
    key = "out_file" if "out_file" in saved else "out_dir"
    if key not in saved:
        return
    path = Path(saved[key])
    root = p.get("sandbox")
    if root:
        if not path.is_relative_to(root):
            raise invalid("Cannot resume outside media directory.")
        if path != root:
            path = safe_path(str(path.relative_to(root)), root)
    p[key] = path


def history_failure(job: Job, error: Problem) -> None:
    status = "FAILED"
    if job.submitted:
        status = "PARTIAL" if job.info.get("clip_id") or job.info.get("stems") else "UNKNOWN"
    try:
        job.store.record(job.key, status, job.info)
    except (OSError, sqlite3.Error):
        error.remediation_hint = "Check local files and billing. Could not save operation state."
