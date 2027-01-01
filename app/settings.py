"""配置：单一 JSON，读写分离，读侧永不吐 key。"""



import functools, json, pathlib, threading, typing

from dataclasses import dataclass, field, asdict, MISSING



# 保存是读-改-写：两个请求同时保存，后写的会把先写的改动盖掉

_LOCK = threading.RLock()





def _locked(fn):

    @functools.wraps(fn)

    def wrapper(*args, **kwargs):

        with _LOCK:

            return fn(*args, **kwargs)

    return wrapper



from .atomicio import write_json

from .paths import ROOT, SETTINGS_FILE, ensure_dirs, from_portable, to_portable



VERSION = "1.0.31"





@dataclass(frozen=False)

class LlmSettings:

    endpoint: str = ""

    model: str = ""

    api_key: str = ""





@dataclass(frozen=False)

class Settings:

    models_dir: str = ""

    engine_path: str = ""

    ffmpeg_dir: str = ""

    gpu_index: int = 0

    vram_mode: str = ""              # 旧名，已并入 vram_budget_mode；留字段只为读老配置

    output_dir: str = ""             # 空则用 outputs/

    port: int = 17861                # 启动器与 run_tela.py 都读这里；改端口只改配置文件

    default_aspect: str = "16:9"

    default_mp: str = "0.7"

    llm: LlmSettings = field(default_factory=LlmSettings)

    remote_version_url: str = ""

    extra: dict[str, typing.Any] = field(default_factory=dict)

    # —— 全局面板：显存/内存/编码器兜底，任务参数没写时按这里走 ——

    extra_model_roots: list[str] = field(default_factory=list)

    spill_dir: str = ""

    gpu_limit: str = "auto"

    qkv_chunk: str = ""          # 注意力分块：空 / auto / off / 数字，空 = 引擎默认

    refiner_residency: str = "auto"  # 文本精炼器驻留：auto / host（host 放内存，省约 1.5 GiB 显存）

    preview: str = "on"          # 引擎实时预览 HUD：on / auto / off（WebUI 抓 stderr 解析 step 进度，默认要 on）

    preview_scale: float = 1.0   # 预览与 Kitty 末帧图的缩放

    plato_key: str = ""          # 可选：柏拉图键文件，留空不传

    capture_hessians: str = ""   # 调试用：把 Hessian 落到这个目录，留空不传

    vram_policy: str = "auto"        # auto | speed | quality | low_vram

    vram_budget_mode: str = "auto"   # auto | low | recommended | high | custom

    vram_budget_custom_gb: float = 0.0

    text_quant: str = "auto"

    ram_budget_mode: str = "auto"

    ram_budget_custom_gb: float = 0.0

    update_remote_url: str = ""

    # 上传角色替换素材后是否自动跑一次 AI 识别（页面上的勾，不勾就不打扰）

    llm_auto_analyze: bool = True

    # 开跑前核对的呈现方式：always 每次都弹窗 / block_only 仅阻断弹窗（提示走生成条）/ never 全走生成条
    preflight_mode: str = "block_only"

    # 同一组提示确认过一次后不再弹窗（仅 always 档生效，指纹存浏览器本地）
    preflight_remember: bool = True





# 有范围约束的整数字段：端口、运行显卡序号。其它 int 字段只要求能转成整数。
_INT_LIMITS: dict[str, tuple[int, int]] = {"port": (1, 65535), "gpu_index": (0, 4096)}

_BOOL_WORDS = {"true": True, "1": True, "yes": True, "on": True, "y": True,
               "false": False, "0": False, "no": False, "off": False, "n": False, "": False}


