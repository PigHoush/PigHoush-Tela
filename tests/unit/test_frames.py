"""帧网格与路径 token：纯函数，不碰引擎也不碰显存。

帧数落在 17k+5 上（22 / 39 / 56 …），最短 22 帧、单段上限 515 帧，
这些是引擎底座按 5 帧一拍出帧推出来的硬约束，改坏了整片会缺尾拍。
"""

import pytest

from app.jobkit.plan import human_seconds, shot_frames
from app.paths import (FPS, FRAME_FLOOR, FRAME_MAX, FRAME_MIN, FRAME_STEP, WINDOW_MIN,
                       frames_ok, from_portable, nearest_legal_frame, snap_frames,
                       snap_window_frames, snap_window_overlap, to_portable, INPUT, OUTPUTS, ROOT)

LEGAL = [FRAME_FLOOR + k * FRAME_STEP for k in range(1, 31)]


@pytest.mark.parametrize("frames", LEGAL)
def test_grid_values_are_legal(frames):
    assert frames_ok(frames)


@pytest.mark.parametrize("frames", [0, 1, 5, 21, 23, 40, 100, 514, 516])
def test_off_grid_values_are_illegal(frames):
    assert not frames_ok(frames)


def test_shortest_shot_is_22_frames():
    assert FRAME_MIN == 22
    assert frames_ok(FRAME_MIN)
    assert not frames_ok(FRAME_MIN - 1)


@pytest.mark.parametrize("seconds", [0, 0.5, 1, 2, 5, 10, 21])
def test_snap_frames_always_lands_on_grid(seconds):
    got = snap_frames(seconds)
    assert frames_ok(got)
    assert FRAME_MIN <= got <= FRAME_MAX + FRAME_STEP


def test_snap_frames_picks_nearest_grid_point():
    # 5 秒 = 120 帧，最近的合法值是 17*7+5 = 124
    assert snap_frames(5) == 124
    assert snap_frames(1) == 22


@pytest.mark.parametrize("value", [20, 23, 24, 38, 500])
def test_nearest_legal_frame_is_close_and_legal(value):
    got = nearest_legal_frame(value)
    assert frames_ok(got)
    assert abs(got - value) <= FRAME_STEP


@pytest.mark.parametrize("value", [0, 1, 10, 21])
def test_nearest_legal_frame_clamps_to_shortest_shot(value):
    # 比最短一档还小时只能吸附到 22，不许给出比它更短的值
    assert nearest_legal_frame(value) == FRAME_MIN


def test_window_frames_never_below_double_step():
    assert snap_window_frames(141) == 141
    assert snap_window_frames(WINDOW_MIN - 10) >= WINDOW_MIN
    assert snap_window_frames(10 ** 6) == FRAME_MAX


def test_window_overlap_keeps_at_least_one_step_of_motion():
    window = 141
    for raw in (5, 39, 100, 500):
        overlap = snap_window_overlap(raw, window)
        assert frames_ok(overlap)
        assert window - overlap >= FRAME_STEP


def test_shot_frames_prefers_explicit_frames_then_seconds():
    assert shot_frames({"frames": 56}) == 56
    assert shot_frames({"seconds": 5}) == 124
    assert shot_frames({}) == 0


def test_human_seconds_uses_project_fps():
    assert FPS == 24
    assert human_seconds(48) == "48 帧 · 2.00s"


@pytest.mark.parametrize("root,tag", [(ROOT, "<ROOT>"), (OUTPUTS, "<OUT>"), (INPUT, "<IN>")])
def test_path_tokens_roundtrip(root, tag):
    raw = str(root / "deep" / "file.png")
    portable = to_portable(raw)
    assert portable.startswith(tag + "/")
    back = from_portable(portable)
    assert back.replace("\\", "/") == raw.replace("\\", "/")


def test_foreign_absolute_path_is_left_alone():
    raw = "Z:/somewhere/else/x.png"
    assert to_portable(raw) == raw
    assert from_portable(raw) == raw