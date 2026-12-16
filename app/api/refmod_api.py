"""RefMod 概念包接口。"""

import typing

from fastapi import APIRouter, Body, HTTPException

from .. import refmod, settings

router = APIRouter()


def _models_dir() -> str:
    return str(settings.load().models_dir or "")


@router.get("/api/refmods")
def api_refmods() -> dict[str, typing.Any]:
    md = _models_dir()
    items = refmod.describe(md)
    return {'ok': True, "count": len(items), "items": items,
            "names": [str(it.get("filename")) for it in items],
            "root": str(refmod.refmod_root(md)), "task": refmod.status()}


@router.post("/api/refmod")
def api_refmod_compile(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return refmod.compile_refmod(payload or {})
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.get("/api/refmod/status")
def api_refmod_status() -> dict[str, typing.Any]:
    return refmod.status()


@router.delete("/api/refmods/{name}")
def api_refmod_delete(name: str) -> dict[str, typing.Any]:
    try:
        return refmod.delete_refmod(_models_dir(), name)
    except FileNotFoundError as err:
        raise HTTPException(404, str(err))
    except ValueError as err:
        raise HTTPException(400, str(err))
