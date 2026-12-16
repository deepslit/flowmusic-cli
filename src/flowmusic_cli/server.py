import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from fastmcp import FastMCP
from fastmcp.server.auth.providers.jwt import StaticTokenVerifier

from .auth import Row
from .commands import COMMANDS, PAID, signature
from .config import load
from .errors import Problem, invalid
from .media import safe_path
from .runtime import run


def create_server(
    profile: str | None,
    env_file: str | None,
    root: Path,
    *,
    allow_generation: bool,
    token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> FastMCP:
    auth = (
        StaticTokenVerifier(tokens={token: {"client_id": "local", "scopes": []}}) if token else None
    )
    server = FastMCP("flowmusic", strict_input_validation=True, mask_error_details=True, auth=auth)

    def make(name: str) -> Callable[..., Row]:
        def tool(**kwargs: Any) -> Row:
            try:
                can_spend = name in {"score_run", "batch_run", "batch_campaign"} and not kwargs.get(
                    "dry_run"
                )
                if (
                    name in PAID | {"clips_privacy", "data_resume", "data_repair"} or can_spend
                ) and not allow_generation:
                    raise invalid("Restart the server with --allow-generation to enable writes.")

                return run(
                    name,
                    kwargs,
                    profile=profile,
                    env_file=env_file,
                    sandbox=root,
                    transport=transport,
                )
            except Problem as exc:
                return exc.result()

        tool.__name__ = name
        sig = signature(COMMANDS[name][1])
        tool.__signature__ = sig
        tool.__annotations__ = {k: v.annotation for k, v in sig.parameters.items()} | {
            "return": sig.return_annotation
        }
        return tool

    for name, (desc, _) in COMMANDS.items():
        server.tool(make(name), name=name, description=desc)
    return server


def start(
    profile: str | None, env_file: str | None, port: int | None, allow: bool, root: str | None
) -> None:
    cfg = load(profile, env_file)
    folder = safe_path(root or str(cfg.output)).resolve()
    if folder == folder.parent or cfg.root.resolve().is_relative_to(folder):
        raise invalid("Choose a dedicated media directory outside the configuration tree.")
    if folder.is_relative_to(cfg.root.resolve()):
        raise invalid("MCP media directory overlaps private data.")
    token = os.getenv("FLOWMUSIC_MCP_TOKEN") if port else None
    if port and (not token or len(token) < 32):
        raise invalid(
            "Set FLOWMUSIC_MCP_TOKEN to a private random token of at least 32 characters."
        )
    server = create_server(cfg.profile, env_file, folder, allow_generation=allow, token=token)
    if port:
        server.run(transport="http", host="127.0.0.1", port=port, show_banner=False)
    else:
        server.run(transport="stdio", show_banner=False)
