"""资产库接口：/api/assets 读写，/api/assets/resolve 把引用展开成路径。

槽位里存的是 {"ref": "char:dama"}，路径由这里在提交前算出来；
这样移动/重命名素材不影响已经排好的镜头，也方便同一角色换图不换引用。
"""

import typing

from fastapi import APIRouter, Body, HTTPException

from .. import assets

router = APIRouter()


@router.get("/api/assets")
def api_assets_get() -> dict[str, typing.Any]:
    return assets.assets_get()


@router.put("/api/assets")
def api_assets_put(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return assets.assets_put(payload)


@router.post("/api/assets/item")
def api_asset_upsert(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return assets.asset_upsert(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/assets/item/delete")
def api_asset_delete(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return assets.asset_delete(str(payload.get("id") or ""))


@router.post("/api/assets/resolve")
def api_assets_resolve(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """给槽位清单，回展开结果。媒体类型目前只有 image / audio。"""
    media = str(payload.get("media") or "image").strip().lower()
    rows = assets.expand_slots(payload.get("slots") or [], media)
    return {"ok": True, "media": media, "slots": rows,
            "paths": [r["path"] if r else "" for r in rows]}


@router.get("/api/assets/files")
def api_assets_files() -> dict[str, typing.Any]:
    """input/ 里现有素材，新建资产时挑图用。"""
    return {"ok": True, "files": assets.input_files()}
