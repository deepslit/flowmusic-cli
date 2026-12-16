<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong></p>

![flowmusic-cli · 让 Agent 使用 Flow Music](docs/assets/banner.svg)

# 让 Agent 在 Google Flow Music 里做音乐

**flowmusic-cli** 是面向 Agent 的 Google Flow Music 非官方 CLI 和 MCP 服务。把哼唱交给 Lyria 4 做成歌，听完只改主歌里的几小节，再让 Agent 带回分轨和可直接试听的新旧版本。

[![离线测试](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml/badge.svg)](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml)
[![版本](https://img.shields.io/github/v/release/deepslit/flowmusic-cli?color=366c63)](https://github.com/deepslit/flowmusic-cli/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.11%2B-365d8d)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-366c63)](LICENSE)

**[下载 Windows、macOS、Linux 便携版](https://github.com/deepslit/flowmusic-cli/releases/latest)** · [安装与校验](docs/INSTALL.md#中文安装说明) · [制作人手册](docs/PRODUCER.md#中文) · [Agent Skill](skills/flowmusic-cli/SKILL.md)

> “把第 8.25 到 22 秒的钢琴换成闷音吉他，保留主唱的咬字和节奏。先报预算，等我确认后再做。改完给我一个 A/B 循环，前后各留两秒，让我听听接得顺不顺。”

Agent 会把起止秒数作为独立参数交给 Flow Music。你可以在同一播放位置切换两版，听乐器有没有换对、接缝是否自然、主唱有没有跟着变。

<p align="center"><img src="docs/assets/audition.png" width="680" alt="修改前后的双轨波形，突出显示第 2 到 6 秒，点击 A 或 B 同步切换"></p>

*图中示例用本地合成的两个版本演示第 2 到 6 秒的音色变化。无需登录，不消耗额度。*

## 下载后先听一遍

[选对应架构](docs/INSTALL.md#中文安装说明)并解压。**包里已经有 Python、音频版 FFmpeg、CLI、MCP 服务、示例和 Agent Skill**。在解压目录打开终端。

| Windows PowerShell | macOS 或 Linux 终端 |
| --- | --- |
| `.\flowmusic.exe --version` | `./flowmusic --version` |
| `.\runtime\python.exe -X utf8 -I -B examples\producer.py` | `./runtime/bin/python3.12 -X utf8 -I -B examples/producer.py` |

打开 **`producer-demo/review.html`**，按空格播放，按 A、B 键随时切换。选区和两侧的声音都嵌在页面里，发给合作人只需一个文件。分享前请确认录音可以外发。

## 接入 Agent

让 Agent 直接执行命令并用 `--json` 读取结果，或者把下面的配置合并到 MCP 客户端。请将两个路径换成本机绝对路径，媒体目录单独建立。

```json
{
  "mcpServers": {
    "flowmusic": {
      "command": "C:/tools/flowmusic/flowmusic.exe",
      "args": ["--profile", "studio", "mcp", "run", "--root", "C:/Music/Session"]
    }
  }
}
```

macOS 和 Linux 的 `command` 指向解压后的 `flowmusic`。共 **38 个 MCP 工具**，默认可查询账号、下载已有作品、处理本地音频。确认允许在线创作和远端修改后，再给服务参数加 `--allow-generation`。让 Agent 遵循 [Skill](skills/flowmusic-cli/SKILL.md) 里的消费确认与中断恢复流程。登录由你本人在 CLI 完成。

## 用 Lyria 4 改一段歌

以下用 `./flowmusic` 表示命令。Windows PowerShell 请替换成 `.\flowmusic.exe`。在线功能需要网络和 Flow Music 账号，首次登录需要桌面版 Chrome。在独立窗口登录后，关闭该窗口即可。

```sh
./flowmusic --profile studio auth login
./flowmusic --profile studio credits --json
./flowmusic --profile studio models --json
./flowmusic --profile studio clips list --limit 10 --json
```

把 `CLIP_ID` 换成原曲 ID，`N` 换成本次批准的额度数字。区间编辑会创建新版本。下载两版后，用同一组时间点检查修改。

```sh
./flowmusic --profile studio clips download CLIP_ID --format wav --out-file original.wav
./flowmusic --profile studio edit CLIP_ID "把钢琴换成闷音吉他，保留主唱的咬字和节奏" --start 8.25 --end 22 --format wav --out-file take2.wav --max-credits N --json
./flowmusic --profile studio credits --json
./flowmusic audio audition original.wav take2.wav --start 8.25 --end 22 --context 2 --out-file review.html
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

运行 `./runtime/bin/python3.12 -X utf8 -I -B examples/demo.py --zh`，Windows 用 `.\runtime\python.exe -X utf8 -I -B examples\demo.py --zh`。打开 **`demo-zh/daybreak-15-30-60.html`**，点击「大景揭晓」听三个版本的落点。ZIP 里还有双声道 WAV、时间线、CSV 标记和质检报告。

[24 套模板](examples/shorts/) · [分轨清单](examples/local/remix.toml) · [系列项目](examples/series.toml) · [命令手册](docs/USAGE.md) · [源码安装](docs/INSTALL.md#源码安装) · [参与开发](CONTRIBUTING.md) · [安全反馈](SECURITY.md)

项目代码采用 [MIT 许可证](LICENSE)。便携包中的独立 [FFmpeg](https://ffmpeg.org/) 程序采用 LGPL 2.1 或更高版本，许可证、对应源码和构建脚本随附在 `runtime/flowmusic-tools/`。
