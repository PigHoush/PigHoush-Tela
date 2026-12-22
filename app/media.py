"""素材进出：上传、探测、抽末帧、分段合并。ffmpeg 是外部依赖，缺了就明说缺。"""

import json, re, shutil, subprocess, time
import pathlib, typing

from .paths import IMAGES, INPUT, OUTPUTS, VIDEOS, ensure_dirs

UPLOADS = INPUT          # 新素材一律进工程内 input/，等价于 ComfyUI 的 input 存档
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}


def find_tool(name: str, folders: typing.Sequence[str] = ()) -> str:
    """按「目录 → 目录\\bin」逐个找可执行文件，全都不中才退回 PATH。

    和 envprobe._find_ffmpeg 共用这一套口径：#1 之后环境体检会认
    `ffmpeg_dir\bin\ffmpeg.exe` 与引擎同目录，媒体处理不能只认 `ffmpeg_dir` 根下那一份。
    """
    names = (f"{name}.exe", name)
    for folder in folders:
        raw = str(folder or "").strip()
        if not raw:
            continue
        root = pathlib.Path(raw)
        for base in (root, root / "bin"):
            for fname in names:
                cand = base / fname
                if cand.is_file():
                    return str(cand)
    return shutil.which(name) or str()


def tool(name: str) -> str:
    """先认配置里的目录（含 bin\\ 与引擎同目录），再退回 PATH。"""
    d = engine = ""
    try:
        from . import settings
        cfg = settings.load()
        d = str(getattr(cfg, "ffmpeg_dir", "") or "")
        engine = str(getattr(cfg, "engine_path", "") or "")
    except Exception as _fault:
        pass
    engine_dir = str(pathlib.Path(engine).parent) if engine else ""
    return find_tool(name, (d, engine_dir))


def has_ffmpeg() -> bool:
    return bool(tool("ffmpeg"))


def _run(argv: list[str], timeout: int = 180) -> subprocess.CompletedProcess:
    # ffmpeg/ffprobe 的 stderr 里可能带非本地编码的字（文件名、字体名），
    # 固定 utf-8 + replace，避免在非 UTF-8 locale 的机器上解码直接抛 UnicodeDecodeError
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


KIND_TABLE = ((VIDEO_EXT, "video"), (IMAGE_EXT, "image"), (AUDIO_EXT, "audio"))


def kind_of(name: str) -> str:
    ext = pathlib.Path(name).suffix.lower()
    for group, tag in KIND_TABLE:
        if ext in group:
            return tag
    return "other"


def save_upload(filename: str, data: bytes) -> dict[str, typing.Any]:
    ensure_dirs()
    UPLOADS.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\-()\u4e00-\u9fff]", "_", pathlib.Path(filename).name) or "upload.bin"
    stamp = time.strftime("%m%d_%H%M%S")
    target = UPLOADS / f"{stamp}_{safe}"
    n = 2
    while target.exists():                     # 同一秒传同名文件不覆盖
        target = UPLOADS / f"{stamp}_{n}_{safe}"
        n += 1
    target.write_bytes(data)
    return {'ok': True, "path": str(target), "name": target.name, "size": target.stat().st_size,
            "kind": kind_of(target.name), "rel": "input/" + target.name}


def probe(path: str) -> dict[str, typing.Any]:
    """ffprobe 拿时长/尺寸/音轨；没有 ffprobe 时退回 ffmpeg -i 的文本解析。"""
    if not pathlib.Path(path).exists():
        return {'ok': False, "error": "文件不存在"}
    ffprobe = tool("ffprobe")
    if ffprobe:
        cp = _run([ffprobe, "-v", "quiet", "-print_format", "json",
                   "-show_format", "-show_streams", path], timeout=60)
        if cp.returncode == 0:
            try:
                raw = json.loads(cp.stdout or "{}")
            except Exception as _fault:
                raw = dict()
            streams = raw.get("streams") or []
            fmt = raw.get("format") or {}
            vs = next((s for s in streams if s.get("codec_type") == "video"), {})
            aus = [s for s in streams if s.get("codec_type") == "audio"]
            payload: dict[str, typing.Any] = {
                'ok': True,
                "duration": float(fmt.get("duration") or 0),
                "width": int(vs.get("width") or 0),
                "height": int(vs.get("height") or 0),
                "fps": _fps(vs.get("avg_frame_rate", "0/0")),
                "frames": int(vs.get("nb_frames") or 0),
                "has_audio": bool(aus),
                "codec": vs.get("codec_name", ""),
            }
            return payload
    ffmpeg = tool("ffmpeg")
    if ffmpeg == "":
        return {'ok': False, "error": "本机找不到 ffmpeg"}
    cp = _run([ffmpeg, "-i", path], timeout=60)
    text = (cp.stderr or "") + (cp.stdout or "")
    dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", text)
    size = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", text)
    payload: dict[str, typing.Any] = {
        'ok': True,
        "duration": (int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3))) if dur else 0.0,
        "width": int(size.group(1)) if size else 0,
        "height": int(size.group(2)) if size else 0,
        "has_audio": "Audio:" in text,
    }
    return payload


