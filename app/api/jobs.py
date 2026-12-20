"""提交与预览：同一份参数进去，预览只算、提交才跑。"""

import json, pathlib, time, typing

from fastapi import APIRouter, Body, HTTPException

from .. import assets, runner, settings
from ..jobkit import gpuplan, plan
from ..paths import CACHE, FPS, IMAGES, VIDEOS
from ..runtime import Busy
from ..state import QUEUE, RUNTIME

router = APIRouter()

# 一键修复按钮上写什么：只给前端真能改的字段，无法调整的字段不出按钮
FIX_LABEL = {
    "E_SECONDS": "调整为 5 秒",
    "W_SECONDS_LONG": "调整为 30 秒",
    "E_STEPS": "调整为 25 步",
    "E_QUANT_INT4_CKPT": "量化调整为 w4a8",
    "W_WINDOW_SNAP": "调整为合法窗长",
    "W_WINDOW_LONGER": "调整为整段以内",
    "W_CFG_WINDOW": "CFG 调整为 1.0",
    "E_WINDOW_REF_CACHE": "关闭参考缓存",
    "E_PINS_REF_CACHE": "关闭参考缓存",
    "E_FACEFIX_REMAKE": "关闭磨皮",
    "E_FACEFIX_PINS": "关闭磨皮",
    "E_DWD_CFG": "CFG 调整为 1.0",
    "E_WINDOW_DWD": "调整为单窗",
    "E_SWAP_PINS_COUNT": "按参考图补齐",
    "W_SWAP_REFTK_WINDOW": "调整为 full",
    "E_PRESET_NOT_IMAGE": "清除预设",
}

# 冲突归族：前端把族名换成中文标签（提示词 / 权重 / 参数 / 替换），这里不参与任何计算
LAYER_OF = {
    "PROMPT": "prompt", "MODE": "prompt",
    "CKPT": "weights", "LORA": "weights",
    "SECONDS": "params", "AUDIO": "params", "STEPS": "params",
    "WINDOW": "params", "CFG": "params",
    "SWAP": "swap",
}


def _layer(code: str) -> str:
    for token, layer in LAYER_OF.items():
        if token in code:
            return layer
    return "params"


def _conflicts(items: list[dict[str, typing.Any]]) -> list[dict[str, typing.Any]]:
    """诊断回包补上页面要的三件：severity 上色、layer 标签、fix_label/fix_patch 按钮。"""
    out: list[dict[str, typing.Any]] = []
    for item in items:
        row = dict(item)
        row["severity"] = item.get("level", "warn")
        row["layer"] = _layer(str(item.get("code", "")))
        row["id"] = str(item.get("code", "")).lower()   # 页面按 id 关键词给输入框描边
        patch = item.get("fix") or {}
        label = FIX_LABEL.get(str(item.get("code", "")))
        if label and patch:
            row["fix_label"] = label
            row["fix_patch"] = patch
        out.append(row)
    return out


