"""形象档接口：视频 → 静帧序列 + 参考音，登记成 avatar 资产。

POST /api/avatar/train  抽帧 + 抽参考音（同步，几秒级；长视频会慢一点）
POST /api/avatar/pick   换主静帧（只动 avatar.pick）
GET  /api/avatar/list   形象档清单，资产库与选材弹层用它
"""

import typing

from fastapi import APIRouter, Body, HTTPException

from .. import avatar

router = APIRouter()


@router.post("/api/avatar/train")
def api_avatar_train(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return avatar.train(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/avatar/pick")
def api_avatar_pick(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        index = int(payload.get("index") or 0)
    except (TypeError, ValueError):
        index = 0
    try:
        return avatar.pick(str(payload.get("id") or ""), index)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/avatar/list")
def api_avatar_list() -> dict[str, typing.Any]:
    return avatar.listing()
