"""资产库：把「谁」登记一条档案，生成时按引用取图。

和素材组不是一回事：
- 素材组记的是「这一次请求要用的 9+3+3 个文件」（拷贝语义，请求结束就散）；
- 资产库记的是实体身份 —— 一个角色几张图（每张自带视图标签）、一个音色、
  一段固定提示词片段。槽位里只存 {"ref": "char:dama"}，提交前用它展开成路径。

工具不碰图：一张图就是一个槽，不裁不拆。双视 / 三视 / 多视由使用者出图时自己排好，
这里只记 views 标签，交给 --views。同一角色既有单视图写真又有三视图 sheet，
两条各自带标签，互不干扰。
"""

import functools
import json
import pathlib
import threading
import time
import typing

from .atomicio import write_json
from .paths import (ASSETS_FILE, INPUT, ensure_dirs, from_portable, media_url,
                    to_portable)

_LOCK = threading.RLock()


def _locked(fn):
    """写操作串行化：页面连点两次保存不至于互相覆盖。"""
    @functools.wraps(fn)
    def _wrap(*args, **kwargs):
        with _LOCK:
            return fn(*args, **kwargs)
    return _wrap

KINDS = ("char", "voice", "avatar")
VIEWS = ("single", "dual", "triple", "multi")
_ITEM_MAX = 400
_SNIPPET_MAX = 600


