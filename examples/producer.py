"""Hear a local arrangement change without signing in, uploading or rendering online."""

import math
import struct
import wave
from pathlib import Path

from flowmusic_cli.runtime import run

RATE = 24000
NOTES = [62, 66, 69, 73, 74, 73, 69, 66, 71, 69, 66, 64, 62, 64, 66, 69]


def part(path: Path, revision: bool) -> None:
    with path.open("xb") as stream, wave.open(stream, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        for i, note in enumerate(NOTES):
            beat = bytearray()
            pluck = revision and 4 <= i < 12
            for n in range(RATE // 2):
                t = n / RATE
                angle = math.tau * t * 440 * 2 ** ((note - 69) / 12)
                bass = math.sin(math.tau * t * (73.42 if i < 8 else 98))
                attack = min(1, t * 140, (0.5 - t) * 120)
                lead = math.sin(angle) + (0.46 if pluck else 0.12) * math.sin(2 * angle)
                voice = math.exp((-10 if pluck else -3) * t) * lead
                mix = attack * (voice + 0.32 * bass * math.exp(-4 * t))
                beat.extend(struct.pack("<h", round(14500 * mix)))
            wav.writeframes(beat)


def main() -> None:
    folder = Path("producer-demo")
    if folder.exists():
        raise SystemExit("Use a fresh directory to avoid replacing producer-demo.")
    folder.mkdir()
    part(folder / "original.wav", False)
    part(folder / "revision.wav", True)
    result = run(
        "audio_audition",
        {
            "file": str(folder / "original.wav"),
            "revision": str(folder / "revision.wav"),
            "start": 2.0,
            "end": 6.0,
            "context": 1.5,
            "out_file": str(folder / "review.html"),
        },
    )
    print(result["preview"])


if __name__ == "__main__":
    main()
