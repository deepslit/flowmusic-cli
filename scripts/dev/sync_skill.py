"""Install a managed copy of this repository's skill. Never replace unrelated content."""

import argparse
import hashlib
import os
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[2]
MARKER = "<!-- flowmusic-cli managed copy -->"


def linked(path: Path) -> bool:
    try:
        flags = getattr(path.lstat(), "st_file_attributes", 0)
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(flags & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def fingerprint(body: str) -> str:
    return "<!-- sha256 " + hashlib.sha256(body.encode()).hexdigest() + " -->"


def install(base: Path, source: str, binary: Path | None = None) -> Path:
    target = base / "flowmusic-cli" / "SKILL.md"
    if any(linked(p) for p in (base, target.parent, target)):
        raise SystemExit(f"Refusing to follow a linked skill path at {target}")
    binary = binary or ROOT / ".venv" / (
        "Scripts/flowmusic.exe" if os.name == "nt" else "bin/flowmusic"
    )
    if not binary.is_file():
        raise SystemExit("Run uv sync --locked first.")
    if any(c in str(binary) for c in ("\n", "\r", "`")):
        raise SystemExit("Choose a checkout path without newlines or backticks.")
    body = source.rstrip() + "\n\n" + MARKER + "\nLocal executable is `" + str(binary) + "`.\n"
    content = body + fingerprint(body) + "\n"
    target.parent.mkdir(exist_ok=True, parents=True)
    if target.exists():
        old = target.read_text(encoding="utf-8")
        if old == content:
            return target
        if MARKER not in old:
            raise SystemExit(f"Existing unmanaged skill at {target}")
        text, _, signature = old.rstrip("\n").rpartition("\n")
        if signature.startswith("Local executable is `") and signature.endswith("`."):
            # Preserve a legacy managed copy, which had no content checksum.
            with target.with_suffix(".md.previous").open("xb") as backup:
                backup.write(target.read_bytes())
        elif signature != fingerprint(text + "\n"):
            raise SystemExit(f"Preserving locally modified skill at {target}")
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(content.encode())
    try:
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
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
