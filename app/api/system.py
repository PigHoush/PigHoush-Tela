"""运行态与系统信息：前端首屏与日志都从这里拿。"""

import json, os, queue as thread_queue, subprocess, typing

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse

from .. import library, settings
from .. import sysmon
from .. import doctorinfo
from .. import modelcat
from .. import modelcatalog
from ..envprobe import build_env, scan_models
from .. import envprobe
from ..jobkit import plan
from ..paths import (APP_LOG, LAST_RUN_LOG, VIDEOS, frames_ok, nearest_legal_frame,
                     snap_frames, snap_window_frames, snap_window_overlap)
from ..state import RUNTIME

router = APIRouter()


def current_settings() -> settings.Settings:
    return settings.load()


def _json_or_none(blob: str) -> typing.Any:
    """把 doctor 吐出来的那段 JSON 解析出来；不是 JSON 就当没有。"""
    got = None
    try:
        got = json.loads(blob)
    except Exception as _fault:
        got = None
    return got


@router.get("/api/status")
def api_status() -> dict[str, typing.Any]:
    s = current_settings()
    public = settings.public_view(s)
    models = scan_models(s.models_dir)
    env = build_env(public, models)
    cat = doctorinfo.catalogs()
    models.update(modelcat.build(models, cat))
    env["doctor"] = modelcat.doctor_block(env, cat)
    models.update(modelcatalog.status_block(s.models_dir, env["doctor"]))
    env["commit_avail_gb"] = (env.get("memory") or {}).get("commit_free_gb") or 0
    report_body = {
        "version": settings.VERSION,
        "config": public,
        "env": env,
        "models": models,
        "task": RUNTIME.snapshot(),
        "video_size_map": plan.size_map(),
        "image_size_map": plan.image_size_map(),
        "counts": {"history": len(library.listing(limit=1)["items"]),
                   "gallery": library.gallery()["count"]},
        # 页面判「AI 按钮能不能点」直接读顶层这两个键，省得每条都翻 config
        "llm_enabled": bool(public.get("llm_enabled")),
        "llm_auto_analyze": bool(public.get("llm_auto_analyze")),
    }
    return report_body


@router.get("/api/models/scan-drive")
def api_models_scan_drive(d: str = "E", depth: int = 4) -> dict[str, typing.Any]:
    """只扫一块盘（体检「整机硬盘」点盘卡走这条），返回带权重的候选目录与槽位明细。"""
    s = current_settings()
    return envprobe.scan_drive(d, s.models_dir, max_depth=max(2, min(depth, 5)))


@router.get("/api/models/scan-all")
def api_models_scan_all(depth: int = 4) -> dict[str, typing.Any]:
    """一盘一趟扫完整机，结果按盘分组（体检「全盘扫」走这条）。"""
    s = current_settings()
    return envprobe.scan_all(s.models_dir, max_depth=max(2, min(depth, 5)))


@router.get("/api/task")
def api_task() -> dict[str, typing.Any]:
    return RUNTIME.snapshot()


@router.post("/api/task/cancel")
def api_cancel() -> dict[str, typing.Any]:
    RUNTIME.cancel()
    return dict(ok=True)


def _tail(path, limit: int = 120) -> list[str]:
    if path.exists() is False:
        return list()
    try:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        lines = raw_text.split("\n")[:-1] if raw_text.endswith("\n") else raw_text.split("\n")
        return lines[-limit:]
    except Exception as _fault:
        return list()


@router.get("/api/logs/full")
def api_logs_full() -> dict[str, typing.Any]:
    lines = _tail(LAST_RUN_LOG) or _tail(APP_LOG)
    return {"lines": lines, "log_file": str(LAST_RUN_LOG if LAST_RUN_LOG.exists() else APP_LOG)}


