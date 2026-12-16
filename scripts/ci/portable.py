"""Build a relocatable CLI from a clean uv-managed CPython and locked dependencies."""

import hashlib
import json
import os
import platform
import shutil
import sys
import tarfile
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from check_install import ROOT, VERSION, run, smoke

WINDOWS = os.name == "nt"
LAUNCHER = """#!/bin/sh
set -eu
base=$(CDPATH= cd -P "${0%/*}" && pwd)
exec "$base/runtime/bin/python3.12" -X utf8 -I -B -m flowmusic_cli "$@"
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
    packages = runtime / ("Lib/site-packages" if WINDOWS else "lib/python3.12/site-packages")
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
        if child.name not in {"bin", "Scripts"}:
            shutil.move(child, packages / child.name)
    shutil.copyfile(deps, folder / "dependencies.txt")
    add_resources(folder, runtime)


def add_resources(folder: Path, runtime: Path) -> None:
    for name in (
        "LICENSE",
        "README.md",
        "README.zh-CN.md",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "pyproject.toml",
    ):
        shutil.copyfile(ROOT / name, folder / name)
    git = shutil.which("git")
    if not git:
        raise RuntimeError("git required for public documentation and examples")
    tracked = run(
        Path(git),
        "ls-files",
        "-z",
        "--",
        "examples",
        "docs",
        "skills/flowmusic-cli",
        "scripts/ci/windows.c",
        "scripts/ci/build_ffmpeg.sh",
        cwd=ROOT,
    )
    for name in tracked.rstrip("\0").split("\0"):
        (folder / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / name, folder / name)
    tools = ROOT / "dist/tools"
    private_bin = runtime / "flowmusic-tools"
    private_bin.mkdir()
    for name in (
        "ffmpeg.exe" if WINDOWS else "ffmpeg",
        "ffmpeg-8.1.4.tar.xz",
        "COPYING.LGPLv2.1",
        "LICENSE.md",
        "build_ffmpeg.sh",
    ):
        shutil.copy2(tools / name, private_bin / name)
    if WINDOWS:
        shutil.copyfile(tools / "flowmusic.exe", folder / "flowmusic.exe")
    else:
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


def pack(folder: Path, archive: Path) -> None:
    if WINDOWS:
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=6) as out:
            for file in folder.rglob("*"):
                if not file.is_file():
                    continue
                name = file.relative_to(folder.parent).as_posix()
                if pack_filter(tarfile.TarInfo(name)):
                    out.write(file, name)
    else:
        with tarfile.open(archive, "w:gz", compresslevel=6) as bundle:
            bundle.add(folder, arcname=folder.name, filter=pack_filter)


def verify(archive: Path, stage: Path, dirname: str) -> None:
    work = stage / "音乐 clean install"
    work.mkdir()
    if WINDOWS:
        with ZipFile(archive) as zipped:
            zipped.extractall(work)  # noqa: S202 - archive just built from this checkout
    else:
        with tarfile.open(archive, "r:gz") as bundle:
            bundle.extractall(work, filter="data")
    dest = work / dirname
    python = dest / ("runtime/python.exe" if WINDOWS else "runtime/bin/python3.12")
    if not WINDOWS:
        print("Loaded", run(python, "-X", "utf8", "-I", "-B", "-c", LOADED_PYTHON, cwd=work))
    if sys.platform == "darwin":
        audit_macos(dest, work)
    os.environ["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32") if WINDOWS else ""
    if shutil.which("ffmpeg"):
        raise RuntimeError("System FFmpeg must be absent during verification.")
    verify_audio(python, dest, work)
    run(
        python,
        "-X",
        "utf8",
        "-I",
        "-B",
        "-c",
        "from playwright.sync_api import sync_playwright; "
        "pw = sync_playwright().start(); pw.stop()",
        cwd=work,
    )
    cli = dest / ("flowmusic.exe" if WINDOWS else "flowmusic")
    run(python, "-X", "utf8", "-I", "-B", str(dest / "examples/producer.py"), cwd=work)
    if not (work / "producer-demo/review.html").is_file():
        raise RuntimeError("Producer demo did not create the A/B page.")
    smoke(cli, python, work, dest / "examples/demo.py")
    report = run(
        cli,
        "audio",
        "audition",
        "demo/daybreak-15s-mix.wav",
        "demo/daybreak-30s-mix.wav",
        "--start",
        "2.5",
        "--end",
        "6",
        "--out-file",
        "改编 review.html",
        "--json",
        cwd=work,
    )
    page = work / "改编 review.html"
    if not page.is_file() or Path(json.loads(report)["preview"]) != page:
        raise RuntimeError("Missing audition page or incorrect JSON path")
    print("Verified UTF-8 CLI output for a relocated Unicode path.")


def verify_audio(python: Path, dest: Path, work: Path) -> None:
    tool = dest / "runtime/flowmusic-tools" / ("ffmpeg.exe" if WINDOWS else "ffmpeg")
    found = run(
        python,
        "-X",
        "utf8",
        "-I",
        "-B",
        "-c",
        "from flowmusic_cli.media import ffmpeg_path; print(ffmpeg_path())",
        cwd=work,
    )
    if not tool.samefile(found):
        raise RuntimeError("Bundled FFmpeg was not selected.")
    print("Embedded", run(tool, "-version", cwd=work).splitlines()[0])
    # Exercise both M4A generation/trimming and the M4A-to-WAV stem fallback.
    with wave.open(str(work / "test.wav"), "wb") as audio:
        audio.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        audio.writeframes(b"\x00\x00\x20\x10\x00\x00\xe0\xef" * 36000)
    run(tool, "-v", "error", "-i", "test.wav", "tone.m4a", cwd=work)
    run(
        tool,
        "-v",
        "error",
        "-i",
        "tone.m4a",
        "-af",
        "afade=t=out:st=1:d=1",
        "-t",
        "2",
        "short.m4a",
        cwd=work,
    )
    run(tool, "-v", "error", "-i", "short.m4a", "-c:a", "pcm_s16le", "stem.wav", cwd=work)
    print("Verified AAC and WAV conversion with no system FFmpeg on PATH.")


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
    os_name = {"darwin": "macos", "linux": "linux", "win32": "windows"}[sys.platform]
    cpu = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "x86_64", "amd64": "x86_64"}[
        platform.machine().lower()
    ]
    name = f"flowmusic-{VERSION}-{os_name}-{cpu}"
    if os.environ["TARGET"] != f"{os_name}-{cpu}":
        raise RuntimeError("Unexpected runner architecture.")
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv required")
    with TemporaryDirectory(dir=os.environ["RUNNER_TEMP"], ignore_cleanup_errors=WINDOWS) as tmp:
        stage = Path(tmp).resolve()
        folder = stage / name
        folder.mkdir()
        assemble(stage, folder, Path(uv))
        candidate = stage / (name + (".zip" if WINDOWS else ".tar.gz"))
        pack(folder, candidate)
        verify(candidate, stage, name)
        with candidate.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        print(sha, candidate.name)
        output = ROOT / "dist"
        output.mkdir(exist_ok=True)
        shutil.copyfile(candidate, output / candidate.name)


if __name__ == "__main__":
    build()
