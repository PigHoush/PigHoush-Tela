"""口型合成：形象档的主静帧 + 一条外面拉进来的音频 → 会说话的视频。

这一环工具自己不产音频，只认「你把什么音频拉进来，画面就按这条音频说话」：
音频来源三种——本地文件、资产库里的音频资产、形象档自带的 ref.wav，
统一走引擎的 `--audio <wav>`（audio_mode=custom_file）驱动整段音轨。

帧数按音频时长**向上**吸到 17k+5 网格：宁可多出几帧静音，也不切掉尾字。
主静帧同时当首帧与参考图 `<Picture 1>`——首帧定「从这张脸开口」，
参考图定「整段别换人」。
"""

import math, pathlib, typing

from . import assets, media
from .paths import FPS, FRAME_FLOOR, FRAME_MAX, FRAME_STEP, from_portable, media_url

MIN_SECONDS = 1.0            # 太短引擎会丢音轨，先拦住
WARN_SECONDS = FRAME_MAX / float(FPS)   # 单窗上限（约 21.5 秒），再长要分窗跑

DEFAULT_PROMPT = (
    "<Picture 1> 里的人物正面面对镜头说话：五官、发型、衣着与参考图完全一致；"
    "口型与音轨逐字对齐，语速自然，表情与语气同步变化；"
    "机位、景别与背景保持参考图原样，光线自然稳定，画面不抖动、不变形、不换人。"
)


def frames_for(seconds: float) -> int:
    """音频时长 → 合法帧数（17k+5，向上取，不短于音频）。"""
    need = max(MIN_SECONDS, float(seconds or 0)) * FPS
    k = max(1, int(math.ceil((need - FRAME_FLOOR) / float(FRAME_STEP) - 1e-9)))
    return FRAME_FLOOR + k * FRAME_STEP


def _num(raw, default: float, low: float, high: float) -> float:
    try:
        got = float(raw)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, got))


def _avatar(asset_id: str) -> tuple[dict, pathlib.Path, int]:
    """取形象档与它的主静帧（口型默认用这张）。"""
    item = assets.asset_find(str(asset_id or "").strip())
    if not item:
        raise ValueError("没有这条形象档，先去第 1 步入档")
    if item.get("kind") != "avatar":
        raise ValueError("这不是形象档（要第 1 步入档出来的那种）")
    frames = item.get("images") or []
    if not frames:
        raise ValueError("这条形象档没有帧，重新入档一次")
    av = item.get("avatar") or {}
    pos = int(av.get("pick") or 0)
    pos = pos if 0 <= pos < len(frames) else 0
    still = pathlib.Path(from_portable(str(frames[pos].get("path") or "")))
    if not still.is_file():
        raise ValueError(f"主静帧找不到：{still}")
    return item, still, pos


def _source(payload: dict[str, typing.Any]) -> tuple[dict, pathlib.Path, dict | None]:
    """形象来源：任意一张图优先（image / image_asset），没有再退回形象档主静帧。

    口径：图就是图，工具不裁不拆、不判视图——给几张脸都行，只要是你想让它开口的那张。
    返回 (对外报的形象信息, 静帧路径, 所属资产或 None)。
    """
    raw = str(payload.get("image") or "").strip()
    if raw:
        still = pathlib.Path(from_portable(raw))
        if not still.is_file():
            raise ValueError(f"图不存在：{still}")
        if media.kind_of(still.name) != "image":
            raise ValueError("这不是图片文件（png / jpg / webp）")
        info = {"id": "", "name": still.stem, "pick": 0,
                "image": str(still), "image_url": media_url(str(still))}
        return info, still, None

    asset_id = str(payload.get("image_asset") or "").strip()
    if asset_id:
        item = assets.asset_find(asset_id)
        if not item:
            raise ValueError("这张图所在的资产不在了，刷新一下资产库")
        frames = item.get("images") or []
        if not frames:
            raise ValueError(f"「{item.get('name') or asset_id}」里没有图")
        idx = int(_num(payload.get("image_index"), 0, 0, max(0, len(frames) - 1)))
        still = pathlib.Path(from_portable(str(frames[idx].get("path") or "")))
        if not still.is_file():
            raise ValueError(f"这张图找不到：{still}")
        info = {"id": item.get("id"), "name": item.get("name"), "pick": idx,
                "image": str(still), "image_url": media_url(str(still))}
        return info, still, item

    item, still, pos = _avatar(str(payload.get("avatar") or ""))
    info = {"id": item.get("id"), "name": item.get("name"), "pick": pos,
            "image": str(still), "image_url": media_url(str(still))}
    return info, still, item


