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

## Pull requests

- Start with a reproducible use case. Add an offline regression test for a fix and an example for a new workflow.
- Register shared CLI and MCP options in `src/flowmusic_cli/commands.py`. Check paths inside manifests as well as top-level input paths.
- Preserve the operation ID if a request could have reached a billable endpoint. Resume the existing job and keep media downloads independent of authenticated requests.
- Keep recordings, sessions, tokens, private identifiers, downloaded site code and raw API responses out of Git and issue reports.
- Update both READMEs when changing the quick start. Use conventional commit messages and sign off your own contributions with `git commit -s` under the [Developer Certificate of Origin](https://developercertificate.org/).

To check the review player, run `uv run python examples/demo.py` in a clean checkout. The demo refuses to overwrite an existing output folder.
