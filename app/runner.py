"""跑片的公共入口：直接跑、入队、队列消费都走这里，保证三条路一致。"""

import pathlib
import random, threading, time
from dataclasses import asdict
import typing

from . import library, media, settings
from .envprobe import scan_models
from .jobkit import launcher, plan, uiadapter
from .queueing import Queue
from .runtime import Busy, Runtime


def batch_spec(req: dict[str, typing.Any]) -> tuple[int, str]:
    """连跑条数与种子策略：repeat=1 就是普通单跑。

    页面那层发的是 batch_count / batch_seed_mode，且「同种子重复」在界面上叫 same，
    这里一并收口，避免同一个意思两种写法各自漂移。
    """
    try:
        n = int(req.get("repeat") or req.get("batch_count") or 1)
    except (TypeError, ValueError) as _bad:
        n = 1
    n = max(1, min(20, n))
    mode = str(req.get("seed_mode") or req.get("batch_seed_mode") or "increment").strip().lower()
    mode = {"same": "fixed"}.get(mode, mode)
    if mode not in ("increment", "random", "fixed"):
        mode = "increment"
    return n, mode


def seed_for(base: typing.Any, index: int, mode: str) -> int:
    """第 index 条（从 0 起）用哪个种子；-1 表示交给引擎自己抽。"""
    try:
        seed = int(base)
    except (TypeError, ValueError) as _bad:
        seed = -1
    if mode == "fixed":
        return seed
    if mode == "random":
        return seed if index == 0 else random.randint(1, 2 ** 31 - 1)
    if seed < 0:
        return int(-1)
    return seed + index


def cfg_dict() -> dict[str, typing.Any]:
    s = settings.load()
    d = asdict(s)
    d["engine_path"] = s.engine_path
    return dict(d)


