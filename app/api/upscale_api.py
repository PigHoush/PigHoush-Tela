"""已有产物超分接口。"""

import typing

from fastapi import APIRouter, Body, HTTPException

from .. import upscale
from ..runtime import Busy
from ..state import RUNTIME

router = APIRouter()


@router.get("/api/upscale/status")
def api_upscale_status() -> dict[str, typing.Any]:
    from .. import doctorinfo
    cat = doctorinfo.catalogs()
    ups = cat.get("upscalers") or []
    if not ups:
        return {"available": False, "models": [], "scales": [], "engines": {},
                "reason": "模型根里没有带 upscaler 标记的权重"}
    scales = sorted({int(seg[1]) for u in ups
                     for seg in str(u).lower().replace("-", "_").split("_")
                     if seg.startswith("x") and seg[1:].isdigit()}) or [2]
    return {"available": True, "models": ups, "scales": scales,
            "modes": ["fast", "engine"], "engines": _engines(ups), "reason": ""}


def _engines(ups: list[typing.Any]) -> dict[str, dict[str, typing.Any]]:
    """页面按引擎档位挑：每档报能不能用、用哪几个权重。"""
    def pick(*keys: str) -> list[str]:
        hits = [str(u) for u in ups]
        for k in keys:
            hits = [h for h in hits if k in h.lower().replace("-", "_")]
        return hits
    out = {}
    for name, keys in (("relayvsr", ("relayvsr",)),
                       ("seedvr2", ("seedvr2",)),
                       ("seedvr2-7b", ("seedvr2", "7b"))):
        got = pick(*keys)
        if name == "seedvr2":
            # 3B 档不算 7B 的权重，两档分开报
            got = [g for g in got if "7b" not in g.lower().replace("-", "_")]
        out[name] = {"ok": bool(got), "models": got}
    return out


@router.post("/api/upscale/preview")
def api_upscale_preview(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """只算目标尺寸、命令和耗时预期，不跑。"""
    try:
        p = upscale.plan(payload or {})
    except ValueError as err:
        raise HTTPException(400, str(err))
    return {'ok': True, "mode": p["mode"], "from": p["from"], "to": p["to"],
            "scale": p["scale"], "out": str(p["out"]),
            "cmd_display": " ".join(f'"{a}"' if " " in a else a for a in p.get("argv", [])),
            "frames": p.get("frames"), "conflicts": p.get("conflicts")}


@router.post("/api/upscale")
def api_upscale(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        res = upscale.submit(payload or {}, RUNTIME)
    except Busy:
        snap = RUNTIME.snapshot()
        raise HTTPException(409, f"当前任务：{snap['title']} {snap['progress_text']}，等它跑完或先取消")
    except ValueError as err:
        raise HTTPException(400, str(err))
    # 提交成功的这一拍把任务快照一并带回：前端拿到就能立刻挂上进度轮询与日志流，
    # 否则横幅会停在页面里写死的「任务运行中」上，直到有人手动展开日志（#22 主根因）
    res["task"] = RUNTIME.snapshot()
    return res
