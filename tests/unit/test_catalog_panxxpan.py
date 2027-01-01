"""借鉴 panxxpan 目录后锁住：44 件不重不漏、新槽位可扫、关键件有源且角色不被猜错。"""
from app import modelcatalog as mc
from app import registry


BORROWED = {
    "taeh3_preview_int8", "dit_fasth3_omni_int8", "lora_reframe_h3_v1",
    "lora_anyflow2_ref2va_4step", "lora_anyflow2_t2va_4step",
    "relayvsr_x4_dit", "relayvsr_x4_vae",
    "latent_upscaler_3d_conv", "latent_upscaler_lms_v01",
    "latent_upscaler_taomate_refvsr", "lora_taomate_refvsr_adapter",
    "controlnet_union_v2_int8",
}


def test_registry_covers_borrowed_models_with_unique_ids_and_urls():
    by_id = {e["id"]: e for e in registry.MODEL_CATALOG}
    assert len(by_id) == len(registry.MODEL_CATALOG)
    assert len(registry.MODEL_CATALOG) >= 44
    for mid in BORROWED:
        assert mid in by_id, mid
        e = by_id[mid]
        assert e["category"] in mc.KIND_BY_CATEGORY, (mid, e["category"])
        assert mc._entry_urls(e), mid


def test_weight_index_scans_new_slot_directories(tmp_path):
    for rel in ("vae_approx/taeh3_decoder_int8.safetensors",
                "latent_upscale_models/minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors",
                "model_patches/minimax_h3_fun_controlnet_union_2.0_pruned_int8_convrot.safetensors"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    idx = mc._weight_index([str(tmp_path)])
    assert "taeh3_decoder_int8.safetensors" in idx
    assert "minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors" in idx
    assert "minimax_h3_fun_controlnet_union_2.0_pruned_int8_convrot.safetensors" in idx


def test_explicit_role_is_respected_for_new_models():
    by_id = {e["id"]: e for e in registry.MODEL_CATALOG}
    assert mc._role_of(by_id["taeh3_preview_int8"]) == "vae_approx"
    assert mc._role_of(by_id["latent_upscaler_3d_conv"]) == "latent_upscaler"
    assert mc._role_of(by_id["relayvsr_x4_dit"]) == "upscaler"
