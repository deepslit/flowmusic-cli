import io
import json
import math
import shutil
import struct
import wave
from pathlib import Path
from zipfile import ZipFile

import pytest
from test_pipeline import sample
from test_short_video import tone

from flowmusic_cli.errors import Problem
from flowmusic_cli.runtime import run

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires ffmpeg")


def click_track(bpm: int) -> bytes:
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        pulse = b"".join(struct.pack("<h", int(10000 * math.cos(i / 3))) for i in range(240))
        period = round(8000 * 60 / bpm)
        f.writeframes((pulse + bytes((period - 240) * 2)) * 16)
    return data.getvalue()


@pytest.mark.parametrize("tempo", [80, 96, 120, 150])
def test_beats(tempo: int) -> None:
    Path("hits.wav").write_bytes(click_track(tempo))
    data = run("audio_beats", {"file": "hits.wav", "out_file": "marks.csv"})
    assert abs(data["estimated_bpm"] - tempo) < 1 and data["confidence"] > 0.75
    assert len(data["beats"]) >= 15
    assert "onsets" in Path("marks.csv").read_text(encoding="utf-8-sig")


def test_align_and_extract() -> None:
    from flowmusic_cli.manifest import load_manifest

    Path("bed.wav").write_bytes(click_track(120))
    run("score_template", {"file": "cue.toml", "style": "talk", "seconds": 6, "source": "bed.wav"})
    before = Path("cue.toml").read_bytes()
    report = run("score_align", {"file": "cue.toml", "out_file": "aligned.toml", "window_ms": 180})
    assert report["changes"] and Path("cue.toml").read_bytes() == before
    doc = load_manifest(Path("aligned.toml"), False)
    assert doc.cues[0].end == doc.cues[1].offset == 0.5
    result = run(
        "audio_cut",
        {
            "file": "bed.wav",
            "out_file": "hook.wav",
            "start": 0.5,
            "end": 2.25,
            "fade_in": 0.01,
            "fade_out": 0.15,
        },
    )
    assert result["duration"] == 1.75
    with pytest.raises(Problem):
        run(
            "audio_cut",
            {"file": "bed.wav", "out_file": "no.wav", "start": 0.1, "end": 1.0, "fade_in": 1.0},
        )


def test_silence_and_sustained_tone() -> None:
    Path("none.wav").write_bytes(sample())
    Path("tone.wav").write_bytes(tone(seconds=6))
    for name in ("tone.wav", "none.wav"):
        report = run("audio_beats", {"file": name})
        assert report["estimated_bpm"] is None and not report["beats"]
    report = run("audio_validate", {"file": "none.wav", "seconds": 1})
    assert not report["passed"] and report["lufs"] is None
    assert {"silent", "duration"}.issubset(report["issues"])


def test_loop_duration_and_normalize() -> None:
    Path("music.wav").write_bytes(tone())
    result = run("audio_loop", {"file": "music.wav", "out_file": "loop.wav", "seconds": 9})
    assert result["duration"] == 9
    with wave.open("loop.wav", "rb") as f:
        f.setpos(8 * 48000)
        assert f.readframes(1000).strip(b"\x00")
    result = run("audio_normalize", {"file": "loop.wav", "out_file": "level.wav", "lufs": -18})
    assert abs(result["lufs"] + 18) < 1 and result["passed"]
    with pytest.raises(Problem):
        run("audio_loop", {"file": "music.wav", "out_file": "bad.wav", "crossfade_ms": 1100})
    assert not Path("bad.wav").exists()


def test_remix_skip_silent_and_mute() -> None:
    Path("none.wav").write_bytes(sample())
    Path("one.wav").write_bytes(tone())
    Path("two.wav").write_bytes(tone(890))
    raw = """seconds=3
[[layers]]
source="one.wav"
gain_db=-6
delay_ms=400
[[layers]]
source="none.wav"
[[layers]]
source="two.wav"
mute=true
"""
    Path("stem.toml").write_text(raw)
    result = run("audio_remix", {"file": "stem.toml", "out_file": "stem.wav"})
    assert result["mixed_layers"] == 1 and result["silent_layers_skipped"] == [2]
    with wave.open("stem.wav", "rb") as f:
        assert f.getnframes() == 3 * 48000
        assert not f.readframes(10000).strip(b"\x00")
        assert f.readframes(48000).strip(b"\x00")
    Path("stem.toml").write_text(raw.replace("mute=true", "solo=true"))
    assert run("audio_remix", {"file": "stem.toml", "out_file": "solo.wav"})["mixed_layers"] == 1


def test_score_pack_music_only_and_version() -> None:
    Path("voice.wav").write_bytes(tone(660, 4))
    Path("bed.wav").write_bytes(tone())
    run("score_template", {"file": "launch.toml", "source": "bed.wav", "voice": "voice.wav"})
    opts = {
        "file": "launch.toml",
        "version": "v2",
        "music_only": True,
        "lengths": "2,4",
        "out_file": "release.zip",
    }
    result = run("score_pack", opts)
    assert len(result["quality"]) == 2
    assert all(not c["ducking"] for c in result["cuts"])
    with ZipFile("release.zip") as z:
        names = z.namelist()
        assert z.testzip() is None and len(names) == 8
        assert "launch-music-v2-2s-mix.wav" in names
        assert not any("voice" in name or "bed" in name or "/" in name for name in names)
        assert "lufs" in json.loads(z.read("report.json"))["mixes"][0]["quality"]
        for name in names:
            if name.endswith(".json"):
                assert str(Path.cwd()).encode() not in z.read(name)
    with pytest.raises(Problem):
        run("score_pack", opts)
    with pytest.raises(Problem):
        run("score_export", {"file": "launch.toml", "version": "../other"})


def test_nested_campaign_and_mix_mcp_rejected(tmp_path: Path) -> None:
    root = tmp_path / "media"
    root.mkdir()
    (root / "campaign.toml").write_text('projects=["../outside.toml"]')
    (root / "stem.toml").write_text('[[layers]]\nsource="../outside.wav"')
    with pytest.raises(Problem):
        run("batch_campaign", {"file": "campaign.toml", "dry_run": True}, sandbox=root)
    with pytest.raises(Problem):
        run("audio_remix", {"file": "stem.toml", "out_file": "mix.wav"}, sandbox=root)
    assert not (root / "mix.wav").exists()
