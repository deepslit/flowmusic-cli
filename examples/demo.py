"""Synthesize a short original cue and export three local cuts. No account required."""

import argparse
import math
import struct
import wave
from pathlib import Path

from flowmusic_cli.media import ffmpeg_path
from flowmusic_cli.runtime import run

RATE = 24000
BEAT = 60 / 96
CHORDS = [(50, 57, 60, 65), (43, 55, 59, 64), (48, 55, 59, 62), (45, 52, 55, 60)]
NOTES = [74, 69, 72, 76, 71, 67, 69, 74, 72, 67, 64, 71, 69, 64, 67, 72]


def pluck(note: int, t: float) -> float:
    angle = math.tau * 440 * 2 ** ((note - 69) / 12) * t
    envelope = (1 - math.exp(-140 * t)) * math.exp(-3 * t)
    return envelope * (math.sin(angle) + 0.25 * math.sin(2.002 * angle))


def compose(path: Path) -> None:
    # Four bars of electric piano, a syncopated high line and a soft kick.
    with path.open("xb") as stream, wave.open(stream, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        for beat, note in enumerate(NOTES):
            chord = CHORDS[beat // 4]
            phrase = bytearray()
            for n in range(round(BEAT * RATE)):
                t = n / RATE
                delay = 0.12 if beat % 2 else 0.0
                lead = pluck(note, t - delay) if t >= delay else 0.0
                keys = sum(pluck(k, t) for k in chord[1:]) if beat % 2 == 0 else 0.0
                bass = pluck(chord[0] - 12, t)
                kick = math.sin(math.tau * (55 * t + 2 * (1 - math.exp(-48 * t)))) * math.exp(
                    -14 * t
                )
                mix = 0.23 * lead + 0.085 * keys + 0.28 * bass + 0.20 * kick
                phrase.extend(struct.pack("<h", round(26000 * mix * min(1.0, (BEAT - t) * 40))))
            wav.writeframes(phrase)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zh", action="store_true", help="Use Chinese cue labels.")
    args = parser.parse_args()
    if not ffmpeg_path():
        parser.error("Use the portable archive or install FFmpeg on PATH.")
    folder = Path("demo-zh" if args.zh else "demo")
    if folder.exists():
        parser.error(f"{folder} already exists. Run in a fresh directory.")
    folder.mkdir()
    compose(folder / "bed.wav")
    file = folder / "daybreak.toml"
    run("score_template", {"file": str(file), "source": "bed.wav", "style": "travel"})
    if not args.zh:
        raw = file.read_text(encoding="utf-8")
        for old, new in zip(
            ("地标", "在路上", "大景揭晓", "余晖"),
            ("First light", "On the road", "Wide shot", "Afterglow"),
            strict=True,
        ):
            raw = raw.replace(old, new)
        file.write_text(raw, encoding="utf-8")
    result = run(
        "score_pack",
        {"file": str(file), "out_dir": str(folder), "out_file": str(folder / "daybreak.zip")},
    )
    print(result["preview"])
    print(result["package"])


if __name__ == "__main__":
    main()
