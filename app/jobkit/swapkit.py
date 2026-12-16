"""角色替换专用：参考槽位、钉住帧、引导片画幅、提示词与时长。

角色替换在引擎里没有独立开关，全靠 `--ref` 的槽位顺序 + `--remake` + `--pins`
+ `--ref-tokens` 表达。所以「第几张图是谁」必须由这里唯一决定：页面只管
把三个路径交上来，plan 只管排参数，谁都不许自己再排一遍。

槽位约定（不做 Remake 时）：
    Picture 1  角色图        0.92mp（多图时降到 0.6mp，把分辨率预算让给动作线索）
    Picture 2+ 附加参考图    0.5mp（造型、服装、场景参考）
    最后一张   引导片        原尺寸，动作与节奏从它来

做 Remake 时原片排第一（引擎按首帧读出构图），角色图与附加图跟在后面。
"""

import pathlib
import typing

from .. import media
from .diag import Diagnosis

ROLE_CAP = "0.92mp"
ROLE_CAP_MULTI = "0.6mp"
EXTRA_CAP = "0.5mp"
MAX_EXTRAS = 8                     # 角色图 + 8 张 = 9 槽
VIEW_NEED = {"single": 1, "dual": 2, "triple": 3, "multi": 2}
IDENTITY = "同一个人物，保持参考人脸的身份与五官"
DEFAULT_PROMPT = IDENTITY + "，只更换场景与动作"

STYLE_TAIL = {
    "concise": "",
    "detailed": "，光影层次自然，动作连贯，镜头平稳",
    "cinematic": "，电影级光影，浅景深，画面稳定，动作连贯",
}
VIEW_TAIL = {
    "single": "，单个视角",
    "dual": "，正反两个视角各给一张参考",
    "triple": "，正、侧、背三个视角各给一张参考",
    "multi": "，多个视角各给一张参考，按上传顺序与人物对应",
}
BLUR_TAIL = {
    "none": "",
    "head_only": "，背景只保留头部以上，其余虚化",
    "full_body": "，整身保留，背景整体虚化",
}
# 角色类型：真人不加词（写实是默认质感），卡通与二次元要把画风说清楚，
# 否则模型按真人皮肤去渲染，出片会“像人但不是那个画风”
CHAR_TAIL = {
    "realistic": "",
    "cartoon_3d": "，卡通 3D 渲染质感，Q版比例，材质干净",
    "anime": "，二次元画风，干净的线稿与平涂上色",
}


def _path(value: typing.Any) -> str:
    text = str(value or "").strip()
    return "" if text.startswith("<") else text


def _cap(path: str, cap: str) -> str:
    return f"{path}:{cap}" if cap else path


def _mp_to_px(cap: str) -> float:
    """把 0.4 / 0.4mp / 0.92MP 统一换成像素面积。"""
    text = str(cap or "").strip().lower()
    if text.endswith("mp"):
        text = text[:-2]
    try:
        value = float(text)
    except (TypeError, ValueError):
        return 0.0
    return value * 1_000_000.0 if value > 0 else 0.0


def _even(value: float) -> int:
    return max(2, int(round(value / 2.0)) * 2)


