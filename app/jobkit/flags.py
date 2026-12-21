"""界面开关 → 引擎参数的唯一出口。

页面上的开关叫法和引擎命令行不是一回事：`attn_quant` 要写成 `--quant attn=fp8`，
`upscaler` 要拼成 `名字:x2`，`refmods` 是数组但命令行是逐个 `--refmod`。
这些映射以前散在 uiadapter 和 plan.build_argv 两处，改一个开关得翻两个文件。

现在只有这张表。表里只放「有值才发、没值不发」的条件参数；模型、尺寸、帧数、
种子、输出这些必发字段仍在 plan 的基础串上，不在这里重复。

新增开关的顺序：先确认 `tela render --help` 里有这个参数，再往 T_SWITCHES 加一行，
uiadapter 负责把页面字段收成同名 key。引擎没有的参数一律不加——发了只会报错。
"""

import dataclasses, typing

# 表单里「没填」的几种写法，各参数的可忽略值不一样，逐个声明，不做全局默认。
BLANK = ("",)


@dataclasses.dataclass(frozen=True)
class Switch:
    """一个字段怎么变成命令行参数。"""

    field: str
    flag: str
    skip: tuple[str, ...] = BLANK
    form: str = "value"          # value | flag | quant | upscaler
    part: str = ""               # quant 用：dit / attn / vae-video-dec …
    when: typing.Callable[[dict], bool] | None = None


def _inpaint_only(eff: dict) -> bool:
    """重绘强度只跟垫图一起用；纯文生图/文生视频发过去是噪声。"""
    return bool(eff.get("canvas"))


T_SWITCHES: tuple[Switch, ...] = (
    # —— 权重与编码器 ——
    Switch("text_encoder", "--text-encoder"),
    Switch("image_vae", "--image-vae", skip=("", "auto", "off")),
    Switch("dwd_adapter", "--dwd-adapter"),
    # —— 量化 ——
    Switch("quant_attn", "--quant", skip=("", "auto"), form="quant", part="attn"),
    Switch("quant_text", "--quant", skip=("", "auto"), form="quant", part="text"),
    Switch("quant_vae_enc", "--quant", skip=("", "auto"), form="quant", part="vae-video-enc"),
    # —— 参考 ——
    Switch("ref_tokens", "--ref-tokens", skip=("", "full")),
    Switch("ref_mask", "--ref-mask", skip=("", "off")),
    Switch("ref_vlm_drop", "--ref-vlm-drop", skip=("", "auto")),
    Switch("ref_cache", "--ref-cache", skip=("", "off")),
    # —— 采样 ——
    Switch("prompt_negative", "--prompt-neg"),
    Switch("shift", "--shift"),
    Switch("knots", "--knots"),
    # 步间缓存与 Spark 分块复用：引擎这两项有真实开关，值非法时由 plan 先归一
    Switch("step_cache", "--step-cache", skip=("", "off", "none", "auto")),
    Switch("spark_reblock", "--spark-reblock-reuse", skip=("", "auto")),
    Switch("denoise", "--denoise", when=_inpaint_only),
    Switch("diff_diffusion", "--diff-diffusion", skip=("", "auto")),
    Switch("facefix", "--facefix", form="flag"),
    # —— 显存与图 ——
    Switch("cuda_graph", "--cuda-graph", skip=("", "auto")),
    Switch("gpu_limit", "--gpu-limit", skip=("", "auto", "off")),
    Switch("ram_budget", "--ram-budget", skip=("", "auto")),
    Switch("spill_dir", "--spill-dir", skip=("", "auto")),
    Switch("swiglu_quant", "--swiglu-quant", skip=("", "auto")),
    Switch("preload_codecs", "--preload-codecs", skip=("", "auto")),
    # 文本精炼器驻留位置（0.5.21 起）：host = 放系统内存，省约 1.5 GiB 显存，H3 专用
    Switch("refiner_residency", "--refiner-residency", skip=("", "auto")),
    Switch("upscaler", "--upscaler", skip=("", "auto", "off"), form="upscaler"),
    # —— 引导与元数据 ——
    # 合成引导只在 cfg > 1.0 时有效，linear 是引擎默认，发了等于没发
    Switch("guidance", "--guidance", skip=("", "off", "linear")),
    Switch("slg", "--slg", skip=("", "off")),
    # 元数据：embed 是引擎默认；auto 表示跟随设置，不写进命令
    Switch("metadata", "--metadata", skip=("", "auto")),
    # 从成片读回参数（1:1 复现），给的是文件路径
    Switch("render_spec_from", "--from"),
)


