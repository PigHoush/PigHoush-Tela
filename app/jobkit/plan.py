"""参数归一化 + 合法性诊断：预览与提交共用同一条路径，保证“预览即实际”。"""

import math, pathlib, re, time, typing

from ..atomicio import write_json
from .. import modelcat
from ..paths import (FPS, FRAME_MAX, FRAME_MIN, frames_ok, nearest_legal_frame,
                     snap_frames, snap_window_frames, snap_window_overlap)
from . import flags, gpuplan, lora_compat as loracompat, promptcheck, quant as quantkit, swapkit
from .diag import Diagnosis

QKV_CHUNK = "auto"   # 交给引擎按显存自己切块

ASPECTS: dict[str, tuple[int, int]] = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "4:3": (4, 3),
    "3:4": (3, 4),
    "1:1": (1, 1),
    "21:9": (21, 9),
    "2:1": (2, 1),
    "3:2": (3, 2),
    "2:3": (2, 3),
}

MP_LEVELS = {
    "0.2": 0.2, "0.3": 0.3, "0.4": 0.4, "0.5": 0.5, "0.6": 0.6, "0.7": 0.7,
    "0.8": 0.8, "0.9": 0.9, "0.98": 0.98, "1.0": 1.0, "1.2": 1.2, "1.5": 1.5,
    "1.8": 1.8, "2.0": 2.0,
}

# 视频画幅官方档位表：14 个像素档 × 5 个画幅，全部 32 对齐。
# 前端下拉显示的尺寸就是这张表，后端必须同源，否则页面写 1152×640、命令发 1088×640。
# 表外的画幅（21:9 / 2:1 / 3:2 / 2:3）没有官方档，仍按面积公式推。
SIZE_TABLE: dict[str, dict[str, str]] = {
    "0.2":  {"16:9": "608x352",   "9:16": "352x608",   "4:3": "544x416",   "3:4": "416x544",   "1:1": "448x448"},
    "0.3":  {"16:9": "736x416",   "9:16": "416x736",   "4:3": "640x480",   "3:4": "480x640",   "1:1": "544x544"},
    "0.4":  {"16:9": "864x480",   "9:16": "480x864",   "4:3": "736x544",   "3:4": "544x736",   "1:1": "640x640"},
    "0.5":  {"16:9": "960x544",   "9:16": "544x960",   "4:3": "832x640",   "3:4": "640x832",   "1:1": "736x736"},
    "0.6":  {"16:9": "1056x608",  "9:16": "608x1056",  "4:3": "928x704",   "3:4": "704x928",   "1:1": "800x800"},
    "0.7":  {"16:9": "1152x640",  "9:16": "640x1152",  "4:3": "992x736",   "3:4": "736x992",   "1:1": "864x864"},
    "0.8":  {"16:9": "1216x672",  "9:16": "672x1216",  "4:3": "1056x768",  "3:4": "768x1056",  "1:1": "896x896"},
    "0.9":  {"16:9": "1280x736",  "9:16": "736x1280",  "4:3": "1120x832",  "3:4": "832x1120",  "1:1": "960x960"},
    "0.98": {"16:9": "1344x768",  "9:16": "768x1344",  "4:3": "1184x864",  "3:4": "864x1184",  "1:1": "1024x1024"},
    "1.0":  {"16:9": "1376x768",  "9:16": "768x1376",  "4:3": "1184x896",  "3:4": "896x1184",  "1:1": "1024x1024"},
    "1.2":  {"16:9": "1504x832",  "9:16": "832x1504",  "4:3": "1280x960",  "3:4": "960x1280",  "1:1": "1120x1120"},
    "1.5":  {"16:9": "1664x928",  "9:16": "928x1664",  "4:3": "1440x1088", "3:4": "1088x1440", "1:1": "1248x1248"},
    "1.8":  {"16:9": "1824x1024", "9:16": "1024x1824", "4:3": "1568x1184", "3:4": "1184x1568", "1:1": "1376x1376"},
    "2.0":  {"16:9": "1920x1088", "9:16": "1088x1920", "4:3": "1664x1248", "3:4": "1248x1664", "1:1": "1440x1440"},
}

# 引擎认这十个；页面上的旧叫法在这里归位，认不出的走 euler 并在诊断里说明
SAMPLER_ALIAS = {
    "": "euler", "auto": "euler",
    "euler": "euler", "lcm": "lcm", "piflow": "piflow",
    "res_multistep": "res_multistep", "res_2s": "res_2s", "er_sde": "er_sde",
    "euler_ancestral": "euler_ancestral", "euler_a": "euler_ancestral",
    "dpmpp_2m": "dpmpp_2m", "dpmpp_2m_sde": "dpmpp_2m_sde", "dpmpp_3m_sde": "dpmpp_3m_sde",
    "dpm++": "dpmpp_2m", "dpm++_2m": "dpmpp_2m", "dpm++_sde": "dpmpp_2m_sde",
    "uni": "res_multistep",
}
AUDIO_MODES = {"generate", "forced", "custom_file", "none"}
WINDOW_MODES = {"auto", "off", "manual"}
STEP_CACHES = {"off", "reuse", "tea", "taylor", "reuse+tea", "reuse+taylor", "liteca"}   # 引擎 --step-cache 的取值
# 受「引擎 0.6.3 跳步打乱采样器历史」影响的那几档（reuse 只复用块、不跳步，不受影响）
STEP_CACHE_SKIP_FAMILY = {"tea", "taylor", "reuse+tea", "reuse+taylor"}
LITECA_SAMPLERS = {"euler", "piflow", "dpmpp_2m", "res_multistep"}   # liteca 只跟确定性 ODE 采样配合
SHOT_SECONDS_MAX = 30.0      # 单镜上限，和单段上限一致


def _shift_text(raw: typing.Any) -> str:
    """引擎的 --shift 要 `视频/音频` 两段；只写一个数会被拒跑，这里补齐成同值。"""
    text = str(raw or "").strip()
    if not text or "/" in text:
        return text
    return f"{text}/{text}"


def normalize_sampler(raw: typing.Any) -> tuple[str, bool]:
    """返回 (引擎采样器, 是否被改动)。空值和 auto 都落到 euler，不留 `--sampler auto`。"""
    text = str(raw or "").strip().lower()
    got = SAMPLER_ALIAS.get(text)
    if got:
        return got, (got != text or text == "")
    return "euler", True


def normalize_shots(raw: typing.Any, diags: list[Diagnosis]) -> list[dict[str, typing.Any]]:
    """故事板分镜：只留引擎认的 prompt / frames / seconds / seed。

    引擎规定每镜 `frames` 与 `seconds` 互斥，这里优先帧数、把秒数清掉并说明；
    两个都没填按 5 秒算。提示词空的镜直接丢掉，免得引擎报 shot 缺 prompt。
    """
    out: list[dict[str, typing.Any]] = []
    chain_warned = False
    if not isinstance(raw, list):
        return out
    for idx, one in enumerate(raw, start=1):
        if not isinstance(one, dict):
            continue
        prompt = str(one.get("prompt") or "").strip()
        if not prompt:
            continue
        frames = int(one.get("frames") or 0)
        seconds = float(one.get("seconds") or 0)
        if frames and seconds:
            diags.append(Diagnosis("warn", "W_SHOT_BOTH",
                                   f"第 {idx} 镜同时给了帧数和秒数，引擎只收一个，已按帧数算",
                                   {"seconds": 0}, params={"idx": f"{idx}"}))
            seconds = 0.0
        if frames:
            if not frames_ok(frames):
                fixed = nearest_legal_frame(frames)
                diags.append(Diagnosis("warn", "W_SHOT_SNAP",
                                       f"第 {idx} 镜 {frames} 帧不在 17k+5 网格上，已收到 {fixed} 帧",
                                       {"frames": fixed}, params={"idx": f"{idx}", "frames": f"{frames}", "fixed": f"{fixed}"}))
                frames = fixed
        elif seconds > 0:
            if seconds > SHOT_SECONDS_MAX:
                diags.append(Diagnosis("warn", "W_SHOT_SECONDS",
                                       f"第 {idx} 镜 {seconds:g} 秒超出单段上限，已收到 {SHOT_SECONDS_MAX:g} 秒",
                                       {"seconds": SHOT_SECONDS_MAX}, params={"idx": f"{idx}", "seconds": f"{seconds:g}", "max": f"{SHOT_SECONDS_MAX:g}"}))
                seconds = SHOT_SECONDS_MAX
        else:
            seconds = 5.0
        item: dict[str, typing.Any] = {"prompt": prompt}
        if frames:
            item["frames"] = frames
        else:
            item["seconds"] = seconds
        if one.get("chain") is False and not chain_warned:
            chain_warned = True
            # 引擎的故事板是整段统一衔接，没有逐镜开关；页面那列保留但要说清楚不生效
            diags.append(Diagnosis("warn", "W_SHOT_CHAIN",
                                   "每镜「衔接」开关当前引擎不认，故事板按整段统一衔接"))
        seed = one.get("seed")
        if seed not in (None, ""):
            try:
                item["seed"] = int(seed)
            except (TypeError, ValueError):
                pass
        out.append(item)
    return out


def shot_frames(item: dict[str, typing.Any]) -> int:
    """一镜实际拍多少帧：给了帧数用它，否则按秒数对齐到合法帧位。"""
    frames = int(item.get("frames") or 0)
    if frames:
        return frames
    seconds = float(item.get("seconds") or 0)
    return snap_frames(seconds) if seconds > 0 else 0


