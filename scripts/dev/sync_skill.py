"""Install a managed copy of this repository's skill. Never replace unrelated content."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MARKER = "<!-- flowmusic-cli managed copy -->"


def install(base: Path, source: str) -> Path:
    target = base / "flowmusic-cli" / "SKILL.md"
    if target.is_symlink() or target.parent.is_symlink():
        raise SystemExit("Refusing to follow a linked skill directory")
    if target.exists() and MARKER not in target.read_text(encoding="utf-8"):
        raise SystemExit(f"Existing unmanaged skill at {target}")
    target.parent.mkdir(exist_ok=True, parents=True)
    binary = (
        ROOT / ".venv" / ("Scripts/flowmusic.exe" if sys.platform == "win32" else "bin/flowmusic")
    )
    content = source + "\n" + MARKER + "\nLocal executable is `" + str(binary) + "`.\n"
    target.write_text(content, encoding="utf-8")
    if target.read_text(encoding="utf-8") != content:
        raise OSError("Skill verification failed")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--codex-home", type=Path, default=Path(os.getenv("CODEX_HOME", Path.home() / ".codex"))
    )
    args = parser.parse_args()
    source = (ROOT / "skills/flowmusic-cli/SKILL.md").read_text(encoding="utf-8")
    for base in [
        args.codex_home / "skills",
        Path.home() / ".claude/skills",
        Path.home() / ".gemini/antigravity/skills",
    ]:
        print(install(base, source))


if __name__ == "__main__":
    main()
