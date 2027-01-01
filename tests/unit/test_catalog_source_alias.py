"""在线源匹配：主文件名未登记时，别名也要能匹配到下载源。"""
from app import modelcatalog as mc


def test_match_source_prefers_primary_name():
    src = {
        "primary.safetensors": {"filename": "primary.safetensors", "url": "https://a"},
        "alias.safetensors": {"filename": "alias.safetensors", "url": "https://b"},
    }
    got = mc._match_source(["primary.safetensors", "alias.safetensors"], src)
    assert got["url"] == "https://a"


def test_match_source_falls_back_to_alt_filename():
    src = {"alias.safetensors": {"filename": "alias.safetensors", "url": "https://b"}}
    got = mc._match_source(["primary.safetensors", "alias.safetensors"], src)
    assert got["url"] == "https://b"


def test_match_source_is_case_insensitive_and_handles_empty():
    src = {"alias.safetensors": {"filename": "alias.safetensors", "url": "https://b"}}
    assert mc._match_source(["", None, "ALIAS.SAFETENSORS"], src)["url"] == "https://b"
    assert mc._match_source([], src) == {}
