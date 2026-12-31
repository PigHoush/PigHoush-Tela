"""把页面里的参数整理成引擎能吃的请求。

页面上三个模块共用一套扁平参数，字段名和取值带着界面语汇（auto / none / 4mp /
lora 一个字符串……）。这一层负责把这些语汇翻成统一的请求形状，plan 只管排参数、
拼命令行，不再猜界面。

本模块不改磁盘、不碰任务，只做转换，任何一条转换都可在预览里回读。
"""

import json, re, typing

from . import quant as quantkit, refwin, swapkit

LORA_AUTO = {"", "auto", "none"}


def _num(value: typing.Any, default: float = 0.0) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _mp(value: typing.Any, default: str = "") -> str:
    """'4mp' / '0.98' / 'auto' → plan 里的像素档字符串。"""
    text = str(value or "").strip().lower()
    if text.endswith("mp"):
        text = text[:-2]
    if text in ("", "auto"):
        return default
    num = _num(text, -1)
    if num <= 0:
        return default
    return f"{num:g}"


def _as_list(raw: typing.Any) -> list[typing.Any]:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                got = json.loads(text)
                return got if isinstance(got, list) else []
            except Exception:
                return []
        return [text]
    return []


def _lora_spec(name: str, strength: typing.Any) -> dict[str, typing.Any]:
    return {"name": name.strip(), "strength": _num(strength, 1.0)}


def _lora_stack(payload: dict[str, typing.Any]) -> list[dict[str, typing.Any]]:
    """页面把 LoRA 放在几个不同字段里，统一收成 [{name, strength}]。"""
    stack: list[dict[str, typing.Any]] = []
    for item in _as_list(payload.get("lora")):
        if isinstance(item, dict) and item.get("name"):
            stack.append(_lora_spec(str(item["name"]), item.get("strength", 1.0)))
        elif isinstance(item, str) and item.strip().lower() not in LORA_AUTO:
            stack.append(_lora_spec(item, payload.get("lora_strength", 1.0)))
    second = str(payload.get("lora2") or "").strip()
    if second and second.lower() not in LORA_AUTO:
        stack.append(_lora_spec(second, payload.get("lora2_strength", 0.8)))
    for item in _as_list(payload.get("extra_loras")):
        # 页面「多加两个 LoRA」发的是 [{"file": 名, "strength": 强度}]；
        # 老脚本发的是 "名:强度" 字符串，两种都收
        if isinstance(item, dict):
            name = str(item.get("file") or item.get("name") or item.get("lora") or "").strip()
            if name:
                stack.append(_lora_spec(name, item.get("strength", item.get("lora_strength", 1.0))))
            continue
        text = str(item or "").strip()
        if not text:
            continue
        parts = text.rsplit(":", 1)
        if len(parts) == 2 and _num(parts[1], -1) >= 0:
            stack.append(_lora_spec(parts[0], parts[1]))
        else:
            stack.append(_lora_spec(text, 1.0))
    return [x for x in stack if x["name"].lower() not in LORA_AUTO]


AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".opus")


def _is_audio(path: typing.Any) -> bool:
    return str(path or "").strip().lower().endswith(AUDIO_EXTS)


def _audio_slots(payload: dict[str, typing.Any]) -> list[str]:
    """多参组里塞进来的音频路径（按槽位顺序）。"""
    out: list[str] = []
    for one in _as_list(payload.get("ref_items")) + _as_list(payload.get("ref_images")):
        path = one.get("path") if isinstance(one, dict) else one
        if _is_audio(path) and str(path).strip() not in out:
            out.append(str(path).strip())
    return out


def _audio_file(payload: dict[str, typing.Any], span: str = "") -> str:
    """独立音轨路径；页面填了「取哪一段」就按引擎口径接成 `路径:起-止`。

    只管页面那个单独的「外部音轨」输入；参考音频槽走 `--ref`，不占 `--audio`，
    否则同一条音频既当音轨又当音色参考，等于发了两遍。
    """
    explicit = str(payload.get("audio_file") or "").strip()
    if not explicit:
        return ""
    return refwin.with_span(explicit, span)