def _as_bool(value: typing.Any) -> bool:
    """接受真布尔、0/1、以及 true/false/on/off 这类字面量；认不出来就抛。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    word = str(value).strip().lower()
    if word in _BOOL_WORDS:
        return _BOOL_WORDS[word]
    raise ValueError(f"取不到布尔值：{value!r}")


def _normalize(key: str, value: typing.Any) -> typing.Any:
    """按 Settings 里该字段的声明类型规整取值。

    存在的意义：`save()` 原来是标题为 `setattr` 的裸赋值，页面传 `port: "abc"`
    会被原样写进配置文件，下次启动 `int(port)` 直接 ValueError，服务起不来、
    停服脚本也读不出端口。这里把非法值在入库前就拦住，抛 ValueError 由 API 转 400。
    """
    slot = Settings.__dataclass_fields__.get(key)
    if slot is None or key == "llm":
        return value                      # 未知字段交给调用方过滤；llm 走原来的嵌套逻辑
    if slot.default is not MISSING and isinstance(slot.default, bool):
        return _as_bool(value)            # bool 要排在 int 前面判，bool 是 int 的子类
    if key in _INT_LIMITS:
        lo, hi = _INT_LIMITS[key]
        try:
            num = int(str(value).strip())
        except (TypeError, ValueError):
            raise ValueError(f"{key} 必须是整数") from None
        if not lo <= num <= hi:
            raise ValueError(f"{key} 必须在 {lo}-{hi} 之间")
        return num
    if slot.default is not MISSING and isinstance(slot.default, int):
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            raise ValueError(f"{key} 必须是整数") from None
    if slot.default is not MISSING and isinstance(slot.default, float):
        try:
            num = float(str(value).strip())
        except (TypeError, ValueError):
            raise ValueError(f"{key} 必须是数字") from None
        if num < 0:
            raise ValueError(f"{key} 不能为负数")
        return num
    if slot.default is not MISSING and isinstance(slot.default, str):
        if value is None:
            return ""
        if isinstance(value, (dict, list, tuple)):
            raise ValueError(f"{key} 应该是文本")
        return str(value)
    if slot.default_factory is not MISSING:
        if key == "extra_model_roots":
            if value is None:
                return []
            if not isinstance(value, (list, tuple)):
                raise ValueError("extra_model_roots 必须是数组")
            return [str(x) for x in value if str(x or "").strip()]
        if key == "extra":
            if not isinstance(value, dict):
                raise ValueError("extra 必须是 JSON 对象")
            return value
    return value


def _normalize_patch(patch: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """就地规整整份 patch：非法字段整体拒绝，不做「坏一个丢一个」的半吊子保存。"""
    return {k: _normalize(k, v) for k, v in (patch or {}).items()}


def _coerce(raw: dict[str, typing.Any]) -> Settings:

    llm_raw = raw.pop("llm", {}) or {}

    llm = LlmSettings(

        endpoint=str(llm_raw.get("endpoint", "")),

        model=str(llm_raw.get("model", "")),

        api_key=str(llm_raw.get("api_key", "")),

    )

    known = {k: raw[k] for k in raw if k in Settings.__dataclass_fields__}

    return Settings(llm=llm, **known)





def _sync_aliases(s: Settings) -> Settings:

    """老配置里两套叫法可能只填了一个，读进来先对齐，别让页面填的值形同虚设。"""

    url = (s.update_remote_url or "").strip() or (s.remote_version_url or "").strip()

    s.update_remote_url = url

    s.remote_version_url = url

    mode = (s.vram_budget_mode or "").strip()

    if mode in ("", "auto") and (s.vram_mode or "").strip() not in ("", "auto"):

        s.vram_budget_mode = s.vram_mode.strip()

    s.vram_mode = s.vram_budget_mode

    return s


# —— 路径字段：存 token 写法（<ROOT>/…），运行时展开成本机绝对路径 ——
# 盘符、用户名、工程位置都会随电脑变，写死绝对路径换机必坏；写 token 则整个目录
# 拷到哪台机器都能落到自带的那份引擎与素材。对外仍以绝对路径呈现，页面不用改。

_EXPAND_KEYS = ("models_dir", "engine_path", "ffmpeg_dir", "output_dir",
                "spill_dir", "capture_hessians")

# 只给这三条「命脉」写回 token：其余几条按语义是外部目录或默认即工程内，不硬塞
_PORTABLE_KEYS = ("models_dir", "engine_path", "ffmpeg_dir")


def _engine_defaults() -> dict[str, str]:
    """工程内自带的默认位置：配置为空或被搬走时兜到这三处。"""
    return {"engine_path": str(ROOT / "engine" / "tela.exe"),
            "ffmpeg_dir": str(ROOT / "engine"),
            "models_dir": str(ROOT / "models")}


def _expand_paths(s: Settings) -> Settings:
    """token → 本机绝对路径；空值落默认；引擎/ffmpeg 找不到就回退工程内自带那份。"""
    defaults = _engine_defaults()
    for key in _EXPAND_KEYS:
        raw = str(getattr(s, key, "") or "").strip()
        value = from_portable(raw) if raw else ""
        if not value:
            value = defaults.get(key, "")
        elif key in ("engine_path", "ffmpeg_dir"):
            # 旧配置里写的是搬走前的绝对路径，文件已不在就认工程内那份
            if not pathlib.Path(value).exists():
                fallback = defaults.get(key, "")
                if fallback and pathlib.Path(fallback).exists():
                    value = fallback
        setattr(s, key, value)
    s.extra_model_roots = [from_portable(str(x)) for x in (s.extra_model_roots or []) if str(x).strip()]
    return s


def _portable_fields(d: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """落盘前把命脉路径写回 token，保证换机后不用改配置。"""
    for key in _PORTABLE_KEYS:
        if key in d:
            d[key] = to_portable(str(d[key] or ""))
    d["extra_model_roots"] = [to_portable(str(x)) for x in (d.get("extra_model_roots") or [])]
    return d





def load() -> Settings:

    ensure_dirs()

    if not SETTINGS_FILE.exists():

        return _expand_paths(_sync_aliases(Settings()))

    try:

        return _expand_paths(_sync_aliases(_coerce(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) or {})))

    except Exception as _fault:

        return _expand_paths(_sync_aliases(Settings()))





@_locked

def save(patch: dict[str, typing.Any]) -> Settings:

    """局部合并保存：只覆盖传上来的字段，其余保持原样。"""

    ensure_dirs()

    cur = load()

    patch = dict(patch or {})

    # 类型规整放在最前面：非法值在这里就抛 ValueError（由 API 转 400），
    # 绝不写进配置文件 —— 写进去的下场是下次启动 int(port) 崩、停服脚本读不到端口。
    patch = _normalize_patch(patch)

    # 这三条是「路径命脉」：页面某次没回填上（比如状态还没拉到），空串就会把配置抹掉，

    # 表现为模型目录看着空的、命令里 --models 后面什么都没有。空值一律当作「没改」。

    for key in ("models_dir", "engine_path", "ffmpeg_dir"):

        if key in patch and not str(patch.get(key) or "").strip():

            patch.pop(key)

    # 平铺写法（前端老格式）与嵌套 llm 两套都收

    flat_map = {"llm_api_key": "api_key", "llm_model": "model",

                "llm_endpoint": "endpoint", "llm_api_base": "endpoint"}

    for flat, attr in flat_map.items():

        if flat in patch:

            val = patch[flat]

            if val is None:

                continue          # 页面没回显 key，null 表示“不修改”

            text = str(val)

            if attr == "api_key" and text.strip() == "":

                continue          # 空串同样视为没改，避免一次保存把 key 抹掉

            setattr(cur.llm, attr, text)

    if "llm" in patch and isinstance(patch["llm"], dict):

        for k, v in patch["llm"].items():

            if hasattr(cur.llm, k):

                setattr(cur.llm, k, v)

    # 页面叫 gpu_device，配置里叫 gpu_index，同一个东西

    if "gpu_device" in patch and "gpu_index" not in patch:

        patch = {**patch, "gpu_index": patch["gpu_device"]}

    if "update_remote_url" in patch and not patch.get("update_remote_url"):

        patch["update_remote_url"] = ""

    skip_keys = {"llm", *flat_map}

    for k, v in patch.items():

        if k in skip_keys:

            pass

        elif hasattr(cur, k) and k != "extra":

            setattr(cur, k, v)

        elif k in ("extra",):

            setattr(cur, k, v)

    # 版本地址：两套字段名一次写死成同一个值；显式传空串就是清空，不能拿旧值兜底

    if "update_remote_url" in patch or "remote_version_url" in patch:

        raw = patch.get("update_remote_url")

        if raw is None:

            raw = patch.get("remote_version_url")

        url = str(raw or "").strip()

        cur.update_remote_url = url

        cur.remote_version_url = url

    _sync_aliases(cur)

    write_json(SETTINGS_FILE, _portable_fields(asdict(cur)))

    return cur





def public_view(s: Settings) -> dict[str, typing.Any]:

    d = asdict(s)

    d["llm"] = {"endpoint": s.llm.endpoint, "model": s.llm.model, "api_key": ""}

    # 读侧兼容字段：前端只需要知道“有没有配”，永远拿不到明文

    d["llm_api_key"] = ""

    d["has_llm_key"] = bool(s.llm.api_key)

    # 页面用的叫法，回填时直接对上控件

    d["llm_api_base"] = s.llm.endpoint

    # 页面模型名框直接读 llm_model，保存时也按这个名字回写；这里必须给出去，不然一打开就是空的

    d["llm_model"] = s.llm.model

    d["gpu_device"] = s.gpu_index

    # 版本地址两套叫法都回显同一个值，页面填一次就够

    d["remote_version_url"] = s.remote_version_url or s.update_remote_url

    d["update_remote_url"] = d["remote_version_url"]

    d["vram_mode"] = s.vram_budget_mode

    # 页面判“要不要自动识别”用的两个开关：配没配 key，以及勾没勾自动

    d["llm_enabled"] = bool(s.llm.endpoint and s.llm.api_key)

    d["llm_auto_analyze"] = bool(s.llm_auto_analyze)

    return dict(d)


















