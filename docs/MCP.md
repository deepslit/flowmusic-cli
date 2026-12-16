# MCP 与 Agent Skill

## 本机 stdio

在源码目录运行下列命令，获取本机的启动配置。将结果里的 `mcpServers.flowmusic` 合并到当前客户端，使用单独的媒体目录。下方路径仅作示例。

```sh
uv run --locked --no-dev --python 3.12 python scripts/install_agent.py --agent mcp
```

```json
{
  "mcpServers": {
    "flowmusic": {
      "command": "C:/src/flowmusic-cli/.venv/Scripts/flowmusic.exe",
      "args": ["--profile", "studio", "mcp", "run", "--root", "C:\\media\\soundtracks"]
    }
  }
}
```

默认允许只读查询及媒体目录内下载。明确授权消费和远端修改后才在 args 里添加 `--allow-generation`，启用 plan、generate、edit、stems、clips_privacy、data_resume。Gemini 另需进程环境 FLOWMUSIC_MCP_GEMINI=1 和 GEMINI_API_KEY。不要向模型提供密钥。

客户端提供相对文件名，服务器固定 profile 和媒体根目录。根目录只用于媒体，勿放私密文档。UNC、设备命名空间、盘符、上级目录、越界链接和 NTFS 数据流路径被拒绝。MCP 不暴露切换账号、登录、读取凭据或修改配置的能力。

公开工具与 CLI 共用字段、枚举和数值范围。工具名用下划线连接子命令。列表为 auth_status、credits、models、plan、generate、edit、stems、clips_list、clips_show、clips_download、clips_privacy、data_list、data_usage、data_resume。布尔值不接受整数代替，反之亦然。业务错误会返回 ok=false，输入类型错误可能由 MCP 直接拒绝。恢复与扣费语义见 [使用指南](USAGE.md)。

## 短视频工具

新增 score_styles、score_template、score_export、score_cuts、audio_inspect、audio_normalize，以及 score_run 和 batch_run。前六项只读写本地媒体文件，后两项默认只允许 dry_run=true。执行需要服务器显式开启 --allow-generation，新增消费还要提供 max_credits。模板内的 source 和 voice 相对清单所在目录解析，路径也受媒体根目录限制。

例子使用 score_template 创建清单，随后调用 score_cuts，可离线得到三版 WAV、时间线和 HTML 试听页。

```json
{"file":"trip.toml","style":"travel","source":"bed.wav","seconds":30}
```

```json
{"file":"trip.toml","lengths":"15,30,60","out_dir":"cuts"}
```

## 0.3 制作工具

服务现有 38 个共享工具。`audio_audition` 使用 `file`、`revision`、`start`、`end`、`out_file` 和可选的 `context` 生成本地 A/B 试听页。详见[制作人手册](PRODUCER.md#中文)。新增的离线命令包括 audio_cut、audio_loop、audio_remix、audio_beats、audio_validate、score_align、score_pack、library_add、library_list、library_show、library_update、library_compare 和 data_audit。素材库会在当前 profile 保存本地索引。只能操作媒体根目录内的文件。

batch_campaign 默认只允许 dry_run=true。实际执行及 data_repair 须开启 --allow-generation，补下载只访问已有资产。data_reconcile 仅供本机 CLI 在确知扣费时使用。命令细节见 [制作与交付](STUDIO.md)。

## 本机 HTTP

给服务器和客户端配置同一个高熵随机 Bearer 令牌，至少 32 个字符。服务器从 FLOWMUSIC_MCP_TOKEN 读取，通过 `flowmusic --profile studio serve --port 8765 --root output` 启动。地址为 `http://127.0.0.1:8765/mcp`。客户端使用 Authorization Bearer 请求头。仅用于本机，勿转发至公网。未提供令牌时拒绝启动。

## Agent Skill

按[安装指引](../INSTALL.md#中文)只接入当前客户端。安装脚本完成离线自检后，把本机命令的绝对路径写入 [Skill](../skills/flowmusic-cli/SKILL.md) 的受管副本。可在任意项目目录调用，无需全局修改 PATH。部分客户端需要打开新会话才能发现。
