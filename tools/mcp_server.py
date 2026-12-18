"""MCP 桥：把本机正在跑的 PigHoush Tela 交给支持 MCP 的 AI 客户端。

口径（改之前先读）：
- 纯标准库，走 stdio 传 JSON-RPC，日志一律进 stderr，stdout 只放协议消息。
- 不复制界面里的业务逻辑：所有动作都打到本机 REST（`127.0.0.1:<port>/api/...`），
  界面里看到的状态就是 AI 读到的状态，不存在第二份真相。
- 只连回环地址；端口按 `--port` → 环境变量 `TELA_PORT` → `17861` 取。
- 提交类工具默认进队列（`/api/queue/*`），不抢正在跑的那条；要立刻跑得先在界面上停。
- 服务没开时不自行拉起来，除非显式调用 `tela_launch`。
"""

import argparse
import inspect
import json
import os
import pathlib
import subprocess
import sys
import time
import typing
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:17861"
TIMEOUT = 30.0
MAX_TEXT = 12000
MAX_READ = 8 * 1024 * 1024

PROTOCOL = "2024-11-05"

def _log(msg: str) -> None:
    sys.stderr.write(f"[mcp] {msg}\n")
    sys.stderr.flush()


def _call(method: str, path: str, body: typing.Any = None, timeout: float = TIMEOUT) -> dict[str, typing.Any]:
    """一条 HTTP 调用；失败也返回结构化结果，方便直接塞进工具结果里。"""
    url = f"{BASE}{path}"
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_READ)
            return {"ok": True, "status": resp.status, "data": json.loads(raw or b"{}")}
    except urllib.error.HTTPError as err:
        detail = ""
        try:
            detail = err.read(4096).decode("utf-8", "replace")
        except Exception:
            pass
        return {"ok": False, "status": err.code, "error": detail or str(err.reason)}
    except urllib.error.URLError as err:
        return {"ok": False, "status": 0, "error": f"连不上服务（{url}）：{err.reason}；先 tela_launch 或手动启动"}
    except Exception as err:
        return {"ok": False, "status": 0, "error": f"{type(err).__name__}: {err}"}


def _idle() -> tuple[bool, dict[str, typing.Any], dict[str, typing.Any]]:
    task = _call("GET", "/api/task")
    queue = _call("GET", "/api/queue")
    t = task.get("data") if task.get("ok") else {}
    q = queue.get("data") if queue.get("ok") else {}
    running = bool((t or {}).get("running"))
    busy = bool((q or {}).get("system_busy")) or bool((q or {}).get("running"))
    return (not running and not busy), t or {}, q or {}


def tool_status() -> dict[str, typing.Any]:
    """整体状态，但把 models 里的大列表收成计数：AI 要清单时该用读写模型目录的工具，
    不然一次调用就把上下文塞满。"""
    got = _call("GET", "/api/status")
    if not got.get("ok"):
        return got
    d = got.get("data") or {}
    src = d.get("models") or {}
    slim: dict[str, typing.Any] = {k: src.get(k) for k in
                                   ("configured", "root", "ready_for_video", "ready_for_swap",
                                    "ready_for_image", "catalog_missing_count", "catalog_missing_gb")
                                   if k in src}
    for key in ("slots", "names", "available_dit", "available_loras", "available_upscalers",
                "catalog_packages"):
        if isinstance(src.get(key), list):
            slim[f"{key}_count"] = len(src[key])
    return {"ok": True, "data": {"version": d.get("version"), "config": d.get("config"),
                                 "env": d.get("env"), "counts": d.get("counts"),
                                 "task": d.get("task"), "models": slim,
                                 "llm_enabled": d.get("llm_enabled"),
                                 "video_size_map": d.get("video_size_map")}}


def tool_env() -> dict[str, typing.Any]:
    return _call("GET", "/api/env/doctor")


def tool_settings_get() -> dict[str, typing.Any]:
    return _call("GET", "/api/settings")


