"""RefMod 概念包：删得准、编得全。

两条老账：
① 列表里单文件显示的是去后缀的名字，删除却按这个名字直拼路径，结果是 404；
② 页面早把概念类型传过来了，编译却只拼 --retention / --dtype，概念恒为空。
"""

import pathlib
import time

import app.refmod as refmod


def _mkroot(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "refmods"
    root.mkdir(parents=True, exist_ok=True)
    return root


def test_delete_by_stem_finds_single_file(tmp_path):
    root = _mkroot(tmp_path)
    weight = root / "hero.safetensors"
    weight.write_bytes(b"stub")
    (root / "hero.json").write_text('{"concept": "character"}', encoding="utf-8")

    out = refmod.delete_refmod(str(tmp_path), "hero")

    assert out["ok"] is True
    assert not weight.exists()
    assert not (root / "hero.json").exists()          # 同名 sidecar 一起走，不留孤儿
    assert "hero.safetensors" in out["removed"]


def test_delete_by_filename_still_works(tmp_path):
    root = _mkroot(tmp_path)
    weight = root / "hero.safetensors"
    weight.write_bytes(b"stub")

    refmod.delete_refmod(str(tmp_path), "hero.safetensors")

    assert not weight.exists()


def test_delete_directory_package(tmp_path):
    root = _mkroot(tmp_path)
    pkg = root / "pack"
    pkg.mkdir()
    (pkg / "weights.safetensors").write_bytes(b"stub")

    out = refmod.delete_refmod(str(tmp_path), "pack")

    assert out["ok"] is True
    assert not pkg.exists()


def test_delete_missing_name_is_404(tmp_path):
    _mkroot(tmp_path)
    try:
        refmod.delete_refmod(str(tmp_path), "nothing")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("没有的包应当报 FileNotFoundError")


def test_delete_rejects_path_traversal(tmp_path):
    root = _mkroot(tmp_path)
    outside = tmp_path / "weight.safetensors"
    outside.write_bytes(b"keep me")

    for bad in ("../weight.safetensors", "..\\weight.safetensors", "..", "", "  ", "a/b"):
        try:
            refmod.delete_refmod(str(tmp_path), bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"名字 {bad!r} 应当被拒")
    assert outside.exists()
    assert root.exists()


class _FakeSettings:
    def __init__(self, engine: str, models: str):
        self.engine_path = engine
        self.models_dir = models


def _run_compile(tmp_path, monkeypatch, payload):
    engine = tmp_path / "tela.exe"
    engine.write_bytes(b"stub")
    shot = tmp_path / "ref.png"
    shot.write_bytes(b"stub")
    models = tmp_path / "models"
    models.mkdir(exist_ok=True)

    caught: list[list[str]] = []

    def fake_run(argv, **kwargs):
        caught.append(list(argv))

        class R:
            returncode = 0
            stdout = "ok"
            stderr = ""

        return R()

    monkeypatch.setattr(refmod.settings, "load", lambda: _FakeSettings(str(engine), str(models)))
    monkeypatch.setattr(refmod.subprocess, "run", fake_run)
    payload = dict(payload)
    payload.setdefault("images", [str(shot)])
    payload.setdefault("name", "hero")
    try:
        refmod.compile_refmod(payload)
        deadline = time.time() + 5
        while refmod.status()["running"] and time.time() < deadline:
            time.sleep(0.02)
        time.sleep(0.05)
    finally:
        with refmod._LOCK:
            refmod.STATE.update({"running": False, "name": "", "step": "idle", "error": ""})
    return caught


def test_compile_passes_concept(tmp_path, monkeypatch):
    caught = _run_compile(tmp_path, monkeypatch, {"concept": "character", "label": "主角"})

    assert caught, "应当真的起了命令行"
    argv = caught[0]
    assert "--concept" in argv
    assert argv[argv.index("--concept") + 1] == "character"
    assert "--retention" in argv and "--dtype" in argv


def test_compile_without_concept_omits_flag(tmp_path, monkeypatch):
    caught = _run_compile(tmp_path, monkeypatch, {"concept": "  "})

    argv = caught[0]
    assert "--concept" not in argv


def test_compile_name_cannot_escape(tmp_path, monkeypatch):
    engine = tmp_path / "tela.exe"
    engine.write_bytes(b"stub")
    shot = tmp_path / "ref.png"
    shot.write_bytes(b"stub")
    models = tmp_path / "models"
    models.mkdir(exist_ok=True)
    monkeypatch.setattr(refmod.settings, "load", lambda: _FakeSettings(str(engine), str(models)))
    try:
        refmod.compile_refmod({"images": [str(shot)], "name": "../evil"})
    except ValueError:
        pass
    else:
        raise AssertionError("穿出目录的名字应当被拒")
    assert refmod.status()["running"] is False
