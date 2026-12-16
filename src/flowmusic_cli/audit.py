"""Read-only audits, explicit ledger confirmations and download-only repairs."""

import json
from pathlib import Path
from uuid import uuid4

from .api import Api, identifier
from .auth import Row
from .errors import Problem, invalid
from .jobs import STEMS
from .lease import lease
from .media import MAX, audio_info, download, safe_path
from .no_replace_rename import publish
from .store import Store, digest


def checked(path: Path, root: Path | None) -> Path:
    if not path.is_absolute():
        raise invalid("Expected an absolute catalog path.")
    if root:
        if not path.is_relative_to(root):
            raise invalid("Outside the media directory.")
        return safe_path(str(path.relative_to(root)), root)
    return safe_path(str(path))


def state(path: Path, checksum: str | None, root: Path | None) -> str:
    try:
        path = checked(path, root)
    except Problem:
        return "outside_root"
    try:
        if not path.exists():
            return "missing"
        audio_info(path)
        if not checksum:
            return "no_checksum"
        return "ok" if digest(path) == checksum else "changed"
    except Exception:
        return "unreadable"


def audit(directory: Path, kind: str, p: Row, root: Path | None) -> Row:
    if kind == "data_reconcile":
        if root:
            raise invalid("Local CLI only.")
        with lease(directory / "operation.lock", timeout=1):
            return confirm(Store(directory), identifier(p["operation"]), p["confirmed_tokens"])
    store = Store(directory)
    rows = store.rows(p["limit"])
    with store.open() as db:
        files = db.execute(
            """SELECT f.*, c.digest FROM local_files f LEFT JOIN checksums c
            USING(op,path) WHERE f.op IN
            (SELECT id FROM operations ORDER BY rowid DESC LIMIT ?)""",
            (p["limit"],),
        ).fetchall()
    checks: list[Row] = []
    for item in files:
        status = state(Path(item["path"]), item["digest"], root)
        checks.append(
            {
                "operation": item["op"],
                "status": status,
                "path": None if status == "outside_root" else item["path"],
            }
        )
    todo = [
        {
            "operation": r["id"],
            "status": r["status"],
            "kind": r["kind"],
            "pending": bool(r["info"].get("settlement_pending")),
        }
        for r in rows
        if r["status"] not in {"DONE", "FAILED"} or r["info"].get("settlement_pending")
    ]
    return {
        "scanned": len(rows),
        "unresolved": todo,
        "deliveries": checks,
        "needs_attention": bool(todo or any(x["status"] != "ok" for x in checks)),
    }


def confirm(store: Store, key: str, amount: int) -> Row:
    row = store.find(key)
    if not (
        row["status"] != "FAILED"
        and "confirmed_tokens" not in row["info"]
        and row["tokens_before"] is not None
        and row["tokens_after"] is None
    ):
        raise invalid("Only unresolved Flow Music charges can be confirmed.")
    info = row["info"] | {
        "settlement_pending": False,
        "confirmed_tokens": amount,
        "settlement_source": "manual",
    }
    with store.open() as db:
        db.execute("UPDATE operations SET info=? WHERE id=?", (json.dumps(info), key))
    return {"operation": key, "confirmed_tokens": amount, "settlement_source": "manual"}


def repair(api: Api, key: str, root: Path | None) -> Row:
    store = Store(api.cfg.directory)
    record = store.find(identifier(key))
    info = record["info"]
    if record["status"] != "DONE" or info.get("provider") == "gemini" or not record["files"]:
        raise invalid("Use data resume for unfinished jobs. A completed Flow delivery is required.")
    with store.open() as db:
        rows = db.execute(
            """SELECT f.*,c.digest FROM local_files f
            LEFT JOIN checksums c USING(op,path) WHERE op=?""",
            (key,),
        ).fetchall()
    targets = [(checked(Path(r["path"]), root), r) for r in rows]
    for path, row in targets:
        if state(path, row["digest"], root) not in ("missing", "ok", "no_checksum"):
            raise invalid("Existing delivery changed. Repair only restores missing files.")
    repaired: list[str] = []
    saved = info.get("delivery", {})
    trim = saved.get("duration") if saved.get("trim") else None
    for path, row in targets:
        if path.exists():
            continue
        if path.suffix not in {".wav", ".m4a"}:
            raise invalid("Unexpected output extension.")
        temporary = path.with_name(uuid4().hex + path.suffix)
        try:
            item = api.clip(row["asset_id"])
            download(api, item, path.suffix[1:], temporary, trim, stem=info.get("tool") == STEMS)
            if (
                temporary.stat().st_size > MAX
                or row["digest"]
                and digest(temporary) != row["digest"]
            ):
                raise invalid("Replacement differs from original. Download separately to review.")
            publish(temporary, path)
            store.asset(key, row["asset_id"], path)
            repaired.append(str(path))
        finally:
            temporary.unlink(missing_ok=True)
    return {"operation": key, "repaired": repaired, "resubmitted": False}
