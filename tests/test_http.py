import asyncio
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from test_end_to_end import binary


def test_loopback_http(tmp_path: Path) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_hex(24)
    url = f"http://127.0.0.1:{port}/mcp"
    env = dict(os.environ, FLOWMUSIC_MCP_TOKEN=key, NO_PROXY="127.0.0.1", PYTHONUTF8="1")
    with subprocess.Popen(  # noqa: S603
        [binary(), "serve", "--port", str(port), "--root", str(tmp_path / "media")],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            with httpx.Client(trust_env=False, timeout=2) as local:
                for _ in range(120):
                    assert proc.poll() is None
                    try:
                        assert local.post(url, json={}).status_code == 401
                        break
                    except httpx.ConnectError:
                        time.sleep(0.1)
                else:
                    raise TimeoutError

            async def request() -> None:
                server = StreamableHttpTransport(url, headers={"Authorization": "Bearer " + key})
                async with Client(server, timeout=20) as client:
                    result = await client.call_tool("auth_status", {})
                    assert result.data["logged_in"] is False

            asyncio.run(request())
        finally:
            proc.terminate()
            proc.wait(10)
