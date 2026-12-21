"""显存预算换算的边界：读数入口是外部的，换算本身必须可复算。"""

from app.jobkit import gpuplan


def _judge(**kw):
    base = dict(width=1344, height=768, frames=124, fps=24,
                checkpoint="minimax_h3_ref2va_pruned_int4.safetensors",
                card_gb=32.0, free_gb=30.8)
    base.update(kw)
    return gpuplan.judge(**base)


def test_precision_from_quant_wins_over_filename():
    assert gpuplan.precision_of("xxx_int8.safetensors", "w4a8") == "int4"
    assert gpuplan.precision_of("xxx_int8.safetensors", "") == "int8"
    assert gpuplan.precision_of("minimax-h3-ref2va-int4.safetensors") == "int4"
    assert gpuplan.precision_of("mystery.safetensors") == "int4"


def test_resident_is_fixed_per_precision():
    assert gpuplan.resident_gb("int4") == 12.8
    assert gpuplan.resident_gb("nvfp4") == 13.8
    assert gpuplan.resident_gb("int8") == 24.2
    assert gpuplan.resident_gb("bf16") == 42.0
    assert gpuplan.resident_gb("认不出的精度") == 12.8


def test_safe_line_steps_by_card_size():
    assert gpuplan.safe_line_gb(32.0) == 28.0     # 扣 3.2 桌面 + 0.8 缓冲
    assert gpuplan.safe_line_gb(24.0) == 20.4     # 扣 2.8 + 0.8
    assert gpuplan.safe_line_gb(12.0) == 9.6      # 扣 1.8 + 0.6
    assert gpuplan.safe_line_gb(8.0) == 6.3       # 扣 1.2 + 0.5
    assert gpuplan.safe_line_gb(6.0) == 4.5       # 扣 1.1 + 0.4
    assert gpuplan.safe_line_gb(0.0) == 0.0


def test_safe_line_only_uses_free_when_card_is_mostly_idle():
    # 空载（空闲 30.8G ≥ 45%）与不传空闲，结果一致
    assert gpuplan.safe_line_gb(32.0, 30.8) == gpuplan.safe_line_gb(32.0)
    # 卡上有大量占用但没到 45% 空闲时，按台阶算，不按空闲量打折
    assert gpuplan.safe_line_gb(32.0, 10.0) == 28.0


def test_budget_presets_for_32g():
    p = gpuplan.budget_presets(32.0)
    assert p["recommended_gb"] == 25.0
    assert p["recommended_flag"] == "25gb"
    assert p["low_gb"] == 19.0
    assert p["high_gb"] == 27.0
    assert p["max_custom_gb"] == 30.7


def test_budget_flag_formatting():
    assert gpuplan.budget_flag(12.0) == "12gb"
    assert gpuplan.budget_flag(4.5) == "4600mb"
    assert gpuplan.budget_flag(1.0) == "4gb"       # 下限 4G


def test_activation_grows_with_workload_and_refs():
    base = gpuplan.activation_gb(5.33)
    assert base == 2.99
    assert gpuplan.activation_gb(20.0) > base
    assert gpuplan.activation_gb(5.33, refs=3) == round(base * 1.25, 2)
    assert gpuplan.activation_gb(5.33, cfg=1.5) == round(base * 1.65, 2)
    assert gpuplan.activation_gb(5.33, spark_off=True) == 4.33


def test_image_activation_uses_area():
    assert gpuplan.image_activation_gb(3.69) == 1.72
    assert gpuplan.image_activation_gb(3.69, cfg=2.0) == round((0.8 + 0.9225) * 1.55, 2)


def test_windows_follow_stride():
    assert gpuplan.windows_for(124, 141, 39) == 1
    assert gpuplan.windows_for(481, 141, 39) == 5
    assert gpuplan.windows_for(481, 158, 39) == 4


def test_window_for_beats_lands_on_grid():
    wf, wo = gpuplan.window_for_beats(481, 4, 39)
    assert wf == 158 and wo == 39
    assert gpuplan.windows_for(481, wf, wo) == 4
    assert (wf - 5) % 17 == 0 and (wo - 5) % 17 == 0


def test_big_card_is_quiet():
    """0.98MP×5s 在 32G int4 上属宽裕，不该因为固定像素·秒线亮黄。"""
    r = _judge()
    assert r["level"] == "ok"
    assert r["resident_gb"] == 12.8
    assert r["peak_gb"] < r["safe_gb"]
    assert "显存充裕" in r["summary"]


def test_int8_base_costs_more_and_still_fits_32g():
    r = _judge(quant="int8")
    r4 = _judge()
    assert r["peak_gb"] > r4["peak_gb"]
    assert r["level"] == "ok"


def test_mid_card_streams_instead_of_warning():
    """12G 卡跑同一档：把预算降下来跑，而不是报错。"""
    r = _judge(card_gb=12.0, free_gb=11.0)
    assert r["level"] == "ok"
    assert r["budget"] == "9gb"


def test_tiny_card_warns():
    r = _judge(card_gb=3.0, free_gb=1.0)
    assert r["level"] == "warn"
    assert r["stream_floor_tight"] is True


def test_heavy_job_on_small_card_warns():
    r = _judge(width=2688, height=1512, frames=120, card_gb=12.0, free_gb=10.0)
    assert r["level"] == "warn"


def test_commit_tight_reports_error(monkeypatch):
    monkeypatch.setattr(gpuplan, "_commit_state", lambda: (10.0, 0.0))
    r = _judge()
    assert r["level"] == "err"
    assert r["commit_tight"] is True
    assert r["need_commit_gb"] == 41.0        # int4 底座 13 + 文本不量化 28


def test_text_int4_lowers_commit_need():
    assert gpuplan.commit_need_gb("int4", "auto") == 41.0
    assert gpuplan.commit_need_gb("int4", "int4") == 29.0
    assert gpuplan.commit_need_gb("bf16", "int4") == 38.0


def test_no_gpu_reading_stays_quiet(monkeypatch):
    monkeypatch.setattr(gpuplan.sysmon, "gpu", lambda *a, **k: {})
    monkeypatch.setattr(gpuplan, "_commit_state", lambda: (0.0, 0.0))
    r = gpuplan.judge(width=1344, height=768, frames=124,
                      checkpoint="x_int4.safetensors")
    assert r["level"] == "ok"
    assert r["card_gb"] == 0.0


def test_prompt_beats_auto_window():
    r = _judge(frames=481, prompt="a||b||c||d")
    assert r["use_window"] is True
    assert r["actual_windows"] == 4
    # issue #16：分窗参数真下发了，文案从「自动分窗」改成「按拍数分窗（已下发引擎）」
    assert "按 || 拍数分窗（已下发引擎）" in r["summary"]
    assert r["level"] == "ok"


def test_swap_auto_window_needs_long_take():
    short = _judge(frames=124, is_swap=True, card_gb=16.0, free_gb=15.0)
    assert short["use_window"] is False
    long = _judge(frames=481, is_swap=True, card_gb=16.0, free_gb=15.0)
    assert long["use_window"] is True


def test_budget_mode_custom_and_high():
    low = _judge(card_gb=16.0, free_gb=15.0, budget_mode="low")
    high = _judge(card_gb=16.0, free_gb=15.0, budget_mode="high")
    assert low["budget_mode"] == "low"
    assert high["budget_mode"] == "high"