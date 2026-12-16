# -*- coding: utf-8 -*-
"""模型目录表：一张表管住「哪些权重文件该在、从哪下、多大」。

表本身放在 `app/data/model_stack.json`，代码只负责把它翻成运行期结构：

    MODEL_CATALOG = [{id, name, category, filename, alt_filenames, size_gb,
                      group, badge, desc, [precision], [role], [upscaler_family],
                      ms_repo, ms_path, hf_repo, hf_path}, ...]

约定：
- `id` 是界面与下载接口认的键，改它等于改契约，先搜一遍谁在用；
- 两个镜像源（魔搭 / HF）缺一边就当没有，下载时自动跳过；
- 要加模型、改体积、换仓库，改 JSON 就行，这里不用动；
- 扫盘与校验不在这里，统一走 `modelcatalog.scan_all()`。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_STACK_FILE = Path(__file__).with_name("data") / "model_stack.json"

# 可选字段：JSON 里的中文键 → 运行期英文键；空值不落到结果里
_OPTIONAL = (
    ("精度", "precision"),
    ("角色", "role"),
    ("超分族", "upscaler_family"),
)


def _mirror(pair: Any) -> tuple[str | None, str | None]:
    """镜像源写成 [仓库, 仓库内路径]；两样都在才算可用，否则当没有。"""
    if isinstance(pair, (list, tuple)) and len(pair) == 2 and pair[0] and pair[1]:
        return str(pair[0]), str(pair[1])
    return None, None


def _row(file: dict[str, Any], group: str) -> dict[str, Any]:
    """一条 JSON 记录 → 一行运行期目录项。"""
    ms_repo, ms_path = _mirror(file.get("魔搭"))
    hf_repo, hf_path = _mirror(file.get("HF"))
    row: dict[str, Any] = {
        "id": str(file.get("id") or ""),
        "name": str(file.get("标题") or ""),
        "category": str(file.get("类别") or ""),
        "filename": str(file.get("文件") or ""),
        "alt_filenames": [str(x) for x in (file.get("别名") or [])],
        "size_gb": file.get("GB", 0),
        "group": group,
        "badge": str(file.get("角标") or ""),
        "desc": str(file.get("说明") or ""),
    }
    for src, dst in _OPTIONAL:
        value = file.get(src)
        if value:
            row[dst] = value
    row["ms_repo"] = ms_repo
    row["ms_path"] = ms_path
    row["hf_repo"] = hf_repo
    row["hf_path"] = hf_path
    return row


def load_catalog(path: Path | None = None) -> list[dict[str, Any]]:
    """读表：按 JSON 里的分组顺序展开，组内顺序照原样。"""
    raw = json.loads((path or _STACK_FILE).read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for block in raw.get("分组") or []:
        key = str(block.get("键") or "")
        for file in block.get("文件") or []:
            rows.append(_row(file, key))
    return rows


def by_id() -> dict[str, dict[str, Any]]:
    """按 id 索引一份，下载与界面点名单个文件时用。"""
    return {row["id"]: row for row in MODEL_CATALOG}


MODEL_CATALOG: list[dict[str, Any]] = load_catalog()