@router.get("/api/logs/stream")
def api_logs_stream() -> StreamingResponse:
    q: thread_queue.Queue = thread_queue.Queue(maxsize=1000)

    def push(event: dict[str, typing.Any]) -> None:
        try:
            q.put_nowait(event)
        except thread_queue.Full:
            pass

    drop = RUNTIME.subscribe(push)

    def gen():
        try:
            yield "data: " + json.dumps({"type": "hello", "task": RUNTIME.snapshot()},
                                        ensure_ascii=False) + "\n\n"
            while 1:
                try:
                    event = q.get(timeout=15)
                except thread_queue.Empty:
                    yield ": keep-alive\n\n"
                else:
                    yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
        except GeneratorExit:
            drop()
            raise
        except Exception as _fault:
            drop()
            raise

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/api/version-info")
def api_version_info(check_remote: bool = False) -> dict[str, typing.Any]:
    s = current_settings()
    engine_ver = _engine_version(s.engine_path)
    web_ver = str(getattr(settings, "STATIC_VERSION", settings.VERSION))
    local = {
        "studio": settings.VERSION,
        "engine": engine_ver,
        "web": web_ver,
        "date": "",
        # 页面读的名字（与 studio/engine 并存，两套叫法都认）
        "studio_version": settings.VERSION,
        "static_version": web_ver,
        "tela_version": engine_ver,
        "released_at": "",
        "notes": "",
    }
    acc: dict[str, typing.Any] = {
        "checked": bool(check_remote),
        "local": local,
        "remote": None,
        "remote_url": s.remote_version_url or s.update_remote_url,
        "has_update": False,
        "error": str(),
    }
    if not check_remote:
        return acc
    remote_url = (s.remote_version_url or s.update_remote_url or "").strip()
    if not remote_url:
        # 没配自定义地址就直连发布仓库：界面上「检查更新」不填地址也能用
        from .. import updater
        info = updater.remote_info()
        acc["remote_url"] = info.get("source") or updater.ARCHIVE
        acc["remote"] = {"studio_version": info.get("latest") or "",
                         "notes": info.get("notes") or "",
                         "commit_url": info.get("commit_url") or updater.BLOB_PAGE,
                         "sha": info.get("sha") or "",
                         "sha256": info.get("sha256") or "",
                         "size": info.get("size") or 0,
                         "tag": info.get("tag") or "",
                         "published_at": info.get("published_at") or "",
                         "version_source": info.get("version_source") or ""}
        acc["has_update"] = bool(info.get("latest")) and updater.version_key(info["latest"]) > updater.version_key(settings.VERSION)
        if info.get("error") and not info.get("latest"):
            # 多源都失败时原因串会很长（每个源一条），截断保留前两条，避免接口把整屏塞满
            faults = str(info.get("version_faults") or info["error"])
            acc["error"] = f"无法检查：{faults[:160]}"
        return acc
    try:
        from urllib import request as webget
        with webget.urlopen(remote_url, timeout=8) as resp:
            raw = json.loads(resp.read() or b"{}")
        remote_ver = str(raw.get("studio_version") or raw.get("studio") or raw.get("version") or "")
        acc["remote"] = {**raw, "studio_version": remote_ver,
                         "notes": raw.get("notes") or raw.get("note") or "",
                         "commit_url": raw.get("commit_url") or raw.get("url") or ""}
        acc["has_update"] = bool(remote_ver) and remote_ver != settings.VERSION
    except Exception as err:
        acc["error"] = f"无法检查：{type(err).__name__}"
    return acc


