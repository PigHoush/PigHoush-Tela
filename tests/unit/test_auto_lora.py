"""lora=auto 的自动挂载口径：混合底座不能按 fl2va 分支去找不存在的纯文生权重。"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from app.jobkit import plan

PIKA = "pika_h3_flex_ref2va_v1_bf16.safetensors"
TURBO8 = "minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors"
FL2V8 = "minimax_h3_fl2v_turbo_8step_v1.safetensors"


def _loras(tmp_path, *names):
    d = tmp_path / "loras"
    d.mkdir(exist_ok=True)
    for one in names:
        (d / one).write_bytes(b"")
    return str(tmp_path)


def test_hybrid_fl2va_ref2va_picks_ref2va_lora(tmp_path):
    # 混合底座名字里带 fl2va：不能走 fl2v 分支（本机没有纯文生权重），要挂 ref2va 那条
    root = _loras(tmp_path, PIKA, TURBO8)
    got = plan._auto_lora_pick(
        "minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors", "ref2va", "video", root)
    assert got == PIKA


def test_hybrid_without_ref2va_lora_returns_empty(tmp_path):
    # 只有纯文生权重时宁可空着，也不能把 fl2v turbo 硬挂到 ref2va 底座上
    root = _loras(tmp_path, FL2V8)
    got = plan._auto_lora_pick(
        "minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors", "ref2va", "video", root)
    assert got == ""


def test_pure_fl2va_still_takes_fl2v_turbo(tmp_path):
    root = _loras(tmp_path, PIKA, FL2V8)
    got = plan._auto_lora_pick("minimax_h3_fl2va_pruned_int8_convrot.safetensors",
                               "fl2va", "video", root)
    assert got == FL2V8


def test_image_mode_never_mounts_lora(tmp_path):
    root = _loras(tmp_path, PIKA)
    assert plan._auto_lora_pick("minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors",
                                "ref2va", "image", root) == ""


def test_empty_loras_dir_returns_empty(tmp_path):
    assert plan._auto_lora_pick(
        "minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors", "ref2va", "video",
        str(tmp_path)) == ""
