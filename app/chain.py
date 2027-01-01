"""素材组整链：一组一组跑，把上一组的产物交给下一组当锚点。

约定（和页面上的“接力方式”一致）：
- carry="none"：各组互相独立，谁都不带锚点。
- 组内 mode="first"：抽上一组的末帧当首帧（重建法，已验证）。
- 组内 mode="extend"：把上一组整段成片塞进 --extend 当锚点，画面与音轨都锁在段首，不抽帧。
- 链跑在自己线程里，任务本体仍走 RUNTIME，所以取消、进度、日志和单条跑片走的是同一套。
"""

import threading, time, random
import pathlib, subprocess, typing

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


def _probe_latent_wire(group: dict[str, typing.Any]) -> list[str]:
    """latent 链的探针：同样是探通路，但替身换成 `.safetensors`。

    翻译层对两种路径的处理不同（latent 走 `av_latent::is_path` 分支），
    只探 mp4 会出现"规划通过、真跑才发现引擎不认"的假绿灯。
    这个包装刻意不接管 _probe_extends 的参数，好让单测的替身注入继续生效。
    """
    return [p.replace("__prev__.mp4", "__prev__.safetensors")
            for p in _probe_extends(group)]


_LATENT_TRUE = ("1", "true", "on", "yes", "latent")


def _latent_chain(payload: dict[str, typing.Any]) -> bool:
    """整链走 latent 中转（2026-12-28 实测出来的根本解）。

    背景：`--extend <上一段.mp4>` 是像素锚点，但每段都得先把 mp4 解码、再 VAE encode，
    crf16 yuv420p（8bit 4:2:0）往返一次就让锚点掉 3.3 灰阶。17 拍链上这个锚不断下移，
    首帧 YAVG 从 71.1 掉到 60.6（-10.5），接缝 psnr 37.6→35.1，末段肤色发蜡、白衬衫起彩斑。

    改法：每段输出 `.safetensors`（video + audio latent），下一段
    `--extend <上一段>.safetensors` —— 引擎的 latent 分支直接 slice、不经过 VAE encode
    （`encode.cpp` 的 `av_latent::is_path` 分支 + `av_latent.cpp:171-183` 只认 `video` 张量），
    链尾再用 `tela decode seg1 seg2:overlap=39 …` 一次拼成 mp4，整条链只编码一次。

    实测（4 段，同提示词 / 同种子 / 6 步）：段间锚点 psnr 42.54 / 42.79 / 42.35（不衰减），
    锚点亮度漂 -0.18 / -0.04 / -0.02 灰阶；同口径 mp4 链是 37.58→35.07 的单向下滑。

    `latent_chain="auto"` 只在第 2 组起全部是续接原片时启用；首帧条件/混合链回退 mp4 直连，
    不把默认的“首帧条件”链拦住。
    """
    raw = payload.get("latent_chain")
    if isinstance(raw, bool):
        return raw
    value = str(raw or "").strip().lower()
    if value in _LATENT_TRUE:
        return True
    if value != "auto":
        return False
    groups = payload.get("groups") or []
    if str(payload.get("carry") or "first") != "first":
        return False
    if not isinstance(groups, list) or len(groups) < 2:
        return False
    return all(_group_mode(groups, i) == "extend" for i in range(1, len(groups)))


