import asyncio
import math
import shutil
import struct
import wave
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastmcp import Client
from test_pipeline import Fake, sample
from test_short_video import tone

from flowmusic_cli.auth import Sessions
from flowmusic_cli.errors import Problem
from flowmusic_cli.manifest import parse, template
from flowmusic_cli.presets import STYLES
from flowmusic_cli.runtime import run
from flowmusic_cli.server import create_server

FF = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires FFmpeg")

TWO = """
[project]
name="duet"
seconds=4
style="gaming"

[[tracks]]
id="opening"
prompt="quiet"
bpm=100

[[tracks]]
id="end"
prompt="fast"
bpm=140

[[cues]]
track="opening"
label="start"
start=0
end=1.5
fade_out=0.1

[[cues]]
track="end"
label="end"
start=2.5
end=4
fade_in=0.1
"""


def test_all_styles() -> None:
    for name in STYLES:
        for duration in [1, 15, 30, 60, 300]:
            doc = parse(template({"style": name, "seconds": duration, "name": name}))
            assert doc.cues[0].start == 0 and doc.cues[-1].end == duration
            assert len(doc.cues) == 4 and len(doc.tracks) == 1
    assert len(run("score_styles", {})["styles"]) == 24


@pytest.mark.parametrize(
    "change",
    [
        ("end=1.5", "end=2.6"),
        ("start=2.5", "start=4.1"),
        ('id="end"', 'id="OPENING"'),
        ('prompt="fast"', 'prompt="fast"\nsource="both.wav"'),
        ("bpm=140", "bpm=999"),
        ('id="end"', 'id="../end"'),
        ("style=", "invalid="),
        ('track="end"', 'track="bad"'),
        ("fade_out=0.1", "fade_out=2"),
        ("end=1.5", "end=nan"),
    ],
)
def test_preflight(change: tuple[str, str]) -> None:
    fake = Fake()
    Path("test.toml").write_text(TWO.replace(*change))
    with pytest.raises(Problem):
        fake.invoke("score_run", file="test.toml", max_credits=10)
    assert not fake.calls


def test_campaign_stops_for_pending_balance(logged: Sessions) -> None:
    fake = Fake()
    fake.fail = "settle"
    fake.invoke("generate", prompt="different work")
    fake.calls.clear()
    Path("test.toml").write_text(TWO)
    with pytest.raises(Problem) as error:
        fake.invoke("batch_run", file="test.toml", max_credits=10)
    assert not fake.calls and error.value.code == "pending"


def test_full_budget_first() -> None:
    fake = Fake()
    Path("test.toml").write_text(TWO)
    assert fake.invoke("batch_run", file="test.toml", dry_run=True)["estimated_new_credits"] == 10
    for params in ({"file": "test.toml"}, {"file": "test.toml", "max_credits": 5}):
        with pytest.raises(Problem):
            fake.invoke("batch_run", **params)
    assert not fake.calls


@FF
def test_batch_resume_without_rebilling(logged: Sessions) -> None:
    fake = Fake()
    Path("test.toml").write_text(TWO)
    fake.fail = "settle"
    with patch("test_pipeline.sample", return_value=tone()):
        with pytest.raises(Problem) as err:
            fake.invoke("batch_run", file="test.toml", max_credits=10)
        assert err.value.code == "pending" and fake.balance == 180
        fake.fail = ""
        with pytest.raises(Problem):
            fake.invoke("batch_run", file="test.toml", max_credits=5, resume=True)
        plan = fake.invoke("score_run", file="test.toml", dry_run=True)
        assert plan["estimated_new_credits"] == 5 and plan["estimated_total_credits"] == 10
        result = fake.invoke("score_run", file="test.toml", max_credits=10, resume=True)
        assert result["project_observed_tokens"] == 120 and fake.balance == 120
        fake.calls.clear()
        again = fake.invoke("score_run", file="test.toml")
        assert not fake.calls and again["reused_mix"]
        with wave.open(result["audio"]["path"], "rb") as wav:
            wav.setpos(48000 * 2)
            assert not wav.readframes(4800).strip(b"\x00")


