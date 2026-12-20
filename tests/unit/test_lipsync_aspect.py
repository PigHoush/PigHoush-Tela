"""说话镜头的画幅推断与显式尺寸（0.15.19）。

修的两条旧毛病：
1. `_aspect()` 以前只分方形 / 竖 / 横三档，1040×1330 这种半身胸像（0.78）
   被判成 9:16，出片左右多裁一截；官方档位表其实有 5 档，3:4 一直在里面。
2. `aspect` 传表外的值（4:5 / 2.35:1 / 直接填 1040:1330）会被
   `plan.resolve_size` 静默当成 16:9，竖图秒变横片，页面还照样报成功。
"""

import pytest

from app import lipsync
from app.jobkit.plan import ASPECTS, SIZE_TABLE


def test_steps_and_formula_match_official_table():
    # 5 个档必须和 plan.SIZE_TABLE 同一批；表外 4 档必须和 plan.ASPECTS 同名同值
    assert set(lipsync.ASPECT_STEPS) == set(SIZE_TABLE["0.5"])
    for key, ratio in lipsync.ASPECT_STEPS.items():
        assert ASPECTS[key] == ratio
    for key, ratio in lipsync.ASPECT_FORMULA.items():
        assert ASPECTS[key] == ratio
    assert not set(lipsync.ASPECT_STEPS) & set(lipsync.ASPECT_FORMULA)


@pytest.mark.parametrize("w,h,want", [
    (1040, 1330, "3:4"),    # 半身胸像：旧逻辑给 9:16，正是这次要修的
    (1330, 1040, "4:3"),
    (1200, 1600, "3:4"),
    (1600, 2000, "3:4"),    # 0.80 更靠 3:4 一侧，不跳 1:1
    (1000, 1000, "1:1"),
    (990, 1010, "1:1"),     # 轻微不方也归方，别为 2% 换档
    (1024, 1024, "1:1"),
    (1920, 1080, "16:9"),
    (1080, 1920, "9:16"),
    (1600, 900, "16:9"),
    (900, 1600, "9:16"),
    (736, 992, "3:4"),      # 官方 0.7 档的 3:4 自己
    (1152, 640, "16:9"),    # 官方 0.7 档的 16:9 自己
])
def test_nearest_aspect(w, h, want):
    assert lipsync._nearest_aspect(w, h) == want


@pytest.mark.parametrize("bad", [0, -1, "", None, "abc"])
def test_nearest_aspect_falls_back_to_square(bad):
    assert lipsync._nearest_aspect(bad, bad) == "1:1"


@pytest.mark.parametrize("raw,want", [
    (1040, 1056),   # 1040/32=32.5，四舍五入往上
    (1330, 1344),
    (640, 640),     # 已经对齐的原样
    (832, 832),
    (10, 64),       # 太小的抬到下限，别给引擎送 0
    (2049, 2048),   # 越界值先对齐到 2048，再交 _explicit_size 拦
])
def test_align32(raw, want):
    assert lipsync._align32(raw) == want


def test_explicit_size_parses_and_aligns(monkeypatch):
    monkeypatch.setattr(lipsync.media, "probe",
                        lambda _p: {"ok": True, "width": 1040, "height": 1330})
    assert lipsync._explicit_size({"size": "1040x1330"}, None) == "1056x1344"
    assert lipsync._explicit_size({"size": "1040×1330"}, None) == "1056x1344"   # 全角乘号
    assert lipsync._explicit_size({"size": "1040*1330"}, None) == "1056x1344"
    assert lipsync._explicit_size({"size": " Native "}, None) == "1056x1344"
    assert lipsync._explicit_size({"size": "native"}, None) == "1056x1344"
    assert lipsync._explicit_size({}, None) == ""
    assert lipsync._explicit_size({"size": "   "}, None) == ""


@pytest.mark.parametrize("raw", ["1040", "abc", "20x20", "4000x4000", "1040x", "x1330"])
def test_explicit_size_rejects_junk(monkeypatch, raw):
    monkeypatch.setattr(lipsync.media, "probe",
                        lambda _p: {"ok": True, "width": 1040, "height": 1330})
    with pytest.raises(ValueError):
        lipsync._explicit_size({"size": raw}, None)


def test_pick_aspect_priority(monkeypatch):
    monkeypatch.setattr(lipsync.media, "probe",
                        lambda _p: {"ok": True, "width": 1040, "height": 1330})
    # 显式档位优先，即便和图的真实比例不一致也照传
    assert lipsync._pick_aspect("16:9", "1056x1344", None) == "16:9"
    assert lipsync._pick_aspect("9:16", "", None) == "9:16"
    # 表外 4 档照传（走面积公式），不放回 16:9
    assert lipsync._pick_aspect("3:2", "", None) == "3:2"
    assert lipsync._pick_aspect("2:3", "", None) == "2:3"
    # 给了 size 没给 aspect：按 size 的实际比例取最近档
    assert lipsync._pick_aspect("", "1056x1344", None) == "3:4"
    assert lipsync._pick_aspect("", "1344x1056", None) == "4:3"
    # 都没给：按主静帧
    assert lipsync._pick_aspect("", "", None) == "3:4"


@pytest.mark.parametrize("bad", ["4:5", "5:4", "2.35:1", "1040:1330", "0.782", "16x9"])
def test_pick_aspect_rejects_table_outsiders(bad):
    # 静默变 16:9 是以前最阴的坑，现在必须报错，并指路 size
    with pytest.raises(ValueError) as err:
        lipsync._pick_aspect(bad, "", None)
    assert "size" in str(err.value)


def test_to_request_keeps_size():
    """uiadapter 是白名单式重建请求：漏一个键，下游 explicit 通道就整条空转。

    0.15.19 第一次实测就是栽在这——build 里 req["size"] 写得好好的，
    to_request 重建成不带 size，出片还是 640×832。
    """
    from app.jobkit import uiadapter

    req = uiadapter.to_request("video", {"prompt": "说话", "aspect": "3:4",
                                         "size": "1056x1344", "mp": "0.5", "audio_mode": "custom_file"})
    assert req["size"] == "1056x1344"
    req2 = uiadapter.to_request("video", {"prompt": "说话", "aspect": "3:4", "mp": "0.5"})
    assert req2["size"] == ""
