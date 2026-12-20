"""OK_DRIVER detail must include the GPU VRAM reported by envprobe._gpus().

Regression (#6): app/envfix.py read `memory_total`, but envprobe._gpus()
returns `vram_total_mb`, so the driver check never showed VRAM.
"""

import types

import app.envfix as envfix
import app.envprobe as envprobe


def _plan_with_gpu(monkeypatch, tmp_path, gpu):
    engine = tmp_path / "tela.exe"
    engine.write_bytes(b"")
    fake_settings = types.SimpleNamespace(
        engine_path=str(engine), ffmpeg_dir=str(tmp_path), models_dir="")
    monkeypatch.setattr(envfix.settings, "load", lambda: fake_settings)
    monkeypatch.setattr(envfix.doctorinfo, "catalogs", lambda: {"checkpoints": []})
    monkeypatch.setattr(envfix.doctorinfo, "report", lambda: {"report": {}})
    monkeypatch.setattr(envfix, "find_cublas", lambda: None)
    monkeypatch.setattr(envfix, "load_index", lambda: [])
    monkeypatch.setattr(envprobe, "_gpus", lambda: [gpu])
    monkeypatch.setattr(envprobe, "_find_ffmpeg", lambda *_args: "")
    return envfix.plan()


def test_ok_driver_detail_includes_vram_in_gb(monkeypatch, tmp_path):
    gpu = {"index": 0, "name": "NVIDIA GeForce RTX 4090 D",
           "vram_total_mb": 49140, "vram_used_mb": 2342, "driver": "621.47"}

    plan = _plan_with_gpu(monkeypatch, tmp_path, gpu)

    item = next(x for x in plan["items"] if x["code"] == "OK_DRIVER")
    assert item["detail"] == "NVIDIA GeForce RTX 4090 D 48G"


def test_old_driver_detail_also_includes_vram(monkeypatch, tmp_path):
    gpu = {"index": 0, "name": "NVIDIA GeForce RTX 3090",
           "vram_total_mb": 24576, "vram_used_mb": 0, "driver": "560.10"}

    plan = _plan_with_gpu(monkeypatch, tmp_path, gpu)

    item = next(x for x in plan["items"] if x["code"] == "E_DRIVER")
    assert item["detail"] == "NVIDIA GeForce RTX 3090 24G"


def test_driver_detail_omits_vram_when_unknown(monkeypatch, tmp_path):
    gpu = {"index": 0, "name": "NVIDIA GeForce RTX 4090 D",
           "vram_total_mb": 0, "vram_used_mb": 0, "driver": "621.47"}

    plan = _plan_with_gpu(monkeypatch, tmp_path, gpu)

    item = next(x for x in plan["items"] if x["code"] == "OK_DRIVER")
    assert item["detail"] == "NVIDIA GeForce RTX 4090 D"