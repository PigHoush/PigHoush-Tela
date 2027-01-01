"""环境体检与修复：只做“查清楚 + 能验证的小动作”，大件下载走可编辑清单。

原则：
- 不猜路径、不猜大小，所有下载项都写在 `data/models_index.json`，用户可自己改。
- 每个动作先给计划（dry），确认后才执行；执行结果带“验证过没有”。
- 下载/量化都在后台线程，状态可查，同一时间只跑一个。
"""

import hashlib, json, os, shutil, subprocess, threading, time
import pathlib, typing

from . import doctorinfo, settings, downloader
from .atomicio import write_json
from .paths import DATA, ROOT

INDEX_FILE = DATA / "models_index.json"
_LOCK = threading.Lock()
STATE: dict[str, typing.Any] = {"running": False, "kind": "", "item": "", "done": 0, "total": 0,
                         "bytes": 0, "total_bytes": 0, "error": "", "log": [],
                         "failed": [],
                         "started": 0.0, "finished": 0.0, "cancel": False}


def status() -> dict[str, typing.Any]:
    with _LOCK:
        return {**STATE, "log": list(STATE["log"]),
                "failed": [dict(x) for x in (STATE.get("failed") or [])]}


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
        if running:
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


def _cublas_dirs() -> list[pathlib.Path]:
    """本机上可能已经有 cublas 的地方：torch 的 lib、CUDA 工具包、运行库目录。"""
    cands: list[pathlib.Path] = []
    cands.append(ROOT / "runtime" / "python" / "Lib" / "site-packages" / "torch" / "lib")
    cands.append(ROOT / ".venv" / "Lib" / "site-packages" / "torch" / "lib")
    for env in ("CUDA_PATH", "CUDA_HOME"):
        raw = os.environ.get(env, "")
        if raw:
            cands.append(pathlib.Path(raw) / "bin")
    for base in (pathlib.Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA"),
                 pathlib.Path(r"C:\Program Files\NVIDIA Corporation\CUDA")):
        if base.is_dir():
            cands.extend(sorted(base.glob("v*\\bin"), reverse=True))
    return [d for d in cands if d.is_dir()]


def find_cublas(names: tuple[str, ...] = ("cublasLt64_*.dll", "cublas64_*.dll")) -> pathlib.Path | None:
    """找一份现成的 cublas dll；找到就能直接拷进引擎目录，不用教人手工翻路径。"""
    for d in _cublas_dirs():
        for pat in names:
            hit = sorted(d.glob(pat))
            if hit:
                return hit[0]
    return None


def copy_cublas(dst_dir: pathlib.Path) -> list[str]:
    """把同目录的 cublas 家族 dll 复制到目标目录（只拷 dll，不动别的）。"""
    src_dir = find_cublas()
    if src_dir is None:
        return []
    dst_dir = pathlib.Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for pat in ("cublasLt64_*.dll", "cublas64_*.dll"):
        for src in sorted(src_dir.parent.glob(pat)):
            target = dst_dir / src.name
            if target.exists() and target.stat().st_size == src.stat().st_size:
                continue
            shutil.copy2(src, target)
            copied.append(src.name)
    return copied


