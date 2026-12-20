"""形象档：一段正面视频 → 静帧序列 + 参考音，登记成 avatar 资产。

数字人链路的第一步，也是最不依赖模型的一步：只做拆解，不做识别。
按固定间隔抽帧给使用者挑一张当主静帧（人脸挑帧留给页面，工具不猜框、
不裁人物），参考音按同一段区间抽成 16k 单声道 wav，供后面的音色克隆与口型用。

落盘：outputs/avatar/<slug>/ 下 frames/f_001.jpg … + ref.wav + meta.json。
资产里存 token 写法（<OUT>/avatar/…），整个工程搬走还能找到。
"""

import pathlib, re, shutil, time, typing

from . import assets, media
from .atomicio import write_json
from .paths import OUTPUTS, from_portable, media_url, to_portable

AVATAR_DIR = OUTPUTS / "avatar"

FRAME_MAX = 240          # 一次最多抽 240 帧：10 分钟视频按 1 秒抽也够，别把盘写爆
INTERVAL_MIN = 0.1
SIZE_MIN, SIZE_MAX = 256, 2048
FITS = ("cover", "contain", "keep")


def _slug(name: str) -> str:
    """档名 → 目录名。中文保留（Windows/macOS 都认），只清掉路径分隔符。"""
    out = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", str(name or "")).strip("._")
    return out[:40] or "avatar"


def _fit_filter(size: int, fit: str) -> str:
    """画幅适配：cover 居中裁成方，contain 留黑边，keep 只缩不放。"""
    px = int(size)
    if fit == "contain":
        return (f"scale={px}:{px}:force_original_aspect_ratio=decrease,"
                f"pad={px}:{px}:(ow-iw)/2:(oh-ih)/2:color=black")
    if fit == "keep":
        return (f"scale={px}:{px}:force_original_aspect_ratio=decrease,"
                f"pad=ceil(iw/2)*2:ceil(ih/2)*2:(ow-iw)/2:(oh-ih)/2:color=black")
    return f"scale={px}:{px}:force_original_aspect_ratio=increase,crop={px}:{px}"


def _tail(cp) -> str:
    return ((cp.stderr or "") + (cp.stdout or "")).strip()[-300:]


def _number(raw, default: float, low: float, high: float) -> float:
    try:
        got = float(raw)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, got))


