"""配置里的路径要跟着工程走：存 token 写法、读时展开成本机绝对路径。

踩过的坑：`data/settings.json` 里写死 `D:\\...\\engine\\tela.exe`，工程搬到别的盘、
或整个目录拷到另一台电脑，启动就报找不到引擎；页面上看着配置好好的，实际全指着旧盘。
这里把三层语义钉住：token 能展开、空值落工程内默认、旧绝对路径失效时回退自带那份。
"""

import json
import pathlib

import pytest

from app import settings as S


@pytest.fixture()
def cfg(tmp_path, monkeypatch):
    """把配置文件指到临时目录，测完不碰用户的 data/settings.json。"""
    f = tmp_path / "settings.json"
    monkeypatch.setattr(S, "SETTINGS_FILE", f)
    return f


def _write(f, payload):
    f.write_text(json.dumps(payload), encoding="utf-8")


def test_token_expands_to_absolute(cfg):
    _write(cfg, {"engine_path": "<ROOT>/engine/tela.exe", "ffmpeg_dir": "<ROOT>/engine"})
    s = S.load()
    assert s.engine_path == str(S.ROOT / "engine" / "tela.exe")
    assert pathlib.Path(s.engine_path).is_absolute()
    assert s.ffmpeg_dir == str(S.ROOT / "engine")


def test_empty_paths_fall_back_inside_project(cfg):
    _write(cfg, {})
    s = S.load()
    assert s.engine_path == str(S.ROOT / "engine" / "tela.exe")
    assert s.ffmpeg_dir == str(S.ROOT / "engine")
    assert s.models_dir == str(S.ROOT / "models")


def test_save_stores_portable_token(cfg):
    _write(cfg, {"engine_path": str(S.ROOT / "engine" / "tela.exe"),
                 "ffmpeg_dir": str(S.ROOT / "engine")})
    S.save({})
    saved = json.loads(cfg.read_text(encoding="utf-8"))
    assert saved["engine_path"] == "<ROOT>/engine/tela.exe"
    assert saved["ffmpeg_dir"] == "<ROOT>/engine"


def test_external_model_dir_is_kept_verbatim(cfg):
    """外部模型目录不在工程内，没有 token 可写，必须原样保留。"""
    _write(cfg, {"models_dir": "Z:\\elsewhere\\models"})
    assert S.load().models_dir == "Z:\\elsewhere\\models"
    S.save({})
    assert json.loads(cfg.read_text(encoding="utf-8"))["models_dir"] == "Z:\\elsewhere\\models"


def test_dead_absolute_engine_path_falls_back_to_bundled(cfg, tmp_path, monkeypatch):
    """旧配置把引擎钉在已经不存在的路径上时，认工程内自带的那份。"""
    monkeypatch.setattr(S, "ROOT", tmp_path)
    bundled = tmp_path / "engine" / "tela.exe"
    bundled.parent.mkdir(parents=True)
    bundled.write_bytes(b"stub")
    _write(cfg, {"engine_path": "Q:\\gone\\engine\\tela.exe"})
    assert S.load().engine_path == str(bundled)


def test_extra_model_roots_round_trip(cfg):
    _write(cfg, {"extra_model_roots": ["<ROOT>/models"]})
    assert S.load().extra_model_roots == [str(S.ROOT / "models")]
    S.save({})
    assert json.loads(cfg.read_text(encoding="utf-8"))["extra_model_roots"] == ["<ROOT>/models"]