@FF
def test_local_cuts_no_overwrite() -> None:
    Path("a.wav").write_bytes(tone())
    run("score_template", {"file": "穿搭.toml", "source": "a.wav", "style": "fashion"})
    project = run("score_cuts", {"file": "穿搭.toml"})
    results = project["cuts"]
    page = Path(project["preview"]).read_text(encoding="utf-8")
    assert page.count("<audio ") == 3 and page.count("<button ") == 12
    assert [x["audio"]["duration"] for x in results] == [15, 30, 60]
    mix = Path(results[0]["audio"]["path"])
    mix.write_bytes(b"new mix")
    with pytest.raises(Problem):
        run("score_cuts", {"file": "穿搭.toml"})
    assert mix.read_bytes() == b"new mix"


def amplitude(path: str, second: float, hz: int) -> float:
    with wave.open(path, "rb") as wav:
        wav.setpos(round(48000 * second))
        samples = struct.unpack("<9600h", wav.readframes(4800))[::2]
    return abs(sum(v * math.sin(i * 2 * math.pi * hz / 48000) for i, v in enumerate(samples)))


@FF
def test_sidechain_and_length() -> None:
    Path("a.wav").write_bytes(tone())
    Path("voice.wav").write_bytes(tone(800))
    run(
        "score_template",
        {"file": "talk.toml", "seconds": 8, "source": "a.wav", "voice": "voice.wav"},
    )
    with pytest.raises(Problem):
        run("score_cuts", {"file": "talk.toml", "lengths": "5,1"})
    assert not Path("out/talk/talk-5s-mix.wav").exists()
    result = run("score_export", {"file": "talk.toml"})
    path = result["audio"]["path"]
    assert amplitude(path, 1, 440) < 0.6 * amplitude(path, 3.5, 440)
    assert amplitude(path, 1, 800) > amplitude(path, 3.5, 800) * 10


@FF
def test_audio_tools() -> None:
    Path("silent.wav").write_bytes(sample())
    assert run("audio_inspect", {"file": "silent.wav"})["silent"]
    run("score_template", {"file": "test.toml", "source": "silent.wav"})
    with pytest.raises(Problem):
        run("score_export", {"file": "test.toml"})
    Path("tone.wav").write_bytes(tone())
    result = run("audio_normalize", {"file": "tone.wav", "out_file": "normal.wav"})
    assert abs(result["duration"] - 2) < 0.01
    assert result["peak_dbfs"] < 0 and result["target_lufs"] == -16


def test_campaign_mcp_contract(tmp_path: Path) -> None:
    root = tmp_path / "batch"
    root.mkdir()
    (root / "mix.toml").write_text(TWO)
    (root / "all.toml").write_text('projects=["mix.toml"]')
    fake = Fake()
    server = create_server(
        None, None, root, allow_generation=False, transport=httpx.MockTransport(fake.send)
    )

    async def check() -> None:
        async with Client(server) as client:
            names = {tool.name for tool in await client.list_tools()}
            assert "data_reconcile" not in names
            plan = await client.call_tool("batch_campaign", {"file": "all.toml", "dry_run": True})
            assert plan.data["estimated_new_credits"] == 10
            for name, params in [
                ("batch_campaign", {"file": "all.toml", "max_credits": 10}),
                ("data_repair", {"operation": "blocked"}),
            ]:
                denied = await client.call_tool(name, params)
                assert "allow-generation" in denied.data["error"]["detail"]

    asyncio.run(check())
    assert not fake.calls


def test_mcp_paths_and_guard(tmp_path: Path) -> None:
    root = tmp_path / "media"
    root.mkdir()
    fake = Fake()
    server = create_server(
        None, None, root, allow_generation=False, transport=httpx.MockTransport(fake.send)
    )
    (root / "test.toml").write_text(TWO)

    async def check() -> None:
        async with Client(server) as client:
            ok = await client.call_tool("score_run", {"file": "test.toml", "dry_run": True})
            assert ok.data["estimated_new_credits"] == 10
            denied = await client.call_tool("score_run", {"file": "test.toml", "max_credits": 10})
            assert "allow-generation" in denied.data["error"]["detail"]

    asyncio.run(check())
    assert not fake.calls
    for value in ("../secret.wav", "D:/music.wav", r"\\server\file", "foo:bar", "CON.wav"):
        raw = template({"style": "talk", "seconds": 15, "source": value, "name": "test"})
        (root / "test.toml").write_text(raw, encoding="utf-8")
        with pytest.raises(Problem) as err:
            run("score_export", {"file": "test.toml"}, sandbox=root)
        assert "path" in err.value.detail
