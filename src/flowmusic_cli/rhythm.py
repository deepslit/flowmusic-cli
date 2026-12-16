"""Detect transients and estimate a steady pulse without a model or network."""

import csv
import io
import math
import statistics
import sys
from array import array
from pathlib import Path

from .auth import Row
from .errors import invalid
from .manifest import save_new
from .media import audio_info
from .sound import execute, inputs


def onsets(path: Path) -> list[tuple[int, float]]:
    # Decode 10 ms frames. Compress energy before differencing so quiet hits count too.
    raw = execute(
        [
            *inputs(path),
            "-map",
            "0:a:0",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-t",
            "300",
            "-f",
            "s16le",
            "pipe:1",
        ]
    ).stdout
    samples = array("h", raw)
    if sys.byteorder != "little":
        samples.byteswap()
    energy = [
        math.sqrt(sum(map(abs, samples[i : i + 80])) / 80) for i in range(0, len(samples) - 79, 80)
    ]
    if not energy:
        return []
    limit = max(1.0, max(energy) * 0.085)
    strength = [
        max(0.0, value - min(energy[max(0, i - 3) : i] or [0.0])) for i, value in enumerate(energy)
    ]
    hits: list[tuple[int, float]] = []
    for i, score in enumerate(strength):
        if score < limit or score < max(strength[max(0, i - 3) : i + 4]):
            continue
        window = strength[max(0, i - 25) : i + 26]
        if score < statistics.median(window) * 2.5 + limit * 0.3:
            continue
        # Locate the attack, not the loudest frame within the next 30 ms.
        attack = i
        while attack > max(0, i - 3) and strength[attack - 1] >= score * 0.45:
            attack -= 1
        if hits and attack - hits[-1][0] < 9:
            if hits[-1][1] < score:
                hits[-1] = (attack, score)
        else:
            hits.append((attack, score))
    return hits


def pulse(hits: list[tuple[int, float]], duration: float) -> Row:
    result: Row = {
        "estimated_bpm": None,
        "confidence": 0.0,
        "beats": [],
        "onsets": [i / 100 for i, _ in hits],
    }
    if len(hits) < 5 or duration < 2:
        return result
    # Compare weighted consecutive and multi-beat lags. Refine phase over the whole track.
    histogram = [0.0] * 405
    for idx, (i, weight) in enumerate(hits):
        for j, w in hits[idx + 1 : idx + 46]:
            lag = j - i
            if lag > 400:
                break
            histogram[lag] += min(weight, w)

    def fit(period: float) -> float:
        score = 0.0
        for multiple in (1, 2, 3, 4):
            center = period * multiple
            score += (
                sum(
                    histogram[k] * max(0.0, 1 - abs(center - k) / 4)
                    for k in range(round(center) - 4, round(center) + 5)
                )
                / multiple
            )
        return score

    best = max(range(32, 101), key=fit)
    top = sorted(hits, key=lambda hit: hit[1], reverse=True)[:500]
    total = sum(w for _, w in top)

    def phase_fit(period: float) -> tuple[float, float, float]:
        angles = [(i * math.tau / period, w) for i, w in top]
        x = sum(math.cos(a) * w for a, w in angles)
        y = sum(math.sin(a) * w for a, w in angles)
        phase = (math.atan2(y, x) / math.tau % 1) * period
        return math.hypot(x, y) / total, period, phase

    confidence, period, phase = max(phase_fit(best + i / 100) for i in range(-100, 101))
    if phase > period - 0.5:
        phase = 0.0
    grid = [
        round((phase + n * period) / 100, 3)
        for n in range(int(duration * 100 / period) + 1)
        if round((phase + n * period) / 100, 3) < duration
    ]
    occupied = {
        round((i - phase) / period) for i, _ in hits if abs(math.remainder(i - phase, period)) < 4
    }
    coverage = len(occupied) / max(1, len(grid))
    confidence = min(1.0, confidence * min(1.0, coverage * 1.5))
    result["confidence"] = round(confidence, 3)
    if confidence >= 0.35 and coverage >= 0.3:
        result.update(estimated_bpm=round(6000 / period, 2), beats=grid)
    return result


def rhythm(path: Path) -> Row:
    duration = audio_info(path)[0]
    if duration > 300:
        raise invalid("Beat analysis supports up to 300 seconds.")
    return pulse(onsets(path), duration)


def markers(cues: list[Row], analysis: Row) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["seconds", "kind", "label"])
    rows: list[tuple[float, str, str]] = []
    for cue in cues:
        label = str(cue["label"])
        if label.lstrip().startswith(("=", "+", "-", "@")):
            label = "'" + label
        rows.append((cue["start"], "cue", label))
        rows.append((cue["end"], "end", label))
    for key in ("beats", "onsets"):
        rows.extend((s, key, str(i)) for i, s in enumerate(analysis[key], 1))
    writer.writerows(sorted(rows))
    return stream.getvalue().encode("utf-8-sig")


def beats(path: Path, target: Path | None) -> Row:
    data = rhythm(path)
    if target:
        if target.suffix.lower() != ".csv":
            raise invalid("Use a CSV file for beat markers.")
        save_new(target, markers([], data))
        data["csv"] = str(target)
    return data
