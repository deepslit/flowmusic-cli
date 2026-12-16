import time
from pathlib import Path

import httpx

from .api import MODELS, Api, identifier
from .audit import checked
from .auth import Row
from .compose import check_output, compose, save_plan, validate
from .errors import Problem, invalid
from .gemini import render as render_gemini
from .jobs import PLAN, STEMS, Job, model_info
from .media import audio_info, destinations, download, safe_path
from .recovery import history_failure, remember, request_key, restore
from .store import Store


def problem(exc: Exception) -> Problem:
    if isinstance(exc, Problem):
        return exc
    if isinstance(exc, httpx.HTTPError):
        return Problem("network", "Connection failed.", "transport")
    if isinstance(exc, FileExistsError):
        return invalid("Target already exists.")
    if isinstance(exc, OSError):
        return Problem("filesystem", "Check file paths and permissions.")
    return Problem("protocol", "Unexpected data or failure. Check the operation record.")


def clip_summary(item: Row) -> Row:
    operation: Row = item.get("operation") or {}
    return {
        k: item.get(k)
        for k in (
            "id",
            "title",
            "op_type",
            "duration",
            "privacy",
            "allow_public_use",
            "song_plan_id",
            "created_at",
        )
    } | {"conversation_id": operation.get("conversation_id")}


def deliver(job: Job, item: Row, p: Row, base: Path) -> list[Row]:
    files: list[Row] = []
    clip = identifier(item["id"])
    job.store.asset(job.key, clip)
    for fmt, target in destinations(base, p["format"]).items():
        trim = p.get("duration") if p.get("trim") else None
        if str(target) in p.get("saved_files", []) and target.exists():
            job.store.verify(job.key, target)
            files.append({"path": str(target), "clip_id": clip, "duration": audio_info(target)[0]})
            continue
        files.append(download(job.api, item, fmt, target, trim, stem=job.info.get("tool") == STEMS))
        job.store.asset(job.key, clip, target)
    return files


def output(job: Job, p: Row) -> Row:
    first = job.wait()
    items = {identifier(first["id"]): first}
    if job.info.get("clip_id_b") or job.info.get("operation_id_b"):
        other = job.wait(alternate=True)
        items[identifier(other["id"])] = other
    for key in job.info.get("output_clips", []):
        if key not in items:
            items[key] = job.ready(identifier(key), time.monotonic() + job.api.limit)
    if not job.info.get("public"):
        for clip, item in items.items():
            if item.get("allow_public_use") is not False:
                items[clip] = job.api.privacy(clip, False)
        job.checkpoint(remix_disabled=True)
    files: list[Row] = []
    for i, (clip, item) in enumerate(items.items()):
        base = p.get("out_file") or p["out_dir"] / clip
        if i and p.get("out_file"):
            base = base.with_name(base.stem + f"-alt{i + 1}" + base.suffix)
        files.extend(deliver(job, item, p, base))
    clips = [clip_summary(item) for item in items.values()]
    return {"clip": clips[0], "alternates": clips[1:], "files": files}


def split(job: Job, p: Row) -> Row:
    if not job.info.get("stems"):
        raise Problem("missing", "No stems returned.", "stream")
    files: list[Row] = []
    for name, clip in job.info["stems"].items():
        item = job.api.clip(clip)
        if item.get("allow_public_use") is not False:
            item = job.api.privacy(clip, False)
        base = p["out_dir"] / (identifier(name) + "-" + identifier(clip))
        files.extend(deliver(job, item, p, base))
    return {"stems": job.info["stems"], "files": files}


def recovered(job: Job, p: Row) -> Row | None:
    if not job.info.get("clip_id") or not (
        job.info.get("public") or job.info.get("remix_disabled")
    ):
        return None
    if any(job.info.get(k) for k in ("clip_id_b", "output_clips", "operation_id_b")):
        return None
    paths = [Path(s) for s in job.store.find(job.key)["files"]]
    expected = {".wav", ".m4a"} if p["format"] == "both" else {"." + p["format"]}
    if not expected.issubset({file.suffix for file in paths}):
        return None
    for path in paths:
        checked(path, p.get("sandbox"))
        if not path.exists():
            return None
        job.store.verify(job.key, path)
        audio_info(path)
    return {"existing_files": [str(path) for path in paths], "clip_id": job.info["clip_id"]}


