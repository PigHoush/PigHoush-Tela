# AI 控制（MCP）

`tools/mcp_server.py` 把本机正在跑的 PigHoush Tela 接给支持 MCP 的客户端。协议走 stdio，服务本身不碰引擎——所有动作都打到 `127.0.0.1:<port>/api/...`，和界面用同一份状态。

## 配置

设置页「AI 控制（MCP）」→「复制 MCP 配置」，粘进客户端：

- Claude Desktop：`claude_desktop_config.json` 的 `mcpServers`
- Cursor：`.cursor/mcp.json`
- Claude Code：`claude mcp add pighoush-tela -- "<python>" "<仓库>\tools\mcp_server.py"`

命令行也能打印同一份：

```pwsh
.\.venv\Scripts\python.exe tools\mcp_server.py --print-config
```

端口按 `--port` → 环境变量 `TELA_PORT` → `17861` 取；客户端配置里带的是起服务时读到的那个值，换端口后要同步改。

## 工具

| 工具 | 作用 |
| --- | --- |
| `tela_status` | 版本、配置、环境摘要、模型就绪情况（大列表收成计数） |
| `tela_env` | 完整体检：引擎、cuBLAS、ffmpeg、驱动、显存、磁盘 |
| `tela_settings_get` / `tela_settings_set` | 读设置 / 只改传入的键 |
| `tela_presets` | 参数档与内置配方 |
| `tela_plan_windows` | 给总时长，算窗数、单窗帧数、重叠、尾部裁切 |
| `tela_preview_command` | 只拼命令行不提交，顺带看冲突诊断 |
| `tela_submit_video` / `tela_submit_image` / `tela_submit_swap` | 三个页签提交到队列 |
| `tela_queue` / `tela_queue_pause` / `tela_queue_remove` / `tela_queue_clear` | 看队列、暂停、撤单、清空 |
| `tela_cancel` | 停当前任务 |
| `tela_wait` | 等到队列空下来（上限 7200 秒），返回最后一次任务快照 |
| `tela_history` / `tela_gallery` / `tela_prompts` | 历史、产物、提示词库 |
| `tela_launch` | 服务没开时拉起来，等它就绪再返回 |

`params` 用界面同名字段，常用：`prompt`、`seconds`、`aspect`、`mp`、`steps`、`cfg`、`shift`、`sampler`、`knots`、`seed`、`lora`、`lora2`、`extra_loras`、`ref_images`、`first_frame`、`last_frame`、`spark_mode`、`window_mode`、`window_frames`、`window_overlap`。字段全表见 `docs/contracts.md`。

## 使用顺序建议

1. `tela_status` / `tela_env` 确认引擎、模型、显存就绪
2. `tela_plan_windows` 定分窗
3. `tela_preview_command` 看完整命令行与冲突
4. `tela_submit_video` 入队
5. `tela_wait` 等 `idle`，再从 `tela_history` / `tela_gallery` 取产物名

提交只进队列：正在跑的那条不会被挤掉。要立刻跑新任务，先在界面停当前任务，或用 `tela_cancel`。

## 边界

- 只连回环地址，不引入独立鉴权；安全口径与 README「安全边界」一节相同——等于把界面交给了这个客户端，只在本机用。
- 结果过大时返回 `truncated` + `preview`，按提示换更细的参数（如 `tela_history` 带 `limit`）。
- 服务没开时工具返回「连不上服务」，不会自行起进程；要起就显式 `tela_launch`。
