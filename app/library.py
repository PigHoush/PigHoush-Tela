"""历史与产物索引：JSON 落盘，只做索引，不搬文件。"""

import json, time, uuid
import pathlib, typing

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
from .paths import GALLERY_HIDDEN_FILE, HISTORY_FILE, IMAGES, OUTPUTS, VIDEOS, ensure_dirs
from .paths import from_portable, map_paths, to_portable


def _read() -> list[dict[str, typing.Any]]:
    ensure_dirs()
    if not HISTORY_FILE.exists():
        return list()
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else []
    except Exception as _fault:
        return list()
    # 落盘是 token 写法（<ROOT>/…、<OUT>/…），读出来换成本机绝对路径，上层不用知道
    return [map_paths(x, from_portable) for x in items]


def _write(items: list[dict[str, typing.Any]]) -> None:
    ensure_dirs()
    write_json(HISTORY_FILE, [map_paths(x, to_portable) for x in items])


@_locked
def add(kind: str, title: str, params: dict[str, typing.Any], out_path: str, out_name: str,
        elapsed: float = 0.0, error: str = "", ui: dict[str, typing.Any] | None = None,
        orig: str = "", actual: dict[str, typing.Any] | None = None) -> dict[str, typing.Any]:
    """params 存归一化后的真实参数（复现用），ui 存页面原始那一份（套回面板用）。

    两套字段名不一样：params 是引擎口径（quant_dit / ref_images / repeat），
    ui 是页面口径（dit_quant / ref_items / batch_count）。只存一套就会出现
    「详情面板一堆默认值、套用不回去」。
    """
    items = _read()
    card = {
        "id": uuid.uuid4().hex[:12],
        "kind": str(kind),
        "title": str(title),
        "out_name": out_name,
        "output_name": out_name,
        "out_path": out_path,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "elapsed_text": f"{elapsed:.1f}s" if elapsed else "",
        "elapsed_sec": elapsed,
        "batch_group": params.get("batch_group", ""),
        "batch_index": params.get("batch_index", 0),
        "batch_total": params.get("batch_total", 0),
        "params": params,
        "ui_params": dict(ui or {}),
        "orig_path": str(orig or ""),
        # 引擎自己决定成片长度，跟请求值可能不一样：这里存的是从产物回读的真实值
        "actual": dict(actual or {}),
        "error": error,
        "seed": params.get("seed", -1),
    }
    items.insert(0, card)
    _write(items)
    return card


def _media_url(path: str) -> str:
    """产物目录就是 /media 的根：页面拿到就能直接播，不用自己拼路径。"""
    raw = str(path or "").strip()
    if raw == "":
        return ""
    try:
        rel = pathlib.Path(raw).resolve().relative_to(OUTPUTS.resolve()).as_posix()
    except Exception:
        return ""
    return f"/media/{rel}"