def _audio_mode(payload: dict[str, typing.Any], mode: str) -> str:
    """音频三态，三种来源各自归位。

    - 独立音轨（外部音轨输入框）：`--audio <路径>`，驱动整段音轨，不产生 `<Audio n>`；
    - 参考音频槽 1..3：按提交顺序进 `--ref`，成为 `<Audio 1..N>`，音轨模式固定 generate；
    - 都没填：按模块兜默认（视频生成音轨、角色替换继承原声、生图静音）。
    """
    explicit = str(payload.get("audio_mode") or "").strip()
    if str(payload.get("audio_file") or "").strip():
        return "custom_file" if explicit in ("", "auto", "custom_file") else explicit
    if explicit == "none":
        return "none"
    if _audio_slots(payload):
        return "generate"
    if explicit in ("generate", "forced", "custom_file"):
        return explicit
    return {"video": "generate", "swap": "forced"}.get(mode, "none")


def _audio_ref_specs(payload: dict[str, typing.Any]) -> list[str]:
    """参考音频槽 → `--ref` 列表：顺序即 `<Audio 1..N>` 的编号顺序。

    音频不吃像素档、窗范围与 `:prompt`（引擎会直接拒），所以只发裸路径。
    已经填了独立音轨时不再发，避免同一条音频被驱动两遍。
    """
    if str(payload.get("audio_file") or "").strip():
        return []
    if str(payload.get("audio_mode") or "").strip() == "none":
        return []
    return list(_audio_slots(payload))


def _refs(payload: dict[str, typing.Any], mode: str,
          wins: dict[int, str] | None = None, size: str = "",
          prompt_only: set[int] | None = None) -> list[str]:
    """参考素材按引擎的 `路径:像素档` 写法拼好，顺序即槽位顺序。

    页面有三条来源：单图槽（ref_image）、多参组（ref_items）、生图的参考排布
    （ref_images）。视频模式三处都要收，且同一张图不重复占槽。
    """
    specs: list[str] = []
    seen: set[str] = set()
    # 页面「素材生效范围」里写的窗号：1=0-3; 3=5，按 1 起的槽位号对应
    wins = wins or {}
    prompt_only = prompt_only or set()

    def add(path: typing.Any, cap: str = "") -> None:
        text = str(path or "").strip()
        if not text or text.startswith("<") or text in seen:
            return
        # 音频不进图片/视频这一排：带上像素档会被当图去编码，统一放到末尾按槽位补
        if _is_audio(text):
            return
        seen.add(text)
        spec = f"{text}:{cap}" if cap else text
        slot = len(specs) + 1
        spec = refwin.with_window(spec, slot, wins)
        spec = refwin.with_prompt(spec, slot, prompt_only)
        specs.append(spec)

    if mode == "swap":
        # 槽位顺序与尺寸标注由 swapkit 唯一决定，这里只取结果
        return swapkit.slots(payload)[0]

    if mode == "video":
        single = payload.get("ref_image")
        if isinstance(single, str):
            add(single, size)
        for one in _as_list(payload.get("ref_items")) + _as_list(payload.get("ref_images")):
            path = one.get("path") if isinstance(one, dict) else one
            add(path, size)
        # 参考音频排在图与视频之后：命令行里 `--ref` 的顺序就是 `<Audio 1..N>` 的编号
        for path in _audio_ref_specs(payload):
            if path not in seen:
                seen.add(path)
                specs.append(path)
        return specs

    for one in _as_list(payload.get("ref_images")):
        path = one.get("path") if isinstance(one, dict) else one
        add(path, size)
    return specs


def _guide_aspect(path: str) -> str:
    """角色替换时优先按引导片的真实宽高比来定画幅。"""
    return swapkit.guide_aspect(path)


def _swap_prompt(payload: dict[str, typing.Any]) -> str:
    return swapkit.compose_prompt(payload)


def _seconds(payload: dict[str, typing.Any], mode: str, guide: str) -> float:
    if mode == "swap":
        return swapkit.duration(payload, guide)
    return _num(payload.get("seconds"), 0)


def _quant(value: typing.Any, default: str) -> str:
    text = str(value or "").strip().lower()
    return default if text in ("", "auto") else text


def _quant_for_checkpoint(name: str) -> tuple[str, bool]:
    """底座自己带的量化方式不能乱改；判定表放在 jobkit.quant，和命令拼装共用一份。"""
    return quantkit.for_checkpoint(name)


