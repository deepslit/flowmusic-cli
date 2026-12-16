<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong></p>

![flowmusic-cli，一首配乐的三个剪辑版本](docs/assets/banner.svg)

# 一首底乐，剪出三个版本

给 **flowmusic-cli** 一首音乐，加上可选的口播，就能导出 15、30、60 秒三版配乐。剪辑师可以点开网页逐段试听，你只需在一份 TOML 清单里改切点、调音量，再把成品打包交付。

[![离线测试](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml/badge.svg)](https://github.com/deepslit/flowmusic-cli/actions/workflows/checks.yml)
[![版本](https://img.shields.io/github/v/release/deepslit/flowmusic-cli?color=366c63)](https://github.com/deepslit/flowmusic-cli/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.11%2B-365d8d)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-366c63)](LICENSE)

[先听一遍](#先听一遍) · [24 套模板](examples/shorts/) · [制作指南](docs/STUDIO.md) · [MCP 配置](docs/MCP.md) · [参与开发](CONTRIBUTING.md)

## macOS 和 Linux 安装

在 **[GitHub Releases](https://github.com/deepslit/flowmusic-cli/releases/latest)** 下载便携包。苹果芯片 Mac 选 `macos-arm64`，Intel Mac 选 `macos-x86_64`。Linux 支持基于 glibc 的 x86_64 和 ARM64 系统。包内含 Python 3.12、CLI、MCP 服务和示例，使用本地音频功能还需安装 FFmpeg。

[选择架构、校验并运行](docs/INSTALL.md#中文安装说明)

## 先听一遍

准备好 [uv](https://docs.astral.sh/uv/) 和 [FFmpeg](https://ffmpeg.org/download.html)，确保终端里能运行 `ffmpeg`。首次启动会下载 Python 依赖。示例在本地合成电钢琴、贝斯和底鼓，**不用准备素材、登录账号或消耗额度**。

```sh
git clone https://github.com/deepslit/flowmusic-cli.git
cd flowmusic-cli
uv run --locked python examples/demo.py --zh
```

打开 **`demo-zh/daybreak-15-30-60.html`**，分别点三版里的「大景揭晓」，听听同一个镜头落在第 7.05、14.1、28.2 秒的区别。把 `demo-zh/daybreak.zip` 发给剪辑师，解压就能试听。里面还有双声道 WAV、时间线、CSV 标记和质检报告。

<p align="center"><img src="docs/assets/player-zh.png" alt="本地试听页，30 秒版选中第 14.1 秒的大景揭晓" width="680"></p>

## 换成你的音乐

把 `bed.wav` 放在当前目录。模板先给出每段的时长和音量，之后可以在清单里改切点、留白或换曲。

```sh
uv run flowmusic score template trip.toml --style travel --seconds 30 --source bed.wav
uv run flowmusic score align trip.toml --out-file aligned.toml --window-ms 120
uv run flowmusic score pack aligned.toml --lengths 15,30,60 --out-file trip.zip
```

卡点会在相邻段落的交界处寻找附近节拍。节奏不够清晰时保留原切点。底乐不够长会循环。创建模板时加 `--voice narration.wav`，口播响起时音乐自动压低。配音需要放得进最短版本，单独交付伴奏可在打包时加 `--music-only`。

| 你要剪什么 | 可以从这些模板开始 |
| --- | --- |
| 台词多，音乐要给人声让位 | [教程](examples/shorts/tutorial.toml) · [测评](examples/shorts/review.toml) · [播客](examples/shorts/podcast.toml) |
| 重拍处切镜头 | [变装](examples/shorts/fashion.toml) · [游戏集锦](examples/shorts/gaming.toml) · [舞蹈](examples/shorts/dance.toml) |
| 留出几秒现场声 | [美食探店](examples/shorts/food.toml) · [夜市两首切换](examples/travel-switch.toml) |
| 同一款产品连发三条 | [三条视频共用预算](examples/series.toml) · [只做三首底乐](examples/campaign.toml) |

## 把重复工作交给命令行

```sh
uv run flowmusic audio beats bed.wav --out-file markers.csv
uv run flowmusic audio normalize bed.wav --lufs -16 --out-file level.wav
uv run flowmusic audio validate level.wav --lufs -16 --json
uv run flowmusic batch campaign examples/series.toml --dry-run
```

- **交付前质检**。查看 `passed` 和 `issues`，检查响度、真峰值、静音和时长。用[分轨清单](examples/local/remix.toml)设置增益、静音和独奏。
- **同一秒对比两版**。用 `library add` 入库，新版加 `--parent` 关联旧版。运行 `library compare A_ID B_ID --out-dir review`，打开试听页按 A、B 键切换。
- **接入 Agent**。用 `uv run flowmusic mcp run --root ./media` 启动 stdio 服务。37 个工具与 CLI 共用参数。媒体目录请与私人文件分开，生成与远端变更需要显式开启 `--allow-generation`。另有 [Agent Skill](skills/flowmusic-cli/SKILL.md)。

## 可选的 Flow Music 创作功能

登录自己的账号后可以规划、生成、编辑音乐和提取分轨。项目是**非官方客户端**，线上接口可能变化，创作可能消耗额度。先确认账号、模型和预估费用。

```sh
uv run flowmusic auth login --profile studio
uv run flowmusic credits --profile studio
uv run flowmusic models --profile studio
uv run flowmusic score run examples/shorts/travel.toml --dry-run --profile studio
```

在独立 Chrome 窗口中自行登录，随后关闭该窗口。每个账号使用独立 profile。确认消费后，把 `--dry-run` 换成 `--max-credits N`。预算按估算检查，延迟结算可能超出预期。中断后先查 `data audit`，再用 `data resume ID` 恢复原任务。已交付的文件丢失时用 `data repair ID` 补下载。请妥善保管会话文件和音频链接。

[命令手册](docs/USAGE.md) · [短视频配乐](docs/SHORT_VIDEO.md) · [素材与交付](docs/STUDIO.md) · [安全反馈](SECURITY.md) · [MIT 许可证](LICENSE)

MIT 许可证适用于项目代码。处理和分享音频前，请确认你有对应权限。
