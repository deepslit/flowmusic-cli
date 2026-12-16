import os
import re
from pathlib import Path

from dotenv import dotenv_values

from .errors import invalid
from .lease import lease
from .winsec import atomic

KEYS = {"PROFILE", "MODEL", "FORMAT", "OUTPUT", "TIMEOUT", "MAX_CREDITS", "PROVIDER"}


def home() -> Path:
    default = (
        Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "flowmusic-cli"
    )
    return Path(os.environ.get("FLOWMUSIC_HOME", default)).expanduser().absolute()


def layer(path: Path, required: bool = False) -> dict[str, str]:
    if not required and not path.exists():
        return {}
    if not path.is_file():
        raise invalid("Cannot read the selected environment file.")
    return {
        key[10:]: v
        for key, v in dotenv_values(path, interpolate=False, encoding="utf-8-sig").items()
        if key.startswith("FLOWMUSIC_") and key[10:] in KEYS and v is not None
    }


def update(path: Path, key: str, value: str | None) -> None:
    if key not in KEYS:
        raise invalid("Unknown configuration key.")
    with lease(path.with_suffix(".lock")):
        text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        pattern = re.compile(r"^\s*(?:export\s+)?FLOWMUSIC_" + key + r"\s*=")
        lines = [s for s in text.splitlines() if not pattern.match(s)]
        if value is not None:
            if any(c in value for c in "\r\n\0"):
                raise invalid("Invalid configuration value.")
            escaped = value.replace("\\", "\\\\").replace("'", "\\'")
            lines.append(f"FLOWMUSIC_{key}='{escaped}'")
        atomic(path, ("\n".join(lines) + "\n").encode())
