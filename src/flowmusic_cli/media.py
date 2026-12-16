import importlib
import math
import os
import shutil
import stat
import subprocess
import sys
import time
import wave
from contextlib import closing
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import urljoin
from uuid import uuid4

import httpx

from .api import Api, identifier, require
from .auth import Row
from .errors import Problem, invalid
from .no_replace_rename import publish
from .winsec import private_file

MIME = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
}
MAX = 150 * 1024 * 1024


def ffmpeg_path() -> str | None:
    name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    bundled = Path(sys.base_prefix) / "flowmusic-tools" / name
    if bundled.is_file() and os.access(bundled, os.X_OK):
        return str(bundled)
    found = shutil.which("ffmpeg")
    if found or sys.platform != "darwin":
        return found
    # GUI clients may start MCP without Homebrew's bin directory on PATH.
    for location in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if Path(location).is_file() and os.access(location, os.X_OK):
            return location
    return None


def safe_path(value: str, root: Path | None = None) -> Path:
    normalized = value.replace("/", "\\")
    if normalized.startswith(("\\\\", "\\??\\")) or "\x00" in value:
        raise invalid("Network and device paths are disabled.")
    win = PureWindowsPath(value)
    if root is None:
        return Path(value).expanduser().absolute()
    if (
        win.drive
        or win.root
        or any(
            p == ".."
            or ":" in p
            or p.endswith((" ", "."))
            or p.split(".")[0].lower()
            in {
                "con",
                "prn",
                "aux",
                "nul",
                *(f"com{i}" for i in range(10)),
                *(f"lpt{i}" for i in range(10)),
            }
            for p in win.parts
        )
    ):
        raise invalid("Use a relative path under the MCP media directory.")
    base = root.resolve()
    candidate = base
    for part in Path(value).parts:
        candidate = candidate / part
        try:
            props = candidate.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(props.st_mode) or getattr(props, "st_file_attributes", 0) & 0x400:
            raise invalid("MCP media paths cannot contain links or junctions.")
    candidate = candidate.resolve()
    if candidate == base or not candidate.is_relative_to(base):
        raise invalid("Outside the MCP media directory.")
    return candidate


def audio_info(path: Path) -> tuple[float, str]:
    suffix = path.suffix.lower()
    if suffix not in MIME or not path.is_file() or path.stat().st_size > MAX:
        raise invalid("Invalid audio file or format.")
    if suffix == ".wav":
        with wave.open(str(path), "rb") as wav:
            frames = wav.getnframes()
            length = frames / wav.getframerate()
            if frames:
                wav.setpos(frames - 1)
                if len(wav.readframes(1)) != wav.getnchannels() * wav.getsampwidth():
                    raise invalid("Incomplete WAV.")
    else:
        music: Any = importlib.import_module("mutagen").File(path)
        if not music or MIME[suffix] not in music.mime:
            raise invalid("Unexpected audio container.")
        length = float(music.info.length)
    if not math.isfinite(length) or length <= 0:
        raise invalid("Empty audio.")
    return length, MIME[suffix]


def check_url(url: str, clip: str, fmt: str) -> None:
    name = f"{identifier(clip)}.{fmt}"
    if url not in {
        f"https://media.flowmusic.app/clips/{name}",
        f"https://storage.googleapis.com/producer-app-public/clips/{name}",
    }:
        raise Problem("media_origin", "Unexpected media URL.", "media")


def fetch(client: httpx.Client, url: str, clip: str, fmt: str, temp: Path) -> None:
    for _ in range(4):
        check_url(url, clip, fmt)
        # Construct a fresh request so API cookies and Bearer headers cannot follow media.
        request = httpx.Request("GET", url)
        with closing(client.send(request, stream=True, follow_redirects=False)) as reply:
            if reply.is_redirect:
                url = urljoin(url, reply.headers["location"])
                continue
            require(reply, "media")
            with private_file(temp) as stream:
                for block in reply.iter_bytes():
                    if stream.tell() + len(block) > MAX:
                        raise invalid("Media exceeds size limit.")
                    stream.write(block)
            return
    raise Problem("redirect", "Too many media redirects.", "media")