def _shrink_guide(path: str, cap: str) -> tuple[str, list[Diagnosis]]:
    """引导片的清晰度预算。

    引擎的 `:size` 只认图片参考，视频参考带上就报 unsupported extension，
    所以这里按预算压一份小片再交上去；已经够小就原样用。
    """
    area = _mp_to_px(cap)
    if not area or media.kind_of(path) != "video":
        return path, []
    info = media.probe(path)
    width, height = int(info.get("width") or 0), int(info.get("height") or 0)
    if not width or not height:
        return path, []
    if width * height <= area * 1.05:
        return path, []
    ratio = (area / float(width * height)) ** 0.5
    tw, th = _even(width * ratio), _even(height * ratio)
    src = pathlib.Path(path)
    out = media.OUTPUTS / "cache" / f"guide_{src.stem[:40]}_{int(area) // 1000}k_{tw}x{th}.mp4"
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime and out.stat().st_size > 1024:
        return str(out), []
    ffmpeg = media.tool("ffmpeg")
    if not ffmpeg:
        return path, [Diagnosis("warn", "W_SWAP_GUIDE_NO_FFMPEG",
                                "找不到 ffmpeg，引导片没法压小，按原尺寸交上去")]
    out.parent.mkdir(parents=True, exist_ok=True)
    ok = False
    for audio in (["-c:a", "copy"], ["-an"]):
        cp = media._run([ffmpeg, "-y", "-i", path, "-vf", f"scale={tw}:{th}",
                         "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                         "-pix_fmt", "yuv420p", *audio, str(out)], timeout=300)
        if cp.returncode == 0 and out.exists() and out.stat().st_size > 1024:
            ok = True
            break
    if not ok:
        return path, [Diagnosis("warn", "W_SWAP_GUIDE_SHRINK_FAIL",
                                "引导片压小没成功，按原尺寸交上去，显存占用会更高")]
    return str(out), []


def extra_list(payload: dict[str, typing.Any]) -> list[str]:
    out: list[str] = []
    for one in payload.get("extra_ref_images") or []:
        text = _path(one.get("path") if isinstance(one, dict) else one)
        if text:
            out.append(text)
    return out


# 需要“原片排第一”的引擎：Remake 与 Viggle 两个档都用原片读构图
REMAKE_ENGINES = {"remake", "remake_swap", "remake_edit", "viggle_swap", "viggle_edit"}
# Viggle 系列固定采样：底座自带 6 步能力，页面不给改
VIGGLE_ENGINES = {"viggle_swap", "viggle_edit"}
VIGGLE_STEPS = 6
# 命令行要 `--remake on` 的引擎：Viggle 底座自己就是重制语义，再发一次会打架
REMAKE_FLAG_ENGINES = {"remake", "remake_swap", "remake_edit"}


def is_remake(payload: dict[str, typing.Any]) -> bool:
    return str(payload.get("swap_engine") or "").strip().lower() in REMAKE_ENGINES


def is_remake_flag(payload: dict[str, typing.Any]) -> bool:
    return str(payload.get("swap_engine") or "").strip().lower() in REMAKE_FLAG_ENGINES


def is_viggle(payload: dict[str, typing.Any]) -> bool:
    return str(payload.get("swap_engine") or "").strip().lower() in VIGGLE_ENGINES


def slots(payload: dict[str, typing.Any]) -> tuple[list[str], list[Diagnosis]]:
    """把三个来源排成引擎的 --ref 顺序，附带槽位数量上的诊断。"""
    role = _path(payload.get("role_image"))
    guide = _path(payload.get("guide_video"))
    extras = extra_list(payload)
    remake = is_remake(payload)
    notes: list[Diagnosis] = []

    if len(extras) > MAX_EXTRAS:
        notes.append(Diagnosis("warn", "W_SWAP_EXTRA_MANY",
                               f"附加参考图给了 {len(extras)} 张，只收前 {MAX_EXTRAS} 张",
                               {"extra_ref_images": extras[:MAX_EXTRAS]}))
        extras = extras[:MAX_EXTRAS]

    ordered: list[str] = []
    if remake:
        if not guide:
            notes.append(Diagnosis("warn", "W_SWAP_REMAKE_NO_GUIDE",
                                   "Remake 要靠原片读构图，没给原片会退化成纯参考生成"))
        guide_cap = _path(payload.get("guide_mp"))
        if guide_cap and guide_cap.lower() not in ("auto", "none"):
            shrunk, shrink_notes = _shrink_guide(guide, guide_cap)
            notes.extend(shrink_notes)
            ordered.append(shrunk)
        elif guide:
            ordered.append(guide)
        if role:
            ordered.append(role)
        ordered += extras
    else:
        if role:
            cap = ROLE_CAP_MULTI if extras else ROLE_CAP
            ordered.append(_cap(role, cap))
        ordered += [_cap(one, EXTRA_CAP) for one in extras]
        if guide:
            ordered.append(guide)

    need = VIEW_NEED.get(str(payload.get("view_mode") or "single"))
    if need is not None and role:
        have = 1 + len(extras)
        if have < need:
            notes.append(Diagnosis("warn", "W_SWAP_VIEW_FEW",
                                   f"选了 {payload.get('view_mode')} 视角，至少要 {need} 张图，现在只有 {have} 张"))
    return ordered, notes


def ref_count(payload: dict[str, typing.Any]) -> int:
    """槽位张数：pins 的项数必须和它一致。"""
    ordered, _ = slots(payload)
    return len(ordered)


def pins_for(payload: dict[str, typing.Any]) -> tuple[str, list[Diagnosis]]:
    """钉住帧逐张对应参考图；张数不符直接拦，别让引擎跑到一半才报。"""
    raw = str(payload.get("pins") or "").strip()
    if not raw:
        return "", []
    if not is_remake(payload):
        return "", [Diagnosis("warn", "W_SWAP_PINS_IDLE",
                              "没开 Remake，钉住帧不会生效，已忽略", {"pins": ""})]
    items = [x.strip() for x in raw.split(",") if x.strip() != ""]
    want = ref_count(payload)
    # 全是 none 表示「一张都不钉」：Remake 的槽位数是固定的（原片 + 角色），
    # 页面上只写一个 none 属于顺手的写法，按槽位数补足，不当作填错
    if all(one.lower() == "none" for one in items):
        return ",".join(["none"] * max(want, len(items))), []
    if len(items) != want:
        return "", [Diagnosis("error", "E_SWAP_PINS_COUNT",
                              f"钉住帧张数和参考图对不上：期望 {want} 个，收到 {len(items)} 个",
                              {"pins": ",".join(["none"] * want)})]
    return ",".join(items), []


def guide_aspect(path: str) -> str:
    """引导片的真实宽高比，取最接近的画幅档；探测不到就回空。"""
    import pathlib

    from .plan import ASPECTS

    text = _path(path)
    if not text or not pathlib.Path(text).exists():
        return ""
    try:
        info = media.probe(text)
    except Exception:
        return ""
    width = int(info.get("width") or 0)
    height = int(info.get("height") or 0)
    if width <= 0 or height <= 0:
        return ""
    want = width / height
    best, gap = "", 9.9
    for name, (rw, rh) in ASPECTS.items():
        diff = abs(rw / rh - want)
        if diff < gap:
            best, gap = name, diff
    return best


def _six_section(payload: dict[str, typing.Any]) -> str:
    """H3 六段式：画质 / 主体 / 外观 / 场景 / 镜头 / 约束，每段一句话写清楚。

    角色替换最容易崩的是"脸不像"和"背景跟原片对不上"，所以主体段固定写身份约束，
    约束段再把"不改变五官、背景如何处理"讲明白，不靠模型自己猜。
    """
    role = str(payload.get("role_desc") or "").strip()
    target = str(payload.get("target_desc") or "").strip()
    style = str(payload.get("prompt_style") or "concise")
    view = str(payload.get("view_mode") or "single")
    char = str(payload.get("char_type") or "realistic")
    view_tail = VIEW_TAIL["triple"] if bool(payload.get("is_turnaround")) else VIEW_TAIL.get(view, "")
    parts = [
        "【画质】画面清晰锐利，细节完整，噪点低" + CHAR_TAIL.get(char, ""),
        "【主体】" + DEFAULT_PROMPT,
    ]
    if role:
        parts.append("【外观】" + role)
    parts.append("【场景】" + (target or "沿用参考片的场景、光线与时间"))
    parts.append("【镜头】" + (view_tail.lstrip("，") or "单个视角") + STYLE_TAIL.get(style, ""))
    cons = ["保持参考片的动作与运镜"]
    cons.append("背景与参考片一致" if payload.get("keep_bg") is not False else "允许替换背景以匹配场景")
    blur = BLUR_TAIL.get(str(payload.get("blur_mode") or "none"), "")
    if blur:
        cons.append(blur.lstrip("，"))
    cons.append("不改变五官、脸型与年龄")
    parts.append("【约束】" + "，".join(cons))
    return "".join(p + "。" for p in parts)


def compose_prompt(payload: dict[str, typing.Any]) -> str:
    """提示词：自定义优先，否则角色 + 目标描述，再按风格、视图、背景挂后缀。"""
    custom = str(payload.get("custom_prompt") or "").strip()
    if custom:
        return custom
    style = str(payload.get("prompt_style") or "concise")
    if style == "h3_6section":
        return _six_section(payload)
    bits: list[str] = []
    role = str(payload.get("role_desc") or "").strip()
    target = str(payload.get("target_desc") or "").strip()
    if role or target:
        # 只写「穿黑风衣的男人」这类描述时，引擎会把它当成「画一个这样的人」，
        # 参考脸就守不住了。身份这句放最前面，描述排在它后面当补充。
        bits.append(IDENTITY)
    if role:
        bits.append(role)
    if target:
        bits.append(target)
    if not bits:
        return DEFAULT_PROMPT
    body = "，".join(bits)
    body += CHAR_TAIL.get(str(payload.get("char_type") or "realistic"), "")
    body += STYLE_TAIL.get(str(payload.get("prompt_style") or "concise"), "")
    if bool(payload.get("is_turnaround")):
        body += VIEW_TAIL["triple"]
    else:
        body += VIEW_TAIL.get(str(payload.get("view_mode") or "single"), "")
    if payload.get("keep_bg") is False:
        body += "，允许替换背景以匹配目标场景"
    body += BLUR_TAIL.get(str(payload.get("blur_mode") or "none"), "")
    return body


def guide_seconds(guide: str) -> float:
    """引导片真实时长；探不到就返回 0，由调用方决定兜底。"""
    text = _path(guide)
    if not text:
        return 0.0
    try:
        return float(media.probe(text).get("duration") or 0)
    except Exception:
        return 0.0


def guide_audio(guide: str) -> bool | None:
    """引导片有没有音轨；探不到返回 None（不猜）。"""
    text = _path(guide)
    if not text:
        return None
    try:
        got = media.probe(text)
    except Exception:
        return None
    if not got.get("ok"):
        return None
    return bool(got.get("has_audio"))


def duration(payload: dict[str, typing.Any], guide: str) -> float:
    """角色替换时长：预览默认 5 秒，但引导片本身更短就以引导片的长度为准。

    原片只有 1 秒却按 5 秒要，等于让引擎凭空编 4 秒内容，又贵又不像原片。
    duration_mode=custom 时直接用面板填的秒数（clip_duration），不猜。
    """
    got = guide_seconds(guide)
    mode = str(payload.get("duration_mode") or "preview_5s")
    if mode == "custom":
        try:
            want = float(str(payload.get("clip_duration") or 0))
        except (TypeError, ValueError):
            want = 0.0
        if want > 0:
            return min(600.0, max(0.5, want))
    if mode == "preview_5s":
        return min(5.0, got) if got > 0 else 5.0
    try:
        clip = float(str(payload.get("clip_duration") or 0))
    except (TypeError, ValueError):
        clip = 0.0
    if clip > 0:
        return clip
    return got if got > 0 else 15.0


def start_sec(payload: dict[str, typing.Any]) -> tuple[float, list[Diagnosis]]:
    """起点偏移：从原片第几秒开始用。

    引擎没有「从第 N 秒起」的参数，所以这里只取值，真正的切片段由落盘那一步
    用本机 ffmpeg 做，切完把引导片换成新片段再交给引擎。
    """
    try:
        start = float(str(payload.get("start_sec") or 0))
    except (TypeError, ValueError):
        _bad = payload.get("start_sec")
        del _bad
        start = 0.0
    if start < 0:
        start = 0.0
    return start, []