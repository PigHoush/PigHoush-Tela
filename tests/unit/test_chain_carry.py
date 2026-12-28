"""素材组接力口径：首帧条件与续接原片两条锚点不能混，规格串也要拼对。

方向必须显式（2026-12-28 改）：引擎 `extend_uses_tail()` 对视频恒返回 false，
裸 `prev.mp4:39` 取的是**头部** 39 帧，而界面文案一直是"接上一组结尾"。所以
默认拼 `:tail`；要引擎原语义得显式 `extend_anchor="auto"`。
"""

from app import chain


def test_extend_spec_keeps_frames_and_flags_order():
    msg = chain._extend_spec({"extend_frames": 39}, "prev.mp4")
    assert msg == "prev.mp4:39:tail"


def test_extend_spec_full_flags():
    msg = chain._extend_spec({"extend_frames": 22, "extend_no_audio": True, "extend_soft": True}, "prev.mp4")
    assert msg == "prev.mp4:22:tail:no-audio:soft"


def test_extend_spec_without_frames_lets_engine_snap():
    assert chain._extend_spec({}, "prev.mp4") == "prev.mp4:tail"


def test_extend_spec_auto_keeps_bare_path():
    assert chain._extend_spec({"extend_frames": 39, "extend_anchor": "auto"}, "prev.mp4") == "prev.mp4:39"


def test_group_mode_defaults_to_first():
    groups = [{}, {"mode": "first"}]
    assert chain._group_mode(groups, 0) == "first"
    assert chain._group_mode(groups, 1) == "first"


def test_group_mode_extend_and_link_off():
    groups = [{}, {"mode": "extend"}]
    assert chain._group_mode(groups, 1) == "extend"
    off = [{}, {"mode": "extend", "link": False}]
    assert chain._group_mode(off, 1) == "first"
