"""续接锚帧与整段帧数的关系。

`--extend <片>:<n>` 的 n 是「从上一段锁多少帧」，它占用的是目标总帧数；
锚帧 ≥ 整段帧数时引擎没有可生成的帧，真片上直接以
`tela: pack: --extend clips cover 100% of target video leaving zero generated frames` 退出（码 1）。
"""

from app.jobkit.plan import normalize_video

CFG = {"models_dir": "E:\\ComfyUI-MiniMaxH3Director\\ComfyUI\\models",
       "default_aspect": "16:9", "default_mp": "0.6"}


def _codes(seconds, extends):
    req = {"mode": "video", "seconds": seconds, "aspect": "16:9", "mp": "0.6",
           "prompt": "a person walks", "extends": extends}
    body = normalize_video(req, CFG, [])
    return body, {c["code"] for c in body["conflicts"]}


def test_anchor_equal_to_total_is_blocked():
    # 39 帧锚 + 39 帧整段：锚占满，一个生成帧都不剩
    body, codes = _codes(39 / 24, ["D:/prev.mp4:39"])
    assert "E_EXTEND_FRAMES" in codes
    assert body["has_errors"] is True


def test_anchor_bigger_than_total_is_blocked():
    body, codes = _codes(22 / 24, ["D:/prev.mp4:56"])
    assert "E_EXTEND_FRAMES" in codes


def test_enough_room_is_clean():
    # 90 帧整段 + 39 帧锚 = 51 帧新生成，不拦也不提示
    body, codes = _codes(90 / 24, ["D:/prev.mp4:39"])
    assert "E_EXTEND_FRAMES" not in codes
    assert "W_EXTEND_TIGHT" not in codes


def test_too_little_room_warns():
    # 56 帧整段 + 39 帧锚 = 17 帧新生成（不足一拍），只预警不拦
    body, codes = _codes(56 / 24, ["D:/prev.mp4:39"])
    assert "W_EXTEND_TIGHT" in codes
    assert "E_EXTEND_FRAMES" not in codes


def test_no_anchor_no_diagnosis():
    body, codes = _codes(39 / 24, [])
    assert "E_EXTEND_FRAMES" not in codes
    assert "W_EXTEND_TIGHT" not in codes

