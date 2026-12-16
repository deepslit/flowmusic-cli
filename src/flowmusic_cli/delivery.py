"""Portable audio review packages. Only selected mixdowns and their metadata leave the edit."""

import json
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from .auth import Row
from .errors import invalid
from .media import available
from .no_replace_rename import publish
from .rhythm import markers, rhythm
from .sound import validate_audio
from .store import digest
from .winsec import private_file


def encode(value: Row) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode()


def package(bundle: Row, target: Path) -> Row:
    available(target)
    tmp = target.with_name(uuid4().hex + ".tmp")
    page = Path(bundle["preview"])
    reports: list[Row] = []
    try:
        with private_file(tmp) as stream, ZipFile(stream, "w", ZIP_DEFLATED) as archive:
            archive.write(page, page.name)
            for cut in bundle["cuts"]:
                wav = Path(cut["audio"]["path"])
                name = wav.stem.removesuffix("-mix")
                check = validate_audio(wav, cut["seconds"])
                grid = rhythm(wav)
                stamp = digest(wav)
                if stamp != json.loads(Path(cut["timeline"]).read_bytes())["wav_sha256"]:
                    raise invalid("Mix changed during export.")
                archive.write(wav, wav.name)
                archive.writestr(name + "-markers.csv", markers(cut["cues"], grid))
                archive.writestr(
                    name + "-timeline.json",
                    encode(
                        {
                            "seconds": cut["seconds"],
                            "cues": cut["cues"],
                            "beat_source": cut["beat_source"],
                            "detected": grid,
                            "wav_sha256": stamp,
                        }
                    ),
                )
                reports.append(
                    {
                        "file": wav.name,
                        "sha256": stamp,
                        "quality": check,
                        "estimated_bpm": grid["estimated_bpm"],
                        "confidence": grid["confidence"],
                    }
                )
            archive.writestr("report.json", encode({"mixes": reports}))
        with ZipFile(tmp) as check_zip:
            if check_zip.testzip():
                raise invalid("Package failed CRC check.")
        publish(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return {"package": str(target), "sha256": digest(target), "quality": reports}
