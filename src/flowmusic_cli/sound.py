"""Local short-video mixing. All filter parameters are validated numeric values."""

import json
import math
import re
import shutil
import subprocess
import wave
from pathlib import Path
from uuid import uuid4

from .auth import Row
from .errors import invalid
from .manifest import Cue, Manifest
from .media import audio_info, available
from .no_replace_rename import publish
from .winsec import private_file

RATE = 48000
FORMATS = {".wav": "wav", ".mp3": "mp3", ".m4a": "mov", ".ogg": "ogg", ".flac": "flac"}


def binary() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise invalid("Install FFmpeg on PATH for local audio processing.")
    return exe


def execute(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    try:
        result = subprocess.run(  # noqa: S603
            [binary(), "-hide_banner", "-nostdin", "-nostats", *args],
            capture_output=True,
            timeout=180,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise invalid("FFmpeg timed out.") from None
    if result.returncode:
        raise invalid("Cannot decode or mix this audio with FFmpeg.")
    return result


def inputs(path: Path) -> list[str]:
    return ["-protocol_whitelist", "file", "-f", FORMATS[path.suffix.lower()], "-i", str(path)]


def inspect(path: Path, require_sound: bool = True) -> Row:
    length, mime = audio_info(path)
    if length > 1800:
        raise invalid("Audio exceeds 30 minutes.")
    result = execute([*inputs(path), "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"])
    levels = {
        k.decode(): float(v)
        for k, v in re.findall(rb"(max_volume|mean_volume):\s*(-?[\d.]+) dB", result.stderr)
    }
    if "max_volume" not in levels:
        raise invalid("Cannot measure audio.")
    silent = levels["max_volume"] <= -90
    if silent and require_sound:
        raise invalid("Silent audio. Choose another source.")
    return {
        "duration": length,
        "mime": mime,
        "silent": silent,
        "peak_dbfs": levels["max_volume"],
        "mean_dbfs": levels["mean_volume"],
    }


def write_pcm(path: Path, args: list[str] | bytes, seconds: float | None = None) -> Row:
    if path.suffix.lower() != ".wav":
        raise invalid("Use WAV for local PCM output.")
    available(path)
    tmp = path.with_name(uuid4().hex + ".wav")
    try:
        pcm = (
            args
            if isinstance(args, bytes)
            else execute([*args, "-ar", str(RATE), "-ac", "2", "-f", "s16le", "pipe:1"]).stdout
        )
        if seconds and len(pcm) != round(seconds * RATE) * 4:
            raise invalid("Unexpected mix duration.")
        with private_file(tmp) as stream, wave.open(stream, "wb") as wav:
            wav.setparams((2, 2, RATE, 0, "NONE", "NONE"))
            wav.writeframes(pcm)
        stats = inspect(tmp)
        publish(tmp, path)
        return {"path": str(path), "rate": RATE, "channels": 2} | stats
    finally:
        tmp.unlink(missing_ok=True)


def measure(path: Path, target: int = -16) -> Row:
    option = f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json"
    log = execute([*inputs(path), "-map", "0:a:0", "-af", option, "-f", "null", "-"]).stderr
    found = re.search(rb'\{\s*"input_i"[^{}]+\}', log)
    if not found:
        raise invalid("Could not read FFmpeg loudness report.")
    data = json.loads(found[0])
    fields = {
        "lufs": "input_i",
        "true_peak_dbtp": "input_tp",
        "range_lu": "input_lra",
        "threshold": "input_thresh",
        "offset": "target_offset",
    }
    return {
        key: num if math.isfinite(num := float(data[field])) else None
        for key, field in fields.items()
    }


def validate_audio(path: Path, seconds: int | None = None, lufs: int | None = None) -> Row:
    result = inspect(path, False)
    stats = measure(path, lufs or -16)
    issues: list[str] = []
    if result["silent"]:
        issues.append("silent")
    if stats["lufs"] is None:
        issues.append("unmeasurable_loudness")
    elif lufs is not None and abs(stats["lufs"] - lufs) > 1:
        issues.append("loudness")
    if stats["true_peak_dbtp"] is not None and stats["true_peak_dbtp"] > -1:
        issues.append("peak_above_minus_1_dbtp")
    if seconds is not None and abs(seconds - result["duration"]) > 0.01:
        issues.append("duration")
    return (
        result
        | {k: stats[k] for k in ("lufs", "true_peak_dbtp", "range_lu")}
        | {"passed": not issues, "issues": issues}
    )


def normalize(source: Path, target: Path, lufs: int) -> Row:
    if inspect(source)["duration"] > 300:
        raise invalid("Normalize up to 300 seconds.")
    m = measure(source, lufs)
    if None in m.values():
        raise invalid("Too short or too quiet to normalize.")
    filt = (
        f"loudnorm=I={lufs}:TP=-1.5:LRA=11:measured_I={m['lufs']}:"
        f"measured_TP={m['true_peak_dbtp']}:measured_LRA={m['range_lu']}:"
        f"measured_thresh={m['threshold']}:offset={m['offset']}:linear=true"
    )
    result = write_pcm(target, [*inputs(source), "-map", "0:a:0", "-af", filt, "-t", "300"])
    return result | validate_audio(target, lufs=lufs) | {"target_lufs": lufs}


STEREO = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


def section(index: int, c: Cue, exact: str) -> str:
    start = round(c.offset * RATE)
    frames = round((c.end - c.start) * RATE)
    delay = round(c.start * 1000)
    filters = [
        f"[{index}:a:0]{STEREO}",
        f"atrim=start_sample={start}:end_sample={start + frames}",
        "asetpts=PTS-STARTPTS",
        f"volume={c.gain_db}dB",
    ]
    if c.fade_in:
        filters.append(f"afade=t=in:ss=0:ns={round(c.fade_in * RATE)}")
    if c.fade_out:
        n = round(c.fade_out * RATE)
        filters.append(f"afade=t=out:ss={frames - n}:ns={n}")
    filters.append(f"adelay={delay}|{delay},{exact}[s{index}]")
    return ",".join(filters)


def mix(doc: Manifest, files: dict[str, Path], voice: Path | None, target: Path) -> Row:
    args: list[str] = []
    graph: list[str] = []
    count = len(doc.cues)
    frames = RATE * doc.project.seconds
    exact = f"apad=whole_len={frames},atrim=end_sample={frames}"
    for i, c in enumerate(doc.cues):
        path = files[c.track]
        duration = audio_info(path)[0]
        repeats = math.ceil((c.offset + c.end - c.start) / duration)
        if repeats > 1200:
            raise invalid("Music loop is too short.")
        args.extend(["-stream_loop", str(repeats), *inputs(path)])
        graph.append(section(i, c, exact))
    labels = "".join(f"[s{i}]" for i in range(count))
    graph.append(f"{labels}amix=inputs={count}:duration=longest,volume={count},{exact}[bed]")
    bed = "[bed]"
    if voice:
        args.extend(inputs(voice))
        graph.extend(
            [
                f"[{count}:a:0]{STEREO},asetpts=PTS-STARTPTS,{exact},asplit[side][speech]",
                "[bed][side]sidechaincompress=threshold=0.03:ratio=6:attack=12:release=260[duck]",
                "[duck][speech]amix=inputs=2,volume=2[full]",
            ]
        )
        bed = "[full]"
    # Compensate the 5 ms limiter lookahead on both old and new FFmpeg builds.
    graph.append(
        bed + "apad=pad_len=240,alimiter=attack=5:limit=0.88:level=0,"
        f"atrim=start_sample=239,asetpts=PTS-STARTPTS,{exact}[out]"
    )
    return write_pcm(
        target, [*args, "-filter_complex", ";".join(graph), "-map", "[out]"], doc.project.seconds
    )
