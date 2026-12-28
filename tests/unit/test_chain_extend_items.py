"""素材组的续接参数必须走 `extend_items`，否则会被翻译层覆盖成空（1.0.14）。

踩坑记录（2026-12-28 真机）：`start_chain` 曾把续接规格串塞进 `req["extends"]`，
而 `uiadapter.to_request()` 里有一行 `req["extends"] = _extend_specs(payload)`，
它只读 `payload["extend_items"]` —— 于是每拍的续接都被重写成空列表，
8 拍链实际跑成了 8 条独立片子（批处理命令里没有 `--extend`，
第 2 拍首帧与第 1 拍末帧 PSNR y 只有 20.7 dB）。
"""

from app import chain
from app.jobkit import uiadapter


def test_extend_item_defaults():
    item = chain._extend_item({}, "prev.mp4")
    assert item == {"path": "prev.mp4", "frames": 0, "anchor": "tail",
                    "noAudio": False, "soft": False}


def test_extend_item_keeps_flags():
    item = chain._extend_item({"extend_frames": 39, "extend_no_audio": True,
                               "extend_soft": True}, "prev.mp4")
    assert item["frames"] == 39
    assert item["noAudio"] is True
    assert item["soft"] is True
    assert item["anchor"] == "tail"


def test_extend_item_unknown_anchor_falls_back_to_tail():
    assert chain._extend_item({"extend_anchor": "middle"}, "prev.mp4")["anchor"] == "tail"


def test_extend_item_auto_is_kept():
    assert chain._extend_item({"extend_anchor": "auto"}, "prev.mp4")["anchor"] == "auto"


def test_extend_item_reaches_engine_spec():
    """端到端：dict 形式过一遍翻译层，真的拼成 `路径:帧数:tail` 的引擎规格。"""
    req = uiadapter.to_request("video", {
        "prompt": "one shot",
        "extend_items": [chain._extend_item({"extend_frames": 39}, "prev.mp4")],
    })
    assert req["extends"] == ["prev.mp4:39:tail"]


def test_extends_key_is_overwritten_by_translation():
    """回归钉子：只写 `extends` 不写 `extend_items`，翻译层会把它清空。"""
    req = uiadapter.to_request("video", {
        "prompt": "one shot",
        "extends": ["prev.mp4:39:tail"],
    })
    assert req["extends"] == []
