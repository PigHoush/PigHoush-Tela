"""素材组整链：一组一组跑，把上一组的产物交给下一组当锚点。

约定（和页面上的“接力方式”一致）：
- carry="none"：各组互相独立，谁都不带锚点。
- 组内 mode="first"：抽上一组的末帧当首帧（重建法，已验证）。
- 组内 mode="extend"：把上一组整段成片塞进 --extend 当锚点，画面与音轨都锁在段首，不抽帧。
- 链跑在自己线程里，任务本体仍走 RUNTIME，所以取消、进度、日志和单条跑片走的是同一套。
"""

import threading, time, random
import pathlib, typing

from . import media, runner
from .jobkit import uiadapter
from .paths import VIDEOS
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
        if auds:
            # 参考音频排在图与视频之后，按槽位顺序成为 <Audio 1..N>；音轨模式固定 generate
            req["ref_images"] = list(req.get("ref_images") or []) + auds
            req["audio_file"] = ""
            req["audio_mode"] = "generate"
    # link=false：这一组不接上一组的末帧（整链仍按顺序跑）
    req.setdefault("seconds", common.get("seconds", 5))
    return req


def _carries(groups: list[typing.Any], i: int, carry: str) -> bool:
    """第 i 组要不要接上一组的末帧：全局 carry=first，且该组没关掉接力。"""
    if i <= 0 or carry != "first":
        return False
    return (groups[i] or {}).get("link") is not False


def _group_mode(groups: list[typing.Any], i: int) -> str:
    """这一组怎么接上一组：first=抽末帧当首帧，extend=整段视频+音轨当锚点。

    组里显式选了 extend 且没关接力才算；第一组没有上一段，一律按 first 处理成"不接"。
    """
    if i <= 0:
        return "first"
    group = groups[i] or {}
    if group.get("link") is False:
        return "first"
    return "extend" if str(group.get("mode") or "first").strip().lower() == "extend" else "first"


_ANCHORS = ("tail", "head", "auto")


def _extend_spec(group: dict[str, typing.Any], prev_out: str) -> str:
    """把上一组成片拼成 `路径[:帧数][:tail|:head][:no-audio][:soft]` 规格串。

    帧数留空就交给引擎按 5+17k / 39+51k 的边界自己对齐；任意帧数要 soft。

    方向必须显式：引擎 `extend_uses_tail()` 对视频恒返回 false，裸 `路径:帧数`
    取的是上一段的**头部**。旧版这里不拼方向，链跑续接一直锁错帧；现在默认
    `tail`（接上一段结尾），要走引擎原语义才选 `auto`（什么都不拼）。
    """
    spec = prev_out
    frames = int(group.get("extend_frames") or 0)
    if frames > 0:
        spec += f":{frames}"
    anchor = str(group.get("extend_anchor") or "tail").strip().lower()
    if anchor not in _ANCHORS:
        anchor = "tail"
    if anchor != "auto":
        spec += f":{anchor}"
    if group.get("extend_no_audio"):
        spec += ":no-audio"
    if group.get("extend_soft"):
        spec += ":soft"
    return spec


def _extend_item(group: dict[str, typing.Any], prev_out: str) -> dict[str, typing.Any]:
    """续接参数按 `uiadapter._extend_specs` 认的 `extend_items` 口径给出。

    这里是 1.0.14 的修复点：旧版把拼好的规格串放进 `req["extends"]`，而翻译层
    `uiadapter.to_request()` 会用 `_extend_specs(payload)` 重新赋值 `extends`，
    它只读 `payload["extend_items"]` —— 于是 `extends` 每拍都被覆盖成空，
    素材组的「续接」一次都没进过引擎命令（2026-12-28 真机实测命令里无 `--extend`，
    第 2 拍首帧与第 1 拍末帧 PSNR y 仅 20.7 dB，等于各拍独立生成）。
    """
    anchor = str(group.get("extend_anchor") or "tail").strip().lower()
    if anchor not in _ANCHORS:
        anchor = "tail"
    return {
        "path": prev_out,
        "frames": int(group.get("extend_frames") or 0),
        "anchor": anchor,
        "noAudio": bool(group.get("extend_no_audio")),
        "soft": bool(group.get("extend_soft")),
    }


def _wired_extends(req: dict[str, typing.Any]) -> list[str]:
    """把请求真过一次翻译层，回读引擎最终会看到的 `--extend` 规格（1.0.15）。

    `extend_in` 只是规划时的显示标记，不参与翻译——1.0.12 到 1.0.14 之间就是这条
    缝让「界面显示续接、命令里没有 --extend」一直没人发现。任何一层换了键名，
    这里都会立刻看到空列表，所以规划阶段与实际提交前各查一次。
    """
    probe = dict(req)
    probe["_needs_extend_in"] = True
    try:
        translated = uiadapter.to_request("video", probe)
    except Exception:  # 翻译层自身报错也等于没接上，别把异常吞成「通过了」
        return []
    return [str(x).strip() for x in (translated.get("extends") or []) if str(x).strip()]


def _probe_extends(group: dict[str, typing.Any]) -> list[str]:
    """规划阶段没有上一组成片，用替身路径探一次形状，只判断通路通不通。"""
    return _wired_extends({
        "prompt": "wire probe",
        "extend_items": [_extend_item(group, "__prev__.mp4")],
        "extends": [_extend_spec(group, "__prev__.mp4")],
    })


_SEED_MODES = ("fixed", "increment", "random")