def _fps(expr: str) -> float:
    try:
        num, den = expr.split("/")
        return round(float(num) / float(den), 3) if float(den) else 0.0
    except Exception as _fault:
        return float()


def extract_last_frame(src: str) -> dict[str, typing.Any]:
    ensure_dirs()
    if not has_ffmpeg():
        return {'ok': False, "error": "本机找不到 ffmpeg，抽帧做不了"}
    src_path = pathlib.Path(src)
    if not src_path.exists():
        return {'ok': False, "error": f"源文件不存在：{src}"}
    IMAGES.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%m%d_%H%M%S')
    out = IMAGES / f"lastframe_{stamp}_{src_path.stem}.png"
    n = 2
    while out.exists():                        # 同一秒对同一源抽两次不覆盖前一张
        out = IMAGES / f"lastframe_{stamp}_{n}_{src_path.stem}.png"
        n += 1
    cp = _run([tool("ffmpeg"), "-y", "-sseof", "-0.1", "-i", str(src_path),
               "-frames:v", "1", "-q:v", "2", str(out)], timeout=120)
    if cp.returncode != 0 or not out.exists():
        return {'ok': False, "error": "抽末帧失败：" + (cp.stderr or "")[-300:]}
    return {'ok': True, "path": str(out), "name": out.name, "size": out.stat().st_size, "kind": "image"}


def merge_segments(names: list[str], out_name: str = "") -> dict[str, typing.Any]:
    """按给定顺序拼接分段（无损 concat），产物落到 outputs/videos。"""
    ensure_dirs()
    if not has_ffmpeg():
        return {'ok': False, "error": "本机找不到 ffmpeg，合并不了"}
    if len(names) < 2:
        return {'ok': False, "error": "至少两段才能合并"}
    paths = [VIDEOS / n if not pathlib.Path(n).is_absolute() else pathlib.Path(n) for n in names]
    missing = [str(p) for p in paths if not p.exists()]
    if len(missing) > 0:
        return {'ok': False, "error": "缺文件：" + "、".join(missing)}
    list_file = OUTPUTS / "cache" / f"concat_{time.strftime('%m%d_%H%M%S')}.txt"
    list_file.parent.mkdir(parents=True, exist_ok=True)
    list_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in paths) + "\n", encoding="utf-8")
    name = out_name or f"merged_{time.strftime('%m%d_%H%M%S')}.mp4"
    if not pathlib.Path(name).suffix:
        # 只给了名字时补上后缀，否则 ffmpeg 认不出封装格式
        name += ".mp4"
    out = VIDEOS / name
    cp = _run([tool("ffmpeg"), "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
               "-c", "copy", str(out)], timeout=600)
    if cp.returncode != 0:
        # 编码不一致时退回重编码
        cp = _run([tool("ffmpeg"), "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
                   "-c:v", "libx264", "-crf", "16", str(out)], timeout=1200)
    if cp.returncode != 0 or not out.exists():
        return {'ok': False, "error": "合并失败：" + (cp.stderr or "")[-300:]}
    dur = round(float(probe(str(out)).get("duration", 0) or 0), 2)
    size = out.stat().st_size
    merged = {"name": out.name, "url": f"/media/videos/{out.name}", "seconds": dur,
              "segments": len(paths), "size": size,
              "size_mb": round(size / 1048576, 2), "path": str(out)}
    return {'ok': True, "path": str(out), "name": out.name, "size": size,
            "duration": dur, "seconds": dur, "url": merged["url"], "merged": merged}