def _vram_plan(eff: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """交给 gpuplan 判断：按这张卡能用的显存与本次负载算，不再用固定档位。

    读的是设置里指定的那张卡（与 --vram-budget 同一张），所以换卡、换底座、
    换量化、开关火花、加参考图，判断会自己跟着变，不需要手工维护阈值。
    """
    refs = eff.get("ref_images") or []
    mode = str(eff.get("mode") or "video")
    raw_budget = str(eff.get("vram_budget") or "auto").strip().lower()
    budget_mode, budget_custom_gb = "recommended", 0.0
    if raw_budget in ("low", "high"):
        budget_mode = raw_budget
    elif raw_budget not in ("", "auto", "recommended"):
        gb = 0.0
        try:
            gb = float(raw_budget.rstrip("gbm")) if raw_budget.endswith(("gb", "mb")) else 0.0
            if raw_budget.endswith("mb"):
                gb /= 1024.0
        except ValueError:
            gb = 0.0
        if gb >= 4.0:
            budget_mode, budget_custom_gb = "custom", gb
    warmup = float(eff.get("spark_warmup") or 0.0)
    return gpuplan.judge(
        width=int(eff.get("width") or 0),
        height=int(eff.get("height") or 0),
        frames=int(eff.get("frames") or 1),
        fps=FPS,
        is_image=mode == "image",
        is_swap=mode in ("swap", "ref2va", "replace"),
        has_video_ref=bool(eff.get("has_video_ref")),
        refs=len(refs) if isinstance(refs, list) else 0,
        cfg=float(eff.get("cfg") or 1.0),
        checkpoint=str(eff.get("checkpoint") or ""),
        quant=str(eff.get("quant_dit") or ""),
        spark_off=str(eff.get("spark") or "on").lower() == "off",
        spark_warmup=warmup if warmup > 0 else None,
        has_dwd=bool(str(eff.get("dwd_adapter") or "").strip()),
        window_mode=str(eff.get("window_mode") or "auto"),
        window_frames=int(eff.get("window_frames") or 0),
        window_overlap=int(eff.get("window_overlap") or 0),
        prompt=str(eff.get("prompt") or ""),
        text_quant=str(eff.get("quant_text") or "auto"),
        budget_mode=budget_mode,
        budget_custom_gb=budget_custom_gb,
        gpu_index=settings.load().gpu_index,
    )


def _effective_view(eff: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """页面显示用的只读视图：不动 effective 本体，预览与提交仍然是同一份参数。"""
    view = dict(eff)
    view["size"] = f"{eff['width']}x{eff['height']}"
    lora_bits = []
    for item in eff.get("lora") or []:
        if isinstance(item, dict) and item.get("name"):
            lora_bits.append(f"{item['name']}:{float(item.get('strength', 1.0)):g}")
    view["lora_display"] = ",".join(lora_bits) or "none"
    return view


def _preview(req: dict[str, typing.Any]) -> dict[str, typing.Any]:
    cfg = runner.cfg_dict()
    from .. import settings
    from ..envprobe import scan_models
    s = settings.load()
    models = scan_models(s.models_dir)
    norm = plan.normalize_video(runner.canonical(req), cfg, models.get("main_candidates", []))
    eff = norm["effective"]
    prompt_file = str(CACHE / "preview.prompt.txt")
    # 预览命令里带着 @提示词文件，文件不落盘这条命令就复制不出去；只写缓存，不碰产物目录
    CACHE.mkdir(parents=True, exist_ok=True)
    pathlib.Path(prompt_file).write_text(str(eff.get("prompt") or ""), encoding="utf-8")
    # 故事板预览也要有个真文件，否则命令里的 @路径 复制出去跑不了
    if eff.get("shots"):
        storyboard = plan.write_storyboard(eff, str(CACHE / "preview.shots.json"))
        if storyboard:
            eff["storyboard_file"] = storyboard
    if eff.get("mode") == "image":
        out_file = str(IMAGES / "preview.png")
    else:
        out_file = str(VIDEOS / "preview.mp4")
    argv = plan.build_argv(eff, cfg, prompt_file, out_file)
    norm["cmd_display"] = " ".join(f'"{a}"' if " " in a else a for a in argv)
    norm["vram_plan"] = _vram_plan(eff)
    norm["human"] = {"frames": plan.human_seconds(eff["frames"]),
                     "size": f"{eff['width']}x{eff['height']}"}
    norm["conflicts"] = _conflicts(norm["conflicts"])
    return norm


def _ref_value(el: typing.Any) -> typing.Any:
    """一个槽位值 → 路径。带 ref 的现查资产库，纯路径原样返回。

    槽位里存 {"ref": "char:dama", "index": 1}，path 只是当时的快照：
    资产换了图，下次提交自动跟上，不用回页面重挑。
    """
    if not isinstance(el, dict):
        return el
    ref = str(el.get("ref") or "").strip()
    if not ref:
        return el
    try:
        index = int(el.get("index") or 0)
    except (TypeError, ValueError):
        index = 0
    hit = assets.ref_file(ref, index)
    if not hit:
        return {**el, "path": ""}       # 资产被删了：槽位结构留着，路径置空交给下游跳过
    return {**el, "path": hit["path"]}


def _resolve_refs(body: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """把资产引用展开成真路径。预览与提交共用 _flatten，所以只加这一处。

    展开放在最前面（_flatten 出口），`/api/preview-cmd` 看到的命令与真跑的一致。
    """
    out = dict(body)
    for key in ("ref_image", "role_image", "first_frame", "last_frame", "audio_file"):
        val = out.get(key)
        if isinstance(val, dict):
            out[key] = str(_ref_value(val).get("path") or "")
    for key in ("ref_items", "ref_images", "extra_ref_images"):
        seq = out.get(key)
        if not isinstance(seq, list):
            continue
        rows = []
        for el in seq:
            if isinstance(el, dict) and str(el.get("ref") or "").strip():
                one = _ref_value(el)
                if not one.get("path"):
                    continue                     # 引用失效：这一格跳过
                rows.append(one["path"])
            elif isinstance(el, dict):
                rows.append(str(el.get("path") or ""))
            else:
                rows.append(el)                  # 纯字符串原样保留，行为与以前一致
        out[key] = rows
    return out


def _flatten(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """前端两种写法都收：平铺参数，或 {task, mode, params:{...}}。

    预览与提交共用同一份参数，页面里的实时预览就是套了 params 这层壳的；
    这里拆开并把外层 task 带进来，交给 uiadapter 决定模块（payload 的 mode 只是界面档位）。
    """
    inner = payload.get("params")
    if not isinstance(inner, dict):
        body = dict(payload or {})
    else:
        body = dict(inner)
        for key in ("task", "fresh"):
            if key in payload and key not in body:
                body[key] = payload[key]
    if payload.get("task") in ("video", "image", "swap"):
        body["_task"] = payload["task"]
    return _resolve_refs(body)


@router.post("/api/preview-cmd")
def api_preview(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    norm = _preview(_flatten(payload or {}))
    request_body = {
        "ok": norm["ok"],
        "cmd_display": norm["cmd_display"],
        "effective": _effective_view(norm["effective"]),
        "vram_plan": norm["vram_plan"],
        "human": norm["human"],
        "conflicts": norm["conflicts"],
        "has_errors": norm["has_errors"],
        "has_hard_errors": norm["has_hard_errors"],
        "has_warnings": norm["has_warnings"],
    }
    return request_body


def _with_tasks(res: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """页面拿 tasks 跟踪进度：入队给队列 id，直跑给当前任务标记。"""
    ids = list(res.get("batch_ids") or [])
    if not ids and res.get("queue_id"):
        ids = [res["queue_id"]]
    res["tasks"] = [{"id": str(i)} for i in ids]
    return res


@router.post("/api/generate/video")
def api_generate_video(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return _with_tasks(runner.submit_video(_flatten(payload or {}), RUNTIME))
    except Busy as busy:
        snap = RUNTIME.snapshot()
        raise HTTPException(409, f"当前任务：{snap['title']} {snap['progress_text']}，等它跑完或先取消")
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.post("/api/queue/video")
def api_queue_video(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    try:
        return _with_tasks(runner.enqueue_video(_flatten(payload or {}), QUEUE))
    except ValueError as err:
        raise HTTPException(400, str(err))


def _guarded(fn, payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    try:
        return _with_tasks(fn(payload))
    except Busy:
        snap = RUNTIME.snapshot()
        raise HTTPException(409, f"当前任务：{snap['title']} {snap['progress_text']}，等它跑完或先取消")
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.post("/api/generate/image")
def api_generate_image(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return _guarded(lambda p: runner.submit_video({**_flatten(p), "mode": "image"}, RUNTIME), payload or {})


@router.post("/api/queue/image")
def api_queue_image(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return _guarded(lambda p: runner.enqueue_video({**_flatten(p), "mode": "image"}, QUEUE), payload or {})


@router.post("/api/generate/swap")
def api_generate_swap(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return _guarded(lambda p: runner.submit_video({**_flatten(p), "mode": "swap"}, RUNTIME), payload or {})


@router.post("/api/queue/swap")
def api_queue_swap(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return _guarded(lambda p: runner.enqueue_video({**_flatten(p), "mode": "swap"}, QUEUE), payload or {})


# ---------------- 队列 ----------------
def _queue_view(item: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """队列项存的是「引擎参数 + 页面参数 + 产物路径」三层，这里拍平成页面能直接用的形状。

    页面按 prompt / seed / params 读；不拍平的话详情面板只能看到一堆子对象。
    """
    params = item.get("params") or {}
    eff = params.get("effective") or {}
    ui = params.get("ui_params") or {}
    merged = dict(eff)
    merged.update(ui)
    view = {
        "id": str(item.get("id") or ""),
        "kind": str(item.get("kind") or "video"),
        "title": str(item.get("title") or ""),
        "prompt": str(eff.get("prompt") or ""),
        "seed": eff.get("seed", -1),
        "params": merged,
        "out_name": str(params.get("out_name") or ""),
        "created_at": str(item.get("created_at") or ""),
        "status": item.get("status") or "",
        "progress_text": item.get("progress_text") or "",
        "started_at": item.get("started_at") or "",
        "elapsed_sec": item.get("elapsed_sec") or 0,
    }
    return view


@router.get("/api/queue")
def api_queue() -> dict[str, typing.Any]:
    snap = QUEUE.snapshot()
    # 跑着的那条：把引擎侧的真实进度、开始时间、耗时并进去，队列卡才不会一直显示「—」
    active = snap.get("active")
    if isinstance(active, dict):
        view = _queue_view(active)
        live = RUNTIME.snapshot()
        if live.get("running"):
            started = float(live.get("started_at") or 0)
            view.update({
                "title": live.get("title") or view["title"],
                "kind": live.get("task_type") or view["kind"],
                "progress_text": live.get("progress_text") or "",
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started)) if started else "",
                "elapsed_sec": live.get("elapsed") or 0,
                "status": "running",
            })
        else:
            view.setdefault("status", "running")
        snap["active"] = view
    snap["pending"] = [_queue_view(x) for x in (snap.get("pending") or [])]
    return snap


@router.post("/api/queue/pause")
def api_queue_pause(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return QUEUE.pause(bool(payload.get("paused", True)))


@router.post("/api/queue/clear")
def api_queue_clear() -> dict[str, typing.Any]:
    return QUEUE.clear()


@router.post("/api/queue/{item_id}/reorder")
def api_queue_reorder(item_id: str, payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    pos = payload.get("position") if "position" in payload else None
    dlt = payload.get("delta") if "delta" in payload else None
    return QUEUE.reorder(item_id, str(payload.get("direction", "")), pos, dlt)


@router.post("/api/queue/{item_id}/remove")
def api_queue_remove(item_id: str) -> dict[str, typing.Any]:
    return QUEUE.remove(item_id)


@router.get("/api/presets")
def api_presets() -> dict[str, typing.Any]:
    """引擎预设清单：给「引擎预设」下拉用，只读。"""
    from ..jobkit import presets as presetkit

    items = presetkit.list_all()
    items.sort(key=lambda one: (one["name"] != "default", one["name"]))
    return {"ok": True, "items": items, "count": len(items),
            "dirs": [str(d) for d in presetkit.dirs()]}
