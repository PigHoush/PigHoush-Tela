"""素材组与组模板：读写 data/groups.json，跟浏览器解绑，换机器照样在。"""

import os
import typing

from fastapi import APIRouter, Body

from .. import store

router = APIRouter()

_SLOT_KEYS = ("refs", "vids", "auds")


def _slot_alive(slot: typing.Any) -> bool:
    """槽位里那个文件还在不在盘上。"""
    if not isinstance(slot, dict):
        return False
    path = str(slot.get("path") or "")
    if not path:
        return False
    try:
        return os.path.exists(path)
    except OSError:
        return False


def _mark_live(group: typing.Any) -> typing.Any:
    """给每组补一个 live = 还活着的素材槽数。

    素材最早是拖进来的本机文件，路径会随搬家/清理失效；组里 sec 还在、文件却没了，
    合计秒数就成了凭空报账。页面据此只把还有素材的组算进「素材组合计」。
    这里只加读取用的字段，写回时 store 会按固定键重建，不会落到 groups.json 里。
    """
    if not isinstance(group, dict):
        return group
    live = sum(1 for key in _SLOT_KEYS
               for slot in (group.get(key) or [])
               if _slot_alive(slot))
    out = dict(group)
    out["live"] = live
    return out


def _mark_doc(doc: dict[str, typing.Any]) -> dict[str, typing.Any]:
    out = dict(doc)
    out["groups"] = [_mark_live(g) for g in (doc.get("groups") or [])]
    out["templates"] = [_mark_live(g) for g in (doc.get("templates") or [])]
    return out


@router.get("/api/groups")
def api_groups_get() -> dict[str, typing.Any]:
    return _mark_doc(store.groups_get())


@router.put("/api/groups")
def api_groups_put(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return _mark_doc(store.groups_put(payload))