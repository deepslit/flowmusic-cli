import json
import math
import re
import time
from collections.abc import Iterator
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from .auth import SITE, Row, Sessions
from .config import Config
from .errors import Problem, invalid

BASE = SITE + "/__api/"
MODELS = {"lyria4": "Lyria 4", "lyria3.5": "Lyria 3.5", "lyria3-pro": "Lyria 3 Pro"}


def identifier(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value):
        raise invalid("Invalid identifier.")
    return value


def retry_after(value: str | None) -> int | None:
    if not value:
        return None
    if re.fullmatch("[0-9]{1,9}", value):
        return int(value)
    try:
        return max(0, math.ceil(parsedate_to_datetime(value).timestamp() - time.time()))
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def require(response: httpx.Response, route: str) -> None:
    if response.is_success:
        return
    status = response.status_code
    code = {
        401: "auth",
        402: "balance",
        403: "permission",
        404: "missing",
        422: "validation",
        429: "rate_limit",
    }.get(status, "http")
    if not response.is_stream_consumed:
        response.read()
    if re.search(r"insufficient (credits|tokens)|not enough (credits|tokens)", response.text, re.I):
        code = "balance"
    raise Problem(
        code,
        f"Flow Music returned HTTP {status}.",
        route,
        status=status,
        retry_after_seconds=retry_after(response.headers.get("Retry-After")),
    )


def frames(lines: Iterator[str]) -> Iterator[tuple[str, Row]]:
    name = "message"
    data: list[str] = []
    for line in lines:
        if not line:
            if name == "final":
                return
            if data:
                yield name, json.loads("\n".join(data))
            name, data = "message", []
        elif line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].lstrip())
    if data:
        yield name, json.loads("\n".join(data))


class Api:
    def __init__(self, cfg: Config, client: httpx.Client):
        self.sessions = Sessions(cfg)
        self.cfg = cfg
        self.client = client
        self.limit = int(cfg.values["TIMEOUT"])

    def call(self, route: str, *, method: str = "GET", possibly_billed: bool, **kwargs: Any) -> Row:
        session = self.sessions.session(self.client)
        for attempt in range(2):
            token = session["access_token"]
            for retry in range(3):
                try:
                    response = self.client.request(
                        method,
                        BASE + route,
                        headers=self.headers(token),
                        follow_redirects=False,
                        **kwargs,
                    )
                    break
                except httpx.TransportError as exc:
                    if retry == 2 or possibly_billed or (method != "GET" and route != "clips"):
                        raise Problem(
                            "network", "Transport error: " + type(exc).__name__, route
                        ) from None
                    time.sleep(1 + retry)
            else:
                raise Problem("network", "Connection failed.", route)
            if response.status_code == 401 and not possibly_billed and not attempt:
                session = self.sessions.session(self.client, stale=token)
                continue
            require(response, route)
            try:
                return response.json()
            except ValueError:
                raise Problem("protocol", "Expected JSON.", route) from None
        raise Problem("auth", "Please sign in again.", route)

    def headers(self, token: str) -> dict[str, str]:
        return {"Authorization": "Bearer " + token, "Referer": SITE + "/", "Origin": SITE}

    def get(self, route: str, **params: Any) -> Row:
        return self.call(route, possibly_billed=False, params=params)

    def credits(self) -> Row:
        data = self.get("billing/credits")["data"]
        for key in ("tokens_remaining", "credits_remaining"):
            value = data[key]
            if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
                raise Problem("protocol", "Invalid balance response.", "billing/credits")
        return {
            "tokens_remaining": data["tokens_remaining"],
            "credits_remaining": data["credits_remaining"],
        }

    def clip(self, clip: str) -> Row:
        result = self.call(
            "clips", method="POST", possibly_billed=False, json={"clip_ids": [identifier(clip)]}
        )
        item: Row = result["clips"].get(clip)
        if not item or item.get("id") != clip:
            raise Problem("missing", "Clip unavailable.", "clips")
        return item

    def privacy(self, clip: str, allow: bool) -> Row:
        self.call(
            "clips/" + identifier(clip),
            method="PATCH",
            possibly_billed=False,
            json={"allow_public_use": allow},
        )
        item = self.clip(clip)
        if item.get("allow_public_use") is not allow:
            raise Problem("privacy", "Permission change could not be verified.", "clips")
        return item

    def stream(self, job: str) -> Iterator[tuple[str, Row]]:
        route = f"messages/{identifier(job)}/stream"
        session = self.sessions.session(self.client)
        deadline = time.monotonic() + self.limit
        for attempt in range(2):
            token = session["access_token"]
            try:
                with self.client.stream(
                    "GET",
                    BASE + route,
                    headers=self.headers(token),
                    params={"last_id": 0, "tool_progress": "true"},
                    timeout=self.limit,
                ) as reply:
                    if reply.status_code == 401 and not attempt:
                        session = self.sessions.session(self.client, stale=token)
                        continue
                    require(reply, route)
                    for name, body in frames(reply.iter_lines()):
                        if time.monotonic() > deadline:
                            raise Problem("timeout", "Stream timed out.", route)
                        yield name, body
                    return
            except httpx.TransportError:
                if attempt or time.monotonic() > deadline:
                    raise