def plan() -> dict[str, typing.Any]:
    """体检报告 → 待办清单。每项都写清“为什么缺、怎么补、能不能自动补”。"""
    s = settings.load()
    cat = doctorinfo.catalogs()
    rep = doctorinfo.report()
    todo: list[dict[str, typing.Any]] = []

    # 显卡与驱动：引擎是 CUDA 13.4 构建，驱动低于 580 连 doctor 都起不来。
    # 这条只能人装，界面只负责说清楚差在哪一档。
    from . import envprobe  # 局部导入：envprobe 依赖多，避免模块级循环
    gpus = envprobe._gpus()
    if not gpus:
        todo.append({"code": "E_GPU", "level": "error", "title": "没检测到 NVIDIA 显卡",
                     "title_en": "No NVIDIA GPU detected",
                     "detail": "nvidia-smi 没返回设备",
                     "detail_en": "nvidia-smi returned no device",
                     "fix": "确认是 NVIDIA 卡、驱动装好，命令行能跑 nvidia-smi 再回来",
                     "fix_en": "Confirm it is an NVIDIA card with a driver installed, "
                               "and that nvidia-smi runs in a terminal", "auto": False})
    else:
        first = gpus[0]
        drv = str(first.get("driver") or "")
        major = int(drv.split(".")[0]) if drv.split(".")[0].isdigit() else 0
        # envprobe._gpus() reports "vram_total_mb"; "memory_total" does not exist (#6).
        vram_mb = first.get("vram_total_mb") or 0
        vram = f" {round(vram_mb / 1024)}G" if vram_mb else ""
        name = f"{first.get('name', 'NVIDIA')}{vram}".strip()
        if major and major < 580:
            todo.append({"code": "E_DRIVER", "level": "error", "title": f"驱动 {drv} 太旧（要 580+）",
                         "title_en": f"Driver {drv} too old (580+ required)",
                         "detail": name,
                         "fix": "去 nvidia.com 驱动页装 580 以上版本，装完重启再开",
                         "fix_en": "Install a 580+ driver from the nvidia.com driver page, "
                                   "then reboot and reopen", "auto": False})
        else:
            todo.append({"code": "OK_DRIVER", "level": "ok", "title": "驱动 " + (drv or "版本未读到"),
                         "title_en": "Driver " + (drv or "version unread"),
                         "detail": name, "fix": "", "auto": True})

    engine = pathlib.Path(str(s.engine_path or ""))
    if not engine.exists():
        todo.append({"code": "E_ENGINE", "level": "error", "title": "引擎不存在",
                     "title_en": "Engine not found",
                     "detail": str(engine),
                     "fix": "把 tela.exe 及其 dll 放进 engine\\（要 0.5.2x cu134 版，"
                            "下载页 github.com/sfumato-ai/tela/releases）",
                     "fix_en": "Put tela.exe and its dlls into engine\\ (needs the 0.5.2x cu134 build, "
                               "from github.com/sfumato-ai/tela/releases)", "auto": False})
    else:
        todo.append({"code": "OK_ENGINE", "level": "ok", "title": "引擎在",
                     "title_en": "Engine present",
                     "detail": str(engine), "fix": "", "auto": True})

    # ffmpeg：与顶栏状态（envprobe.build_env → _find_ffmpeg）共用同一套口径。
    # 之前这里只查 PATH，用户把 ffmpeg.exe 放在引擎目录时顶栏仍报「缺 ffmpeg」，
    # 而这里说「可用 / 已补齐」，两边打架就成了死循环。
    engine_root = str(engine.parent) if engine.exists() else ""
    ffmpeg = envprobe._find_ffmpeg(str(s.ffmpeg_dir or ""), engine_root)
    if ffmpeg == "":
        bundled = pathlib.Path(engine_root) / "ffmpeg.exe" if engine_root else None
        auto = bool(bundled and bundled.exists())
        todo.append({"code": "E_FFMPEG", "level": "error", "title": "找不到 ffmpeg",
                     "title_en": "ffmpeg not found",
                     "detail": "超分、抽末帧、合并都要它",
                     "detail_en": "Upscaling, last-frame grab and merging all need it",
                     "fix": ("指定 ffmpeg.exe 路径，或放到引擎同目录（现在就能自动指向 %s）" % bundled)
                            if auto else "指定 ffmpeg.exe 路径（解压目录里 bin\\ffmpeg.exe 也行），或放进引擎目录",
                     "fix_en": ("Point to ffmpeg.exe, or drop it next to the engine "
                                "(it can auto-point to %s right now)" % bundled)
                               if auto else "Point to ffmpeg.exe (bin\\ffmpeg.exe in an unpacked build works too), "
                                            "or drop it into the engine folder",
                     "auto": auto,
                     "hint": str(bundled) if auto else ""})
    else:
        todo.append({"code": "OK_FFMPEG", "level": "ok", "title": "ffmpeg 可用",
                     "title_en": "ffmpeg available",
                     "detail": ffmpeg, "fix": "", "auto": True})

    if engine.exists() and os.name == "nt":
        dlls = sorted(p.name for p in engine.parent.glob("*cublas*"))
        if not dlls:
            found = find_cublas()
            todo.append({"code": "E_CUBLAS", "level": "warn", "title": "引擎目录没看到 cublas",
                         "title_en": "No cublas in the engine folder",
                         "detail": str(engine.parent),
                         "fix": ("本机 %s\\ 里有，点一下就能拷过来" % found.parent.name) if found
                                else "装 CUDA 运行库，或从 torch 的 lib 目录拷 cublas64_*.dll 过来",
                         "fix_en": ("Found on this machine in %s\\, one click copies it over"
                                    % found.parent.name) if found
                                   else "Install the CUDA runtime, or copy cublas64_*.dll out of the torch lib folder",
                         "auto": bool(found), "hint": str(found) if found else ""})
        else:
            todo.append({"code": "OK_CUBLAS", "level": "ok", "title": "cublas 在",
                         "title_en": "cublas present",
                         "detail": ", ".join(dlls[:4]), "fix": "", "auto": True})

    # VC++ 运行库：引擎只带 av*.dll，msvcp140 / vcruntime140 靠系统提供
    if os.name == "nt":
        sys32 = pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        lack = [n for n in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
                if not (sys32 / n).exists()]
        if lack:
            todo.append({"code": "E_VCRUNTIME", "level": "error", "title": "缺 VC++ 运行库",
                         "title_en": "VC++ runtime missing",
                         "detail": "、".join(lack),
                         "fix": "装「VC++ 2015-2022 x64 运行库」（vc_redist.x64.exe）后重启",
                         "fix_en": "Install the VC++ 2015-2022 x64 runtime (vc_redist.x64.exe), then reboot",
                         "auto": False})
        else:
            todo.append({"code": "OK_VCRUNTIME", "level": "ok", "title": "VC++ 运行库在",
                         "title_en": "VC++ runtime present",
                         "detail": "msvcp140 / vcruntime140", "fix": "", "auto": True})

    missing_models = [x for x in (cat.get("checkpoints") or []) if not x.get("bytes")]
    if rep.get("report") is None:
        todo.append({"code": "E_DOCTOR", "level": "error", "title": "引擎体检失败",
                     "title_en": "Engine self-check failed",
                     "detail": rep.get("error", ""), "fix": "先确认引擎能跑起来",
                     "fix_en": "First make sure the engine can actually start", "auto": False})
    elif not (cat.get("checkpoints") or []):
        # 引擎跑起来了却一个主模型都没报：模型下拉会是空的，而目录可能明明有文件。
        # 把这条单列出来，别让用户以为是「扫描失败」。
        todo.append({"code": "E_MODEL_NONE", "level": "warn", "title": "引擎没认到任何主模型",
                     "title_en": "Engine recognised no main model",
                     "detail": f"模型目录：{s.models_dir or '（没配）'}",
                     "detail_en": f"Weights folder: {s.models_dir or '(not set)'}",
                     "fix": "点「关联并扫描」把目录认下来；或确认 diffusion_models\\ 下有 .safetensors 权重",
                     "fix_en": "Hit “Link & scan” to register the folder; or check that diffusion_models\\ "
                               "holds .safetensors weights",
                     "auto": False})
    elif missing_models:
        names = [str(x.get("name") or "?") for x in missing_models]
        more = f" 等 {len(names)} 个" if len(names) > 3 else ""
        todo.append({"code": "E_MODEL", "level": "warn", "title": "有权重读不到",
                     "title_en": "Some weights cannot be read",
                     "detail": "、".join(names[:3]) + more,
                     "fix": "去「模型体检」按清单下载（会先让你确认）",
                     "fix_en": "Open Model check and download from the list (it asks for confirmation first)",
                     "auto": True})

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
    """把 ffmpeg 路径记进配置，并当场跑一次 -version 验证。

    允许直接给解压出来的目录：目录里没有就往下翻 bin\\；找不到就明说，
    不要静默记一个空路径（那正是「点补齐说好了、顶上还报缺」的来源。
    """
    raw = str(payload.get("path", "") or "").strip().strip('"')
    if raw == "":
        raise ValueError("要给 ffmpeg.exe 的完整路径，或装 ffmpeg 的那个目录")
    exe = pathlib.Path(raw).expanduser()
    if exe.is_dir():
        hit = ""
        for cand in (exe / "ffmpeg.exe", exe / "ffmpeg",
                     exe / "bin" / "ffmpeg.exe", exe / "bin" / "ffmpeg"):
            if cand.is_file():
                hit = str(cand)
                break
        if not hit:
            raise ValueError(f"这个目录里没找到 ffmpeg.exe（也没 bin\\ffmpeg.exe）：{exe}")
        exe = pathlib.Path(hit)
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
                      "error": "", "log": [], "failed": [],
                      "started": time.time(), "finished": 0.0,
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
            if STATE.get("cancel"):
                _say("已取消")
            elif got.get("failed"):
                with _LOCK:
                    STATE["failed"] = [dict(x) for x in got["failed"]]
                first = got["failed"][0]
                raise RuntimeError(f"{len(got['failed'])} 项没下成，首个：{first['name']} · {first['error']}")
            else:
                _say("全部完成")
        except Exception as err:
            if STATE.get("cancel"):
                _say("已取消")
            else:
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
