import asyncio
import io
import json
import wave
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from click.testing import CliRunner
from fastmcp import Client

from flowmusic_cli.auth import Row, Sessions
from flowmusic_cli.cli import cli
from flowmusic_cli.commands import COMMANDS
from flowmusic_cli.errors import Problem
from flowmusic_cli.jobs import PLAN, RENDER, STEMS
from flowmusic_cli.runtime import run
from flowmusic_cli.server import create_server
from flowmusic_cli.store import Store


def sample() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        wav.writeframes(bytes(32000))
    return output.getvalue()


class Fake:
    def __init__(self):
        self.calls: list[str] = []
        self.tool: Row = {}
        self.balance = 240
        self.public = True
        self.fail = ""
        self.received: list[Row] = []

    def send(self, req: httpx.Request) -> httpx.Response:
        route = req.url.path.removeprefix("/__api/")
        self.calls.append(route)
        if req.url.host == "media.flowmusic.app":
            assert "authorization" not in req.headers and "cookie" not in req.headers
            if self.fail == "redirect":
                return httpx.Response(302, headers={"Location": "http://localhost/secret"})
            return httpx.Response(200, content=sample())
        assert req.headers["authorization"] == "Bearer dummy"
        if route == "models":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "public_name": "Lyria 4",
                            "max_audio_upload_duration_s": 300,
                            "max_audio_upload_bytes": 500000,
                        }
                    ]
                },
            )
        if route == "billing/credits":
            if self.fail == "settle" and self.balance < 240:
                return httpx.Response(503)
            return httpx.Response(
                200,
                json={
                    "data": {
                        "tokens_remaining": self.balance,
                        "credits_remaining": self.balance // 12,
                    }
                },
            )
        if route == "producer/tool-call":
            self.tool = json.loads(req.content)["part"]
            self.received.append(self.tool)
            if self.fail == "submit":
                raise httpx.ReadError("do not echo me")
            if self.fail == "401":
                return httpx.Response(401)
            return httpx.Response(200, json={"job_id": "xyz"})
        if route == "messages/xyz/stream":
            return self.stream()
        if route.startswith("audio-create-song-status"):
            return httpx.Response(200, json={"status": "complete", "clip_id": "song"})
        if route == "clips":
            key = json.loads(req.content)["clip_ids"][0]
            item = {
                "id": key,
                "duration": {"status": "completed", "value": "2.0"},
                "allow_public_use": self.public,
                "privacy": "unlisted",
                "audio_url": "unused",
                "wav_url": f"https://media.flowmusic.app/clips/{key}.wav",
            }
            return httpx.Response(200, json={"clips": {key: item}})
        if route.startswith("clips/") and req.method == "PATCH":
            self.public = json.loads(req.content)["allow_public_use"]
            return httpx.Response(200, json={"clip": {}})
        if route == "producer/upload-audio":
            assert b"multipart" in req.headers["content-type"].encode()
            return httpx.Response(200, json={"clip_id": "ref", "operation_id": "upload"})
        if route.endswith("upload-check-status"):
            return httpx.Response(200, json={"status": "complete", "decision": "allowed"})
        if route.endswith("/confirm"):
            return httpx.Response(200, json={"clip_id": "ref"})
        pytest.fail(route)

    def stream(self) -> httpx.Response:
        name = self.tool["tool_name"]
        content: Row = {
            PLAN: {"song_plan_id": "song-plan", "title": "title"},
            RENDER: {"operation_id": "op", "clip_id": "song"},
            STEMS: {"stems": [{"stem_type": "drums", "clip_id": "drums"}]},
        }[name]
        if self.fail == "stream" and name == RENDER:
            return httpx.Response(200, text=": eof\n\n")
        self.balance -= {PLAN: 0, RENDER: 60, STEMS: 10}[name]
        part = self.tool | {"part_kind": "tool-return", "content": json.dumps(content)}
        wire = 'event: conversation_id\ndata: {"id":"conv"}\n\n'
        wire += "event: message\ndata: " + json.dumps({"parts": [part]}) + "\n\nevent: final\n\n"
        return httpx.Response(200, text=wire)

    def invoke(self, kind: str, **params: Any) -> Row:
        return run(kind, params, transport=httpx.MockTransport(self.send))


