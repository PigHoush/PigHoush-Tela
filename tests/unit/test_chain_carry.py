"""素材组接力口径：首帧条件与续接原片两条锚点不能混，规格串也要拼对。"""

from app import chain


def test_extend_spec_keeps_frames_and_flags_order():
    msg = chain._extend_spec({"extend_frames": 39}, "prev.mp4")
    assert msg == "prev.mp4:39"


def test_extend_spec_full_flags():
    msg = chain._extend_spec({"extend_frames": 22, "extend_no_audio": True, "extend_soft": True}, "prev.mp4")
    assert msg == "prev.mp4:22:no-audio:soft"


def test_extend_spec_without_frames_lets_engine_snap():
    assert chain._extend_spec({}, "prev.mp4") == "prev.mp4"


def test_group_mode_defaults_to_first():
    groups = [{}, {"mode": "first"}]
    assert chain._group_mode(groups, 0) == "first"
    assert chain._group_mode(groups, 1) == "first"


def test_group_mode_extend_and_link_off():
    groups = [{}, {"mode": "extend"}]
    assert chain._group_mode(groups, 1) == "extend"
    off = [{}, {"mode": "extend", "link": False}]
    assert chain._group_mode(off, 1) == "first"
