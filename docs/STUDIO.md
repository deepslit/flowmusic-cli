# 音乐制作与系列短视频

便携版自带 FFmpeg。源码安装需要 PATH 中的 FFmpeg。以下示例用 `flowmusic`，在项目目录也可写成 `uv run flowmusic`。示例输入是你有权使用的音频。除明确标明的生成、对账查询和补下载外，整套流程可离线完成。已有文件不会被覆盖。

## 从一首底乐交付多版

```powershell
flowmusic score template cafe.toml --style food --seconds 30 --source bed.wav
flowmusic score align cafe.toml --mode beats --window-ms 120 --out-file cafe-aligned.toml
flowmusic score pack cafe-aligned.toml --version final --lengths 15,30,60 --out-file cafe.zip
```

解压后打开 HTML，点段落试听。每版都会生成 WAV、时间线 JSON 和通用标记 CSV。report.json 列出校验值、时长、响度、真峰值与节奏估计。ZIP 不包含原始分轨、原始配音文件、账号或本机目录。含配音的混音里仍能听到配音，段落名也可见。交付纯音乐可加 `--music-only`。交付包自身的 SHA-256 由命令返回。

- `score align` 把相邻两段的公共切点对齐到上一段音乐的邻近节拍，保留留白、总时长和连续底乐的偏移。只移动容差内且不挤压淡入淡出的切点。新清单必须与原清单同目录。已有服务端交付的曲目应保持原 profile 和输出目录。
- `audio beats` 分析实际波形。对稳定节奏估算约 60 至 188 BPM 的网格和置信度。瞬态较少、变速或多个细分节奏可能导致缺失、倍速或半速。置信度不足时返回空 beats 和 null BPM，此时 `--mode beats` 保持对应的切点。可用 `--mode onsets` 按声音起始点对齐。CSV 的 seconds 以秒为单位，kind 区分 cue、end、beats 和 onsets。
- 模板内的 bpm 与时间线里的 beat_hints 仍然是目标速度。交付包的 detected 来自各版最终混音，配音和鼓点都可能引起瞬态。要跟底鼓对齐，优先分析原始底乐。多时长导出会按比例调整切点，有逐版卡点要求时为每个时长分别建清单后再对齐。
- `--version v2` 只改变混音输出名称，适用于换旁白、微调音量和切点。请保持项目名、曲目 id 与原始生成参数稳定。要加旁白，在 project 中填写 `voice = "voice.wav"`，语音需能完整放入最短版本。

## 剪辑、混音和验收

```powershell
flowmusic audio beats bed.wav --out-file beat-map.csv
flowmusic audio cut bed.wav --start 2.25 --end 12.25 --fade-in 0.04 --fade-out 0.25 --out-file hook.wav
flowmusic audio loop hook.wav --seconds 30 --crossfade-ms 160 --out-file bed30.wav
flowmusic audio remix examples/local/remix.toml --out-file stems-mix.wav
flowmusic audio normalize bed30.wav --lufs -16 --out-file normalized.wav
flowmusic audio validate normalized.wav --seconds 30 --lufs -16 --json
```

- 截取区间、淡入和淡出以秒为单位。循环使用线性交叉淡化，结束处收尾 250 毫秒。循环原曲和节奏分析支持 300 秒以内。score 默认从头循环，需交叉淡化时先用 audio loop 制作底乐。
- [分轨清单](../examples/local/remix.toml) 最多 16 层。source 相对该文件解析，每层可指定 gain_db、delay_ms、mute、solo。选中任一 solo 后只混入独奏层，mute 优先。全静音层会跳过并报告序号，全部不可用则停止。顶层 seconds 可设为 1 至 300 秒，省略时保留最长层及延迟。
- normalize 用两遍 loudnorm 处理并复测。validate 报告综合响度 LUFS、真峰值 dBTP、响度范围 LU、静音与时长。指定目标时，默认容差为 1 LU 和 10 毫秒。真峰超过 −1 dBTP 会提示。这些是本地质检选项。自动化应检查 `passed` 和 `issues`，命令成功仅表示完成检测。过短或静音信号可能没有可测 LUFS。

## 素材库和 A/B 选版

```powershell
$a = flowmusic library add bed30.wav --title "初剪" --tags "咖啡,口播" --json | ConvertFrom-Json
$b = flowmusic library add normalized.wav --title "调整响度" --parent $a.id --rating 5 --json | ConvertFrom-Json
flowmusic library update $b.id --tags "咖啡,定稿"
flowmusic library list --tag "咖啡" --min-rating 4
flowmusic library show $a.id
flowmusic library compare $a.id $b.id --out-dir audition
flowmusic score template reuse.toml --asset $b.id --style commerce --seconds 15
flowmusic score export reuse.toml
```

打开 audition/compare.html，用 A 和 B 键在同一时间点切换，保留原混音音量。对比目录会复制两个音频文件。日常入库仅记录路径及 SHA-256，不复制原件。相同内容只登记一次，评级 0 至 5，标签修改会替换旧标签。文件移动后可重新添加相同内容更新失效路径。库按 profile 隔离，内容变化会阻止清单继续使用旧引用。

## 多条视频共用总预算

```powershell
flowmusic batch campaign examples/series.toml --dry-run --profile studio
```

[示例](../examples/series.toml) 分别制作带货、教程和探店的三份配乐。一个 campaign 引用 1 至 30 份清单，每个项目名须不同。先预检整组清单、素材、交付冲突和总预算。每个项目有独立的输出子目录。已交付且校验一致时复用。单份只交付底乐用 [batch run](SHORT_VIDEO.md)。

新生成需独立账号和明确授权。若同意该示例初次 15 credits 的预估开销，可运行 `flowmusic batch campaign examples/series.toml --max-credits 15 --profile studio`。有未决费用、某首超估算或素材失败会停止。服务端没有硬限价。重新预演并核实状态后才加 `--resume`，同时保留原总预算、profile 和目录。请勿更换 ID 来重试未确认的操作。

## 文件恢复与对账

```powershell
flowmusic data audit --limit 100 --profile studio
flowmusic data usage --profile studio
```

1. audit 检查最近操作与登记文件。missing 表示丢失，changed 表示内容变化，no_checksum 表示历史文件尚无原始校验值。素材库独立使用 library show 查验。
2. 已完成操作丢失文件，用 `data repair OPERATION` 从既有作品补下载。已有文件不覆盖，原始校验值不一致会拒绝。旧文件缺少哈希时仅验证容器和可读性。此命令访问媒体和账号元数据，不重提生成。新文件名另存用 clips download。
3. 未交付完成先检查 data list 与余额，用 `data resume OPERATION` 恢复原任务。余额待确认时禁止新提交。遇到无法归因或长期没有余额变化时，请先独立核实服务端记录。仅当已经确认该次实际扣费时，才在本地 CLI 使用 `data reconcile OPERATION --confirmed-tokens N`，单位为原始 tokens。此操作一次性记录人工确认金额，不修改线上余额、补造余额快照或重置请求标识。状态未知的原请求仍不可重发。
4. data usage 分列 observed_tokens 与 confirmed_tokens。前者是余额净变动，可能受其他客户端影响。后者是人工确认金额。不要把同一消费记两次。重试批处理会同时计入两类记录。

更多示例见 [短视频模板](SHORT_VIDEO.md) 和 [MCP 配置](MCP.md)。
