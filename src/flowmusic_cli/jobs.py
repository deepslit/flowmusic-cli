import json
import time
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

from .api import Api, identifier
from .auth import Row
from .errors import Problem, invalid
from .media import audio_info
from .store import Store

PLAN = "lyria__write_song_plan"
RENDER = "lyria__generate_song"
STEMS = "audio__split_stems"
LEGACY = "audio__create_song"


def parts(body: Row) -> list[Row]:
    if body.get("status") == "final" and body.get("part"):
        return [body["part"]]
    return body.get("parts", [])


class Job:
    def __init__(self, api: Api, store: Store, key: str, info: Row):
        self.api = api
        self.store = store
        self.key = key
        self.info = info
        self.submitted = False

    def checkpoint(self, **updates: Any) -> None:
        self.info.update(updates)
        self.store.record(self.key, "SUBMITTED" if self.submitted else "STARTED", self.info)

    def submit(self, route: str, **kwargs: Any) -> Row:
        self.submitted = True
        self.checkpoint(route=route)
        return self.api.call(route, method="POST", possibly_billed=True, **kwargs)

    def tool(self, tool: str, args: Row, lyrics: Row | None = None) -> Row:
        call = str(uuid4())
        context: Row = {
            "song_queue": [],
            "selected_model": self.info["requested_model"],
            "lyrics_id_map": lyrics or {},
            "ghostwriter_version": "standard",
            "onboarding_variant": None,
            "client_platform": "web",
        }
        payload: Row = {"client_context": context}
        if self.info.get("conversation_id"):
            payload["conversation_id"] = identifier(self.info["conversation_id"])
        if tool == "conversation":
            payload.update(
                parts=[{"content": args["instruction"], "part_kind": "user-prompt"}],
                model_name="producer:standard",
                mode="standard",
            )
            route = "conversation"
        else:
            payload["part"] = {
                "tool_name": tool,
                "args": args,
                "part_kind": "tool-call",
                "tool_call_id": call,
            }
            route = "producer/tool-call"
        self.checkpoint(tool=tool, call_id=call, job_id=None)
        response = self.submit(route, json=payload)
        self.info["model"] = context["selected_model"]
        self.checkpoint(job_id=identifier(response["job_id"]))
        return self.follow()

    def follow(self) -> Row:
        tool = self.info["tool"]
        for name, body in self.api.stream(self.info["job_id"]):
            if name == "conversation_id":
                self.checkpoint(conversation_id=identifier(body["id"]))
            if name == "error":
                code = "moderation" if body.get("type") == "moderation" else "tool_error"
                raise Problem(code, "The producer rejected the request.", "stream")
            if name == "suggestion":
                continue
            for part in parts(body):
                if part.get("part_kind") != "tool-return":
                    continue
                if tool == "conversation":
                    if part.get("tool_name") not in {
                        RENDER,
                        LEGACY,
                        "audio__modify_song",
                        "audio__render_edit",
                    }:
                        continue
                elif (
                    part.get("tool_call_id") != self.info["call_id"]
                    or part.get("tool_name") != tool
                ):
                    continue
                result = part["content"]
                if isinstance(result, str):
                    result = json.loads(result)
                if result.get("status") in ("failed", "error", "rejected"):
                    raise Problem("tool_error", "Tool returned failure.", "stream")
                self.capture(result)
                return result
        raise Problem(
            "interrupted", "Stream ended without a matching result. Check data list.", "stream"
        )

    def capture(self, result: Row) -> None:
        ids = {
            k: identifier(result[k])
            for k in ("operation_id", "clip_id", "song_plan_id", "clip_id_b", "operation_id_b")
            if result.get(k)
        }
        if result.get("clip_outputs"):
            clips = [identifier(item["clip_id"]) for item in result["clip_outputs"]]
            ids.setdefault("clip_id", clips[0])
            self.checkpoint(output_clips=list(dict.fromkeys(clips)))
        if stems := result.get("stems"):
            pairs = (
                ((identifier(k), identifier(v)) for k, v in cast(Row, stems).items())
                if isinstance(stems, dict)
                else ((identifier(s["stem_type"]), identifier(s["clip_id"])) for s in stems)
            )
            mapping = dict(pairs)
            if len(mapping) != len(result["stems"]):
                raise Problem("protocol", "Duplicate stem names. Inspect the operation.", "stream")
            self.checkpoint(stems=mapping)
        self.checkpoint(**ids)

    def wait(self, alternate: bool = False) -> Row:
        deadline = time.monotonic() + self.api.limit
        key = "clip_id_b" if alternate else "clip_id"
        op = self.info.get("operation_id_b" if alternate else "operation_id")
        while op:
            status = self.api.get("audio-create-song-status/" + identifier(op))
            if status["status"] == "complete":
                if status.get("clip_id"):
                    self.checkpoint(**{key: identifier(status["clip_id"])})
                break
            if status["status"] in ("failed", "error", "cancelled"):
                raise Problem("failed", "Audio operation failed.", "audio-create-song-status")
            pause(deadline)
        return self.ready(self.info[key], deadline)

    def ready(self, clip: str, deadline: float) -> Row:
        while True:
            item = self.api.clip(clip)
            duration: Row = item.get("duration") or {}
            if duration.get("status") == "completed" and item.get("audio_url"):
                return item
            pause(deadline)

    def upload(self, path: Path, model: Row) -> str:
        duration, mime = audio_info(path)
        if (
            path.stat().st_size > model["max_audio_upload_bytes"]
            or duration > model["max_audio_upload_duration_s"]
        ):
            raise invalid("Reference exceeds model upload limits.")
        with path.open("rb") as stream:
            result = self.submit(
                "producer/upload-audio",
                data={
                    "filename": path.name,
                    "selected_model": self.info["requested_model"],
                    "file_type": mime,
                },
                files={"file": (path.name, stream, mime)},
            )
        clip = identifier(result["clip_id"])
        op = identifier(result["operation_id"])
        self.checkpoint(upload_clip=clip, upload_operation=op)
        route = "producer/upload-audio/" + clip
        deadline = time.monotonic() + self.api.limit
        while True:
            check = self.api.get(route + "/upload-check-status", operation_id=op)
            if check["status"] != "pending":
                break
            pause(deadline)
        if check["status"] != "complete" or check.get("decision") != "allowed":
            raise Problem(
                "upload_denied", "Reference was not approved. Review it in Flow Music.", route
            )
        confirmed = self.submit(route + "/confirm", json={"operation_id": op})
        ref = identifier(confirmed["clip_id"])
        self.checkpoint(reference_clip=ref)
        return ref


def pause(deadline: float) -> None:
    if time.monotonic() >= deadline:
        raise Problem("timeout", "Timed out awaiting the same task.", "poll")
    time.sleep(2)


def model_info(api: Api, name: str) -> Row:
    for item in cast(list[Row], api.get("models")["models"]):
        if item["public_name"] == name:
            if item.get("paid_tiers_only") and (
                api.get("billing/subscription")["data"]["subscription_tier"] == "free"
            ):
                raise invalid("Selected model requires a paid tier.")
            return item
    raise invalid("Selected model is not in this account's live catalog.")
