"""可搬迁检查必须带英文副本（i18n 3c）。

`/api/portability` 的 note / rows[].label / rows[].hint 是后端拼好的中文句子，
英文界面取 `*_en`，缺了就退回中文。这里钉住「不许缺、不许英文里带中文」。
"""
import re
import types

import app.api.portability_api as papi

CJK = re.compile(r"[\u4e00-\u9fff]")


def _cfg(monkeypatch, **kw):
    base = dict(output_dir="", engine_path="", ffmpeg_dir="", models_dir="",
                spill_dir="", extra_model_roots=[])
    base.update(kw)
    monkeypatch.setattr(papi.settings, "load", lambda: types.SimpleNamespace(**base))


def test_note_has_english_copy(monkeypatch):
    _cfg(monkeypatch)
    r = papi.report()
    assert r["note"] and r["note_en"], "note / note_en 都要有"
    assert not CJK.search(r["note_en"]), f"note_en 里还有中文：{r['note_en']}"


def test_rows_carry_english_labels_and_hints(monkeypatch):
    _cfg(monkeypatch, engine_path=r"Z:\\nope\\tela.exe", models_dir=r"D:\\somewhere\\models")
    r = papi.report()
    for row in r["rows"]:
        assert row.get("label_en"), f"{row['key']} 缺 label_en"
        assert not CJK.search(row["label_en"]), f"{row['key']} 的 label_en 有中文"
        if row["value"]:
            assert row.get("hint_en"), f"{row['key']} 有值却没 hint_en"


def test_extra_model_roots_get_numbered_english_labels(monkeypatch):
    _cfg(monkeypatch, extra_model_roots=[r"D:\\a", r"D:\\b"])
    r = papi.report()
    labels = [row["label_en"] for row in r["rows"] if row["key"].startswith("model_root_")]
    assert labels == ["Extra models folder 1", "Extra models folder 2"]
