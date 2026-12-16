"""Build a relocatable CLI from a clean uv-managed CPython and locked dependencies."""

import hashlib
import os
import platform
import shutil
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from check_install import ROOT, VERSION, run, smoke

LAUNCHER = """#!/bin/sh
set -eu
base=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
exec "$base/runtime/bin/python3.12" -I -B -m flowmusic_cli "$@"
"""


def pack_filter(info: tarfile.TarInfo) -> tarfile.TarInfo | None:
    path = Path(info.name)
    if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
        return None
    if path.name == "direct_url.json" and path.parent.name.endswith(".dist-info"):
        return None
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def assemble(stage: Path, folder: Path, uv: Path) -> None:
    base = Path(sys.base_prefix).resolve()
    managed = Path(os.environ["UV_PYTHON_INSTALL_DIR"]).resolve()
    if not base.is_relative_to(managed) or sys.version_info[:2] != (3, 12):
        raise RuntimeError("Build only from an isolated uv-managed Python 3.12.")
    runtime = folder / "runtime"
    shutil.copytree(base, runtime, symlinks=True)
    if sys.platform == "darwin":
        relocate_macos(runtime)
    packages = runtime / "lib/python3.12/site-packages"
    packages.mkdir(exist_ok=True, parents=True)
    deps = stage / "dependencies.txt"
    run(uv, "export", "--locked", "--no-dev", "--no-emit-project", "-o", str(deps), cwd=ROOT)
    run(uv, "build", "--wheel", "--out-dir", str(stage / "wheel"), cwd=ROOT)
    wheel = next((stage / "wheel").glob("*.whl"))
    target = stage / "libs"
    options = (
        "pip",
        "install",
        "--no-deps",
        "--link-mode",
        "copy",
        "--python",
        sys.executable,
        "--target",
        str(target),
    )
    # Intel macOS requires the locked caio and cryptography source distributions.
    intel = sys.platform == "darwin" and platform.machine() == "x86_64"
    binary_flags = () if intel else ("--only-binary", ":all:")
    run(uv, *options, "--require-hashes", *binary_flags, "-r", str(deps), cwd=stage)
    run(uv, *options, str(wheel), cwd=stage)
    # Generated console scripts use build-host shebangs. Use our relative launcher instead.
    for child in target.iterdir():
        if child.name != "bin":
            shutil.move(child, packages / child.name)
    for name in ("LICENSE", "README.md", "README.zh-CN.md", "SECURITY.md"):
        shutil.copyfile(ROOT / name, folder / name)
    shutil.copytree(ROOT / "examples", folder / "examples")
    shutil.copyfile(deps, folder / "dependencies.txt")
    launcher = folder / "flowmusic"
    launcher.write_text(LAUNCHER, encoding="utf-8")
    launcher.chmod(0o755)
    for path in folder.rglob("*"):
        if path.is_symlink() and (
            path.readlink().is_absolute() or not path.resolve().is_relative_to(folder)
        ):
            raise RuntimeError(f"Nonportable link: {path.relative_to(folder)}")


def relocate_macos(runtime: Path) -> None:
    """Remove uv's installation prefix from the copied interpreter and library."""
    tool = Path("/usr/bin/install_name_tool")
    signer = Path("/usr/bin/codesign")
    python = runtime / "bin/python3.12"
    library = runtime / "lib/libpython3.12.dylib"
    run(tool, "-id", f"@rpath/{library.name}", str(library), cwd=runtime)
    run(signer, "--force", "--sign", "-", str(library), cwd=runtime)
    for line in run(Path("/usr/bin/otool"), "-L", str(python), cwd=runtime).splitlines():
        ref = line.strip().split(" (compatibility", 1)[0]
        if ref.endswith("/" + library.name):
            relative = f"@loader_path/../lib/{library.name}"
            if ref != relative:
                run(tool, "-change", ref, relative, str(python), cwd=runtime)
                run(signer, "--force", "--sign", "-", str(python), cwd=runtime)
            break


# Ask the dynamic loader which library provided Py_GetVersion in the extracted process.
LOADED_PYTHON = """
import ctypes as c
from pathlib import Path
import sys

info = (c.c_void_p * 4)()
loader = c.CDLL(None)
assert loader.dladdr(c.pythonapi.Py_GetVersion, c.byref(info))
library = Path(c.string_at(info[0]).decode()).resolve()
runtime = Path(sys.executable).resolve().parents[1]
assert library.is_relative_to(runtime), library
assert Path(sys.base_prefix).resolve() == runtime, sys.base_prefix
print(library.relative_to(runtime))
"""


def verify(archive: Path, stage: Path, dirname: str) -> None:
    work = stage / "clean install"
    work.mkdir()
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(work, filter="data")
    dest = work / dirname
    python = dest / "runtime/bin/python3.12"
    print("Loaded", run(python, "-I", "-B", "-c", LOADED_PYTHON, cwd=work))
    run(
        python,
        "-I",
        "-B",
        "-c",
        "from playwright.sync_api import sync_playwright; "
        "pw = sync_playwright().start(); pw.stop()",
        cwd=work,
    )
    if sys.platform == "darwin":
        audit_macos(dest, work)
    smoke(dest / "flowmusic", python, work)


def audit_macos(dest: Path, work: Path) -> None:
    tool = Path("/usr/bin/otool")
    shared = [p for p in dest.rglob("*") if p.suffix in {".dylib", ".so"} and p.is_file()]
    shared.append(dest / "runtime/bin/python3.12")
    for i in range(0, len(shared), 40):
        log = run(tool, "-L", *(str(p) for p in shared[i : i + 40]), cwd=work)
        for line in log.splitlines():
            if line.startswith("\t") and line.strip().startswith(
                ("/usr/local/", "/opt/homebrew/", "/Users/runner/", "/private/var/")
            ):
                raise RuntimeError(f"Nonportable macOS dependency: {line.strip()}")
    print(f"Checked {len(shared)} macOS binaries for build-host paths.")


def build() -> None:
    os_name = {"darwin": "macos", "linux": "linux"}[sys.platform]
    cpu = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "x86_64"}[platform.machine().lower()]
    name = f"flowmusic-{VERSION}-{os_name}-{cpu}"
    if os.environ["TARGET"] != f"{os_name}-{cpu}":
        raise RuntimeError("Unexpected runner architecture.")
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv required")
    with TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        stage = Path(tmp).resolve()
        folder = stage / name
        folder.mkdir()
        assemble(stage, folder, Path(uv))
        candidate = stage / (name + ".tar.gz")
        with tarfile.open(candidate, "w:gz", compresslevel=6) as bundle:
            bundle.add(folder, arcname=name, filter=pack_filter)
        verify(candidate, stage, name)
        with candidate.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        print(sha, candidate.name)
        output = ROOT / "dist"
        output.mkdir(exist_ok=True)
        shutil.copyfile(candidate, output / candidate.name)


if __name__ == "__main__":
    build()
