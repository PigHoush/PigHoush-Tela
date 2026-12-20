"""工具路径 sweep 回归：环境体检（envprobe）与媒体处理（media.tool）必须认同一份 ffmpeg。

#1 之后体检会按「配置目录 → 配置目录\\bin → 引擎同目录 → PATH」找 ffmpeg，
但 media.tool 原来只看配置目录根下，导致体检通过、抽帧/合并/快速超分却报缺 ffmpeg。
"""

import pathlib
import types

from app import envprobe, media


def _touch(path: pathlib.Path) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return path


def _no_path(monkeypatch) -> None:
    monkeypatch.setattr(media.shutil, "which", lambda name: "")


def _cfg(monkeypatch, ffmpeg_dir: str = "", engine_path: str = "") -> None:
    monkeypatch.setattr(
        "app.settings.load",
        lambda: types.SimpleNamespace(ffmpeg_dir=ffmpeg_dir, engine_path=engine_path),
    )


def test_media_tool_finds_ffmpeg_in_configured_bin_dir(monkeypatch, tmp_path):
    """用户把 ffmpeg 解压目录填进 ffmpeg_dir（exe 在 bin\\ 里）时两边都要找到。"""
    _no_path(monkeypatch)
    exe = _touch(tmp_path / "ffmpeg" / "bin" / "ffmpeg.exe")
    _cfg(monkeypatch, ffmpeg_dir=str(tmp_path / "ffmpeg"))

    assert media.tool("ffmpeg") == str(exe)
    assert envprobe._find_ffmpeg(str(tmp_path / "ffmpeg"), "") == str(exe)


def test_media_tool_finds_ffprobe_in_same_bin_dir(monkeypatch, tmp_path):
    _no_path(monkeypatch)
    exe = _touch(tmp_path / "ffmpeg" / "bin" / "ffprobe.exe")
    _cfg(monkeypatch, ffmpeg_dir=str(tmp_path / "ffmpeg"))

    assert media.tool("ffprobe") == str(exe)


def test_media_tool_falls_back_to_engine_dir(monkeypatch, tmp_path):
    """配置目录里没有对应文件时，要认引擎同目录那份（与体检一致）。"""
    _no_path(monkeypatch)
    cfg_dir = tmp_path / "ffmpeg"
    cfg_dir.mkdir()
    exe = _touch(tmp_path / "engine" / "ffmpeg.exe")
    _cfg(
        monkeypatch,
        ffmpeg_dir=str(cfg_dir),
        engine_path=str(tmp_path / "engine" / "tela.exe"),
    )

    assert media.tool("ffmpeg") == str(exe)
    assert envprobe._find_ffmpeg(str(cfg_dir), str(tmp_path / "engine")) == str(exe)


def test_media_tool_finds_ffmpeg_in_engine_bin_dir(monkeypatch, tmp_path):
    _no_path(monkeypatch)
    exe = _touch(tmp_path / "engine" / "bin" / "ffmpeg.exe")
    _cfg(monkeypatch, engine_path=str(tmp_path / "engine" / "tela.exe"))

    assert media.tool("ffmpeg") == str(exe)


def test_media_tool_prefers_configured_dir_over_engine_dir(monkeypatch, tmp_path):
    _no_path(monkeypatch)
    configured = _touch(tmp_path / "cfg" / "ffmpeg.exe")
    _touch(tmp_path / "engine" / "ffmpeg.exe")
    _cfg(
        monkeypatch,
        ffmpeg_dir=str(tmp_path / "cfg"),
        engine_path=str(tmp_path / "engine" / "tela.exe"),
    )

    assert media.tool("ffmpeg") == str(configured)


def test_media_tool_falls_back_to_path(monkeypatch, tmp_path):
    _cfg(monkeypatch, ffmpeg_dir=str(tmp_path))
    monkeypatch.setattr(media.shutil, "which", lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else "")

    assert media.tool("ffmpeg") == "/usr/bin/ffmpeg"


def test_media_tool_returns_empty_when_nowhere(monkeypatch, tmp_path):
    _no_path(monkeypatch)
    _cfg(monkeypatch, ffmpeg_dir=str(tmp_path), engine_path=str(tmp_path / "engine" / "tela.exe"))

    assert media.tool("ffmpeg") == ""
    assert envprobe._find_ffmpeg(str(tmp_path), str(tmp_path / "engine")) == ""