def train(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """抽帧 + 抽参考音 + 登记资产。一个档名一条资产，重名就覆盖。"""
    raw = str(payload.get("video") or "").strip()
    if not raw:
        raise ValueError("先选一段视频")
    video = from_portable(raw)
    src = pathlib.Path(video)
    if not src.is_file():
        raise ValueError(f"视频不存在：{raw}")
    if media.kind_of(src.name) != "video":
        raise ValueError("这不是视频文件（要 mp4 / mov / mkv / webm）")
    if not media.has_ffmpeg():
        raise ValueError("本机找不到 ffmpeg，抽帧做不了（环境体检里指一下 ffmpeg 路径）")

    info = media.probe(str(src))
    if info.get("ok") is not True:
        raise ValueError(info.get("error") or "读不出视频信息")
    total = float(info.get("duration") or 0)

    name = str(payload.get("name") or "").strip() or src.stem
    name = name[:60]
    start = _number(payload.get("start"), 0.0, 0.0, max(total, 0.0))
    end = _number(payload.get("end"), total, 0.0, total) if total else float(payload.get("end") or 0)
    end = end or total
    if end <= start:
        raise ValueError(f"裁剪区间是空的（起 {start:.2f}s / 止 {end:.2f}s，视频长 {total:.2f}s）")
    span = end - start
    interval = _number(payload.get("interval"), 1.0, INTERVAL_MIN, 60.0)
    size = int(_number(payload.get("size"), 768, SIZE_MIN, SIZE_MAX))
    fit = str(payload.get("fit") or "cover").strip().lower()
    if fit not in FITS:
        fit = "cover"
    want_audio = bool(payload.get("audio", True))

    slug = _slug(name)
    work = AVATAR_DIR / slug
    frames_dir = work / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir, ignore_errors=True)   # 重名覆盖：旧的帧不留
    frames_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg = media.tool("ffmpeg")
    vf = f"{_fit_filter(size, fit)},fps=1/{interval:.4f}"
    cp = media._run([ffmpeg, "-y", "-hide_banner", "-ss", f"{start:.3f}", "-i", str(src),
                     "-t", f"{span:.3f}", "-vf", vf, "-frames:v", str(FRAME_MAX),
                     "-q:v", "2", str(frames_dir / "f_%03d.jpg")], timeout=900)
    files = sorted(frames_dir.glob("f_*.jpg"))
    if cp.returncode != 0 or not files:
        raise ValueError("抽帧失败：" + (_tail(cp) or "这段区间里一帧都没抽到"))

    frames = [{"path": str(one), "at": round(start + i * interval, 2)} for i, one in enumerate(files)]

    audio_path = ""
    if want_audio and info.get("has_audio"):
        out_audio = work / "ref.wav"
        cp = media._run([ffmpeg, "-y", "-hide_banner", "-ss", f"{start:.3f}", "-i", str(src),
                         "-t", f"{span:.3f}", "-vn", "-ac", "1", "-ar", "16000",
                         "-c:a", "pcm_s16le", str(out_audio)], timeout=600)
        if cp.returncode == 0 and out_audio.exists() and out_audio.stat().st_size > 1024:
            audio_path = str(out_audio)

    picked = len(frames) // 2        # 默认取中间那帧：开头常有抬手/转身
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    meta = {
        "name": name, "slug": slug, "created_at": stamp,
        "video": {"path": to_portable(str(src)), "name": src.name},
        "params": {"start": start, "end": end, "interval": interval, "size": size,
                   "fit": fit, "audio": bool(audio_path), "frame_max": FRAME_MAX},
        "probe": info,
        "frames": [{"file": pathlib.Path(f["path"]).name, "at": f["at"]} for f in frames],
        "picked": picked,
    }
    write_json(work / "meta.json", meta)

    item = {
        "id": f"avatar:{slug}",
        "kind": "avatar",
        "name": name,
        "tags": [f"{len(frames)}帧", f"{size}px"],
        "images": [{"path": to_portable(f["path"]), "views": "single",
                    "note": f"{f['at']:.1f}s"} for f in frames],
        "audio": ({"path": to_portable(audio_path),
                   "name": f"{slug}_ref.wav"} if audio_path else None),
        "avatar": {
            "video": {"path": to_portable(str(src)), "name": src.name,
                      "duration": round(total, 2), "width": int(info.get("width") or 0),
                      "height": int(info.get("height") or 0),
                      "has_audio": bool(info.get("has_audio"))},
            "dir": to_portable(str(work)),
            "pick": picked,
            "params": meta["params"],
        },
        "note": f"{src.name} · {start:.1f}–{end:.1f}s · 每 {interval:g}s 一帧",
    }
    saved = assets.asset_upsert(item)

    rows = []
    for i, one in enumerate(frames):
        rows.append({"index": i, "path": one["path"], "url": media_url(one["path"]), "at": one["at"]})
    audio_row = None
    if audio_path:
        audio_row = {"path": audio_path, "url": media_url(audio_path),
                     "name": pathlib.Path(audio_path).name,
                     "seconds": round(span, 2)}
    return {"ok": True, "id": f"avatar:{slug}", "name": name, "slug": slug,
            "dir": str(work), "frames": rows, "picked": picked, "audio": audio_row,
            "probe": info, "params": meta["params"], "item": saved.get("item"),
            "created": saved.get("created")}


def pick(asset_id: str, index: int) -> dict[str, typing.Any]:
    """换主静帧：只改 avatar.pick，不动帧序列。"""
    item = assets.asset_find(asset_id)
    if not item:
        raise ValueError("没有这条形象档")
    if item.get("kind") != "avatar":
        raise ValueError("这不是形象档")
    frames = item.get("images") or []
    if not frames:
        raise ValueError("这条形象档没有帧")
    pos = max(0, min(len(frames) - 1, int(index)))
    avatar = dict(item.get("avatar") or {})
    avatar["pick"] = pos
    item["avatar"] = avatar
    item["name"] = item.get("name") or ""
    saved = assets.asset_upsert(item)
    return {"ok": True, "id": asset_id, "pick": pos, "item": saved.get("item")}


def listing() -> dict[str, typing.Any]:
    """形象档清单，给第 3 步的下拉用。"""
    doc = assets.assets_get()
    rows = []
    for one in doc.get("items", []):
        if one.get("kind") != "avatar":
            continue
        av = one.get("avatar") or {}
        frames = one.get("images") or []
        pos = int(av.get("pick") or 0)
        pos = pos if 0 <= pos < len(frames) else 0
        rows.append({
            "id": one["id"], "name": one.get("name") or "",
            "frames": len(frames),
            "image": (frames[pos].get("url") if frames else ""),
            "audio": ((one.get("audio") or {}).get("url") or ""),
            "video": ((av.get("video") or {}).get("name") or ""),
            "params": av.get("params") or {},
        })
    return {"ok": True, "items": rows}
