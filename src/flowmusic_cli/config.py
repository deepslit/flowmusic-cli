import os
import re
from dataclasses import dataclass
from pathlib import Path

from .dotenv_file import KEYS, home, layer
from .errors import invalid


def profile_name(value: str) -> str:
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}", value) or re.fullmatch(
        "con|prn|aux|nul|com[0-9]|lpt[0-9]", value
    ):
        raise invalid("Use a lowercase profile name with letters, digits, _ or -.")
    return value


DEFAULTS = {
    "PROFILE": "default",
    "FORMAT": "wav",
    "OUTPUT": "output",
    "TIMEOUT": "360",
    "MODEL": "lyria4",
    "MAX_CREDITS": "5",
    "PROVIDER": "flowmusic",
}


def validate(key: str, value: str) -> None:
    if key not in KEYS or not value.strip():
        raise invalid("Missing or unknown configuration value.")
    if key == "PROFILE":
        profile_name(value)
    choices = {
        "FORMAT": {"wav", "m4a", "both"},
        "MODEL": {"lyria4", "lyria3.5", "lyria3-pro"},
        "PROVIDER": {"flowmusic", "gemini"},
    }
    if key in choices and value not in choices[key]:
        raise invalid("Invalid FLOWMUSIC_" + key)
    if key in {"TIMEOUT", "MAX_CREDITS"} and (
        not re.fullmatch("[0-9]{1,5}", value) or not 1 <= int(value) <= 86400
    ):
        raise invalid("Invalid FLOWMUSIC_" + key)


@dataclass(frozen=True)
class Config:
    root: Path
    values: dict[str, str]

    @property
    def profile(self) -> str:
        return self.values["PROFILE"]

    @property
    def directory(self) -> Path:
        return self.root / "profiles" / self.profile

    @property
    def output(self) -> Path:
        return Path(self.values["OUTPUT"]).expanduser().absolute()


def load(profile: str | None = None, env_file: str | None = None, **flags: str) -> Config:
    root = home()
    override = env_file if env_file is not None else os.getenv("FLOWMUSIC_ENV_FILE")
    values = (
        DEFAULTS
        | layer(root / ".env")
        | layer(Path(override if override is not None else ".env"), override is not None)
    )
    values.update({k: os.environ["FLOWMUSIC_" + k] for k in KEYS if "FLOWMUSIC_" + k in os.environ})
    values.update(flags)
    if profile is not None:
        values["PROFILE"] = profile
    for k, v in values.items():
        validate(k, v)
    return Config(root, values)
