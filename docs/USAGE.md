# 使用指南

先按[安装指引](../INSTALL.md#中文)从源码接入 Agent。手动运行时在源码目录使用 `uv run --locked --no-dev flowmusic`，本地音频处理需要 FFmpeg。下文简写为 `flowmusic`。日常请求使用 HTTP，Chrome 仅用于登录。参考音频、局部重写与 A/B 试听见[制作人手册](PRODUCER.md#中文)。

[0.3 制作与交付指南](STUDIO.md) 涵盖素材库、A/B 试听、分轨混音、实测节奏、系列总预算、文件修复和未决费用处理。

## 短视频与重复请求

[配乐指南](SHORT_VIDEO.md) 包含 score、batch、audio 的用法、计费和时间线示例。

从 0.2 起，同一 profile 的 plan、generate、edit、stems 自动复用相同请求。输出路径、文件格式、参考文件内容都参与匹配，最大预算不参与匹配。自动匹配仅适用于升级后有请求记录的操作。要明确区分版本，可在首次调用时指定 `--request-id promo-v1`。同一 ID 不能用于其他参数。需要重新创作时换一个 ID 和输出文件名，并重新检查预算。不要用新 ID 绕过状态未知的请求。

退出登录会保留账号绑定摘要。换号请使用新 profile。旧目录若有历史、无会话且无法核实归属，也应另建 profile。恢复会沿用原来的格式、裁剪与交付路径，双格式请求需两种文件齐全。只读下载不会阻碍最近一次消费对账。

## 独立账号

```powershell
flowmusic auth login --profile studio
flowmusic auth list
flowmusic auth use studio
flowmusic auth status --json
flowmusic credits --json
flowmusic models --json
```

在独立 Chrome 窗口完成登录。默认模式检测到完整、未过期的 Flow Music 会话就自动关闭专用窗口。Agent 以命令成功返回为准。提前关闭表示取消，超时或登录了其他账号都不会替换旧会话。登录默认等待 600 秒，可用 `--timeout` 调整到 1 至 3600 秒。

如果 Google 拒绝当前窗口，先关闭它，再运行 `flowmusic --profile studio auth login --manual`。此模式使用普通 Chrome，登录完成后请手动关闭本次新开的专用窗口，CLI 才能接收会话。不要在专用窗口做其他工作。

`auth status` 只检查本地记录。`expired: true` 表示访问令牌到期，下次在线读取会尝试自动续期。先用同一 profile 执行 `credits` 检查，避免重复登录。需要提前续期时运行 `auth renew`。本机忘记凭据用 `auth logout`，该命令保留作品目录与历史。

Windows 下默认数据目录是 `%LOCALAPPDATA%\flowmusic-cli`，其他系统默认使用 `~/.local/share/flowmusic-cli`。每个 profile 有自己的会话、操作锁和数据库。切换账号时请新建 profile。

## 规划与创作

```powershell
flowmusic plan "室内乐，温和的三拍子" --instrumental --length 45 --bpm 96 --out-file plan.json
flowmusic generate --plan plan.json --format both --max-credits 5 --out-file cue.wav
flowmusic generate "夜航，缓慢推进" --lyrics-file verse.txt --duration 60 --out-file night.wav
flowmusic generate "使用参考动机写一首钢琴小曲" --ref own.wav --instrumental --duration 45 --trim
```

每个生成示例都会创建作品。只运行需要的一条。计划文件包含服务器的 song_plan_id、conversation_id 及可读摘要。渲染引用服务端计划，修改本地摘要不会重写它。要改意图请重新规划。文本歌词用 `--lyrics`，文件用 `--lyrics-file`。如需成品标题可传 `--title`。

- 默认模型为 lyria4，可显式选 lyria3.5 或 lyria3-pro。每次提交前检查当前账号的模型目录。旧模型只走直接生成。不会自动切换型号。
- 时长和 BPM 是提示。CLI 接收 1–300 秒和 20–300 BPM，服务端可能无法兑现。只有超长时 `--trim` 才在本地按秒裁剪并淡出一秒。云端原件不受影响。短曲不会拉伸或自动重抽。
- 参考音频支持本地 WAV、MP3、M4A、FLAC 和 OGG 容器检查。实际接收能力以服务端为准，本次只实测 WAV。检查模型限制、上传并轮询，只有通过审核才确认和绑定。使用有权上传的音频。
- 默认 `--private` 会关闭成曲二创并回读。作品仍可能通过链接访问。`--public` 保留服务端默认权限，不主动发布到动态。
- `--format wav|m4a|both` 控制实际扩展名。两个格式共用输出基名。未传目标路径时使用输出目录与作品 ID。同名文件不会覆盖。

## 修改、分轨与下载

```powershell
flowmusic clips list --limit 10
flowmusic clips show CLIP_ID
flowmusic clips download CLIP_ID --format both --out-file saved.wav
flowmusic clips privacy CLIP_ID --private
flowmusic edit CLIP_ID "第八秒起把钢琴换为拨弦" --start 8 --end 22 --out-file variation.wav
flowmusic edit CLIP_ID "用普通话重新填词，保留旋律和节奏"
flowmusic edit CONVERSATION_ID "让低音更有力度" --conversation
flowmusic stems CLIP_ID --format both --out-dir tracks
```

替换大写占位符。列表限制只裁剪本次服务器返回的页面。编辑会创建新版本，精确保留旋律、翻译质量和指令执行程度需要试听。对话模式依赖 Producer，遇到追问或没有授权工具回执时会停止。分轨默认下载原生 M4A，明确要求 WAV 时先取原生 WAV，缺失时用 ffmpeg 解码 M4A。JSON 中的 decoded 和 source_format 标明来源，silent 表示 WAV 样本是否全静音。空轨不代表下载失败。

## 对账与中断恢复

```powershell
flowmusic data list --limit 10 --json
flowmusic data resume OPERATION --format both --out-dir recovered
flowmusic data usage --json
```

OPERATION 使用本地操作 ID。新作、编辑、分轨均先落库，保存服务端任务标识。恢复命令不会重新提交生成。无法取得任务 ID、上传被中止或需要进一步对话时，请先核查网页和余额。下载单独失败可用 clips download。已完成操作直接返回目录记录。分轨用原输出目录和格式恢复，已登记文件可复用。

默认每次估算上限 5 credits。按 12 tokens/credit 检查，生成与编辑估算 60 tokens，分轨 10，规划未观察到单独扣费。没有服务端硬限价，计价变化、对话调用多个工具和延迟结算都可能突破估算。settlement_pending 为 true 时先对账。只有最近操作可根据新余额补记差额，避免把后来任务重复归因。

usage 的 unique_assets 对本机完成或部分成功的生成、编辑、分轨按资产 ID 去重，排除纯下载和网页历史。observed_tokens 为有起止快照的本机操作正差额，包含同期其他消费的可能性，缺终点时列入 pending。model 记录实际提交名，不证明后端推理版本。

全局 `--json`、`--profile`、`--env-file`、`--verbose` 可以放在子命令前后。日志走 stderr。失败返回 error，内含 code、route、charged、next_action、retryable、remediation_hint 等。退出码 2 是输入或本机问题，3 是登录问题，4 是远端或忙碌状态，5 是扣费风险，130 是用户中断。提交后断线时勿盲目重试。

## 配置

```powershell
flowmusic config path
flowmusic config list
flowmusic config set format both
flowmusic config get format
flowmusic config unset format
```

config 读写用户主目录配置层。优先级由高到低为命令行参数、进程环境、指定文件或工作目录 .env、FLOWMUSIC_HOME 下 .env、默认值。显式 `--env-file` 优先于 FLOWMUSIC_ENV_FILE，两者替换工作目录文件。文件缺失会报错。config 命令跳过普通启动校验以便修复。可设置项见 [.env.template](../.env.template)。代理沿用 HTTPX 的进程环境变量，不在日志打印地址。

## 可选 Gemini API

仅显式选择 `--provider gemini` 或将其设为配置时使用。需要在进程环境中提供 GEMINI_API_KEY，使用独立 API 账单，不消耗 Flow Music 额度，不能用 --max-credits 约束。请确认 API 费用后再运行。

```powershell
flowmusic generate "轻柔弦乐，45 秒" --provider gemini --model lyria4 --format wav --out-file api.wav
```

实现基于 [Google 音乐生成文档](https://ai.google.dev/gemini-api/docs/music-generation) 的 Interactions 接口，支持文本、可选内联音频与 WAV。无 Flow Music 计划、作品权限和分轨语义。只做过离线契约验证。
