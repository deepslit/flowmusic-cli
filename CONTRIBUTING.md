# Contributing

Use Python 3.11 or 3.12, uv and FFmpeg. The test suite runs against generated audio, mock transports and local loopback servers. It does not need a Flow Music account.

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run python scripts/ci/check_size.py
uv run pytest -q
```

On Python 3.12 also run `uv run pytest --sharpit tests/test_extra.py::test_usage_without_n_plus_one`.

## Check the agent setup

Run `uv run --locked --no-dev --python 3.12 python scripts/install_agent.py --agent cli` for a source install check. Use `--skills-dir` with a temporary directory to test the managed copy. Keep the one-sentence prompts in both READMEs and the root [agent instructions](INSTALL.md) in sync.

## Pull requests

- Start with a reproducible use case. Add an offline regression test for a fix and an example for a new workflow.
- Register shared CLI and MCP options in `src/flowmusic_cli/commands.py`. Check paths inside manifests as well as top-level input paths.
- Preserve the operation ID if a request could have reached a billable endpoint. Resume the existing job and keep media downloads independent of authenticated requests.
- Keep recordings, sessions, tokens, private identifiers, downloaded site code and raw API responses out of Git and issue reports.
- Update both READMEs when changing the quick start. Use conventional commit messages and sign off your own contributions with `git commit -s` under the [Developer Certificate of Origin](https://developercertificate.org/).

To check the review player, run `uv run python examples/demo.py` in a clean checkout. The demo refuses to overwrite an existing output folder.

CI also runs `uv run python scripts/ci/check_install.py` to build a wheel, install it outside the checkout and exercise the installed CLI, demo, audio checks and MCP stdio. The matrix includes Windows, Ubuntu x86_64 and Apple silicon on Python 3.11 and 3.12, plus Intel macOS and Ubuntu ARM64 on Python 3.12.

To prepare portable archives, maintainers create a draft GitHub release targeting the exact SHA of main, named `v` followed by the package version. Dispatch the Portable archives workflow on that commit with the upload option enabled. Without that option it performs a test build only. It packages uv-managed CPython 3.12 with the locked runtime dependencies, extracts and tests each archive and uploads to that draft only. Verify all checks, the five archives, wheel and checksums before publishing. Do not commit runtimes or generated media.

Run `bash scripts/ci/build_ffmpeg.sh` from the checkout using the native C toolchain and GNU Make (MSYS2 UCRT64 with GCC on Windows). The script checks the SHA-256 of the official FFmpeg 8.1.4 tarball, compiles a standalone audio subset with network protocols disabled, and places the unmodified source, license, build script and binary under dist/tools. Keep these files together when redistributing. The Windows launcher is built from scripts/ci/windows.c. Each relocated build must run without a system FFmpeg, including AAC conversion and the A/B review page.
