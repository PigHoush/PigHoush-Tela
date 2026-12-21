"""换机器能不能直接用：产物是否在工程内、哪些配置是本机专属、以及把产物搬回工程内。"""

import json, pathlib, shutil, typing

from fastapi import APIRouter, Body, HTTPException

from .. import settings
from ..atomicio import write_json
from ..paths import (DATA, ROOT, ensure_dirs,
                     to_portable)

router = APIRouter()

_SUB_DIRS = ("videos", "images", "upscaled", "packs", "audio", "imported")


def _inside(path: pathlib.Path, root: pathlib.Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except Exception:
        return False


def _row(key: str, label: str, value: str, must: bool = False,
         label_en: str = "", value_for_en: str = "") -> dict[str, typing.Any]:
    """一条检查：本机专属还是可以跟着目录走，文件在不在，工程内还是工程外。

    `*_en` 是给英文界面用的副本：路径、目录名这类数据不翻译，只翻句子。
    """
    raw = str(value or "").strip()
    if not raw:
        return {"key": key, "label": label, "label_en": label_en or label,
                "value": "", "exists": False,
                "inside": True, "machine_bound": must, "hint": "", "hint_en": ""}
    path = pathlib.Path(raw)
    inside = _inside(path, ROOT)
    if not path.exists():
        hint = "这台机器上找不到这个位置，换机器后要在设置里重新指一次"
        hint_en = "This path does not exist on this machine; point it again after moving"
    elif inside:
        hint = "跟着工程目录走" if path.is_dir() else "文件在工程内，可以一起拷走"
        hint_en = ("Moves with the project folder" if path.is_dir()
                   else "Inside the project, copies along with it")
    else:
        hint = "在工程外：拷走工程不会带上它，换机器要重新指一次"
        hint_en = "Outside the project: a copy of the project will not include it; point it again on the new machine"
    return {"key": key, "label": label, "label_en": label_en or label, "value": raw,
            "exists": path.exists(), "inside": inside, "machine_bound": True,
            "hint": hint, "hint_en": hint_en}


def report() -> dict[str, typing.Any]:
    from ..paths import OUTPUTS
    cfg = settings.load()
    out_raw = str(cfg.output_dir or "").strip()
    rows = [
        _row("output_dir", "产物目录", out_raw or str(OUTPUTS), label_en="Outputs folder"),
        _row("engine_path", "引擎路径", cfg.engine_path, label_en="Engine path"),
        _row("ffmpeg_dir", "ffmpeg 目录", cfg.ffmpeg_dir, label_en="ffmpeg folder"),
        _row("models_dir", "模型目录", cfg.models_dir, label_en="Models folder"),
        _row("spill_dir", "落盘临时目录", cfg.spill_dir, label_en="Spill folder"),
    ]
    for i, extra in enumerate(cfg.extra_model_roots or [], 1):
        rows.append(_row(f"model_root_{i}", f"额外模型目录 {i}", extra,
                         label_en=f"Extra models folder {i}"))
    output_row = rows[0]
    portable = bool(output_row["inside"])
    return {
        "ok": True,
        "root": str(ROOT),
        "outputs": str(OUTPUTS),
        "output_dir_set": bool(out_raw),
        "portable": portable,
        "rows": rows,
        "machine_bound": [r["key"] for r in rows if r["machine_bound"] and not r["inside"]],
        "note": ("产物在工程内，整个目录拷走就能用"
                 if portable else "产物在工程外：拷走工程带不上这些片子，可以先搬回工程内"),
        "note_en": ("Outputs live inside the project; copy the whole folder and it just works"
                    if portable else
                    "Outputs live outside the project: copying the project will not bring the renders along, "
                    "you can move them back in first"),
    }


def _rewrite_index(path: pathlib.Path, old: pathlib.Path, new: pathlib.Path) -> int:
    """把索引里指向旧产物目录的路径改成新位置，再统一存成 token 写法。"""
    if not path.exists():
        return 0
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    old_flat = str(old).replace("\\", "/").rstrip("/").lower()
    new_str = str(new)

    def fix(value: str) -> str:
        flat = str(value).replace("\\", "/")
        if flat.lower() == old_flat:
            return to_portable(new_str)
        if flat.lower().startswith(old_flat + "/"):
            return to_portable(new_str + flat[len(old_flat):])
        return to_portable(value)

    from ..paths import map_paths
    fixed = map_paths(raw, fix)
    write_json(path, fixed)
    return 1


def migrate() -> dict[str, typing.Any]:
    """把工程外产物搬进工程内 outputs/，顺手把配置与索引里的路径改过来。

    只复制不删原件：搬完让用户自己确认没问题再清旧目录，避免一次性不可逆操作。
    `data/gallery_hidden.json` 里的隐藏名单一并按新 mtime 重新登记，换机后卡片不会复活。
    """
    from ..paths import OUTPUTS
    ensure_dirs()
    new = ROOT / "outputs"
    old = pathlib.Path(OUTPUTS)
    if _inside(old, new) or old.resolve() == new.resolve():
        return {"ok": True, "copied": 0, "skipped": 0, "bytes": 0,
                "note": "产物本来就在工程内 outputs/，不用搬"}
    copied = skipped = 0
    total = 0
    details: list[str] = []
    for sub in _SUB_DIRS:
        src_dir = old / sub
        if not src_dir.is_dir():
            continue
        dst_dir = new / sub
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in src_dir.rglob("*"):
            if not src.is_file():
                continue
            rel = src.relative_to(old)
            dst = new / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() and dst.stat().st_size == src.stat().st_size:
                skipped += 1
                continue
            try:
                if dst.exists():
                    dst = dst.with_name(f"{dst.stem}_2{dst.suffix}")
                shutil.copy2(src, dst)
                copied += 1
                total += src.stat().st_size
            except Exception as err:
                details.append(f"{rel} 没搬成：{err}")
    cfg = settings.load()
    if str(cfg.output_dir or "").strip():
        settings.save({"output_dir": ""})
    touched = [name for name in ("history.json", "queue.json", "groups.json")
               if (DATA / name).exists()]
    for name in ("history.json", "queue.json", "groups.json"):
        _rewrite_index(DATA / name, old, new)
    # 隐藏名单的键是「文件名|mtime」：搬运会把 mtime 改掉，不重新登记的话被摘掉的卡片会自己长回来
    from .. import library
    hidden_rebound = library.rebind_hidden()
    return {"ok": True, "copied": copied, "skipped": skipped, "bytes": total,
            "from": str(old), "to": str(new), "indexes": touched, "problems": details,
            "hidden_rebound": hidden_rebound,
            "note": ("已复制进工程内并清了 output_dir；"
                     f"隐藏名单按新 mtime 重新登记 {hidden_rebound} 条；"
                     "重启服务后 /media 才切到新目录，旧目录确认无误后可自行清理")}


@router.get("/api/portability")
def api_portability() -> dict[str, typing.Any]:
    return report()


@router.post("/api/portability/migrate")
def api_portability_migrate(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    if not payload.get("confirm"):
        raise HTTPException(400, "这是复制产物的操作，需要 confirm=true 才算数")
    return migrate()