def resume(job: Job, p: Row) -> Row:
    job.submitted = True
    if not job.info.get("job_id"):
        raise Problem("unknown", "No job ID. Reconcile in Flow Music.", "stream")
    if job.info.get("tool") == PLAN:
        if p.get("original_kind") != "plan":
            raise Problem(
                "plan_only", "Only planning was submitted. No render was submitted.", "stream"
            )
        return save_plan(job.follow(), job, p.get("out_file"))
    if job.info.get("tool") == STEMS:
        if not job.info.get("stems"):
            job.follow()
        return split(job, p)
    if not (job.info.get("clip_id") or job.info.get("operation_id")):
        job.follow()
    return recovered(job, p) or output(job, p)


def settle(job: Job, estimate: int) -> float:
    after = float(job.api.credits()["tokens_remaining"])
    for _ in range(4):
        if not estimate or job.info["starting_tokens"] - after >= estimate:
            break
        time.sleep(2)
        after = float(job.api.credits()["tokens_remaining"])
    return after


class Service:
    def __init__(self, api: Api):
        self.api = api
        self.store = Store(api.cfg.directory)

    def recover(self, p: Row) -> Row:
        kind = "data_resume"
        old = self.store.find(p["operation"])
        if old["status"] == "DONE":
            if old["info"].get("settlement_pending"):
                pending = Job(self.api, self.store, old["id"], old["info"])
                snapshot: Row = {}
                estimate = {"plan": 0, "stems": 10}.get(old["kind"], 60)
                try:
                    after = record_balance(pending, snapshot, estimate)
                    self.store.record(pending.key, "DONE", pending.info, after)
                    return self.store.find(pending.key) | snapshot
                except Exception as exc:
                    err = problem(exc)
                    err.operation = pending.key
                    err.charged = "maybe"
                    err.retryable = False
                    err.next_action = "reconcile"
                    raise err from None
            return old
        restore(old, p)
        p["saved_files"] = old["files"]
        job = Job(self.api, self.store, old["id"], old["info"])
        if old["info"].get("provider") == "gemini":
            raise invalid("Check the Gemini API history for this operation.")
        if old["kind"] == "clips_download":
            raise invalid("Use clips download to retry a download.")
        return self.execute(job, kind, p, {}, {"plan": 0, "stems": 10}.get(old["kind"], 60))

    def process(self, kind: str, p: Row) -> Row:
        if kind == "data_resume":
            return self.recover(p)
        if kind == "clips_download":
            check_output(kind, p)
            item = self.api.clip(p["clip"])
            job = Job(self.api, self.store, self.store.start(kind, None), {})
            return self.execute(job, kind, p, item, 0)
        p["request"] = request_key(kind, p)
        prior = self.store.previous(p["request"])
        if prior:
            if prior["status"] != "DONE":
                raise Problem(
                    "incomplete",
                    "Existing request. Use data resume or reconcile.",
                    operation=prior["id"],
                )
            for file in prior["files"]:
                path = Path(file)
                try:
                    checked(path, p.get("sandbox"))
                    audio_info(path)
                    self.store.verify(prior["id"], path)
                except Exception:
                    raise Problem(
                        "delivery",
                        "Verify prior delivery with data audit. Use data repair for missing files.",
                        operation=prior["id"],
                    ) from None
            return prior | {
                "operation": prior["id"],
                "reused": True,
                "settlement_pending": prior["info"].get("settlement_pending", False),
            }
        check_output(kind, p)
        estimate = {"generate": 60, "edit": 60, "plan": 0, "stems": 10}[kind]
        if p["provider"] == "gemini" and kind == "generate":
            return render_gemini(self.api, p, self.store)
        if p["provider"] != "flowmusic":
            raise invalid("Use the Flow Music provider.")
        if p["max_credits"] * 12 < estimate:
            raise invalid("Estimated cost exceeds the maximum.")
        if unsettled := self.store.unsettled():
            raise Problem(
                "pending",
                "Reconcile pending settlement before another submission.",
                operation=unsettled,
            )
        model = MODELS[p["model"]]
        entry = model_info(self.api, model)
        before = float(self.api.credits()["tokens_remaining"])
        if before < estimate:
            raise invalid("Insufficient token balance.")
        job = Job(
            self.api,
            self.store,
            self.store.start(kind, before, p["request"]),
            {
                "requested_model": model,
                "starting_tokens": before,
                "budget_tokens": p["max_credits"] * 12,
                "public": p.get("public", False),
                "delivery": remember(p),
            },
        )
        return self.execute(job, kind, p, entry, estimate)

    def execute(self, job: Job, kind: str, p: Row, entry: Row, estimate: int) -> Row:
        result: Row = {}
        try:
            if kind == "edit":
                job.checkpoint(
                    **(
                        {"source_conversation": p["target"]}
                        if p.get("conversation")
                        else {"source_clip": p["target"]}
                    )
                )
            if kind == "data_resume":
                result = resume(job, p)
            elif kind == "clips_download":
                base = p.get("out_file") or p["out_dir"] / identifier(entry["id"])
                result = {"files": deliver(job, entry, p, base)}
            elif kind == "stems":
                job.checkpoint(source_clip=p["clip"])
                job.tool(STEMS, {"clip_id": p["clip"]})
                result = split(job, p)
            else:
                plan = compose(job, kind, p, entry)
                result = plan if kind == "plan" else output(job, p)
            after = None
            if kind != "clips_download":
                after = record_balance(job, result, estimate)
            self.store.record(job.key, "DONE", job.info, after)
            return result | {
                "operation": job.key,
                "conversation_id": job.info.get("conversation_id"),
            }
        except Exception as exc:
            err = problem(exc)
            err.operation = job.key
            if job.submitted:
                err.charged = "maybe"
                err.retryable = False
                err.next_action = "reconcile"
                err.remediation_hint = "Use data list and data resume. Do not submit again."
            else:
                err.free()
            history_failure(job, err)
            raise err from None


