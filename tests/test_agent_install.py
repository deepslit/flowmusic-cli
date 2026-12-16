import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sync_skill import MARKER, install

from flowmusic_cli.commands import COMMANDS

ROOT = Path(__file__).resolve().parents[1]


def test_only_requested_skill_and_idempotent_update(tmp_path: Path) -> None:
    base = tmp_path / "音乐 skills"
    binary = Path(sys.executable)
    skill = install(base, "one", binary)
    assert skill == base / "flowmusic-cli/SKILL.md"
    before = skill.stat().st_mtime_ns
    assert install(base, "one", binary).stat().st_mtime_ns == before
    install(base, "two", binary)
    assert skill.read_text("utf-8").startswith("two")
    edited = skill.read_text("utf-8").replace("two", "my notes")
    skill.write_text(edited, encoding="utf-8")
    with pytest.raises(SystemExit, match="modified"):
        install(base, "three", binary)
    assert skill.read_text("utf-8") == edited


def test_preserve_unmanaged_and_migrate_legacy(tmp_path: Path) -> None:
    skill = tmp_path / "flowmusic-cli/SKILL.md"
    skill.parent.mkdir()
    skill.write_text("user skill", encoding="utf-8")
    with pytest.raises(SystemExit, match="unmanaged"):
        install(tmp_path, "managed", Path(sys.executable))
    assert skill.read_text("utf-8") == "user skill"
    legacy = "prior\n" + MARKER + "\nLocal executable is `old`.\n"
    skill.write_text(legacy, encoding="utf-8")
    install(tmp_path, "new", Path(sys.executable))
    assert skill.with_suffix(".md.previous").read_text("utf-8") == legacy


def test_agent_source_setup(tmp_path: Path) -> None:
    # Run in a separate directory with no existing accounts or agent settings.
    home = tmp_path / "test user"
    home.mkdir()
    config = tmp_path / "home"
    env = os.environ | {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "CODEX_HOME": str(home / ".codex"),
    }
    result = subprocess.check_output(  # noqa: S603
        [sys.executable, str(ROOT / "scripts/install_agent.py"), "--agent", "codex"],
        cwd=tmp_path,
        env=env,
        timeout=120,
    )
    info = json.loads(result)
    assert info["mcp_tools"] == len(COMMANDS)
    assert Path(info["command"]).is_file()
    path = home / ".agents/skills/flowmusic-cli/SKILL.md"
    assert Path(info["skill"]) == path
    assert info["command"] in path.read_text("utf-8")
    assert not (home / ".claude").exists() and not (home / ".gemini").exists()
    assert not config.exists()
