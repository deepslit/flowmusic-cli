"""Offline coverage of producer branches without spending credits."""

import json
from pathlib import Path

import httpx
import pytest
from test_pipeline import Fake

from flowmusic_cli.auth import Row, Sessions
from flowmusic_cli.errors import Problem
from flowmusic_cli.jobs import LEGACY, RENDER, STEMS


class Producer(Fake):
    def send(self, req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"public_name": name} for name in ("Lyria 4", "Lyria 3.5", "Lyria 3 Pro")
                    ]
                },
            )
        if req.url.path.endswith("/conversation"):
            body = json.loads(req.content)
            assert body["conversation_id"] == "conv"
            assert body["parts"][0]["content"] == "lighter strings"
            self.tool = {"tool_name": "audio__render_edit", "tool_call_id": "chat"}
            self.received.append(self.tool)
            return httpx.Response(200, json={"job_id": "xyz"})
        if req.url.path.endswith("/alternate.wav") and self.fail == "blocked":
            return httpx.Response(503)
        return super().send(req)

    def stream(self) -> httpx.Response:
        tool = self.tool["tool_name"]
        if tool not in {LEGACY, "audio__render_edit", STEMS, RENDER}:
            return super().stream()
        data: Row = {"clip_outputs": [{"clip_id": "song"}, {"clip_id": "alternate"}]}
        if tool == STEMS:
            data = {"stems": {"drums": "drums", "other": "other"}}
        if tool == RENDER:
            data = {"clip_id": "song", "clip_id_b": "alternate"}
        self.balance -= 10 if tool == STEMS else 60
        part = self.tool | {"part_kind": "tool-return", "content": data}
        wire = "event: message\ndata: " + json.dumps({"parts": [part]}) + "\n\nevent: final\n\n"
        return httpx.Response(200, text=wire)


def test_multiple_outputs_resume(logged: Sessions) -> None:
    fake = Producer()
    fake.fail = "blocked"
    with pytest.raises(Problem) as failure:
        fake.invoke("generate", prompt="song", out_file="take.wav")
    assert Path("take.wav").exists() and not Path("take-alt2.wav").exists()
    fake.fail = ""
    restored = fake.invoke("data_resume", operation=failure.value.operation)
    assert restored["alternates"][0]["id"] == "alternate"
    assert fake.calls.count("/clips/song.wav") == 1 and fake.balance == 180
    assert Path("take-alt2.wav").exists()
    assert fake.invoke("data_usage")["unique_assets"] == 2


@pytest.mark.parametrize("model", ["lyria3.5", "lyria3-pro"])
def test_older_model_returns_all_files(logged: Sessions, model: str) -> None:
    fake = Producer()
    report = fake.invoke("generate", prompt="bells", model=model, lyrics="morning", duration=45)
    assert fake.received[0]["tool_name"] == LEGACY
    assert {item["clip_id"] for item in report["files"]} == {"song", "alternate"}


def test_conversation_and_stem_shapes(logged: Sessions) -> None:
    fake = Producer()
    result = fake.invoke("edit", target="conv", instruction="lighter strings", conversation=True)
    assert len(result["files"]) == 2
    stems = fake.invoke("stems", clip="song", format="wav")
    assert len(stems["files"]) == 2
    assert fake.invoke("data_list")["operations"][1]["info"]["source_conversation"] == "conv"


def test_unresolved_submission_stops_new_work(logged: Sessions) -> None:
    fake = Fake()
    fake.fail = "submit"
    with pytest.raises(Problem) as lost:
        fake.invoke("generate", prompt="original")
    fake.fail = ""
    with pytest.raises(Problem) as blocked:
        fake.invoke("generate", prompt="new")
    assert blocked.value.operation == lost.value.operation and len(fake.received) == 1
    fake.invoke("data_reconcile", operation=lost.value.operation, confirmed_tokens=0)
    with pytest.raises(Problem):
        fake.invoke("generate", prompt="original")
    assert len(fake.received) == 1
    fake.invoke("generate", prompt="new")
    assert fake.balance == 180