def tool_settings_set(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    patch = args.get("patch")
    if not isinstance(patch, dict) or not patch:
        return {"ok": False, "error": "patch 必须是非空对象"}
    return _call("POST", "/api/settings", patch)


def tool_presets() -> dict[str, typing.Any]:
    return _call("GET", "/api/presets")


def tool_plan(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    body = {k: args[k] for k in ("seconds", "window_mode", "window_frames", "window_overlap", "fps") if k in args}
    return _call("POST", "/api/plan-windows", body)


def tool_preview(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    mode = str(args.get("mode") or "video")
    params = args.get("params")
    if not isinstance(params, dict):
        return {"ok": False, "error": "params 必须是对象（界面同名字段，如 prompt/seconds/aspect/mp/steps/cfg/sampler）"}
    return _call("POST", "/api/preview-cmd", {"mode": mode, "params": params})


def tool_submit(mode: str, args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    params = args.get("params")
    if not isinstance(params, dict):
        return {"ok": False, "error": "params 必须是对象（界面同名字段）"}
    return _call("POST", f"/api/queue/{mode}", params)


def tool_queue() -> dict[str, typing.Any]:
    return _call("GET", "/api/queue")


def tool_queue_pause(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    return _call("POST", "/api/queue/pause", {"paused": bool(args.get("paused", True))})


def tool_queue_remove(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    item_id = str(args.get("item_id") or "").strip()
    if not item_id:
        return {"ok": False, "error": "缺 item_id"}
    return _call("POST", f"/api/queue/{item_id}/remove", {})


def tool_queue_clear() -> dict[str, typing.Any]:
    return _call("POST", "/api/queue/clear", {})


def tool_cancel() -> dict[str, typing.Any]:
    return _call("POST", "/api/task/cancel", {})


def tool_wait(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    limit = float(args.get("timeout_sec") or 600)
    limit = max(10.0, min(limit, 7200.0))
    poll = max(2.0, float(args.get("poll_sec") or 5))
    started = time.time()
    while True:
        idle, task, queue = _idle()
        if idle:
            return {"ok": True, "data": {"idle": True, "waited_sec": round(time.time() - started, 1),
                                         "task": task, "queue": queue}}
        if time.time() - started >= limit:
            return {"ok": True, "data": {"idle": False, "waited_sec": round(time.time() - started, 1),
                                         "task": task, "queue": queue, "note": "到时间还没跑完"}}
        time.sleep(poll)


def tool_history(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    q = ""
    if args.get("kind"):
        q = f"?kind={args['kind']}"
    got = _call("GET", f"/api/history{q}")
    limit = int(args.get("limit") or 20)
    if got.get("ok"):
        data = got.get("data") or {}
        items = data.get("items") if isinstance(data, dict) else None
        if isinstance(items, list):
            data["items"] = items[:limit]
    return got


def tool_gallery(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    got = _call("GET", "/api/gallery")
    limit = int(args.get("limit") or 30)
    if got.get("ok"):
        data = got.get("data") or {}
        for key in ("videos", "images", "items"):
            if isinstance(data.get(key), list):
                data[key] = data[key][:limit]
    return got


def tool_prompts() -> dict[str, typing.Any]:
    return _call("GET", "/api/prompts")


def tool_launch(args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    probe = _call("GET", "/api/status", timeout=5)
    if probe.get("ok"):
        return {"ok": True, "data": {"already_running": True, "port": _port}}
    port = int(args.get("port") or _port)
    python = str(args.get("python") or sys.executable)
    entry = ROOT / "run_tela.py"
    if not entry.is_file():
        return {"ok": False, "error": f"找不到 {entry}"}
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    try:
        subprocess.Popen([python, str(entry), "--port", str(port)], cwd=str(ROOT),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    except Exception as err:
        return {"ok": False, "error": f"起不来：{type(err).__name__}: {err}"}
    deadline = time.time() + 90
    while time.time() < deadline:
        if _call("GET", "/api/status", timeout=5).get("ok"):
            return {"ok": True, "data": {"started": True, "port": port}}
        time.sleep(2)
    return {"ok": False, "error": "进程起了但 90 秒内没响应，去看 app.log"}


TOOLS: list[dict[str, typing.Any]] = [
    {"name": "tela_status", "fn": tool_status,
     "description": "本机 PigHoush Tela 的整体状态：版本、引擎、模型、显存与检查项。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_env", "fn": tool_env,
     "description": "环境体检：引擎、cuBLAS、ffmpeg、驱动、显存、磁盘、模型目录。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_settings_get", "fn": tool_settings_get,
     "description": "读取当前设置（模型目录、路径、预算、界面偏好等）。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_settings_set", "fn": tool_settings_set,
     "description": "改设置：patch 里只放要改的键，返回改完后的公开设置。",
     "schema": {"type": "object", "properties": {"patch": {"type": "object"}}, "required": ["patch"]}},
    {"name": "tela_presets", "fn": tool_presets,
     "description": "列出现有参数档与内置配方（名称 + 参数快照）。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_plan_windows", "fn": tool_plan,
     "description": "算分窗：给总时长，返回窗数、单窗帧数、重叠与尾部裁切。",
     "schema": {"type": "object", "properties": {"seconds": {"type": "number"}, "fps": {"type": "number"},
                                                  "window_mode": {"type": "string"}, "window_frames": {"type": "number"},
                                                  "window_overlap": {"type": "number"}}}},
    {"name": "tela_preview_command", "fn": tool_preview,
     "description": "只拼命令行、不提交：验证参数组合与冲突诊断，返回命令与提示。",
     "schema": {"type": "object", "properties": {"mode": {"enum": ["video", "image", "swap"]}, "params": {"type": "object"}},
                "required": ["params"]}},
    {"name": "tela_submit_video", "fn": lambda a: tool_submit("video", a),
     "description": "提交生视频到队列（不动正在跑的那条）。params 用界面同名字段：prompt/seconds/aspect/mp/steps/cfg/sampler/seed/lora/ref_images/last_frame 等。",
     "schema": {"type": "object", "properties": {"params": {"type": "object"}}, "required": ["params"]}},
    {"name": "tela_submit_image", "fn": lambda a: tool_submit("image", a),
     "description": "提交生图到队列。",
     "schema": {"type": "object", "properties": {"params": {"type": "object"}}, "required": ["params"]}},
    {"name": "tela_submit_swap", "fn": lambda a: tool_submit("swap", a),
     "description": "提交角色替换到队列。",
     "schema": {"type": "object", "properties": {"params": {"type": "object"}}, "required": ["params"]}},
    {"name": "tela_queue", "fn": tool_queue,
     "description": "看队列：跑着的与排队的任务。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_queue_pause", "fn": tool_queue_pause,
     "description": "暂停/继续队列。",
     "schema": {"type": "object", "properties": {"paused": {"type": "boolean"}}}},
    {"name": "tela_queue_remove", "fn": tool_queue_remove,
     "description": "从队列里撤掉指定任务（按 item_id）。",
     "schema": {"type": "object", "properties": {"item_id": {"type": "string"}}, "required": ["item_id"]}},
    {"name": "tela_queue_clear", "fn": tool_queue_clear,
     "description": "清空排队中的任务（不动正在跑的）。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_cancel", "fn": tool_cancel,
     "description": "停掉正在跑的那条。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_wait", "fn": tool_wait,
     "description": "等到队列与当前任务都空下来，返回最后一次任务快照。timeout_sec 上限 7200。",
     "schema": {"type": "object", "properties": {"timeout_sec": {"type": "number"}, "poll_sec": {"type": "number"}}}},
    {"name": "tela_history", "fn": tool_history,
     "description": "生成历史（最新的在前），可按 kind 过滤。",
     "schema": {"type": "object", "properties": {"kind": {"type": "string"}, "limit": {"type": "number"}}}},
    {"name": "tela_gallery", "fn": tool_gallery,
     "description": "产物画廊：成片与图片的清单。",
     "schema": {"type": "object", "properties": {"limit": {"type": "number"}}}},
    {"name": "tela_prompts", "fn": tool_prompts,
     "description": "提示词库（临时 + 收藏）。",
     "schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "tela_launch", "fn": tool_launch,
     "description": "服务没开时拉起本机工作台（起完等它就绪）。",
     "schema": {"type": "object", "properties": {"port": {"type": "number"}, "python": {"type": "string"}}}},
]

BY_NAME = {t["name"]: t for t in TOOLS}


def _tool_result(name: str, args: dict[str, typing.Any]) -> dict[str, typing.Any]:
    spec = BY_NAME.get(name)
    if not spec:
        return {"isError": True, "content": [{"type": "text", "text": f"没有这个工具：{name}"}]}
    try:
        fn = spec["fn"]
        try:
            takes_args = len(inspect.signature(fn).parameters) >= 1
        except (TypeError, ValueError):
            takes_args = True
        got = fn(args or {}) if takes_args else fn()
    except Exception as err:
        got = {"ok": False, "error": f"{type(err).__name__}: {err}"}
    text = json.dumps(got, ensure_ascii=False, default=str)
    if len(text) > MAX_TEXT:
        text = json.dumps({"ok": bool(got.get("ok")), "truncated": True,
                           "hint": "结果过大：换用带 limit / kind 的工具，或先看 tela_queue",
                           "preview": text[:MAX_TEXT - 400]}, ensure_ascii=False)
    return {"isError": not bool(got.get("ok")), "content": [{"type": "text", "text": text}]}


def _respond(msg_id: typing.Any, result: typing.Any) -> dict[str, typing.Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id: typing.Any, code: int, message: str) -> dict[str, typing.Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def handle(msg: dict[str, typing.Any]) -> dict[str, typing.Any] | None:
    method = str(msg.get("method") or "")
    msg_id = msg.get("id")
    if method == "initialize":
        params = msg.get("params") or {}
        return _respond(msg_id, {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "pighoush-tela", "version": "1.0"},
            "instructions": "控制本机 PigHoush Tela：读状态、改参数、拼命令、提交队列、等出片、查历史与产物。提交前建议先 tela_preview_command 看一眼命令行。",
        })
    if method in ("notifications/initialized", "initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return _respond(msg_id, {})
    if method == "tools/list":
        return _respond(msg_id, {"tools": [
            {"name": t["name"], "description": t["description"], "inputSchema": t["schema"]} for t in TOOLS
        ]})
    if method == "tools/call":
        params = msg.get("params") or {}
        return _respond(msg_id, _tool_result(str(params.get("name") or ""), params.get("arguments") or {}))
    if method in ("resources/list", "prompts/list"):
        return _respond(msg_id, {method.split("/")[0]: []})
    if msg_id is None:
        return None
    return _error(msg_id, -32601, f"不支持的方法：{method}")


def _print_config() -> int:
    port = _port
    cfg = {"mcpServers": {"pighoush-tela": {
        "command": sys.executable,
        "args": [str(pathlib.Path(__file__).resolve())],
        "env": {"TELA_PORT": str(port)},
    }}}
    print(json.dumps(cfg, ensure_ascii=False, indent=2))
    return 0


def serve() -> int:
    _log(f"stdio 就绪，目标 {BASE}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as err:
            print(json.dumps(_error(None, -32700, f"JSON 解析失败：{err}"), ensure_ascii=False), flush=True)
            continue
        try:
            out = handle(msg if isinstance(msg, dict) else {})
        except Exception as err:
            out = _error(msg.get("id") if isinstance(msg, dict) else None, -32603, f"{type(err).__name__}: {err}")
        if out is not None:
            print(json.dumps(out, ensure_ascii=False, default=str), flush=True)
    return 0


_port = 17861

if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="pighoush-tela-mcp", description="PigHoush Tela 的 MCP 桥（stdio）")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--print-config", action="store_true", help="打印客户端配置片段后退出")
    opts = ap.parse_args()
    _port = int(opts.port or os.environ.get("TELA_PORT") or 17861)
    BASE = f"http://127.0.0.1:{_port}"
    raise SystemExit(_print_config() if opts.print_config else serve())
