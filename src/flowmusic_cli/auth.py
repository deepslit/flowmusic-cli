import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from uuid import UUID

import httpx

from .config import Config
from .errors import Problem, invalid
from .lease import lease
from .winsec import atomic

SITE = "https://www.flowmusic.app"
SB = "https://sb.flowmusic.app"
COOKIE = "sb-sb-auth-token"
Row = dict[str, Any]


def missing() -> Problem:
    return Problem("auth", "Run flowmusic auth login for this profile.").free()


def decode(cookies: dict[str, str]) -> Row:
    raw = cookies.get(COOKIE) or "".join(
        cookies.get(f"{COOKIE}.{n}", "") for n in range(len(cookies))
    )
    raw = unquote(raw)
    if not raw:
        raise missing()
    if raw.startswith("base64-"):
        raw = base64.urlsafe_b64decode(raw[7:] + "===").decode()
    return minimal(json.loads(raw))


def minimal(data: Row) -> Row:
    result: Row = {
        "user_id": str(UUID(data["user"]["id"])) if "user" in data else str(UUID(data["user_id"])),
        "expires_at": int(data["expires_at"]),
    }
    for key in ("access_token", "refresh_token", "provider_token", "provider_refresh_token"):
        if data.get(key):
            result[key] = data[key]
    if not result.get("access_token") or not result.get("refresh_token"):
        raise missing()
    return result


def read_chrome(profile: Path, chrome: str) -> Row:
    from playwright.sync_api import sync_playwright

    if not profile.is_dir():
        raise missing()
    with (
        sync_playwright() as pw,
        pw.chromium.launch_persistent_context(
            profile, executable_path=chrome, headless=True
        ) as context,
    ):
        return decode({c.get("name", ""): c.get("value", "") for c in context.cookies(SITE)})


def chrome_path() -> str:
    override = os.environ.get("FLOWMUSIC_CHROME_PATH")
    paths: list[Path] = []
    if override:
        custom = Path(override).expanduser()
        if not custom.is_absolute():
            raise invalid("FLOWMUSIC_CHROME_PATH must be absolute.")
        paths.append(custom)
    else:
        if sys.platform == "darwin":
            bundle = Path("Google Chrome.app/Contents/MacOS/Google Chrome")
            paths.extend([Path("/Applications") / bundle, Path.home() / "Applications" / bundle])
        elif sys.platform == "win32":
            paths.extend(
                Path(os.environ[k]) / "Google/Chrome/Application/chrome.exe"
                for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
                if os.environ.get(k)
            )
        names = ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser")
        paths.extend(Path(exe) for name in names if (exe := shutil.which(name)))
    for path in paths:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise invalid("Install Chrome or set FLOWMUSIC_CHROME_PATH to its executable.")


def interactive() -> Row:
    chrome = chrome_path()
    print("Sign in to Flow Music, then close the new Chrome window.", file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="flowmusic-login-") as tmp:
        subprocess.run(  # noqa: S603
            [
                chrome,
                "--user-data-dir=" + tmp,
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
                SITE,
            ],
            check=True,
        )  # noqa: S603
        return read_chrome(Path(tmp), chrome)


def public_key(client: httpx.Client) -> str:
    page = client.get(SITE + "/")
    page.raise_for_status()
    app = re.search(r"/_next/static/chunks/pages/_app-[a-f0-9]+\.js", page.text)
    if app:
        script = client.get(SITE + app[0])
        script.raise_for_status()
        match = re.search(r'"https://sb\.flowmusic\.app","([\w.-]{20,})"', script.text)
        if match:
            return match[1]
    raise Problem("auth", "Cannot find public Supabase configuration.").free()


class Sessions:
    def __init__(self, config: Config):
        self.cfg = config
        self.path = config.directory / "session.json"
        self.lock = config.directory / "session.lock"

    def read(self) -> Row:
        if not self.path.is_file():
            raise missing()
        return minimal(json.loads(self.path.read_bytes()))

    def bind(self, user_id: str) -> None:
        marker = self.path.with_name("owner.sha256")
        digest = hashlib.sha256(user_id.encode()).hexdigest().encode()
        if marker.exists():
            if marker.read_bytes() != digest:
                raise invalid("This profile belongs to another account. Choose a new profile.")
        elif not self.path.exists() and self.path.with_name("catalog.sqlite").exists():
            from .store import Store

            if Store(self.path.parent).rows(limit=1):
                raise invalid("Legacy history has no verified owner. Use a new profile.")
            atomic(marker, digest)
        else:
            atomic(marker, digest)

    def save(self, data: Row) -> None:
        current = minimal(data)
        if self.path.exists() and current["user_id"] != self.read()["user_id"]:
            raise invalid("Use a different profile name for a different account.")
        self.bind(current["user_id"])
        atomic(self.path, json.dumps(current).encode())

    def login(self) -> Row:
        with lease(self.lock):
            self.save(interactive())
        return self.status()

    def status(self) -> Row:
        status: Row = {"profile": self.cfg.profile, "logged_in": self.path.exists()}
        if self.path.exists():
            expires = self.read()["expires_at"]
            status.update(expires_at=expires, expired=expires <= time.time())
        return status

    def logout(self) -> Row:
        with lease(self.lock):
            if self.path.exists():
                self.bind(self.read()["user_id"])
            self.path.unlink(missing_ok=True)
        return self.status()

    def session(
        self, client: httpx.Client, *, stale: str | None = None, force: bool = False
    ) -> Row:
        with lease(self.lock):
            data = self.read()
            if stale and data["access_token"] != stale:
                return data
            if not force and stale is None and data["expires_at"] > time.time() + 90:
                return data
            key = public_key(client)
            response = client.post(
                SB + "/auth/v1/token?grant_type=refresh_token",
                headers={"apikey": key},
                json={"refresh_token": data["refresh_token"]},
            )
            if not response.is_success:
                raise missing()
            fresh: Row = response.json()
            if not fresh.get("access_token") or not fresh.get("refresh_token"):
                raise missing()
            merged = data | {k: v for k, v in fresh.items() if v is not None}
            if "expires_at" not in fresh:
                merged["expires_at"] = time.time() + int(fresh["expires_in"])
            self.save(merged)
            return minimal(merged)