def _extend_specs(payload: dict[str, typing.Any]) -> list[str]:
    """续接锚点：一条片子可以挂多段，按顺序拼成
    `路径[:帧数][:at=N][:head|:tail][:no-audio][:soft]`。

    引擎的这个参数是「锁住上一段画面与音轨，接着往后拍」，和素材组里抽末帧
    再喂首帧不是一回事：抽帧会做一次有损中间步，音轨还会断。

    方向要显式写出来：引擎对**视频**的裸 `路径:帧数` 取的是**头部**，
    续接的语义却是「接上一段的结尾」，不写方向就会取错一整段。
    依据是上游 0.6.x `extend_uses_tail()`（encode.cpp）：`:tail` 才返回 true，
    `:head` 返回 false，未指定时视频恒为 false，只有 latent 中转才看 `at` 正负。
    所以这里缺省按 `tail` 发；用户显式选 `auto` 才把方向交回引擎。
    """
    out: list[str] = []
    for raw in _as_list(payload.get("extend_items")):
        if isinstance(raw, dict):
            path = str(raw.get("path") or "").strip()
            frames = int(_num(raw.get("frames"), 0))
            at = int(_num(raw.get("at"), 0))
            no_audio = bool(raw.get("noAudio"))
            soft = bool(raw.get("soft"))
            anchor = str(raw.get("anchor") or "").strip().lower()
        else:
            path = str(raw or "").strip()
            frames = at = 0
            no_audio = soft = False
            anchor = ""
        if not path:
            continue
        if anchor not in ("tail", "head", "auto"):
            anchor = "tail"
        spec = path
        if frames > 0:
            spec += f":{frames}"
        if at:
            spec += f":at={at}"
        if anchor != "auto":
            spec += f":{anchor}"
        if no_audio:
            spec += ":no-audio"
        if soft:
            spec += ":soft"
        out.append(spec)
    # 兜底（1.0.15）：有的调用方（素材组链、外部脚本）直接把拼好的规格串放进
    # `extends`，而不是 `extend_items`。1.0.12–1.0.14 期间这里只认后者，前者会被
    # 整个覆盖成空——命令里没有 `--extend`，界面上却显示「续接已开启」，产物各拍
    # 独立生成（真机实测接缝 PSNR y 只有 20.7 dB）。所以这里两种键名都认，
    # 同一路径只留一条，避免两边都写时重复挂锚点。
    for raw in _as_list(payload.get("extends")):
        spec = str(raw or "").strip()
        if not spec or spec in out:
            continue
        # 已经自带方向或开关的串原样发；只有路径（或只有帧数）就按缺省方向补 tail
        if (re.search(r":(?:tail|head|auto)(?=$|:)", spec) or ":no-audio" in spec
                or ":soft" in spec or ":at=" in spec):
            out.append(spec)
        else:
            out.append(spec + ":tail")
    return out


def _dials(payload: dict[str, typing.Any]) -> list[str]:
    """steering 向量：页面给数组，命令行逐个 --dial，支持 `名字:强度:hold`。"""
    out: list[str] = []
    for one in _as_list(payload.get("dials")):
        text = str(one or "").strip()
        if text:
            out.append(text)
    return out


