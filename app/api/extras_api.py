"""旧界面里几个“工具型”入口的后端落点：模型目录关联、环境补齐、打包下载、写作模型连测。

原则：只做本地可逆的动作；任何真正的下载（权重/打包）都必须先在清单里登记，
并且要求请求里显式带 confirm，避免点一下就把几十 GB 拉进硬盘。
"""

import pathlib, typing

from fastapi import APIRouter, Body, HTTPException

from .. import doctorinfo, envfix, llmapi, modelcat
from .. import modelcatalog
from .. import settings
from ..envprobe import WEIGHT_EXT, scan_models

router = APIRouter()


# ---------- 模型册（我们自己的清单） ----------

@router.get("/api/models/catalog")
def api_models_catalog() -> dict[str, typing.Any]:
    return modelcatalog.catalog_view(str(settings.load().models_dir or ""))


@router.get("/api/models/catalog/roots")
def api_models_catalog_roots() -> dict[str, typing.Any]:
    view = modelcatalog.catalog_view(str(settings.load().models_dir or ""))
    return {"ok": True, "roots": view["roots"], "models_dir": view["models_dir"]}


# ---------- 进阶权重：补丁 / steering 向量 / latent 超分 ----------
# 这三类不在 scan_models 的标准槽位里，但界面上要让人「选得到、选不到也知道为什么」。
# 只读目录：不建目录、不猜文件，占位文件（put_*_here）一律不算。

ADVANCED_SLOTS = {
    "patches": ("model_patches",),          # ControlNet 结构控制补丁
    "dials": ("dials", "loras/dials"),      # steering 向量：两个目录引擎都认
    "latent_upscalers": ("latent_upscale_models",),
}


def _list_weights(base: pathlib.Path, subs: tuple[str, ...]) -> list[dict[str, typing.Any]]:
    out: list[dict[str, typing.Any]] = []
    seen: set[str] = set()
    for sub in subs:
        folder = base / sub
        if not folder.is_dir():
            continue
        for p in folder.iterdir():
            if not p.is_file() or p.suffix.lower() not in WEIGHT_EXT:
                continue
            low = p.name.lower()
            if low.startswith("put_") or low.endswith("_here"):
                continue  # ComfyUI 的占位文件，不是权重
            if p.name in seen:
                continue
            seen.add(p.name)
            out.append({"filename": p.name, "dir": sub,
                        "size_gb": round(p.stat().st_size / (1024 ** 3), 2)})
    return out


@router.get("/api/models/advanced")
def api_models_advanced() -> dict[str, typing.Any]:
    root = pathlib.Path(str(settings.load().models_dir or "").strip() or ".")
    if not root.is_dir():
        return {"ok": True, "models_dir": str(root), "exists": False,
                "patches": [], "dials": [], "latent_upscalers": []}
    body: dict[str, typing.Any] = {"ok": True, "models_dir": str(root), "exists": True}
    for key, subs in ADVANCED_SLOTS.items():
        body[key] = _list_weights(root, subs)
    return body


