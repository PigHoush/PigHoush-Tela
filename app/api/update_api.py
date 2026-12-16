"""在线更新入口：查远端、起一次更新、查更新进度。

只暴露三个动作，写盘逻辑全在 `app/updater.py`，这里不重复做安全判断。
"""

import typing

from fastapi import APIRouter, HTTPException

from .. import updater

router = APIRouter()


@router.get("/api/update/check")
def api_update_check() -> dict[str, typing.Any]:
    return updater.check()


@router.post("/api/update/apply")
def api_update_apply(force: bool = False) -> dict[str, typing.Any]:
    try:
        return updater.start(force=force)
    except ValueError as err:
        raise HTTPException(409, str(err))


@router.get("/api/update/status")
def api_update_status() -> dict[str, typing.Any]:
    return updater.status()
