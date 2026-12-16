"""Run the installed entry point against an ephemeral HTTP origin with fake sessions."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from flowmusic_cli.auth import Sessions


class Origin(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = {
            "/__api/models": {"models": [{"public_name": "Lyria 4"}]},
            "/__api/billing/credits": {
                "data": {"tokens_remaining": 1200, "credits_remaining": 100}
            },
            "/__api/billing/subscription": {"data": {"subscription_tier": "free"}},
        }.get(self.path)
        if not body or self.headers.get("Authorization") != "Bearer dummy":
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())


def binary() -> str:
    executable = shutil.which("flowmusic", path=str(Path(sys.executable).parent))
    if not executable:
        pytest.fail("Install the editable package with uv sync.")
    return executable


def cli(args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [binary(), *args], capture_output=True, encoding="utf-8", timeout=30, env=env
    )


def test_loopback(logged: Sessions, tmp_path: Path) -> None:
    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        # Only these test subprocesses see the fixture origin. The package has no URL override.
        (tmp_path / "sitecustomize.py").write_text(
            "import flowmusic_cli.api as api\n"
            f"api.BASE='http://127.0.0.1:{server.server_port}/__api/'\n"
        )
        env = dict(os.environ, PYTHONPATH=str(tmp_path), NO_PROXY="127.0.0.1", PYTHONUTF8="1")
        try:
            result = cli(["credits", "--json", "--profile", "default"], env)
            assert result.returncode == 0, result.stderr
            assert json.loads(result.stdout)["tokens_remaining"] == 1200
            failure = cli(["generate", "--duration", "sensitive", "--json"], env)
            assert failure.returncode == 2 and "sensitive" not in failure.stdout + failure.stderr
            transport = StdioTransport(
                command=binary(), args=["mcp", "run"], env=env, cwd=str(tmp_path), keep_alive=False
            )

            async def verify() -> None:
                async with Client(transport, timeout=30) as client:
                    result = await client.call_tool("models", {})
                    assert result.data["models"][0]["public_name"] == "Lyria 4"
                    disabled = await client.call_tool("generate", {"prompt": "offline"})
                    assert disabled.data["error"]["charged"] == "no"

            asyncio.run(verify())
        finally:
            server.shutdown()
            thread.join(5)
