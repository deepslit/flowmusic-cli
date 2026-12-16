"""Exercise production HTTP handling against scripted failure responses."""

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from flowmusic_cli.api import Api
from flowmusic_cli.auth import Sessions
from flowmusic_cli.cli import cli
from flowmusic_cli.commands import COMMANDS
from flowmusic_cli.errors import Problem
from flowmusic_cli.media import safe_path
from flowmusic_cli.runtime import run

ROUTES = [
    ("GET", "billing/credits", False),
    ("GET", "billing/subscription", False),
    ("GET", "models", False),
    ("GET", "clips/user/self", False),
    ("POST", "clips", False),
    ("PATCH", "clips/song", False),
    ("POST", "producer/tool-call", True),
    ("POST", "conversation", True),
    ("GET", "audio-create-song-status/op", False),
    ("POST", "producer/upload-audio", True),
    ("GET", "producer/upload-audio/ref/upload-check-status", False),
    ("POST", "producer/upload-audio/ref/confirm", True),
]


@pytest.mark.parametrize(("method", "route", "paid"), ROUTES)
@pytest.mark.parametrize("status", [401, 402, 403, 422, 429, 500, 200])
def test_route_errors(logged: Sessions, method: str, route: str, paid: bool, status: int) -> None:
    requests: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests.append(req.url.path)
        if req.url.path == "/auth/v1/token":
            return httpx.Response(
                200,
                json={
                    "access_token": "second",
                    "refresh_token": "rotated",
                    "expires_at": 4102444800,
                },
            )
        assert req.method == method and req.url.path == "/__api/" + route
        return httpx.Response(status, text="ignored private message")

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        patch("flowmusic_cli.auth.public_key", return_value="key"),
    ):
        with pytest.raises(Problem) as caught:
            Api(logged.cfg, client).call(route, method=method, possibly_billed=paid)
    assert len(requests) == (3 if status == 401 and not paid else 1)
    assert caught.value.code == "protocol" if status == 200 else caught.value.status == status
    assert "ignored" not in str(caught.value.result())
    if paid:
        assert caught.value.charged == "maybe" and not caught.value.retryable


def test_retry_after_is_reported_not_resubmitted() -> None:
    from flowmusic_cli.api import require

    with pytest.raises(Problem) as exc:
        require(httpx.Response(429, headers={"Retry-After": "15"}), "producer/tool-call")
    assert exc.value.retry_after_seconds == 15 and not exc.value.retryable


def test_cli_registry() -> None:
    import click

    for name, (_, params) in COMMANDS.items():
        names = name.split("_")
        cmd = cli.commands[names[0]]
        if len(names) > 1:
            assert isinstance(cmd, click.Group)
            cmd = cmd.commands[names[1]]
        assert {p.name for p in cmd.params} == set(params)
        for spec in cmd.params:
            assert spec.name
            param = params[spec.name]
            if param.choices:
                assert isinstance(spec.type, click.Choice)
                assert tuple(spec.type.choices) == param.choices
            if param.bounds:
                assert isinstance(spec.type, click.IntRange | click.FloatRange)
                assert (spec.type.min, spec.type.max) == param.bounds


def test_sandbox_root(tmp_path: Path) -> None:
    for name in ("", ".", "folder/..", ".."):
        with pytest.raises(Problem):
            safe_path(name, tmp_path)


def test_stream_replay(logged: Sessions) -> None:
    requests: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests.append(req.method)
        if len(requests) == 1:
            raise httpx.ReadError("broken")
        return httpx.Response(200, text='event: message\ndata: {"parts":[]}\n\nevent: final\n\n')

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert list(Api(logged.cfg, client).stream("xyz")) == [("message", {"parts": []})]
    assert requests == ["GET", "GET"]


def test_proxy_and_config(logged: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    with httpx.Client() as client:
        assert client.trust_env
    with (
        patch("flowmusic_cli.api.time.sleep"),
        patch.object(httpx.Client, "request", side_effect=httpx.ProxyError("proxy:private")),
    ):
        with pytest.raises(Problem) as caught:
            run("models", {})
    assert caught.value.retryable and "private" not in json.dumps(caught.value.result())
