"""引擎预设的读取：目录、解析、按名字查它点名的底座。

预设就是一行一个 ``key=value`` 的文本，只读，不写盘、不跑引擎。
工程根的 ``presets/`` 排在引擎同目录 ``presets/`` 前面，同名的以工程根那份为准。
"""
from __future__ import annotations

import pathlib
import typing


def dirs() -> list[pathlib.Path]:
    """预设目录，按优先级排队。"""
    from .. import settings
    from ..paths import ROOT

    out: list[pathlib.Path] = [ROOT / "presets"]
    engine = str(settings.load().engine_path or "").strip()
    if engine:
        out.append(pathlib.Path(engine).parent / "presets")
    return out


def read(path: pathlib.Path) -> dict[str, typing.Any]:
    """读一份预设，回名字、路径、键名和键值；读不动就如实报错，不猜。"""
    keys: list[str] = []
    summary: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError as err:
        return {"name": path.stem, "path": str(path), "keys": [], "summary": {},
                "error": f"读不动这个预设：{err}"}
    for line in text.splitlines():
        row = line.strip()
        if not row or row.startswith("#") or "=" not in row:
            continue
        key, _, value = row.partition("=")
        key = key.strip()
        if not key:
            continue
        keys.append(key)
        summary[key] = value.strip()
    return {"name": path.stem, "path": str(path), "keys": keys, "summary": summary}


def list_all() -> list[dict[str, typing.Any]]:
    """所有可用预设，同名只留优先级最高的那份。"""
    seen: set[str] = set()
    items: list[dict[str, typing.Any]] = []
    for folder in dirs():
        if not folder.is_dir():
            continue
        for file in sorted(folder.glob("*.txt")):
            if file.stem in seen:
                continue
            seen.add(file.stem)
            items.append(read(file))
    return items


def checkpoint_of(name: str) -> str:
    """这个预设点名的底座名；预设里没写底座就回空串。"""
    key = str(name or "").strip()
    if key == "":
        return ""
    for item in list_all():
        if str(item.get("name")) == key:
            return str((item.get("summary") or {}).get("checkpoint", "") or "")
    file = pathlib.Path(key)
    if file.is_file():
        return str((read(file).get("summary") or {}).get("checkpoint", "") or "")
    return ""