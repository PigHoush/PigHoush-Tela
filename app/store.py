"""提示词库与 6 格参数档：一处落盘小存储，读-改-写带锁。"""

import json, pathlib, time, uuid
import typing

import functools, threading

# 读-改-写要串行：两个请求同时进来，后写的会把先写的改动盖掉
_LOCK = threading.RLock()


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with _LOCK:
            return fn(*args, **kwargs)
    return wrapper

from .atomicio import write_json
from .paths import GROUPS_FILE, INPUT, MODELPARAMS_FILE, OUTPUTS, PROMPTS_FILE, ensure_dirs
from .paths import from_portable, to_portable


def _load(path, fallback):
    ensure_dirs()
    if path.exists() is False:
        return fallback
    try:
        raw = path.read_text(encoding="utf-8")
        return json.loads(raw)
    except Exception as _fault:
        return fallback


def _save(path, data) -> None:
    ensure_dirs()
    write_json(path, data)


# ---------------- 提示词 ----------------
def prompts_list(kind: str = "") -> dict[str, typing.Any]:
    raw = _load(PROMPTS_FILE, {"temp": [], "saved": []})
    if kind == "temp" or kind == "saved":
        return dict(kind=kind, items=raw.get(kind, []))
    return {"temp": raw.get("temp", []), "saved": raw.get("saved", [])}


