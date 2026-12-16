"""Smoke-test the distribution outside the checkout, with no user profiles or media."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tomllib
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from flowmusic_cli.commands import COMMANDS

ROOT = Path(__file__).resolve().parents[2]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def isolated(work: Path) -> dict[str, str]:
    clean = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("FLOWMUSIC_")
        and k not in {"PYTHONPATH", "PYTHONHOME", "GEMINI_API_KEY", "VIRTUAL_ENV"}
    }
    return clean | {"FLOWMUSIC_HOME": str(work / "config"), "PYTHONUTF8": "1"}


def run(binary: Path, *args: str, cwd: Path) -> str:
    return subprocess.run(  # noqa: S603
        [str(binary), *args],
        env=isolated(cwd),
        cwd=cwd,
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        timeout=240,
    ).stdout.strip()


async def mcp(binary: Path, work: Path) -> int:
    transport = StdioTransport(
        command=str(binary),
        args=["mcp", "run", "--root", str(work / "audio")],
        env=isolated(work),
        cwd=str(work),
        keep_alive=False,
    )
    async with Client(transport, timeout=45) as client:
        names = {tool.name for tool in await client.list_tools()}
        if names != set(COMMANDS):
            raise RuntimeError("Installed MCP tools differ from the CLI registry.")
        result = await client.call_tool("score_styles", {})
        if len(result.data["styles"]) != 24:
            raise RuntimeError("Unexpected MCP style catalog.")
        return len(names)


def smoke(binary: Path, python: Path, work: Path, demo: Path = ROOT / "examples/demo.py") -> None:
    if run(binary, "--version", cwd=work) != f"flowmusic, version {VERSION}":
        raise RuntimeError("Installed version does not match project.")
    run(python, "-X", "utf8", "-I", "-B", str(demo), cwd=work)
    with ZipFile(work / "demo/daybreak.zip") as archive:
        if archive.testzip() or len(archive.namelist()) != 11:
            raise RuntimeError("Bad ZIP.")
        for n in (15, 30, 60):
            with archive.open(f"daybreak-{n}s-mix.wav") as stream, wave.open(stream) as audio:
                if (audio.getnframes(), audio.getframerate(), audio.getnchannels()) != (
                    n * 48000,
                    48000,
                    2,
                ):
                    raise RuntimeError("Wrong audio format or duration.")
    report = json.loads(
        run(
            binary,
            "audio",
            "validate",
            "demo/daybreak-15s-mix.wav",
            "--seconds",
            "15",
            "--json",
            cwd=work,
        )
    )
    if report["silent"] or report["duration"] != 15:
        raise RuntimeError("Invalid mix.")
    asyncio.run(mcp(binary, work))
    print(f"Verified {VERSION} CLI, MCP stdio, three WAV lengths and ZIP integrity.")


def install(work: Path) -> tuple[Path, Path]:
    tool = shutil.which("uv")
    if not tool:
        raise RuntimeError("Install uv.")
    uv = Path(tool)
    venv = work / "venv"
    run(uv, "venv", str(venv), "--python", sys.executable, cwd=ROOT)
    exe = venv / ("Scripts" if os.name == "nt" else "bin")
    suffix = ".exe" if os.name == "nt" else ""
    python = exe / ("python" + suffix)
    run(uv, "build", "--wheel", "--out-dir", str(work / "wheel"), cwd=ROOT)
    wheel = next((work / "wheel").glob("*.whl"))
    deps = work / "requirements.txt"
    run(uv, "export", "--locked", "--no-dev", "--no-emit-project", "-o", str(deps), cwd=ROOT)
    run(
        uv,
        "pip",
        "install",
        "--python",
        str(python),
        "--require-hashes",
        "--no-deps",
        "-r",
        str(deps),
        cwd=work,
    )
    run(uv, "pip", "install", "--python", str(python), "--no-deps", str(wheel), cwd=work)
    return exe / ("flowmusic" + suffix), python


if __name__ == "__main__":
    # Windows can hold a native extension open briefly when the stdio child exits.
    with TemporaryDirectory(prefix="Flow Music ", ignore_cleanup_errors=os.name == "nt") as folder:
        root = Path(folder).resolve()
        smoke(*install(root), root)