def decode_stem(api: Api, item: Row, target: Path) -> None:
    ffmpeg = ffmpeg_path()
    if not ffmpeg:
        raise invalid("This stem is M4A only. Use --format m4a or install ffmpeg.")
    source = target.with_suffix(".m4a")
    try:
        fetch(api.client, item["audio_url"], item["id"], "m4a", source)
        audio_info(source)
        private_file(target).close()
        subprocess.run(  # noqa: S603
            [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-protocol_whitelist",
                "file",
                "-i",
                str(source),
                "-vn",
                "-c:a",
                "pcm_s16le",
                str(target),
            ],
            timeout=120,
            capture_output=True,
            check=True,
        )
    finally:
        source.unlink(missing_ok=True)


def trim_audio(source: Path, target: Path, duration: int) -> None:
    ffmpeg = ffmpeg_path()
    if not ffmpeg:
        raise invalid("Install ffmpeg to trim audio.")
    with private_file(target) as output:
        # ffmpeg requires a seekable file for M4A. Use the already reserved random target.
        output.flush()
    subprocess.run(  # noqa: S603
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-protocol_whitelist",
            "file",
            "-i",
            str(source),
            "-t",
            str(duration),
            "-vn",
            "-af",
            f"afade=t=out:st={duration - 1}:d=1",
            str(target),
        ],
        capture_output=True,
        timeout=120,
        check=True,
    )
    if abs(audio_info(target)[0] - duration) > 0.15:
        raise invalid("Trim verification failed.")


def destinations(base: Path, fmt: str) -> dict[str, Path]:
    return {
        ext: base.with_suffix("." + ext) for ext in (("wav", "m4a") if fmt == "both" else (fmt,))
    }


def available(path: Path) -> None:
    if path.exists() or path.is_symlink():
        raise invalid("Output already exists. Choose another path.")
    path.parent.mkdir(parents=True, exist_ok=True)


def silent_pcm(path: Path) -> bool:
    with wave.open(str(path), "rb") as wav:
        zero = b"\x80" if wav.getsampwidth() == 1 else b"\x00"
        while block := wav.readframes(65536):
            if block.strip(zero):
                return False
    return True


def download(
    api: Api, item: Row, fmt: str, path: Path, trim: int | None, *, stem: bool = False
) -> Row:
    available(path)
    clip = identifier(item["id"])
    temp = path.with_name(uuid4().hex + "." + fmt)
    shorter = path.with_name(uuid4().hex + "." + fmt)
    try:
        url = item.get("wav_url" if fmt == "wav" else "audio_url")
        decoded = False
        for attempt in range(3):
            try:
                if not url:
                    raise Problem("missing", "Missing media URL.", "media", status=404)
                fetch(api.client, url, clip, fmt, temp)
                break
            except Problem as exc:
                if not stem or fmt != "wav" or exc.status != 404:
                    raise
                decode_stem(api, item, temp)
                decoded = True
                break
            except httpx.TransportError:
                temp.unlink(missing_ok=True)
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
        seconds = audio_info(temp)[0]
        chosen = temp
        if trim and seconds > trim:
            trim_audio(temp, shorter, trim)
            chosen = shorter
        actual = audio_info(chosen)[0]
        silent = silent_pcm(chosen) if fmt == "wav" else None
        publish(chosen, path)
        return {
            "path": str(path),
            "clip_id": clip,
            "duration": actual,
            "source_duration": seconds,
            "source_format": "m4a" if decoded else fmt,
            "decoded": decoded,
            "silent": silent,
        }
    finally:
        temp.unlink(missing_ok=True)
        shorter.unlink(missing_ok=True)