def storyboard_payload(effective: dict[str, typing.Any]) -> list[dict[str, typing.Any]]:
    """交给引擎 `--shots` 的 JSON：一镜一项，字段名与引擎一致。"""
    return [dict(one) for one in (effective.get("shots") or []) if isinstance(one, dict)]


def resolve_size(aspect: str, mp: str, explicit: str = "") -> tuple[int, int]:
    """显式尺寸优先；其次查官方档位表（14 档 × 5 画幅）；表外的画幅再按面积推。

    公式那条只服务 21:9 / 2:1 / 3:2 / 2:3 这类没有官方档的画幅：
    宽高各对齐 64，算出来明显低于目标像素量就补一档。
    """
    if explicit and "x" in explicit.lower():
        parts = explicit.lower().split("x")
        try:
            w, h = int(parts[0]), int(parts[1])
            if 0 < w and 0 < h:
                return w, h
        except Exception as _fault:
            pass
    key = str(mp).strip().lower().replace("mp", "")
    row = SIZE_TABLE.get(key)
    if row and aspect in row:
        w_text, h_text = row[aspect].split("x")
        return int(w_text), int(h_text)
    ratio = ASPECTS.get(aspect, ASPECTS["16:9"])
    ar = ratio[0] / ratio[1]
    try:
        level = float(str(mp).strip().lower().rstrip("mp"))
    except ValueError:
        level = MP_LEVELS.get(str(mp), 0.7)
    pixels = (level if level > 0 else 0.7) * 1_000_000
    w = max(64, int(round(math.sqrt(pixels * ar) / 64.0)) * 64)
    h = max(64, int(round(w / ar / 64.0)) * 64)
    # 四舍五入可能把 0.7 档算成 0.65MP；低于目标 3% 就上一档，改动后重新对齐高度
    if w * h < pixels * 0.97:
        w += 64
        h = max(64, int(round(w / ar / 64.0)) * 64)
    return w, h


def size_map() -> dict[str, dict[str, str]]:
    table: dict[str, dict[str, str]] = {}
    for aspect in ASPECTS:
        table[aspect] = {mp: "{}x{}".format(*resolve_size(aspect, mp)) for mp in MP_LEVELS}
    return table


# 生图像素档与视频完全不同：只分 4MP / 8MP / 16MP 三档、四个画幅。
# 前端下拉显示的尺寸就是这张表，后端算命令必须同源，否则页面写 2048×2048、命令发 1984×1984。
IMAGE_MP_TIERS = ("4mp", "8mp", "16mp")
IMAGE_SIZE_TABLE: dict[str, dict[str, str]] = {
    "9:16": {"4mp": "1536x2720", "8mp": "2144x3808", "16mp": "3072x5440"},
    "3:4":  {"4mp": "1728x2304", "8mp": "2432x3264", "16mp": "3456x4608"},
    "16:9": {"4mp": "2560x1440", "8mp": "3840x2176", "16mp": "5120x2880"},
    "1:1":  {"4mp": "2048x2048", "8mp": "2816x2816", "16mp": "4096x4096"},
}
IMAGE_MP_AREA = {"4mp": 4_000_000, "8mp": 8_000_000, "16mp": 16_000_000}


def resolve_image_size(aspect: str, mp: str) -> tuple[int, int]:
    """生图尺寸：查 4MP / 8MP / 16MP 档位表；表外的画幅按面积推、对齐 64。"""
    key = str(mp or "4mp").strip().lower()
    if key not in IMAGE_SIZE_TABLE["1:1"]:
        key = "4mp"                        # 认不出的档位按最小档，别悄悄放大到 16MP
    row = IMAGE_SIZE_TABLE.get(aspect)
    if row:
        w_text, h_text = row[key].split("x")
        return int(w_text), int(h_text)
    ratio = ASPECTS.get(aspect, ASPECTS["16:9"])
    ar = ratio[0] / ratio[1]
    pixels = IMAGE_MP_AREA[key]
    w = max(64, int(round(math.sqrt(pixels * ar) / 64.0)) * 64)
    h = max(64, int(round(w / ar / 64.0)) * 64)
    return w, h


def image_size_map() -> dict[str, dict[str, str]]:
    return {aspect: dict(row) for aspect, row in IMAGE_SIZE_TABLE.items()}


def _pick_video_ckpt(names: list[str], prefer: str = "") -> str:
    """从模型清单里挑一个“视频主模型”：优先 h3 视频底座，排除 image 专用。

    `prefer` 是页面按子模式算出来的角色（带参考图要 ref2va，纯文生要 fl2va）。
    以前不管页面算成什么，这里一律先找 fl2va —— 带参考图却挂了纯文生底座，
    参考素材等于没喂进去。
    """
    video = [n for n in names if "h3" in n.lower() and "image" not in n.lower()]
    if video:
        want = str(prefer or "").strip().lower()
        if want in ("ref2va", "fl2va", "f2va"):
            for n in video:
                if want in n.lower():
                    return n
        # 优先完整底座（带 f2va / fl2va / ref2va），再退回第一个
        for token in ("fl2va", "f2va", "ref2va"):
            for n in video:
                if token in n.lower():
                    return n
        return video[0]
    return names[0] if names else ""


def _pick_ckpt_for(names: list[str], mode: str) -> str:
    """按模块挑底座：生图只认 image，角色替换认 swap/remake，其余按视频底座。"""
    if mode == "image":
        for pick in names:
            if "image" in pick.lower():
                return pick
        return str()
    if mode == "swap":
        return _pick_swap_ckpt(names)
    return _pick_video_ckpt(names)


def _pick_swap_ckpt(names: list[str], engine: str = "") -> str:
    """角色替换专用底座：按引擎细分，Viggle 角色替换/编辑各有自己的 Remake 底座。

    只按关键词深浅排：先找当前引擎该用的那类，再退回通用角色替换底座。
    """
    pool = [n.lower() for n in names]

    def find(tokens: tuple[str, ...]) -> str:
        for token in tokens:
            for name, low in zip(names, pool):
                if token in low:
                    return name
        return ""

    eng = str(engine or "").strip().lower()
    if eng == "viggle_edit":
        return find(("remake-edit", "remake_edit", "viggle-edit", "viggle_edit", "edit"))
    if eng == "viggle_swap":
        return find(("remake-swap", "remake_swap", "viggle-swap", "viggle_swap", "swap"))
    if eng.startswith("remake"):
        return find(("remake",))
    if eng == "ref2va":
        # ref2va 是「参考图角色替换 + LoRA」那一路，用的是参考底座，不是 Remake 角色替换底座；
        # 混用会让 6 步 LoRA 挂在错的底座上，出片既不像人也不跟动作
        return find(("ref2va", "hybrid"))
    return find(("swap", "remake", "ref2va"))


PIKA_6STEP_KNOTS = "1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0"

_LORA_CACHE: dict[str, tuple[float, list[str]]] = {}


def _lora_rank(name: str) -> tuple[int, str]:
    """排序口径：pika 6 步置顶，其次 8 步 turbo，再按文件名。

    这一条决定了「自动挂哪一条」——不按它排，ref2va 首位会落到任意风格 LoRA 上。
    """
    low = name.lower()
    tier = 0 if "pika_h3_flex" in low else (1 if "fl2v_turbo_8step" in low else 2)
    return (tier, low)


def _lora_index(models_dir: str) -> list[str]:
    """扫 loras 目录拿权重名清单；目录没动过就复用上次结果（预览接口调得很频）。"""
    root = pathlib.Path(models_dir or "")
    for cand in (root / "loras", root):
        if not cand.is_dir():
            continue
        try:
            stamp = cand.stat().st_mtime
        except OSError:
            continue
        key = str(cand)
        hit = _LORA_CACHE.get(key)
        if hit and hit[0] == stamp:
            return hit[1]
        names = sorted((p.name for p in cand.glob("*.safetensors")), key=_lora_rank)
        _LORA_CACHE[key] = (stamp, names)
        return names
    return []


def _auto_lora_pick(checkpoint: str, prefer_role: str, mode: str, models_dir: str) -> str:
    """lora=auto 且没手动挑时，按底座角色补一条角色 LoRA。

    ref2va 底座（换人 / 带参考素材）→ 第一条 ref2va 角色 LoRA，本机就是 pika 6 步那条；
    fl2va 底座（纯文生）→ 优先 8 步 turbo，其次第一条 fl2va；生图不挂。
    """
    low = (checkpoint or "").lower()
    if mode == "image" or "image" in low:
        return ""
    names = _lora_index(models_dir)
    if not names:
        return ""

    def first(pred) -> str:
        for one in names:
            if pred(one):
                return one
        return ""

    # 混合底座（如 hybrid_fl2va_ref2va）名字里同时带两段：这种底座带参考素材跑，
    # 按 ref2va 那条挂，否则会去找本机根本没有的 fl2v 权重、把 LoRA 挂空（裸跑糊片）。
    if "fl2va" in low and "ref2va" not in low:
        # 只认文件名里带 fl2v 的权重：role_of 对认不出的名字会兜底成 fl2va，
        # 用它会把手写风格 LoRA 也当纯文生底座 LoRA 挂上（按字面判，不做语义猜测）
        return (first(lambda n: "fl2v_turbo_8step" in n.lower())
                or first(lambda n: "fl2v" in n.lower()))
    if str(prefer_role or "").strip().lower() == "fl2va" and "ref2va" not in low:
        return ""
    return first(lambda n: modelcat.role_of(n) == "ref2va")


