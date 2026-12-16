"""把 docs/card-specs.json 转成前端可直接吃的 web/card-spec.js。

渲染层只认这份数据，加字段改规格不改代码。

用法：python tools/ui-spec/build_spec_js.py
"""

from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "docs" / "card-specs.json"
OUT = ROOT / "web" / "card-spec.js"
KEEP = ("label", "tag", "type", "id", "value", "placeholder",
        "min", "max", "step", "rows", "group", "hint", "options")


def main() -> None:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    cards = []
    for card in data["cards"]:
        cards.append({
            "id": card["id"],
            "tab": card["tab"],
            "step": card["step"],
            "title": card["title"],
            "fields": [{k: f.get(k) for k in KEEP if k in f} for f in card["fields"]],
            "extras": card["extras"],
        })
    payload = json.dumps({"cards": cards}, ensure_ascii=False, indent=1)
    OUT.write_text(
        "// 由 tools/ui-spec/build_spec_js.py 生成，勿手改：改 docs/card-specs.json 再重跑。\n"
        f"window.CARD_SPEC = {payload};\n",
        encoding="utf-8",
    )
    print(f"{len(cards)} 张卡 -> {OUT} ({OUT.stat().st_size} B)")


if __name__ == "__main__":
    main()
