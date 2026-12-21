"""把引擎自述整理成界面直接能吃的模型清单与体检块。

doctor 给的是“每个权重能干什么”的事实（family / format / capabilities /
upscaler），这里只做归类与单位换算：角色、精度、体积，以及该角色有没有可用的
权重。界面不再自己从文件名猜。
"""

import pathlib, typing

from . import doctorinfo

ROLE_RULES = (
    ("remake", ("viggle", "remake")),
    ("ref2va", ("ref2va", "ref2v", "singularity")),
    ("fl2va", ("fl2va",)),
    ("image", ("image",)),
)


def _role(name: str) -> str:
    low = name.lower()
    for role, words in ROLE_RULES:
        if any(w in low for w in words):
            return role
    if "upscal" in low or "relayvsr" in low or "_x2_" in low:
        return "upscaler"
    return "fl2va"


def role_of(name: str) -> str:
    return _role(name)


FAMILY_RULES = (
    ("codecopsd", ("codecopsd",)),
    ("dwd", ("dwd", "pi_h3")),
    ("lightx2v", ("fl2v_turbo_8step", "lightx2v")),
    ("pika_8step", ("pika", "8step")),
    ("pika", ("pika",)),
)


def family_of(name: str) -> str:
    """LoRA 家族：决定默认采样器、步数/曲线与 CFG。按 LoRA 家族推定采样参数。"""
    low = (name or "").strip().lower()
    if low in ("", "none", "auto"):
        return low or "none"
    for family, words in FAMILY_RULES:
        if family == "pika_8step":
            if "pika" in low and "8step" in low:
                return "pika_8step"
            continue
        if any(w in low for w in words):
            return family
    return "style"


def _size_gb(path: pathlib.Path) -> float:
    try:
        return round(path.stat().st_size / (1024 ** 3), 2)
    except Exception:
        return 0.0


def _pretty(stem: str) -> str:
    return stem.replace("_", " ").replace("-", " ").strip()


def _slot_files(models: dict[str, typing.Any], slot: str) -> list[pathlib.Path]:
    info = (models.get("slots") or {}).get(slot) or {}
    root = info.get("dir") or ""
    files = info.get("files") or []
    out: list[pathlib.Path] = []
    for name in files:
        p = pathlib.Path(root) / name if root else pathlib.Path(name)
        out.append(p)
    return out


def build(models: dict[str, typing.Any], cat: dict[str, typing.Any] | None = None) -> dict[str, typing.Any]:
    """返回 additional 字段：available_dit / available_loras / available_text_encoders /
    available_image_vaes / available_dwd_adapters / available_upscalers / ready_for_*。"""
    cat = cat if cat is not None else doctorinfo.catalogs()
    ckpts = cat.get("checkpoints") or []

    dits: list[dict[str, typing.Any]] = []
    upscalers: list[dict[str, typing.Any]] = []
    for item in ckpts:
        name = str(item.get("name") or "")
        if not name:
            continue
        role = _role(name)
        row = {
            "filename": name,
            "role": role,
            "precision": str(item.get("format") or "auto").lower(),
            "size_gb": round((item.get("bytes") or 0) / (1024 ** 3), 2),
        }
        if item.get("upscaler") or role == "upscaler":
            upscalers.append({"filename": name, "size_gb": row["size_gb"]})
            continue
        dits.append(row)

    loras: list[dict[str, typing.Any]] = []
    for p in _slot_files(models, "loras"):
        low = p.name.lower()
        role = "dwd_adapter" if "dwd" in low else ("codecopsd" if ("codec" in low or "cosd" in low) else "")
        loras.append({"filename": p.name, "role": role, "size_gb": _size_gb(p)})

    def _merged(slot: str, cat_key: str) -> list[dict[str, typing.Any]]:
        seen: dict[str, dict[str, typing.Any]] = {}
        for p in _slot_files(models, slot):
            seen[p.name] = {"filename": p.name, "label": _pretty(p.stem), "size_gb": _size_gb(p)}
        for name in cat.get(cat_key) or []:
            if name not in seen:
                stem = pathlib.Path(str(name)).stem
                seen[name] = {"filename": str(name), "label": _pretty(stem), "size_gb": 0.0}
        return list(seen.values())

    tes = _merged("text_encoders", "text_encoders")
    vaes = _merged("vae", "vaes")
    image_vaes = [v for v in vaes if "image" in v["filename"].lower()] or vaes

    _PREC_WORDS = ("nvfp4", "w4a4", "w4a8", "int8", "int4", "fp8", "bf16")

    def _guess_precision(name: str) -> str:
        low = name.lower()
        for word in _PREC_WORDS:
            if word in low:
                return word
        return "auto"

    # 引擎一个主模型都没报（doctor 失败 / 没认到目录）时，退一步用 Studio 自己
    # 扫到的 diffusion_models：宁可给「按文件名推出来的精度」，也不要让下拉空着。
    # 用户刚扫完目录却一个模型都选不到，等于白扫一遍。
    if not dits:
        for p in _slot_files(models, "diffusion_models"):
            role = _role(p.name)
            if role == "upscaler":
                upscalers.append({"filename": p.name, "size_gb": _size_gb(p)})
                continue
            dits.append({"filename": p.name, "role": role, "precision": _guess_precision(p.name),
                         "size_gb": _size_gb(p), "from": "scan"})

    roles = {d["role"] for d in dits}
    return {
        "available_dit": dits,
        "available_loras": loras,
        "available_text_encoders": tes,
        "available_image_vaes": image_vaes,
        "available_dwd_adapters": [l for l in loras if l["role"] == "dwd_adapter"],
        "available_upscalers": upscalers,
        "ready_for_video": bool(roles & {"ref2va", "fl2va"}),
        "ready_for_swap": "remake" in roles or "ref2va" in roles,
        "ready_for_image": "image" in roles or bool(dits),
    }