def _stitch_latents(latents: list[str], out_file: pathlib.Path, overlaps: list[int],
                    cfg: dict[str, typing.Any],
                    effective: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """链尾收尾：把 latent 段按各自 overlap 一次 decode 成 mp4。

    `decode` 的 overlap 与续接的 `:39:tail` 是同一件事——第 2 段起的前 N 帧与
    上一段尾部重复，拼接时丢掉，所以成片里每段画面只出现一次。
    overlaps 与 latents[1:] 一一对应；缺项按 0 处理。
    """
    engine = str(cfg.get("engine_path") or "")
    models = str(cfg.get("models_dir") or "")
    if not engine or not pathlib.Path(engine).exists():
        raise RuntimeError("引擎路径不可用，没法把 latent 段拼成片")
    args = [engine, "decode", latents[0]]
    for k, p in enumerate(latents[1:]):
        ov = overlaps[k] if k < len(overlaps) else 0
        args.append(f"{p}:overlap={max(0, int(ov))}")
    args += ["-o", str(out_file), "--models", models,
             "--crf", str(effective.get("crf") or 16),
             "--pix-fmt", str(effective.get("pix_fmt") or "yuv420p")]
    budget = str(effective.get("vram_budget") or "").strip().lower()
    if budget and budget != "auto":
        args += ["--vram-budget", str(effective["vram_budget"])]
    proc = subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          cwd=str(pathlib.Path(engine).parent), timeout=3600)
    lines = (proc.stderr or proc.stdout or "").strip().splitlines()
    out = pathlib.Path(out_file)
    ok = proc.returncode == 0 and out.exists() and out.stat().st_size > 0
    return {"ok": ok, "rc": proc.returncode, "detail": lines[-1] if lines else ""}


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
    latent = _latent_chain(payload)
    if latent:
        if carry != "first":
            raise ValueError("latent 中转要求 carry=first：整链必须按顺序接上一段 latent")
        for i in range(1, len(groups)):
            if _group_mode(groups, i) != "extend":
                raise ValueError(f"第 {i + 1} 组没选续接：latent 模式下每段都要接上一段"
                                 "（链上只有 .safetensors，没有 mp4 可抽末帧）")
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
            if latent:
                req["latent_out"] = True
            if not (_probe_latent_wire(g or {}) if latent else _probe_extends(g or {})):
                raise ValueError(f"第 {i + 1} 组选了续接，但续接规格没能进引擎命令"
                                 "（翻译层没认这个键：检查 extend_items / extends）")
        elif latent:
            # 第一段没有上一段，但也要出 latent：它是第 2 段的锚点
            req["latent_out"] = True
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
            "latent": latent,
        })
    return {'ok': True, "carry": carry, "latent": latent, "count": len(steps), "steps": steps,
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
    latent = bool(plan.get("latent"))
    seed_mode = _seed_mode(payload)

    def work() -> None:
        prev_frame = ""
        prev_out = ""
        latent_paths: list[str] = []
        overlaps: list[int] = []
        last_req: dict[str, typing.Any] = {}
        try:
            for i, g in enumerate(groups):
                if STATE["cancel"]:
                    _log(i + 1, "cancelled")
                    break
                req = _merge_group(common, g or {})
                _apply_seed(req, g or {}, i, seed_mode)
                if latent:
                    # 整链每段都出 latent：它既是本段产物，也是下一段的锚点来源
                    req["latent_out"] = True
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
                out_path = str(res.get("out_path") or (VIDEOS / out_name))
                _log(i + 1, "running", res["title"], out_name)
                if not _wait_idle(time.time() + 3600):
                    _log(i + 1, "cancelled", "用户取消", out_name)
                    break
                out = pathlib.Path(out_path)
                if not out.exists() or out.stat().st_size == 0:
                    raise RuntimeError(f"第 {i + 1} 组没有产物：{out_name}")
                prev_out = str(out)
                last_req = req
                if latent:
                    # 本段 latent 是下一段的锚点；overlap 记的是"下段要丢掉多少帧"
                    latent_paths.append(str(out))
                    if i > 0:
                        overlaps.append(int((g or {}).get("extend_frames") or 0))
                # 下一组按续接走时不需要抽帧，整段产物本身就是锚点
                next_extend = (i + 1 < len(groups)) and (_group_mode(groups, i + 1) == "extend")
                if next_extend or latent:
                    prev_frame = ""
                    kind = "latent" if latent else "成片"
                    _log(i + 1, "done", f"{kind} {out.name}", out_name)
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
                        # latent 段不是可看的成片，别给视频地址，免得页面点开 404
                        "url": "" if latent else f"/media/videos/{out_name}",
                        "latent": latent,
                        "seconds": round(float(plan["steps"][i]["seconds"] or 0), 2),
                        "size": plan["steps"][i].get("size", ""),
                    })
            else:
                # latent 链的成片在这一步才产生：整链只编码一次，
                # 锚点不会像 mp4 链那样每段被 crf16 yuv420p 往返压暗一次
                if latent and latent_paths:
                    _log(STATE["total"], "stitch", "拼接 latent 段成片")
                    if not _wait_idle(time.time() + 3600):
                        raise RuntimeError("引擎一直占用，没能把 latent 段拼成片")
                    out_mp4 = VIDEOS / (f"chain_{time.strftime('%m%d_%H%M%S')}_"
                                        f"{len(latent_paths)}seg.mp4")
                    st = _stitch_latents(latent_paths, out_mp4, overlaps,
                                         runner.cfg_dict(), last_req)
                    if not st["ok"]:
                        raise RuntimeError(f"latent 拼接失败 rc={st['rc']} {st['detail']}")
                    total_frames = sum(int(s.get("frames") or 0) for s in plan["steps"])
                    with _LOCK:
                        STATE["outputs"].append({
                            "ok": True,
                            "name": out_mp4.name,
                            "out_name": out_mp4.name,
                            "url": f"/media/videos/{out_mp4.name}",
                            "latent": False,
                            "stitched": True,
                            "seconds": round((total_frames - sum(overlaps)) / 24, 2),
                            "size": plan["steps"][-1].get("size", "") if plan["steps"] else "",
                        })
                    _log(STATE["total"], "done", f"成片 {out_mp4.name}", out_mp4.name)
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
