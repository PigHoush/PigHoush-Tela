"""issue #15：长时长提示「需要分窗」只在真的不分窗时才发。

`window_mode=auto` + `||` 分段 >=2 会由 gpuplan 自动按段分窗，每窗都在 30 秒内；
这时 `W_SECONDS_LONG` 与副行「已按 || 自动分窗」自相矛盾，而且它原来还带
`{"seconds": 30}` 的修复补丁，一点「按建议改一遍」就把长片截短。
"""

from app.jobkit.plan import normalize_video

CFG = {"default_aspect": "16:9", "default_mp": "0.6"}
BEATS8 = " || ".join([f"subject_definitions:\n<Subject 1> hero\nbeat {i}" for i in range(1, 9)])


def _body(prompt=BEATS8, seconds=49.0, window_mode="auto", dwd=""):
    req = {"mode": "video", "seconds": seconds, "aspect": "16:9", "mp": "2.0",
           "prompt": prompt, "window_mode": window_mode}
    if dwd:
        req["dwd_adapter"] = dwd
    return normalize_video(req, CFG, [])


def _hit(body, code):
    return [c for c in body["conflicts"] if c["code"] == code]


def test_auto_split_suppresses_seconds_long():
    # 49 秒 + 8 段 || + 自动分窗：不该再报「需要分窗」
    body = _body()
    codes = {c["code"] for c in body["conflicts"]}
    assert "W_SECONDS_LONG" not in codes
    # 本用例不带模型清单，所以还会有 E_NO_CKPT 这类与时长无关的码；只钉本 issue 关心的那几条
    assert codes <= {"W_NO_MODELS_DIR", "E_NO_CKPT"}, codes


def test_single_segment_still_warns_without_fix_patch():
    # 只有一段、49 秒直跑：警告保留，但不能带会把时长改成 30 的补丁
    body = _body(prompt="a long single take", seconds=49.0)
    hits = _hit(body, "W_SECONDS_LONG")
    assert len(hits) == 1
    assert "fix" not in hits[0] or not hits[0]["fix"], hits[0]
    assert hits[0].get("params", {}).get("seconds")


def test_manual_windows_do_not_warn():
    # 手动画好了窗，不需要再提示「需要分窗」
    body = _body(window_mode="manual")
    assert not _hit(body, "W_SECONDS_LONG")


def test_dwd_adapter_keeps_the_warning():
    # 挂了 DWD adapter 时不会自动分窗，长片仍要提示（且仍不带截短补丁）
    body = _body(dwd="E:/models/dwd_xl.safetensors")
    hits = _hit(body, "W_SECONDS_LONG")
    assert len(hits) == 1
    assert "fix" not in hits[0] or not hits[0]["fix"], hits[0]


def test_short_video_never_warns():
    body = _body(prompt="short clip", seconds=5.0)
    assert not _hit(body, "W_SECONDS_LONG")
