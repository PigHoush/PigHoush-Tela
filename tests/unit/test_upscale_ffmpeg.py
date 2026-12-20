"""超分快速档的 ffmpeg 查找：先认 ffmpeg_dir，找不到再退回 PATH；都没有要报清楚。

回归：app/upscale.py 原来写的是 `shutil.which("ffmpeg")` 再 `if ffmpeg == ""`：
- which 找不到时返回 None，`None == ""` 永远为假，提示永远不触发，argv[0] 直接拿到 None；
- 只查 PATH，不认 settings.ffmpeg_dir —— 本机 ffmpeg 放在 engine/ 下、不在 PATH 时快速超分必挂。
"""

import types

import pytest

import app.media as media
import app.upscale as upscale


@pytest.fixture()
def src_image(tmp_path):
    p = tmp_path / "frame.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\n")
    return p


@pytest.fixture(autouse=True)
def fake_probe(monkeypatch):
    monkeypatch.setattr(media, "probe", lambda _p: {
        "ok": True, "width": 640, "height": 360, "fps": 24, "duration": 1.0, "has_audio": False,
    })


def _use_ffmpeg_dir(monkeypatch, directory: str) -> None:
    monkeypatch.setattr("app.settings.load", lambda: types.SimpleNamespace(ffmpeg_dir=directory))


def test_fast_prefers_ffmpeg_dir_over_path(monkeypatch, tmp_path, src_image):
    """ffmpeg_dir 里有的优先用，即使 PATH 里没有 ffmpeg。"""
    cand = tmp_path / "ffmpeg"
    cand.write_bytes(b"")
    _use_ffmpeg_dir(monkeypatch, str(tmp_path))
    monkeypatch.setattr(media.shutil, "which", lambda _name: None)

    p = upscale.plan({"path": str(src_image), "scale": 2, "mode": "fast"})

    assert p["mode"] == "fast"
    assert p["argv"][0] == str(cand)


def test_fast_falls_back_to_path_when_ffmpeg_dir_empty(monkeypatch, src_image):
    """ffmpeg_dir 没配或里面没文件时，仍然认 PATH（老行为不丢）。"""
    _use_ffmpeg_dir(monkeypatch, "")
    monkeypatch.setattr(media.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "ffmpeg" else None)

    p = upscale.plan({"path": str(src_image), "scale": 2, "mode": "fast"})

    assert p["argv"][0] == "/usr/bin/ffmpeg"


def test_fast_missing_ffmpeg_raises_value_error(monkeypatch, src_image):
    """两处都找不到时抛 ValueError，而不是把 None 塞进 argv。"""
    _use_ffmpeg_dir(monkeypatch, "")
    monkeypatch.setattr(media.shutil, "which", lambda _name: None)

    with pytest.raises(ValueError, match="没有 ffmpeg"):
        upscale.plan({"path": str(src_image), "scale": 2, "mode": "fast"})


def test_image_engine_mode_falls_back_to_fast_uses_ffmpeg_dir(monkeypatch, tmp_path, src_image):
    """单张图片选 engine 会落到快速档，同样要能认到 ffmpeg_dir 里的 ffmpeg。"""
    cand = tmp_path / "ffmpeg"
    cand.write_bytes(b"")
    _use_ffmpeg_dir(monkeypatch, str(tmp_path))
    monkeypatch.setattr(media.shutil, "which", lambda _name: None)

    p = upscale.plan({"path": str(src_image), "scale": 2, "mode": "engine"})

    assert p["mode"] == "fast"
    assert p["argv"][0] == str(cand)
