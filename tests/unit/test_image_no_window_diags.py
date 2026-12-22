"""图片模式没有窗口概念：窗口类诊断不该出现在文生图的提示里（1.0.2 实测噪音）。"""

from app.jobkit.plan import normalize_video

CFG = {"default_aspect": "16:9", "default_mp": "0.6"}


def _body(mode, window_mode="manual", window_frames=0):
    req = {"mode": mode, "aspect": "16:9", "mp": "2.0", "prompt": "a quiet cafe at dawn",
           "window_mode": window_mode, "window_frames": window_frames}
    if mode == "video":
        req["seconds"] = 3.0
    return normalize_video(req, CFG, [])


def _codes(body):
    return {c["code"] for c in body["conflicts"]}


def test_image_mode_skips_window_diags():
    # 图片模式 frames 固定 1，单窗 73 帧必然"比整段长"，这条 info 对一张图毫无意义
    codes = _codes(_body("image", window_frames=73))
    assert "W_WINDOW_LONGER" not in codes
    assert "W_WINDOW_SNAP" not in codes


def test_video_mode_still_reports_window_longer():
    # 对照组：视频模式 3 秒 73 帧，单窗 141 帧仍在 17k+5 网格上且更长，必须照报
    codes = _codes(_body("video", window_frames=141))
    assert "W_WINDOW_LONGER" in codes