def _one(eff: dict, sw: Switch) -> list[str]:
    value = eff.get(sw.field)
    if value is None:
        return []
    if sw.form == "flag":
        return [sw.flag] if bool(value) else []
    text = str(value).strip()
    if text in sw.skip:
        return []
    if sw.when is not None and not sw.when(eff):
        return []
    if sw.form == "quant":
        return [sw.flag, f"{sw.part}={text}"]
    if sw.form == "upscaler":
        return [sw.flag, upscaler_spec(eff, text)]
    return [sw.flag, text]


def upscaler_spec(eff: dict, name: str) -> str:
    """`--upscaler` 是一个冒号串：名字 + 倍率 + 一串可选细节。

    页面上的量化/细节/间隔/色彩校正/批/重叠/切片都挂在这一串尾巴上，
    单独发不出去；以前这里只拼了 `名字:x2`，面板上那几个旋钮等于没接。
    """
    spec = f"{name}:x{int(eff.get('upscale_scale') or 2)}"
    quant = str(eff.get("upscaler_quant") or "").strip().lower()
    if quant in ("int8", "bf16"):
        spec += f":quant={quant}"
    detail = eff.get("upscale_detail")
    if detail not in (None, "", 0) and str(detail) != "0":
        spec += f":detail={max(0.0, min(1.0, float(detail))):g}"
    interval = eff.get("upscale_interval")
    if interval not in (None, ""):
        try:
            if int(interval) > 0:
                spec += f":interval={int(interval)}"
        except (TypeError, ValueError):
            pass
    color = str(eff.get("upscale_color_fix") or "").strip().lower()
    if color in ("lab", "wavelet", "adain", "off"):
        spec += f":color-fix={color}"
    batch = eff.get("upscale_batch")
    if batch not in (None, "", 0):
        try:
            b = int(batch)
            # 引擎要 4k+1 的批大小，落到最近的一档，别让小数字被引擎拒
            b = max(1, 4 * round((b - 1) / 4) + 1)
            spec += f":batch={b}"
        except (TypeError, ValueError):
            pass
    overlap = eff.get("upscale_overlap")
    if overlap not in (None, "", 0):
        try:
            if int(overlap) > 0:
                spec += f":overlap={int(overlap)}"
        except (TypeError, ValueError):
            pass
    tile = eff.get("upscale_tile")
    if tile not in (None, "", 0):
        try:
            if int(tile) > 0:
                spec += f":tile={int(tile)}"
        except (TypeError, ValueError):
            pass
    tile_ov = eff.get("upscale_tile_overlap")
    if tile_ov not in (None, "", 0):
        try:
            if int(tile_ov) > 0:
                spec += f":tile-overlap={int(tile_ov)}"
        except (TypeError, ValueError):
            pass
    noise = eff.get("upscale_noise")
    if noise not in (None, "", 0) and str(noise) != "0":
        try:
            spec += f":noise={max(0.0, min(1.0, float(noise))):g}"
        except (TypeError, ValueError):
            pass
    seed = eff.get("upscale_seed")
    if seed not in (None, ""):
        try:
            n = int(seed)
            if n >= 0:
                spec += f":seed={n}"
        except (TypeError, ValueError):
            pass
    vae = str(eff.get("upscale_vae") or "").strip()
    if vae:
        spec += f":vae={vae}"
    return spec


def _refs(eff: dict) -> list[str]:
    """参考槽位按顺序逐个发，顺序就是画面里的 Picture 1..N。"""
    out: list[str] = []
    for ref in eff.get("ref_images") or []:
        if isinstance(ref, dict):
            ref = ref.get("path")
        text = str(ref or "").strip()
        if text:
            out += ["--ref", text]
    return out


def _refmods(eff: dict) -> list[str]:
    """参考模组：页面给的是 ["名字", "名字:0.8", "名字:0.8:2"]，逐个透传。"""
    out: list[str] = []
    for one in eff.get("refmods") or []:
        text = str(one or "").strip()
        if text:
            out += ["--refmod", text]
    return out


def _audio(eff: dict) -> list[str]:
    """音频三态：跟随生成 / 强制有声 / 指定文件。生图也显式发 none，免得引擎自配音轨。"""
    mode = str(eff.get("audio_mode") or "none")
    if mode == "custom_file":
        path = str(eff.get("audio_file") or "").strip()
        return ["--audio", path] if path else []
    if mode in ("generate", "forced", "none"):
        return ["--audio", mode]
    return []


