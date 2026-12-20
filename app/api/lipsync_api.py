"""口型合成接口：形象档 + 一条外部音频 → 会说话的视频。

POST /api/dh/lip/check  只算不跑：回帧数/尺寸/冲突，页面先看数再决定
POST /api/dh/lip        提交（占用单任务槽，和普通生成同一套运行态）
GET  /api/dh/lip/audio  能当音源的清单：音频资产 + 形象档自带参考音
"""

import typing

from fastapi import APIRouter, Body, HTTPException

from .. import assets, lipsync, runner
from ..paths import media_url
from ..runtime import Busy
from ..state import RUNTIME

router = APIRouter()


@router.post("/api/dh/lip/check")
def api_lip_check(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        plan = lipsync.build(payload)
    except ValueError as err:
        raise HTTPException(400, str(err))
    out: dict[str, typing.Any] = {
        "ok": True, "frames": plan["frames"], "aspect": plan["aspect"],
        "size": plan.get("size") or "",
        "avatar": plan["avatar"], "audio": plan["audio"], "warns": plan["warns"],
        "effective": {}, "conflicts": [],
    }
    # 归一化再报一遍：宽度、帧数这些只有过一遍 plan 才定得下来（模型目录没配就直接说）
    try:
        norm = runner.prepare(plan["request"])
    except ValueError as err:
        out["conflicts"] = [{"level": "error", "code": "E_PREPARE", "message": str(err)}]
        return out
    eff = norm["effective"]
    out["effective"] = {k: eff.get(k) for k in ("frames", "seconds", "width", "height",
                                                "audio_mode", "audio_file", "checkpoint")}
    out["conflicts"] = norm.get("conflicts") or []
    return out


@router.post("/api/dh/lip")
def api_lip_submit(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        plan = lipsync.build(payload)
    except ValueError as err:
        raise HTTPException(400, str(err))
    try:
        res = runner.submit_video(plan["request"], RUNTIME)
    except Busy:
        snap = RUNTIME.snapshot()
        raise HTTPException(409, f"当前任务：{snap['title']} {snap['progress_text']}，等它跑完或先取消")
    except ValueError as err:
        raise HTTPException(400, str(err))
    return {"ok": True, "frames": plan["frames"], "audio": plan["audio"],
            "avatar": plan["avatar"], "warns": plan["warns"],
            "out_name": res.get("out_name"), "title": res.get("title"),
            "conflicts": res.get("conflicts") or []}


@router.get("/api/dh/lip/audio")
def api_lip_audio() -> dict[str, typing.Any]:
    """能当口型音源的清单：单独登记的音频资产 + 形象档自带的参考音。"""
    doc = assets.assets_get()
    rows = []
    for one in doc.get("items", []):
        clip = one.get("audio") or {}
        path = str(clip.get("path") or "")
        if not path:
            continue
        is_avatar = one.get("kind") == "avatar"
        rows.append({
            "id": one.get("id") or "",
            "name": (one.get("name") or "") + (" / 参考音" if is_avatar else ""),
            "path": path,
            "url": clip.get("url") or media_url(path),
            "kind": one.get("kind") or "",
            "label": "形象档参考音" if is_avatar else "音频资产",
        })
    return {"ok": True, "items": rows}
