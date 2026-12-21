"""auto 分窗：界面说的「对齐 N 窗」必须真的出现在命令行里。

issue #16：`window_mode=auto` + `||` 多拍时，gpuplan 会按拍数反推出窗长/重叠、
并把「对齐 8 窗」写进提示，但 flags 的 auto 分支返回空列表、build_argv 也不补，
参数从未到达引擎；引擎按显存自己切窗，一拍一镜落不到窗上（叠影 + 台词错乱）。

一拍一窗（docs §7.2）本身是对的约定，所以这里不动分窗判断，只锁「参数真的发出去」：
1. 多拍 → 窗数等于拍数，四参数进 argv，blend 用 warmup:4:5；
2. 单拍（没有 `||`）→ 一个 window 参数都不发，仍是整段直出；
3. 提示语只在真下发时才写「对齐 N 窗 / 已下发引擎」。
"""

from app.jobkit import flags, gpuplan, plan

BEATS8 = " || ".join([f"beat {i} action" for i in range(1, 9)])


def _judge(width, height, frames=1178, card_gb=48.0, free_gb=46.0, prompt=BEATS8):
    return gpuplan.judge(
        width=width, height=height, frames=frames, fps=24,
        checkpoint="minimax_h3_ref2va_int8_convrot.safetensors", quant="int8",
        prompt=prompt, window_mode="auto",
        card_gb=card_gb, free_gb=free_gb,
    )


def test_multi_beat_aligns_and_sends_four_flags():
    for size in ((1920, 1088), (1056, 608)):
        plan_win = _judge(*size)
        params = plan_win["auto_window_params"]
        assert plan_win["auto_windowed"] is True
        assert params["windows"] == plan_win["actual_windows"] == 8
        assert params["frames"] % 17 == 5 and params["overlap"] % 17 == 5
        assert "已下发引擎" in plan_win["summary"]
        assert "flags sent to the engine" in plan_win["summary_en"]

    eff = {"window_mode": "auto", "window_frames": params["frames"],
           "window_overlap": params["overlap"], "window_auto_params": True}
    got = flags._window(eff)
    assert got[:6] == ["--window-frames", str(params["frames"]),
                       "--window-overlap", str(params["overlap"]), "--window-rope", "local"]
    assert got[-2:] == ["--window-blend", "warmup:4:5"]


def test_single_beat_sends_no_window_flags():
    plan_win = _judge(1056, 608, prompt="one take of an office talk")
    assert plan_win["auto_window_params"] == {}
    assert plan_win["use_window"] is False
    assert "对齐" not in plan_win["summary"]


def test_auto_without_params_still_sends_nothing():
    assert flags._window({"window_mode": "auto", "window_frames": 209}) == []
    assert flags._window({"window_mode": "off"}) == ["--window-frames", "0"]


def test_auto_window_eff_injects_only_when_judge_says_windowed(monkeypatch):
    eff = {"mode": "video", "window_mode": "auto", "window_frames": 0}
    monkeypatch.setattr(gpuplan, "judge_effective",
                        lambda *a, **k: {"auto_window_params": {"frames": 209, "overlap": 39,
                                                               "blend": "warmup:4:5", "windows": 8}})
    out = plan._auto_window_eff(eff, {"gpu_index": 0})
    assert out["window_frames"] == 209 and out["window_overlap"] == 39
    assert out["window_auto_params"] is True and eff.get("window_auto_params") is None

    monkeypatch.setattr(gpuplan, "judge_effective", lambda *a, **k: {"auto_window_params": {}})
    assert plan._auto_window_eff(eff, {"gpu_index": 0}) is eff
