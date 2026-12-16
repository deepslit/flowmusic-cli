<p align="center"><strong>English</strong> · <a href="README.zh-CN.md">简体中文</a></p>

![flowmusic-cli — three cuts of the same theme](docs/assets/banner.svg)

# One track. Three cuts. Ready to review.

Give **flowmusic-cli** a music bed and an optional voice track. Get 15, 30 and 60 second mixes, a player that jumps to each cue, and a ZIP your editor can open offline. Keep the edit in a small TOML file so the next revision is a diff.

[![Offline checks](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml/badge.svg)](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml)
[![Release](https://img.shields.io/github/v/release/deepslit/flowmusic-cli?color=366c63)](https://github.com/deepslit/flowmusic-cli/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.11%2B-365d8d)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-366c63)](LICENSE)

[Run the demo](#hear-it-for-yourself) · [24 templates](examples/shorts/) · [CLI & MCP](#automate-the-edit) · [Contribute](CONTRIBUTING.md)

## macOS and Linux

Get the **[portable download](https://github.com/deepslit/flowmusic-cli/releases/latest)** for your system. Choose macOS `arm64` for Apple silicon or `x86_64` for Intel. Linux builds cover glibc systems on `x86_64` and `arm64`. The archives include Python 3.12, the CLI, MCP server and examples. Install FFmpeg separately.

[Install and verify your download](docs/INSTALL.md) · [中文安装说明](docs/INSTALL.md#中文安装说明)

## Hear it for yourself

Install [uv](https://docs.astral.sh/uv/) and put [FFmpeg](https://ffmpeg.org/download.html) on your PATH. The first run downloads the Python dependencies. The demo synthesizes its own piano, bass and kick locally. **No account, API key or credits required.**

```sh
git clone https://github.com/deepslit/flowmusic-cli.git
cd flowmusic-cli
uv run --locked python examples/demo.py
```

Open **`demo/daybreak-15-30-60.html`**. Click **Wide shot** to hear how the same moment lands at 7.05, 14.1 and 28.2 seconds. Send `demo/daybreak.zip` to a collaborator. It includes the player, stereo WAVs, cue sheets, CSV markers and a quality report.

<p align="center"><img src="docs/assets/player.png" alt="Daybreak review player with the Wide shot cue selected at 14.1 seconds in the 30 second cut" width="680"></p>

## Cut your own music

Put `bed.wav` in the current directory. The template sets the pacing and gain of each section. Edit the TOML to change a cue, add a pause or switch tracks.

```sh
uv run flowmusic score template trip.toml --style travel --seconds 30 --source bed.wav
uv run flowmusic score align trip.toml --out-file aligned.toml --window-ms 120
uv run flowmusic score pack aligned.toml --lengths 15,30,60 --out-file trip.zip
```

Alignment moves adjacent cuts to nearby beats when the signal is clear. Weak estimates leave the cuts in place. Longer edits loop short beds. Add `--voice narration.wav` at template creation for automatic ducking. Speech must fit the shortest cut. Use `--music-only` to export the backing track separately.

| When you need… | Start here |
| --- | --- |
| Space for a presenter | [Tutorial](examples/shorts/tutorial.toml) · [Review](examples/shorts/review.toml) · [Podcast](examples/shorts/podcast.toml) |
| A reveal on the beat | [Fashion](examples/shorts/fashion.toml) · [Gaming](examples/shorts/gaming.toml) · [Dance](examples/shorts/dance.toml) |
| Room for location sound | [Food](examples/shorts/food.toml) · [Two-track travel edit](examples/travel-switch.toml) |
| Several posts for one launch | [Three-project campaign](examples/series.toml) · [Track-only batch](examples/campaign.toml) |

## Automate the edit

```sh
uv run flowmusic audio beats bed.wav --out-file markers.csv
uv run flowmusic audio normalize bed.wav --lufs -16 --out-file level.wav
uv run flowmusic audio validate level.wav --lufs -16 --json
uv run flowmusic batch campaign examples/series.toml --dry-run
```

- **Check the mix.** Inspect `passed` and `issues` for loudness, true peak, silence and duration. Mix individual stems with [gain, mute and solo](examples/local/remix.toml).
- **Compare revisions.** Index files with `library add`, link a new take with `--parent`, then use `library compare A_ID B_ID --out-dir review`. Press A or B to switch at the same playback position.
- **Connect an agent.** Start a stdio server with `uv run flowmusic mcp run --root ./media`. The 37 tools share CLI arguments. Keep the media folder separate from personal files. Generation and remote changes require `--allow-generation`. See the [agent skill](skills/flowmusic-cli/SKILL.md).

## Optional Flow Music integration

Use your own account to plan, generate, edit or separate stems. This is an **unofficial client**. The service can change, and online operations can spend credits. Check the account, available models and estimated cost first.

```sh
uv run flowmusic auth login --profile studio
uv run flowmusic credits --profile studio
uv run flowmusic models --profile studio
uv run flowmusic score run examples/shorts/travel.toml --dry-run --profile studio
```

Sign in yourself in the dedicated Chrome window, then close it. Use a separate profile per account. For a real score run, replace `--dry-run` with an approved `--max-credits N`. The budget is an estimate. Delayed charges can exceed it. After an interruption, inspect `data audit` and recover the original operation with `data resume ID`. Use `data repair ID` for missing completed files. Keep session files and media links private.

[Contributing](CONTRIBUTING.md) · [Reporting a security issue](SECURITY.md) · [MIT license](LICENSE) · [中文制作指南](docs/STUDIO.md)

The MIT license covers this project's code. Use audio you have permission to process and share.
