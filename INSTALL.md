# Install flowmusic-cli for this agent

[中文](#中文) · [Agent Skill](skills/flowmusic-cli/SKILL.md) · [CLI examples](README.md#run-from-source)

Use this guide when a user asks you to install [deepslit/flowmusic-cli](https://github.com/deepslit/flowmusic-cli). This is a source checkout with an isolated Python environment. Select **one** integration for the current client. Installing does not authorize sign-in, uploads, generation, remote changes or spending.

## 1. Get the source

Use Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). If uv is absent, use the environment's normal user-level package manager. uv can provision Python 3.12. Check for FFmpeg on PATH for local audio work. The agent and core CLI work without it.

Choose a persistent, user-owned directory outside account data and media projects. For example, run these commands from the user's home directory.

```sh
git clone https://github.com/deepslit/flowmusic-cli.git .local/opt/flowmusic-cli
cd .local/opt/flowmusic-cli
```

If a checkout exists, confirm its origin and working tree first. Reuse a matching checkout. Preserve local edits and existing environments. For an update on a clean main branch, use `git pull --ff-only` and rerun setup. The client will use the executable inside this checkout, so keep it in place.

## 2. Connect the current agent

For Codex, run the line below. For other clients, replace the last option as shown in the table. Run only the relevant command.

```sh
uv run --locked --no-dev --python 3.12 python scripts/install_agent.py --agent codex
```

| Client | Option | Result |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `--agent codex` | User skill under `~/.agents/skills`. Reuses an existing copy in `$CODEX_HOME/skills` or `~/.codex/skills`. |
| [Claude Code](https://code.claude.com/docs/en/skills) | `--agent claude` | User skill in `~/.claude/skills` |
| [Antigravity](https://antigravity.google/docs/skills/) | `--agent antigravity` | User skill in `~/.gemini/config/skills` |
| Another Skill client or a custom path | `--skills-dir "/absolute/path/to/skills"` | Creates just `flowmusic-cli/SKILL.md` inside that directory |
| MCP client | `--agent mcp` | Checks stdio and prints `mcpServers.flowmusic` for the current machine |
| Shell agent or manual CLI | `--agent cli` | Checks the environment and prints the command path |

For a Skill client, use the absolute executable recorded in the installed Skill. For MCP, merge only the returned Flow Music entry through the client's supported configuration mechanism. Use a dedicated media directory, preserve unrelated servers and leave `--allow-generation` off. The installer itself never rewrites client settings. If the client cannot be configured automatically, report what remains and the generated entry.

## 3. Verify and report

The installer checks CLI version and JSON, lists the MCP tools and calls a local tool in a temporary profile. If FFmpeg is available, it runs the producer demo there. Dependencies may download during setup. The checks need no account or network service.

Report the checkout, command path, version, integration path or MCP status, tool count and audio check. If `audio_check` was skipped, say that FFmpeg is missing. For local mixing, install it using a supported package manager within the user's permissions and rerun setup. Some clients discover skills on the next session. Never claim the client loaded the integration unless you verified it.

Existing unmanaged or locally edited skills are preserved. A legacy managed skill is backed up as `SKILL.md.previous` on migration. Repeating setup with unchanged inputs leaves the skill untouched. To remove the integration, remove only its managed Skill or MCP entry. Account data and media are separate.

## 中文

1. 使用 Git 和 uv，把上面的仓库克隆到用户自己的长期目录，保留源码和独立虚拟环境。已有安装先核对仓库来源和本地改动。升级时在干净的 main 分支执行 `git pull --ff-only`，再运行安装命令。
2. 按上表只接入当前客户端。Codex 用 `--agent codex`，Claude Code 用 `--agent claude`，Antigravity 用 `--agent antigravity`。自定义目录用 `--skills-dir` 指向技能父目录。只需要命令行时选 `--agent cli`。
3. Skill 内会写入可执行文件的绝对路径。若选择 `--agent mcp`，安装脚本会打印适合本机的配置。Agent 应将其中的 `mcpServers.flowmusic` 合并到当前客户端，保留其他配置并指定独立媒体目录。默认关闭在线生成权限。
4. 用临时目录验证 CLI、JSON 和 MCP。已安装 FFmpeg 时还会生成离线试听页，未安装则如实报告跳过。无需登录、上传或消费。向用户报告版本、安装路径、接入结果和自检状态。若客户端需要新会话才能发现 Skill，请说明。
5. 重复安装不会覆盖自建 Skill 或修改过的新版副本。旧版受管副本会先备份为 `SKILL.md.previous`。卸载时仅移除对应的受管 Skill 或 MCP 条目，保留账号和媒体文件。
