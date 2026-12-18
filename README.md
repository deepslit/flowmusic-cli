<p align="center"><strong>English</strong> · <a href="README.zh-CN.md">简体中文</a></p>

![flowmusic-cli · Flow Music for agents](docs/assets/banner.svg)

# Give your agent a seat in Google Flow Music

**flowmusic-cli** is an unofficial CLI and MCP server for Google Flow Music. Ask your agent to turn a hummed hook into a song with Lyria 4, revise four bars, bring back the stems and let you hear the change in context.

[![Offline checks](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml/badge.svg)](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-365d8d)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-366c63)](LICENSE)

## Tell your agent

Paste this into Codex, Claude Code or another agent with terminal access.

```text
Install flowmusic-cli from source at https://github.com/deepslit/flowmusic-cli. Follow INSTALL.md, connect it to this agent and run the offline checks.
```

Your agent sets up an isolated Python environment, connects the current client and checks the tools offline. Sign in yourself when you want to create music online. Confirm the budget before spending credits.

[Setup instructions](INSTALL.md) · [Agent Skill](skills/flowmusic-cli/SKILL.md) · [MCP](docs/MCP.md) · [Producer guide](docs/PRODUCER.md) · [Run from source](#run-from-source)

## Ask for one change

> “Take the piano out of the second verse from 8.25 to 22 seconds. Try muted guitar in its place. Keep the vocal phrasing. Show me the cost first. Once I approve, give me an A/B loop with two seconds on either side.”

The agent sends an explicit time range to Flow Music. You hear both versions on the same clock, including the transitions. The service decides how closely the new take follows the brief.

<p align="center"><img src="docs/assets/audition.png" width="680" alt="Two synchronized waveforms with a highlighted edit between 2 and 6 seconds, and a switch between the original and revision"></p>

*Try the player with two locally synthesized takes. The changed phrase runs from 2 to 6 seconds. The demo uses no account or credits.*

## Run from source

Install Git and [uv](https://docs.astral.sh/uv/). For local audio and the demo, put [FFmpeg](https://ffmpeg.org/download.html) on PATH.

```sh
git clone https://github.com/deepslit/flowmusic-cli.git
cd flowmusic-cli
uv run --locked --no-dev --python 3.12 python scripts/install_agent.py --agent cli
uv run --locked --no-dev python examples/producer.py
```

Open `producer-demo/review.html`. Press Space to play and A or B to switch takes. The page contains both excerpts. Share only with authorized listeners.

### Connect your agent

For a Skill, choose the current client in the [setup guide](INSTALL.md). For MCP, print a configuration using the actual executable path on this machine.

```sh
uv run --locked --no-dev python scripts/install_agent.py --agent mcp
```

Merge the returned `mcpServers.flowmusic` entry into your client and choose a dedicated media folder. The 38 tools support account queries, downloads and local media work by default. Enable `--allow-generation` only with authorization for online creation and remote changes.

## Make a record with Lyria 4

Run these commands in the source checkout. Sign in yourself in the dedicated Chrome window. It closes automatically when the CLI detects a complete Flow Music session. The agent can continue as soon as the command succeeds.

If Google blocks this window, close it and run `uv run --locked --no-dev flowmusic --profile studio auth login --manual`. Only in this mode, close the new Chrome window yourself after signing in. The default wait is 10 minutes. Set `--timeout 900` for 15 minutes.

```sh
uv run --locked --no-dev flowmusic --profile studio auth login
uv run --locked --no-dev flowmusic --profile studio credits --json
uv run --locked --no-dev flowmusic --profile studio models --json
uv run --locked --no-dev flowmusic --profile studio clips list --limit 10 --json
```

### Revise one phrase

Replace `CLIP_ID` with the original clip ID, and `N` with the approved credit estimate for this operation. A region edit creates a new take. Review the original and edit at the same time offsets.

```sh
uv run --locked --no-dev flowmusic --profile studio clips download CLIP_ID --format wav --out-file original.wav
uv run --locked --no-dev flowmusic --profile studio edit CLIP_ID "Muted guitar instead of piano. Keep the vocal phrasing." --start 8.25 --end 22 --format wav --out-file take2.wav --max-credits N --json
uv run --locked --no-dev flowmusic --profile studio credits --json
uv run --locked --no-dev flowmusic audio audition original.wav take2.wav --start 8.25 --end 22 --context 2 --out-file review.html
```

### More ways to produce

| Session | What the agent can do |
| --- | --- |
| Songwriting | Bring your own hum, riff or drum loop with `plan --ref`. Review the lyrics and sound prompt before `generate --plan`. |
| Arrangement | Ask Producer for a follow-up with `edit --conversation`. Request a new style, instrumentation or a lyric translation with the melody intact. Audition the result. |
| Mixing | Retrieve `stems`, check for silent parts, solo a layer with `audio remix` and export WAVs for your DAW. |
| Podcast or game | Make a theme, trim a sting, loop an ambience bed or normalize a voice-over mix. |
| Short video | Score a cut, duck the music under speech and deliver 15, 30 and 60 second edits with a player. |

Google describes [Lyria 4’s reference audio, section and stem editing, and multilingual adaptation](https://blog.google/innovation-and-ai/models-and-research/google-labs/introducing-lyria-4/). This client sends a clip ID, time boundaries and instructions. It offers stem downloads. Instrument replacements and melody retention are creative requests with no guaranteed isolation. See the [producer guide](docs/PRODUCER.md) for commands and limits.

**Before spending credits**, confirm the account and budget. Planning, rendering, edits and separation may incur charges. `--max-credits` checks an estimate. Recheck balances after each operation. If a submission is uncertain, inspect `data audit` and recover with `data resume ID` on the same profile. Avoid resubmission. Use only audio you have permission to upload.

## Hear it for yourself

For a complete short-video session, run `uv run --locked --no-dev python examples/demo.py`. Open **`demo/daybreak-15-30-60.html`**. Click *Wide shot* to compare where a reveal lands in each cut. The ZIP contains stereo WAVs, cue sheets, markers and a quality report.

[24 templates](examples/shorts/) · [Mix stems](examples/local/remix.toml) · [Batch projects](examples/series.toml) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md)

[MIT license](LICENSE)