SAFE_CROP_MAX = 20.0
SAFE_MODES = ("crop", "bar")   # crop=裁掉底部；bar=底部遮黑，保留原构图


def crop_filter(pct: typing.Any) -> str:
    """底部安全区裁切比例（%镜头高度）→ ffmpeg -vf 表达式；<=0 返回空串表示不处理。

    字幕安全区固定在画面底部：横向不动，纵向只留上面 (100-pct)%。
    宽高都按偶数取整，否则 yuv420p + libx264 会因奇数尺寸直接报错。
    """
    try:
        p = float(pct or 0)
    except (TypeError, ValueError):
        return ""
    if not p > 0:
        return ""
    p = min(p, SAFE_CROP_MAX)
    keep = 1.0 - p / 100.0
    return f"crop=trunc(iw/2)*2:trunc(ih*{keep:.4f}/2)*2:0:0"


def safe_mode(raw: typing.Any) -> str:
    """后处理方式：crop（裁掉底部）/ bar（底部遮黑）；非法值退回 crop。"""
    m = str(raw or "").strip().lower()
    return m if m in SAFE_MODES else "crop"


def bar_filter(pct: typing.Any) -> str:
    """底部遮黑比例（%镜头高度）→ ffmpeg -vf 表达式；<=0 返回空串。

    与裁切不同：画面尺寸不变，只在底部盖一条纯黑，构图（人物脚部/桌面）不损失。

    起盖行必须与 yuv420p 对齐（先按偶数取整再算高度）：直接用 `ih*keep` 这种小数时，
    drawbox 的高度会被截掉，末行（乃至边界一行）留一条没盖住的原画面——实测 608×352
    遮 20% 时 y=351 还剩 199 个亮像素，正好把字幕最下面一条露出来。改成
    `y=trunc(ih*keep/2)*2` + `h=ih-该值` 后，盖区一直到底边，实测最大亮度 5、无亮像素。
    """
    try:
        p = float(pct or 0)
    except (TypeError, ValueError):
        return ""
    if not p > 0:
        return ""
    p = min(p, SAFE_CROP_MAX)
    keep = 1.0 - p / 100.0
    y0 = f"trunc(ih*{keep:.4f}/2)*2"
    return (f"drawbox=x=0:y={y0}:w=iw:h=ih-{y0}"
            ":color=black:t=fill")


def safe_filter(pct: typing.Any, mode: typing.Any = "crop") -> str:
    """按方式取对应 -vf 表达式。"""
    return bar_filter(pct) if safe_mode(mode) == "bar" else crop_filter(pct)


def crop_bottom(src: pathlib.Path | str, dst: pathlib.Path | str, pct: typing.Any,
                crf: int = 16, mode: typing.Any = "crop") -> dict[str, typing.Any]:
    """成片按底部比例处理（去字幕安全区）：视频重编码，音频直通。

    mode=crop 裁掉底部 pct%；mode=bar 保留尺寸、底部 pct% 遮黑。
    只用于「字幕烧进画面底部」这种模型行为，不参与引擎参数。
    """
    vf = safe_filter(pct, mode)
    if vf == "":
        raise ValueError("处理比例必须大于 0")
    if not has_ffmpeg():
        raise ValueError("本机找不到 ffmpeg，后处理做不了")
    src_path, dst_path = pathlib.Path(src), pathlib.Path(dst)
    if not src_path.is_file():
        raise ValueError(f"源片不存在：{src_path}")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    cp = _run([tool("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_path),
               "-vf", vf, "-c:v", "libx264", "-crf", str(int(crf)), "-preset", "veryfast",
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
               str(dst_path)], timeout=1200)
    if cp.returncode != 0 or not dst_path.exists():
        raise ValueError("后处理失败：" + (cp.stderr or "")[-300:])
    got = probe(str(dst_path))
    return {"path": str(dst_path), "name": dst_path.name, "filter": vf,
            "mode": safe_mode(mode),
            "size": dst_path.stat().st_size, "width": got.get("width", 0),
            "height": got.get("height", 0), "seconds": got.get("duration", 0)}