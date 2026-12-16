# Install from source · 从源码安装

[Agent installation instructions](../INSTALL.md) · [让 Agent 帮你接入](../INSTALL.md#中文)

## Source

Use Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run the following in a persistent, user-owned directory. The last command checks the CLI and MCP in a temporary profile and prints the executable path. For a Skill, replace `cli` with your [client name](../INSTALL.md#2-connect-the-current-agent).

```sh
git clone https://github.com/deepslit/flowmusic-cli.git
cd flowmusic-cli
uv run --locked --no-dev --python 3.12 python scripts/install_agent.py --agent cli
uv run --locked --no-dev flowmusic --help
```

For local audio install [FFmpeg](https://ffmpeg.org/download.html) on PATH. Intel Mac builds may need Rust, Xcode command line tools and Homebrew OpenSSL. Sign in using desktop Chrome only when you choose to work online.

## 中文安装说明

复制以下内容给你的 Agent。

```text
帮我从源码安装 https://github.com/deepslit/flowmusic-cli ，按仓库里的 INSTALL.md 接入当前 Agent 并完成离线自检。
```

## 源码安装

手动运行时准备 Git 和 uv，按上面四条命令从源码创建环境、自检并查看帮助。做本地音频处理时再准备 FFmpeg。Intel Mac 编译部分依赖可能还需要 Rust、Xcode 命令行工具和 Homebrew OpenSSL。登录由本人在桌面版 Chrome 中完成。

[Producer examples · 制作人手册](PRODUCER.md) · [MCP](MCP.md) · [Archived v0.4.0 instructions · 历史版本说明](https://github.com/deepslit/flowmusic-cli/blob/v0.4.0/docs/INSTALL.md)