def canonical(req: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """页面参数先过一层翻译：task 定模块，界面语汇翻成引擎请求。"""
    body = dict(req or {})
    task = str(body.pop("_task", "") or body.get("mode") or "video")
    body["_cfg"] = cfg_dict()
    return uiadapter.to_request(task, body)


def prepare(req: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """归一化 + 校验；不合格直接抛 ValueError（api 层转 400）。"""
    cfg = cfg_dict()
    s = settings.load()
    if not s.models_dir:
        raise ValueError("还没配置模型目录，先在设置里指到模型根目录")
    models = scan_models(s.models_dir)
    norm = plan.normalize_video(canonical(req), cfg, models.get("main_candidates", []))
    if not norm["ok"]:
        msgs = [c["message"] for c in norm["conflicts"] if c["level"] == "error"]
        raise ValueError("；".join(msgs) or "参数不合法")
    return norm


def _out_url(kind: str, out_name: str) -> str:
    """产物在页面上的访问地址（/media 挂的是 outputs）。"""
    sub = "images" if str(kind) == "image" else "videos"
    return f"/media/{sub}/{out_name}" if out_name else ""


def _actual(out_path: str, kind: str) -> dict[str, typing.Any]:
    """回读产物：引擎会按自己的节奏补帧，请求的帧数不等于成片帧数，界面上得说实话。"""
    if not out_path:
        return {}
    try:
        got = media.probe(out_path)
    except Exception:
        return {}
    if not got.get("ok"):
        return {}
    if kind == "image":
        # 生图没有帧数概念，只回读真实像素尺寸，界面照实说
        return {"width": int(got.get("width") or 0), "height": int(got.get("height") or 0)}
    frames = int(got.get("frames") or 0)
    seconds = float(got.get("duration") or 0)
    if not frames and seconds:
        frames = int(round(seconds * float(got.get("fps") or 0)))
    return {"frames": frames, "seconds": round(seconds, 3),
            "width": int(got.get("width") or 0), "height": int(got.get("height") or 0),
            "has_audio": bool(got.get("has_audio")), "fps": float(got.get("fps") or 0)}


def _record(final: dict[str, typing.Any], effective: dict[str, typing.Any], out_name: str,
            out_path: str, kind: str = "video", ui: dict[str, typing.Any] | None = None) -> None:
    if final.get("cancelled"):
        # 手动取消：半截产物已被清掉，再写一条历史只会是一个打不开的空壳。
        # 失败（last_error 非空）照常记，那是给人自查用的。
        return
    library.add(
        kind=kind,
        title=str(final.get("title") or ""),
        params=effective,
        out_path=out_path,
        out_name=out_name,
        elapsed=float(final.get("elapsed") or 0),
        error=str(final.get("last_error") or ""),
        ui=ui,
        orig=str(effective.get("guide_video") or "") if str(kind) == "swap" else "",
        actual=_actual(out_path, kind) if not str(final.get("last_error") or "") else {},
    )


def _mark(runtime: Runtime, final: dict[str, typing.Any], kind: str, out_name: str) -> None:
    """把产物补进任务快照，页面才能在完成时自动切到成片。"""
    if not out_name or final.get("cancelled") or final.get("last_error") or not final.get("last_result"):
        return
    runtime.mark_result({"kind": kind, "name": out_name, "url": _out_url(kind, out_name),
                         "output": out_name})


def _apply_safe_crop(final: dict[str, typing.Any], effective: dict[str, typing.Any],
                     out_name: str, out_file: str) -> tuple[str, str]:
    """成片后处理：按底部安全区处理模型自烧的字幕（known-issues #14）。

    只改交付文件，不动引擎命令；crop=裁掉底部 pct%，bar=底部遮黑（保留构图）。
    处理失败就原片交付，并把原因挂进 notes 让人看得见。
    """
    try:
        pct = float(effective.get("safe_crop_pct") or 0)
    except (TypeError, ValueError):
        pct = 0.0
    if pct <= 0 or final.get("cancelled") or final.get("last_error") or not final.get("last_result"):
        return out_name, out_file
    src = pathlib.Path(str(out_file or ""))
    if not src.is_file():
        return out_name, out_file
    mode = media.safe_mode(effective.get("safe_crop_mode"))
    dst = src.with_name(f"{src.stem}_safe{src.suffix}")
    try:
        media.crop_bottom(src, dst, pct, crf=int(effective.get("crf") or 16), mode=mode)
    except Exception as err:  # noqa: BLE001 — 后处理失败不能把整条片子判死
        effective.setdefault("notes", []).append(
            f"底部安全区处理没做成（{mode} {pct:g}%），已按原片交付：{err}")
        return out_name, out_file
    return dst.name, str(dst)


def submit_video(req: dict[str, typing.Any], runtime: Runtime) -> dict[str, typing.Any]:
    norm = prepare(req)
    effective = norm["effective"]
    cfg = cfg_dict()
    repeat, seed_mode = batch_spec(req)
    prepared = launcher.prepare_video(effective, cfg, "" if repeat == 1 else "_01")

    def done(final: dict[str, typing.Any]) -> None:
        out_name, out_file = _apply_safe_crop(final, effective, prepared["out_name"],
                                              prepared["out_file"])
        _record(final, effective, out_name, out_file, prepared.get("kind", "video"), ui=req)
        _mark(runtime, final, prepared.get("kind", "video"), out_name)

    try:
        launcher.run_video(effective, cfg, runtime, on_done=done, prepared=prepared)
    except Busy as busy:
        raise busy

    queued = []
    if repeat > 1:
        from .state import QUEUE
        queued = _enqueue_batch(effective, cfg, repeat, seed_mode, QUEUE, skip_first=True, ui=req)
    return {'ok': True, "queued": False, "title": prepared["title"],
            "out_name": prepared["out_name"], "out_path": prepared["out_file"],
            "argv": ["见 /api/logs/full 的 [CMD] 行"],
            "effective": effective, "conflicts": norm["conflicts"],
            "notes": effective.get("notes") or [],
            "batch_total": repeat, "batch_queued": queued}


def _enqueue_batch(effective: dict[str, typing.Any], cfg: dict[str, typing.Any], repeat: int,
                   seed_mode: str, queue: Queue, skip_first: bool = False,
                   ui: dict[str, typing.Any] | None = None) -> list[str]:
    """把第 2..N 条排进队列（第 1 条由调用方直接跑）。"""
    queued_jobs: list[str] = []
    base_seed = effective.get("seed", -1)
    for i in range(1 if skip_first else 0, repeat):
        eff = dict(effective)
        eff["seed"] = seed_for(base_seed, i, seed_mode)
        prepared = launcher.prepare_video(eff, cfg, f"_{i + 1:02d}")
        one_ui = dict(ui or {})
        one_ui["seed"] = eff["seed"]
        item = queue.add(prepared.get("kind", "video"), prepared["title"] + f"（第 {i + 1}/{repeat} 条）", {
            "effective": eff,
            "ui_params": one_ui,
            "out_name": prepared["out_name"],
            "out_path": prepared["out_file"],
            "prompt_file": prepared["prompt_file"],
            "kind": prepared.get("kind", "video"),
        })
        queued_jobs.append(item["id"])
    return queued_jobs


def _note_prompt(kind: str, text: str) -> None:
    """入队成功就把这段提示词记进「提示词」页签的「本次会话」栏。

    任务中心的提示词页签靠这里攒数据；记录失败只影响那一栏，不能拖累入队，
    所以整段吞异常。正文完全相同的旧条目由 store.prompt_add 自己合并，不重复堆。
    """
    text = (text or "").strip()
    if not text:
        return
    try:
        from . import store
        store.prompt_add("temp", text, "", kind)
    except Exception:
        pass


def enqueue_video(req: dict[str, typing.Any], queue: Queue) -> dict[str, typing.Any]:
    norm = prepare(req)
    effective = norm["effective"]
    cfg = cfg_dict()
    repeat, seed_mode = batch_spec(req)
    prepared = launcher.prepare_video(effective, cfg, "" if repeat == 1 else "_01")
    item = queue.add(prepared.get("kind", "video"), prepared["title"], {
        "effective": effective,
        "ui_params": dict(req),
        "out_name": prepared["out_name"],
        "out_path": prepared["out_file"],
        "prompt_file": prepared["prompt_file"],
        "kind": prepared.get("kind", "video"),
    })
    more = _enqueue_batch(effective, cfg, repeat, seed_mode, queue, skip_first=True, ui=req) if repeat > 1 else []
    _note_prompt(prepared.get("kind", "video"), effective.get("prompt") or "")
    return {'ok': True, "queued": True, "title": prepared["title"], "queue_id": item["id"],
            "effective": effective, "conflicts": norm["conflicts"],
            "notes": effective.get("notes") or [],
            "batch_total": repeat, "batch_ids": [item["id"], *more]}


def drain_once(queue: Queue, runtime: Runtime) -> bool:
    """取一个待跑项并启动；返回是否真的启动了。"""
    if runtime.snapshot()["running"]:
        return bool()
    item = queue.take_next(is_idle=True)
    if not item:
        return bool()
    payload = item["params"]
    effective = payload["effective"]
    cfg = cfg_dict()

    def done(final: dict[str, typing.Any]) -> None:
        queue.finish_active(bool(final.get("last_result")))
        out_name, out_file = _apply_safe_crop(final, effective, payload.get("out_name", ""),
                                              payload.get("out_path", ""))
        _record(final, effective, out_name, out_file,
                payload.get("kind", "video"), ui=payload.get("ui_params") or {})
        _mark(runtime, final, payload.get("kind", "video"), out_name)

    try:
        # 入队时已经把产物名/提示词文件定死了，这里必须沿用
        # 否则重新取名会换掉时间戳，成片落在新名字上、历史却指向旧名字（打不开）
        launcher.run_video(effective, cfg, runtime, on_done=done, prepared={
            "prompt_file": payload.get("prompt_file") or "",
            "out_file": payload.get("out_path") or "",
            "out_name": payload.get("out_name") or "",
            "title": item.get("title") or "",
            "kind": payload.get("kind", "video"),
        })
    except Busy:
        return bool()
    return bool(1)


def record_interrupted(queue: Queue) -> list[str]:
    """上次进程退出时还在跑的那条，补一条「被中断」历史，免得它凭空消失。

    不自动重排：引擎可能已经把文件写到一半，重跑会撞同名产物；这里只把事实记下来，
    要不要再跑一次由用户在任务中心点「重跑」。
    """
    titles: list[str] = []
    for item in queue.take_interrupted():
        payload = item.get("params") or {}
        effective = payload.get("effective") or {}
        final = {"title": str(item.get("title") or ""), "elapsed": float(item.get("elapsed_sec") or 0),
                 "last_error": "服务重启：这条跑到一半就断了", "last_result": None}
        try:
            _record(final, effective, str(payload.get("out_name") or ""),
                    str(payload.get("out_path") or ""), str(payload.get("kind") or "video"),
                    ui=payload.get("ui_params") or {})
        except Exception as _fault:
            continue
        titles.append(final["title"])
    return titles


def start_queue_worker(queue: Queue, runtime: Runtime, interval: float = 0.6) -> threading.Thread:
    def loop() -> None:
        while threading.main_thread().is_alive():
            try:
                drain_once(queue, runtime)
            except Exception as _fault:
                pass
            time.sleep(interval)

    th = threading.Thread(target=loop, daemon=True)
    th.start()
    return th
