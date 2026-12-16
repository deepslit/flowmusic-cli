import re
import sys
from typing import Any, cast

import structlog

SECRET = re.compile(
    r"(?i)access[-_]?token|refresh[-_]?token|provider[-_].*token|api[-_]?key|authorization|cookie|password|secret|email"
)
VALUE = re.compile(
    r"(?i)eyJ[\w.-]+|sb_publishable_[\w-]+|bearer\s+\S+|[\w.+-]+@[\w.-]+\.\w+|https?://\S+\?\S+"
)
PAIR = re.compile(
    r"""(?i)(?:access_token|refresh_token|provider_(?:refresh_)?token|api_?key|authorization|cookie|password|secret)["']?\s*[:=]\s*.+"""
)


def clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: clean(v) for k, v in cast(dict[str, Any], value).items() if not SECRET.search(k)}
    if isinstance(value, list | tuple):
        return [clean(x) for x in cast(list[Any], value)]
    if isinstance(value, str):
        return PAIR.sub("[redacted]", VALUE.sub("[redacted]", value))
    return value


def audit(event: str, **fields: Any) -> None:
    logger = structlog.wrap_logger(
        structlog.PrintLogger(file=sys.stderr),
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
    )
    logger.info(event, **clean(fields))
