"""Move a shared cue boundary to the preceding bed's nearest pulse."""

import json
import math
from pathlib import Path

from .api import Api
from .auth import Row
from .errors import invalid
from .manifest import Cue, Manifest, load_manifest, local, manifest_path, parse, save_new
from .media import audio_info, safe_path
from .rhythm import rhythm
from .score import entries


def serialize(doc: Manifest) -> bytes:
    def lines(title: str, data: Row) -> list[str]:
        return (
            [title]
            + [
                key + " = " + json.dumps(v, ensure_ascii=False)
                for key, v in data.items()
                if v is not None
            ]
            + [""]
        )

    result = lines("[project]", doc.project.model_dump())
    for t in doc.tracks:
        result.extend(lines("[[tracks]]", t.model_dump()))
    for cue in doc.cues:
        result.extend(lines("[[cues]]", cue.model_dump()))
    raw = "\n".join(result)
    if parse(raw) != doc:
        raise invalid("Failed to verify aligned timeline.")
    return raw.encode()


def move(left: Cue, right: Cue, points: list[float], length: float, window: float) -> bool:
    if left.end != right.start or not points:
        return False
    end = left.offset + left.end - left.start
    cycle = math.floor(end / length)
    offsets = [
        round(point + n * length - end, 3)
        for n in range(max(0, cycle - 1), cycle + 2)
        for point in points
    ]
    delta = min(offsets, key=abs)
    if abs(delta) > window or not delta:
        return False
    new = round(left.end + delta, 3)
    if new - left.start < max(0.001, left.fade_in + left.fade_out):
        return False
    if right.end - new < max(0.001, right.fade_in + right.fade_out):
        return False
    if left.track == right.track and abs(end - right.offset) < 0.0001:
        if not 0 <= right.offset + delta <= 300:
            return False
        right.offset = round(right.offset + delta, 3)
    left.end = right.start = new
    return True


def align(api: Api, p: Row, root: Path | None) -> Row:
    path = manifest_path(p["file"], root)
    target = manifest_path(p["out_file"], root)
    if target.parent != path.parent:
        raise invalid("Save beside the source TOML to keep relative audio paths valid.")
    doc = load_manifest(path, False)
    folder = (
        safe_path(p["out_dir"], root)
        if "out_dir" in p
        else local(doc.project.name, root or api.cfg.output, root)
    )
    tracks = entries(api, doc, folder, path.parent, root)
    if any(t.action not in {"local", "reuse"} for t in tracks):
        raise invalid("Alignment requires existing tracks. No generation submitted.")
    grids = {t.track.id: rhythm(t.path) for t in tracks}
    lengths = {t.track.id: audio_info(t.path)[0] for t in tracks}
    changes: list[Row] = []
    for left, right in zip(doc.cues[:-1], doc.cues[1:], strict=True):
        old = left.end
        if move(
            left, right, grids[left.track][p["mode"]], lengths[left.track], p["window_ms"] / 1000
        ):
            changes.append({"label": right.label, "previous": old, "start": right.start})
    doc.check(False)
    save_new(target, serialize(doc))
    return {
        "manifest": str(target),
        "changes": changes,
        "mode": p["mode"],
        "no_grid": [k for k, v in grids.items() if not v[p["mode"]]],
    }
