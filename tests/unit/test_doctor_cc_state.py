"""顶栏硬件体检的三态口径：未检测 / 不支持 / 正常，不能被压成一个布尔值。

issue #14：没配引擎或没探到卡时 cc=0，旧口径把它当成「架构不支持」并拼出 sm_0 / sm_undefined。
"""

import pytest

from app import modelcat


def _doctor(gpu, gpus=None):
    """用假 cat/env 直接走 doctor_block，不碰真实引擎自述。"""
    env = {"gpus": gpus or [], "memory": {}, "vram_presets": {}}
    return modelcat.doctor_block(env, {"gpu": gpu, "version": ""})


def test_no_gpu_is_unknown_not_unsupported():
    doc = _doctor({})
    assert doc["cc_known"] is False
    assert doc["cc_state"] == "unknown"
    assert doc["cc_supported"] is False
    assert doc["gpu_cc"] == 0


def test_old_arch_is_unsupported():
    doc = _doctor({"name": "Tesla V100", "cc": 70})
    assert doc["cc_known"] is True
    assert doc["cc_state"] == "unsupported"
    assert doc["cc_supported"] is False


def test_supported_arch_is_ok():
    doc = _doctor({"name": "RTX 4090", "cc": 89})
    assert doc["cc_known"] is True
    assert doc["cc_state"] == "ok"
    assert doc["cc_supported"] is True


@pytest.mark.parametrize("cc", [0, None, "0"])
def test_falsy_cc_never_claims_supported(cc):
    doc = _doctor({"cc": cc})
    assert doc["cc_state"] == "unknown"
    assert doc["cc_supported"] is False