def _load() -> dict[str, typing.Any]:
    ensure_dirs()
    try:
        raw = json.loads(ASSETS_FILE.read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    return raw if isinstance(raw, dict) else {}


def _save(doc: dict[str, typing.Any]) -> dict[str, typing.Any]:
    ensure_dirs()
    doc["updated"] = int(time.time() * 1000)
    write_json(ASSETS_FILE, doc)
    return doc


def _text(value, limit: int = 0) -> str:
    out = str(value or "").strip()
    return out[:limit] if limit and len(out) > limit else out


def _views(value) -> str:
    got = _text(value)
    return got if got in VIEWS else ""


def _image(raw) -> dict[str, typing.Any] | None:
    """一张参考图：一张图一个槽，自带视图标签。"""
    if isinstance(raw, str):
        raw = {"path": raw}
    if not isinstance(raw, dict):
        return None
    path = _text(raw.get("path"))
    if not path:
        return None
    return {
        "path": to_portable(path),
        "views": _views(raw.get("views")),
        "note": _text(raw.get("note"), 40),
    }


def _audio(raw) -> dict[str, typing.Any] | None:
    if isinstance(raw, str):
        raw = {"path": raw}
    if not isinstance(raw, dict):
        return None
    path = _text(raw.get("path"))
    if not path:
        return None
    return {"path": to_portable(path), "name": _text(raw.get("name")) or pathlib.Path(path).name}


def _avatar(raw) -> dict[str, typing.Any] | None:
    """形象档的原料：原视频 + 落盘目录 + 主静帧指针 + 抽帧参数。

    帧序列本身走 images（一张图一个槽，跟角色图同一套），这里只记「从哪来、选了哪张」。
    """
    if not isinstance(raw, dict):
        return None
    video = raw.get("video") if isinstance(raw.get("video"), dict) else {}
    params = raw.get("params") if isinstance(raw.get("params"), dict) else {}
    try:
        pick = int(raw.get("pick") or 0)
    except (TypeError, ValueError):
        pick = 0
    out: dict[str, typing.Any] = {
        "video": {"path": to_portable(_text(video.get("path"))),
                  "name": _text(video.get("name"), 120),
                  "duration": round(float(video.get("duration") or 0), 2),
                  "width": int(video.get("width") or 0),
                  "height": int(video.get("height") or 0),
                  "has_audio": bool(video.get("has_audio"))},
        "dir": to_portable(_text(raw.get("dir"))),
        "pick": max(0, pick),
        "params": {k: params.get(k) for k in
                   ("start", "end", "interval", "size", "fit", "audio", "frame_max")
                   if k in params},
    }
    return out


def _item_id(raw: dict[str, typing.Any], kind: str) -> str:
    got = _text(raw.get("id"), 80)
    if got:
        return got
    slug = _text(raw.get("name"), 40) or "未命名"
    return f"{kind}:{slug.replace(':', '_').replace(' ', '_')}"


def _norm_item(raw) -> dict[str, typing.Any] | None:
    if not isinstance(raw, dict):
        return None
    kind = _text(raw.get("kind"))
    if kind not in KINDS:
        return None
    if not _text(raw.get("name")):
        return None
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    item: dict[str, typing.Any] = {
        "id": _item_id(raw, kind),
        "kind": kind,
        "name": _text(raw.get("name"), 60) or "未命名",
        "snippet": _text(raw.get("snippet"), _SNIPPET_MAX),
        "tags": [_text(t, 20) for t in (raw.get("tags") or []) if _text(t, 20)][:12],
        "created_at": _text(raw.get("created_at")) or now,
        "updated_at": now,
    }
    images = [_image(x) for x in (raw.get("images") or [])]
    # 形象档的帧序列是同一个人物的一串静帧，比角色图多，放宽到 240
    item["images"] = [x for x in images if x][:240 if kind == "avatar" else 24]
    if kind == "char":
        item["default_views"] = _views(raw.get("default_views"))
        item["voice"] = _text(raw.get("voice"), 80)
        if not item["default_views"] and item["images"]:
            item["default_views"] = item["images"][0].get("views") or ""
    else:
        item["audio"] = _audio(raw.get("audio"))
        item["note"] = _text(raw.get("note"), 200)
        if kind == "avatar":
            item["avatar"] = _avatar(raw.get("avatar"))
            if not item["avatar"]:
                return None
    return item


def _public(item: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """出门前把 token 路径换回本机绝对路径，并补预览地址。"""
    out = dict(item)
    if isinstance(out.get("images"), list):
        imgs = []
        for raw in out["images"]:
            one = dict(raw)
            one["path"] = from_portable(str(raw.get("path") or ""))
            one["url"] = media_url(one["path"])
            imgs.append(one)
        out["images"] = imgs
    if isinstance(out.get("audio"), dict):
        one = dict(out["audio"])
        one["path"] = from_portable(str(one.get("path") or ""))
        one["url"] = media_url(one["path"])
        out["audio"] = one
    if isinstance(out.get("avatar"), dict):
        av = dict(out["avatar"])
        video = dict(av.get("video") or {})
        video["path"] = from_portable(str(video.get("path") or ""))
        video["url"] = media_url(video["path"])
        av["video"] = video
        out["avatar"] = av
    return out


def assets_get() -> dict[str, typing.Any]:
    doc = _load()
    items = [x for x in (_norm_item(r) for r in (doc.get("items") or [])) if x]
    return {"ok": True, "items": [_public(x) for x in items], "updated": int(doc.get("updated") or 0)}


@_locked
def assets_put(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """整份覆盖：页面「保存」走这条，跟素材组同一套口径。"""
    raw = payload if isinstance(payload, dict) else {}
    items = [x for x in (_norm_item(r) for r in (raw.get("items") or [])) if x]
    # 同 id 只留最后一条：前端偶尔会把新增回填两次
    seen: dict[str, dict[str, typing.Any]] = {}
    for one in items:
        seen[one["id"]] = one
    doc = _save({"items": list(seen.values())[:_ITEM_MAX]})
    return assets_get()


@_locked
def asset_upsert(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """新增或按 id 覆盖一条。"""
    one = _norm_item(payload if isinstance(payload, dict) else {})
    if not one:
        raise ValueError("资产至少要 kind（char / voice）和一个名字")
    doc = _load()
    items = [x for x in (_norm_item(r) for r in (doc.get("items") or [])) if x]
    hit = False
    for i, old in enumerate(items):
        if old["id"] == one["id"]:
            one["created_at"] = old.get("created_at") or one["created_at"]
            items[i] = one
            hit = True
            break
    if not hit:
        if len(items) >= _ITEM_MAX:
            raise ValueError(f"资产条数到上限（{_ITEM_MAX}）")
        items.append(one)
    _save({"items": items})
    return {"ok": True, "item": _public(one), "created": not hit}


@_locked
def asset_delete(asset_id: str) -> dict[str, typing.Any]:
    """删一条。被别的资产当成默认音色的引用不清空，交给页面显示「音色缺失」。"""
    key = _text(asset_id, 80)
    doc = _load()
    items = [x for x in (_norm_item(r) for r in (doc.get("items") or [])) if x]
    kept = [x for x in items if x["id"] != key]
    if len(kept) == len(items):
        return {"ok": False, "removed": False, "reason": "没有这条资产"}
    _save({"items": kept})
    return {"ok": True, "removed": True, "id": key}


def asset_find(asset_id: str) -> dict[str, typing.Any] | None:
    key = _text(asset_id, 80)
    if not key:
        return None
    for raw in (_load().get("items") or []):
        one = _norm_item(raw)
        if one and one["id"] == key:
            return one
    return None


def _pick(ref: str, media: str, index: int = 0) -> dict[str, typing.Any] | None:
    """一个引用 → 一个文件。找不到就返回 None，由调用方决定报错还是留空。"""
    item = asset_find(ref)
    if not item:
        return None
    if media == "audio":
        if item["kind"] in ("voice", "avatar"):
            # 形象档自带的参考音也是音源：第 3 步口型直接把档里的 ref.wav 喂进去
            audio = item.get("audio") or {}
            if not audio.get("path"):
                return None
            path = from_portable(audio["path"])
            return {"ref": item["id"], "path": path, "url": media_url(path),
                    "name": audio.get("name") or pathlib.Path(path).name, "views": "",
                    "missing": not pathlib.Path(path).exists()}
        linked = _text(item.get("voice"))
        return _pick(linked, "audio") if linked else None
    images = item.get("images") or []
    if not images:
        return None
    pos = index if 0 <= index < len(images) else 0
    one = images[pos]
    path = from_portable(str(one.get("path") or ""))
    return {"ref": item["id"], "index": pos, "path": path, "url": media_url(path),
            "name": pathlib.Path(path).name,
            "views": one.get("views") or item.get("default_views") or "",
            "missing": not pathlib.Path(path).exists()}


def expand_slots(slots, media: str = "image") -> list[dict[str, typing.Any] | None]:
    """槽位清单 → 可直接提交的文件清单。

    元素三种形态，永远不混写：
      "D:\\...\\a.png"                 本地文件（老写法，原样透传）
      {"ref": "char:dama", "index": 0} 资产引用，index 选第几张图
      null / ""                        空槽
    返回同长度列表，每项是 {ref, path, url, name, views} 或 None。
    """
    out: list[dict[str, typing.Any] | None] = []
    for raw in (slots or []):
        if not raw:
            out.append(None)
            continue
        if isinstance(raw, str):
            path = from_portable(raw)
            out.append({"ref": "", "path": path, "url": media_url(path),
                        "name": pathlib.Path(path).name, "views": "",
                        "missing": not pathlib.Path(path).exists()})
            continue
        if not isinstance(raw, dict):
            out.append(None)
            continue
        ref = _text(raw.get("ref"), 80)
        if not ref:
            path = from_portable(_text(raw.get("path")))
            out.append({"ref": "", "path": path, "url": media_url(path),
                        "name": pathlib.Path(path).name, "views": _views(raw.get("views")),
                        "missing": not pathlib.Path(path).exists()} if path else None)
            continue
        try:
            index = int(raw.get("index") or 0)
        except (TypeError, ValueError):
            index = 0
        out.append(_pick(ref, "audio" if media == "audio" else "image", index))
    return out


def ref_file(ref: str, index: int = 0) -> dict[str, typing.Any] | None:
    """引用 → 一个文件。类型由资产自己决定：人物给图，音色给音频。

    槽位里存 {"ref": "char:dama", "index": 1}，提交前用这个换成真路径；
    资产换了图，已经排好的镜头下次跑片会自动跟上，不用重挑。
    """
    item = asset_find(ref)
    if not item:
        return None
    return _pick(item["id"], "audio" if item["kind"] == "voice" else "image", index)


def input_files() -> list[dict[str, typing.Any]]:
    """input/ 里现有素材，给「新建资产」挑图用。"""
    ensure_dirs()
    items: list[dict[str, typing.Any]] = []
    for p in sorted(INPUT.glob("*")):
        if not p.is_file():
            continue
        items.append({"name": p.name, "path": str(p), "url": media_url(str(p))})
    return items
