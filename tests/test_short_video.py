import io
import math
import shutil
import struct
import wave
from pathlib import Path

import pytest
from pytest_bdd import given, scenarios, then, when
from test_pipeline import Fake

from flowmusic_cli.auth import Row, Sessions
from flowmusic_cli.errors import Problem
from flowmusic_cli.jobs import RENDER
from flowmusic_cli.runtime import run

scenarios("features/short_video.feature")


def tone(freq: int = 440, seconds: int = 2) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        wav.writeframes(
            b"".join(
                struct.pack("<h", int(8500 * math.sin(2 * math.pi * i * freq / 8000)))
                for i in range(8000 * seconds)
            )
        )
    return output.getvalue()


@given("a 30 second talking-head template")
def talking() -> None:
    run("score_template", {"file": "edit.toml", "style": "talk"})


@when("I preview the score", target_fixture="preview")
def preview_score() -> Row:
    return run("score_run", {"file": "edit.toml", "dry_run": True})


@then("the cues cover 30 seconds and reserve one song")
def check_preview(preview: Row) -> None:
    assert preview["estimated_new_credits"] == 5
    assert len(preview["tracks"]) == 1
    assert sum(c["end"] - c["start"] for c in preview["cues"]) == 30
    assert not Path("out").exists()


@given("a local music source shorter than the timeline")
def short_source() -> None:
    if not shutil.which("ffmpeg"):
        pytest.skip("requires FFmpeg")
    Path("bed.wav").write_bytes(tone())
    run("score_template", {"file": "edit.toml", "source": "bed.wav"})


@when("I export the score offline", target_fixture="result")
def offline() -> Row:
    return run("score_export", {"file": "edit.toml"})


@then("the soundtrack has exactly 30 seconds of stereo samples")
def check_duration(result: Row) -> None:
    with wave.open(result["audio"]["path"], "rb") as wav:
        assert wav.getnframes() == 30 * 48000
        assert wav.getnchannels() == 2
        wav.setpos(29 * 48000)
        assert wav.readframes(4800).strip(b"\x00")


@given("a simulated music account", target_fixture="fake")
def account(logged: Sessions) -> Fake:
    return Fake()


@when("I submit one production request twice")
def twice(fake: Fake) -> None:
    first = fake.invoke("generate", prompt="cinematic")
    second = fake.invoke("generate", prompt="cinematic")
    assert second["reused"] and second["operation"] == first["operation"]


@then("the service renders only once")
def once(fake: Fake) -> None:
    assert [r["tool_name"] for r in fake.received].count(RENDER) == 1


@when("the second requested format fails and I resume")
def missing(fake: Fake) -> None:
    with pytest.raises(Problem) as err:
        fake.invoke("generate", prompt="series", out_file="both.wav", format="both")
    with pytest.raises(Problem):
        fake.invoke("data_resume", operation=err.value.operation)


@then("the missing format is still required")
def required(fake: Fake) -> None:
    assert fake.invoke("data_list")["operations"][0]["status"] == "PARTIAL"
    assert Path("both.wav").exists() and not Path("both.m4a").exists()
    once(fake)
