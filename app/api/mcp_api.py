"""MCP 桥的配置出口：给设置页一个「复制配置」按钮用。

这里只拼配置文本，不起进程；真正的 stdio 服务在 `tools/mcp_server.py`。
"""

import json
import pathlib
import sys
import typing

from fastapi import APIRouter

from .. import settings
from ..paths import ROOT

router = APIRouter()


@router.get("/api/mcp/config")
def api_mcp_config() -> dict[str, typing.Any]:
    script = ROOT / "tools" / "mcp_server.py"
    port = int(getattr(settings.load(), "port", 0) or 17861)
    cfg = {"mcpServers": {"pighoush-tela": {
        "command": sys.executable,
        "args": [str(script)],
        "env": {"TELA_PORT": str(port)},
    }}}
    text = json.dumps(cfg, ensure_ascii=False, indent=2)
    return {"ok": True, "exists": script.is_file(), "path": str(script),
            "port": port, "python": sys.executable, "config": cfg, "text": text,
            "claude_code": f'claude mcp add pighoush-tela -- "{sys.executable}" "{script}"'}
