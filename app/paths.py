"""路径与常量：全仓唯一的地盘定义，别在别处拼字符串。"""

import json, os, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB = ROOT / "web"


def _resolve_outputs() -> pathlib.Path:
    """产物根目录：配置里填了就用它，没填或建不出来就回退到工程内 outputs。

    只读 data/settings.json，不 import settings，避免模块级循环依赖。
    服务启动时才解析一次（/media 挂载跟着走），所以改目录要重启生效。
    """
    default = ROOT / "outputs"
    try:
        raw = str(json.loads((DATA / "settings.json").read_text(encoding="utf-8")).get("output_dir") or "").strip()
    except Exception:
        return default
    if not raw:
        return default
    try:
        path = pathlib.Path(raw).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path
    except Exception:
        return default


OUTPUTS = _resolve_outputs()
VIDEOS = OUTPUTS / "videos"
IMAGES = OUTPUTS / "images"
UPS = OUTPUTS / "upscaled"
AUDIO = OUTPUTS / "audio"
# latent 链的段产物（.safetensors，video+audio latent）。不进 /media 索引，
# 只是链上段的中间物，跑完整链后由 `tela decode` 一次拼成 mp4。
LATENTS = OUTPUTS / "latents"
CACHE = OUTPUTS / "cache"
LOGS = ROOT / "logs"

# 素材存档：上传的图/视频/音频都落这里，等价于 ComfyUI 的 input。
# 放在工程内、按文件名引用，整个目录拷到别的机器照样能找到素材。
INPUT = ROOT / "input"
LEGACY_UPLOADS = OUTPUTS / "uploads"   # 0.14.22 之前的位置，继续能读，不再往里写

SETTINGS_FILE = DATA / "settings.json"
HISTORY_FILE = DATA / "history.json"
QUEUE_FILE = DATA / "queue.json"
PROMPTS_FILE = DATA / "prompts.json"
MODELPARAMS_FILE = DATA / "modelparams.json"
GROUPS_FILE = DATA / "groups.json"        # 素材组本体 + 组模板，跟浏览器无关
ASSETS_FILE = DATA / "assets.json"        # 资产库：人物 / 音色的实体登记，槽位按引用取
GALLERY_HIDDEN_FILE = DATA / "gallery_hidden.json"   # 生成历史里被摘掉的卡片（name|mtime），只隐藏不删文件

APP_LOG = LOGS / "app.log"
LAST_RUN_LOG = LOGS / "last-run.log"

FPS = 24
# MiniMax-H3 的 5-token 相位网格：帧数落在 17k+5 上（22 / 39 / 56 … 141 / 158 …）。
# 引擎本身不校验网格（实测只认「帧数 >= 1」），但底座按 5 帧一拍出帧，
# 踩在 17k+5 上才不缺尾拍，也让「填几秒出几秒」更准。
FRAME_STEP = 17
FRAME_FLOOR = 5
FRAME_MIN = 22           # k>=1：最短一档（约 0.92 秒）
FRAME_MAX = 515          # 17*30+5，21.46 秒；再长必须分窗
WINDOW_MIN = 73          # 单窗最短 17*4+5


def ensure_dirs() -> None:
    for d in (DATA, OUTPUTS, VIDEOS, IMAGES, UPS, AUDIO, CACHE, LOGS, WEB, INPUT, LATENTS):
        d.mkdir(parents=True, exist_ok=True)


def frames_ok(n: int) -> bool:
    """帧数是否落在 17k+5 上。"""
    return int(n or 0) >= FRAME_MIN and (int(n) - FRAME_FLOOR) % FRAME_STEP == 0


def snap_frames(seconds: float) -> int:
    """秒数 → 合法帧数：就近吸到 17k+5，就近吸附到 17k+5，不四舍五入。"""
    s = max(0.5, float(seconds or 0))
    k = max(1, int(round((s * FPS - FRAME_FLOOR) / float(FRAME_STEP))))
    return FRAME_FLOOR + k * FRAME_STEP


def nearest_legal_frame(value: int) -> int:
    """给非法帧数一个“最近合法值”，用于诊断里做一键修正建议。"""
    k = max(1, int(round((int(value or 0) - FRAME_FLOOR) / float(FRAME_STEP))))
    return FRAME_FLOOR + k * FRAME_STEP


def snap_window_frames(raw: int) -> int:
    """单窗帧数吸附：17k+5 且不低于 73，不超过单窗物理上限。"""
    k = max(4, int(round((int(raw or 141) - FRAME_FLOOR) / float(FRAME_STEP))))
    return min(FRAME_MAX, FRAME_FLOOR + k * FRAME_STEP)


def snap_window_overlap(raw: int, window_frames: int) -> int:
    """窗口重叠吸附：17j+5，且保证步进 wf-wo 至少一格 17 帧。"""
    max_j = max(1, (int(window_frames or 0) - FRAME_FLOOR) // FRAME_STEP - 1)
    j = max(1, min(max_j, int(round((int(raw or 39) - FRAME_FLOOR) / float(FRAME_STEP)))))
    return FRAME_FLOOR + j * FRAME_STEP


# ---------------- 可搬迁路径 ----------------
# 落盘一律存 token 写法（<ROOT>/…、<OUT>/…、<IN>/…），读出来再换成本机绝对路径。
# 这样整个工程目录拷到别的盘、别的用户名下，素材与历史都还能找到。

TOKENS = (("<IN>", INPUT), ("<OUT>", OUTPUTS), ("<ROOT>", ROOT))


def _flat(text: str) -> str:
    return str(text).replace("\\", "/").rstrip("/")


def to_portable(value: str) -> str:
    """本机绝对路径 → token 写法。不在工程/产物/素材目录下的路径原样返回。"""
    if not isinstance(value, str) or not value.strip():
        return value
    raw = _flat(value)
    low = raw.lower()
    for tag, root in TOKENS:
        r = _flat(root).lower()
        if low == r:
            return tag
        if low.startswith(r + "/"):
            return tag + raw[len(r):]
    return value


def from_portable(value: str) -> str:
    """token 写法 → 本机绝对路径。已经是绝对路径就原样返回。"""
    if not isinstance(value, str) or not value:
        return value
    raw = value.replace("\\", "/")
    for tag, root in TOKENS:
        if raw == tag:
            return str(root)
        if raw.startswith(tag + "/"):
            return str(root) + raw[len(tag):].replace("/", os.sep)
    return value


def media_url(path: str) -> str:
    """本机路径 → 页面能直接用的 /media 地址；工程外的文件没有预览地址。"""
    if not path:
        return ""
    target = pathlib.Path(path)
    for base, prefix in ((INPUT, "/media/input/"), (OUTPUTS, "/media/")):
        try:
            return prefix + target.resolve().relative_to(base.resolve()).as_posix()
        except Exception:
            continue
    return ""


def map_paths(obj, fn):
    """整份 JSON 换路径写法：所有字符串都过一遍 fn，认不出来的原样返回。

    历史/队列/素材包里路径埋得深（params.ref_images、ui_params.ref_items…），
    按键名挨个挑容易漏，干脆全量过，`to_portable` / `from_portable` 自己会分辨。
    """
    if isinstance(obj, dict):
        return {k: map_paths(v, fn) for k, v in obj.items()}
    if isinstance(obj, list):
        return [map_paths(x, fn) for x in obj]
    if isinstance(obj, str):
        return fn(obj)
    return obj
