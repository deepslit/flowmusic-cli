# Lyria 4 sessions · 制作人手册

[English](#english) · [中文](#中文) · [Agent Skill](../skills/flowmusic-cli/SKILL.md) · [MCP](MCP.md)

## English

Start with a musical decision. Give the agent a source, the part you want changed, what to preserve and what you want to hear back. These are independent recipes. Run the examples in the [source checkout](../INSTALL.md). An agent can use the absolute command path from its installed Skill.

[Google's Lyria 4 overview](https://blog.google/innovation-and-ai/models-and-research/google-labs/introducing-lyria-4/) covers references, targeted edits, instrument replacement and adaptations. This unofficial client exposes planning, rendering, clip edits, Producer conversations and stem separation. Model availability, upload limits and charges depend on your account. A prompt can request a specific treatment. Audition the output before relying on it.

### 1. Turn your own riff into an arrangement

> “My recording has a four-note hook. Build the verse around it. Keep the bass sparse until the chorus. Show me the plan before rendering.”

Sign in with `uv run --locked --no-dev flowmusic --profile studio auth login`. Check `models` and `credits` on the same profile. Use an authorized recording. Replace each `N` with the approved per-operation estimate. Planning may upload audio and incur charges. Run one step at a time and check the balance again after each.

```sh
uv run --locked --no-dev flowmusic --profile studio plan "Use my hook as a Rhodes motif. Sparse verse, bass enters in chorus." --ref riff.wav --instrumental --bpm 96 --length 90 --out-file sketch.json --max-credits N --json
```

Review the returned title, focus, lyrics and sound prompt when present. The file points to a server plan. Make a new plan for a changed brief. Once approved, render the saved plan.

```sh
uv run --locked --no-dev flowmusic --profile studio generate --plan sketch.json --format both --out-file take1.wav --max-credits N --json
```

For a vocal track use `--lyrics-file lyrics.txt` in the planning step in place of `--instrumental`. Duration and BPM guide the model. Inspect the actual recording with `audio inspect take1.wav`. Keep the returned clip and conversation IDs.

### 2. Punch in one passage and check the seam

```sh
uv run --locked --no-dev flowmusic --profile studio edit CLIP_ID "Replace the piano with palm-muted guitar. Keep drums and vocals steady." --start 8.25 --end 22 --format wav --out-file take2.wav --max-credits N --json
uv run --locked --no-dev flowmusic audio audition take1.wav take2.wav --start 8.25 --end 22 --context 2 --out-file review.html
```

The client submits start and end seconds as separate region fields for a clip. The A/B player loops 6.25–24 s when both recordings are long enough. Check the lead-in, consonants, downbeat and reverb tail. Listen outside the region as well. Flow Music may change timing or material elsewhere. The player compares equal timestamps without time stretching or loudness matching.

A region must fit both files and can last up to 60 seconds in the local player. Context is 0–10 seconds per side, clipped to the common length. Longer edits can be reviewed in sections. The HTML contains stereo PCM for both excerpts. Share it only with authorized listeners.

### 3. Change a lyric, language or arrangement

Try “Sing the second line in Mandarin. Keep the pickup, syllable stress and last note” as the edit instruction. For a style adaptation, try “Rearrange for upright bass and brushes. Retain the chorus contour, rhythm and words.” For a whole-song request omit both time arguments. Use the source clip ID, or continue a Producer thread with its conversation ID.

```sh
uv run --locked --no-dev flowmusic --profile studio edit CONVERSATION_ID "Try a half-time feel in the bridge. Keep the vocal hook." --conversation --max-credits N --json
```

Conversation mode and a time range are separate options. Producer may ask a follow-up question or return no completed audio. Stop and inspect the response before any further paid request. Review meaning, phrasing and melody with a speaker of the target language.

### 4. Bring stems into a mix

```sh
uv run --locked --no-dev flowmusic --profile studio stems CLIP_ID --format both --out-dir stems --max-credits N --json
```

Check the returned paths, `silent`, `decoded` and `source_format`. Some tracks may be silent and some WAVs are decoded from M4A. Listen before assuming isolation. For exact local control, use the [layer list](../examples/local/remix.toml), replace the paths with actual files relative to that TOML, then adjust gain, delay, solo or mute.

```sh
uv run --locked --no-dev flowmusic audio remix mix.toml --out-file rough.wav
uv run --locked --no-dev flowmusic audio validate rough.wav --lufs -16 --json
uv run --locked --no-dev flowmusic audio beats rough.wav --out-file markers.csv
```

### 5. Take the same theme into another medium

```sh
uv run --locked --no-dev flowmusic audio cut take1.wav --start 2 --end 6 --fade-out 0.25 --out-file ident.wav
uv run --locked --no-dev flowmusic audio loop ident.wav --seconds 30 --crossfade-ms 120 --out-file game-loop.wav
uv run --locked --no-dev flowmusic score template podcast.toml --style podcast --voice speech.wav --source take1.wav --seconds 30
uv run --locked --no-dev flowmusic score export podcast.toml
```

A game loop needs an in-engine seam check. Keep speech within the target duration. For social edits see the [24 starter templates](../examples/shorts/). If a network submission is uncertain, keep its profile, request and operation IDs. Check `data audit` and `credits` before `data resume OPERATION`. Never generate a replacement just to recover a missing file.

## 中文

先说清四件事，原素材是什么，想改哪一段，哪些元素要保留，以及如何验收。上面五节的命令按同样顺序可直接参考。各节可以独立使用。请把 ID、文件名与额度占位符换成实际值，命令在[源码目录](../INSTALL.md#中文)执行，Agent 也可直接调用 Skill 中的绝对路径。

### 1. 从一段哼唱做出编曲

> “我的录音里有四个音的动机。让电钢琴接过这句，主歌只留很轻的鼓，副歌再进贝斯。先给我编曲和歌词方案，我确认方案后再渲染。”

在独立账号检查 `models`、`credits` 和上传权限。用 `plan --ref riff.wav` 把自己的录音交给模型，可加目标 BPM、时长和歌词文件。纯音乐用 `--instrumental`，它与歌词互斥。规划也可能扣费。审阅返回的标题、歌词、重点与声音描述。确认后用 `generate --plan sketch.json` 渲染服务端计划。改了本地 JSON 的文字不会改变服务端计划。保留作品 ID 和对话 ID。

### 2. 指定秒数改一小节，再听衔接

> “第 8.25 到 22 秒的钢琴换成闷音吉他，别改鼓点和主唱。把进出这段的前后各两秒一起给我听。”

`edit CLIP_ID --start 8.25 --end 22` 会把两个秒数分别写入区间字段。服务端按指令生成新版本，区间外的声音也要抽听。要改第几小节，请先用音频或可信时间线确认边界。估算的 BPM 和拍点只能辅助定位。

用 `audio audition take1.wav take2.wav --start 8.25 --end 22 --context 2 --out-file review.html` 生成单文件双轨试听页。两版足够长时循环 6.25 到 24 秒，重点听首拍、咬字和混响尾音。播放器按相同时间戳切换，保留原始速度和响度。单次本地试听选区最长 60 秒，每侧最多扩展 10 秒，前后余量会按较短版本截取。选区本身必须在两版内。HTML 含两段音频，分享前请确认权限。

### 3. 换词、换语言、换编配

想改一句词，可以指定区间并要求“第二句改成普通话，保留弱起、语气重音和句尾长音”。想改全曲，可去掉起止参数，要求“改用低音提琴和鼓刷，保持副歌旋律走向、节奏与歌词”。也可以用 `edit CONVERSATION_ID "指令" --conversation` 在 Producer 对话里继续调整。对话模式不能同时填区间。遇到追问先确认结果。跨语言改编需复核词义、重音和旋律。

### 4. 分轨交给混音师

用 `stems CLIP_ID --format both` 取回分轨。检查 `silent`、`decoded`、`source_format` 和实际文件名。个别轨道可能全静音，部分 WAV 来自 M4A 解码。想让模型重新演奏某件乐器，可以发编辑指令。CLI 没有强制锁定其他声部的开关。要自己决定哪条轨发声，用[分轨清单](../examples/local/remix.toml)控制静音、独奏、音量和延时，再用 `audio remix` 混音。交付前检查响度、真峰值和节拍标记。

### 5. 游戏、播客和短视频

从主题曲里剪出四秒台标，用 `audio loop` 做循环素材，接入游戏后再听首尾接缝。播客用 `score template --style podcast` 加口播轨，控制音乐避让人声。短视频可选 [24 套模板](../examples/shorts/)制作不同长度的版本。

**每次线上提交前确认授权，按步骤核账。** `--max-credits` 只检查预估。遇到结果未知或延迟结算，保留账号、原请求和操作 ID，先查账再恢复，避免重新生成。[完整命令手册](USAGE.md) · [Google 对 Lyria 4 的介绍](https://blog.google/innovation-and-ai/models-and-research/google-labs/introducing-lyria-4/)
