"""环境体检：给前端首屏所需的一切事实，缺什么就说缺什么。"""

import ctypes, os, shutil, string, subprocess

# 本机是不是 Windows：内存/盘符探测只在 Windows 有意义
WINDOWS = os.name == "nt"
import pathlib, typing

MODEL_SUBDIRS = {
    "diffusion_models": "主模型 DiT",
    "text_encoders": "文本编码器",
    "vae": "VAE",
    "loras": "LoRA",
    "clip_vision": "参考视觉",
    "audio_encoders": "音频编码",
}

WEIGHT_EXT = {".safetensors", ".gguf", ".pt", ".bin", ".ckpt"}


def _find_ffmpeg(ffmpeg_dir: str = "", engine_dir: str = "") -> str:
    """按「配置目录 → 配置目录\\bin → 引擎同目录 → PATH」的顺序找 ffmpeg。

    三条都要认：用户可能填的是解压出来的根目录（exe 在 bin\\ 里），
    也可能什么都没填、只把 ffmpeg.exe 丢进了引擎目录。全都不中才看 PATH。
    与 media.tool 共用 media.find_tool，保证体检通过时媒体处理也找得到同一份。
    """
    from . import media
    return media.find_tool("ffmpeg", (ffmpeg_dir, engine_dir))


GB = 1024 ** 3

# 字段名与宽度照 Windows 的 GlobalMemoryStatusEx 契约写死；用字符串表描述，
# 免得手工摊成一堆类型声明。
_MEM_LAYOUT = (
    "dwLength u4 dwMemoryLoad u4 ullTotalPhys u8 ullAvailPhys u8 "
    "ullTotalPageFile u8 ullAvailPageFile u8 ullTotalVirtual u8 "
    "ullAvailVirtual u8 ullAvailExtendedVirtual u8"
)


def _mem() -> dict[str, typing.Any]:
    """本机物理/提交内存；非 Windows 或取不到就返回空字典，不编数字。"""
    if WINDOWS is False:
        return dict()
    tokens = _MEM_LAYOUT.split()
    spec = list(zip(tokens[0::2], tokens[1::2]))
    try:
        struct_cls = type(
            "MemoryStatusEx",
            (ctypes.Structure,),
            {"_fields_": [(name, ctypes.c_ulong if width == "u4" else ctypes.c_ulonglong)
                          for name, width in spec]},
        )
        box = struct_cls()
        box.dwLength = ctypes.sizeof(struct_cls)
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(box))  # type: ignore[attr-defined]
        if ok == 0:
            return dict()
        return dict(
            phys_total_gb=round(box.ullTotalPhys / GB, 1),
            phys_free_gb=round(box.ullAvailPhys / GB, 1),
            commit_total_gb=round(box.ullTotalPageFile / GB, 1),
            commit_free_gb=round(box.ullAvailPageFile / GB, 1),
        )
    except Exception as _fault:
        return dict()


