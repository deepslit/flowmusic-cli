import base64
import json
import shutil
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from test_pipeline import sample

from flowmusic_cli.auth import Sessions
from flowmusic_cli.errors import Problem
from flowmusic_cli.media import audio_info, trim_audio
from flowmusic_cli.runtime import run
from flowmusic_cli.store import Store


def test_gemini_independent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    def handler(req: httpx.Request) -> httpx.Response:
        assert "authorization" not in req.headers and req.headers["x-goog-api-key"] == "fake-key"
        assert json.loads(req.content)["model"] == "lyria-4"
        data = base64.b64encode(sample()).decode()
        return httpx.Response(
            200,
            json={
                "steps": [{"type": "model_output", "content": [{"type": "audio", "data": data}]}]
            },
        )

    result = run(
        "generate", {"provider": "gemini", "prompt": "p"}, transport=httpx.MockTransport(handler)
    )
    assert Path(result["files"][0]["path"]).read_bytes() == sample()


def test_ffmpeg(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg unavailable")
    source = tmp_path / "long.wav"
    source.write_bytes(sample())
    target = tmp_path / "short.wav"
    trim_audio(source, target, 1)
    assert audio_info(target)[0] == 1 and audio_info(source)[0] == 2


@pytest.mark.parametrize("route", ["models", "credits", "clips_list", "clips_show"])
def test_invalid_json(logged: Sessions, route: str) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="{")

    with pytest.raises(Problem) as err:
        run(
            route,
            {"clip": "test"} if route == "clips_show" else {},
            transport=httpx.MockTransport(handler),
        )
    assert err.value.code == "protocol" and err.value.charged == "no"


def test_expired_read(logged: Sessions) -> None:
    routes: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        routes.append(req.url.path)
        if req.url.path == "/auth/v1/token":
            return httpx.Response(
                200,
                json={"access_token": "fresh", "refresh_token": "second", "expires_at": 4102444800},
            )
        if req.headers["authorization"] != "Bearer fresh":
            return httpx.Response(401)
        return httpx.Response(200, json={"models": []})

    with patch("flowmusic_cli.auth.public_key", return_value="public"):
        run("models", {}, transport=httpx.MockTransport(handler))
    assert routes == ["/__api/models", "/auth/v1/token", "/__api/models"]


def test_usage_without_n_plus_one(logged: Sessions) -> None:
    store = Store(logged.cfg.directory)
    with store.open() as db:
        db.executemany(
            "INSERT INTO operations(id,kind,status,info) VALUES(?,?,?,?)",
            [(str(i), "generate", "DONE", "{}") for i in range(50)],
        )
        db.executemany("INSERT INTO clips VALUES(?,?)", [(str(i), "same") for i in range(50)])
    assert store.usage()["unique_assets"] == 1
    assert len(store.rows(100)) == 50
