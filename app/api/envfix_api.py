"""环境修复与打包接口。"""

import typing

from fastapi import APIRouter, Body, HTTPException

from .. import bundle, envfix

router = APIRouter()


@router.get("/api/env/models-index")
def api_models_index() -> dict[str, typing.Any]:
    items = envfix.load_index()
    return {'ok': True, "file": str(envfix.INDEX_FILE), "count": len(items), "items": items}


@router.get("/api/env/plan")
def api_env_plan() -> dict[str, typing.Any]:
    """环境体检清单：每项都写清缺什么、怎么补、能不能自动补。界面据此出报告。"""
    return envfix.plan()


@router.post("/api/env/set-ffmpeg")
def api_env_set_ffmpeg(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return envfix.set_ffmpeg(payload or {})
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.post("/api/env/download")
def api_env_download(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    ids = payload.get("ids") if isinstance(payload.get("ids"), list) else []
    try:
        return envfix.start_download([str(x) for x in ids])
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.get("/api/env/task/status")
def api_env_task_status() -> dict[str, typing.Any]:
    return envfix.status()


@router.post("/api/env/task/cancel")
def api_env_task_cancel() -> dict[str, typing.Any]:
    return envfix.cancel()


@router.post("/api/quantize")
def api_quantize(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return envfix.start_quantize(payload or {})
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.post("/api/bundle")
def api_bundle(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return bundle.build(str(payload.get("name", "") or ""))