def _as_audio(path: pathlib.Path) -> pathlib.Path:
    if not path.is_file():
        raise ValueError(f"音频不存在：{path}")
    if media.kind_of(path.name) != "audio":
        raise ValueError("这不是音频文件（wav / mp3 / m4a / flac / ogg）")
    return path


def audio_of(payload: dict[str, typing.Any], item: dict | None) -> tuple[pathlib.Path, str]:
    """音频三选一：本地路径 / 资产库音频资产 / 形象档的 ref.wav。返回 (路径, 来源说明)。"""
    raw = str(payload.get("audio") or "").strip()
    if raw:
        path = _as_audio(pathlib.Path(from_portable(raw)))
        return path, path.name

    asset_id = str(payload.get("audio_asset") or "").strip()
    if asset_id:
        hit = assets.asset_find(asset_id)
        if not hit:
            raise ValueError("选的音频资产不在了，刷新一下资产库")
        clip = (hit.get("audio") or {}).get("path") or ""
        if not clip:
            raise ValueError(f"「{hit.get('name') or asset_id}」里没有音频")
        path = _as_audio(pathlib.Path(from_portable(str(clip))))
        return path, f"{hit.get('name') or asset_id} / {path.name}"

    if payload.get("use_ref", True) and item:
        clip = (item.get("audio") or {}).get("path") or ""
        if clip:
            path = _as_audio(pathlib.Path(from_portable(str(clip))))
            return path, f"形象档参考音 / {path.name}"

    raise ValueError("先拉一条音频进来：本地文件或资产库音频（形象档也能借它自带的参考音）")


# 有官方像素档的 5 个画幅：必须与 jobkit/plan.py 的 SIZE_TABLE 同一批，
# tests/unit/test_lipsync_aspect.py 会比对两边，漂了会红。
ASPECT_STEPS: dict[str, tuple[int, int]] = {
    "16:9": (16, 9), "4:3": (4, 3), "1:1": (1, 1), "3:4": (3, 4), "9:16": (9, 16),
}
# 表外但能按面积公式出像素的 4 档（plan.ASPECTS 里的其余项），显式传就照传
ASPECT_FORMULA: dict[str, tuple[int, int]] = {
    "21:9": (21, 9), "2:1": (2, 1), "3:2": (3, 2), "2:3": (2, 3),
}

SIZE_MIN = 64                # 单边下限
SIZE_MAX = 2048              # 单边上限
SIZE_MAX_PIXELS = 4_000_000  # 面积上限，超了单卡跑不动


def _nearest_aspect(w, h) -> str:
    """按宽高比就近取档。比对数距离而不是比差值，竖横两侧才对称。"""
    try:
        w = float(w)
        h = float(h)
    except (TypeError, ValueError):
        return "1:1"
    if w <= 0 or h <= 0:
        return "1:1"
    target = math.log(w / h)
    return min(ASPECT_STEPS,
               key=lambda k: abs(math.log(ASPECT_STEPS[k][0] / float(ASPECT_STEPS[k][1])) - target))


def _aspect(still: pathlib.Path) -> str:
    """按主静帧的实际比例就近取官方档：3:4 的图别再被拉成 9:16。"""
    info = media.probe(str(still))
    return _nearest_aspect(info.get("width") or 0, info.get("height") or 0)


def _align32(value: int) -> int:
    """对齐到 32，与官方档位表同一口径：--size 交给引擎前必须整好。"""
    return max(SIZE_MIN, int(math.floor(value / 32.0 + 0.5)) * 32)


def _explicit_size(payload: dict, still: pathlib.Path) -> str:
    """解析 size，返回对齐后的 `宽x高`；没给就返回空串。

    认三种写法：`1040x1330`、`1040×1330`，以及 `native`（贴合主静帧原始像素）。
    """
    raw = str(payload.get("size") or "").strip().lower().replace("×", "x").replace("*", "x")
    if not raw:
        return ""
    if raw in ("native", "fit", "原图", "跟图"):
        info = media.probe(str(still))
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if not w or not h:
            raise ValueError("读不出这张图的原始像素，没法按原图出片")
        raw = f"{w}x{h}"
    parts = raw.split("x")
    if len(parts) != 2:
        raise ValueError(f"尺寸要写成 宽x高（例如 1040x1330），收到的是「{raw}」")
    try:
        w, h = int(parts[0]), int(parts[1])
    except ValueError:
        raise ValueError(f"尺寸要写成 宽x高（例如 1040x1330），收到的是「{raw}」")
    if w < SIZE_MIN or h < SIZE_MIN:
        raise ValueError(f"尺寸太小：{w}x{h}，宽高至少要 {SIZE_MIN}")
    w, h = _align32(w), _align32(h)
    if w > SIZE_MAX or h > SIZE_MAX:
        raise ValueError(f"尺寸太大：{w}x{h}，单边最多 {SIZE_MAX}")
    if w * h > SIZE_MAX_PIXELS:
        raise ValueError(f"像素太多：{w}x{h} 约 {w * h / 1e6:.2f} MP，上限 {SIZE_MAX_PIXELS / 1e6:.0f} MP")
    return f"{w}x{h}"


