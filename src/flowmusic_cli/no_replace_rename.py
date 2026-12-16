import os
from pathlib import Path


def publish(temp: Path, target: Path) -> None:
    if os.name == "nt":
        os.rename(temp, target)
    else:
        os.link(temp, target)
        temp.unlink()
