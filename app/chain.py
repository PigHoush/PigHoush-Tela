"""素材组整链：一组一组跑，跑完抽末帧喂给下一组当首帧。

约定（和页面上的“接力”开关一致）：
- carry="first"：第 2 组起自动带上一组的末帧当首帧；第 1 组不许自带首帧（会打架）。
- carry="none"：各组互相独立，谁都不带首帧。
- 链跑在自己线程里，任务本体仍走 RUNTIME，所以取消、进度、日志和单条跑片走的是同一套。
"""

import threading, time
import pathlib, typing

from . import media, runner
from .paths import VIDEOS
from .runtime import Busy
from .state import RUNTIME

_LOCK = threading.Lock()
STATE: dict[str, typing.Any] = {
    "running": False, "cancel": False, "total": 0, "index": 0,
    "phase": "idle", "current_title": "", "last_frame": "",
    "steps": [], "outputs": [], "error": "",
}


def status() -> dict[str, typing.Any]:
    with _LOCK:
        return {**STATE, "steps": list(STATE["steps"]), "outputs": list(STATE["outputs"])}


def _log(index: int, phase: str, detail: str = "", out: str = "") -> None:
    with _LOCK:
        STATE["index"] = index
        STATE["phase"] = phase
        STATE["steps"].append({"index": index, "phase": phase, "detail": detail,
                              "out": out, "at": round(time.time(), 1)})


def _wait_idle(deadline: float, poll: float = 1.0) -> bool:
    """等到引擎空出来；中途被取消也算失败。"""
    while time.time() < deadline and not STATE["cancel"]:
        if not RUNTIME.snapshot()["running"]:
            return bool(1)
        time.sleep(poll)
    return bool(not STATE["cancel"] and not RUNTIME.snapshot()["running"])


