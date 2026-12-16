"""Check a uv source install and connect the selected agent without using an account."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ci.check_install import ROOT, VERSION, mcp, run
from dev.sync_skill import install

import flowmusic_cli
from flowmusic_cli.media import ffmpeg_path


def skills_dir(agent: str) -> Path:
    home = Path.home()
    if agent == "claude":
        return home / ".claude/skills"
    if agent == "antigravity":
        return home / ".gemini/config/skills"
    if agent == "codex":
        legacy = Path(os.environ.get("CODEX_HOME") or home / ".codex") / "skills"
        if (legacy / "flowmusic-cli/SKILL.md").is_file():
            return legacy
        return home / ".agents/skills"
    raise ValueError(agent)


def verify(binary: Path) -> dict[str, Any]:
    if Path(flowmusic_cli.__file__).resolve().parent != ROOT / "src/flowmusic_cli":
        raise SystemExit("Run inside this checkout with uv run --locked --no-dev.")
    with TemporaryDirectory(
        prefix="flowmusic-check-", ignore_cleanup_errors=os.name == "nt"
    ) as tmp:
        work = Path(tmp)
        if run(binary, "--version", cwd=work) != f"flowmusic, version {VERSION}":
            raise SystemExit("Unexpected version. Check the source environment.")
        catalog = json.loads(run(binary, "score", "styles", "--json", cwd=work))
        if not catalog.get("styles"):
            raise SystemExit("CLI JSON check failed.")
        count = asyncio.run(mcp(binary, work))
        ffmpeg = ffmpeg_path()
        if ffmpeg:
            run(
                Path(sys.executable),
                "-X",
                "utf8",
                "-I",
                "-B",
                str(ROOT / "examples/producer.py"),
                cwd=work,
            )
            if not (work / "producer-demo/review.html").is_file():
                raise SystemExit("Offline audio check failed.")
    return {
        "version": VERSION,
        "command": str(binary),
        "mcp_tools": count,
        "ffmpeg": ffmpeg,
        "audio_check": "passed" if ffmpeg else "skipped: FFmpeg missing",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--agent", choices=["codex", "claude", "antigravity", "mcp", "cli"])
    target.add_argument("--skills-dir", type=Path, help="Parent directory for a single skill")
    args = parser.parse_args()
    name = "Scripts/flowmusic.exe" if os.name == "nt" else "bin/flowmusic"
    binary = Path(sys.prefix) / name
    if sys.prefix == sys.base_prefix or not binary.is_file():
        raise SystemExit("Use uv run --locked --no-dev python scripts/install_agent.py")
    result = verify(binary)
    if args.agent == "mcp":
        directory = Path.home() / "Music/FlowMusic"
        result["mcpServers"] = {
            "flowmusic": {
                "command": str(binary),
                "args": ["--profile", "studio", "mcp", "run", "--root", str(directory)],
            }
        }
    elif args.agent != "cli":
        base = args.skills_dir or skills_dir(args.agent)
        source = (ROOT / "skills/flowmusic-cli/SKILL.md").read_text(encoding="utf-8")
        target_path = install(base.expanduser().absolute(), source, binary)
        result["skill"] = str(target_path)
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