def to_request(task: str, payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """页面参数 → 统一请求。task 决定模块，payload 里的 mode 只是界面档位。"""
    mode = task if task in ("video", "image", "swap") else str(payload.get("mode") or "video")
    cfg = payload.get("_cfg") or {}
    # 素材生效范围先解析：写错不在这里抛，作为诊断带下去，预览里能看见
    wins, span, ref_size, asset_notes = refwin.scan_assets(payload)
    # 说明性提示（「续接与首帧互斥」这类）走单独一列：
    # 它们不是写错，不能当 E_ASSET_SCOPE 拦提交
    asset_infos: list[str] = []
    # 「只进提示词编码器」的槽位：写错同样只当诊断带下去，不在预览阶段炸 500
    prompt_only: set[int] = set()
    try:
        prompt_only = refwin.parse_prompt_only(payload.get("ref_prompt_only"))
    except ValueError as err:
        asset_notes.append(str(err))
    # 步数：生图页 0 就是「原生步数」，这一层不能悄悄改成 25，否则面板写 0、命令里却发 25
    steps_in = int(_num(payload.get("steps"), 0))
    if mode == "video" and _audio_slots(payload) and str(payload.get("audio_file") or "").strip():
        asset_infos.append(
            "已经填了独立音轨：参考音频槽这次不参与 <Audio> 编号，想按 <Audio 1..N> 走就先清空外部音轨"
        )
    if mode == "video" and _audio_slots(payload) and str(payload.get("audio_mode") or "").strip() == "none":
        asset_infos.append("选了静音输出：参考音频槽这次不参与 <Audio> 编号")
    req: dict[str, typing.Any] = {
        "mode": mode,
        "prompt": str(payload.get("prompt") or ""),
        "prompt_negative": str(payload.get("prompt_neg") or ""),
        "aspect": str(payload.get("aspect") or cfg.get("default_aspect") or "16:9"),
        "mp": _mp(payload.get("megapixels") if mode == "image" else payload.get("mp"),
                  _mp(cfg.get("default_mp"), "0.7")),
        # 显式像素尺寸（宽x高）：贴合原图走这条，压过档位表与 mp。
        # 以前这里没有这个键，req["size"] 半路被吃掉，plan.resolve_size 的 explicit 通道等于空转
        "size": str(payload.get("size") or "").strip(),
        "steps": steps_in if mode == "image" else (steps_in or 25),
        "cfg": _num(payload.get("cfg"), 1.0),
        "seed": int(_num(payload.get("seed"), -1)),
        # 不在这里补 euler：空 = 用户没选，交给 plan 按 LoRA 家族定（pika 6 步要 lcm）
        "sampler": str(payload.get("sampler") or "").strip(),
        "shift": str(payload.get("shift") or "").strip(),
        "lora": _lora_stack(payload),
        "audio_mode": _audio_mode(payload, mode),
        "audio_file": _audio_file(payload, span),
        "ref_images": _refs(payload, mode, wins, ref_size, prompt_only),
        "_asset_notes": asset_notes,
        "_asset_infos": asset_infos,
        "ref_windows": str(payload.get("ref_windows") or "").strip(),
        "ref_prompt_only": ",".join(str(n) for n in sorted(prompt_only)),
        "audio_span": str(payload.get("audio_span") or "").strip(),
        "crf": int(_num(payload.get("crf"), 16)),
        # 底部安全区处理（壳层成片后处理，不进引擎命令）：crop=裁掉 / bar=遮黑
        "safe_crop_pct": _num(payload.get("safe_crop_pct"), 0),
        "safe_crop_mode": str(payload.get("safe_crop_mode") or "crop").strip().lower(),
        "pix_fmt": str(payload.get("pix_fmt") or "yuv420p"),
        "video_codec": str(payload.get("video_codec") or "").strip().lower(),
        "video_preset": str(payload.get("video_preset") or "").strip().lower(),
        "extra_args": _as_list(payload.get("extra_args")),
        "checkpoint": "" if str(payload.get("checkpoint") or "") in ("", "auto") else str(payload.get("checkpoint")),
        "quant_dit": _quant(payload.get("dit_quant"), ""),
        "quant_vae_dec": _quant(payload.get("vae_dec_quant"), "int8"),
        "quant_vae_enc": _quant(payload.get("vae_enc_quant"), ""),
        "quant_attn": _quant(payload.get("attn_quant"), ""),
        "text_encoder": "" if str(payload.get("text_encoder") or "") in ("", "auto") else str(payload.get("text_encoder")),
        "upscaler": "" if str(payload.get("upscaler") or "") in ("", "off", "auto") else str(payload.get("upscaler")),
        "upscale_scale": int(_num(payload.get("upscale_scale"), 2) or 2),
    }

    if not req["quant_dit"]:
        guess, guessed_int4 = _quant_for_checkpoint(req["checkpoint"])
        req["quant_dit"] = guess or ""
        req["_quant_from_ckpt"] = bool(guess)
        req["_quant_int4_to_w4a8"] = bool(guessed_int4)
        # 页面选的是 auto 时这里还认不出底座，量化留给 plan 按解析出的真底座定
        req["_quant_auto"] = not bool(guess)

    if mode == "swap":
        req["prompt"] = _swap_prompt(payload)
        # 原始槽位字段原样带上：swapkit 校验钉住帧张数时要按同一份槽位重算
        req["role_image"] = str(payload.get("role_image") or "")
        req["extra_ref_images"] = [str(x).strip() for x in _as_list(payload.get("extra_ref_images")) if str(x).strip()]
        req["guide_video"] = str(payload.get("guide_video") or "")
        req["guide_mp"] = str(payload.get("guide_mp") or "auto")
        req["swap_engine"] = str(payload.get("swap_engine") or "ref2va")
        req["view_mode"] = str(payload.get("view_mode") or "single")
        req["remake"] = swapkit.is_remake(payload)
        req["remake_flag"] = swapkit.is_remake_flag(payload)
        req["pins"] = str(payload.get("pins") or "")
        req["start_sec"] = _num(payload.get("start_sec"), 0)
        req["keyframe_until"] = _num(payload.get("keyframe_until"), 0.9)
        req["ref_mask"] = str(payload.get("ref_mask") or "")
        req["ref_tokens"] = str(payload.get("ref_tokens") or "full")
        req["keep_bg"] = payload.get("keep_bg") is not False
        aspect = _guide_aspect(req["guide_video"])
        if aspect and req["aspect"] == "auto":
            req["aspect"] = aspect
        if req["aspect"] == "auto":
            # 探测不到原片方向时按竖版兜底：换人的输入基本都是人像竖片，
            # 兜成 16:9 会把人裁进横条里（预览同口径）。
            req["aspect"] = "9:16"

    if mode == "image":
        req["image_vae"] = "" if str(payload.get("image_vae") or "") in ("", "auto") else str(payload.get("image_vae"))
        req["denoise"] = _num(payload.get("denoise"), 0.75)

    req["seconds"] = _seconds(payload, mode, req.get("guide_video", ""))

    req["first_frame"] = "" if str(payload.get("first_frame") or "").startswith("<") else str(payload.get("first_frame") or "")
    req["last_frame"] = "" if str(payload.get("last_frame") or "").startswith("<") else str(payload.get("last_frame") or "")
    req["canvas"] = "" if str(payload.get("canvas") or "").startswith("<") else str(payload.get("canvas") or "")
    req["mask"] = "" if str(payload.get("mask") or "").startswith("<") else str(payload.get("mask") or "")
    if mode != "image":
        req["denoise"] = _num(payload.get("denoise"), 0.55)

    # 参考模组与采样开关：页面给字符串数组，命令行逐个 --refmod
    req["refmods"] = [x for x in (str(y or "").strip() for y in _as_list(payload.get("refmods"))) if x]
    req["knots"] = str(payload.get("knots") or "").strip()
    req["diff_diffusion"] = str(payload.get("diff_diffusion") or "auto")
    req["facefix"] = payload.get("facefix") is True
    req["ref_vlm_drop"] = str(payload.get("ref_vlm_drop") or "").strip()
    # 步间缓存与 Spark 分块复用：引擎有真开关，直接透传，归一与校验交给 plan
    req["step_cache"] = str(payload.get("step_cache") or "off").strip()
    # 跳步保护（引擎 0.6.3 的 tea/taylor 跳步会打乱采样器历史）：页面上的勾，默认 on，
    # 原样透传给 plan，由 plan 按引擎版本决定要不要降级成 off
    req["step_cache_guard"] = str(payload.get("step_cache_guard") or "on").strip().lower()
    req["spark_reblock"] = str(payload.get("spark_reblock") or "").strip()
    # Spark 的 tau / warmup / min-rows / top-k：引擎都认，原样带给 plan
    req["spark_mode"] = str(payload.get("spark_mode") or "auto").strip()
    req["spark_tau"] = payload.get("spark_tau")
    req["spark_warmup"] = payload.get("spark_warmup")
    req["spark_min_rows"] = payload.get("spark_min_rows")
    req["spark_topk"] = payload.get("spark_topk")
    # 引擎预设：与面板上的底座二选一，值可以是预设名，也可以是预设文件路径
    req["preset"] = str(payload.get("preset") or "").strip()

    # —— 整片级能力：续接 / 结构控制 / 引导 / steering / 元数据 ——
    req["extends"] = _extend_specs(payload)
    if req["extends"] and (req["first_frame"] or req["last_frame"]):
        asset_infos.append("续接锚点已锁上一段首帧位置：首帧/末帧这次不参与")
        req["first_frame"] = ""
        req["last_frame"] = ""
    req["controlnet"] = str(payload.get("controlnet") or "").strip()
    req["control"] = "" if str(payload.get("control") or "").startswith("<") else str(payload.get("control") or "").strip()
    if req["control"] and req["controlnet"] in ("", "off", "none"):
        asset_infos.append("选了控制媒体但没挂 ControlNet 补丁：控制不生效，补丁要先选上")
        req["control"] = ""
    req["guidance"] = str(payload.get("guidance") or "").strip()
    req["slg"] = str(payload.get("slg") or "").strip()
    if req["guidance"] and req["cfg"] <= 1.0:
        asset_infos.append("合成引导要 CFG 大于 1.0 才生效：当前 CFG 是 %s，这一项这次不发" % f"{req['cfg']:g}")
        req["guidance"] = ""
    if req["slg"] and req["cfg"] <= 1.0:
        asset_infos.append("跳层引导要 CFG 大于 1.0 才生效：这次不发")
        req["slg"] = ""
    req["dials"] = _dials(payload)
    req["metadata"] = str(payload.get("metadata") or "").strip().lower()
    req["render_spec_from"] = "" if str(payload.get("render_from") or "").startswith("<") else str(payload.get("render_from") or "").strip()

    req["window_mode"] = str(payload.get("window_mode") or "auto")
    req["window_frames"] = int(_num(payload.get("window_frames"), 0))
    req["window_overlap"] = int(_num(payload.get("window_overlap"), 0))
    req["window_rope"] = str(payload.get("window_rope") or "local")
    req["window_blend"] = str(payload.get("window_blend") or "auto")
    req["cuda_graph"] = str(payload.get("cuda_graph") or "auto")
    req["ref_cache"] = str(payload.get("ref_cache") or "off")
    req["dwd_adapter"] = "" if str(payload.get("dwd_adapter") or "") in ("", "auto") else str(payload.get("dwd_adapter"))
    req["gpu_limit"] = str(payload.get("gpu_limit") or "").strip()
    req["ram_budget"] = str(payload.get("ram_budget") or "").strip()
    req["swiglu_quant"] = str(payload.get("swiglu_quant") or "").strip()
    req["qkv_chunk"] = str(payload.get("qkv_chunk") or "").strip()
    # 文本精炼器驻留位置：auto（引擎默认）/ host（放内存，省 VRAM）
    req["refiner_residency"] = str(payload.get("refiner_residency") or "").strip().lower()
    req["preload_codecs"] = str(payload.get("preload_codecs") or "").strip()
    req["lora_mode"] = str(payload.get("lora_mode") or "auto")
    # 页面按子模式算出的底座角色：ckpt 留 auto 时按它挑底座，别一律挑纯文生那份
    req["prefer_role"] = str(payload.get("prefer_role") or "").strip().lower()
    req["keep_raw_prompt"] = payload.get("keep_raw_prompt") is True
    req["char_type"] = str(payload.get("char_type") or "realistic")
    if mode == "video":
        req["video_submode"] = str(payload.get("video_submode") or "standard")
        req["shots"] = _as_list(payload.get("shots"))
        req["shots_follow_first"] = payload.get("shots_follow_first") is True
    req["expert_override"] = payload.get("expert_override") is True
    # 批量：页面叫 batch_count / batch_seed_mode，界面上的 same 就是固定种子
    try:
        repeat = int(_num(payload.get("batch_count"), 1) or 1)
    except (TypeError, ValueError):
        repeat = 1
    req["repeat"] = max(1, min(10, repeat))
    seed_mode = str(payload.get("batch_seed_mode") or "increment").strip().lower()
    req["seed_mode"] = {"same": "fixed"}.get(seed_mode, seed_mode)
    # latent 中转链：链里每组都出 .safetensors，链尾统一 decode 成 mp4（见 chain.py）。
    # 这一层是白名单翻译，漏这个键的后果不是报错，而是整链静默退回 mp4 直连——
    # 2026-12-28 首轮验收就是这么白跑了一段的。
    req["latent_out"] = payload.get("latent_out") is True
    return req

