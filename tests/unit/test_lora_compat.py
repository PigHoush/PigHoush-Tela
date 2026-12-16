"""LoRA 与底座的形状预检：用假的 safetensors 头测，不碰真权重。

真事：剪枝底座把 `blocks.N.adaln_proj.linear.weight` 存成 `[96768, 8]`（低秩形态），
给未剪枝底座训的 turbo LoRA 里同一条是 `lora_A [16, 2688]`；两边输入维不一样，
引擎在加载阶段就报 `lora_A is [16, 2688], expected [rank, 8]` 退出。
"""

import json, struct

from app.jobkit import lora_compat


def _write(path, shapes, prefix=""):
    table = {"__metadata__": {"format": "pt"}}
    for key, shape in shapes.items():
        table[prefix + key] = {"dtype": "BF16", "shape": list(shape), "data_offsets": [0, 0]}
    blob = json.dumps(table).encode()
    path.write_bytes(struct.pack("<Q", len(blob)) + blob)
    return path


def test_pruned_base_rejects_turbo_lora(tmp_path):
    base = _write(tmp_path / "base.safetensors", {
        "blocks.0.adaln_proj.linear.weight": (96768, 8),
        "blocks.0.attn.qkv.weight": (8064, 2688),
    })
    lora = _write(tmp_path / "turbo.safetensors", {
        "blocks.0.adaln_proj.linear.lora_A.weight": (16, 2688),
        "blocks.0.adaln_proj.linear.lora_B.weight": (96768, 16),
        "blocks.0.attn.qkv.lora_A.weight": (16, 2688),
        "blocks.0.attn.qkv.lora_B.weight": (8064, 16),
    })
    bad = lora_compat.mismatches(base, lora)
    assert [one["key"] for one in bad] == ["blocks.0.adaln_proj.linear"]
    assert bad[0]["base_in"] == 8
    assert bad[0]["lora_in"] == 2688


def test_unpruned_base_accepts_same_lora(tmp_path):
    base = _write(tmp_path / "base.safetensors", {
        "blocks.0.adaln_proj.linear.weight": (96768, 2688),
    })
    lora = _write(tmp_path / "turbo.safetensors", {
        "blocks.0.adaln_proj.linear.lora_A.weight": (16, 2688),
        "blocks.0.adaln_proj.linear.lora_B.weight": (96768, 16),
    })
    assert lora_compat.mismatches(base, lora) == []


def test_prefix_is_stripped_on_both_sides(tmp_path):
    base = _write(tmp_path / "base.safetensors", {
        "blocks.3.adaln_proj.linear.weight": (96768, 8),
    })
    lora = _write(tmp_path / "l.safetensors", {
        "blocks.3.adaln_proj.linear.lora_A.weight": (16, 2688),
    }, prefix="diffusion_model.")
    assert lora_compat.mismatches(base, lora)


def test_lora_keys_without_base_counterpart_are_ignored(tmp_path):
    base = _write(tmp_path / "base.safetensors", {"blocks.0.attn.qkv.weight": (8064, 2688)})
    lora = _write(tmp_path / "l.safetensors", {
        "blocks.0.some_other_proj.lora_A.weight": (16, 4096),
    })
    assert lora_compat.mismatches(base, lora) == []


def test_limit_caps_reported_rows(tmp_path):
    base = _write(tmp_path / "base.safetensors", {
        f"blocks.{i}.adaln_proj.linear.weight": (96768, 8) for i in range(8)
    })
    lora = _write(tmp_path / "l.safetensors", {
        f"blocks.{i}.adaln_proj.linear.lora_A.weight": (16, 2688) for i in range(8)
    })
    assert len(lora_compat.mismatches(base, lora, limit=2)) == 2


def test_broken_file_is_not_fatal(tmp_path):
    broken = tmp_path / "broken.safetensors"
    broken.write_bytes(b"\x00\x01")
    assert lora_compat.header(broken) == {}
    empty = tmp_path / "empty.safetensors"
    empty.write_bytes(b"")
    assert lora_compat.mismatches(empty, empty) == []


def test_missing_file_returns_empty(tmp_path):
    assert lora_compat.header(tmp_path / "nope.safetensors") == {}
    assert lora_compat.mismatches(tmp_path / "nope", tmp_path / "nope2") == []


def test_resolve_finds_slot_then_flat(tmp_path):
    (tmp_path / "loras").mkdir()
    inside = _write(tmp_path / "loras" / "a.safetensors", {"k": (1, 1)})
    assert lora_compat.resolve(tmp_path, "a.safetensors", "loras") == inside
    flat = _write(tmp_path / "b.safetensors", {"k": (1, 1)})
    assert lora_compat.resolve(tmp_path, "b.safetensors", "loras") == flat
    assert lora_compat.resolve(tmp_path, "") is None
    assert lora_compat.resolve(tmp_path, "missing.safetensors", "loras") is None