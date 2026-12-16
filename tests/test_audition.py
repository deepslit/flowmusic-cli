import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_short_video import tone

from flowmusic_cli.errors import Problem
from flowmusic_cli.media import ffmpeg_path
from flowmusic_cli.runtime import run

AUDIO = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires ffmpeg")


def test_bundled_precedes_system_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path))
    tool = tmp_path / "flowmusic-tools" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    tool.parent.mkdir()
    tool.touch(mode=0o755)
    assert ffmpeg_path() == str(tool)


@AUDIO
def test_audition_clamps_context_and_embeds_only_matching_frames() -> None:
    Path("first.wav").write_bytes(tone(440, 3))
    Path("next.wav").write_bytes(tone(220, 2))
    args = dict(
        file="first.wav",
        revision="next.wav",
        start=0.25,
        end=1.375,
        context=0.75,
        out_file="review.html",
    )
    report = run("audio_audition", args, sandbox=Path.cwd())
    assert (report["loop_start"], report["loop_end"], report["frames"]) == (0, 2, 96000)
    page = Path("review.html").read_text("utf-8")
    a, b = json.loads(page.split("raw=", 1)[1].split(";", 1)[0])
    assert a != b and "first.wav" not in page and "next.wav" not in page
    assert len(base64.b64decode(a)) == len(base64.b64decode(b)) == 96000 * 4
    with pytest.raises(Problem):
        run("audio_audition", args)
    with pytest.raises(Problem):
        run("audio_audition", args | {"end": 2.01, "out_file": "bad.html"})
    assert not Path("bad.html").exists()


@pytest.mark.parametrize(
    "change",
    [
        {"revision": "../outside.wav"},
        {"out_file": "../outside.html"},
        {"start": 1.2},
        {"end": 65.0},
        {"out_file": "page.js"},
    ],
)
def test_audition_rejects_unsafe_or_invalid_requests(change: dict[str, object]) -> None:
    args = dict(file="a.wav", revision="b.wav", start=0, end=1, out_file="page.html")
    with pytest.raises(Problem):
        run("audio_audition", args | change, sandbox=Path.cwd())


def test_json_for_agents_on_a_legacy_pipe(tmp_path: Path) -> None:
    output = subprocess.check_output(  # noqa: S603
        [
            sys.executable,
            "-c",
            "from flowmusic_cli.cli import emit; emit({'file':'音乐.wav'},True)",
        ],
        cwd=tmp_path,
        env=os.environ | {"PYTHONIOENCODING": "cp936"},
    )
    assert json.loads(output.decode("utf-8")) == {"file": "音乐.wav"}
