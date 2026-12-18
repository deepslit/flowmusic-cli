"""Isolated login completion, cancellation, timeout and profile ownership."""

import asyncio
import base64
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest
from playwright.async_api import Error

from flowmusic_cli.auth import COOKIE, SITE, Sessions, completed
from flowmusic_cli.commands import COMMANDS
from flowmusic_cli.config import load
from flowmusic_cli.errors import Problem
from flowmusic_cli.runtime import run


def encoded(**fields: object) -> str:
    data = {
        "user": {"id": str(UUID(int=2))},
        "access_token": "test-access",
        "refresh_token": "test-refresh",
        "expires_at": 4102444800,
    } | fields
    return "base64-" + base64.urlsafe_b64encode(json.dumps(data).encode()).decode().strip("=")


@pytest.mark.parametrize(
    "value",
    [
        "",
        "{unfinished",
        "base64-a",
        encoded(expires_at=1),
        encoded(refresh_token=""),
        encoded(access_token=123),
        encoded(user={"id": str(UUID(int=2)), "is_anonymous": True}),
    ],
)
def test_no_premature_login(value: str) -> None:
    assert completed({COOKIE: value}) is None


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    monkeypatch.setenv("FLOWMUSIC_CHROME_PATH", sys.executable)
    pw = MagicMock()
    ctx = MagicMock()
    ctx.pages = [AsyncMock()]
    ctx.cookies = AsyncMock(return_value=[])
    ctx.__aenter__.return_value = ctx
    ctx.launch = AsyncMock(return_value=ctx)
    pw.__aenter__.return_value.chromium.launch_persistent_context = ctx.launch
    monkeypatch.setattr("playwright.async_api.async_playwright", lambda: pw)
    return ctx


def test_login_waits_for_both_parts_and_exits(
    browser: MagicMock, capsys: pytest.CaptureFixture[str]
) -> None:
    cookie = encoded()
    first = {"name": COOKIE + ".0", "value": cookie[:18]}
    second = {"name": COOKIE + ".1", "value": cookie[18:]}
    browser.cookies.side_effect = [[], [first], [first, second]]
    with (
        patch("flowmusic_cli.auth.asyncio.sleep", new_callable=AsyncMock),
        patch("flowmusic_cli.auth.read_chrome") as reopen,
    ):
        result = run("auth_login", {}, profile="studio")
    assert result == {
        "profile": "studio",
        "logged_in": True,
        "expired": False,
        "expires_at": 4102444800,
    }
    browser.__aexit__.assert_awaited_once()
    assert browser.launch.await_args.kwargs["chromium_sandbox"] is True
    assert browser.launch.await_args.kwargs["headless"] is False
    assert browser.launch.await_args.kwargs["executable_path"] == sys.executable
    assert not browser.launch.await_args.args[0].exists()
    browser.pages[0].goto.assert_awaited_once_with(SITE, wait_until="commit")
    assert all(call.args == (SITE,) for call in browser.cookies.await_args_list)
    reopen.assert_not_called()
    assert Sessions(load("studio")).read()["user_id"] == str(UUID(int=2))
    assert not Sessions(load()).path.exists()
    assert "auth_login" not in COMMANDS
    output = capsys.readouterr()
    assert not output.out and "automatically" in output.err
    assert cookie not in output.err and "test-access" not in output.err


def test_closed_window_leaves_current_session_intact(browser: MagicMock, logged: Sessions) -> None:
    before = logged.path.read_bytes()

    def close(_: str) -> list[object]:
        browser.pages.clear()
        raise Error("browser closed")

    browser.cookies.side_effect = close
    with pytest.raises(Problem, match="closed") as exc:
        run("auth_login", {})
    assert exc.value.charged == "no"
    browser.__aexit__.assert_awaited_once()
    assert logged.path.read_bytes() == before


def test_timeout_closes_only_the_temporary_context(browser: MagicMock, logged: Sessions) -> None:
    async def pending(_: str) -> None:
        await asyncio.Event().wait()

    browser.cookies.side_effect = pending
    before = logged.path.read_bytes()
    with pytest.raises(Problem, match="timed out") as exc:
        run("auth_login", {"timeout": 1})
    browser.__aexit__.assert_awaited_once()
    assert exc.value.charged == "no" and logged.path.read_bytes() == before


def test_wrong_account_not_saved(browser: MagicMock, logged: Sessions) -> None:
    browser.cookies.return_value = [{"name": COOKIE, "value": encoded()}]
    with pytest.raises(Problem, match="different profile"):
        run("auth_login", {})
    assert logged.read()["user_id"] == str(UUID(int=1))
    browser.__aexit__.assert_awaited_once()


def test_manual_timeout_does_not_read_profile(browser: MagicMock) -> None:
    with (
        patch(
            "flowmusic_cli.auth.subprocess.run", side_effect=subprocess.TimeoutExpired("chrome", 2)
        ) as p,
        patch("flowmusic_cli.auth.read_chrome") as read,
    ):
        with pytest.raises(Problem, match="timed out"):
            run("auth_login", {"manual": True, "timeout": 2})
    assert p.call_args.kwargs["timeout"] == 2
    read.assert_not_called()
    browser.__aenter__.assert_not_awaited()


def test_browser_launch_failure_is_redacted(browser: MagicMock, tmp_path: Path) -> None:
    browser.pages[0].goto.side_effect = Error(str(tmp_path) + "?sensitive")
    with pytest.raises(Problem, match="--manual") as exc:
        run("auth_login", {})
    assert "sensitive" not in str(exc.value.result())
