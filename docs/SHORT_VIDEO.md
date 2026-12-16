# 短视频配乐工作流

用同一份 TOML 交接音乐、口播、时间点和音量。成品是剪辑软件可导入的 48 kHz 双声道 16 位 PCM WAV，配套 JSON 记录每段的时间、增益和参考拍点。多版本导出还会生成可在本地打开的 HTML 试听页。画面、字幕和发布留给剪辑软件。

## 按视频类型选模板

运行 `flowmusic score styles` 可看每种风格的建议速度、配器、四段文案、百分比切点和增益。模板支持 1 至 300 秒。所有示例见 [24 份可编辑清单](../examples/shorts/)。

| 创作方向 | 模板名 | 剪辑用法 |
|---|---|---|
| 解说与知识 | talk、tutorial、review、news、podcast | 金句起头，讲解和关键步骤降低音乐，尾声轻收 |
| 电商与消费 | commerce、unboxing、beauty、fashion | 卖点与实证分开，拆封留原声，变装重拍突出 |
| 餐饮与本地生活 | food、cooking、realestate | 试吃、锅铲声、讲户型时让出声场 |
| 日常记录 | travel、vlog、pets、craft | 远景揭晓、小惊喜、成品展示时抬高音乐 |
| 动作与节奏 | gaming、fitness、dance、cars、event | 高光预告、跟练节拍、引擎留声、活动高潮 |
| 人物和故事 | documentary、comedy、drama | 采访、对话、包袱前停顿与反转 |

## 已有音乐或配音

便携版已内置 FFmpeg。源码安装时将 FFmpeg 加入 PATH。把有权使用的 bed.wav 放在清单旁，运行下列命令。CLI 也可用 `uv run flowmusic`。路径相对清单文件解析，输出目录相对命令工作目录解析。

```powershell
flowmusic score template trip.toml --style travel --seconds 30 --source bed.wav
flowmusic score cuts trip.toml --lengths 15,30,60 --out-dir cuts
flowmusic audio inspect cuts/trip-30s-mix.wav
flowmusic audio normalize cuts/trip-30s-mix.wav --out-file normalized.wav --lufs -16
```

打开 cuts/trip-15-30-60.html，点段落跳听。移动时一起保留同目录 WAV。多版本按比例移动切点，起点与 offset 相等时同步调整素材偏移，手工指定的其他偏移保持不变。不会改变音乐速度。素材不足时从头循环，建议试听接缝，必要时改用更合适的段落。

```powershell
flowmusic score template lesson.toml --style tutorial --seconds 60 --source bed.wav --voice voice.wav
flowmusic score export lesson.toml --out-dir lesson
```

配音从零秒开始，侧链压缩根据配音轨音量压低背景音乐。请先剪好语音，过长时会拒绝导出，多版本按最短版本检查。音量检测不会识别说话人，底噪也会触发压低。仅需配乐时省略 voice 或用 --music-only。以上命令禁用网络，无需登录。normalize 采用两遍 loudnorm 并复测成品，更多用法见 [制作与交付指南](STUDIO.md)。

## 需要创作新曲

```powershell
flowmusic score template launch.toml --style commerce --topic "便携咖啡机的三个卖点" --seconds 15
flowmusic score run launch.toml --dry-run
flowmusic score run examples/travel-switch.toml --dry-run
flowmusic batch run examples/campaign.toml --dry-run
```

预演只读本地记录。返回 generate、local、reuse、resume 四种动作。estimated_new_credits 是本次新提交估算，estimated_total_credits 还计入清单中已消费和待确认的曲目。以上三个新项目依次估算 5、10、15 credits。服务器没有硬限价，延迟、外部消费或单价变化都可能超出估算。纯提示词预演不需要 ffmpeg，实际交付需要。

获得对应账号与预算授权后，按需执行下列命令。生成使用 Flow Music 的 Lyria 4 纯音乐，短片按至少 45 秒请求，再本地剪辑。配音和 source 文件仅供本地混音。默认关闭二创权限，持有链接的人仍可能访问歌曲。

```powershell
flowmusic score run launch.toml --max-credits 5 --profile studio
flowmusic score cuts launch.toml --lengths 6,15,30 --profile studio
flowmusic batch run examples/campaign.toml --max-credits 15 --profile studio
```

- score run 生成缺少的曲目并混音。batch run 仅交付原曲，允许没有 cues 的清单。score export 和 score cuts 只使用已有文件或当前 profile 已结算的交付记录。默认输出到配置的输出目录下的项目子目录。
- 生成按清单内曲目逐个执行。每首估算 60 tokens，12 tokens 约为 1 credit。预算是整份清单的目标，重跑时包含之前已完成的曲目。缺预算、待结算、超估算或静音会停止。不要同时在其他客户端消费。
- 中断后用相同 profile、清单和输出路径执行预演。核查 `data list` 和 `credits` 后加 `--resume` 恢复已提交的任务。若还需生成新曲，要同时传入总预算。只有计划没有渲染回执时，恢复会明确报 plan_only。先核实账单和网页状态。
- 项目 name 和轨道 id 共同标记一首新曲。改变生成参数或输出位置会触发冲突。改剪同一首时保留原始参数，用 score cuts 或在新清单中引用已交付 WAV 的 source。新一轮创作请用新的项目名和预算。已有混音只在清单、输入内容与 WAV 校验值一致时复用。没有旧版请求记录的曲目请通过 source 引用。

## 自定义剪辑

参考 [夜市两首切换](../examples/travel-switch.toml) 和 [咖啡新品三条素材](../examples/campaign.toml)。前者在 9.5 至 11 秒留白，最后 5 秒回到开场主题。后者交付三首独立底乐。

- project 需要 name、style、seconds，选填 voice。name 与轨道 id 使用 1 至 48 个英文字母、数字、下划线或短横线。中文文件名会自动得到稳定的项目名，也可通过 `--name` 指定。
- 每份有 1 至 20 个 tracks。每条指定 id、bpm，以及 source、asset、prompt 其中一项。生成时可选 duration，范围 45 至 300 秒。支持 WAV、MP3、M4A、FLAC、OGG。
- 最多 32 段 cues，需按时间排序，允许留白，不允许重叠。track 对应轨道 id，label 是显示名称。start 与 end 为视频时间，offset 从素材中定位。时间单位为秒，精度为毫秒。可调 gain_db、fade_in、fade_out。分段增益在自动压低前应用。
- 拍点由目标 BPM 和 offset 推算，不能保证模型按指定节拍演奏。导入剪辑软件后请根据实际鼓点微调。剪辑点会准确控制本地音量和素材切换，音乐本身的段落依赖原曲。

更多检查项见 [验收场景](SHORT_VIDEO_SCENARIOS.md)。
