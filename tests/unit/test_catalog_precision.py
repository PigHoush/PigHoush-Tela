"""catalog 精度推断与「缺多少」口径。"""
from app import modelcatalog as mc


def _row(prec: str, installed: bool) -> dict:
    return {"id": f"dit-x-{prec}-{installed}", "name": f"x-{prec}.safetensors",
            "precision": prec, "installed": installed, "missing_gb": 10.0}


def test_infer_precision_prefers_installed_majority():
    rows = [_row("int8", True), _row("int8", True), _row("int4", True), _row("int4", False)]
    assert mc._infer_precision(rows, ["int4", "int8"]) == "int8"


def test_infer_precision_falls_back_to_first_option_when_nothing_installed():
    assert mc._infer_precision([_row("int4", False)], ["int4", "int8"]) == "int4"
    assert mc._infer_precision([], ["int4", "int8"]) == "int4"


def test_infer_precision_tie_uses_option_order():
    rows = [_row("int4", True), _row("int8", True)]
    assert mc._infer_precision(rows, ["int4", "int8"]) == "int4"
    assert mc._infer_precision(rows, ["int8", "int4"]) == "int8"


def test_infer_precision_ignores_precision_outside_options():
    rows = [_row("nvfp4", True), _row("int8", True)]
    assert mc._infer_precision(rows, ["int4", "int8"]) == "int8"


def test_packages_follow_precision_tier():
    for prec, want in (("int8", "dit_fl2va_int8"), ("int4", "dit_fl2va_int4"),
                       ("nvfp4", "dit_fl2va_nvfp4")):
        packs = mc.packages_for(prec, {"cc_supported": True}, [])["packages"]
        video = [p for p in packs if p["id"] == "video"][0]
        assert want in video["missing_ids"], f"{prec} 档的 video 包应缺 {want}"
        assert "lora_lightx2v_fl2va_8step" in video["missing_ids"]


def test_packages_never_ready_when_known_set_is_empty():
    packs = mc.packages_for("int8", {"cc_supported": True}, [])["packages"]
    assert all(p["ready"] is False for p in packs)


def test_packages_ready_when_all_known_installed():
    rows = [{"id": "dit_ref2va_int4", "installed": True},
            {"id": "lora_pika_ref2va_6step", "installed": True}]
    packs = mc.packages_for("int4", {"cc_supported": True}, rows)["packages"]
    swap = [p for p in packs if p["id"] == "swap"][0]
    assert swap["ready"] is True
    assert swap["missing_ids"] == []
