"""成片底部安全区处理：比例/方式收口与 ffmpeg 过滤串，都是纯函数，不碰真片。"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from app import media
from app.jobkit import plan


def test_pct_zero_means_off():
    assert plan._safe_crop_pct(0) == 0.0
    assert plan._safe_crop_pct(None) == 0.0
    assert plan._safe_crop_pct("") == 0.0
    assert plan._safe_crop_pct(-3) == 0.0


def test_pct_is_clamped_and_numeric():
    assert plan._safe_crop_pct("10") == 10.0
    assert plan._safe_crop_pct(6.5) == 6.5
    # 误填 80 不许把画面裁穿；上限随实测字幕行位（80%–94%）放到 20
    assert plan._safe_crop_pct(80) == 20.0
    assert plan._safe_crop_pct("abc") == 0.0


def test_mode_falls_back_to_crop():
    assert plan._safe_crop_mode("bar") == "bar"
    assert plan._safe_crop_mode("BAR") == "bar"
    assert plan._safe_crop_mode("crop") == "crop"
    assert plan._safe_crop_mode("") == "crop"
    assert plan._safe_crop_mode("blur") == "crop"
    assert plan._safe_crop_mode(None) == "crop"
    assert media.safe_mode("bar") == "bar"
    assert media.safe_mode(123) == "crop"


def test_filter_keeps_even_dimensions():
    vf = media.crop_filter(8)
    assert vf.startswith("crop=") and "trunc(iw/2)*2" in vf and "trunc(ih*0.9200/2)*2" in vf


def test_filter_empty_when_off():
    assert media.crop_filter(0) == ""
    assert media.crop_filter("") == ""
    assert media.crop_filter(None) == ""
    assert media.bar_filter(0) == ""


def test_filter_clamped_same_as_plan():
    assert media.crop_filter(80) == media.crop_filter(20)
    assert media.bar_filter(80) == media.bar_filter(20)


def test_bar_filter_keeps_frame_size():
    vf = media.bar_filter(20)
    # 起盖行按偶数对齐、高度补到末行，否则 yuv420p 下末行会漏一条原画面（0.15.68 实测踩到）
    assert vf.startswith("drawbox=") and "y=trunc(ih*0.8000/2)*2" in vf
    assert "h=ih-trunc(ih*0.8000/2)*2" in vf
    assert "crop" not in vf


def test_safe_filter_dispatch():
    assert media.safe_filter(20, "crop") == media.crop_filter(20)
    assert media.safe_filter(20, "bar") == media.bar_filter(20)
    assert media.safe_filter(0, "bar") == ""
