"""`--extend` 规格串的方向拼装。

引擎对**视频**的裸 `路径:帧数` 取的是头部（`extend_uses_tail()` 在 encode.cpp
里对视频恒返回 false），而续接的产品语义永远是「接上一段结尾」。所以拼装层必须
把方向显式写出来，缺省按 `tail` 发；用户显式选 `auto` 才把方向交回引擎。
"""

from app.jobkit.uiadapter import _extend_specs


def _spec(**kw):
    item = {"path": "D:/prev.mp4"}
    item.update(kw)
    return _extend_specs({"extend_items": [item]})


def test_default_anchor_is_tail():
    # 不给方向时按续接语义发 tail，避免引擎默认取头部
    assert _spec(frames=39) == ["D:/prev.mp4:39:tail"]


def test_head_explicit():
    assert _spec(frames=39, anchor="head") == ["D:/prev.mp4:39:head"]


def test_auto_omits_direction():
    # 显式 auto：一个字都不加，方向完全交回引擎
    assert _spec(frames=39, anchor="auto") == ["D:/prev.mp4:39"]


def test_at_comes_before_anchor():
    assert _spec(frames=39, at=-2) == ["D:/prev.mp4:39:at=-2:tail"]


def test_no_audio_and_soft_tail_order():
    assert _spec(frames=39, noAudio=True, soft=True) == ["D:/prev.mp4:39:tail:no-audio:soft"]


def test_unknown_anchor_falls_back_to_tail():
    assert _spec(frames=17, anchor="weird") == ["D:/prev.mp4:17:tail"]


def test_path_only_still_gets_direction():
    # 连帧数都不给也要带方向，否则引擎按头部取一整段
    assert _spec() == ["D:/prev.mp4:tail"]


def test_latent_path_keeps_direction():
    # latent 中转文件同样要带 tail：引擎只在未指定方向时才看 at 正负
    assert _extend_specs({"extend_items": [{"path": "E:/out/beat1.safetensors", "frames": 39}]}) == [
        "E:/out/beat1.safetensors:39:tail"
    ]


def test_empty_items():
    assert _extend_specs({"extend_items": []}) == []
    assert _extend_specs({}) == []


def test_blank_path_skipped():
    assert _extend_specs({"extend_items": [{"path": "  ", "frames": 39}]}) == []
