import json
import math
import shutil
import uuid
from pathlib import Path

from .api import identifier
from .auth import Row
from .errors import invalid
from .jobs import LEGACY, PLAN, RENDER, Job
from .media import available, destinations
from .no_replace_rename import publish
from .winsec import private_file


def text_file(path: Path) -> str:
    if not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise invalid("Expected a UTF-8 text file up to 1 MiB.")
    return path.read_text(encoding="utf-8-sig")


def validate(kind: str, p: Row) -> None:
    if p.get("instrumental") and (p.get("lyrics") or p.get("lyrics_file")):
        raise invalid("Choose lyrics or instrumental.")
    if p.get("lyrics_file"):
        if p.get("lyrics"):
            raise invalid("Choose one lyrics source.")
        p["lyrics"] = text_file(p["lyrics_file"])
    if p.get("trim") and (not p.get("duration") or not shutil.which("ffmpeg")):
        raise invalid("Trimming requires duration and ffmpeg.")
    if p.get("plan"):
        if any(p.get(k) for k in ("prompt", "lyrics", "instrumental", "ref", "bpm", "title")):
            raise invalid("A saved plan cannot be combined with a new prompt or reference.")
        data = json.loads(text_file(p["plan"]))
        p["saved"] = {
            "song_plan_id": identifier(data["song_plan_id"]),
            "conversation_id": identifier(data["conversation_id"]),
        }
    if kind in ("plan", "generate") and not p.get("saved") and not p.get("prompt", "").strip():
        raise invalid("Provide a prompt or a saved plan.")
    if kind == "edit":
        start, end = p.get("start"), p.get("end")
        if (start is None) != (end is None) or (
            start is not None
            and end is not None
            and (not math.isfinite(end) or not 0 <= start < end)
        ):
            raise invalid("Use a valid start and end in seconds.")
        if p.get("conversation") and start is not None:
            raise invalid("Regions require a clip ID.")
        if not p["instruction"].strip():
            raise invalid("Specify an edit instruction.")


def check_output(kind: str, p: Row) -> None:
    if p.get("out_file") and kind != "data_resume":
        path = p["out_file"]
        if kind == "plan":
            if path.suffix.lower() != ".json":
                raise invalid("Plan output must be JSON.")
            available(path)
        else:
            for target in destinations(path, p["format"]).values():
                available(target)


def intent(p: Row) -> str:
    pieces = [p["prompt"].strip()]
    if p.get("bpm"):
        pieces.append(f"{p['bpm']} bpm")
    seconds = p.get("duration") or p.get("length")
    if seconds:
        pieces.append(f"length {seconds // 60}:{seconds % 60:02d}")
    if p.get("instrumental"):
        pieces.append("instrumental, no vocals")
    return ", ".join(pieces)


def plan_args(job: Job, p: Row, model: Row) -> Row:
    args: Row = {"reference_clip_ids": [], "region_edits": []}
    if p.get("target"):
        clip = identifier(p["target"])
        item = job.api.clip(clip)
        args.update(user_intent=p["instruction"], reference_clip_ids=[clip])
        if p.get("start") is not None:
            if p["end"] > float(item["duration"]["value"]):
                raise invalid("Edit range exceeds clip length.")
            args["region_edits"] = [{"start_s": p["start"], "end_s": p["end"]}]
    else:
        args.update(user_intent=intent(p))
        if p.get("ref"):
            args["reference_clip_ids"] = [job.upload(p["ref"], model)]
        for key in ("title", "lyrics"):
            if p.get(key):
                args[key] = p[key]
    return args


def save_plan(result: Row, job: Job, path: Path | None) -> Row:
    data = {k: result.get(k) for k in ("title", "lyrics", "focus", "sound_prompt", "song_plan_id")}
    data["song_plan_id"] = identifier(data["song_plan_id"])
    data["conversation_id"] = identifier(job.info["conversation_id"])
    if path:
        temp = path.with_name(uuid.uuid4().hex + ".tmp")
        try:
            with private_file(temp) as stream:
                stream.write(json.dumps(data, ensure_ascii=False, indent=2).encode())
            publish(temp, path)
        finally:
            temp.unlink(missing_ok=True)
        data["path"] = str(path)
    return data


def legacy(job: Job, p: Row) -> Row:
    lyrics = "[Instrumental]" if p.get("instrumental") else p.get("lyrics") or ""
    seconds = p.get("duration")
    if seconds:
        lyrics += f"\n[End - {seconds // 60}:{seconds % 60:02d}]"
    uid = str(uuid.uuid5(uuid.UUID("b8f9e3a1-7c2d-4f5e-9a8b-1c3d5e7f9a2b"), lyrics))
    args = {
        "sound_prompt": intent(p),
        "lyrics_id": uid,
        "title": p.get("title") or "Untitled",
        "seed": None,
        "image_id": None,
    }
    return job.tool(LEGACY, args, {uid: lyrics})


def compose(job: Job, kind: str, p: Row, model: Row) -> Row:
    if job.info["requested_model"] != "Lyria 4":
        if kind != "generate" or p.get("plan") or p.get("ref"):
            raise invalid("Use Lyria 4 for planning, editing and reference audio.")
        return legacy(job, p)
    if p.get("conversation"):
        job.checkpoint(conversation_id=identifier(p["target"]))
        return job.tool("conversation", {"instruction": p["instruction"]})
    if p.get("saved"):
        job.checkpoint(**p["saved"])
    else:
        result = job.tool(PLAN, plan_args(job, p, model))
        if kind == "plan":
            return save_plan(result, job, p.get("out_file"))
    args: Row = {"song_plan_id": identifier(job.info["song_plan_id"]), "prompt_strength": 1}
    if p.get("instruction"):
        args["instruction"] = p["instruction"]
    if job.submitted:
        remaining = job.api.credits()["tokens_remaining"]
        if (
            remaining < 60
            or job.info["starting_tokens"] - remaining + 60 > job.info["budget_tokens"]
        ):
            raise invalid("Insufficient budget for rendering after planning.")
    return job.tool(RENDER, args)