def _frames_io(eff: dict) -> list[str]:
    """首帧、末帧、垫图、掩膜：素材类参数，有就发。"""
    out: list[str] = []
    for field, flag in (("first_frame", "--first-frame"),
                        ("last_frame", "--last-frame"),
                        ("canvas", "--canvas"),
                        ("mask", "--mask")):
        text = str(eff.get(field) or "").strip()
        if text:
            out += [flag, text]
    return out


def _remake(eff: dict) -> list[str]:
    """Remake 的钉住帧：张数必须和参考图一致，这条由 swapkit 先校验。

    Viggle 底座本身就是重制语义，只排槽位不发 `--remake`，否则两套重制逻辑打架。
    """
    if not eff.get("remake_flag"):
        return []
    out = ["--remake", "on"]
    pins = str(eff.get("pins") or "").strip()
    if pins:
        out += ["--pins", pins,
                "--keyframe-until", f"{float(eff.get('keyframe_until', 0.9)):g}"]
    return out


def _window(eff: dict) -> list[str]:
    """分窗：manual 才展开四个参数，off 明确发 0，auto 交给引擎。

    issue #16：auto 只有在 gpuplan 判定「单趟放不下、已按 || 拍数算好窗长」时，
    build_argv 才会把 `window_auto_params` 塞进 eff；这时也真把四参数发出去，
    界面说的「对齐 N 窗」才不是空话。单趟放得下的片子仍然一个字都不发。
    """
    mode = str(eff.get("window_mode") or "auto")
    frames = int(eff.get("window_frames") or 0)
    auto_pin = bool(eff.get("window_auto_params"))
    if frames and (mode == "manual" or (mode == "auto" and auto_pin)):
        blend = str(eff.get("window_blend") or ("warmup:4:5" if auto_pin else "auto"))
        return ["--window-frames", str(frames),
                "--window-overlap", str(int(eff.get("window_overlap") or 0)),
                "--window-rope", str(eff.get("window_rope") or "local"),
                "--window-blend", blend]
    if mode == "off":
        return ["--window-frames", "0"]
    return []


def _extend(eff: dict) -> list[str]:
    """续接锚点：可重复，每段一条 `路径[:帧数][:at=N][:no-audio][:soft]`。

    规格串在 uiadapter 里拼好，这里只负责逐条发出去。
    """
    out: list[str] = []
    for spec in eff.get("extends") or []:
        text = str(spec or "").strip()
        if text:
            out += ["--extend", text]
    return out


def _latent(eff: dict) -> list[str]:
    """latent 域超分：`名字[:修正项]`，例 `xxx_bf16.safetensors:6+2:size=1920x1088`。"""
    spec = str(eff.get("latent_upscaler") or "").strip()
    if not spec or spec.lower() in ("off", "none"):
        return []
    return ["--latent-upscaler", spec]


def _control(eff: dict) -> list[str]:
    """结构控制是一对参数：补丁 + 控制媒体。单挂补丁没意义，单挂媒体会被引擎拒。"""
    ckpt = str(eff.get("controlnet") or "").strip()
    media = str(eff.get("control") or "").strip()
    if not ckpt or ckpt.lower() in ("off", "none"):
        return []
    out = ["--controlnet", ckpt]
    if media:
        out += ["--control", media]
    return out


def _dials(eff: dict) -> list[str]:
    """steering 向量可重复，页面给的就是 `名字:强度[:hold]` 规格串。"""
    out: list[str] = []
    for one in eff.get("dials") or []:
        text = str(one or "").strip()
        if text:
            out += ["--dial", text]
    return out


def emit(effective: dict[str, typing.Any]) -> list[str]:
    """条件参数按固定顺序拼出来，预览和提交看到的是同一份。"""
    out: list[str] = []
    for sw in T_SWITCHES:
        out += _one(effective, sw)
    out += _refs(effective)
    out += _refmods(effective)
    out += _frames_io(effective)
    out += _remake(effective)
    out += _audio(effective)
    out += _window(effective)
    out += _latent(effective)
    out += _extend(effective)
    out += _control(effective)
    out += _dials(effective)
    for extra in effective.get("extra_args") or []:
        if isinstance(extra, str) and extra.strip():
            out.append(extra.strip())
    return out