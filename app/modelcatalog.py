"""我们自己的模型册：一条记录 = 一个权重文件（或一个待下载目标）。

字段刻意只留用得上的：它是什么（kind/role）、多大、装没装、从哪来（urls 可空）、
属于哪几个功能包。界面所有“有哪些模型、还缺多少 G、能不能下”的问题都从这里答，
不再散落在前端常量里。

两块独立能力：
- 本地多目录关联：册子记 `roots`，可登记任意多个本机模型目录（不同盘、不同工具各一份），
  扫描时把这些目录合起来看；找到的文件把绝对路径写进 `found_at`。
- 在线源清单：`data/model_sources.json` 单独存“文件名 → 下载地址”的对应表（可手工登记、
  可批量导入），只在算“能不能下”时按文件名匹配，不写死任何第三方 id。
"""

import json, pathlib, re, time, typing

from .atomicio import write_json

from .paths import DATA, ensure_dirs

CATALOG_FILE = DATA / "model_catalog.json"
SOURCES_FILE = DATA / "model_sources.json"

# 随包带的几条“文件名 → 直链”对应（只收已经探活过的公开仓库，路径与文件名逐字对得上）。
# 这些只是默认值；用户可随时在界面上改、删，或加自己的线路。
SEED_SOURCES: list[dict[str, typing.Any]] = [
    {"filename": "qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
     "repo": "Comfy-Org/MiniMax-H3", "path": "text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 27141342152},
    {"filename": "minimax_h3_video_vae_fp16.safetensors",
     "repo": "Comfy-Org/MiniMax-H3", "path": "vae/minimax_h3_video_vae_fp16.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 5207808496},
    {"filename": "minimax_h3_video_vae_int8_convrot.safetensors",
     "repo": "Comfy-Org/MiniMax-H3", "path": "vae/minimax_h3_video_vae_int8_convrot.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 2811065184},
    {"filename": "minimax_h3_audio_vae_fp32.safetensors",
     "repo": "Comfy-Org/MiniMax-H3", "path": "vae/minimax_h3_audio_vae_fp32.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 605254808},
    {"filename": "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
     "repo": "Comfy-Org/MiniMax-H3", "path": "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 20970379616},
    {"filename": "ostris_h3_image_vae_fp16.safetensors",
     "repo": "ostris/ostris_h3_image_vae", "path": "ostris_h3_image_vae_fp16.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 图片 VAE", "bytes": 1168505512},
    {"filename": "Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8.safetensors",
     "repo": "zhouwenbin1994/Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8",
     "path": "Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8.safetensors",
     "host": "modelscope", "label": "魔搭 · 角色替换底座", "bytes": 20967647456},
    {"filename": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
     "repo": "Comfy-Org/MiniMax-H3", "path": "loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 1956193000},
    {"filename": "pika_h3_flex_ref2va_v1_bf16.safetensors",
     "repo": "Comfy-Org/MiniMax-H3", "path": "loras/pika_h3_flex_ref2va_v1_bf16.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 1956172304},
    {"filename": "minimax-h3-image-int4.safetensors",
     "repo": "sfumato-ai/MiniMax-H3-INT4", "path": "dit/minimax-h3-image-int4.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 11785306586},
    {"filename": "minimax_h3_head_swap_v1.0_r32.safetensors",
     "repo": "Alissonerdx/Minimax-H3-ComfyUI", "path": "loras/minimax_h3_head_swap_v1.0_r32.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 310177072},
    {"filename": "minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors",
     "repo": "lightx2v/Minimax-h3-Turbo", "path": "minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 1956193000},
    {"filename": "minimax_h3_turbo_v4_step600_ema.safetensors",
     "repo": "larryvrh/MiniMax-H3-Turbo-Lora", "path": "minimax_h3_turbo_v4_step600_ema.safetensors",
     "host": "hf-mirror", "label": "HF-Mirror · 阿里源", "bytes": 779849816},
]
SLOT_KIND = {
    "diffusion_models": ("dit", "视频/图片底座"),
    "text_encoders": ("text_encoder", "文本编码器"),
    "vae": ("vae", "VAE"),
    "loras": ("lora", "LoRA"),
}


def _empty() -> dict[str, typing.Any]:
    return {"version": 1, "updated": "", "roots": [], "items": []}


def load() -> dict[str, typing.Any]:
    ensure_dirs()
    if not CATALOG_FILE.exists():
        return _empty()
    try:
        raw = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return _empty()
    if not isinstance(raw, dict):
        return _empty()
    items = [x for x in (raw.get("items") or []) if isinstance(x, dict)]
    roots = [str(x) for x in (raw.get("roots") or []) if str(x or "").strip()]
    return {"version": int(raw.get("version") or 1), "updated": str(raw.get("updated") or ""),
            "roots": roots, "items": items}


def save(raw: dict[str, typing.Any]) -> None:
    ensure_dirs()
    raw["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    write_json(CATALOG_FILE, raw)


def _slug(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return base[:60] or "item"


def _precision(name: str, fmt: str = "") -> str:
    low = (name + " " + str(fmt)).lower()
    for tag in ("nvfp4", "w4a8", "int8", "int4", "fp16", "fp32", "bf16"):
        if tag in low:
            return tag
    return "auto"


def _role(name: str) -> str:
    low = name.lower()
    if "upscal" in low or "relayvsr" in low or "_x2_" in low:
        return "upscaler"
    if "viggle" in low or "remake" in low:
        return "remake"
    if "ref2va" in low or "ref2v" in low or "singularity" in low:
        return "ref2va"
    if "image" in low:
        return "image"
    if "vae" in low:
        return "vae"
    if "qwen" in low or "text_enc" in low or "clip" in low:
        return "text_encoder"
    return "fl2va"


def _size(path: pathlib.Path) -> int:
    try:
        return path.stat().st_size
    except Exception:
        return 0


# ---------------- 本地多目录 ----------------

def norm_root(path: str) -> str:
    p = pathlib.Path(str(path or "").strip().strip('"'))
    if not p.is_absolute():
        raise ValueError(f"要绝对路径：{path}")
    if not p.exists():
        raise ValueError(f"目录不存在：{p}")
    if not p.is_dir():
        raise ValueError(f"不是目录：{p}")
    return p.resolve().as_posix()


def add_root(path: str) -> dict[str, typing.Any]:
    got = norm_root(path)
    raw = load()
    low = {str(r).lower() for r in raw["roots"]}
    if got.lower() not in low:
        raw["roots"].append(got)
        save(raw)
    return {"ok": True, "roots": raw["roots"], "added": got.lower() not in low}


def _norm_key(path: str) -> str:
    """比较用：统一成斜杠、小写、去掉尾部斜杠（Windows 上反斜杠/正斜杠都算同一个目录）。"""
    return str(path or "").strip().strip('"').replace("\\", "/").rstrip("/").lower()


def remove_root(path: str) -> dict[str, typing.Any]:
    raw = load()
    key = _norm_key(path)
    before = len(raw["roots"])
    raw["roots"] = [r for r in raw["roots"] if _norm_key(r) != key]
    if len(raw["roots"]) != before:
        save(raw)
    return {"ok": True, "removed": len(raw["roots"]) != before, "roots": raw["roots"]}


def roots_of(models_dir: str) -> list[str]:
    """册子里登记的目录 + 设置里的默认目录（后者兜底，不去重覆盖用户选择）。"""
    raw = load()
    out = list(raw["roots"])
    base = str(models_dir or "").strip()
    if base:
        try:
            out.append(pathlib.Path(base).resolve().as_posix())
        except Exception:
            out.append(base)
    seen, uniq = set(), []
    for r in out:
        if r.lower() not in seen:
            seen.add(r.lower())
            uniq.append(r)
    return uniq


def scan_all(models_dir: str, extra_path: str = "") -> dict[str, typing.Any]:
    """扫所有已登记目录（可临时加一个），幂等合并；记录每个文件实际所在路径。"""
    from .envprobe import scan_models

    if extra_path.strip():
        add_root(extra_path)
    roots = roots_of(models_dir)
    if not roots:
        raise ValueError("还没有关联任何模型目录")
    raw = load()
    by_id = {str(it.get("id")): it for it in raw["items"]}
    added: list[str] = []
    found_any: set[str] = set()
    scanned_roots: list[str] = []
    for root_s in roots:
        root = pathlib.Path(root_s)
        if not root.exists() or not root.is_dir():
            continue
        scanned_roots.append(root_s)
        scanned = scan_models(root_s)
        for slot, (kind, kind_label) in SLOT_KIND.items():
            info = (scanned.get("slots") or {}).get(slot) or {}
            for name in [str(x) for x in (info.get("files") or [])]:
                path = root / slot / name
                role = _role(name)
                precision = _precision(name)
                item_id = f"{kind}-{role}-{precision}-{_slug(pathlib.Path(name).stem)[:24]}"
                patch = {
                    "id": item_id,
                    "name": name,
                    "kind": kind,
                    "kind_label": kind_label,
                    "role": role,
                    "precision": precision,
                    "slot": slot,
                    "target": f"{slot}/{name}",
                    "bytes": _size(path),
                    "installed": path.exists(),
                    "found_at": path.as_posix() if path.exists() else "",
                    "source": "local",
                }
                if item_id in by_id:
                    old = by_id[item_id]
                    keep = {k: old[k] for k in ("urls", "sha256", "note", "tags") if k in old}
                    old.update(patch)
                    old.update(keep)
                else:
                    patch.update({"urls": [], "sha256": "", "note": "", "tags": []})
                    raw["items"].append(patch)
                    by_id[item_id] = patch
                    added.append(item_id)
                if patch["installed"]:
                    found_any.add(item_id)
    # 这轮没找到的，标记为未装好（不删记录，方便保留备注与来源）
    for item_id, item in by_id.items():
        if item_id not in found_any:
            item["installed"] = False
            item["found_at"] = ""
    save(raw)
    return {"ok": True, "added": len(added), "total": len(raw["items"]),
            "roots": scanned_roots, "file": str(CATALOG_FILE)}


def upsert(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    name = str(payload.get("name", "") or "").strip()
    if name == "":
        raise ValueError("要给模型文件名")
    raw = load()
    item_id = str(payload.get("id", "") or "").strip()
    if item_id == "":
        item_id = f"{payload.get('kind') or 'other'}-{_role(name)}-{_precision(name)}-{_slug(pathlib.Path(name).stem)[:24]}"
    by_id = {str(it.get("id")): it for it in raw["items"]}
    cur = by_id.get(item_id, {"id": item_id, "name": name})
    for key in ("name", "kind", "kind_label", "role", "precision", "slot", "target",
                "bytes", "source", "sha256", "note", "urls", "tags", "installed", "found_at"):
        if key in payload:
            cur[key] = payload[key]
    if item_id not in by_id:
        raw["items"].append(cur)
    save(raw)
    return {"ok": True, "item": cur, "total": len(raw["items"])}


def remove(item_id: str) -> bool:
    raw = load()
    before = len(raw["items"])
    raw["items"] = [x for x in raw["items"] if str(x.get("id")) != str(item_id)]
    if len(raw["items"]) == before:
        return False
    save(raw)
    return True


# ---------------- 在线源清单 ----------------

def load_sources() -> dict[str, typing.Any]:
    ensure_dirs()
    if not SOURCES_FILE.exists():
        raw = {"version": 1, "updated": "", "entries": [dict(x) for x in SEED_SOURCES]}
        save_sources(raw)
        return raw
    try:
        raw = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    except Exception as _fault:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    entries = []
    for x in (raw.get("entries") or []):
        if not isinstance(x, dict):
            continue
        row = dict(x)
        if not row.get("url"):
            got = _derive_url(str(row.get("repo") or ""), str(row.get("path") or ""),
                              str(row.get("host") or "hf-mirror"))
            if got:
                row["url"] = got
        entries.append(row)
    return {"version": int(raw.get("version") or 1), "updated": str(raw.get("updated") or ""),
            "entries": entries}


def _derive_url(repo: str, path: str, host: str = "hf-mirror") -> str:
    """给了仓库和文件路径就能直接拼出直链；拼不出来就留空，由界面如实标“无源”。"""
    if not repo or not path:
        return ""
    if host == "modelscope":
        return f"https://modelscope.cn/models/{repo}/resolve/master/{path}"
    if host == "hf":
        return f"https://huggingface.co/{repo}/resolve/main/{path}"
    return f"https://hf-mirror.com/{repo}/resolve/main/{path}"


def save_sources(raw: dict[str, typing.Any]) -> None:
    ensure_dirs()
    raw["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    write_json(SOURCES_FILE, raw)


def _looks_url(text: str) -> bool:
    return str(text or "").strip().startswith(("http://", "https://"))


def upsert_source(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    filename = str(payload.get("filename", "") or "").strip()
    if filename == "":
        raise ValueError("要给文件名（跟磁盘上一致的那个名字）")
    repo = str(payload.get("repo", "") or "").strip()
    rel = str(payload.get("path", "") or "").strip()
    host = str(payload.get("host", "") or "hf-mirror").strip()
    url = str(payload.get("url", "") or "").strip()
    if not _looks_url(url):
        derived = _derive_url(repo, rel, host)
        if derived:
            url = derived
    if not _looks_url(url):
        raise ValueError("要给下载地址（https 开头），或者给仓库名 + 文件路径让我拼直链")
    raw = load_sources()
    low = filename.lower()
    entry = next((e for e in raw["entries"] if str(e.get("filename", "")).lower() == low), None)
    if entry is None:
        entry = {"filename": filename}
        raw["entries"].append(entry)
    mirrors = [str(x) for x in (payload.get("mirrors") or entry.get("mirrors") or [])
               if _looks_url(str(x))]
    entry.update({
        "filename": filename,
        "url": url,
        "repo": repo or str(entry.get("repo") or ""),
        "path": rel or str(entry.get("path") or ""),
        "host": host,
        "mirrors": mirrors,
        "bytes": int(payload.get("bytes") or entry.get("bytes") or 0),
        "sha256": str(payload.get("sha256") or "").strip(),
        "label": str(payload.get("label") or entry.get("label") or "").strip(),
        "note": str(payload.get("note") or entry.get("note") or "").strip(),
    })
    save_sources(raw)
    return {"ok": True, "entry": entry, "count": len(raw["entries"])}


def import_sources(entries: list[dict[str, typing.Any]]) -> dict[str, typing.Any]:
    rows = [e for e in (entries or []) if isinstance(e, dict)]
    if not rows:
        raise ValueError("要导入的清单是空的")
    ok, bad = 0, []
    for row in rows:
        try:
            upsert_source(row)
            ok += 1
        except ValueError as err:
            bad.append(f"{row.get('filename') or '?'}：{err}")
    return {"ok": True, "imported": ok, "failed": len(bad), "reasons": bad[:10]}


def remove_source(filename: str) -> dict[str, typing.Any]:
    raw = load_sources()
    key = str(filename or "").strip().lower()
    before = len(raw["entries"])
    raw["entries"] = [e for e in raw["entries"] if str(e.get("filename", "")).lower() != key]
    if len(raw["entries"]) != before:
        save_sources(raw)
    return {"ok": True, "removed": len(raw["entries"]) != before, "count": len(raw["entries"])}


def _source_index() -> dict[str, dict[str, typing.Any]]:
    return {str(e.get("filename", "")).lower(): e for e in load_sources()["entries"]}


def _match_source(names: list[typing.Any], src_idx: dict[str, dict[str, typing.Any]]
                  ) -> dict[str, typing.Any]:
    """按主文件名与别名依次查在线源；任一命中即用，不把别名对应的源漏掉。"""
    for name in names:
        key = str(name or "").strip().lower()
        if key and key in src_idx:
            return src_idx[key]
    return {}


def sources_view() -> dict[str, typing.Any]:
    raw = load_sources()
    return {"ok": True, "file": str(SOURCES_FILE), "entries": raw["entries"],
            "count": len(raw["entries"]), "updated": raw.get("updated", "")}


# ---------------- 视图（以目录表为准） ----------------

WEIGHT_SUFFIX = {".safetensors", ".gguf", ".pt", ".bin", ".ckpt"}
SLOT_DIRS = ("diffusion_models", "text_encoders", "vae", "loras",
             "model_patches", "latent_upscale_models", "vae_approx")
KIND_BY_CATEGORY = {
    "diffusion_models": ("dit", "主模型 DiT"),
    "text_encoders": ("text_encoder", "文本编码器"),
    "vae": ("vae", "VAE"),
    "loras": ("lora", "LoRA"),
    "model_patches": ("controlnet", "ControlNet"),
    "latent_upscale_models": ("latent_upscaler", "潜空间放大器"),
    "vae_approx": ("vae_approx", "预览解码器"),
}
PREC_LABELS = {"nvfp4": "NVFP4 (50系首选)", "int4": "INT4 轻量通用", "int8": "INT8 原版"}


def _locate(item: dict[str, typing.Any], roots: list[str]) -> str:
    hit = str(item.get("found_at") or "")
    if hit and pathlib.Path(hit).exists():
        return hit
    target = str(item.get("target") or "")
    for root in roots:
        cand = pathlib.Path(root) / target
        if target and cand.exists():
            return cand.as_posix()
    return ""


def _weight_index(roots: list[str]) -> dict[str, pathlib.Path]:
    """根目录顶层 + 各槽目录（含子层）里的权重，按文件名小写建索引；同名取先扫到的。"""
    idx: dict[str, pathlib.Path] = {}
    for root_s in roots:
        root = pathlib.Path(root_s)
        if not root.is_dir():
            continue
        bases = [(root, False)] + [(root / d, True) for d in SLOT_DIRS]
        for base, deep in bases:
            if not base.is_dir():
                continue
            try:
                walker = base.rglob("*") if deep else base.iterdir()
                for p in walker:
                    if p.is_file() and p.suffix.lower() in WEIGHT_SUFFIX:
                        idx.setdefault(p.name.lower(), p)
            except OSError:
                continue
    return idx


def _rel_to_roots(path: pathlib.Path, roots: list[str]) -> str:
    for root_s in roots:
        try:
            return path.relative_to(pathlib.Path(root_s)).as_posix()
        except ValueError:
            continue
    return path.as_posix()


def _role_of(entry: dict[str, typing.Any]) -> str:
    explicit = str(entry.get("role") or "").strip()
    if explicit:
        return explicit
    ident = f'{entry.get("id", "")} {entry.get("filename", "")}'.lower()
    if "upscal" in ident or "relayvsr" in ident or "seedvr2" in ident:
        return "upscaler"
    if "viggle" in ident or "remake" in ident:
        return "remake"
    if "ref2va" in ident or "ref2v" in ident or "singularity" in ident:
        return "ref2va"
    if "image" in ident:
        return "image"
    if "vae" in ident:
        return "vae"
    if "qwen" in ident:
        return "text_encoder"
    return "fl2va"


def _entry_urls(entry: dict[str, typing.Any]) -> list[str]:
    """目录表只登记「仓库 + 仓库内路径」，直链在这里拼；拼不出就空着。"""
    out: list[str] = []
    ms_repo, ms_path = str(entry.get("ms_repo") or ""), str(entry.get("ms_path") or "")
    if ms_repo and ms_path:
        out.append(f"https://modelscope.cn/models/{ms_repo}/resolve/master/{ms_path}")
    hf_repo, hf_path = str(entry.get("hf_repo") or ""), str(entry.get("hf_path") or "")
    if hf_repo and hf_path:
        out.append(f"https://hf-mirror.com/{hf_repo}/resolve/main/{hf_path}")
    return out


def _registry_rows(roots: list[str], src_idx: dict[str, dict[str, typing.Any]]
                   ) -> tuple[list[dict[str, typing.Any]], dict[str, pathlib.Path]]:
    from . import registry

    idx = _weight_index(roots)
    rows: list[dict[str, typing.Any]] = []
    for entry in registry.MODEL_CATALOG:
        names = [str(entry.get("filename") or "")] + [str(x) for x in (entry.get("alt_filenames") or [])]
        hit = next((idx[n.lower()] for n in names if n and n.lower() in idx), None)
        kind, kind_label = KIND_BY_CATEGORY.get(str(entry.get("category")), ("other", "其他"))
        declared = float(entry.get("size_gb") or 0)
        size = _size(hit) if hit else int(declared * (1024 ** 3))
        matched = _match_source(names, src_idx)
        urls: list[str] = []
        by_registry = _entry_urls(entry)
        # 国内魔搭可用时永远排第一（旧版 data/model_sources.json 里还留着 hf-mirror 旧序）；
        # 其余保持「手工登记源 → HF-Mirror」的兜底顺序。
        ordered = [u for u in by_registry if "modelscope" in u] \
            + [str(matched.get("url") or "")] + [str(x) for x in (matched.get("mirrors") or [])] \
            + [u for u in by_registry if "modelscope" not in u]
        for u in ordered:
            if u and u not in urls:
                urls.append(u)
        if not urls:
            host_used, label = "", ""
        elif "modelscope" in urls[0]:
            host_used, label = "modelscope", "魔搭"
        elif "hf-mirror" in urls[0]:
            host_used, label = "hf-mirror", "HF-Mirror"
        else:
            host_used, label = "hf", "HuggingFace"
        rows.append({
            "id": entry["id"],
            "name": entry.get("name") or entry.get("filename"),
            "filename": entry.get("filename"),
            "category": entry.get("category"),
            "kind": kind, "kind_label": kind_label, "role": _role_of(entry),
            "precision": str(entry.get("precision") or "").strip()
                         or _precision(f'{entry["id"]} {entry.get("filename") or ""}'),
            "group": entry.get("group") or "", "badge": entry.get("badge") or "",
            "note": entry.get("desc") or "",
            "target": f'{entry.get("category")}/{entry.get("filename")}',
            "bytes": size,
            "size_gb": round(size / (1024 ** 3), 2) if size else declared,
            "installed": bool(hit),
            "path": hit.as_posix() if hit else "",
            "rel_path": _rel_to_roots(hit, roots) if hit else "",
            "source": "registry", "extra": False,
            "download_urls": urls, "download_url": urls[0] if urls else "",
            "download_from": label, "download_host": host_used,
            "download_sha256": str(matched.get("sha256") or ""),
            "missing_gb": 0 if hit else (round(size / (1024 ** 3), 2) if size else declared),
        })
    return rows, idx


def _extra_rows(manual: list[dict[str, typing.Any]], roots: list[str],
                src_idx: dict[str, dict[str, typing.Any]],
                known: set[str]) -> list[dict[str, typing.Any]]:
    """册子里手工登记、目录表里没有的那些文件：保留下来，但不参与功能包计算。"""
    rows: list[dict[str, typing.Any]] = []
    for item in manual:
        name = str(item.get("name") or "")
        if name.lower() in known:
            continue
        where = _locate(item, roots)
        size = int(item.get("bytes") or 0)
        urls = [str(u) for u in (item.get("urls") or []) if str(u).strip()]
        names = [name] + [str(x) for x in (item.get("alt_filenames") or [])]
        matched = _match_source(names, src_idx)
        for u in [str(matched.get("url") or "")] + [str(x) for x in (matched.get("mirrors") or [])]:
            if u and u not in urls:
                urls.append(u)
        row = dict(item)
        row.update({
            "installed": bool(where), "path": where,
            "rel_path": _rel_to_roots(pathlib.Path(where), roots) if where else "",
            "size_gb": round(size / (1024 ** 3), 2) if size else 0,
            "missing_gb": 0 if where else (round(size / (1024 ** 3), 2) if size else 0),
            "extra": True, "source": "local",
            "download_urls": urls, "download_url": urls[0] if urls else "",
            "download_from": str(matched.get("label") or ("在线源" if urls else "")),
            "download_sha256": str(matched.get("sha256") or ""),
        })
        rows.append(row)
    return rows


def precision_options(doc: dict[str, typing.Any] | None) -> list[str]:
    doc = doc or dict()
    if doc.get("is_blackwell"):
        return ["nvfp4", "int4", "int8"]
    if doc.get("cc_supported"):
        return ["int4", "int8"]
    return []


def core_ids_for(precision: str, blackwell: bool) -> list[str]:
    if precision == "nvfp4" and blackwell:
        te = "qwen3vl_nvfp4_awq"
    elif precision == "int8":
        te = "qwen3vl_int8"
    else:
        te = "qwen3vl_int4"
    return [te, "video_vae_fp16", "video_vae_int8", "audio_vae_fp32", "image_vae_2d"]


def _infer_precision(rows: list[dict[str, typing.Any]],
                     opts: list[str]) -> str:
    """默认精度按本机已装的权重来定，不按「选项列表第一项」。

    只看已装项：哪个档装的权重最多就用哪个档；同票时按 opts 顺序取靠前的。
    这样 int8 全栈的机器不会因为选项列表先列 int4 而被判成 int4 档。
    """
    counts: dict[str, int] = {}
    for r in rows:
        if not r.get("installed"):
            continue
        prec = str(r.get("precision") or "")
        if prec in opts:
            counts[prec] = counts.get(prec, 0) + 1
    if not counts:
        return opts[0] if opts else "int4"
    best = max(counts.values())
    for prec in opts:
        if counts.get(prec) == best:
            return prec
    return opts[0] if opts else "int4"


def packages_for(precision: str, doc: dict[str, typing.Any] | None,
                 rows: list[dict[str, typing.Any]]) -> dict[str, typing.Any]:
    """六个功能包：按精度档给出实际 id、缺多少 G、是否全部装好。"""
    by_id = {str(r["id"]): r for r in rows}
    blackwell = bool((doc or dict()).get("is_blackwell"))
    prec = precision or ("nvfp4" if blackwell else "int4")
    nv, i8 = prec == "nvfp4", prec == "int8"
    defs = [
        ("swap", "人物替换 & 多参",
         "Ref2VA NVFP4 + Pika 6步" if nv else ("Singularity v1.3 INT8 + Pika 6步" if i8 else "Ref2VA INT4 + Pika 6步"),
         ["dit_ref2va_nvfp4" if nv else ("dit_singularity_int8" if i8 else "dit_ref2va_int4"),
          "lora_pika_ref2va_6step"]),
        ("image", "16MP H3生图片",
         "真 H3-Image NVFP4 (6步 PDD)" if (nv and blackwell) else "真 H3-Image INT4 (6步 PDD)",
         ["dit_image_nvfp4" if (nv and blackwell) else "dit_image_int4"]),
        ("video", "文生视频 & 首尾帧",
         ("FL2VA NVFP4" if nv else ("FL2VA 原版 INT8" if i8 else "FL2VA INT4")) + " + LightX2V 8步",
         ["dit_fl2va_nvfp4" if nv else ("dit_fl2va_int8" if i8 else "dit_fl2va_int4"),
          "lora_lightx2v_fl2va_8step"]),
        ("upscale_relayvsr", "超分 · RelayVSR 2× 极速",
         "RelayVSR x2 INT8 + Flash VAE（不占基础栈）",
         ["upscaler_relayvsr_x2", "upscaler_relayvsr_vae_x2"]),
        ("upscale_seedvr2_3b", "超分 · SeedVR2 3B 高纹理",
         "SeedVR2 3B INT8 + EMA VAE",
         ["upscaler_seedvr2_3b", "upscaler_seedvr2_vae"]),
        ("upscale_seedvr2_7b", "超分 · SeedVR2 7B 顶配",
         "SeedVR2 7B Sharp INT8 + EMA VAE",
         ["upscaler_seedvr2_7b_sharp", "upscaler_seedvr2_vae"]),
    ]
    packs: list[dict[str, typing.Any]] = []
    for pid, title, sub, ids in defs:
        known = [i for i in ids if i in by_id]
        missing = [i for i in ids if not (by_id.get(i) or dict()).get("installed")]
        miss_gb = round(sum(float((by_id.get(i) or dict()).get("size_gb") or 0) for i in missing), 2)
        packs.append({
            "id": pid, "title": title, "note": sub, "sub": sub, "ids": known,
            "missing_ids": missing, "missing_gb": miss_gb,
            "ready": bool(known) and all(by_id[i]["installed"] for i in known),
        })
    return {"precision": prec, "core_ids": core_ids_for(prec, blackwell), "packages": packs}


def catalog_view(models_dir: str, precision: str = "",
                 doc: dict[str, typing.Any] | None = None) -> dict[str, typing.Any]:
    raw = load()
    roots = roots_of(models_dir)
    src_idx = _source_index()
    rows, _idx = _registry_rows(roots, src_idx)
    known = {str(r.get("filename") or "").lower() for r in rows}
    rows.extend(_extra_rows(raw["items"], roots, src_idx, known))

    opts = precision_options(doc) or ["int4"]
    sets = {p: packages_for(p, doc, rows) for p in opts}
    chosen = precision if precision in sets else _infer_precision(rows, opts)
    packs = sets[chosen]["packages"]
    by_id = {str(r["id"]): r for r in rows}
    # 「缺多少」只算当前精度档真正要用到的：核心件 + 六个功能包缺的那几样。
    # 全清单口径另存为 missing_all_*，界面上分开说，避免「缺 150 GB」的误导。
    need = {i for i in (sets[chosen].get("core_ids") or []) if i in by_id}
    for p in packs:
        need.update(i for i in (p.get("missing_ids") or []) if i in by_id)
    missing = sorted((by_id[i] for i in need if not by_id[i]["installed"]),
                     key=lambda r: -float(r.get("missing_gb") or 0))
    missing_all = [r for r in rows if not r["installed"] and not r.get("extra")]
    return {"ok": True, "file": str(CATALOG_FILE), "sources_file": str(SOURCES_FILE),
            "roots": roots, "items": rows, "packages": packs,
            "packages_by_prec": sets,
            "precision": chosen, "precision_options": opts,
            "precision_labels": PREC_LABELS,
            "missing_total_gb": round(sum(float(r.get("missing_gb") or 0) for r in missing), 1),
            "missing_count": len(missing),
            "missing_all_gb": round(sum(float(r.get("missing_gb") or 0) for r in missing_all), 1),
            "missing_all_count": len(missing_all),
            "downloadable_count": len([r for r in missing if r.get("download_url")]),
            "models_dir": str(models_dir or "")}


def status_block(models_dir: str, doc: dict[str, typing.Any] | None = None) -> dict[str, typing.Any]:
    """给 /api/status 用：只带界面画“模型管理”要的那几样。"""
    got = catalog_view(models_dir, doc=doc)
    return {"catalog": got["items"], "catalog_packages": got["packages"],
            "catalog_packages_by_prec": got["packages_by_prec"],
            "catalog_precision": got["precision"],
            "catalog_precisions": got["precision_options"],
            "catalog_precision_labels": got["precision_labels"],
            "catalog_missing_gb": got["missing_total_gb"],
            "catalog_missing_count": got["missing_count"],
            "catalog_missing_all_gb": got["missing_all_gb"],
            "catalog_missing_all_count": got["missing_all_count"],
            "catalog_file": got["file"],
            "catalog_roots": got["roots"],
            "catalog_downloadable": got["downloadable_count"],
            "catalog_sources_file": got["sources_file"]}