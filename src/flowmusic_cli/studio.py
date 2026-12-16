"""Offline music tools, including stem mixes and a repeatable crossfaded loop."""

import sys
import tomllib
from array import array
from pathlib import Path

from pydantic import Field

from .auth import Row
from .compose import text_file
from .errors import invalid
from .manifest import Strict, local, manifest_path
from .media import safe_path
from .rhythm import beats
from .sound import RATE, STEREO, execute, inputs, inspect, normalize, validate_audio, write_pcm


class Layer(Strict):
    source: str = Field(min_length=1)
    gain_db: float = Field(0, ge=-60, le=6)
    mute: bool = False
    solo: bool = False
    delay_ms: int = Field(0, ge=0, le=300000)


class Mix(Strict):
    layers: list[Layer] = Field(min_length=1, max_length=16)
    seconds: int | None = Field(None, ge=1, le=300)


def remix(file: Path, target: Path, root: Path | None) -> Row:
    try:
        doc = Mix.model_validate(tomllib.loads(text_file(file)))
    except (UnicodeError, tomllib.TOMLDecodeError):
        raise invalid("Expected a UTF-8 TOML mix.") from None
    solo = any(track.solo for track in doc.layers)
    args: list[str] = []
    graph: list[str] = []
    skipped: list[int] = []
    length = 0.0
    for number, track in enumerate(doc.layers, 1):
        path = local(track.source, file.parent, root)
        if track.mute or (solo and not track.solo):
            continue
        info = inspect(path, False)
        if info["silent"]:
            skipped.append(number)
            continue
        index = len(graph)
        delay = track.delay_ms
        if doc.seconds and delay >= doc.seconds * 1000:
            raise invalid("Layer starts beyond mix.")
        length = max(length, info["duration"] + delay / 1000)
        args.extend(inputs(path))
        graph.append(
            f"[{index}:a:0]{STEREO},asetpts=PTS-STARTPTS,"
            f"volume={track.gain_db}dB,adelay={delay}|{delay}[a{index}]"
        )
    count = len(graph)
    if not count:
        raise invalid("All layers are muted or silent.")
    if not doc.seconds and length > 300:
        raise invalid("Specify up to 300 seconds to mix.")
    frames = round((doc.seconds or length) * RATE)
    for i in range(count):
        graph[i] = graph[i].removesuffix(f"[a{i}]") + (
            f",apad=whole_len={frames},atrim=end_sample={frames}[a{i}]"
        )
    labels = "".join(f"[a{i}]" for i in range(count))
    graph.append(
        f"{labels}amix=inputs={count},volume={count},apad=pad_len=240,"
        f"alimiter=attack=5:limit=0.88:level=0,atrim=start_sample=239:"
        f"end_sample={frames + 239},asetpts=PTS-STARTPTS[out]"
    )
    return write_pcm(
        target, [*args, "-filter_complex", ";".join(graph), "-map", "[out]"], doc.seconds
    ) | {"mixed_layers": count, "silent_layers_skipped": skipped}


def loop(source: Path, target: Path, seconds: int, crossfade_ms: int) -> Row:
    duration = inspect(source)["duration"]
    fade = round(crossfade_ms * RATE / 1000)
    frames = seconds * RATE
    if duration > 300 or duration * RATE < fade * 2 + 1:
        raise invalid("Use up to 300 seconds and a crossfade shorter than half the audio.")
    data = execute(
        [
            *inputs(source),
            "-map",
            "0:a:0",
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-t",
            "300",
            "-f",
            "s16le",
            "pipe:1",
        ]
    ).stdout
    width = 2 * fade
    samples = array("h", data)
    if sys.byteorder != "little":
        samples.byteswap()
    if len(samples) <= 2 * width:
        raise invalid("Not enough samples for crossfade.")
    if seconds * 4 * RATE > len(data):
        for i in range(width):
            ratio = (i // 2) / fade
            samples[i - width] = round(samples[i - width] * (1 - ratio) + samples[i] * ratio)
        body = samples[width:]
        samples.extend(body * ((frames * 2 - len(samples) + len(body) - 1) // len(body)))
    del samples[frames * 2 :]
    for i in range(24000):
        samples[-1 - i] = round(samples[-1 - i] * (i // 2) / 12000)
    if sys.byteorder != "little":
        samples.byteswap()
    return write_pcm(target, samples.tobytes(), seconds)


def extract(path: Path, target: Path, p: Row) -> Row:
    begin, end, attack, release = (
        round(p[k] * RATE) for k in ("start", "end", "fade_in", "fade_out")
    )
    frames = end - begin
    if (
        not 0 < frames <= 300 * RATE
        or attack + release > frames
        or end > round(inspect(path)["duration"] * RATE)
    ):
        raise invalid("Check range, 300 second cut limit and fade lengths.")
    filt = f"{STEREO},atrim=start_sample={begin}:end_sample={end},asetpts=PTS-STARTPTS"
    if attack:
        filt += f",afade=t=in:ss=0:ns={attack}"
    if release:
        filt += f",afade=t=out:ss={frames - release}:ns={release}"
    return write_pcm(target, [*inputs(path), "-map", "0:a:0", "-af", filt], frames / RATE)


def studio(kind: str, p: Row, root: Path | None) -> Row:
    path = safe_path(p["file"], root)
    target = safe_path(p["out_file"], root) if "out_file" in p else None
    if kind == "audio_beats":
        return beats(path, target)
    if kind == "audio_inspect":
        return inspect(path, False)
    if kind == "audio_validate":
        return validate_audio(path, p.get("seconds"), p.get("lufs"))
    if not target:
        raise invalid("Output file required.")
    if kind == "audio_audition":
        from .audition import audition

        return audition(path, safe_path(p["revision"], root), target, p)
    if kind == "audio_cut":
        return extract(path, target, p)
    if kind == "audio_loop":
        return loop(path, target, p["seconds"], p["crossfade_ms"])
    if kind == "audio_remix":
        return remix(manifest_path(p["file"], root), target, root)
    if kind == "audio_normalize":
        return normalize(path, target, p["lufs"])
    raise invalid("Unknown local audio tool.")