def _engine_version(engine_path: str) -> str:
    import pathlib
    if not engine_path or not pathlib.Path(engine_path).exists():
        return "未配置"
    try:
        raw = subprocess.run([engine_path, "--version"], capture_output=True, text=True, timeout=10,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return (raw.strip().splitlines() or ["未知"])[-1]
    except Exception as _fault:
        return "读取失败"


@router.get("/api/stats")
def api_stats() -> dict[str, typing.Any]:
    g = library.gallery()
    return {"count": g["count"], "bytes": g["bytes"],
            "videos": len(g["videos"]), "images": len(g["images"]),
            **sysmon.snapshot(getattr(current_settings(), "gpu_index", 0))}


@router.get("/api/settings")
def api_settings_get() -> dict[str, typing.Any]:
    return settings.public_view(current_settings())


def _check_gpu_device(raw: typing.Any) -> int:
    """运行显卡必须是本机真实存在的序号。

    这里以前谁传什么就存什么：页面顺手写过 99，配置里就一直是 99，
    引擎拿 `--device 99` 去跑，报错信息还跟显卡无关，很难查。
    """
    try:
        dev = int(raw)
    except (TypeError, ValueError):
        raise HTTPException(400, "运行显卡要填序号（整数）")
    if dev < 0:
        raise HTTPException(400, "运行显卡序号不能是负数")
    try:
        gpus = envprobe._gpus()
    except Exception:
        gpus = []
    if gpus and dev >= len(gpus):
        names = "、".join(f"#{g.get('index', i)} {g.get('name', '显卡')}" for i, g in enumerate(gpus))
        raise HTTPException(400, f"没有 {dev} 号显卡，本机只有：{names}")
    return dev


@router.post("/api/settings")
def api_settings_post(patch: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    if not isinstance(patch, dict):
        raise HTTPException(400, "配置必须是 JSON 对象")
    patch = dict(patch)
    # 类型不对的字段一律 400 退回，不静默吞掉 —— 静默吞掉等于让用户以为设置成功了
    try:
        for key in ("gpu_device", "gpu_index"):
            if key in patch:
                fixed = _check_gpu_device(patch[key])
                patch["gpu_device"] = fixed
                patch["gpu_index"] = fixed
        settings.save(patch)
    except ValueError as bad:
        raise HTTPException(400, str(bad)) from None
    return {'ok': True, "config": settings.public_view(current_settings())}


@router.post("/api/plan-windows")
def api_plan_windows(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """分拍规划：页面给「总时长」，也可以直接给总帧数；两种都认。"""
    raw_frames = int(payload.get("frames", 0) or 0)
    seconds = float(payload.get("seconds", 0) or 0)
    window = int(payload.get("window_frames", 0) or 0)
    overlap = int(payload.get("window_overlap", 0) or 0)
    frames = raw_frames if raw_frames > 0 else (snap_frames(seconds) if seconds > 0 else 0)
    if frames <= 0:
        raise HTTPException(400, "总帧数或总时长必须给一个")
    warnings: list[str] = []
    if raw_frames > 0 and not frames_ok(raw_frames):
        legal = nearest_legal_frame(raw_frames)
        warnings.append(f"总帧数 {raw_frames} 不在 17k+5 网格上，按 {legal} 算")
        frames = legal
    if window <= 0:
        window = 209      # 17k+5 里常用的一档，约 8.7 秒；不填时按这个估
    if not frames_ok(window):
        legal = snap_window_frames(window)
        warnings.append(f"单窗帧数 {window} 不在 17k+5 网格上，按 {legal} 算")
        window = legal
    if overlap >= window:
        overlap = snap_window_overlap(window - 17, window)
        warnings.append(f"重叠不能超过单窗，已收到 {overlap} 帧")
    step = max(1, window - overlap)
    count = 1 if frames <= window else (1 + (frames - window + step - 1) // step)
    covered = (count - 1) * step + window
    trim = max(0, covered - frames)
    prompt = str(payload.get("prompt", "") or "")
    beats = len([b for b in prompt.split("||") if b.strip()]) if prompt.strip() else 0
    if beats and beats != count:
        warnings.append(f"提示词分了 {beats} 拍，窗口是 {count} 段，按拍对齐后可能对不上")
    return {
        "ok": True,
        "frames": frames,
        "windows": count,
        "count": count,
        "window_frames": window,
        "window_overlap": overlap,
        "window_seconds": round(window / 24, 2),
        "trim_frames": trim,
        "beats_in_prompt": beats,
        "single_pass": count == 1,
        "warnings": warnings,
    }


@router.post("/api/open-folder")
def api_open_folder(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    import pathlib
    raw = str(payload.get("path", "") or "").strip()
    target = pathlib.Path(raw).expanduser() if raw else VIDEOS   # 没给路径就打开产物目录
    if not target.exists():
        raise HTTPException(404, f"目录不存在：{target}")
    try:
        os.startfile(str(target))  # type: ignore[attr-defined]
        return {'ok': True, "path": str(target)}
    except Exception as err:
        raise HTTPException(500, f"打不开：{err}")


@router.post("/api/open-recycle-bin")
def api_open_recycle_bin() -> dict[str, typing.Any]:
    """打开 Windows 系统回收站。0.15.26 起「生成历史」删除只摘列表记录、不再挪文件，界面已撤掉直达入口；本端点保留给脚本或手动使用。"""
    import subprocess
    import sys as _sys

    if _sys.platform != "win32":
        raise HTTPException(400, "只有 Windows 才有系统回收站")
    try:
        subprocess.Popen(["explorer.exe", "shell:RecycleBinFolder"])
        return {"ok": True}
    except Exception as err:
        raise HTTPException(500, f"打不开回收站：{err}")


@router.post("/api/pick-file")
def api_pick_file(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """服务端弹一个选文件对话框（引擎、ffmpeg 这类单个 exe 用）。"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.wm_attributes("-topmost", True)
        spec = str(payload.get("patterns", "*.exe"))
        chosen = filedialog.askopenfilename(title=str(payload.get("title", "选文件")),
                                           filetypes=[("可执行", spec), ("全部", "*.*")])
        root.destroy()
    except Exception as err:
        raise HTTPException(500, f"弹不出选文件框：{err}")
    if not chosen:
        return {'ok': False, "cancelled": True, "path": ""}
    return {'ok': True, "cancelled": False, "path": chosen.replace("/", "\\")}


@router.post("/api/pick-folder")
def api_pick_folder(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """服务端弹一个选目录对话框（在用户这台机器的桌面上弹）。"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.wm_attributes("-topmost", True)
        chosen = filedialog.askdirectory(title=str(payload.get("title", "选目录")))
        root.destroy()
    except Exception as err:
        raise HTTPException(500, f"弹不出选目录框：{err}")
    if not chosen:
        return {'ok': False, "cancelled": True, "path": ""}
    return {'ok': True, "cancelled": False, "path": chosen.replace("/", "\\")}


@router.get("/api/models")
def api_models() -> dict[str, typing.Any]:
    s = current_settings()
    m = scan_models(s.models_dir)
    slots = m.get("slots", {})
    engine_cat = doctorinfo.catalogs()
    catalog_body = {
        "root": m.get("root", ""),
        "configured": bool(m.get("configured")),
        "engine": engine_cat,
        "main": engine_cat.get("video_models") or (slots.get("diffusion_models") or {}).get("files", []),
        "image_models": engine_cat.get("image_only") or [],
        "swap_models": engine_cat.get("swap_models") or [],
        "upscalers": engine_cat.get("upscalers") or [],
        "lora": engine_cat.get("loras") or (slots.get("loras") or {}).get("files", []),
        "text_encoder": engine_cat.get("text_encoders") or (slots.get("text_encoders") or {}).get("files", []),
        "vae": engine_cat.get("vaes") or (slots.get("vae") or {}).get("files", []),
        "clip_vision": (slots.get("clip_vision") or {}).get("files", []),
        "audio": (slots.get("audio_encoders") or {}).get("files", []),
        "adapters": envprobe_adapters(s.models_dir),
        "refmods": _list_refmods(s.models_dir),
    }
    return catalog_body


@router.get("/api/model-dirs")
def api_model_dirs() -> dict[str, typing.Any]:
    """列本机可关联的模型根：只扫盘符下两层，别做全盘递归。"""
    import pathlib
    s = current_settings()
    current = str(s.models_dir or "")
    acc: list[dict[str, typing.Any]] = []
    seen: set = set()

    def push(root: pathlib.Path) -> None:
        key = str(root).lower()
        if key in seen or not root.is_dir():
            return
        diff = root / "diffusion_models"
        if not diff.is_dir():
            return
        seen.add(key)
        body = [p for p in diff.iterdir() if p.suffix.lower() == ".safetensors"]
        label = root.parent.name or root.name
        if label.lower() == "comfyui" and root.parent.parent.name:
            label = root.parent.parent.name
        acc.append({"path": str(root), "name": label,
                    "main_models": len(body), "current": key == current.lower()})

    if current:
        push(pathlib.Path(current))
    for letter in "DEFGHIJKLMNOPQRSTUVWXY":
        base = pathlib.Path(letter + ":\\")
        if not base.exists():
            continue
        for sub in base.iterdir():
            if not sub.is_dir():
                continue
            for cand in (sub / "models", sub / "ComfyUI" / "models"):
                push(cand)
    return dict(ok=True, items=acc, current=current)


def envprobe_adapters(models_dir: str) -> list[str]:
    """DWD 适配器目录：模型根下的 dowd / dwd / adapters 三个常见写法都认。"""
    import pathlib
    root = pathlib.Path(models_dir) if models_dir else None
    if not root or not root.exists():
        return list()
    acc: list[str] = []
    for name in ("dwd", "dowd", "adapters"):
        d = root / name
        if d.exists():
            acc += [p.name for p in d.iterdir() if p.suffix.lower() in (".safetensors", ".pt", ".bin")]
    return acc


def _list_refmods(models_dir: str) -> list[str]:
    from ..refmod import list_refmods
    return list_refmods(models_dir)


@router.get("/api/env/doctor")
def api_doctor(device: int = -1) -> dict[str, typing.Any]:
    """引擎自带体检：把 doctor 的 JSON 原样转出去，失败也给可读原因。"""
    import pathlib
    s = current_settings()
    engine = str(s.engine_path or "")
    if not engine or not pathlib.Path(engine).exists():
        return {'ok': False, "error": "引擎路径没配或文件不存在", "report": None}
    argv = [engine, "doctor", "--json"]
    if device >= 0:
        argv += ["--device", str(device)]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=60,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as err:
        return {'ok': False, "error": f"跑不起来：{type(err).__name__}", "report": None}
    payload = None
    for chunk in [c for c in (proc.stdout, proc.stderr) if c.strip()]:
        start = chunk.find("{")
        if start >= 0:
            payload = _json_or_none(chunk[start:])
            if payload is not None:
                break
    return {"ok": proc.returncode == 0, "exit_code": proc.returncode,
            "report": payload, "error": "" if payload else (proc.stderr or proc.stdout)[-500:]}
