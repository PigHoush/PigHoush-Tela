"""素材组的续接参数必须走 `extend_items`，否则会被翻译层覆盖成空（1.0.14）。

踩坑记录（2026-12-28 真机）：`start_chain` 曾把续接规格串塞进 `req["extends"]`，
而 `uiadapter.to_request()` 里有一行 `req["extends"] = _extend_specs(payload)`，
它只读 `payload["extend_items"]` —— 于是每拍的续接都被重写成空列表，
8 拍链实际跑成了 8 条独立片子（批处理命令里没有 `--extend`，
第 2 拍首帧与第 1 拍末帧 PSNR y 只有 20.7 dB）。
"""

from app import chain
from app.jobkit import uiadapter

import pytest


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


def test_extends_key_is_honored_too():
    """1.0.15 兜底：只写 `extends`（外层拼好的串）也要能进命令。

    1.0.12–1.0.14 期间这里会被清空，那条「显示通了、命令没有」的缝就是这么来的。
    """
    req = uiadapter.to_request("video", {
        "prompt": "one shot",
        "extends": ["prev.mp4:39:tail"],
    })
    assert req["extends"] == ["prev.mp4:39:tail"]


def test_extends_bare_path_gets_default_tail():
    """裸路径不能漏方向：引擎对视频的裸 `路径:帧数` 取的是头部。"""
    req = uiadapter.to_request("video", {"prompt": "one shot", "extends": ["prev.mp4"]})
    assert req["extends"] == ["prev.mp4:tail"]


def test_extend_items_and_extends_dedupe():
    """两边都写（链现在就是这样）时只挂一次锚点，重复挂引擎会拒。"""
    req = uiadapter.to_request("video", {
        "prompt": "one shot",
        "extend_items": [chain._extend_item({"extend_frames": 39}, "prev.mp4")],
        "extends": [chain._extend_spec({"extend_frames": 39}, "prev.mp4")],
    })
    assert req["extends"] == ["prev.mp4:39:tail"]


def test_probe_extends_sees_the_wire():
    """规划阶段的形状探针：拿替身路径也要能读出 `:39:tail`。"""
    assert chain._probe_extends({"extend_frames": 39}) == ["__prev__.mp4:39:tail"]


def _fake_prepare(req):
    return {"effective": {"prompt": req.get("prompt", ""), "seconds": 20, "frames": 481,
                          "seed": req.get("seed"), "width": 1152, "height": 640,
                          "ref_images": []},
            "conflicts": []}


def test_plan_chain_accepts_wired_extend(monkeypatch):
    monkeypatch.setattr(chain.runner, "prepare", _fake_prepare)
    plan = chain.plan_chain({"groups": [{"prompt": "a"}, {"prompt": "b", "mode": "extend",
                                                      "extend_frames": 39}]})
    assert plan["steps"][1]["extend_in"] is True
    assert plan["count"] == 2


def test_plan_chain_rejects_broken_wiring(monkeypatch):
    """硬校验：显示要续接、翻译后却没有规格，规划阶段就得拦下。"""
    monkeypatch.setattr(chain.runner, "prepare", _fake_prepare)
    monkeypatch.setattr(chain, "_probe_extends", lambda group: [])
    with pytest.raises(ValueError, match="续接规格没能进引擎命令"):
        chain.plan_chain({"groups": [{"prompt": "a"},
                                     {"prompt": "b", "mode": "extend"}]})