def _seed_mode(payload: dict[str, typing.Any]) -> str:
    """整链种子策略三档，词汇与 `runner.batch_spec` 保持一致。

    fixed＝每组同一个种子；increment＝第 i 组用 base+i；random＝第 0 组用 base、
    之后各组随机。payload 里没有 `seed_mode` 时读旧的 `vary_seed` 布尔
    （true→increment、false/缺→fixed），未知值回落 increment。
    """
    raw = payload.get("seed_mode")
    if raw is None or not str(raw).strip():
        return "increment" if bool(payload.get("vary_seed")) else "fixed"
    mode = str(raw).strip().lower()
    mode = {"same": "fixed"}.get(mode, mode)
    return mode if mode in _SEED_MODES else "increment"


def _apply_seed(req: dict[str, typing.Any], group: dict[str, typing.Any],
                i: int, mode: str) -> None:
    """整链种子策略；组内自己写了 seed 的一律尊重，不覆盖。

    背景是跨工具踩过的坑（DigitalHuman Studio 2026-12-17「越跑越脏」）：接力链上
    各段共用同一个 seed，会让同一噪声结构反复叠加。但 Tela 的 `--extend` 是像素锚点
    而非重生成，同种子会不会同样叠加尚无实测，所以三档都留着让人自己对照。
    """
    if "seed" in (group or {}) or mode == "fixed":
        return
    base = req.get("seed")
    if base in (None, ""):
        return
    try:
        n = int(base)
    except (TypeError, ValueError):
        return
    if mode == "random":
        if i > 0:
            req["seed"] = random.randint(1, 2 ** 31 - 1)
        return
    if n < 0:                     # -1 = 引擎随机，本来就不会重复
        return
    req["seed"] = n + i


def plan_chain(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """只做规划与校验（dry run 也用它）：能把每组都过一遍参数检查。"""
    groups = payload.get("groups") or []
    if not isinstance(groups, list) or not groups:
        raise ValueError("至少给一组素材")
    carry = str(payload.get("carry", "first"))
    if carry not in ("first", "none"):
        raise ValueError("carry 只接受 first / none")
    seed_mode = _seed_mode(payload)
    if carry == "first" and len(groups) >= 2 and (groups[0] or {}).get("first_frame"):
        raise ValueError("接力模式下第一组不能再带首帧")
    if len(groups) >= 2 and _group_mode(groups, 1) == "extend" and (groups[0] or {}).get("first_frame"):
        raise ValueError("续接原片与首帧条件是两种锚点：后半段选了续接时，第一组不要再挂首帧")
    # 页面发的是 base（主页面整份 VideoGenReq），脚本走 common；两个名字都认
    common = payload.get("common") or payload.get("base") or {}
    steps = []
    total_frames = int()
    for i, g in enumerate(groups):
        req = _merge_group(common, g or {})
        _apply_seed(req, g or {}, i, seed_mode)
        carries = _carries(groups, i, carry)
        extends = _group_mode(groups, i) == "extend"
        if carries:
            req["_needs_carry_in"] = True
        if extends:
            req["_needs_extend_in"] = True
            if not _probe_extends(g or {}):
                raise ValueError(f"第 {i + 1} 组选了续接，但续接规格没能进引擎命令"
                                 "（翻译层没认这个键：检查 extend_items / extends）")
        try:
            norm = runner.prepare(req)
        except ValueError as err:
            raise ValueError(f"第 {i + 1} 组参数不合法：{err}")
        eff = norm["effective"]
        total_frames += eff["frames"]
        steps.append({
            "index": i + 1,
            "prompt": eff["prompt"][:40],
            "seconds": eff["seconds"], "frames": eff["frames"], "seed": eff.get("seed"),
            "size": f"{eff['width']}x{eff['height']}",
            "carry_in": carries,
            "extend_in": extends,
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
    seed_mode = _seed_mode(payload)

    def work() -> None:
        prev_frame = ""
        prev_out = ""
        try:
            for i, g in enumerate(groups):
                if STATE["cancel"]:
                    _log(i + 1, "cancelled")
                    break
                req = _merge_group(common, g or {})
                _apply_seed(req, g or {}, i, seed_mode)
                mode = _group_mode(groups, i)
                if mode == "extend":
                    if not prev_out or not pathlib.Path(prev_out).exists():
                        raise RuntimeError(f"第 {i + 1} 组要续接，但上一组没有可用成片")
                    # 续接锁的是上一段整段画面与音轨，不再走抽帧那条路
                    req["extend_items"] = [_extend_item(g or {}, prev_out)]
                    req["extends"] = [_extend_spec(g or {}, prev_out)]
                    if not _wired_extends(req):
                        raise RuntimeError(f"第 {i + 1} 组续接规格没进命令，这条链先停，别空烧显卡")
                    req["first_frame"] = ""
                    req["last_frame"] = ""
                elif _carries(groups, i, carry):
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
                prev_out = str(out)
                # 下一组按续接走时不需要抽帧，整段成片本身就是锚点
                next_extend = (i + 1 < len(groups)) and (_group_mode(groups, i + 1) == "extend")
                if next_extend:
                    prev_frame = ""
                    _log(i + 1, "done", f"成片 {out.name}（留作下一组续接）", out_name)
                else:
                    frame = media.extract_last_frame(str(out))
                    if not frame.get("ok"):
                        raise RuntimeError(f"第 {i + 1} 组抽末帧失败：{frame.get('error')}")
                    prev_frame = frame["path"]
                    _log(i + 1, "done", f"末帧 {pathlib.Path(prev_frame).name}", out_name)
                with _LOCK:
                    if prev_frame:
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