def doctor_block(env: dict[str, typing.Any], cat: dict[str, typing.Any] | None = None) -> dict[str, typing.Any]:
    """界面顶栏要的体检块：显卡名/显存/算力/驱动是否就绪。"""
    cat = cat if cat is not None else doctorinfo.catalogs()
    gpu = (cat.get("gpu") or {}) if isinstance(cat.get("gpu"), dict) else {}
    gpus = env.get("gpus") or []
    first = gpus[0] if gpus else {}
    name = gpu.get("name") or first.get("name") or ""
    vram_mb = gpu.get("vram_total_mb") or first.get("vram_total_mb") or 0
    cc = gpu.get("cc") or 0
    # 引擎给的值偶尔是字符串/浮点，先归一成整数，避免 "0" 之类把比较写成 TypeError
    try:
        cc = int(float(cc))
    except (TypeError, ValueError):
        cc = 0
    support = gpu.get("support") or ""
    mem = env.get("memory") or {}
    presets = env.get("vram_presets") or {}
    # 引擎自述里带的 CUDA 运行时版本（如 13050 → 13.5）；拿不到就空着，界面不显示这一段
    rt = int(gpu.get("runtime_version") or 0)
    cuda = f"{rt // 1000}.{rt % 1000 // 10}" if rt >= 1000 else ""
    # 「没检测到」与「检测到但不支持」是两件事：cc=0 说明没拿到显卡信息（没配引擎 / 没探到卡），
    # 不能当成架构不支持；cc_state 给界面一个明确的三态，不用靠 !cc_supported 反推。
    ok = support == "supported" or cc >= 86
    cc_state = "ok" if ok else ("unsupported" if cc else "unknown")
    return {
        "gpu_name": name,
        "vram_total_gb": round(vram_mb / 1024) if vram_mb else 0,
        "vram_free_gb": presets.get("vram_free_gb") or 0,
        "gpu_cc": cc,
        "cc_supported": support == "supported" or cc >= 86,
        "cc_known": bool(cc),
        "cc_state": cc_state,
        "gpu_device": gpu.get("device") or env.get("active_gpu_device") or 0,
        "tela_version": str(cat.get("version") or ""),
        "cuda_runtime": cuda,
        "is_blackwell": cc >= 120,
        "driver_ok": True,
        "commit_avail_gb": mem.get("commit_free_gb") or 0,
    }
