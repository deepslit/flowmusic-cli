from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import portalocker

from .errors import Problem


@contextmanager
def lease(path: Path, timeout: float = 30) -> Generator[None, None, None]:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = portalocker.Lock(str(path), mode="a+b", timeout=timeout)
    try:
        lock.acquire()
    except portalocker.exceptions.LockException:
        raise Problem("busy", "Another process holds this profile.").free() from None
    try:
        yield
    finally:
        lock.release()