def _merge_group(common: dict[str, typing.Any], group: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """组内字段覆盖公共字段；素材与本组自有字段按页面上的语义合并。

    素材组弹层发的是 `refs / video_ref / audio_refs / link`，接口口径是
    `ref_images / audio_file`，这里做一次对齐，否则每组的素材在接力跑时会被整组丢掉。
    """
    req = dict(common)
    for key in ("prompt", "seconds", "first_frame", "last_frame", "ref_images",
                "audio_mode", "audio_file", "checkpoint", "seed", "steps", "cfg",
                "sampler", "mp", "aspect", "upscaler", "upscale_scale", "lora"):
        if key in group:
            req[key] = group[key]
    refs = group.get("refs")
    if isinstance(refs, list):
        picked = [str(x).strip() for x in refs if str(x or "").strip()]
        if picked:
            req["ref_images"] = picked
    vref = str(group.get("video_ref") or "").strip()
    if vref:
        # 视频参考与图片参考同走 --ref，槽位顺序按"图在前、视频在后"
        req["ref_images"] = list(req.get("ref_images") or []) + [vref]
    auds = group.get("audio_refs")
    if isinstance(auds, list):
        auds = [str(x).strip() for x in auds if str(x or "").strip()]
        if len(auds) == 1:
            req["audio_mode"] = "custom_file"
            req["audio_file"] = auds[0]
        elif len(auds) >= 2:
            # 引擎一次只收一条音频，多条按页面口径退回生成音轨
            req["audio_mode"] = "generate"
            req["audio_file"] = ""
    # link=false：这一组不接上一组的末帧（整链仍按顺序跑）
    req.setdefault("seconds", common.get("seconds", 5))
    return req


def _carries(groups: list[typing.Any], i: int, carry: str) -> bool:
    """第 i 组要不要接上一组的末帧：全局 carry=first，且该组没关掉接力。"""
    if i <= 0 or carry != "first":
        return False
    return (groups[i] or {}).get("link") is not False


def plan_chain(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """只做规划与校验（dry run 也用它）：能把每组都过一遍参数检查。"""
    groups = payload.get("groups") or []
    if not isinstance(groups, list) or not groups:
        raise ValueError("至少给一组素材")
    carry = str(payload.get("carry", "first"))
    if carry not in ("first", "none"):
        raise ValueError("carry 只接受 first / none")
    if carry == "first" and len(groups) >= 2 and (groups[0] or {}).get("first_frame"):
        raise ValueError("接力模式下第一组不能再带首帧")
    # 页面发的是 base（主页面整份 VideoGenReq），脚本走 common；两个名字都认
    common = payload.get("common") or payload.get("base") or {}
    steps = []
    total_frames = int()
    for i, g in enumerate(groups):
        req = _merge_group(common, g or {})
        carries = _carries(groups, i, carry)
        if carries:
            req["_needs_carry_in"] = True
        try:
            norm = runner.prepare(req)
        except ValueError as err:
            raise ValueError(f"第 {i + 1} 组参数不合法：{err}")
        eff = norm["effective"]
        total_frames += eff["frames"]
        steps.append({
            "index": i + 1,
            "prompt": eff["prompt"][:40],
            "seconds": eff["seconds"], "frames": eff["frames"],
            "size": f"{eff['width']}x{eff['height']}",
            "carry_in": carries,
            "assets": len(eff.get("ref_images") or []),
            "warnings": [c["code"] for c in norm["conflicts"] if c["level"] == "warn"],
            "warn_msgs": [str(c.get("message", "") or "") for c in norm["conflicts"] if c["level"] == "warn"],
        })
    return {'ok': True, "carry": carry, "count": len(steps), "steps": steps,
            "frames_total": total_frames, "seconds_total": round(total_frames / 24, 2)}


def start_chain(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    plan = plan_chain(payload)  # 先把每组都校验一遍，不合法就别开跑
    with _LOCK:
        if STATE["running"]:
            raise ValueError("已经有一条链在跑，先取消或等它结束")
        STATE.update({"running": True, "cancel": False, "total": plan["count"],
                      "index": 0, "phase": "starting", "error": "",
                      "steps": [], "outputs": [], "last_frame": ""})

    common = payload.get("common") or payload.get("base") or {}
    groups = payload["groups"]
    carry = str(payload.get("carry", "first"))

    def work() -> None:
        prev_frame = ""
        try:
            for i, g in enumerate(groups):
                if STATE["cancel"]:
                    _log(i + 1, "cancelled")
                    break
                req = _merge_group(common, g or {})
                if _carries(groups, i, carry):
                    if not prev_frame or not pathlib.Path(prev_frame).exists():
                        raise RuntimeError(f"第 {i + 1} 组缺接力帧，上一组没有可用末帧")
                    req["first_frame"] = prev_frame
                # 等上一条收尾（RUNTIME 满了会 Busy，直接等到空闲）
                if not _wait_idle(time.time() + 3600):
                    _log(i + 1, "cancelled")
                    break
                _log(i + 1, "submit", req.get("prompt", "")[:40])
                res = runner.submit_video(req, RUNTIME)
                with _LOCK:
                    STATE["current_title"] = res["title"]
                out_name = res["out_name"]
                out_path = str(VIDEOS / out_name)
                _log(i + 1, "running", res["title"], out_name)
                if not _wait_idle(time.time() + 3600):
                    _log(i + 1, "cancelled", "用户取消", out_name)
                    break
                out = pathlib.Path(out_path)
                if not out.exists() or out.stat().st_size == 0:
                    raise RuntimeError(f"第 {i + 1} 组没有产物：{out_name}")
                frame = media.extract_last_frame(str(out))
                if not frame.get("ok"):
                    raise RuntimeError(f"第 {i + 1} 组抽末帧失败：{frame.get('error')}")
                prev_frame = frame["path"]
                with _LOCK:
                    STATE["last_frame"] = prev_frame
                    # 每段产物都记下来：跑完页面按这份清单直接给「勾选合成整片」
                    STATE["outputs"].append({
                        "ok": True,
                        "name": out_name,
                        "out_name": out_name,
                        "url": f"/media/videos/{out_name}",
                        "seconds": round(float(plan["steps"][i]["seconds"] or 0), 2),
                        "size": plan["steps"][i].get("size", ""),
                    })
                _log(i + 1, "done", f"末帧 {pathlib.Path(prev_frame).name}", out_name)
            else:
                _log(STATE["total"], "finished")
        except Exception as err:
            with _LOCK:
                STATE["error"] = f"{type(err).__name__}: {err}"
            _log(STATE["index"] or 1, "failed", str(err))
        with _LOCK:
            STATE["running"] = False
            STATE["phase"] = "failed" if STATE["error"] else "finished"

    threading.Thread(target=work, daemon=True).start()
    return {'ok': True, "started": True, "total": plan["count"],
            "frames_total": plan["frames_total"], "steps": plan["steps"]}


def cancel() -> dict[str, typing.Any]:
    with _LOCK:
        STATE["cancel"] = True
    RUNTIME.cancel()
    return {'ok': True, "cancelled": True, **status()}
