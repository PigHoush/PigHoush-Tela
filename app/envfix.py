"""环境体检与修复：只做“查清楚 + 能验证的小动作”，大件下载走可编辑清单。

原则：
- 不猜路径、不猜大小，所有下载项都写在 `data/models_index.json`，用户可自己改。
- 每个动作先给计划（dry），确认后才执行；执行结果带“验证过没有”。
- 下载/量化都在后台线程，状态可查，同一时间只跑一个。
"""

import hashlib, json, os, shutil, subprocess, threading, time
from urllib import request as webget
import pathlib, typing

from . import doctorinfo, settings, downloader
from .atomicio import write_json
from .paths import DATA, ROOT

INDEX_FILE = DATA / "models_index.json"
_LOCK = threading.Lock()
STATE: dict[str, typing.Any] = {"running": False, "kind": "", "item": "", "done": 0, "total": 0,
                         "bytes": 0, "total_bytes": 0, "error": "", "log": [],
                         "started": 0.0, "finished": 0.0, "cancel": False}


def status() -> dict[str, typing.Any]:
    with _LOCK:
        return {**STATE, "log": list(STATE["log"])}


def _say(text: str) -> None:
    with _LOCK:
        STATE["log"].append({"at": round(time.time() - STATE["started"], 1), "text": text})
    if len(STATE["log"]) > 400:
        with _LOCK:
            STATE["log"] = STATE["log"][-400:]


def _bump(step: int) -> None:
    with _LOCK:
        STATE["bytes"] += int(step or 0)


def _set_total(total: int) -> None:
    with _LOCK:
        STATE["total_bytes"] = max(int(STATE["total_bytes"] or 0), int(total or 0))


def _set_item(i: int, n: int, name: str) -> None:
    with _LOCK:
        STATE["item"] = f"[{i}/{n}] {name}"
        STATE["done"] = max(int(STATE["done"] or 0), i - 1)


def cancel() -> dict[str, typing.Any]:
    with _LOCK:
        running = bool(STATE["running"])
        STATE["cancel"] = True
    return {'ok': True, "cancelling": running}


def load_index() -> list[dict[str, typing.Any]]:
    if not INDEX_FILE.exists():
        write_json(INDEX_FILE, {"items": []})
    try:
        raw = json.loads(INDEX_FILE.read_text(encoding="utf-8") or "{}")
    except Exception as _fault:
        return list()
    items = raw.get("items") if isinstance(raw, dict) else raw
    return [x for x in (items or []) if isinstance(x, dict)]


def _exists_in_models(target: str) -> bool:
    root = pathlib.Path(str(settings.load().models_dir or ""))
    return bool(target) and (root / target).exists()


def plan() -> dict[str, typing.Any]:
    """体检报告 → 待办清单。每项都写清“为什么缺、怎么补、能不能自动补”。"""
    s = settings.load()
    cat = doctorinfo.catalogs()
    rep = doctorinfo.report()
    todo: list[dict[str, typing.Any]] = []

    engine = pathlib.Path(str(s.engine_path or ""))
    if not engine.exists():
        todo.append({"code": "E_ENGINE", "level": "error", "title": "引擎不存在",
                     "detail": str(engine), "fix": "手动指定 tela.exe 路径", "auto": False})
    else:
        todo.append({"code": "OK_ENGINE", "level": "ok", "title": "引擎在",
                     "detail": str(engine), "fix": "", "auto": True})

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg == "":
        bundled = engine.parent / "ffmpeg.exe" if engine.exists() else None
        todo.append({"code": "E_FFMPEG", "level": "error", "title": "找不到 ffmpeg",
                     "detail": "超分、抽末帧、合并都要它",
                     "fix": "指定 ffmpeg.exe 路径，或放到引擎同目录",
                     "auto": bool(bundled and bundled.exists()),
                     "hint": str(bundled) if bundled else ""})
    else:
        todo.append({"code": "OK_FFMPEG", "level": "ok", "title": "ffmpeg 可用",
                     "detail": ffmpeg, "fix": "", "auto": True})

    if engine.exists() and os.name == "nt":
        dlls = sorted(p.name for p in engine.parent.glob("*cublas*"))
        if not dlls:
            todo.append({"code": "E_CUBLAS", "level": "warn", "title": "引擎目录没看到 cublas",
                         "detail": str(engine.parent),
                         "fix": "从 CUDA/torch 目录拷 cublas64_*.dll 过来",
                         "auto": False})
        else:
            todo.append({"code": "OK_CUBLAS", "level": "ok", "title": "cublas 在",
                         "detail": ", ".join(dlls[:4]), "fix": "", "auto": True})

    missing_models = [x for x in (cat.get("checkpoints") or []) if not x.get("bytes")]
    if rep.get("report") is None:
        todo.append({"code": "E_DOCTOR", "level": "error", "title": "引擎体检失败",
                     "detail": rep.get("error", ""), "fix": "先确认引擎能跑起来", "auto": False})
    elif missing_models:
        names = [str(x.get("name") or "?") for x in missing_models]
        more = f" 等 {len(names)} 个" if len(names) > 3 else ""
        todo.append({"code": "E_MODEL", "level": "warn", "title": "有权重读不到",
                     "detail": "、".join(names[:3]) + more,
                     "fix": "去「模型体检」按清单下载（会先让你确认）", "auto": True})

    index = load_index()
    pending = [it for it in index if not _exists_in_models(str(it.get("target", "")))]
    payload: dict[str, typing.Any] = {
        'ok': True,
        "items": todo,
        "models_dir": str(s.models_dir or ""),
        "engine": str(engine),
        "index_file": str(INDEX_FILE),
        "index_total": len(index),
        "index_pending": [{"id": it.get("id"), "target": it.get("target"),
                           "bytes": it.get("bytes", 0)} for it in pending],
        "gpu": (rep.get("report") or {}).get("gpu"),
        "media": (rep.get("report") or {}).get("media"),
    }
    return payload