def _gpus() -> list[dict[str, typing.Any]]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return list()
    try:
        raw = subprocess.run(
            [exe, "--query-gpu=index,name,memory.total,memory.used,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except Exception as _fault:
        return list()
    acc = []
    rows = [[p.strip() for p in line.split(",")] for line in raw.strip().splitlines()]
    for parts in [r for r in rows if len(r) >= 5]:
        acc.append({
            "index": int(parts[0]),
            "name": str(parts[1]),
            "vram_total_mb": int(float(parts[2])),
            "vram_used_mb": int(float(parts[3])),
            "driver": parts[4],
        })
    return acc


def _drive_letters() -> list[str]:
    """本机实际挂着字母的盘：优先 GetLogicalDrives 位掩码，拿不到就退回 A–Z 逐个试。
    以前这里写死 "CDEFGHIJ"，K: 之后的盘（模型常放 L: / M:）永远不出现（#3）。"""
    try:
        mask = int(ctypes.windll.kernel32.GetLogicalDrives())
        letters = [chr(ord("A") + i) for i in range(26) if mask & (1 << i)]
        if letters:
            return letters
    except Exception:
        pass
    return list(string.ascii_uppercase)


def _drives() -> list[dict[str, typing.Any]]:
    """每个盘一条：盘符、剩余/总容量、默认落点（<盘>:\\Tela_Models）。
    前端拿它画一排「C: 剩 90G」的胶囊，点一下就把落点填进目录框。"""
    if WINDOWS is False:
        usage = shutil.disk_usage("/")
        return [{
            "drive": "/",
            "free_gb": round(usage.free / 1024 ** 3, 1),
            "total_gb": round(usage.total / 1024 ** 3, 1),
            "default_dir": str(pathlib.Path.home() / "Tela_Models"),
        }]
    out = []
    for c in _drive_letters():
        root = pathlib.Path(f"{c}:\\")
        if not root.exists():
            continue
        try:
            usage = shutil.disk_usage(str(root))
        except OSError:
            continue
        out.append({
            "drive": f"{c}:",
            "free_gb": round(usage.free / 1024 ** 3, 1),
            "total_gb": round(usage.total / 1024 ** 3, 1),
            "default_dir": f"{c}:\\Tela_Models",
        })
    return out


def _is_dir(p: pathlib.Path) -> bool:
    """is_dir 自己也会炸：坏扇区/坏链目录抛 WinError 1392，别让一趟扫描因此断掉。"""
    try:
        return p.is_dir()
    except Exception:
        return False


def _walk_limited(top: pathlib.Path, max_depth: int):
    """受限深度遍历：单个坏目录只当没看见，不整趟停。"""
    skip = {"windows", "$recycle.bin", "system volume information", "appdata", "node_modules",
            "programdata", "program files", "program files (x86)"}
    stack = [(top, 0)]
    while stack:
        cur, depth = stack.pop()
        try:
            entries = list(cur.iterdir())
        except Exception:
            continue
        dirnames: list[str] = []
        for e in entries:
            try:
                if _is_dir(e) and e.name.lower() not in skip and not e.name.startswith("."):
                    dirnames.append(e.name)
            except Exception:
                continue
        yield str(cur), dirnames
        if depth + 1 < max_depth:
            for name in dirnames:
                stack.append((cur / name, depth + 1))


def _slots_in(here: pathlib.Path) -> dict[str, typing.Any]:
    """这个目录下各槽位的权重件数与体积；没有权重就返回空。"""
    slots: dict[str, typing.Any] = {}
    for sub, label in MODEL_SUBDIRS.items():
        slot_dir = here / sub
        if not _is_dir(slot_dir):
            continue
        count = 0
        total = 0
        try:
            for f in slot_dir.iterdir():
                try:
                    if f.is_file() and f.suffix.lower() in WEIGHT_EXT:
                        count += 1
                        total += f.stat().st_size
                except Exception:
                    continue
        except Exception:
            continue
        if count:
            slots[sub] = {"label": label, "count": count, "gb": round(total / GB, 2)}
    return slots


def _row(here: pathlib.Path, registered_key: str) -> dict[str, typing.Any] | None:
    slots = _slots_in(here)
    if not slots:
        return None
    key = str(here).replace("\\", "/").rstrip("/").lower()
    return {
        "path": str(here).replace("\\", "/"),
        "dir_name": here.name,
        "drive": (here.drive or here.parts[0] or "").rstrip("\\/").upper(),
        "registered": key == registered_key,
        "slots": slots,
        "count": sum(v["count"] for v in slots.values()),
        "gb": round(sum(v["gb"] for v in slots.values()), 2),
    }


def scan_drive(letter: str, models_dir: str = "", max_depth: int = 4) -> dict[str, typing.Any]:
    """只扫一块盘：盘根下浅层找带权重的目录，返回候选根与槽位明细。"""
    letter = str(letter or "").strip().rstrip(":\\/").upper()[:1]
    if not letter or letter not in string.ascii_uppercase:
        return {"ok": False, "error": "盘符不合法"}
    drive = pathlib.Path(f"{letter}:\\")
    if not _is_dir(drive):
        return {"ok": False, "error": f"{letter}: 盘不存在"}
    registered = str(models_dir or "").replace("\\", "/").rstrip("/").lower()
    found: list[dict[str, typing.Any]] = []
    visited = 0
    for dirpath, dirnames in _walk_limited(drive, max_depth):
        visited += 1
        if visited > 20000:
            break
        row = _row(pathlib.Path(dirpath), registered)
        if not row:
            continue
        found.append(row)
        dirnames.clear()
    found.sort(key=lambda r: (-r["count"], r["path"].lower()))
    return {"ok": True, "drive": f"{letter}:", "roots": found[:60], "count": len(found),
            "total_gb": round(sum(r["gb"] for r in found), 2), "visited": visited}


def scan_all(models_dir: str = "", max_depth: int = 4) -> dict[str, typing.Any]:
    """一盘一趟扫完整机，结果按盘分组。"""
    registered = str(models_dir or "").replace("\\", "/").rstrip("/").lower()
    rows: list[dict[str, typing.Any]] = []
    for c in _drive_letters():
        drive = pathlib.Path(f"{c}:\\")
        if not _is_dir(drive):
            continue
        visited = 0
        for dirpath, dirnames in _walk_limited(drive, max_depth):
            visited += 1
            if visited > 20000:
                break
            row = _row(pathlib.Path(dirpath), registered)
            if not row:
                continue
            rows.append(row)
            dirnames.clear()
    rows.sort(key=lambda r: (r["drive"], -r["count"], r["path"].lower()))
    return {"ok": True, "roots": rows[:200], "count": len(rows),
            "total_gb": round(sum(r["gb"] for r in rows), 2),
            "groups": sorted({r["drive"] for r in rows})}


def scan_models(models_dir: str) -> dict[str, typing.Any]:
    if not models_dir:
        return {"configured": False, "slots": {}, "names": []}
    root = pathlib.Path(models_dir)
    slots: dict[str, typing.Any] = {}
    all_names: list[str] = []
    for sub, label in MODEL_SUBDIRS.items():
        path = root / sub
        files = []
        if path.exists():
            files = [p.name for p in path.iterdir() if p.is_file() and p.suffix.lower() in WEIGHT_EXT]
        slots[sub] = {"label": label, "dir": str(path), "exists": path.exists(),
                      "files": files, "count": len(files)}
        all_names.extend(files)
    return {"configured": True, "root": str(root), "slots": slots,
            "names": all_names, "main_candidates": slots["diffusion_models"]["files"]}


def build_env(cfg: dict[str, typing.Any], models: dict[str, typing.Any]) -> dict[str, typing.Any]:
    engine = str(cfg.get("engine_path", "") or "")
    tela_dir = pathlib.Path(engine) if engine else None
    engine_root = str(tela_dir.parent) if tela_dir else ""
    tela_ok = bool(tela_dir and tela_dir.exists())
    cublas = False
    if tela_ok:
        cublas = any(p.name.lower().startswith("cublas") for p in tela_dir.parent.rglob("*cublas*"))
    ffmpeg = _find_ffmpeg(str(cfg.get("ffmpeg_dir", "") or ""), engine_root)
    ffmpeg_ok = bool(ffmpeg)
    gpus = _gpus()
    active = int(cfg.get("gpu_index", 0) or 0)
    # 显存档位：按当前这张卡的实际总显存与空闲显存算，页面三档卡片读的就是这组
    from . import sysmon
    live = sysmon.gpu(active)
    total_gb = float(live.get("vram_total") or 0) / 1024
    free_gb = (total_gb - float(live.get("vram_used") or 0) / 1024) if live.get("vram_used") is not None else None
    busy_gb = sysmon.compute_vram_mb(active) / 1024
    presets = sysmon.vram_presets(total_gb, free_gb, busy_gb)
    payload: dict[str, typing.Any] = {
        "root": str(pathlib.Path(__file__).resolve().parent.parent),
        "tela_exe": engine,
        "tela_exe_ok": tela_ok,
        "cublas_ok": cublas,
        "ffmpeg": ffmpeg or "",
        "ffmpeg_ok": ffmpeg_ok,
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", ""),
        "gpus": list(gpus),
        "active_gpu_device": active if gpus else None,
        "drives": _drives(),
        "models_dir": cfg.get("models_dir", ""),
        "models_configured": bool(models.get("configured")),
        "memory": _mem(),
        "vram_presets": presets,
    }
    return payload