def _pick_aspect(given, explicit: str, still: pathlib.Path) -> str:
    """画幅三档优先级：显式 size（像素级）> 显式 aspect（档位）> 按主静帧就近取档。

    aspect 只认白名单。表外的值（4:5、2.35:1、直接填 1040:1330）以前会被
    plan.resolve_size 静默当成 16:9，竖图秒变横片还不报错，所以这里先拦住。
    """
    given = str(given or "").strip()
    if given and given not in ASPECT_STEPS and given not in ASPECT_FORMULA:
        allowed = " / ".join(list(ASPECT_STEPS) + list(ASPECT_FORMULA))
        raise ValueError(f"画幅只认 {allowed}，收到的是「{given}」；"
                         "要按原图像素出片就传 size（例如 1040x1330 或 native）")
    if given:
        return given
    if explicit:
        w_sp, h_sp = explicit.split("x")
        return _nearest_aspect(int(w_sp), int(h_sp))
    return _aspect(still)


def build(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """校验 + 组装一份标准的视频生成请求（不含任何渲染动作）。"""
    item, still, owner = _source(payload)
    clip, audio_label = audio_of(payload, owner)

    info = media.probe(str(clip))
    if info.get("ok") is not True:
        raise ValueError(info.get("error") or "读不出音频信息")
    seconds = float(info.get("duration") or 0)
    if seconds < MIN_SECONDS:
        raise ValueError(f"音频只有 {seconds:.2f}s，太短了（至少 {MIN_SECONDS:g}s）")

    frames = frames_for(seconds)
    explicit = _explicit_size(payload, still)
    aspect = _pick_aspect(payload.get("aspect"), explicit, still)
    prompt = str(payload.get("prompt") or "").strip() or DEFAULT_PROMPT
    mp = _num(payload.get("mp"), 0.5, 0.05, 2.0)

    req: dict[str, typing.Any] = {
        "mode": "video",
        "prompt": prompt,
        "prompt_neg": str(payload.get("prompt_neg") or ""),
        "first_frame": str(still),
        "ref_image": str(still) if payload.get("ref_too", True) else "",
        "audio_mode": "custom_file",
        "audio_file": str(clip),
        "seconds": round(frames / float(FPS), 3),
        "aspect": aspect,
        "mp": mp,
        "steps": int(_num(payload.get("steps"), 25, 1, 120)),
        "cfg": _num(payload.get("cfg"), 1.0, 0.0, 20.0),
        "seed": int(_num(payload.get("seed"), -1, -1, 2 ** 31 - 1)),
        "sampler": str(payload.get("sampler") or "").strip(),
    }
    # 显式尺寸走 plan.resolve_size 的 explicit 通道，绕过档位表，出片就贴原图像素
    if explicit:
        req["size"] = explicit
    if str(payload.get("checkpoint") or "").strip() not in ("", "auto"):
        req["checkpoint"] = str(payload.get("checkpoint")).strip()
    # 取样档：口令走 off 就整条 LoRA 不挂（底座裸跑），步数/采样器由调用方给；
    # 页面上不给这些控件，是留给对比跑片和接口直调用的
    if str(payload.get("lora_mode") or "").strip():
        req["lora_mode"] = str(payload.get("lora_mode")).strip()

    warns = []
    if seconds > WARN_SECONDS:
        warns.append(f"音频 {seconds:.1f}s 会分窗跑，单条耗时长；先剪一小段试口型更划算")
    if frames / float(FPS) - seconds > 0.5:
        warns.append(f"帧数吸到 {frames} 帧（{frames / float(FPS):.2f}s），比音频长一点，尾巴是静音")

    return {
        "ok": True,
        "request": req,
        "avatar": item,
        "audio": {"path": str(clip), "name": audio_label, "seconds": round(seconds, 3),
                  "url": media_url(str(clip))},
        "frames": frames,
        "aspect": aspect,
        "size": explicit,
        "warns": warns,
    }
