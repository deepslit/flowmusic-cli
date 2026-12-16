import functools
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4


@functools.cache
def sid() -> str:
    exe = Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe"
    raw = subprocess.check_output([str(exe), "/user", "/fo", "csv", "/nh"])  # noqa: S603
    found = re.search(rb"S-1-[0-9-]+", raw)
    if not found:
        raise OSError("Cannot determine Windows SID")
    return found[0].decode("ascii")


def private_file(path: Path) -> BinaryIO:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if sys.platform == "win32":
        import importlib
        import msvcrt

        security = importlib.import_module("win32security")
        api = importlib.import_module("win32file")
        sa = security.SECURITY_ATTRIBUTES()
        sa.SECURITY_DESCRIPTOR = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            f"D:P(A;;FA;;;{sid()})", 1
        )
        try:
            handle = api.CreateFile(str(path), 0x40000000, 0, sa, 1, 0x80, None)
        except Exception as exc:
            if getattr(exc, "winerror", None) in (80, 183):
                raise FileExistsError from None
            raise OSError("Private file creation failed") from None
        fd = msvcrt.open_osfhandle(handle.Detach(), os.O_WRONLY | os.O_BINARY)
    else:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(fd, "wb")


def atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{uuid4().hex}.tmp")
    try:
        with private_file(tmp) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
