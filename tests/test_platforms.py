import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from flowmusic_cli.auth import chrome_path, interactive
from flowmusic_cli.errors import Problem
from flowmusic_cli.media import ffmpeg_path


def test_override_for_both_login_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    override = Path(sys.executable)
    monkeypatch.setenv("FLOWMUSIC_CHROME_PATH", str(override))
    with (
        patch("flowmusic_cli.auth.subprocess.run") as launch,
        patch("flowmusic_cli.auth.read_chrome", return_value={"expires_at": 4102444800}) as read,
    ):
        interactive(manual=True)
        assert launch.call_args.args[0][0] == read.call_args.args[1] == str(override)
        profile = read.call_args.args[0]
        assert f"--user-data-dir={profile}" in launch.call_args.args[0]
        assert not profile.exists()
    monkeypatch.setenv("FLOWMUSIC_CHROME_PATH", "local/chrome")
    with pytest.raises(Problem):
        chrome_path()


@pytest.mark.parametrize("command", ["google-chrome-stable", "chromium"])
def test_linux_discovery(command: str) -> None:
    def find(name: str) -> str | None:
        return sys.executable if name == command else None

    with patch("flowmusic_cli.auth.sys.platform", "linux"), patch("shutil.which", side_effect=find):
        assert chrome_path() == str(Path(sys.executable))


@pytest.mark.parametrize("exe", ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"])
def test_gui_homebrew(exe: str) -> None:
    def present(path: Path) -> bool:
        return path.as_posix() == exe

    with (
        patch("flowmusic_cli.media.sys.platform", "darwin"),
        patch("shutil.which", return_value=None),
        patch.object(Path, "is_file", present),
        patch("os.access", return_value=True),
    ):
        assert ffmpeg_path() == exe