def set_ffmpeg(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """把 ffmpeg 路径记进配置，并当场跑一次 -version 验证。"""
    raw = str(payload.get("path", "") or "").strip()
    if raw == "":
        raise ValueError("要给 ffmpeg.exe 的完整路径")
    exe = pathlib.Path(raw).expanduser()
    if not exe.exists():
        raise ValueError(f"路径不存在：{exe}")
    try:
        cp = subprocess.run([str(exe), "-version"], capture_output=True, text=True, timeout=20,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as err:
        raise ValueError(f"跑不起来：{type(err).__name__}")
    if cp.returncode != 0:
        raise ValueError(f"退出码 {cp.returncode}，可能不是可用的 ffmpeg")
    first = (cp.stdout or cp.stderr or "").splitlines()[:1]
    version = first[0] if first else ""
    settings.save({"ffmpeg_dir": str(exe.parent)})
    return {'ok': True, "path": str(exe), "dir": str(exe.parent),
            "version": version, "verified": True}


def _sha256(path: pathlib.Path, chunk: int = 1 << 20) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for buf in iter(lambda: fh.read(chunk), b""):
            hasher.update(buf)
    return hasher.hexdigest()


def start_download(ids: list[str] | None = None,
                  records: list[dict[str, typing.Any]] | None = None) -> dict[str, typing.Any]:
    """按清单下载；支持 http(s) 与 file://，边下边校验 sha256（清单里给了才校验）。

    `records` 直接给要下的条目（我们自己模型册的行），`ids` 则查 envfix 的老索引；
    两条入口共用同一套线程、进度与校验逻辑。
    """
    if records:
        picked = [it for it in records if isinstance(it, dict)]
        for it in picked:
            if not (it.get("url") or it.get("urls")):
                raise ValueError(f"{it.get('name') or it.get('target')} 没配下载地址")
    else:
        index = load_index()
        by_id = {str(it.get("id")): it for it in index}
        picked = []
        for i in ids or []:
            it = by_id.get(str(i))
            if it is None:
                raise ValueError(f"清单里没有这个 id：{i}")
            if not it.get("url"):
                raise ValueError(f"{i} 没配 url")
            picked.append(it)
    if not picked:
        raise ValueError("没有要下载的项")

    with _LOCK:
        if STATE["running"]:
            raise ValueError("已经有一个下载/量化在跑")
        STATE.update({"running": True, "kind": "download", "item": "", "done": 0,
                      "total": len(picked), "bytes": 0,
                      "total_bytes": sum(int(it.get("bytes", 0) or 0) for it in picked),
                      "error": "", "log": [], "started": time.time(), "finished": 0.0,
                      "cancel": False})

    root = pathlib.Path(str(settings.load().models_dir or ""))
    if not root.exists():
        raise ValueError(f"模型目录不存在：{root}")

    def work() -> None:
        try:
            got = downloader.fetch_many(
                picked, root,
                on_log=_say,
                on_bytes=lambda n: _bump(n),
                on_item=lambda i, n, name: _set_item(i, n, name),
                on_total=lambda n: _set_total(n),
                cancel=lambda: bool(STATE.get("cancel")),
            )
            if got.get("failed"):
                first = got["failed"][0]
                raise RuntimeError(f"{len(got['failed'])} 项没下成，首个：{first['name']} · {first['error']}")
            _say("全部完成")
        except Exception as err:
            with _LOCK:
                STATE["error"] = f"{type(err).__name__}: {err}"
            _say(f"失败：{err}")
        with _LOCK:
            STATE.update({"running": False, "finished": time.time()})

    threading.Thread(target=work, daemon=True).start()
    return {'ok': True, "started": True, "total": len(picked)}


def _resolve_model_ref(text: str, models_dir: pathlib.Path) -> pathlib.Path:
    """接受完整路径，或只给个文件名（就到模型目录里找）。"""
    raw = str(text or "").strip()
    if raw == "":
        raise ValueError("要给 in（完整路径）或 model（模型目录里的文件名）")
    hit_path = pathlib.Path(raw).expanduser()
    original_abs = hit_path.is_absolute()
    if not original_abs:
        hit_path = models_dir / hit_path
    if hit_path.is_file():
        return hit_path
    if original_abs:
        raise ValueError(f"输入权重不存在：{hit_path}")
    # 只给了文件名时，往模型目录里的子目录找一层层找（depth 3 封顶，别把盘扫穿）
    name = hit_path.name
    base = models_dir
    for root, dirs, files in os.walk(base):
        depth = len(pathlib.Path(root).relative_to(base).parts)
        if depth >= 3:
            dirs[:] = []
        if name in files:
            return pathlib.Path(root) / name
    raise ValueError(f"模型目录里没找到：{name}")


def start_quantize(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """包一层引擎 quantize：fp32/bf16 → int4 / nvfp4。"""
    fmt = str(payload.get("format", "int4"))
    if fmt not in ("int4", "nvfp4"):
        raise ValueError("format 只接受 int4 / nvfp4")
    models_dir = pathlib.Path(str(settings.load().models_dir or ""))
    ref = payload.get("in") or payload.get("model") or ""
    src = _resolve_model_ref(str(ref), models_dir)
    raw_out = str(payload.get("out", "") or "").strip()
    if raw_out != "":
        out = pathlib.Path(raw_out).expanduser()
        if not out.is_absolute():
            out = models_dir / out
    else:
        out = src.with_name(f"{src.stem}-{fmt}.safetensors")
    if not out.parent.exists():
        raise ValueError(f"输出目录不存在：{out.parent}")
    engine = str(settings.load().engine_path or "")
    if not engine or not pathlib.Path(engine).exists():
        raise ValueError("引擎不可用")

    argv = [engine, "quantize", "--in", str(src), "-o", str(out), "--format", fmt,
            "--models", str(models_dir)]
    if payload.get("hadamard"):
        argv += ["--hadamard", str(payload["hadamard"])]
    act = str(payload.get("act_scales", "") or "").strip()
    if act:
        argv += ["--act-scales", act]
    hess = str(payload.get("hessians", "") or "").strip()
    if hess:
        argv += ["--hessians", hess]
    if payload.get("dry_run"):
        return {'ok': True, "started": False, "dry_run": True, "format": fmt,
                "in": str(src), "out": str(out), "argv": argv}
    with _LOCK:
        if STATE["running"]:
            raise ValueError("已经有一个下载/量化在跑")
        STATE.update({"running": True, "kind": "quantize", "item": src.name, "done": 0,
                      "total": 1, "bytes": 0, "total_bytes": src.stat().st_size,
                      "error": "", "log": [], "started": time.time(), "finished": 0.0,
                      "cancel": False})

    def work() -> None:
        _say("开始量化：" + src.name)
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=7200,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            tail = ((proc.stdout or "") + (proc.stderr or "")).splitlines()[-20:]
            for line in tail:
                _say(line.strip())
            if proc.returncode:
                raise RuntimeError(f"退出码 {proc.returncode}")
            if out.exists() is False:
                raise RuntimeError("命令成功但没有产物")
            with _LOCK:
                STATE["done"] = 1
            _say("完成，产物 " + out.name)
        except Exception as err:
            with _LOCK:
                STATE["error"] = f"{type(err).__name__}: {err}"
            _say(f"失败：{err}")
        with _LOCK:
            STATE.update({"running": False, "finished": time.time()})

    threading.Thread(target=work, daemon=True).start()
    return {'ok': True, "started": True, "format": fmt, "in": str(src), "out": str(out)}
