import os
from collections.abc import Generator
from pathlib import Path
from uuid import UUID

import pytest

from flowmusic_cli.auth import Sessions
from flowmusic_cli.config import load
from flowmusic_cli.winsec import sid


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Generator[None, None, None]:
    sid.cache_clear()
    for name in os.environ:
        if name.startswith("FLOWMUSIC_") or name == "GEMINI_API_KEY":
            monkeypatch.delenv(name)
    monkeypatch.setenv("FLOWMUSIC_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("FLOWMUSIC_OUTPUT", str(tmp_path / "out"))
    monkeypatch.chdir(tmp_path)
    yield
    sid.cache_clear()


@pytest.fixture
def logged() -> Sessions:
    sessions = Sessions(load())
    sessions.save(
        {
            "user_id": str(UUID(int=1)),
            "expires_at": 4102444800,
            "access_token": "dummy",
            "refresh_token": "first",
            "provider_token": "original",
        }
    )
    return sessions
