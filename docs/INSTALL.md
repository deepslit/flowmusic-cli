# Portable installs · 便携版安装

[English](#english) · [中文安装说明](#中文安装说明) · [Releases](https://github.com/deepslit/flowmusic-cli/releases/latest)

| System · 系统 | `uname -m` | Archive · 下载文件 |
| --- | --- | --- |
| Apple silicon Mac | arm64 | `flowmusic-0.3.2-macos-arm64.tar.gz` |
| Intel Mac | x86_64 | `flowmusic-0.3.2-macos-x86_64.tar.gz` |
| Linux AMD64 | x86_64 | `flowmusic-0.3.2-linux-x86_64.tar.gz` |
| Linux ARM64 | aarch64 | `flowmusic-0.3.2-linux-arm64.tar.gz` |

## English

The Intel Mac archive builds two dependencies from the pinned sources. The portable download does not require Rust. Source installs on Intel Macs may require Rust, Xcode command line tools and Homebrew OpenSSL.

Run `uname -m` in a native terminal. Download the matching archive and `SHA256SUMS.txt` from the same release. The builds target macOS 15 and Ubuntu 24.04. Older systems and musl distributions such as Alpine are untested. macOS archives are not Apple-notarized. If system policy blocks a download, use the [source installation](../README.md#hear-it-for-yourself).

Install FFmpeg with `brew install ffmpeg` on macOS or `sudo apt-get update && sudo apt-get install ffmpeg` on Ubuntu. Python and uv do not need to be installed separately. Run the commands below in the download directory. Replace the first line with the appropriate filename **without** `.tar.gz`. Continue only if the checksum matches.

```sh
name=flowmusic-0.3.2-macos-arm64
grep -F "  $name.tar.gz" SHA256SUMS.txt | shasum -a 256 -c -
tar -xzf "$name.tar.gz"
cd "$name"
./flowmusic --version
./runtime/bin/python3.12 -I -B examples/demo.py
```

Open `demo/daybreak-15-30-60.html`. Keep the launcher together with its runtime. Put that folder on PATH or give MCP clients the absolute path to `flowmusic`. Use an absolute, dedicated media folder with `mcp run --root`. Do not use the installation folder as your media or account directory.

For optional online login, use a graphical session and install Google Chrome. You can set `FLOWMUSIC_CHROME_PATH` to the absolute path of your Chrome executable. Login opens a dedicated profile. Sign in yourself and close the new window. Chromium detection is best effort. Browser and account availability can vary. The demo does not require login.

## 中文安装说明

Intel Mac 的便携包已经编译好两个需要从源码构建的依赖，使用便携包无需安装 Rust。在 Intel Mac 上从源码安装时可能还需 Rust、Xcode 命令行工具及 Homebrew OpenSSL。

在原生终端运行 `uname -m`，对照上表下载对应的压缩包和同一版本的 `SHA256SUMS.txt`。构建环境为 macOS 15 和 Ubuntu 24.04。更老的系统及 Alpine 等 musl 发行版未验证。macOS 便携包未经 Apple 公证，若系统策略阻止运行，请使用[源码安装方式](../README.zh-CN.md#先听一遍)。

Mac 上用 `brew install ffmpeg`，Ubuntu 上用 `sudo apt-get update && sudo apt-get install ffmpeg`。不必另装 Python 或 uv。以下以 Linux x86_64 为例。在下载目录执行，将首行替换成对应的包名，去掉 `.tar.gz`。请确认校验通过再解压。

```sh
name=flowmusic-0.3.2-linux-x86_64
grep -F "  $name.tar.gz" SHA256SUMS.txt | shasum -a 256 -c -
tar -xzf "$name.tar.gz"
cd "$name"
./flowmusic --version
./runtime/bin/python3.12 -I -B examples/demo.py --zh
```

打开 `demo-zh/daybreak-15-30-60.html` 试听。请整体移动解压目录，保留启动器和 runtime 的相对位置。可将该目录加入 PATH，或在 MCP 客户端中使用 flowmusic 的绝对路径。用 `mcp run --root` 指向独立媒体目录，媒体和登录数据均留在安装目录之外。

本地示例无需登录。在线登录需图形桌面和 Google Chrome，可通过 `FLOWMUSIC_CHROME_PATH` 指定浏览器可执行文件的绝对路径。在独立窗口完成登录并关闭该窗口即可。支持尝试检测 Chromium，能否登录取决于浏览器和账号环境。