def record_balance(job: Job, result: Row, estimate: int) -> float | None:
    if "confirmed_tokens" in job.info:
        result.update(confirmed_tokens=job.info["confirmed_tokens"], settlement_pending=False)
        return None
    job.info["settlement_pending"] = True
    job.store.record(job.key, "DONE", job.info)
    if not job.store.latest_billed(job.key):
        result["settlement_pending"] = True
        return None
    try:
        after = settle(job, estimate)
    except (httpx.HTTPError, Problem, ValueError, KeyError, TypeError):
        result["settlement_pending"] = True
        return None
    delta = job.info["starting_tokens"] - after
    job.info["settlement_pending"] = delta < estimate
    result.update(
        observed_tokens=delta,
        tokens_remaining=after,
        settlement_pending=delta < estimate,
        budget_exceeded=delta > job.info["budget_tokens"],
    )
    return after if delta >= estimate else None


def prepare(api: Api, kind: str, p: Row, root: Path | None) -> None:
    p["sandbox"] = root
    p["explicit_format"] = "format" in p
    p["explicit_dir"] = "out_dir" in p
    p["explicit_budget"] = "max_credits" in p
    if kind == "stems":
        p.setdefault("format", "m4a")
        p.setdefault("provider", "flowmusic")
    for key in ("clip", "target", "operation"):
        if key in p:
            p[key] = identifier(p[key])
    for key in ("plan", "ref", "lyrics_file", "out_file", "out_dir"):
        if key in p:
            if not str(p[key]).strip():
                raise invalid("Empty path.")
            p[key] = safe_path(p[key], root)
    for key in ("format", "provider", "model", "max_credits"):
        if p.get(key) is None:
            val = api.cfg.values[key.upper()]
            p[key] = int(val) if key == "max_credits" else val
    p["out_dir"] = p.get("out_dir") or root or api.cfg.output
    validate(kind, p)