def test_click_to_catalog(logged: Sessions) -> None:
    fake = Fake()
    original = httpx.Client

    def factory(**kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(fake.send)
        return original(**kwargs)

    with patch("flowmusic_cli.runtime.httpx.Client", side_effect=factory):
        result = CliRunner().invoke(
            cli,
            [
                "--json",
                "generate",
                "music",
                "--duration",
                "45",
                "--instrumental",
                "--out-file",
                "test.wav",
            ],
        )
    assert result.exit_code == 0, result.exception
    assert json.loads(result.output)["observed_tokens"] == 60
    assert Path("test.wav").read_bytes() == sample()
    assert not fake.public
    assert fake.invoke("data_usage")["unique_assets"] == 1
    assert "length 0:45" in fake.received[0]["args"]["user_intent"]
    assert fake.received[1]["args"]["song_plan_id"] == "song-plan"


def test_ref_and_edit(logged: Sessions) -> None:
    fake = Fake()
    Path("ref.wav").write_bytes(sample())
    fake.invoke("plan", prompt="p", ref="ref.wav", out_file="plan.json")
    assert fake.received[0]["args"]["reference_clip_ids"] == ["ref"]
    fake.invoke("generate", plan="plan.json", out_file="a.wav")
    assert len(fake.received) == 2
    fake.invoke("edit", target="song", instruction="strings", start=0.2, end=1.5)
    assert fake.received[2]["args"]["region_edits"] == [{"start_s": 0.2, "end_s": 1.5}]
    fake.invoke("stems", clip="song", format="wav")
    assert fake.invoke("data_usage")["unique_assets"] == 2


@pytest.mark.parametrize("reason", ["submit", "401", "stream", "redirect"])
def test_no_repost(logged: Sessions, reason: str) -> None:
    fake = Fake()
    fake.fail = reason
    with pytest.raises(Problem) as err:
        fake.invoke("generate", prompt="music")
    assert err.value.charged == "maybe" and not err.value.retryable
    assert err.value.next_action == "reconcile"
    count = len(fake.received)
    assert count == (1 if reason in {"submit", "401"} else 2)
    if reason in {"stream", "redirect"}:
        fake.fail = ""
        fake.invoke("data_resume", operation=err.value.operation)
        assert len(fake.received) == count


def test_settlement_failure(logged: Sessions) -> None:
    fake = Fake()
    fake.fail = "settle"
    result = fake.invoke("generate", prompt="music")
    assert result["settlement_pending"]
    assert Store(logged.cfg.directory).find(result["operation"])["status"] == "DONE"
    fake.fail = ""
    assert fake.invoke("data_resume", operation=result["operation"])["observed_tokens"] == 60
    assert fake.calls.count("/clips/song.wav") == 1


def test_reject_before_requests(logged: Sessions) -> None:
    fake = Fake()
    with pytest.raises(Problem):
        fake.invoke("generate", prompt="music", max_credits=4)
    with pytest.raises(Problem):
        fake.invoke("generate", prompt="music", duration=True)
    assert not fake.calls


@pytest.mark.parametrize("status", [400, 402, 403, 422, 429, 500])
def test_read_matrix(logged: Sessions, status: int) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text="sensitive information")

    with pytest.raises(Problem) as err:
        run("models", {}, transport=httpx.MockTransport(handler))
    assert err.value.status == status and err.value.charged == "no"
    assert "sensitive" not in str(err.value.result())


def test_mcp_contract(logged: Sessions, tmp_path: Path) -> None:
    fake = Fake()
    server = create_server(
        None,
        None,
        tmp_path / "media",
        allow_generation=True,
        transport=httpx.MockTransport(fake.send),
    )

    async def check() -> None:
        async with Client(server) as client:
            tools = await client.list_tools()
            assert {t.name for t in tools} == set(COMMANDS)
            for tool in tools:
                assert set(tool.inputSchema["properties"]) == set(COMMANDS[tool.name][1])
            bad = await client.call_tool(
                "generate", {"prompt": "music", "duration": True}, raise_on_error=False
            )
            assert bad.is_error and not fake.calls
            good = await client.call_tool("generate", {"prompt": "music", "out_file": "test.wav"})
            assert good.data["observed_tokens"] == 60

    asyncio.run(check())
    assert (tmp_path / "media/test.wav").exists()
