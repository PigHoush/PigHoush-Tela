"""引擎自述（`tela doctor --json`）的读取与缓存。

相比扫目录，doctor 给的是“能不能用”的事实：每个权重的 family / format /
capabilities（audio/image/video）以及 upscaler 标记。Studio 所有“有哪些模型可
选”的问题都优先问它，问不到才退回扫目录。
"""

import json, subprocess, threading, time
import pathlib, typing

from . import settings

_TTL = 30.0
_CACHE: dict[str, typing.Any] = {"at": 0.0, "engine": "", "models": "", "report": None, "error": ""}
_LOCK = threading.Lock()


def _run_doctor(engine: str, models_dir: str = "") -> dict[str, typing.Any]:
    """跑 `tela doctor --json`，并把 Studio 当前的模型目录显式交过去。

    不带 `--models` 时引擎只认它自己记下的目录（roots.source = "tela"）。
    别人的机器上引擎从没配过，于是 checkpoints 为空——模型下拉全空，
    而 Studio 自己扫目录扫得好好的，界面上就是「扫描完成但下拉没有」。
    """
    argv = [engine, "doctor", "--json"]
    if models_dir and pathlib.Path(models_dir).is_dir():
        argv += ["--models", models_dir]
    proc = subprocess.run(argv, capture_output=True, text=True,
                          timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for chunk in (proc.stdout, proc.stderr):
        start = chunk.find("{")
        if start >= 0:
            try:
                return json.loads(chunk[start:])
            except Exception as _fault:
                pass
    raise RuntimeError(f"doctor 没吐 JSON（退出码 {proc.returncode}）")


def report(force: bool = False) -> dict[str, typing.Any]:
    """返回 {ok, report, error}；同一份「引擎 + 模型目录」30 秒内复用上次结果。"""
    s = settings.load()
    engine = str(s.engine_path or "")
    models = str(s.models_dir or "")
    with _LOCK:
        fresh = (not force and _CACHE["report"] is not None
                 and time.time() - _CACHE["at"] < _TTL
                 and _CACHE["engine"] == engine and _CACHE["models"] == models)
        if fresh:
            return {"ok": _CACHE["report"] is not None, "report": _CACHE["report"],
                    "error": _CACHE["error"]}
        _CACHE.update({"engine": engine, "models": models, "at": time.time()})
        if not engine or not pathlib.Path(engine).exists():
            _CACHE.update({"report": None, "error": "引擎路径没配或文件不存在"})
            return {'ok': False, "report": None, "error": _CACHE["error"]}
        try:
            rep = _run_doctor(engine, models)
        except Exception as err:
            _CACHE.update({"report": None, "error": f"{type(err).__name__}: {err}"})
            return {'ok': False, "report": None, "error": _CACHE["error"]}
        _CACHE.update({"report": rep, "error": ""})
        return {'ok': True, "report": rep, "error": ""}


def invalidate() -> None:
    """模型目录刚变过就丢掉缓存，下一次 /api/status 立刻按新目录问引擎。"""
    with _LOCK:
        _CACHE.update({"at": 0.0, "report": None, "error": "", "models": ""})


def _caps(item: dict[str, typing.Any]) -> set[str]:
    c = item.get("capabilities") or {}
    if isinstance(c, dict):
        return {k for k, v in c.items() if v}
    return set(())


def catalogs() -> dict[str, typing.Any]:
    """把 doctor 的报告整理成前端要的四张清单；拿不到就明确说拿不到。"""
    got = report()
    rep = got["report"]
    if not rep:
        return {'ok': False, "error": got["error"], "checkpoints": [], "loras": [],
                "text_encoders": [], "vaes": [], "upscalers": [], "image_only": [],
                "swap_models": [], "gpu": None, "media": None}
    models = rep.get("models") or {}
    ckpts = models.get("checkpoints") or []
    upscalers = [c["name"] for c in ckpts if c.get("upscaler")]
    swap_models = [c["name"] for c in ckpts if "swap" in str(c.get("name", "")).lower()]
    image_only = [c["name"] for c in ckpts if _caps(c) == {"image"}]
    video_capable = [c["name"] for c in ckpts if "video" in _caps(c) and not c.get("upscaler")]
    payload: dict[str, typing.Any] = {
        'ok': True,
        "error": str(),
        "checkpoints": [{"name": c.get("name"), "family": c.get("family"),
                         "format": c.get("format"), "bytes": c.get("bytes"),
                         "caps": sorted(_caps(c)), "upscaler": bool(c.get("upscaler"))}
                        for c in ckpts],
        "video_models": video_capable,
        "image_only": image_only,
        "swap_models": swap_models,
        "upscalers": upscalers,
        "loras": models.get("loras") or [],
        "text_encoders": models.get("text_encoders") or [],
        "vaes": models.get("vaes") or [],
        "gpu": rep.get("gpu"),
        "media": rep.get("media"),
        "version": rep.get("version"),
    }
    return payload
