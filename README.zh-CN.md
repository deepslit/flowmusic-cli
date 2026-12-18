<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong></p>

![flowmusic-cli · 让 Agent 使用 Flow Music](docs/assets/banner.svg)

# 让 Agent 在 Google Flow Music 里做音乐

**flowmusic-cli** 是面向 Agent 的 Google Flow Music 非官方 CLI 和 MCP 服务。把哼唱交给 Lyria 4 做成歌，听完只改主歌里的几小节，再让 Agent 带回分轨和可直接试听的新旧版本。

[![离线测试](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml/badge.svg)](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-365d8d)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-366c63)](LICENSE)

## 告诉你的 Agent

复制这句话，发给 Codex、Claude Code 或其他能执行命令的 Agent。

```text
帮我从源码安装 https://github.com/deepslit/flowmusic-cli ，按仓库里的 INSTALL.md 接入当前 Agent 并完成离线自检。
```

Agent 会准备独立的 Python 环境，连接当前客户端并验证工具。安装无需账号。等你要在线创作时，再由你本人登录并确认预算。

[安装指引](INSTALL.md) · [Agent Skill](skills/flowmusic-cli/SKILL.md) · [MCP](docs/MCP.md) · [制作人手册](docs/PRODUCER.md#中文) · [手动运行源码](#手动运行源码)

## 试着这样改一段歌

> “把第 8.25 到 22 秒的钢琴换成闷音吉他，保留主唱的咬字和节奏。先报预算，等我确认后再做。改完给我一个 A/B 循环，前后各留两秒，让我听听接得顺不顺。”

Agent 会把起止秒数作为独立参数交给 Flow Music。你可以在同一播放位置切换两版，听乐器有没有换对、接缝是否自然、主唱有没有跟着变。

<p align="center"><img src="docs/assets/audition.png" width="680" alt="修改前后的双轨波形，突出显示第 2 到 6 秒，点击 A 或 B 同步切换"></p>

*图中示例用本地合成的两个版本演示第 2 到 6 秒的音色变化。无需登录，不消耗额度。*

## 手动运行源码

准备 Git 和 [uv](https://docs.astral.sh/uv/)。本地音频处理和试听示例还需要 PATH 中的 [FFmpeg](https://ffmpeg.org/download.html)。

```sh
git clone https://github.com/deepslit/flowmusic-cli.git
cd flowmusic-cli
uv run --locked --no-dev --python 3.12 python scripts/install_agent.py --agent cli
uv run --locked --no-dev python examples/producer.py
```

打开 `producer-demo/review.html`，按空格播放，按 A、B 切换。页面包含两段音频，分享前请确认录音可以外发。

### 接入 Agent

支持 Skill 的客户端按[安装指引](INSTALL.md)选择自己的目录。MCP 客户端可以在源码目录运行下面的命令，取得当前机器的启动路径和配置。

```sh
uv run --locked --no-dev python scripts/install_agent.py --agent mcp
```

将结果中的 `mcpServers.flowmusic` 合并到当前客户端，选择单独的媒体目录。默认可查询账号、下载已有作品、处理本地音频。需要在线创作或远端修改时，经授权再加 `--allow-generation`。[查看全部 38 个工具](docs/MCP.md)

## 用 Lyria 4 改一段歌

以下命令在源码目录运行。首次登录时，在独立的 Chrome 窗口完成登录即可。CLI 检测到完整的 Flow Music 会话后会自动关闭这个窗口，命令成功后 Agent 就能继续。

如果 Google 提示浏览器不安全，关掉该窗口后运行 `uv run --locked --no-dev flowmusic --profile studio auth login --manual`。仅在这种模式下需要登录后手动关闭新窗口。默认等待 10 分钟，可用 `--timeout 900` 改为 15 分钟。

```sh
uv run --locked --no-dev flowmusic --profile studio auth login
uv run --locked --no-dev flowmusic --profile studio credits --json
uv run --locked --no-dev flowmusic --profile studio models --json
uv run --locked --no-dev flowmusic --profile studio clips list --limit 10 --json
```

把 `CLIP_ID` 换成原曲 ID，`N` 换成本次批准的额度数字。区间编辑会创建新版本。下载两版后，用同一组时间点检查修改。

```sh
uv run --locked --no-dev flowmusic --profile studio clips download CLIP_ID --format wav --out-file original.wav
uv run --locked --no-dev flowmusic --profile studio edit CLIP_ID "把钢琴换成闷音吉他，保留主唱的咬字和节奏" --start 8.25 --end 22 --format wav --out-file take2.wav --max-credits N --json
uv run --locked --no-dev flowmusic --profile studio credits --json
uv run --locked --no-dev flowmusic audio audition original.wav take2.wav --start 8.25 --end 22 --context 2 --out-file review.html
```

## 还能让 Agent 做什么

| 场景 | 工作流 |
| --- | --- |
| 词曲创作 | 用 `plan --ref` 上传自己的哼唱、吉他动机或鼓循环，审阅歌词和声音设计，再用 `generate --plan` 渲染。 |
| 编曲与多语言版本 | 用 `edit --conversation` 和 Producer 接着讨论编配，尝试换风格、改一句词，或保留旋律改用另一种语言演唱。 |
| 混音与交付 | 用 `stems` 下载分轨，检查静音轨，用 `audio remix` 逐轨独奏或静音，导出 WAV 交给录音师。 |
| 游戏与播客 | 制作主题动机、转场短音、循环环境音乐，检查片头和人声的响度。 |
| 短视频 | 自动压低口播下的底乐，按节拍调整切点，一次交付 15、30、60 秒三个版本。 |

[Google 对 Lyria 4 的介绍](https://blog.google/innovation-and-ai/models-and-research/google-labs/introducing-lyria-4/)涵盖音频参考、局部重写、分轨替换和跨语言改编。CLI 可明确指定作品与时间区间，也能下载分轨。替换某件乐器、保留旋律等要求通过自然语言提交，无法保证其他声部或区间外的波形完全不变。[查看制作人实操](docs/PRODUCER.md#中文)。

**消费前请确认账号和预算。** 规划、生成、编辑和分轨都可能扣费。`--max-credits` 按估算检查，延迟结算可能超出估算。每步完成后复查余额。状态不明时先查 `data audit`，在同一账号用 `data resume ID` 恢复原任务，避免重复提交。仅上传有权使用的录音。

## 先听一遍短视频配乐

运行 `uv run --locked --no-dev python examples/demo.py --zh`。打开 **`demo-zh/daybreak-15-30-60.html`**，点击「大景揭晓」听三个版本的落点。ZIP 里还有双声道 WAV、时间线、CSV 标记和质检报告。

[24 套模板](examples/shorts/) · [分轨清单](examples/local/remix.toml) · [系列项目](examples/series.toml) · [命令手册](docs/USAGE.md) · [参与开发](CONTRIBUTING.md) · [安全反馈](SECURITY.md)

[MIT 许可证](LICENSE)
