"""把“归一化后的参数”落成一次真实跑片：写提示词文件 → 起子进程 → 落历史。"""

import shutil, time
import pathlib, typing

from ..paths import CACHE, IMAGES, VIDEOS, ensure_dirs
from ..runtime import Runtime
from .plan import build_argv, write_storyboard


def _stamp() -> str:
    return time.strftime("%m%d_%H%M%S")


def _slug(text: str, limit: int = 28) -> str:
    keep = [c for c in text.strip() if c.isalnum() or c in "-_"]
    s = "".join(keep)[:limit]
    return s or "shot"


def _trim_guide(effective: dict[str, typing.Any], tag: str) -> str:
    """角色替换的「从第 N 秒起」：先切一段引导片，再把槽位里的原片换掉。

    引擎没有起点参数，只能在本机先切。返回一句说明，空串表示这一步没做。
    """
    start = float(effective.get("start_sec") or 0)
    guide = str(effective.get("guide_video") or "")
    if start <= 0 or not guide or not pathlib.Path(guide).exists():
        return ""
    from .. import media  # 放在函数里，避免与 media→settings 的导入顺序互相牵制
    ff = media.tool("ffmpeg")
    if not ff:
        return "起点没生效：本机找不到 ffmpeg，引导片还是从 0 秒开始"
    span = float(effective.get("seconds") or 5) + 1.0
    clip = CACHE / f"{tag}.guide.mp4"
    try:
        cp = media._run([ff, "-y", "-ss", f"{start:g}", "-i", guide, "-t", f"{span:g}",
                         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                         str(clip)], timeout=180)
    except Exception as exc:  # 切失败不影响主流程，退回原片
        return f"起点没生效：切引导片出错（{exc}）"
    if cp.returncode != 0 or not clip.exists():
        return "起点没生效：切引导片失败，引导片还是从 0 秒开始"

    old = guide.replace("\\", "/").strip()
    new = clip.as_posix()

    def swap(one: typing.Any) -> str:
        text = str(one)
        norm = text.replace("\\", "/").strip()
        if norm == old:
            return new
        if norm.startswith(old + ":"):
            return new + norm[len(old):]
        return text

    # 批量连跑时同一个 effective 会被反复落盘：始终以最初那份槽位为准，
    # 否则第二条起就拿「已经切好的片段」去匹配原片路径，匹配不上也会越切越碎
    base_refs = effective.get("_refs_orig") or list(effective.get("ref_images") or [])
    effective["_refs_orig"] = base_refs
    effective["ref_images"] = [swap(x) for x in base_refs]
    effective["guide_trimmed"] = new
    return f"已从第 {start:g}s 起切了 {span - 1:g}s 引导片"


def prepare_video(effective: dict[str, typing.Any], cfg: dict[str, typing.Any], tag_suffix: str = "") -> dict[str, typing.Any]:
    """写提示词缓存 + 算出产物路径，返回 {prompt_file, out_file, title, kind}。"""
    ensure_dirs()
    mode = str(effective.get("mode", "video"))
    tag = f"{'img' if mode == 'image' else 'vid'}_{_stamp()}{tag_suffix}"
    note = _trim_guide(effective, tag) if mode == "swap" else ""
    if note:
        notes = effective.setdefault("notes", [])
        if note not in notes:
            notes.append(note)
    prompt_file = CACHE / f"{tag}.prompt.txt"
    prompt_file.write_text(effective["prompt"], encoding="utf-8")

    # 故事板：分镜数组落成引擎认的 JSON，写完把路径塞回 effective，build_argv 会切到 --shots
    storyboard = ""
    if effective.get("shots"):
        storyboard = write_storyboard(effective, str(CACHE / f"{tag}.shots.json"))
        if storyboard:
            effective["storyboard_file"] = storyboard

    if mode == "image":
        name = (f"{tag}_{effective['width']}x{effective['height']}"
                f"_{_slug(effective['prompt'])}.png")
        out_file = IMAGES / name
        title = f"图片 {effective['width']}x{effective['height']}"
    else:
        name = (f"{tag}_{effective['frames']}f_{effective['width']}x{effective['height']}"
                f"_{_slug(effective['prompt'])}.mp4")
        out_file = VIDEOS / name
        if effective.get("shots"):
            label = f"故事板 {len(effective['shots'])} 镜"
        else:
            label = "角色替换" if mode == "swap" else "视频"
        title = f"{label} {effective['seconds']:g}s / {effective['frames']}帧 / {effective['width']}x{effective['height']}"
    return {"prompt_file": str(prompt_file), "out_file": str(out_file),
            "out_name": name, "title": title, "storyboard_file": storyboard,
            "kind": "image" if mode == "image" else "video"}


def run_video(
    effective: dict[str, typing.Any],
    cfg: dict[str, typing.Any],
    runtime: Runtime,
    on_done=None,
    prepared: dict[str, typing.Any] | None = None,
) -> dict[str, typing.Any]:
    prepared = prepared or prepare_video(effective, cfg)
    argv = build_argv(effective, cfg, prepared["prompt_file"], prepared["out_file"])
    runtime.start("video", prepared["title"], argv, cwd=str(pathlib.Path(argv[0]).parent), on_done=on_done)
    job_body = {
        "title": prepared["title"],
        "out_name": prepared["out_name"],
        "out_path": prepared["out_file"],
        "argv": argv,
        "params": effective,
    }
    return job_body
