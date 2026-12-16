import json
import re
import tomllib
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .auth import Row
from .compose import text_file
from .errors import invalid
from .media import available, safe_path
from .no_replace_rename import publish
from .presets import STYLES
from .winsec import private_file


class Strict(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, allow_inf_nan=False, str_strip_whitespace=True
    )


class Project(Strict):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    seconds: int = Field(ge=1, le=300)
    style: str
    voice: str | None = Field(None, min_length=1)


class Track(Strict):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    source: str | None = Field(None, min_length=1)
    asset: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")
    prompt: str | None = Field(None, min_length=1, max_length=2000)
    bpm: int = Field(ge=20, le=300)
    duration: int = Field(45, ge=45, le=300)


class Cue(Strict):
    track: str
    label: str = Field(min_length=1, max_length=100)
    start: float = Field(ge=0, lt=300)
    end: float = Field(gt=0, le=300)
    offset: float = Field(0, ge=0, le=300)
    gain_db: float = Field(-12, ge=-60, le=6)
    fade_in: float = Field(0, ge=0, le=30)
    fade_out: float = Field(0, ge=0, le=30)


class Manifest(Strict):
    project: Project
    tracks: list[Track] = Field(min_length=1, max_length=20)
    cues: list[Cue] = Field(default_factory=list[Cue], max_length=32)

    def check(self, batch: bool) -> None:
        if self.project.style not in STYLES:
            raise invalid("Unknown video style.")
        ids = {t.id for t in self.tracks}
        if len({t.id.lower() for t in self.tracks}) != len(self.tracks):
            raise invalid("Track IDs must be unique ignoring case.")
        for name in ids | {self.project.name}:
            if re.fullmatch("con|prn|aux|nul|com[0-9]|lpt[0-9]", name, re.I):
                raise invalid("Reserved file name.")
        if any(sum(map(bool, (t.prompt, t.source, t.asset))) != 1 for t in self.tracks):
            raise invalid("Provide exactly one source, asset or prompt per track.")
        if not batch and ids != {cue.track for cue in self.cues}:
            raise invalid("Every track must be used and all cues must refer to known tracks.")
        last = 0.0
        for c in self.cues:
            if c.track not in ids or not last <= c.start < c.end <= self.project.seconds:
                raise invalid("Check cue order, track, overlap and project duration.")
            if (
                round((c.end - c.start) * 1000) < 1
                or c.fade_in + c.fade_out > c.end - c.start + 1e-8
            ):
                raise invalid("Cue too short or fades overlap.")
            if any(round(n, 3) != n for n in (c.start, c.end, c.offset, c.fade_in, c.fade_out)):
                raise invalid("Use millisecond precision.")
            last = c.end

    def timeline(self) -> list[Row]:
        bpm = {t.id: t.bpm for t in self.tracks}
        result: list[Row] = []
        for cue in self.cues:
            step = 60 / bpm[cue.track]
            phase = (-cue.offset) % step
            if step - phase < 1e-7:
                phase = 0
            beats = [
                round(cue.start + phase + i * step, 3)
                for i in range(int((cue.end - cue.start) / step) + 1)
                if round(cue.start + phase + i * step, 3) < cue.end
            ]
            result.append(cue.model_dump() | {"target_bpm": bpm[cue.track], "beat_hints": beats})
        return result


def parse(raw: str, batch: bool = False) -> Manifest:
    try:
        doc = Manifest.model_validate(tomllib.loads(raw))
    except tomllib.TOMLDecodeError:
        raise invalid("Invalid TOML manifest.") from None
    except ValidationError as exc:
        loc = ".".join(map(str, exc.errors()[0]["loc"]))
        raise invalid("Invalid manifest field " + loc) from None
    doc.check(batch)
    return doc


def template(p: Row) -> str:
    style = STYLES[p["style"]]
    seconds = p["seconds"]

    def quote(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    lines = [
        "[project]",
        "name = " + quote(p["name"]),
        "style = " + quote(p["style"]),
        f"seconds = {seconds}",
    ]
    if "voice" in p:
        lines.append("voice = " + quote(p["voice"]))
    lines.extend(["", "[[tracks]]", 'id = "bed"', f"bpm = {style.bpm}"])
    if "asset" in p:
        if "source" in p:
            raise invalid("Choose either source or asset.")
        lines.append("asset = " + quote(p["asset"]))
    elif "source" in p:
        lines.append("source = " + quote(p["source"]))
    else:
        prompt = (
            f"{p.get('topic', style.name)}。{style.sound}。"
            f"段落走向 {style.sections}。纯音乐，无人声。"
        )
        lines.extend(["prompt = " + quote(prompt), f"duration = {max(45, seconds)}"])
    times = [0.0, *(round(seconds * x / 100, 3) for x in style.cuts), float(seconds)]
    for i, label in enumerate(style.sections.split("/")):
        start, end = times[i : i + 2]
        lines.extend(
            [
                "",
                "[[cues]]",
                'track = "bed"',
                "label = " + quote(label),
                f"start = {start}",
                f"end = {end}",
                f"offset = {start}",
                f"gain_db = {style.gains[i]}",
            ]
        )
        fade = round(min(0.6, (end - start) * 0.4), 3)
        if i == 0:
            lines.append(f"fade_in = {fade}")
        if i == 3:
            lines.append(f"fade_out = {fade}")
    raw = "\n".join(lines) + "\n"
    parse(raw)
    return raw


def variations(doc: Manifest, raw: str) -> list[Manifest]:
    if not re.fullmatch(r"[0-9]{1,3}(,[0-9]{1,3}){0,9}", raw):
        raise invalid("Provide up to ten comma-separated integer lengths.")
    lengths = [int(n) for n in raw.split(",")]
    if len(set(lengths)) != len(lengths) or not all(1 <= n <= 300 for n in lengths):
        raise invalid("Use distinct lengths between 1 and 300 seconds.")
    results: list[Manifest] = []
    for length in lengths:
        ratio = length / doc.project.seconds
        cut = doc.model_copy(deep=True)
        cut.project.seconds = length
        for c in cut.cues:
            if c.start == c.offset:
                c.offset = round(c.start * ratio, 3)
            c.start = round(c.start * ratio, 3)
            c.end = round(c.end * ratio, 3)
            c.fade_in = round(c.fade_in * min(1, ratio), 3)
            c.fade_out = round(c.fade_out * min(1, ratio), 3)
        cut.check(False)
        results.append(cut)
    return results


def save_new(target: Path, data: bytes) -> None:
    available(target)
    tmp = target.with_name(uuid4().hex + ".tmp")
    try:
        with private_file(tmp) as f:
            f.write(data)
        publish(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def manifest_path(value: str, root: Path | None) -> Path:
    path = safe_path(value, root)
    if path.suffix.lower() != ".toml":
        raise invalid("Use a .toml manifest.")
    return path


def load_manifest(path: Path, batch: bool) -> Manifest:
    try:
        return parse(text_file(path), batch)
    except UnicodeError:
        raise invalid("Use UTF-8 TOML.") from None


def local(value: str, parent: Path, root: Path | None) -> Path:
    if root:
        safe_path(value, root)
        return safe_path(str(parent.relative_to(root) / value), root)
    safe_path(value)
    return safe_path(str(parent / value))
