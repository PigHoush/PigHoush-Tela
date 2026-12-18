"""已有产物超分：两条路。

- fast：ffmpeg 直接放大（lanczos + 可选锐化），几十秒出结果，适合先看构图会不会变。
- engine：交给引擎按原视频重绘一遍（`--canvas <视频>` + 低 denoise + `--upscaler`），
  细节是真的补出来，代价是和重跑一条片子一样的时间。

两条路都走 RUNTIME，所以跑的时候页面上的进度、取消、日志和普通跑片一致。
"""

import shutil, subprocess, time
import pathlib, typing

from . import library, media, settings
from .paths import UPS, ensure_dirs
from .runtime import Runtime

SCALES = (2, 4)


def _stamp() -> str:
    return time.strftime("%m%d_%H%M%S")


def _out_path(src: pathlib.Path, scale: int, tag: str, name: str = "") -> pathlib.Path:
    is_img = src.suffix.lower() in (".png", ".jpg", ".jpeg")
    ext = ".png" if is_img else ".mp4"
    clean = "".join(c for c in str(name or "") if c not in '\\/:*?"<>|').strip()
    if clean:
        if not pathlib.Path(clean).suffix:
            clean += ext
        return UPS / clean
    stem = src.stem[:40]
    return UPS / f"up{scale}x_{tag}_{stem}{ext}"


