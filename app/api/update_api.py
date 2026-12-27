"""更新入口：在线检查/写入，以及从本地包安装。

四个动作：查远端、起一次在线更新、查更新进度、本地包预检与安装。
写盘、校验、回滚全在 `app/updater.py`，这里只管取参、转错误码。
"""

import typing

from fastapi import APIRouter, Body, HTTPException

from .. import engineupdater, updater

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


@router.post("/api/update/pick-local")
def api_update_pick_local() -> dict[str, typing.Any]:
    """在用户桌面上弹一个只认 zip 的选文件框（本地包安装第一步）。"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.wm_attributes("-topmost", True)
        chosen = filedialog.askopenfilename(
            title="选本地更新包（update 或 full 的 zip）",
            filetypes=[("更新包", "*.zip"), ("全部", "*.*")])
        root.destroy()
    except Exception as err:
        raise HTTPException(500, f"弹不出选文件框：{err}")
    if not chosen:
        return {"ok": False, "cancelled": True, "path": ""}
    return {"ok": True, "cancelled": False, "path": chosen.replace("/", "\\")}


@router.post("/api/update/inspect-local")
def api_update_inspect_local(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return {"ok": True, **updater.inspect_local(str(payload.get("path") or ""),
                                                   str(payload.get("sha256") or ""))}
    except ValueError as err:
        raise HTTPException(409, str(err))


@router.post("/api/update/install-local")
def api_update_install_local(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return updater.install_local(str(payload.get("path") or ""),
                                     expected_sha=str(payload.get("sha256") or ""),
                                     force=bool(payload.get("force")))
    except ValueError as err:
        raise HTTPException(409, str(err))


# ---------------- 上游引擎（sfumato-ai/tela） ----------------
# 与上面的「工具自身更新」是两条独立链路：那边只覆盖代码，这边只换 engine\ 里的二进制。

@router.get("/api/update/engine/check")
def api_engine_check() -> dict[str, typing.Any]:
    return engineupdater.check()


@router.post("/api/update/engine/apply")
def api_engine_apply(force: bool = False) -> dict[str, typing.Any]:
    try:
        return engineupdater.start(force=force)
    except ValueError as err:
        raise HTTPException(409, str(err))


@router.get("/api/update/engine/status")
def api_engine_status() -> dict[str, typing.Any]:
    return engineupdater.status()