@router.post("/api/models/catalog/roots")
def api_models_catalog_roots_add(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    action = str(payload.get("action", "add") or "add").lower()
    path = str(payload.get("path", "") or "")
    try:
        if action == "remove":
            return modelcatalog.remove_root(path)
        got = modelcatalog.add_root(path)
        # 「关联并扫描」在用户看来就是「把这个目录认下来」，所以它同时要成为
        # 当前模型主目录：状态栏、doctor 与下拉都改按它扫。只登记不设主目录时，
        # 册子里显示 32 项/已装 5 项，下拉却还是空的。
        root = pathlib.Path(path.strip().strip('"')).expanduser()
        if root.is_dir():
            settings.save({"models_dir": str(root)})
            doctorinfo.invalidate()
        here = str(settings.load().models_dir or "")
        return {**got, "models_dir": here,
                "scan": modelcatalog.scan_all(here), "probe": _scan_payload(root)}
    except ValueError as err:
        raise HTTPException(400, str(err))


# ---------- 在线源清单（我们自己的对应表） ----------

@router.get("/api/models/sources")
def api_models_sources() -> dict[str, typing.Any]:
    return modelcatalog.sources_view()


@router.post("/api/models/sources")
def api_models_sources_add(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    rows = payload.get("entries")
    try:
        if isinstance(rows, list):
            got = modelcatalog.import_sources(rows)
        else:
            got = {"ok": True, "entry": modelcatalog.upsert_source(payload or {})["entry"]}
        got["scan"] = modelcatalog.catalog_view(str(settings.load().models_dir or ""))
        return got
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.get("/api/models/sources/probe")
def api_models_sources_probe(filename: str) -> dict[str, typing.Any]:
    """只做 HEAD 探活：这条线路现在通不通、多大、认不认分段。不下载。"""
    from .. import downloader
    rows = modelcatalog.load_sources()["entries"]
    hit = next((e for e in rows if str(e.get("filename", "")).lower() == filename.lower()), None)
    if hit is None:
        raise HTTPException(404, f"来源清单里没有：{filename}")
    got = downloader.probe(str(hit.get("url") or ""))
    return {"ok": True, "filename": filename, "probe": got,
            "label": hit.get("label") or ""}


@router.delete("/api/models/sources/{filename}")
def api_models_sources_delete(filename: str) -> dict[str, typing.Any]:
    return modelcatalog.remove_source(filename)


@router.post("/api/models/catalog/entry")
def api_models_catalog_entry(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return modelcatalog.upsert(payload or {})
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.delete("/api/models/catalog/{item_id}")
def api_models_catalog_delete(item_id: str) -> dict[str, typing.Any]:
    if not modelcatalog.remove(item_id):
        raise HTTPException(404, f"册子里没有这个 id：{item_id}")
    return {"ok": True}


def _dir(raw: str, create: bool) -> pathlib.Path:
    text = str(raw or "").strip()
    if text == "":
        raise ValueError("要给一个模型目录")
    path = pathlib.Path(text).expanduser()
    if not path.exists():
        if not create:
            raise ValueError(f"目录不存在：{path}")
        path.mkdir(parents=True, exist_ok=True)
    if not path.is_dir():
        raise ValueError(f"不是一个目录：{path}")
    return path


def _size_gb(root: pathlib.Path, sub: str, name: str) -> float:
    """真实体积：读不到就给 0，绝不按名字猜。"""
    try:
        return round((root / sub / name).stat().st_size / (1024 ** 3), 2)
    except OSError:
        return 0.0


def _scan_payload(path: pathlib.Path) -> dict[str, typing.Any]:
    """关联目录后立刻回一份能看的清单：主底座与 LoRA 各自的真实体积，不编造。"""
    slots = (scan_models(str(path)).get("slots") or {})

    def names_of(sub: str) -> list[str]:
        return [str(n) for n in ((slots.get(sub) or {}).get("files") or [])]

    dits = []
    for name in names_of("diffusion_models"):
        role = modelcat.role_of(name)
        if role == "upscaler":  # 超分权重由超分面板单独管，不算主底座
            continue
        dits.append({"filename": name, "role": role, "precision": "auto",
                     "size_gb": _size_gb(path, "diffusion_models", name)})
    loras = [{"filename": name, "size_gb": _size_gb(path, "loras", name)}
             for name in names_of("loras")]
    total = round(sum(r["size_gb"] for r in dits) + sum(r["size_gb"] for r in loras), 2)
    return {"available_dit": dits, "available_loras": loras, "total_gb": total,
            "models_dir": str(path)}


# ---------- 写作模型 ----------

@router.post("/api/llm/models")
def api_llm_models(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    base = str(payload.get("llm_api_base", "") or "") or settings.load().llm.endpoint
    key = str(payload.get("llm_api_key", "") or "") or settings.load().llm.api_key
    try:
        return {"ok": True, "models": llmapi.list_models(base, key)}
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.post("/api/llm/test")
def api_llm_test(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    s = settings.load()
    base = str(payload.get("llm_api_base", "") or "") or s.llm.endpoint
    key = str(payload.get("llm_api_key", "") or "") or s.llm.api_key
    model = str(payload.get("llm_model", "") or "") or s.llm.model
    try:
        return llmapi.test(base, key, model)
    except ValueError as err:
        raise HTTPException(400, str(err))


# ---------- 模型目录关联 ----------

# 权重目录的四个标准槽位：用户把权重扔进子文件夹也认，缺哪个就补哪个
LAYOUT_SUBS = ("diffusion_models", "text_encoders", "vae", "loras")


def _looks_like_models_root(p: pathlib.Path) -> bool:
    """像不像一个 models 根：有 diffusion_models / vae 之一，或者目录名就叫 models。"""
    return any((p / sub).is_dir() for sub in ("diffusion_models", "vae")) or p.name.lower() == "models"


def _resolve_models_root(raw: str) -> pathlib.Path:
    """用户十有八九填的是 ComfyUI 安装目录，不是它下面的 models，这里替他往下走一层。"""
    text = str(raw or "").strip().strip('"')
    if text == "":
        raise ValueError("请先选择或输入 ComfyUI 目录路径")
    base = pathlib.Path(text).expanduser()
    if not base.exists():
        raise ValueError(f"目录不存在：{base}")
    if not base.is_dir():
        raise ValueError(f"不是一个目录：{base}")
    if _looks_like_models_root(base):
        return base
    for candidate in (base / "models", base / "ComfyUI" / "models"):
        if candidate.is_dir():
            return candidate
    return base


def _ensure_layout(root: pathlib.Path) -> list[str]:
    """补标准子目录，返回这次真正新建的名字（已存在的一个都不动）。"""
    made: list[str] = []
    for sub in LAYOUT_SUBS:
        target = root / sub
        if target.is_dir():
            continue
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as err:
            raise ValueError(f"建不了目录 {target}：{err}")
        made.append(sub)
    return made


def _register_models_root(root: pathlib.Path) -> dict[str, typing.Any]:
    settings.save({"models_dir": str(root)})
    doctorinfo.invalidate()
    try:
        added = bool(modelcatalog.add_root(str(root)).get("added"))
    except ValueError:
        added = False
    return {"root_added": added, "scan": _scan_payload(root)}


@router.post("/api/setup-comfyui")
def api_setup_comfyui(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """已经装好 ComfyUI：把它的 models 认下来、补齐四个标准子目录、登记进册子。"""
    try:
        root = _resolve_models_root(str(payload.get("path", "")))
        made = _ensure_layout(root)
    except ValueError as err:
        raise HTTPException(400, str(err))
    got = _register_models_root(root)
    return {"ok": True, "models_dir": str(root), "created_dirs": made, **got,
            "linked_count": 0,
            "note": "只登记目录并补齐标准子目录；不搬文件、不做硬链接"}


@router.post("/api/setup-newbie")
def api_setup_newbie(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """还没有 ComfyUI：按给定路径现造一套标准目录结构，权重之后自己放或另点下载。"""
    text = str(payload.get("path", "") or "").strip().strip('"')
    if text == "":
        raise ValueError("请选择模型存放文件夹路径")
    root = pathlib.Path(text).expanduser()
    existed = root.exists()
    if existed and not root.is_dir():
        raise HTTPException(400, f"不是一个目录：{root}")
    try:
        root.mkdir(parents=True, exist_ok=True)
        made = _ensure_layout(root)
    except (OSError, ValueError) as err:
        raise HTTPException(400, f"建不了目录 {root}：{err}")
    got = _register_models_root(root)
    return {"ok": True, "models_dir": str(root), "created": not existed,
            "created_dirs": made, **got,
            "note": "新建目录并补齐标准子目录；权重仍需自己放或另点下载"}


# ---------- 环境补齐 ----------

@router.post("/api/fix-all-env")
def api_fix_all_env(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    applied: list[str] = []
    try:
        before = envfix.plan()
        for item in before.get("items") or []:
            if item.get("code") == "E_FFMPEG" and item.get("auto") and item.get("hint"):
                envfix.set_ffmpeg({"path": item["hint"]})
                applied.append(f"ffmpeg 指向 {item['hint']}")
            elif item.get("code") == "E_CUBLAS" and item.get("auto"):
                engine_dir = pathlib.Path(str(settings.load().engine_path or "")).parent
                copied = envfix.copy_cublas(engine_dir)
                if copied:
                    applied.append("拷了 " + "、".join(copied[:3]) + (f" 等 {len(copied)} 个 dll" if len(copied) > 3 else "")
                                   + f" 到 {engine_dir}")
    except ValueError as err:
        raise HTTPException(400, str(err))
    after = envfix.plan()
    todo = [it for it in (after.get("items") or []) if it.get("level") in ("error", "warn")]
    pending = after.get("index_pending") or []
    return {"ok": True, "applied": applied, "still_todo": todo,
            "index_pending": len(pending),
            "note": "只做了本机自动修复；权重下载要另点下载并确认，不会偷偷拉"}


# ---------- 权重下载（必须显式确认） ----------

def _catalog_rows() -> dict[str, dict[str, typing.Any]]:
    view = modelcatalog.catalog_view(str(settings.load().models_dir or ""))
    return {str(r.get("id")): r for r in view["items"]}


def _downloadable(row: dict[str, typing.Any]) -> dict[str, typing.Any] | None:
    url = str(row.get("download_url") or "").strip()
    if url == "":
        return None
    urls = [str(u) for u in (row.get("download_urls") or []) if str(u).strip()]
    return {"id": row.get("id"), "name": row.get("name") or row.get("target"),
            "target": row.get("target"), "url": url, "urls": urls or [url],
            "sha256": row.get("download_sha256") or row.get("sha256") or "",
            "bytes": int(row.get("bytes") or 0)}


@router.post("/api/download-models")
def api_download_models(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    ids = [str(x) for x in (payload.get("model_ids") or [])]
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise HTTPException(400, "没给要下载的模型 id")
    rows = _catalog_rows()
    picked, no_url, already = [], [], []
    for i in ids:
        row = rows.get(i)
        if row is None:
            raise HTTPException(400, f"模型册里没有这个 id：{i}")
        if row.get("installed"):
            already.append(str(row.get("name")))
            continue
        rec = _downloadable(row)
        if rec is None:
            no_url.append(str(row.get("name") or i))
        else:
            picked.append(rec)
    if not picked:
        why = []
        if already:
            why.append(f"{len(already)} 个已经在本机")
        if no_url:
            why.append(f"{len(no_url)} 个没登记下载地址")
        raise HTTPException(400, "没有真正要下的：" + "、".join(why))
    if not bool(payload.get("confirm")):
        raise HTTPException(400, f"需确认后再下载 {len(picked)} 个权重（请求里带 confirm=true）")
    try:
        envfix.start_download(records=picked)
    except ValueError as err:
        raise HTTPException(400, str(err))
    return {"ok": True, "queued_models": len(picked), "already_here": len(already),
            "skipped_no_url": len(no_url)}


@router.post("/api/download-bundle")
def api_download_bundle(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    where = str(payload.get("path", "") or "").strip()
    if where:
        try:
            settings.save({"models_dir": str(_dir(where, create=True))})
        except ValueError as err:
            raise HTTPException(400, str(err))
    precision = str(payload.get("precision", "") or "").lower()
    if precision in ("auto", "all"):
        precision = ""
    view = modelcatalog.catalog_view(str(settings.load().models_dir or ""), precision=precision)
    rows = view["items"]
    if not rows:
        raise HTTPException(400, "模型册还是空的，先在模型管理里扫描登记一次")
    packs = [str(x) for x in (payload.get("playstyles") or [])]
    by_pack: dict[str, list[str]] = {p["id"]: p["ids"] for p in view["packages"]}
    wanted: set[str] = set()
    for pid in packs:
        wanted.update(by_pack.get(pid) or [])
    # 勾了会动到基础栈的包，就把文本编码器 + 三个 VAE 一起带上（只勾超分时不拖它们）
    if any(pid in ("swap", "image", "video") for pid in packs):
        core = (view.get("packages_by_prec") or {}).get(view["precision"]) or {}
        wanted.update(str(x) for x in (core.get("core_ids") or []))
    picked, no_url = [], []
    for row in rows:
        if row.get("installed"):
            continue
        if packs and str(row.get("id")) not in wanted:
            continue
        rec = _downloadable(row)
        if rec is None:
            no_url.append(str(row.get("name")))
        else:
            picked.append(rec)
    if not picked:
        hint = f"（其中 {len(no_url)} 个没有登记下载地址）" if no_url else ""
        raise HTTPException(400, f"按当前筛选没有可下载项{hint}")
    if not bool(payload.get("confirm")):
        raise HTTPException(400, f"需确认后再下载 {len(picked)} 个权重（请求里带 confirm=true）")
    try:
        envfix.start_download(records=picked)
    except ValueError as err:
        raise HTTPException(400, str(err))
    return {"ok": True, "queued": len(picked), "queued_models": len(picked),
            "skipped_no_url": len(no_url), "models_dir": view["models_dir"]}