def _vram_budget_default(cfg: dict[str, typing.Any]) -> str:
    """设置面板选的显存档位 → `--vram-budget` 的 GB 值；没选过就按调度策略走。"""
    mode = str(cfg.get("vram_budget_mode") or "").strip()
    policy = str(cfg.get("vram_policy") or "auto").strip()
    if mode not in ("low", "recommended", "high", "custom"):
        # 档位没选，但策略选了：低显存保护压到最低，极速优先放到最高
        mode = {"low_vram": "low", "speed": "high", "quality": "high"}.get(policy, "")
    if mode not in ("low", "recommended", "high", "custom"):
        return "auto"
    if mode == "recommended":
        # 「推荐」= 不干预：大卡上封顶反而把 20G 余量锁掉，引擎自己按卡算更好。
        # 只在 ≤17.5G 的小卡上封顶，大卡不传这个参数。
        return "auto"
    if mode == "custom":
        gb = float(cfg.get("vram_budget_custom_gb") or 0)
    else:
        try:
            from .. import sysmon
            live = sysmon.gpu(int(cfg.get("gpu_index") or 0))
            total = float(live.get("vram_total") or 0) / 1024
            used = live.get("vram_used")
            free = (total - float(used) / 1024) if used is not None else None
            p = sysmon.vram_presets(total, free)
        except Exception:  # noqa: BLE001
            return "auto"
        gb = float(p.get({"low": "low_gb", "recommended": "recommended_gb",
                          "high": "high_gb"}[mode]) or 0)
    # 引擎只认整数 GB（<GiB>gb），小数会被拒，向下取整
    gb = float(int(gb * 2) / 2)
    if gb < 4:
        return "auto"
    return f"{int(gb)}gb"


def _ram_budget_default(cfg: dict[str, typing.Any]) -> str:
    if str(cfg.get("ram_budget_mode") or "") != "custom":
        return ""
    gb = float(cfg.get("ram_budget_custom_gb") or 0)
    return f"{gb:g}gb" if gb >= 4 else ""


def _safe_crop_pct(raw: typing.Any) -> float:
    """成片底部安全区处理比例（%）：0 = 不处理，上限 20，误填 80 这种不许把画面裁穿。

    这是壳层的成片后处理，不是引擎参数：模型会把台词画成底部字幕，提示词压不住
    （known-issues #14 实测），只能出片后处理。本机 608×352 实测字幕占行 80%–94%，
    所以 <20 只能减轻、20 才彻底清掉。
    """
    try:
        pct = float(raw or 0)
    except (TypeError, ValueError):
        return 0.0
    if pct <= 0:
        return 0.0
    return round(min(pct, 20.0), 2)


def _safe_crop_mode(raw: typing.Any) -> str:
    """底部后处理方式：crop（裁掉）/ bar（遮黑）；非法值退回 crop。"""
    m = str(raw or "").strip().lower()
    return m if m in ("crop", "bar") else "crop"

_ENGINE_VER: dict[str, typing.Any] = {"at": 0.0, "ver": ""}


def _engine_ver() -> str:
    """现役引擎的版本号（读 `tela.exe --version`），缓存 60 秒。

    读不到就返回空串——调用方一律按「未知 = 没修」处理，保护不因为读不到版本而失效。
    """
    now = time.time()
    if _ENGINE_VER["ver"] and now - float(_ENGINE_VER["at"]) < 60:
        return str(_ENGINE_VER["ver"])
    try:
        from .. import engineupdater
        ver = engineupdater.local_version()
    except Exception:
        ver = ""
    if ver:
        _ENGINE_VER.update({"at": now, "ver": ver})
    return str(ver or "")


def _step_cache_fixed() -> bool:
    """引擎是否已经修掉「跳步时多推一条采样器历史」。

    0.6.3（含）之前有这条：`run_cached_step` 末尾 `if (step + 1 < steps) hist.push(...)`，
    跳过一次之后 hist.d1/d2 整体错位一位。删掉它的是 main 的 #679，按 0.6.4 起发版算。
    """
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", _engine_ver())
    if not m:
        return False
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) >= (0, 6, 4)


def _step_cache_guard_on(req: dict[str, typing.Any]) -> bool:
    """面板「跳步保护」开关，默认开；只有明确给 off/0/false/no 才放行。"""
    raw = str(req.get("step_cache_guard") or "on").strip().lower()
    return raw not in ("off", "0", "false", "no", "none")


