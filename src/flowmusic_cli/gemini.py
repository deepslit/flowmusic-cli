"""Paid Gemini Interactions adapter. Never use Flow Music credentials here."""

import base64
import os
import sqlite3
from pathlib import Path
from uuid import uuid4

from .api import Api, require
from .auth import Row
from .compose import intent
from .errors import Problem, invalid
from .media import audio_info, available, trim_audio
from .no_replace_rename import publish
from .store import Store
from .winsec import private_file

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def payload(p: Row) -> Row:
    if p["model"] != "lyria4" or p["format"] != "wav" or p.get("public") or p.get("plan"):
        raise invalid("Gemini supports Lyria 4 WAV without Flow Music plans or remix options.")
    if p["explicit_budget"]:
        raise invalid("Flow Music credits cannot cap Gemini API charges.")
    prompt = intent(p)
    for key in ("title", "lyrics"):
        if p.get(key):
            prompt += "\n" + key + ": " + p[key]
    body: Row = {
        "model": "lyria-4",
        "input": prompt,
        "store": False,
        "response_format": {"type": "audio", "mime_type": "audio/wav"},
    }
    if p.get("ref"):
        ref: Path = p["ref"]
        if ref.stat().st_size > 12 * 1024 * 1024:
            raise invalid("Use a reference up to 12 MiB.")
        _, mime = audio_info(ref)
        body["input"] = [
            {"type": "text", "text": prompt},
            {
                "type": "audio",
                "mime_type": mime,
                "data": base64.b64encode(ref.read_bytes()).decode(),
            },
        ]
    return body


def render(api: Api, p: Row, store: Store) -> Row:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise invalid("Set GEMINI_API_KEY in the process environment.")
    body = payload(p)
    target: Path = (p.get("out_file") or p["out_dir"] / uuid4().hex).with_suffix(".wav")
    available(target)
    tmp = target.with_name(uuid4().hex + ".wav")
    trimmed = target.with_name(uuid4().hex + ".wav")
    op = store.start("generate", None, p["request"])
    info: Row = {"provider": "gemini", "model": "lyria-4"}
    store.record(op, "SUBMITTED", info)
    try:
        response = api.client.post(
            URL,
            json=body,
            timeout=api.limit,
            follow_redirects=False,
            headers={"x-goog-api-key": key, "Api-Revision": "2026-05-20"},
        )
        require(response, "interactions")
        data = response.json()
        audio = next(
            c
            for step in data["steps"]
            if step["type"] == "model_output"
            for c in step["content"]
            if c["type"] == "audio"
        )
        with private_file(tmp) as stream:
            stream.write(base64.b64decode(audio["data"], validate=True))
        duration = audio_info(tmp)[0]
        selected = tmp
        if p.get("trim") and duration > p["duration"]:
            trim_audio(tmp, trimmed, p["duration"])
            selected = trimmed
        seconds = audio_info(selected)[0]
        publish(selected, target)
        store.asset(op, "gemini-" + op, target)
        store.record(op, "DONE", info)
        return info | {
            "operation": op,
            "files": [{"path": str(target), "duration": seconds}],
            "billing": "Gemini API",
        }
    except Exception as exc:
        try:
            store.record(op, "UNKNOWN", info)
        except (OSError, sqlite3.Error):
            pass
        err = exc if isinstance(exc, Problem) else Problem("gemini", "Check Gemini API billing.")
        err.operation = op
        err.remediation_hint = "Check Gemini API history. Do not submit again automatically."
        raise err from None
    finally:
        tmp.unlink(missing_ok=True)
        trimmed.unlink(missing_ok=True)
