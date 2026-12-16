# Portable Flow Music · 解压即用

[English](#english) · [中文安装说明](#中文安装说明) · [GitHub Releases](https://github.com/deepslit/flowmusic-cli/releases/latest)

| System · 系统 | CPU | Download · 下载 |
| --- | --- | --- |
| Windows | x64 | [Windows ZIP](https://github.com/deepslit/flowmusic-cli/releases/download/v0.4.0/flowmusic-0.4.0-windows-x86_64.zip) |
| Apple silicon | arm64 | [Mac ARM64](https://github.com/deepslit/flowmusic-cli/releases/download/v0.4.0/flowmusic-0.4.0-macos-arm64.tar.gz) |
| Intel Mac | x86_64 | [Mac Intel](https://github.com/deepslit/flowmusic-cli/releases/download/v0.4.0/flowmusic-0.4.0-macos-x86_64.tar.gz) |
| Linux glibc | x86_64 | [Linux AMD64](https://github.com/deepslit/flowmusic-cli/releases/download/v0.4.0/flowmusic-0.4.0-linux-x86_64.tar.gz) |
| Linux glibc | aarch64 | [Linux ARM64](https://github.com/deepslit/flowmusic-cli/releases/download/v0.4.0/flowmusic-0.4.0-linux-arm64.tar.gz) |

[SHA256SUMS.txt](https://github.com/deepslit/flowmusic-cli/releases/download/v0.4.0/SHA256SUMS.txt) · [Flow Music for agents](../README.md) · [中文主页](../README.zh-CN.md)

## English

Select the archive above. The Python wheel and GitHub source archives are separate developer downloads. The portable builds include CPython 3.12, dependencies, an audio-only FFmpeg executable, examples and an agent skill. No installer, network or account is required for the offline demo.

### Windows x64

In PowerShell compare the SHA-256 hash with the checksums file, then extract. A short destination path avoids Windows path limits. Run the CLI from a terminal.

```powershell
$name = "flowmusic-0.4.0-windows-x86_64"
Get-FileHash "$name.zip" -Algorithm SHA256
Expand-Archive "$name.zip" -DestinationPath .
Set-Location $name
.\flowmusic.exe --version
.\runtime\python.exe -X utf8 -I -B examples\producer.py
```

### macOS and Linux

Use `uname -m` to select the archive. Substitute the correct name below. Verify the checksum before extraction. You can use `sha256sum -c -` instead of `shasum -a 256 -c -` on Linux.

```sh
name=flowmusic-0.4.0-macos-arm64
grep -F "  $name.tar.gz" SHA256SUMS.txt | shasum -a 256 -c -
tar -xzf "$name.tar.gz"
cd "$name"
./flowmusic --version
./runtime/bin/python3.12 -X utf8 -I -B examples/producer.py
```

Open `producer-demo/review.html`. Keep the whole directory together when moving it. For MCP set the absolute path to the launcher and point `--root` at a dedicated media directory. The account store is separate. Online access needs your own account and a desktop session with Chrome for login. Set `FLOWMUSIC_CHROME_PATH` if Chrome is in a custom location.

The release targets Windows x64, macOS 15 and Ubuntu 24.04. Older systems and musl distributions are untested. Windows builds have no publisher signature. Mac binaries are not Apple-notarized. Use a source install if your device policy blocks a download.

### Source

For development, install [uv](https://docs.astral.sh/uv/) and [FFmpeg](https://ffmpeg.org/download.html) on PATH. Intel Mac source installs may also require Rust, Xcode command line tools and Homebrew OpenSSL.

```sh
git clone https://github.com/deepslit/flowmusic-cli.git
cd flowmusic-cli
uv sync --locked
uv run flowmusic --version
uv run python examples/producer.py
```

## 中文安装说明

在上表下载对应的 ZIP 或 tar.gz 便携包。开发用的 wheel 和 GitHub 自动生成的源码包不含运行环境。五个便携包都带 Python 3.12、依赖、音频版 FFmpeg、示例和 Agent Skill。离线试用无需安装、联网或登录。

- **Windows x64** 使用[上方 PowerShell 命令](#windows-x64)核对 SHA-256 后解压。建议选较短的路径，避免 Windows 路径长度限制。在解压目录运行 `.\flowmusic.exe --version`。
- **Mac 和 Linux** 先用 `uname -m` 查架构，按[上方终端步骤](#macos-and-linux)替换包名、校验并解压。Linux 也可以用 `sha256sum -c -` 校验。运行 `./flowmusic --version`。
- 示例生成 `producer-demo/review.html`。用浏览器打开，按空格播放，按 A、B 同步切换。再次试用请换新目录，已有文件不会覆盖。
- 整体移动解压目录，保留启动器与 runtime 的相对位置。MCP 使用启动器的绝对路径，`--root` 单独指向媒体目录。账号数据保存在安装目录外。在线功能需要账号，首次登录需要桌面版 Chrome。自定义路径可设置 `FLOWMUSIC_CHROME_PATH`。
- 测试环境为 Windows x64、macOS 15 和 Ubuntu 24.04。更老的系统和 Alpine 等 musl 系统未验证。Windows 无发布者签名，Mac 未经 Apple 公证。若系统策略阻止运行，请用源码安装。

### 源码安装

开发时先准备 uv 和 PATH 中的 FFmpeg，再按[源码命令](#source)同步环境。Intel Mac 从源码安装依赖时可能还需 Rust、Xcode 命令行工具和 Homebrew OpenSSL。

### FFmpeg

Portable archives include a separate [FFmpeg](https://ffmpeg.org/) 8.1.4 audio executable under LGPL 2.1 or later. Its unmodified source archive, license and build script are inside `runtime/flowmusic-tools/`. The CLI runs it as a subprocess. See [build instructions](../CONTRIBUTING.md).

各便携包都附带独立的 FFmpeg 8.1.4 音频程序，许可证为 LGPL 2.1 或更高版本。原始源码压缩包、许可证及构建脚本位于 `runtime/flowmusic-tools/`。
