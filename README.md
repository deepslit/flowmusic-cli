<p align="center"><strong>English</strong> · <a href="README.zh-CN.md">简体中文</a></p>

![flowmusic-cli · Flow Music for agents](docs/assets/banner.svg)

# Give your agent a seat in Google Flow Music

**flowmusic-cli** is an unofficial CLI and MCP server for Google Flow Music. Ask your agent to turn a hummed hook into a song with Lyria 4, revise four bars, bring back the stems and let you hear the change in context.

[![Offline checks](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml/badge.svg)](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml)
[![Release](https://img.shields.io/github/v/release/deepslit/flowmusic-cli?color=366c63)](https://github.com/deepslit/flowmusic-cli/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.11%2B-365d8d)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-366c63)](LICENSE)

**[Download for Windows, macOS or Linux](https://github.com/deepslit/flowmusic-cli/releases/latest)** · [Install](docs/INSTALL.md) · [Producer recipes](docs/PRODUCER.md) · [Agent Skill](skills/flowmusic-cli/SKILL.md)

> “Take the piano out of the second verse from 8.25 to 22 seconds. Try muted guitar in its place. Keep the vocal phrasing. Show me the cost first. Once I approve, give me an A/B loop with two seconds on either side.”

The agent sends an explicit time range to Flow Music. You hear both versions on the same clock, including the transitions. The service decides how closely the new take follows the brief.

<p align="center"><img src="docs/assets/audition.png" width="680" alt="Two synchronized waveforms with a highlighted edit between 2 and 6 seconds, and a switch between the original and revision"></p>

*Try the player with two locally synthesized takes. The changed phrase runs from 2 to 6 seconds. The demo uses no account or credits.*

## Your first minute

Extract the [archive for your CPU](docs/INSTALL.md). **Python, audio-only FFmpeg, the CLI, MCP server, examples and Agent Skill are included.** From that directory, run the offline producer demo.

| PowerShell on Windows | Terminal on macOS or Linux |
| --- | --- |
| `.\flowmusic.exe --version` | `./flowmusic --version` |
| `.\runtime\python.exe -X utf8 -I -B examples\producer.py` | `./runtime/bin/python3.12 -X utf8 -I -B examples/producer.py` |

Open **`producer-demo/review.html`**. Press Space to play and A or B to switch takes. The HTML embeds just the selected excerpts, so you can share one file. Keep private audio private.

## Connect your agent

Use the executable directly with `--json`, or configure an MCP client. Replace both absolute paths below. On Windows use `C:/tools/flowmusic/flowmusic.exe` and a dedicated folder such as `C:/Music/Session`.

```json
{
  "mcpServers": {
    "flowmusic": {
      "command": "/opt/flowmusic/flowmusic",
      "args": ["--profile", "studio", "mcp", "run", "--root", "/home/me/Music/Session"]
    }
  }
}
```

The server exposes **38 tools**. By default your agent can inspect the account, retrieve existing clips and work on local media. Add `--allow-generation` to the server arguments only when you want to enable online creation and remote changes. Keep your approval and spending policy in the [Skill](skills/flowmusic-cli/SKILL.md). Sign in yourself using the CLI.

## Make a record with Lyria 4

The examples use `./flowmusic`. In PowerShell use `.\flowmusic.exe`. Online work requires a Flow Music account, network access and desktop Chrome for sign-in. Close the dedicated browser window after signing in.

```sh
./flowmusic --profile studio auth login
./flowmusic --profile studio credits --json
./flowmusic --profile studio models --json
./flowmusic --profile studio clips list --limit 10 --json
```

### Revise one phrase

Replace `CLIP_ID` with the original clip ID, and `N` with the approved credit estimate for this operation. A region edit creates a new take. Review the original and edit at the same time offsets.

```sh
./flowmusic --profile studio clips download CLIP_ID --format wav --out-file original.wav
./flowmusic --profile studio edit CLIP_ID "Muted guitar instead of piano. Keep the vocal phrasing." --start 8.25 --end 22 --format wav --out-file take2.wav --max-credits N --json
./flowmusic --profile studio credits --json
./flowmusic audio audition original.wav take2.wav --start 8.25 --end 22 --context 2 --out-file review.html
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

For a complete short-video session, run `./runtime/bin/python3.12 -X utf8 -I -B examples/demo.py` or `.\runtime\python.exe -X utf8 -I -B examples\demo.py`. Open **`demo/daybreak-15-30-60.html`**. Click *Wide shot* to compare where a reveal lands in each cut. The ZIP contains stereo WAVs, cue sheets, markers and a quality report.

[24 templates](examples/shorts/) · [Mix stems](examples/local/remix.toml) · [Batch projects](examples/series.toml) · [Source install](docs/INSTALL.md#source) · [Contribute](CONTRIBUTING.md) · [Security](SECURITY.md)

[MIT](LICENSE) covers the client. Each portable build includes a separate [FFmpeg](https://ffmpeg.org/) executable under LGPL 2.1 or later, its license, corresponding source and build script in `runtime/flowmusic-tools/`.