def normalize_video(req: dict[str, typing.Any], cfg: dict[str, typing.Any], known_models: list[str]) -> dict[str, typing.Any]:
    """把前端请求变成 (effective, argv, conflicts)；不改动任何磁盘内容。"""
    diags: list[Diagnosis] = []
    mode = str(req.get("mode", "video") or "video")
    if mode not in ("video", "image", "swap"):
        diags.append(Diagnosis("error", "E_MODE", f"未知模式 {mode}", params={"mode": f"{mode}"}))
        mode = "video"

    shots = normalize_shots(req.get("shots"), diags) if mode == "video" else []
    submode = str(req.get("video_submode") or "")
    prompt = str(req.get("prompt", "") or "").strip()
    if prompt == "":
        if mode == "swap":
            prompt = "同一个人物，保持参考人脸的身份与五官，只更换场景与动作"
        elif shots:
            # 故事板按镜走提示词，顶层这份只用来命名和历史标题
            prompt = str(shots[0].get("prompt") or "")
        else:
            diags.append(Diagnosis("error", "E_PROMPT_EMPTY", "提示词为空：至少写一句画面描述"))
    if mode == "video" and submode == "shots" and not shots:
        diags.append(Diagnosis("error", "E_SHOTS_EMPTY",
                               "故事板里没有可用分镜：每镜至少写一句提示词"))
    if mode == "video" and submode == "inpaint" and not str(req.get("mask") or "").strip():
        diags.append(Diagnosis("warn", "W_INPAINT_NO_MASK",
                               "局部重绘没给掩膜，引擎会按整帧重画：只想改一小块就先画掩膜"))

    # 素材生效范围（参考图用在哪几窗 / 音频取哪一段）写错时，这里给出中文诊断
    for note in req.get("_asset_notes") or []:
        diags.append(Diagnosis("error", "E_ASSET_SCOPE", str(note)))
    # 说明性提示（「续接与首帧互斥」这类）只当提醒，不能拦提交
    for note in req.get("_asset_infos") or []:
        diags.append(Diagnosis("info", "I_ASSET_NOTE", str(note)))

    seconds = 1.0 / FPS if mode == "image" else float(req.get("seconds", 0) or 0)
    frames = 1 if mode == "image" else (snap_frames(seconds) if seconds > 0 else 0)
    if shots:
        frames = sum(shot_frames(one) for one in shots)
        seconds = (frames / FPS) if frames else seconds
        if len(shots) > 12:
            diags.append(Diagnosis("warn", "W_SHOTS_MANY",
                                   f"故事板有 {len(shots)} 镜，一次跑完很花时间，建议拆两批", params={"count": f"{len(shots)}"}))
        if req.get("shots_follow_first") is False:
            # 引擎故事板只有 prompt/frames/seconds/seed，没有逐镜 CFG；页面那个勾选去掉也还是整段统一
            diags.append(Diagnosis("warn", "W_SHOT_CFG",
                                   "引擎的故事板只有一份 CFG，逐镜单独设 CFG 暂不支持，整段按页面 CFG 跑"))
    elif seconds <= 0:
        diags.append(Diagnosis("error", "E_SECONDS", "时长必须大于 0 秒",
                               {"seconds": 5}))
    elif seconds > 30:
        # issue #15：`window_mode=auto` + `||` 分段 >=2 时，gpuplan 会自动按段分窗、每窗都在 30 秒内，
        # 这时再报「需要分窗」就是自相矛盾。判据与 gpuplan.py 里那条 beats 分支逐字对齐
        # （非 swap、无 DWD、beats>=2、frames>73），两处口径一改就得一起改。
        autosplit = bool(
            mode == "video"
            and str(req.get("window_mode", "auto")) == "auto"
            and not str(req.get("dwd_adapter") or "").strip()
            and gpuplan.count_beats(prompt) >= 2
            and frames > 73
        )
        # 手动滑窗同理：用户已经把窗长/重叠指定好了，不需要再提示「需要分窗」
        manual_window = str(req.get("window_mode", "auto")) == "manual"
        if not autosplit and not manual_window:
            # 不带 fix：{"seconds": 30} 会让「按建议改一遍」把长片直接截短（issue #15 的第二个问题）
            diags.append(Diagnosis("warn", "W_SECONDS_LONG",
                                   f"{seconds:g} 秒超出单段上限 30 秒，需要分窗或多段衔接",
                                   params={"seconds": f"{seconds:g}"}))
    aspect = str(req.get("aspect", cfg.get("default_aspect", "16:9")))
    mp = str(req.get("mp", cfg.get("default_mp", "0.7")))
    explicit = str(req.get("size", "") or "")
    if mode == "image":
        width, height = resolve_image_size(aspect, mp)
    else:
        width, height = resolve_size(aspect, mp, explicit)

    window_mode = str(req.get("window_mode", "auto"))
    window_frames = int(req.get("window_frames", 0) or 0)
    window_overlap = int(req.get("window_overlap", 0) or 0)
    if window_mode not in WINDOW_MODES:
        diags.append(Diagnosis("error", "E_WINDOW_MODE", f"分窗模式只接受 {sorted(WINDOW_MODES)}", params={"modes": f"{sorted(WINDOW_MODES)}"}))
    # 图片模式没有窗口概念（frames 固定 1），窗口类诊断一律不跑：
    # 否则切到文生图时 `单窗 73 帧比整段 1 帧长，实际只跑一窗` 这种 info 会被当问题读，
    # 而它描述的是分窗参数，跟这一张图毫无关系。
    if window_mode in ("manual",) and mode != "image":
        # 底座按 17 帧一拍出帧：单窗、重叠都吸到 17k+5；窗比整段长不纠正，照发（实际只跑一窗），
        # 口径固定、不自己缩——自作聪明把它压短，会让「填几秒」变成「填了几秒却只出更短的片子」
        if window_frames:
            snapped = snap_window_frames(window_frames)
            if snapped != window_frames:
                diags.append(Diagnosis("warn", "W_WINDOW_SNAP",
                                      f"单窗 {window_frames} 帧不在 17k+5 网格上，已收到 {snapped} 帧",
                                      {"window_frames": snapped}, params={"frames": f"{window_frames}", "fixed": f"{snapped}"}))
                window_frames = snapped
            if frames and window_frames > frames:
                diags.append(Diagnosis("info", "W_WINDOW_LONGER",
                                      f"单窗 {window_frames} 帧比整段 {frames} 帧长，实际只跑一窗",
                                      {"window_frames": frames}, params={"frames": f"{window_frames}", "total": f"{frames}"}))
        if window_overlap:
            snapped_o = snap_window_overlap(window_overlap, window_frames)
            if snapped_o != window_overlap:
                diags.append(Diagnosis("warn", "W_WINDOW_OVERLAP_SNAP",
                                      f"重叠 {window_overlap} 帧不在 17k+5 网格上，已收到 {snapped_o} 帧",
                                      {"window_overlap": snapped_o}, params={"overlap": f"{window_overlap}", "fixed": f"{snapped_o}"}))
                window_overlap = snapped_o
        if window_frames and window_overlap >= window_frames:
            diags.append(Diagnosis("error", "E_WINDOW_OVERLAP",
                                   "重叠帧数必须小于单窗帧数，否则等于不推进"))

    # 不分窗时整段就是一窗：超过物理上限必崩，先拦下来
    if mode == "video" and window_mode == "off" and frames > FRAME_MAX:
        diags.append(Diagnosis("error", "E_WINDOW_OFF_LONG",
                               f"不分窗一次只能跑 {FRAME_MAX} 帧（{FRAME_MAX / FPS:.2f} 秒），这段 {frames} 帧"
                               f"（{frames / FPS:.2f} 秒）：改成「自动分窗」或手动填单窗帧数",
                               {"window_mode": "auto"}, params={"max_frames": f"{FRAME_MAX}", "max_sec": f"{FRAME_MAX / FPS:.2f}", "frames": f"{frames}", "sec": f"{frames / FPS:.2f}"}))

    # 是否真的在分窗：后面一批互斥判断都看这一个口径
    windowing = window_mode == "manual" and bool(window_frames)

    models_dir = str(cfg.get("models_dir", "") or "")
    if not models_dir:
        diags.append(Diagnosis("warn", "W_NO_MODELS_DIR", "未配置模型目录，提交会被拒"))

    # 页面会按子模式算好 prefer_role；直接打接口的人不会算，这里补一层兜底：
    # 有参考素材（参考图 / 参考模组）就优先参考底座，没有就按纯文生挑
    prefer_role = str(req.get("prefer_role") or "").strip().lower()
    if not prefer_role and mode == "video":
        # 参考素材进来时已被归一成 ref_images 一列（单图槽 / 多参组 / 生图排布都合并到这）
        raw_items = req.get("ref_images") or req.get("ref_items") or []
        if isinstance(raw_items, str):
            raw_items = [raw_items]
        has_ref = any(str(x or "").strip() for x in raw_items) \
            or bool(str(req.get("ref_image") or "").strip()) \
            or any(str(x or "").strip() for x in (req.get("refmods") or []))
        prefer_role = "ref2va" if has_ref else "fl2va"

    # 只进提示词编码器的参考图不落 latent：整排都这么设时画面里不会出现参考内容，明确提醒
    ref_list = req.get("ref_images") or []
    if isinstance(ref_list, str):
        ref_list = [ref_list]
    ref_list = [str(x or "").strip() for x in ref_list if str(x or "").strip()]
    if ref_list and all(one.endswith(":prompt") for one in ref_list):
        diags.append(Diagnosis("warn", "W_REF_PROMPT_ALL",
                               "参考图都设成了「只进提示词编码器」：只会影响提示词理解，"
                               "画面里不会出现参考人物或构图"))

    checkpoint = str(req.get("checkpoint", "") or "")
    # 引擎预设是一整套（底座 + LoRA + 采样 + Spark），和 --checkpoint 二选一：
    # 选了预设就不再按面板/自动挑底座，页面上的底座选择此时被预设覆盖
    preset = str(req.get("preset", "") or "").strip()
    if preset:
        # 「预设优先」是选预设后的既定结果，说明即可，不是问题
        diags.append(Diagnosis("info", "W_PRESET_OVERRIDES",
                               f"本次走引擎预设 {preset}：底座与 LoRA 以预设为准，"
                               "采样器 / 步数 / CFG 仍按面板发（会盖掉预设里的同名项）", params={"preset": f"{preset}"}))
        if checkpoint:
            diags.append(Diagnosis("warn", "W_PRESET_CHECKPOINT",
                                   f"预设与面板选的底座不能同时发，{checkpoint} 这次不生效",
                                   {"preset": preset}, params={"checkpoint": f"{checkpoint}"}))
        if mode == "image":
            # 预设都是按视频底座写的一套（底座 + LoRA + 采样）。生图用上去，
            # 出来的就是「视频模型出一帧」，所以只有在预设点名的底座本身是生图模型时才放行。
            from . import presets as presetkit

            base = presetkit.checkpoint_of(preset)
            if "image" not in base.lower():
                diags.append(Diagnosis("error", "E_PRESET_NOT_IMAGE",
                                       (f"生图不能走这个预设：{preset} 里点的是 {base or '没写底座'}，"
                                        "不是生图底座。清掉预设，让生图自己去挑 H3-Image"),
                                       {"preset": ""}, params={"preset": f"{preset}", "base": f"{base or 'none'}"}))
    if not preset and not checkpoint and mode == "image":
        image_pick = _pick_ckpt_for(known_models, "image")
        if image_pick:
            checkpoint = image_pick
            # 主模型留在 auto 是正常用法，不是问题：只作说明，不占警示位
            diags.append(Diagnosis("info", "W_CKPT_IMAGE", f"未指定主模型，生图将使用 {image_pick}", params={"model": f"{image_pick}"}))
    if not preset and not checkpoint and mode == "swap":
        swap_pick = _pick_swap_ckpt(known_models, str(req.get("swap_engine") or ""))
        if swap_pick:
            checkpoint = swap_pick
            diags.append(Diagnosis("info", "W_CKPT_SWAP",
                                   f"未指定主模型，角色替换优先用 {checkpoint}", params={"model": f"{checkpoint}"}))
        elif swapkit.is_viggle(req):
            diags.append(Diagnosis("error", "E_SWAP_CKPT_MISSING",
                                   "没找到这个角色替换引擎的底座，先在模型体检里下载对应 Remake 底座"))
    if not preset and not checkpoint:
        pick = _pick_video_ckpt(known_models, prefer_role)
        if pick:
            checkpoint = pick
            diags.append(Diagnosis("info", "W_CKPT_DEFAULT",
                                   f"未指定主模型，将使用 {checkpoint}", params={"model": f"{checkpoint}"}))
        else:
            diags.append(Diagnosis("error", "E_NO_CKPT", "没有可用的主模型，请先在设置里选"))

        # 量化没让用户指定时跟着底座走（预量化 INT4 底座发 int8 会被引擎直接拒），说一声
    # 页面选的是 auto 时，转换层还认不出底座；到这里底座已经定下来了，量化按它重算一次
    if req.get("_quant_auto"):
        guess, guessed_int4 = quantkit.for_checkpoint(checkpoint)
        req["quant_dit"] = guess or "int8"
        req["_quant_from_ckpt"] = bool(guess)
        req["_quant_int4_to_w4a8"] = bool(guessed_int4)
    if req.get("_quant_from_ckpt"):
        # 顺着底座推断量化是 auto 档的常态，说明即可（INT4 底座自动跟 w4a8 也是既定处理）
        int4_swap = bool(req.get("_quant_int4_to_w4a8"))
        diags.append(Diagnosis(
            "info", "W_QUANT_FROM_CKPT",
            "量化没指定，按底座推断为 dit=" + str(req.get("quant_dit") or "")
            + ("（底座是预量化 INT4，只能用 w4a8/w4a4，已自动按 w4a8 跑）"
               if int4_swap else "")))
    elif checkpoint:
        # 反过来：手动点死了量化，又和预量化 INT4 底座打架，这时发出去必被拒，得拦住
        _auto_quant, _int4_ckpt = quantkit.for_checkpoint(checkpoint)
        if _int4_ckpt:
            _picked = str(req.get("quant_dit") or "").strip().lower()
            if _picked and _picked not in ("auto", "w4a8", "w4a4"):
                diags.append(Diagnosis(
                    "error", "E_QUANT_INT4_CKPT",
                    f"底座 {checkpoint} 是预量化 INT4，只能配 w4a8/w4a4，"
                    f"现在发的是 {_picked}，引擎会直接拒跑",
                    {"dit_quant": "w4a8"}, params={"checkpoint": f"{checkpoint}", "picked": f"{_picked}"}))

    peer = req.get("expert_override") is True
    first_frame = str(req.get("first_frame", "") or "")
    last_frame = str(req.get("last_frame", "") or "")
    if first_frame and last_frame:
        diags.append(Diagnosis("warn", "W_FIRST_LAST",
                               "首帧与末帧同给时，引擎会插值过渡，长段落容易僵"))

    audio_mode = str(req.get("audio_mode", "none"))
    if audio_mode not in AUDIO_MODES:
        diags.append(Diagnosis("error", "E_AUDIO_MODE", f"音频模式只接受 {sorted(AUDIO_MODES)}", params={"modes": f"{sorted(AUDIO_MODES)}"}))
    if audio_mode == "custom_file" and not req.get("audio_file"):
        diags.append(Diagnosis("error", "E_AUDIO_FILE", "选了自定义音频但没给文件"))
    # 角色替换默认沿用原片音轨，但引导片本身没音轨时发 forced 没有意义
    if audio_mode == "forced" and str(req.get("mode")) == "swap":
        if swapkit.guide_audio(str(req.get("guide_video") or "")) is False:
            diags.append(Diagnosis("warn", "W_SWAP_AUDIO_NONE",
                                   "引导片没有音轨，音频已从「沿用原片」降为「无音轨」",
                                   {"audio_mode": "none"}))
            audio_mode = "none"

    # 提示词结构体检（issue #16）：分窗只能对齐「拍」，一拍里塞两镜是分窗修不掉的那一半。
    # 只查程序判得准的结构（空拍段 / 一拍多硬切 / 引号被切开 / 台词有没有 <d>+(S1) / 实体绑定 /
    # Audio 槽位越界 / 拍数过密）。语言标签的「内容」（[Chinese] 之类）仍不校验——
    # 壳里有 <d> 就算过，壳里写什么语言程序判不准；单镜提示词同样按一拍全查。
    if mode == "video":
        # 参考音频槽（`--ref xx.mp3` → `<Audio 1..N>`）也是真的音频槽，旧版只数
        # forced/custom_file 那一条，挂了音色参考的用户每拍都会被误报
        # W_AUDIO_REF_MISSING（2026-12-28 真机：8 拍全报，实际命令里 1 条音频参考在）。
        audio_refs = [x for x in (req.get("ref_images") or [])
                      if str(x).strip().lower().endswith(
                          (".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".opus"))]
        audio_slots = len(audio_refs)
        if (audio_mode in ("forced", "custom_file")
                and str(req.get("audio_file") or "").strip()):
            audio_slots = max(audio_slots, 1)
        for one in promptcheck.check(prompt, frames=frames, audio_slots=audio_slots):
            diags.append(Diagnosis(one["level"], one["code"], one["message"], params=one["params"]))

    # LoRA 模式：off/none 时整条栈不挂，避免页面留着旧 LoRA 却以为已经关掉
    lora_mode = str(req.get("lora_mode") or "auto").strip().lower()
    lora_off = lora_mode in ("off", "none", "disable")
    lora_stack = req.get("lora") or []
    if not isinstance(lora_stack, list):
        diags.append(Diagnosis("error", "E_LORA_TYPE", "LoRA 栈必须是列表"))
        lora_stack = []
    if lora_off:
        lora_stack = []
    # lora 交给自动、又没手动挂、也没选引擎预设时，按底座角色补一条（lora=auto 时的自动分支）。
    # 少这一层，ref2va 底座会裸跑 euler / 25 步，比 6 步 LoRA 慢好几倍，出片也不跟参考素材。
    lora_auto = ""
    if not lora_stack and not lora_off and not preset and mode != "image":
        lora_auto = _auto_lora_pick(checkpoint, prefer_role, mode, models_dir)
        if lora_auto:
            lora_stack = [{"name": lora_auto, "strength": 1.0}]
            diags.append(Diagnosis("info", "I_LORA_AUTO",
                                   f"没指定 LoRA，按底座角色自动挂 {lora_auto}", params={"lora": f"{lora_auto}"}))
    lora_count = len([x for x in lora_stack if isinstance(x, dict) and x.get("name")])
    if lora_count > 4:
        diags.append(Diagnosis("warn", "W_LORA_MANY",
                               f"挂 {lora_count} 条 LoRA，低位宽底座建议不超过 4 条", params={"count": f"{lora_count}"}))
    lora_family = modelcat.family_of(
        str((lora_stack[0] or {}).get("name") or "")) if lora_stack else "none"

    # LoRA 与底座形状对不上：引擎会在加载阶段直接退出，这里先读两边的 safetensors 头比一遍。
    # 只读文件首部、结果按 mtime 缓存；读不了（外挂盘掉线、名字解析不到）就当查不了，绝不因此拦住提交。
    if lora_stack and checkpoint:
        try:
            _base_path = loracompat.resolve(models_dir, checkpoint, "diffusion_models")
            if _base_path is not None:
                for _one in lora_stack[:4]:
                    _lname = str((_one or {}).get("name") or "") if isinstance(_one, dict) else ""
                    _lpath = loracompat.resolve(models_dir, _lname, "loras") if _lname else None
                    if _lpath is None:
                        continue
                    _bad = loracompat.mismatches(_base_path, _lpath)
                    if not _bad:
                        continue
                    _hit = _bad[0]
                    diags.append(Diagnosis(
                        "error", "E_LORA_BASE_SHAPE",
                        f"LoRA {_lname} 和底座 {checkpoint} 形状对不上："
                        f"{_hit['key']} 这条 LoRA 的输入维是 {_hit['lora_in']}，"
                        f"底座是 {_hit['base_in']}（剪枝底座的 AdaLN 是低秩形态）。"
                        "引擎会在加载阶段直接拒绝，换一条配这个底座的 LoRA，或换未剪枝底座。",
                        {"lora_mode": "off"}, params={"lora": f"{_lname}", "checkpoint": f"{checkpoint}", "key": f"{_hit['key']}", "lora_dim": f"{_hit['lora_in']}", "base_dim": f"{_hit['base_in']}"}))
                    break
        except Exception:       # 任何意外都不该让参数预览 500
            pass

    if peer:
        diags = [d for d in diags if d.level == "error" and d.code in
                 ("E_SECONDS", "E_PROMPT_EMPTY", "E_NO_CKPT")]

    seed = int(req.get("seed", -1) if req.get("seed", -1) is not None else -1)
    # 步数：视频 0 兜底 25；生图 0 是「原生步数」的真实取值（页面上就写着 0=原生），不能悄悄改成 25，
    # 否则面板显示 25、引擎跑默认步数，用户填了非 0 也发不出去
    steps_raw = req.get("steps", 25)
    try:
        steps = int(steps_raw) if steps_raw not in (None, "") else 25
    except (TypeError, ValueError):
        steps = 25
    if mode == "image":
        if steps and not (4 <= steps <= 100):
            diags.append(Diagnosis("error", "E_STEPS", "采样步数必须在 4–100 之间（0=原生）", {"steps": 0}))
    else:
        if steps == 0:
            steps = 25
        if steps < 4 or steps > 100:
            diags.append(Diagnosis("error", "E_STEPS", "采样步数必须在 4–100 之间", {"steps": 25}))
    cfg_scale = float(req.get("cfg", 1.0) or 1.0)
    if window_frames and abs(cfg_scale - 1.0) > 1e-6:
        diags.append(Diagnosis("warn", "W_CFG_WINDOW", "分窗时 CFG 应为 1.0，否则段间会跳"))

    # 采样器：pika 系 LoRA 是 LCM 蒸馏出来的 6 步曲线，跟着挂 lcm；其余留 euler
    sampler_raw = req.get("sampler")
    if str(sampler_raw or "").strip().lower() in ("", "auto") and lora_family == "pika":
        sampler_raw = "lcm"
    if str(sampler_raw or "").strip().lower() in ("", "auto"):
        sampler_raw = "euler" if lora_family in ("none", "lightx2v", "pika_8step") else sampler_raw
    sampler, sampler_changed = normalize_sampler(sampler_raw)
    if sampler_changed and str(sampler_raw or "").strip() not in ("", "auto"):
        diags.append(Diagnosis("warn", "W_SAMPLER_ALIAS",
                               f"采样器 {sampler_raw} 引擎没有，已按 {sampler} 跑",
                               {"sampler": sampler}, params={"raw": f"{sampler_raw}", "picked": f"{sampler}"}))
    # 曲线：pika 6 步那条 LoRA 没填曲线时按蒸馏曲线出，否则 25 步默认会把 6 步权重跑废
    knots_text = str(req.get("knots", "") or "")
    if not knots_text.strip() and lora_family == "pika" and mode != "image":
        knots_text = PIKA_6STEP_KNOTS
        diags.append(Diagnosis("info", "I_KNOTS_PIKA",
                               "用的是 pika 6 步 LoRA，曲线按它自带的 6 步蒸馏曲线走"))

    # 步间缓存：引擎收 off / reuse / tea / taylor / reuse+tea / reuse+taylor / liteca，
    # 页面给的老写法（none、auto、tea+reuse）在这里归一；认不出的值落到 off 并说清楚
    step_cache_raw = str(req.get("step_cache") or "off").strip().lower()
    step_cache = {"": "off", "none": "off", "auto": "off",
                  "tea+reuse": "reuse+tea", "taylor+reuse": "reuse+taylor"}.get(step_cache_raw, step_cache_raw)
    if step_cache not in STEP_CACHES:
        diags.append(Diagnosis("warn", "W_STEP_CACHE_ALIAS",
                               f"步间缓存 {step_cache_raw or '空'} 引擎不认，已按 off 跑",
                               {"step_cache": "off"}, params={"raw": f"{step_cache_raw or 'none'}"}))
        step_cache = "off"
    if windowing and step_cache != "off":
        # 引擎在分窗里会自己关掉缓存，这里提前说明，免得以为省了步数
        diags.append(Diagnosis("warn", "W_STEP_CACHE_WINDOW",
                               "分窗时引擎会自动关掉步间缓存，这条设置这次不起作用",
                               {"step_cache": "off"}))
    # 手填曲线（--knots）时引擎按点数走，实际步数 = 点数 - 1，跟 req 里的 steps 不再是同一件事；
    # liteca 的 ≥10 步判定必须按真实步数算，否则 7 个点的曲线会被当成 25 步放过去
    _knots_steps = 0
    if knots_text.strip():
        _knots_steps = max(0, len([t for t in knots_text.split(",") if t.strip()]) - 1)
    _effective_steps = _knots_steps if _knots_steps > 0 else steps
    if step_cache == "liteca" and _effective_steps < 10:
        # 引擎口径：liteca 只加速 ≥10 步的确定性 ODE 采样（如 euler），步数不够就当没开
        diags.append(Diagnosis("info", "I_STEP_CACHE_LITECA_STEPS",
                               f"liteca 只对 ≥10 步的确定性 ODE 采样提速，这次 {_effective_steps} 步不生效",
                               {"step_cache": step_cache}, params={"steps": f"{_effective_steps}"}))
    if step_cache == "liteca" and sampler not in LITECA_SAMPLERS:
        # 随机采样器（默认 lcm / er_sde 等）上引擎直接跳过 liteca，不说清会以为一直在省
        diags.append(Diagnosis("info", "I_STEP_CACHE_LITECA_SAMPLER",
                               f"liteca 只跟确定性 ODE 采样（{', '.join(sorted(LITECA_SAMPLERS))}）配合，"
                               f"当前 {sampler} 会自动跳过缓存",
                               {"step_cache": step_cache}, params={"samplers": f"{', '.join(sorted(LITECA_SAMPLERS))}", "sampler": f"{sampler}"}))
    # 跳步保护（引擎 0.6.3）：这一版 H3 在跳步时把外推出来的 denoised 也推进了采样器历史
    # （`run_cached_step` 末尾的 hist.push），跳过一次以后 hist.d1/d2 整体错位一位；短跑的
    # history 本来就浅，错一位会直接落在成片上，而 0.6.1 没有这行。删掉它的是 main 的 #679，
    # 还没发版 —— 所以 0.6.4 之前默认把 tea / taylor 系按 off 跑，面板上可以关掉这条保护强行开。
    if step_cache in STEP_CACHE_SKIP_FAMILY and _step_cache_guard_on(req) and not _step_cache_fixed():
        diags.append(Diagnosis("warn", "W_STEP_CACHE_GUARD",
                               f"引擎 {_engine_ver() or '当前版'} 的跳步会打乱采样器历史，"
                               f"{step_cache} 已按 off 跑（0.6.4 起自动恢复，或在面板关掉「跳步保护」强制开启）",
                               {"step_cache": "off"}, params={"requested": f"{step_cache}"}))
        step_cache = "off"
    if step_cache != "off" and window_mode == "auto" and frames and frames > 241:
        # 自动分窗只在单趟放不进显存时才触发，且短片子基本不会触发；只对 ≥10s 的长片提示，
        # 免得每条带缓存的短片都刷一条无用提示
        diags.append(Diagnosis("info", "I_STEP_CACHE_WINDOW_AUTO",
                               "自动分窗只在显存不够时触发，一旦触发引擎会关掉步间缓存",
                               {"window_mode": "auto"}))

    # 输出编码器（引擎 0.5.24 起）：默认 libx264；h264_nvenc 走显卡编码，auto 交给引擎挑。
    codec_raw = str(req.get("video_codec") or "").strip().lower()
    video_codec = codec_raw if codec_raw in ("", "auto", "libx264", "h264_nvenc") else "libx264"
    if codec_raw and video_codec != codec_raw:
        diags.append(Diagnosis("warn", "W_VIDEO_CODEC",
                               f"视频编码器 {codec_raw} 引擎不认，已按 libx264 跑",
                               {"video_codec": "libx264"}, params={"raw": f"{codec_raw}"}))
    video_preset = str(req.get("video_preset") or "").strip().lower()
    if video_preset and video_codec != "h264_nvenc":
        # auto 档可能回落到 libx264，而 p1–p7 是 NVENC 专用档，下发给 libx264 会成非法预设，
        # 所以只有明确选了 h264_nvenc 才发预设
        idle_hint = ("auto 档可能回落到 libx264，NVENC 预设这次不下发"
                     if video_codec == "auto" else
                     "NVENC 预设只在 h264_nvenc 下有效，当前编码器用不到它")
        diags.append(Diagnosis("info", "I_VIDEO_PRESET_IDLE", idle_hint, {"video_preset": ""}))
        video_preset = ""
    if video_preset and video_preset not in ("p1", "p2", "p3", "p4", "p5", "p6", "p7"):
        diags.append(Diagnosis("warn", "W_VIDEO_PRESET",
                               f"NVENC 预设 {video_preset} 不认，已忽略",
                               {"video_preset": ""}, params={"preset": f"{video_preset}"}))
        video_preset = ""

    # Spark 稀疏注意力：用 --checkpoint 时引擎不会加载 preset/default.txt，必须显式开关，
    # 不写等于把加速关掉。tau / warmup / min-rows / top-k 也都认（help 没列，但 render 能过参数解析）。
    spark_mode = str(req.get("spark_mode") or "auto").strip().lower()
    if spark_mode not in ("on", "off", "auto"):
        spark_mode = "auto"
    spark = ""
    if mode != "image":
        if spark_mode == "off":
            spark = "off"
        elif spark_mode == "on" or str(cfg.get("vram_policy") or "") != "quality":
            spark = "on"

    # 文本精炼器驻留位置（引擎 0.5.21+）：auto = 跟引擎判断；host = 精炼器放系统内存，
    # 约吃 1.5 GiB 内存换约 1.5 GiB 显存，小显存挂 LoRA 时用得上。引擎只认这两个值。
    residency = str(req.get("refiner_residency") or cfg.get("refiner_residency") or "auto").strip().lower()
    if residency not in ("auto", "host"):
        diags.append(Diagnosis("warn", "W_REFINER_RESIDENCY",
                               f"精炼器驻留 {residency or '空'} 引擎不认，已按 auto 跑",
                               {"refiner_residency": "auto"}, params={"raw": f"{residency or 'none'}"}))
        residency = "auto"

    def _num(key: str, hi: float) -> float:
        try:
            val = float(req.get(key) or 0)
        except (TypeError, ValueError):
            return 0.0
        return val if 0.0 < val <= hi else 0.0

    def _rows(key: str) -> int:
        try:
            val = int(float(req.get(key) or 0))
        except (TypeError, ValueError):
            return 0
        return val if val > 0 else 0

    # tau 的量纲不是比例（引擎默认 1.3），上界放宽到 100；warmup / top-k 是 0~1
    spark_tau = _num("spark_tau", 100.0)
    spark_warmup = _num("spark_warmup", 1.0)
    spark_min_rows = _rows("spark_min_rows")
    spark_topk = _num("spark_topk", 1.0)
    spark_reblock = str(req.get("spark_reblock") or "").strip().lower()
    if spark_reblock not in ("", "auto", "on", "off"):
        diags.append(Diagnosis("warn", "W_SPARK_REBLOCK_ALIAS",
                               f"Spark 分块复用 {spark_reblock} 只认 on / off，已忽略", params={"raw": f"{spark_reblock}"}))
        spark_reblock = ""

    effective = {
        # 落盘那一步（launcher.prepare_video）要靠它判断该不该切引导片；
        # 原来只在 build_argv 里补，入队/直跑都比它早，切片因此永远不触发
        "mode": mode,
        "prompt": str(prompt),
        "prompt_negative": str(req.get("prompt_negative", "") or ""),
        "seconds": seconds,
        "frames": int(frames),
        "aspect": aspect,
        "mp": mp,
        "width": int(width),
        "height": int(height),
        "seed": int(seed),
        "sampler": sampler,
        "steps": steps,
        "cfg": cfg_scale,
        "shift": _shift_text(req.get("shift")),
        "knots": knots_text,
        "window_mode": window_mode,
        "window_frames": window_frames,
        "window_overlap": window_overlap,
        "checkpoint": checkpoint,
        "preset": preset,
        "step_cache": step_cache,
        "spark": spark,
        "spark_tau": spark_tau,
        "spark_warmup": spark_warmup,
        "spark_min_rows": spark_min_rows,
        "spark_topk": spark_topk,
        "spark_reblock": spark_reblock,
        "prefer_role": prefer_role,
        "quant_dit": str(req.get("quant_dit", "int8")),
        "quant_vae_dec": str(req.get("quant_vae_dec", "int8")),
        "quant_vae_enc": str(req.get("quant_vae_enc", "") or ""),
        "quant_attn": str(req.get("quant_attn", "") or ""),
        "text_encoder": str(req.get("text_encoder", "") or ""),
        "image_vae": str(req.get("image_vae", "") or ""),
        "ref_tokens": str(req.get("ref_tokens", "") or ""),
        "ref_mask": str(req.get("ref_mask", "") or ""),
        "ref_cache": str(req.get("ref_cache", "off") or "off"),
        "remake": bool(req.get("remake")),
        "remake_flag": bool(req.get("remake_flag", req.get("remake"))),
        "pins": str(req.get("pins", "") or ""),
        "keyframe_until": float(req.get("keyframe_until", 0.9) or 0.9),
        "window_rope": str(req.get("window_rope", "local") or "local"),
        "window_blend": str(req.get("window_blend", "auto") or "auto"),
        "cuda_graph": str(req.get("cuda_graph", "auto") or "auto"),
        "denoise": float(req.get("denoise", 0.55) or 0.55),
        "diff_diffusion": str(req.get("diff_diffusion", "auto") or "auto"),
        "facefix": bool(req.get("facefix")),
        "canvas": str(req.get("canvas", "") or ""),
        "mask": str(req.get("mask", "") or ""),
        "lora": lora_stack,
        "refmods": req.get("refmods") or [],
        "dwd_adapter": str(req.get("dwd_adapter", "") or ""),
        "ref_vlm_drop": str(req.get("ref_vlm_drop", "") or ""),
        "gpu_limit": str(req.get("gpu_limit") or cfg.get("gpu_limit") or ""),
        "ram_budget": str(req.get("ram_budget") or _ram_budget_default(cfg) or ""),
        "swiglu_quant": str(req.get("swiglu_quant", "") or ""),
        "preload_codecs": str(req.get("preload_codecs") or
                              ("on" if str(cfg.get("vram_policy") or "") == "speed" else "")),
        "refiner_residency": residency,
        "spill_dir": str(req.get("spill_dir") or cfg.get("spill_dir") or ""),
        "quant_text": str(req.get("quant_text") or cfg.get("text_quant") or ""),
        "vram_budget": str(req.get("vram_budget") or _vram_budget_default(cfg) or "auto"),
        "audio_mode": audio_mode,
        "audio_file": str(req.get("audio_file", "") or ""),
        "first_frame": first_frame,
        "last_frame": last_frame,
        "ref_images": req.get("ref_images") or [],
        # 链式输出走 latent 中转时段产物是 .safetensors 而非 mp4（落盘见 chain.py / launcher）
        "latent_out": bool(req.get("latent_out")),
        "crf": int(req.get("crf", 16) or 16),
        # 成片底部安全区处理（壳层后处理，不进 argv）：0 = 关
        "safe_crop_pct": _safe_crop_pct(req.get("safe_crop_pct", cfg.get("safe_crop_pct"))),
        "safe_crop_mode": _safe_crop_mode(req.get("safe_crop_mode", cfg.get("safe_crop_mode"))),
        "pix_fmt": str(req.get("pix_fmt", "yuv420p")),
        "video_codec": video_codec,
        "video_preset": video_preset,
        "upscaler": str(req.get("upscaler", "") or ""),
        "upscale_scale": int(req.get("upscale_scale", 2) or 2),
        "qkv_chunk": str(req.get("qkv_chunk") or cfg.get("qkv_chunk") or ""),
        "shots": shots,
        "shots_follow_first": bool(req.get("shots_follow_first")),
        "keep_raw_prompt": bool(req.get("keep_raw_prompt")),
        "lora_mode": lora_mode or "auto",
        "char_type": str(req.get("char_type") or "realistic"),
        "extra_args": req.get("extra_args") or [],
        "expert_override": peer,
        # 批量与种子策略：真正展开在 runner，但预览里能先看到要跑几条
        "repeat": int(req.get("repeat") or 1),
        "seed_mode": str(req.get("seed_mode") or "increment"),
        # —— 整片级六项 ——
        # uiadapter 已经把值放进 req，这里必须逐项透传：flags 读的是 effective，
        # 漏一个就等于那项开关在页面上能点、命令里永远不出现（静默不生效）。
        "extends": list(req.get("extends") or []),
        "latent_upscaler": str(req.get("latent_upscaler") or ""),
        "controlnet": str(req.get("controlnet") or ""),
        "control": str(req.get("control") or ""),
        "guidance": str(req.get("guidance") or ""),
        "slg": str(req.get("slg") or ""),
        "dials": list(req.get("dials") or []),
        "metadata": str(req.get("metadata") or ""),
        "render_spec_from": str(req.get("render_spec_from") or ""),
    }
    # 故事板文件由落盘那一步（launcher / 预览）填，这里先占位，预览能直接看到
    effective["storyboard_file"] = str(req.get("storyboard_file") or "")

    # —— 互斥对：这三种组合引擎会直接报错或跑出来是废片，提交前就拦住 ——
    ref_cache = str(effective.get("ref_cache") or "off")
    windowing = window_mode == "manual" and bool(window_frames)
    if windowing and ref_cache != "off":
        diags.append(Diagnosis("error", "E_WINDOW_REF_CACHE",
                               "分窗和参考缓存互斥，二选一", {"ref_cache": "off"}))
    if effective.get("pins") and ref_cache != "off":
        diags.append(Diagnosis("error", "E_PINS_REF_CACHE",
                               "钉住帧和参考缓存互斥，二选一", {"ref_cache": "off"}))
    if effective.get("facefix") and effective.get("remake"):
        diags.append(Diagnosis("error", "E_FACEFIX_REMAKE",
                               "磨皮和 Remake 互斥，二选一", {"facefix": False}))
    # 引擎对这几种组合直接报错退出：钉住帧 / 首末帧 + 磨皮，遮罩没有垫图，DWD 开 CFG
    if effective.get("facefix") and (effective.get("pins") or effective.get("first_frame")
                                     or effective.get("last_frame")):
        diags.append(Diagnosis("error", "E_FACEFIX_PINS",
                               "磨皮不能和钉住帧、首帧、末帧一起用（--facefix 只吃整段重绘）",
                               {"facefix": False}))
    if effective.get("mask") and not effective.get("canvas"):
        diags.append(Diagnosis("error", "E_MASK_NO_CANVAS",
                               "给了遮罩却没有垫图：局部重绘要同时指定 --canvas"))
    if effective.get("dwd_adapter") and abs(float(effective.get("cfg") or 1.0) - 1.0) > 1e-6:
        diags.append(Diagnosis("error", "E_DWD_CFG",
                               "DWD 适配器不支持 CFG > 1.0，要么把 CFG 调回 1.0，要么撤掉 DWD",
                               {"cfg": 1.0}))
    # 引擎只在「CFG > 1 且给了负向提示词」时才把 cfg 启用（models/h3/pack.cpp set_cfg_fields），
    # 负向为空时 cfg 静默停回 1.0，guidance / slg 一并变成空操作，而且引擎不报错。
    if mode == "video" and abs(float(effective.get("cfg") or 1.0) - 1.0) > 1e-6 \
            and not str(effective.get("prompt_negative") or "").strip():
        diags.append(Diagnosis("warn", "W_CFG_NO_NEG",
                               "填了 CFG 但没写负向提示词：引擎会把 CFG 压回 1.0，"
                               "guidance / slg 都不会生效"))
    # 分窗 + 这些参数引擎会拒绝，提前拦住或就地回退，别等跑起来才报
    if windowing and effective.get("dwd_adapter"):
        diags.append(Diagnosis("error", "E_WINDOW_DWD",
                               "分窗时不支持 DWD 适配器：改成单窗，或撤掉 DWD",
                               {"window_mode": "off"}))
    if windowing and effective.get("ref_mask"):
        diags.append(Diagnosis("warn", "W_WINDOW_REF_MASK",
                               "分窗时不支持参考遮罩，已按不给遮罩跑", {"ref_mask": ""}))
        effective["ref_mask"] = ""
    if windowing and str(effective.get("ref_tokens") or "full") != "full":
        diags.append(Diagnosis("warn", "W_REFTK_WINDOW",
                               "分窗时参考令牌只能走 full，已自动回退", {"ref_tokens": "full"}))
        effective["ref_tokens"] = "full"

    # 续接锚帧吃的是「目标总帧数」而不是另算：锚帧 ≥ 整段帧数时引擎一个可生成帧都没有，
    # 真片上以 "tela: pack: --extend clips cover 100% of target video leaving zero generated frames" 退出（码 1）
    if mode == "video":
        anchors = 0
        for spec in effective.get("extends") or []:
            for part in str(spec or "").split(":")[1:]:
                if part.strip().isdigit():
                    anchors += int(part.strip())
                    break
        total = int(effective.get("frames") or 0)
        if anchors and total:
            if anchors >= total:
                sugg = nearest_legal_frame(anchors + max(51, int(effective.get("window_frames") or 0)))
                diags.append(Diagnosis(
                    "error", "E_EXTEND_FRAMES",
                    f"续接要锁 {anchors} 帧、整段只有 {total} 帧（{total / FPS:.2f} 秒）："
                    f"没有可生成的帧，引擎会直接拒单。时长到 {sugg / FPS:.2f} 秒（{sugg} 帧）才跑得动",
                    {"seconds": round(sugg / FPS, 2)}, params={"anchors": f"{anchors}", "total": f"{total}", "total_sec": f"{total / FPS:.2f}", "need_sec": f"{sugg / FPS:.2f}", "need_frames": f"{sugg}"}))
            elif total - anchors < FRAME_MIN:
                diags.append(Diagnosis(
                    "warn", "W_EXTEND_TIGHT",
                    f"续接锁 {anchors} 帧、只剩 {total - anchors} 帧是新的：不足一拍，接缝处几乎不会推进",
                    {"seconds": round(nearest_legal_frame(anchors + 51) / FPS, 2)}, params={"anchors": f"{anchors}", "new_frames": f"{total - anchors}"}))

    if mode == "swap":
        if not effective.get("ref_images"):
            diags.append(Diagnosis("error", "E_SWAP_NO_REF",
                                   "角色替换至少要一个参考：角色参考图，或一张引导片"))
        # Viggle 角色替换/编辑：底座自带 6 步，采样与 LoRA 一律按底座口径固定，
        # 页面留着别的采样参数也不会生效，这里直接改掉并说明
        if swapkit.is_viggle(req) and not peer:
            effective["sampler"] = "euler"
            effective["steps"] = swapkit.VIGGLE_STEPS
            effective["cfg"] = 1.0
            effective["knots"] = ""
            effective["lora"] = []
            effective["ref_tokens"] = "full"
            effective["window_mode"] = "auto"
            window_mode = "auto"
            diags.append(Diagnosis("warn", "W_SWAP_VIGGLE_FIXED",
                                   "Viggle 系列固定 euler / 6 步 / CFG 1.0，不挂 LoRA，参考 Token 走 full"))
        pins, pin_notes = swapkit.pins_for(req)
        diags.extend(pin_notes)
        effective["pins"] = pins
        if windowing and str(effective.get("ref_tokens") or "full") != "full":
            diags.append(Diagnosis("warn", "W_SWAP_REFTK_WINDOW",
                                   "长片分窗时参考令牌只能走 full，已自动回退",
                                   {"ref_tokens": "full"}))
            effective["ref_tokens"] = "full"
        start, start_notes = swapkit.start_sec(req)
        diags.extend(start_notes)
        effective["start_sec"] = start
    effective["mode"] = mode

    errors = [d for d in diags if d.level == "error"]
    warnings = [d for d in diags if d.level == "warn"]
    preview_body = {
        "effective": effective,
        "conflicts": [d.as_dict() for d in diags],
        "has_errors": bool(errors),
        "has_hard_errors": bool(errors),
        "has_warnings": bool(warnings),
        "ok": not errors,
    }
    return preview_body


def _auto_window_eff(effective: dict[str, typing.Any], cfg: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """issue #16：`window_mode=auto` + 多拍时，把 gpuplan 算好的窗长/重叠真的交给 flags。

    以前这段只活在预览页的 summary 里：界面写「对齐 8 窗」，argv 里却一个 window
    参数都没有，引擎按显存自己切窗，一拍一镜落不到窗上 → 叠影 + 台词错乱。
    现在只有 gpuplan 判「单趟放不下」才注入；放得下就保持单趟，不发参数。
    """
    if str(effective.get("window_mode") or "auto") != "auto":
        return effective
    if str(effective.get("mode") or "video") == "image":
        return effective
    try:
        plan_win = gpuplan.judge_effective(
            effective, int(cfg.get("gpu_index") or 0), float(cfg.get("fps") or 24.0)
        )
    except Exception:                                    # 读不到卡/显存：保持原来的 auto，不硬发参数
        return effective
    params = plan_win.get("auto_window_params") or {}
    if not params or not int(params.get("frames") or 0):
        return effective
    out = dict(effective)
    out["window_frames"] = int(params["frames"])
    out["window_overlap"] = int(params.get("overlap") or 0)
    out["window_rope"] = str(params.get("rope") or "local")
    out["window_blend"] = str(params.get("blend") or "warmup:4:5")
    out["window_auto_params"] = True
    return out


def build_argv(effective: dict[str, typing.Any], cfg: dict[str, typing.Any], prompt_file: str, out_file: str) -> list[str]:
    """组装引擎命令行：必发字段在这里，条件参数全交给 flags。"""
    effective = _auto_window_eff(effective, cfg)
    engine = str(cfg.get("engine_path", "") or "tela.exe")
    models = str(cfg.get("models_dir", ""))
    lora_parts: list[str] = []
    # 挂载模式 fold / branch 是引擎 `--lora 文件:强度:模式` 的第三段。
    # 预量化 INT4 / NVFP4 底座不能 fold 融合，只能 branch 挂载，这里跟底座走（branch 挂载按引擎格式拼）
    lora_mode = str(effective.get("lora_mode") or "auto").strip().lower()
    lowbit_ckpt = bool(quantkit.for_checkpoint(str(effective.get("checkpoint") or ""))[1])
    if lora_mode in ("fold", "branch", "ref"):
        lora_tail = lora_mode
    elif lowbit_ckpt:
        lora_tail = "branch"
    else:
        lora_tail = ""
    for item in effective.get("lora") or []:
        if isinstance(item, dict) and item.get("name"):
            one = f"{item['name']}:{float(item.get('strength', 1.0)):g}"
            lora_parts.append(f"{one}:{lora_tail}" if lora_tail else one)

    argv: list[str] = [
        engine, "render",
        "--models", models,
    ]
    preset = str(effective.get("preset") or "").strip()
    if preset:
        # 预设自带底座，和 --checkpoint 互斥；此时也不发 --lora none，免得把预设里的 LoRA 顶掉
        argv += ["--preset", preset]
    else:
        argv += ["--checkpoint", effective["checkpoint"]]
    # --image-vae 由 flags.T_SWITCHES 统一发（那里带 skip auto/off，且保证只出现一次）。
    # 早先在这里再手写一遍，生图命令行会连着出现两个 --image-vae。
    argv += [
        "--quant", f"dit={effective['quant_dit']}",
        "--quant", f"vae-video-dec={effective['quant_vae_dec']}",
        "--qkv-chunk", str(effective.get("qkv_chunk") or QKV_CHUNK),
    ]
    # 显存预算只在自己定过档位时才发；auto 表示交给引擎按卡算，不写进命令
    budget = str(effective.get("vram_budget") or "").strip().lower()
    if budget and budget != "auto":
        argv += ["--vram-budget", str(effective["vram_budget"])]
    ram = str(effective.get("ram_budget") or "").strip().lower()
    if ram and ram != "auto":
        argv += ["--ram-budget", str(effective["ram_budget"])]
    # 多条 LoRA 用重复的 --lora 传（引擎参数表就是可重复的 list），逗号拼会被当成一个文件名
    for spec in lora_parts:
        argv += ["--lora", spec]
    if not lora_parts and not preset:
        argv += ["--lora", "none"]
    argv += [
        "--cfg", str(effective["cfg"]),
        "--size", f"{effective['width']}x{effective['height']}",
    ]
    argv += [
        "--seed", str(effective["seed"]),
        "--preview", str(effective.get("preview") or cfg.get("preview") or "on"),
    ]
    # 生图只出一张：采样器与 CRF 交给引擎默认；步数只有用户真的填了才发（0 = 原生步数）
    if str(effective.get("mode") or "video") == "image":
        if int(effective.get("steps") or 0):
            argv += ["--steps", str(effective["steps"])]
    else:
        argv += ["--sampler", effective["sampler"]]
        # 曲线与步数二选一：knots 已经把每个步点定死，再叠 --steps 只会让引擎两套口径打架
        if not str(effective.get("knots") or "").strip():
            argv += ["--steps", str(effective["steps"])]
        # 面板给了编码器就显式下发（含 libx264）：引擎默认值会被 $TELA_VIDEO_CODEC 环境变量顶掉，
        # 显式传参才能保证面板选择压过环境变量；没给键时仍走引擎默认
        argv += ["--crf", str(effective["crf"]), "--pix-fmt", effective["pix_fmt"]]
        if effective.get("video_codec"):
            argv += ["--video-codec", effective["video_codec"]]
            if effective.get("video_preset"):
                argv += ["--video-preset", effective["video_preset"]]
    # Spark：开关与四个细调都下发；没开就不发，免得给纯文生/生图带上无意义的参数
    if effective.get("spark"):
        argv += ["--spark", effective["spark"]]
        if effective.get("spark_tau"):
            argv += ["--spark-tau", f"{float(effective['spark_tau']):g}"]
        if effective.get("spark_warmup"):
            argv += ["--spark-warmup", f"{float(effective['spark_warmup']):g}"]
        if effective.get("spark_min_rows"):
            argv += ["--spark-min-rows", str(int(effective["spark_min_rows"]))]
        if effective.get("spark_topk"):
            argv += ["--spark-topk", f"{float(effective['spark_topk']):g}"]
    # 预览缩放：只在不是 1 时发，1 是引擎默认
    try:
        _ps = float(effective.get("preview_scale") or cfg.get("preview_scale") or 1.0)
    except (TypeError, ValueError):
        _ps = 1.0
    if abs(_ps - 1.0) > 1e-6:
        argv += ["--preview-scale", f"{max(0.5, min(4.0, _ps)):g}"]
    _plato = str(effective.get("plato_key") or cfg.get("plato_key") or "").strip()
    if _plato:
        argv += ["--plato-key", _plato]
    _hess = str(effective.get("capture_hessians") or cfg.get("capture_hessians") or "").strip()
    if _hess:
        argv += ["--capture-hessians", _hess]
    storyboard = str(effective.get("storyboard_file") or "").strip()
    if storyboard:
        # 故事板与 --prompt/--frames 互斥：每镜自带提示词与帧数，整段帧数由各镜累加
        argv += ["--shots", f"@{storyboard}"]
    else:
        argv += ["--frames", "1" if effective.get("mode") == "image" else str(effective["frames"])]
        argv += ["--prompt", f"@{prompt_file}"]
    argv += ["-o", out_file]
    argv += flags.emit(effective)
    return argv


def write_storyboard(effective: dict[str, typing.Any], path: str) -> str:
    """把分镜数组落成引擎认的 JSON，返回文件路径；没有分镜返回空串。"""
    shots = storyboard_payload(effective)
    if not shots:
        return ""
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    write_json(target, shots)
    return str(target)


def human_seconds(frames: int) -> str:
    return f"{frames} 帧 · {frames / FPS:.2f}s"
