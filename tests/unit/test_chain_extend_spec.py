"""素材组整链的续接规格串与整链种子策略。

两个坑都是跨工具实测下来的：
- 裸 `路径:帧数` 在引擎里对视频取**头部**，UI 却一直说是"接上一组结尾"，方向反了。
- 接力链各段共用同一个 seed，同一噪声结构反复叠加，越跑越脏。

种子策略按 1.0.13 起是枚举（fixed / increment / random），不再是布尔。
"""

import pytest

from app.chain import _apply_seed, _extend_spec


PREV = "/videos/beat1.mp4"


def test_default_anchor_is_tail():
    assert _extend_spec({"extend_frames": 39}, PREV) == f"{PREV}:39:tail"


def test_default_anchor_when_frames_follow_boundary():
    """帧数留空（跟随边界）也要带方向，否则照样取头部。"""
    assert _extend_spec({}, PREV) == f"{PREV}:tail"


def test_head_anchor():
    assert _extend_spec({"extend_frames": 39, "extend_anchor": "head"}, PREV) == f"{PREV}:39:head"


def test_auto_anchor_keeps_engine_default():
    """auto 的语义是"什么都别拼"，给需要引擎原语义的人留出口。"""
    assert _extend_spec({"extend_frames": 39, "extend_anchor": "auto"}, PREV) == f"{PREV}:39"


def test_unknown_anchor_falls_back_to_tail():
    assert _extend_spec({"extend_frames": 39, "extend_anchor": "bottom"}, PREV) == f"{PREV}:39:tail"


def test_anchor_before_no_audio_and_soft():
    spec = _extend_spec(
        {"extend_frames": 39, "extend_anchor": "tail",
         "extend_no_audio": True, "extend_soft": True},
        PREV,
    )
    assert spec == f"{PREV}:39:tail:no-audio:soft"


def test_no_audio_without_frames():
    assert _extend_spec({"extend_no_audio": True}, PREV) == f"{PREV}:tail:no-audio"


@pytest.mark.parametrize("anchor", ["TAIL", " Tail ", "head"])
def test_anchor_is_case_and_space_insensitive(anchor):
    spec = _extend_spec({"extend_frames": 39, "extend_anchor": anchor}, PREV)
    assert spec == f"{PREV}:39:{anchor.strip().lower()}"


# ---- 整链种子策略 ----

def test_vary_seed_adds_group_index():
    req = {"seed": 100}
    _apply_seed(req, {}, 3, "increment")
    assert req["seed"] == 103


def test_vary_seed_off_keeps_base():
    req = {"seed": 100}
    _apply_seed(req, {}, 3, "fixed")
    assert req["seed"] == 100


def test_group_seed_wins():
    """组里自己写了 seed 就尊重，整链递增不覆盖它。"""
    assert _apply_seed({"seed": 100}, {"seed": 7}, 3, "increment") is None


def test_vary_seed_skips_engine_random():
    """-1 是引擎随机种子，本来就不会重复。"""
    assert _apply_seed({"seed": -1}, {}, 5, "increment") is None


def test_vary_seed_tolerates_junk_base():
    assert _apply_seed({"seed": "abc"}, {}, 5, "increment") is None
    assert _apply_seed({}, {}, 5, "increment") is None
