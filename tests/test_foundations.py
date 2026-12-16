import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from flowmusic_cli.auth import Sessions
from flowmusic_cli.config import load
from flowmusic_cli.errors import Problem
from flowmusic_cli.media import safe_path
from flowmusic_cli.no_replace_rename import publish
from flowmusic_cli.redaction import clean
from flowmusic_cli.runtime import run
from flowmusic_cli.winsec import atomic


def test_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    run("config_set", {"key": "model", "value": "lyria3.5"})
    assert load().values["MODEL"] == "lyria3.5"
    Path(".env").write_text("FLOWMUSIC_MODEL=lyria4")
    Path("override").write_text("FLOWMUSIC_MODEL=lyria3-pro")
    assert load().values["MODEL"] == "lyria4"
    assert load(env_file="override").values["MODEL"] == "lyria3-pro"
    monkeypatch.setenv("FLOWMUSIC_MODEL", "lyria3.5")
    assert load(env_file="override").values["MODEL"] == "lyria3.5"
    assert load(env_file="override", MODEL="lyria4").values["MODEL"] == "lyria4"
    with pytest.raises(Problem):
        load(env_file="missing")
    monkeypatch.setenv("FLOWMUSIC_TIMEOUT", "wrong")
    run("config_unset", {"key": "model"})
    assert run("config_list", {}) == {}


@pytest.mark.parametrize(
    "path",
    [
        r"\\evil\share\a",
        "//evil/share",
        r"\??\C:\a",
        r"\\?\C:\a",
        r"C:\a",
        r"..\a",
        "file:ads",
        "CON.txt",
    ],
)
def test_before_resolve(path: str, tmp_path: Path) -> None:
    with patch.object(os.path, "realpath", side_effect=AssertionError):
        with pytest.raises(Problem):
            safe_path(path, tmp_path)


def test_no_replace(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    atomic(a, b"new")
    atomic(b, b"old")
    with pytest.raises(FileExistsError):
        publish(a, b)
    assert b.read_bytes() == b"old"


def test_protected(tmp_path: Path) -> None:
    with patch.object(subprocess, "check_output", wraps=subprocess.check_output) as spy:
        atomic(tmp_path / "a", b"one")
        atomic(tmp_path / "a", b"two")
        assert spy.call_count <= 1
    if sys.platform == "win32":
        import importlib

        sec = importlib.import_module("win32security")
        acl = sec.GetFileSecurity(str(tmp_path / "a"), 4).GetSecurityDescriptorDacl()
        assert acl.GetAceCount() == 1
    else:
        assert (tmp_path / "a").stat().st_mode & 0o077 == 0


def test_refresh_exclusion(logged: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def key(client: httpx.Client) -> str:
        return "public"

    monkeypatch.setattr("flowmusic_cli.auth.public_key", key)

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        return httpx.Response(
            200, json={"access_token": "new", "refresh_token": "rotated", "expires_at": 4102444800}
        )

    def work(_: int) -> str:
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            return logged.session(client, stale="dummy")["access_token"]

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(work, range(4))) == ["new"] * 4
    assert calls == ["POST"]
    assert logged.read()["provider_token"] == "original"  # noqa: S105
    assert logged.lock.exists()


def test_secrets() -> None:
    value = {
        "Authorization": "bad",
        "apikey": "bad",
        "cookie": "bad",
        "provider_refresh_token": "bad",
        "safe": ["Bearer bad", "eyJabc.bad.foo", "refresh_token=bad", "bad@example.org"],
    }
    assert "bad" not in str(clean(value))