def _decorate(rec: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """历史条目补齐页面用得上的键：产物地址与状态（老记录没写 status 也不该显示成「完成」）。"""
    out = dict(rec)
    out["output_url"] = _media_url(str(out.get("out_path") or ""))
    out.setdefault("output_name", str(out.get("out_name") or ""))
    if not out.get("status"):
        out["status"] = "failed" if out.get("error") else "done"
    return out


def listing(query: str = "", limit: int = 200, kind: str = "") -> dict[str, typing.Any]:
    items = [_decorate(x) for x in _read()]
    if kind:
        items = [x for x in items if x.get("kind") == kind]
    if query:
        q = query.lower()
        items = [x for x in items
                 if q in str(x.get("title", "")).lower()
                 or q in str(x.get("out_name", "")).lower()
                 or q in str((x.get("params") or {}).get("prompt", "")).lower()]
    return {"items": items[:max(1, limit)], "total": len(items)}


def get(item_id: str) -> dict[str, typing.Any] | None:
    for item in _read():
        if item.get("id") == item_id:
            return _decorate(item)
    return None


@_locked
def delete_many(ids: list[str]) -> int:
    items = _read()
    keep = [x for x in items if x.get("id") not in set(ids)]
    _write(keep)
    return len(items) - len(keep)


@_locked
def clear() -> int:
    items = _read()
    _write([])
    return len(items)


def _scan(dir_path: pathlib.Path, kind_tag: str) -> list[dict[str, typing.Any]]:
    if not dir_path.exists():
        return list()
    acc: list[dict[str, typing.Any]] = []
    for path in sorted(dir_path.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True):
        if path.is_file() and path.suffix.lower() not in (".txt", ".json"):
            st = path.stat()
            acc.append({
                "name": path.name,
                "path": str(path),
                "kind": kind_tag,
                "size": st.st_size,
                "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime)),
            })
    return acc


def _by_out_name() -> dict[str, dict[str, typing.Any]]:
    """产物文件名 → 历史记录，用来给画廊补参数与标题（同一文件只取最新一条）。"""
    idx: dict[str, dict[str, typing.Any]] = {}
    for rec in _read():
        for key in ("out_name", "output_name"):
            name = str(rec.get(key) or "")
            if name and name not in idx:
                idx[name] = rec
    return idx


def _seconds_of(params: dict[str, typing.Any]) -> float:
    try:
        sec = float(params.get("seconds") or 0)
    except (TypeError, ValueError):
        sec = 0.0
    if sec <= 0:
        try:
            frames = float(params.get("frames") or 0)
        except (TypeError, ValueError):
            frames = 0.0
        if frames > 0:
            sec = round(frames / 24, 2)
    return round(sec, 2)


def _rich(row: dict[str, typing.Any], sub: str, idx: dict[str, dict[str, typing.Any]]
          ) -> dict[str, typing.Any]:
    """给画廊条目补齐页面要用的 url / 体积 / 时长 / 参数，页面直接能播、能复用、能打包。"""
    rec = idx.get(str(row.get("name") or "")) or {}
    params = dict(rec.get("params") or {})
    size_mb = round(int(row.get("size") or 0) / 1048576, 3)
    row["url"] = f"/media/{sub}/{pathlib.Path(str(row['name'])).name}"
    row["size_mb"] = size_mb
    row["time_str"] = str(rec.get("created_at") or "").replace("T", " ") or str(row.get("mtime") or "").replace("T", " ")
    row["title"] = str(rec.get("title") or "")
    row["meta"] = {"size": f"{size_mb:.2f} MB", "seconds": _seconds_of(params),
                   "params": params or None, "title": row["title"]}
    row["params"] = params or None
    # 角色替换成片要能和原动作视频对着看：原片地址单独给一份，老记录没有就当空
    row["orig_url"] = _media_url(str(rec.get("orig_path") or ""))
    return row


def _row_key(row: dict[str, typing.Any]) -> str:
    """生成历史卡片的身份：文件名 + mtime。同名文件被重新生成时 mtime 会变，不会被旧名单连坐。"""
    return f'{row.get("name") or ""}|{row.get("mtime") or ""}'


def _hidden_read() -> set[str]:
    """被从生成历史里摘掉的卡片。文件仍在 outputs 里，只是不再列出来。"""
    try:
        data = json.loads(GALLERY_HIDDEN_FILE.read_text(encoding="utf-8"))
        return {str(x) for x in data} if isinstance(data, list) else set()
    except Exception:
        return set()


@_locked
def _hidden_write(keys: set[str]) -> None:
    ensure_dirs()
    write_json(GALLERY_HIDDEN_FILE, sorted(keys))


def _drop_hidden(videos: list[dict[str, typing.Any]], images: list[dict[str, typing.Any]]
                 ) -> tuple[list[dict[str, typing.Any]], list[dict[str, typing.Any]]]:
    """按隐藏名单滤掉卡片；名单里对应的文件已经不在就顺手清掉那一项，别让名单越攒越长。"""
    hidden = _hidden_read()
    if not hidden:
        return videos, images
    alive = {_row_key(r) for r in videos + images}
    stale = hidden - alive
    if stale:
        _hidden_write(hidden & alive)
    return ([r for r in videos if _row_key(r) not in hidden],
            [r for r in images if _row_key(r) not in hidden])


def gallery() -> dict[str, typing.Any]:
    idx = _by_out_name()
    videos = [_rich(x, "videos", idx) for x in _scan(VIDEOS, "video")]
    images = [_rich(x, "images", idx) for x in _scan(IMAGES, "image")]
    # 超分产物单独落 outputs/upscaled：按后缀归到视频或图片，页面才能像成片一样预览、打包
    from .paths import UPS as _UPS
    up_vid, up_img = [], []
    for row in _scan(_UPS, "video"):
        row["kind"] = "image" if pathlib.Path(str(row["name"])).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") else "video"
        (up_img if row["kind"] == "image" else up_vid).extend([_rich(row, "upscaled", idx)])
    videos = up_vid + videos
    images = up_img + images
    videos, images = _drop_hidden(videos, images)
    items = sorted(videos + images, key=lambda r: str(r.get("mtime") or ""), reverse=True)
    total = sum(x["size"] for x in videos + images)
    return {"videos": videos, "images": images, "items": items,
            "count": len(videos) + len(images), "bytes": total}


def outputs_root() -> pathlib.Path:
    return VIDEOS.parent


def safe_output(path: str) -> pathlib.Path | None:
    """只允许删产物目录里的文件，防目录穿越。"""
    root = outputs_root().resolve()
    try:
        target = pathlib.Path(path).resolve()
        target.relative_to(root)
    except Exception as _fault:
        target = None
    return target if isinstance(target, pathlib.Path) and target.is_file() else None


def forget_output(path: str, mtime: str = "") -> bool:
    """把一条产物从「生成历史」里摘掉：只删列表记录与索引，文件留在 outputs 里。

    卡片是扫目录扫出来的，所以「只删记录」必须记一份隐藏名单，否则刷新后又长回来。
    历史索引里指向这个文件的记录一并摘掉，否则历史面板会留一条点开就 404 的死记录。
    不搬文件、不进回收站：用户反馈「删个记录结果文件被挪走」体验很差。
    """
    target = safe_output(path)
    if not isinstance(target, pathlib.Path):
        return False
    try:
        stamp = mtime or time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(target.stat().st_mtime))
    except Exception:
        stamp = mtime or ""
    keys = _hidden_read()
    keys.add(f"{target.name}|{stamp}")
    _hidden_write(keys)
    name = target.name
    items = _read()
    kept = [x for x in items
            if pathlib.Path(str(x.get("out_name") or "")).name != name]
    if len(kept) != len(items):
        _write(kept)
    return True

@_locked
def rebind_hidden() -> int:
    """搬迁后修隐藏名单：文件名还在、mtime 变了的条目按新 mtime 重新登记。

    键是「文件名|mtime」。换机或搬运产物时 mtime 可能被复制工具重置（时区不同也会
    让本地时间换算变），键对不上，被摘掉的卡片就会自己长回来。这里按文件名把条目
    重新对到实际文件上；文件已经不在了就直接丢掉（`_drop_hidden` 本来也会清）。
    返回重新登记的条目数。
    """
    hidden = _hidden_read()
    if not hidden:
        return 0
    from .paths import UPS as _UPS
    live: dict[str, set[str]] = {}
    for row in _scan(VIDEOS, "video") + _scan(IMAGES, "image") + _scan(_UPS, "video"):
        live.setdefault(str(row.get("name") or ""), set()).add(_row_key(row))
    fresh: set[str] = set()
    changed = 0
    for key in hidden:
        name = key.split("|", 1)[0]
        known = live.get(name) or set()
        if key in known:
            fresh.add(key)
        elif known:
            fresh.add(max(known))
            changed += 1
    if fresh != hidden:
        _hidden_write(fresh)
    return changed