@_locked
def prompt_add(bucket: str, body: str, title: str = "", tag: str = "") -> dict[str, typing.Any]:
    raw = _load(PROMPTS_FILE, {"temp": [], "saved": []})
    bucket = "saved" if bucket == "saved" else "temp"
    item = {
        "id": uuid.uuid4().hex[:10],
        "title": title or (body[:24] + ("…" if len(body) > 24 else "")),
        "text": body,
        "kind": tag,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    raw.setdefault(bucket, [])
    # 正文一样的旧条目先摘掉再插新的：入队会自动攒临时词，重跑/连跑同一条不该刷出一堆重复。
    key = " ".join(str(body or "").split())
    if key:
        raw[bucket] = [x for x in raw[bucket]
                       if " ".join(str(x.get("text") or "").split()) != key]
    raw[bucket].insert(0, item)
    if bucket == "temp":
        raw["temp"] = raw["temp"][:200]
    _save(PROMPTS_FILE, raw)
    return item


@_locked
def prompt_delete(bucket: str, item_id: str) -> bool:
    raw = _load(PROMPTS_FILE, {"temp": [], "saved": []})
    bucket = "saved" if bucket == "saved" else "temp"
    before = len(raw.get(bucket, []))
    raw[bucket] = [x for x in raw.get(bucket, []) if x.get("id") != item_id]
    _save(PROMPTS_FILE, raw)
    return len(raw[bucket]) != before


@_locked
def prompts_clean(bucket: str, mode: str) -> dict[str, typing.Any]:
    """提示词库打扫：dedupe 去重（同一段正文只留最新那条），clear 整栏清空。

    临时词是自动攒的，攒到上限就看不到有用的了，所以给页面两个动作。
    正文比较前先收一下空白：换行/缩进不同但内容一样，也算同一条。
    """
    raw = _load(PROMPTS_FILE, {"temp": [], "saved": []})
    bucket = "saved" if bucket == "saved" else "temp"
    items = list(raw.get(bucket, []))
    before = len(items)
    if mode == "clear":
        items = []
    elif mode == "dedupe":
        seen: set[str] = set()
        kept: list[dict[str, typing.Any]] = []
        for it in items:
            key = " ".join(str(it.get("text") or "").split())
            if key and key in seen:
                continue
            seen.add(key)
            kept.append(it)
        items = kept
    else:
        raise ValueError("mode 只接受 dedupe 或 clear")
    raw[bucket] = items
    _save(PROMPTS_FILE, raw)
    return {"ok": True, "bucket": bucket, "mode": mode,
            "before": before, "after": len(items), "removed": before - len(items)}


# ---------------- 6 格参数档 ----------------
# 一份 6 格的模型参数档：每格是「名字 + 说明 + 一份 collectVideoParams() 的结果」。
# 存文件而不是浏览器里，换浏览器、清缓存都不丢；旧版留在 localStorage 的那份由前端上来搬一次。
_MP_SLOTS = 6


def _mp_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _mp_slot(raw) -> dict[str, typing.Any]:
    """收拾一格：名字截 20 字、说明截 400 字，params 愿意给对象才收，其余丢弃。"""
    if not isinstance(raw, dict):
        return {}
    slot: dict[str, typing.Any] = {
        "name": str(raw.get("name") or "").strip()[:20] or "参数档",
        "note": str(raw.get("note") or "")[:400],
    }
    params = raw.get("params")
    if isinstance(params, dict) and params:
        slot["params"] = params
    saved = _mp_int(raw.get("saved"))
    if saved > 0:
        slot["saved"] = saved
    return slot


def _mp_pack(raw: dict[str, typing.Any]) -> dict[str, typing.Any]:
    slots = raw.get("slots")
    packed = [_mp_slot(x) for x in (slots if isinstance(slots, list) else [])]
    return {
        "active": max(0, min(_MP_SLOTS - 1, _mp_int(raw.get("active")))),
        "slots": [s for s in packed if s][:_MP_SLOTS],
        "updated": _mp_int(raw.get("updated")),
    }


def modelparams_get() -> dict[str, typing.Any]:
    return _mp_pack(_load(MODELPARAMS_FILE, {"active": 0, "slots": [], "updated": 0}))


@_locked
def modelparams_put(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    raw = _mp_pack(payload if isinstance(payload, dict) else {})
    if raw["updated"] <= 0:
        raw["updated"] = int(time.time() * 1000)
    _save(MODELPARAMS_FILE, raw)
    return raw


# ---------------- 素材组与组模板 ----------------
# 以前躺在浏览器 localStorage 里，换机器、换浏览器、清缓存就空了。
# 现在落 data/groups.json：素材只存「文件名 + 可搬迁路径」，预览地址由后端按位置现算。

_GROUP_MAX = 300
_TPL_MAX = 200


def _url_for(path: str) -> str:
    """素材在本机哪儿 → 页面能直接用的预览地址；工程外的文件没有预览。"""
    if not path:
        return ""
    target = pathlib.Path(path)
    for base, prefix in ((INPUT, "/media/input/"), (OUTPUTS, "/media/")):
        try:
            return prefix + target.resolve().relative_to(base.resolve()).as_posix()
        except Exception:
            continue
    return ""


def _slot_store(raw) -> dict[str, typing.Any] | None:
    if isinstance(raw, str):                       # 老档只记了名字
        raw = {"name": raw} if raw else None
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()
    path = str(raw.get("path") or "").strip()
    if not name and not path:
        return None
    return {"name": name or pathlib.Path(path).name, "path": to_portable(path)}


def _slot_load(raw) -> dict[str, typing.Any] | None:
    if not isinstance(raw, dict) or not raw:
        return None
    name = str(raw.get("name") or "")
    path = from_portable(str(raw.get("path") or ""))
    if not path and name:                          # 只有名字：先到 input 存档里找
        cand = INPUT / name
        path = str(cand) if cand.exists() else ""
    return {"name": name or pathlib.Path(path).name, "path": path, "url": _url_for(path)}


def _slots_store(arr, count: int) -> list:
    got = [_slot_store(x) for x in (arr if isinstance(arr, list) else [])][:count]
    got += [None] * (count - len(got))
    return got


def _slots_load(arr, count: int) -> list:
    got = [_slot_load(x) for x in (arr if isinstance(arr, list) else [])][:count]
    got += [None] * (count - len(got))
    return got


def _group_store(raw) -> dict[str, typing.Any] | None:
    """一组素材：时长/接力/提示词 + 三排素材槽。奇怪的类型一律折成默认值。

    写盘必须先整份保留前端提交的字段，再覆盖已知字段。早前这里是白名单式只挑固定 10 个键，
    前端 docPay() 提交的 exFrames / exSoft / exNoAudio / exAnchor 与 mode=extend 全在写盘时丢掉，
    页面一刷新就回默认值；以后再加字段也会再漏一次，所以改成跟随前端字段。
    """
    if not isinstance(raw, dict):
        return None
    def num(v, default):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default
    try:
        sec = num(raw.get("sec"), 8)
    except Exception:
        sec = 8
    carry = int(num(raw.get("carry", 22), 22))
    out = dict(raw)                       # 跟随前端字段，不用白名单把字段吞掉
    out.update({
        "name": str(raw.get("name") or "")[:80],
        "sec": round(sec, 2),
        "link": raw.get("link") is not False,
        # 衔接方式实际只有两种：extend 整段续接、first 首帧条件（chain.py 只认这两个）。
        # 早年这里写的是 "ref"，引擎侧从无消费方，反而把 extend 误抹成 first。
        "mode": "extend" if str(raw.get("mode") or "").strip().lower() == "extend" else "first",
        "carry": carry,
        "fuse": bool(raw.get("fuse")),
        "prompt": str(raw.get("prompt") or ""),
        "refs": _slots_store(raw.get("refs"), 9),
        "vids": _slots_store(raw.get("vids"), 3),
        "auds": _slots_store(raw.get("auds"), 3),
    })
    return out


def _group_load(raw) -> dict[str, typing.Any] | None:
    if not isinstance(raw, dict):
        return None
    item = dict(raw)
    item["refs"] = _slots_load(raw.get("refs"), 9)
    item["vids"] = _slots_load(raw.get("vids"), 3)
    item["auds"] = _slots_load(raw.get("auds"), 3)
    return item


def _groups_pack(raw) -> dict[str, typing.Any]:
    src = raw if isinstance(raw, dict) else {}
    groups = [_group_store(x) for x in (src.get("groups") or [])]
    tpls = [_group_store(x) for x in (src.get("templates") or [])]
    for one, dst in zip(src.get("templates") or [], tpls):
        if isinstance(dst, dict) and isinstance(one, dict):
            dst["name"] = str(one.get("name") or dst.get("name") or "模板")[:80]
    try:
        steps = int(src.get("steps") or 4)
    except (TypeError, ValueError):
        steps = 4
    # 种子策略由前端提交（fixed / increment / random），早前打包时整份丢掉，重载后必退回 fixed
    seed_mode = str(src.get("seed_mode") or "").strip().lower()
    out = dict(src)                       # 顶层其余字段跟着前端走，别再白名单吞
    out.update({
        "q": str(src.get("q") or ""),
        "steps": steps,
        "seed_mode": seed_mode if seed_mode in ("fixed", "increment", "random") else "",
        "groups": [g for g in groups if g][:_GROUP_MAX],
        "templates": [t for t in tpls if t][:_TPL_MAX],
        "updated": int(time.time() * 1000),
    })
    return out


def groups_get() -> dict[str, typing.Any]:
    raw = _load(GROUPS_FILE, {"groups": [], "templates": [], "updated": 0})
    out = dict(raw)
    out["groups"] = [g for g in (_group_load(x) for x in raw.get("groups", [])) if g]
    out["templates"] = [g for g in (_group_load(x) for x in raw.get("templates", [])) if g]
    return out


@_locked
def groups_put(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    raw = _groups_pack(payload if isinstance(payload, dict) else {})
    _save(GROUPS_FILE, raw)
    out = dict(raw)
    out["groups"] = [g for g in (_group_load(x) for x in raw["groups"]) if g]
    out["templates"] = [g for g in (_group_load(x) for x in raw["templates"]) if g]
    return out