def plan(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """校验 + 算出目标尺寸与命令；不跑任何东西。"""
    raw = str(payload.get("path") or payload.get("input_path") or "").strip()
    if not raw:
        # 没传源文件时以前会说「只处理视频或单张图片」，看着像格式不支持，其实是压根没给文件
        raise ValueError("先选要超分的源文件（视频或单张图片）")
    src = pathlib.Path(raw).expanduser()
    if not src.exists():
        raise ValueError(f"源文件不存在：{src}")
    if src.suffix.lower() not in (".mp4", ".mov", ".mkv", ".webm", ".png", ".jpg", ".jpeg"):
        raise ValueError("只处理视频或单张图片")
    scale = int(payload.get("scale", 2) or 2)
    if scale not in SCALES:
        raise ValueError(f"倍率只接受 {SCALES}")
    mode = str(payload.get("mode", "") or "")
    if mode == "":
        # 页面传的是“用哪个超分引擎”，没给 mode：给了引擎就走引擎档，否则快速档
        mode = "engine" if str(payload.get("engine", "") or "") in ("relayvsr", "seedvr2", "seedvr2-7b") else "fast"
    if mode not in ("fast", "engine"):
        raise ValueError("mode 只接受 fast / engine")

    info = media.probe(str(src))
    if info.get("ok") is not True:
        raise ValueError(f"探测源文件失败：{info.get('error')}")
    w, h = int(info.get("width") or 0), int(info.get("height") or 0)
    out_w, out_h = w * scale, h * scale

    is_img = src.suffix.lower() in (".png", ".jpg", ".jpeg")
    if is_img and mode == "engine":
        # 单帧没有帧序列可重绘，落到快速档（ffmpeg 放大），不报错
        mode = "fast"

    if mode == "fast":
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg == "":
            raise ValueError("本机没有 ffmpeg，快速超分用不了")
        out = _out_path(src, scale, _stamp(), payload.get("out_name", ""))
        vf = f"scale={out_w}:{out_h}:flags=lanczos"
        sharp = float(payload.get("sharpen", 0) or 0)
        if sharp > 0:
            vf += f",unsharp=5:5:{sharp:.2f}:5:5:0"
        if src.suffix.lower() in (".png", ".jpg", ".jpeg"):
            argv = [ffmpeg, "-y", "-i", str(src), "-vf", vf, "-frames:v", "1", str(out)]
            return {'ok': True, "mode": "fast", "src": str(src), "out": str(out),
                    "from": f"{w}x{h}", "to": f"{out_w}x{out_h}", "scale": scale,
                    "argv": argv, "seconds_expected": "单帧，几秒"}
        argv = [ffmpeg, "-y", "-i", str(src), "-vf", vf,
                "-c:v", "libx264", "-crf", str(int(payload.get("crf", 18) or 18)),
                "-pix_fmt", "yuv420p"]
        argv += ["-c:a", "copy"] if info.get("has_audio") else ["-an"]
        argv += [str(out)]
        return {'ok': True, "mode": "fast", "src": str(src), "out": str(out),
                "from": f"{w}x{h}", "to": f"{out_w}x{out_h}", "scale": scale,
                "argv": argv, "seconds_expected": "按源片时长翻倍以内"}

    # engine：拼一条“按原视频重绘”的 render
    from .jobkit import plan as jobplan
    from . import runner
    frames = int(payload.get("frames", 0) or 0)
    if not frames:
        fps = float(info.get("fps") or 24)
        from .paths import nearest_legal_frame
        frames = nearest_legal_frame(max(22, int(round(float(info.get("duration") or 1) * fps))))
    from .paths import frames_ok
    if not frames_ok(frames):
        raise ValueError(f"帧数必须落在 17k+5 网格上，{frames} 不合法")
    upscaler = str(payload.get("upscaler", "") or "")
    if not upscaler:
        # 页面只选了“哪个引擎”，权重名由这里按目录里的实际文件补上
        from . import doctorinfo
        cands = [str(m) for m in (doctorinfo.catalogs().get("upscalers") or [])]
        want = str(payload.get("engine", "") or "").lower()
        if want:
            hits = [m for m in cands if want in m.lower()]
            if not hits and "seedvr2" in want:
                key = "seedvr2_7b" if "7b" in want else "seedvr2"
                hits = [m for m in cands if key in m.lower().replace("-", "_")]
            if not hits and "relayvsr" in want:
                hits = [m for m in cands if "relayvsr" in m.lower()]
            if not hits:
                # 指定的引擎本机没有对应权重：不能拿别的引擎顶上，出片会完全不是一回事
                raise ValueError(f"本机没有 {want} 的超分权重：先在模型管理里下载，或换一个已装的引擎")
            cands = hits
        if not cands:
            raise ValueError("模型根里没有超分权重：先去模型管理下载 RelayVSR 或 SeedVR2")
        upscaler = cands[0]
    cfg = runner.cfg_dict()
    prompt = str(payload.get("prompt", "") or "保持原视频人物与构图，只提升清晰度和细节")
    req = {"prompt": prompt, "seconds": frames / 24, "mp": "0.5", "steps": 8,
           "size": f"{w}x{h}", "upscaler": upscaler, "upscale_scale": scale,
           "canvas": str(src), "denoise": float(payload.get("denoise", 0.15) or 0.15)}
    norm = jobplan.normalize_video(req, cfg, _known_models())
    eff = norm["effective"]
    if not eff.get("checkpoint"):
        raise ValueError("没挑到主模型：先在设置里指定主模型，超分要它来重绘")
    eff["canvas"] = str(src)
    eff["denoise"] = float(payload.get("denoise", 0.15) or 0.15)
    # 面板上的超分细节都挂到 --upscaler 的尾巴上，这里原样带进 effective
    eff["upscaler_quant"] = str(payload.get("quant") or "")
    eff["upscale_detail"] = payload.get("detail")
    eff["upscale_interval"] = payload.get("interval")
    eff["upscale_color_fix"] = str(payload.get("color_fix") or "")
    eff["upscale_batch"] = payload.get("batch")
    eff["upscale_overlap"] = payload.get("overlap")
    eff["upscale_tile"] = payload.get("tile")
    eff["upscale_tile_overlap"] = payload.get("tile_overlap")
    eff["upscale_noise"] = payload.get("noise")
    eff["upscale_seed"] = payload.get("seed")
    eff["upscale_vae"] = str(payload.get("vae") or "")
    # latent 域超分：整段交给引擎内部放大，出片尺寸由引擎按修正项给（实验入口，不与 fast 档混用）
    eff["latent_upscaler"] = str(payload.get("latent") or "")
    out = _out_path(src, scale, _stamp(), payload.get("out_name", ""))
    argv = _engine_argv(eff, cfg, "<提示词文件>", str(out))
    return {'ok': True, "mode": "engine", "src": str(src), "out": str(out),
            "from": f"{w}x{h}", "to": f"{out_w}x{out_h}", "scale": scale,
            "effective": eff, "conflicts": norm["conflicts"],
            "frames": frames, "argv": argv}


def _engine_argv(eff: dict[str, typing.Any], cfg: dict[str, typing.Any], prompt_file: str, out: str) -> list[str]:
    from .jobkit import plan as jobplan
    # canvas / denoise 已经在 effective 里，build_argv 会自己拼，别再追加一遍
    return jobplan.build_argv(eff, cfg, prompt_file, out)


def submit(payload: dict[str, typing.Any], runtime: Runtime) -> dict[str, typing.Any]:
    """真正提交：fast 直接起 ffmpeg，engine 起引擎。返回 {title,out,argv}。"""
    ensure_dirs()
    p = plan(payload)
    src = pathlib.Path(p["src"])
    out = pathlib.Path(p["out"])
    title = f"超分 {p['scale']}x · {p['from']} → {p['to']} · {src.name[:24]}"

    if p["mode"] == "fast":
        kind = "image" if src.suffix.lower() in (".png", ".jpg", ".jpeg") else "video"
        def done(final: dict[str, typing.Any]) -> None:
            if out.exists():
                library.add(kind=kind, title=title, params={"upscale": p["scale"], "src": str(src)},
                            out_path=str(out), out_name=out.name,
                            elapsed=float(final.get("elapsed") or 0),
                            error=str(final.get("last_error") or ""), ui=payload)
                runtime.mark_result({"kind": kind, "name": out.name,
                                     "url": f"/media/upscaled/{out.name}", "output": out.name})
        runtime.start("upscale", title, p["argv"], cwd=str(src.parent), on_done=done)
        return {'ok': True, "queued": False, "mode": "fast", "title": title,
                "out_name": out.name, "from": p["from"], "to": p["to"]}

    # engine：要写提示词文件，再拼完整命令
    from .jobkit import launcher
    cfg = _cfg()
    prepared = launcher.prepare_video(p["effective"], cfg)
    # 产物名换成超分目录里的名字，避免和历史里普通跑片混在一起
    argv = _engine_argv(p["effective"], cfg, prepared["prompt_file"], str(out))

    def done_engine(final: dict[str, typing.Any]) -> None:
        if out.exists():
            library.add(kind="video", title=title,
                        params={"upscale": p["scale"], "src": str(src), "mode": "engine"},
                        out_path=str(out), out_name=out.name,
                        elapsed=float(final.get("elapsed") or 0),
                        error=str(final.get("last_error") or ""), ui=payload)
            runtime.mark_result({"kind": "video", "name": out.name,
                                 "url": f"/media/upscaled/{out.name}", "output": out.name})

    runtime.start("upscale", title, argv, cwd=str(pathlib.Path(argv[0]).parent), on_done=done_engine)
    return {'ok': True, "queued": False, "mode": "engine", "title": title,
            "out_name": out.name, "from": p["from"], "to": p["to"],
            "frames": p["frames"]}


def _cfg() -> dict[str, typing.Any]:
    from . import runner
    return runner.cfg_dict()


def _known_models() -> list[str]:
    """主模型候选：优先引擎自述的视频底座，退回扫目录。"""
    from . import doctorinfo, settings
    from .envprobe import scan_models
    cat = doctorinfo.catalogs()
    if cat.get("ok"):
        return list(cat.get("video_models") or [])
    return list(scan_models(str(settings.load().models_dir or "")).get("main_candidates") or [])
