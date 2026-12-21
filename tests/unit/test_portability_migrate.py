"""搬迁流程（portability.migrate）：复制产物、索引改写成 token、隐藏名单重登记。

0.15.28 把隐藏名单接进了 migrate，但 migrate 自己一直没有单测；这里顺手锁住
「改写完的索引必须是 token 写法」——`_rewrite_index` 的 docstring 早就这么写，
代码却存了绝对路径，换机器又找不到片子。
"""

import json
from types import SimpleNamespace

import app.api.portability_api as por
import app.library as lib
import app.paths as paths


def _setup(monkeypatch, tmp_path, hidden=()):
    proj = tmp_path / "proj"
    data = proj / "data"
    outside = tmp_path / "outside"
    for d in (data, outside / "videos", outside / "packs"):
        d.mkdir(parents=True, exist_ok=True)
    (outside / "videos" / "a.mp4").write_bytes(b"A" * 32)
    (outside / "packs" / "p.zip").write_bytes(b"P" * 16)
    (data / "history.json").write_text(json.dumps(
        [{"id": "h1", "out_path": str(outside / "videos" / "a.mp4")}]), encoding="utf-8")
    (data / "queue.json").write_text("[]", encoding="utf-8")
    (data / "gallery_hidden.json").write_text(json.dumps(list(hidden)), encoding="utf-8")
    (proj / "outputs").mkdir(parents=True, exist_ok=True)

    saved = []
    monkeypatch.setattr(por, "ROOT", proj)
    monkeypatch.setattr(por, "DATA", data)
    monkeypatch.setattr(por, "ensure_dirs", lambda: None)
    monkeypatch.setattr(paths, "OUTPUTS", outside)
    # token 表跟着临时目录走，否则 to_portable 认不出这些路径
    monkeypatch.setattr(paths, "TOKENS", (("<OUT>", outside), ("<ROOT>", proj)))
    monkeypatch.setattr(por.settings, "load", lambda: SimpleNamespace(output_dir=str(outside)))
    monkeypatch.setattr(por.settings, "save", lambda patch: saved.append(patch))

    monkeypatch.setattr(lib, "VIDEOS", proj / "outputs" / "videos")
    monkeypatch.setattr(lib, "IMAGES", proj / "outputs" / "images")
    monkeypatch.setattr(lib, "GALLERY_HIDDEN_FILE", data / "gallery_hidden.json")
    monkeypatch.setattr(lib, "ensure_dirs", lambda: None)
    monkeypatch.setattr(paths, "UPS", proj / "outputs" / "upscaled")
    return proj, data, outside, saved


def test_migrate_copies_products_and_writes_tokens(monkeypatch, tmp_path):
    proj, data, outside, saved = _setup(monkeypatch, tmp_path)

    res = por.migrate()

    assert res["ok"] is True
    assert res["copied"] == 2, res
    assert (proj / "outputs" / "videos" / "a.mp4").read_bytes() == b"A" * 32
    assert (proj / "outputs" / "packs" / "p.zip").exists()
    hist = json.loads((data / "history.json").read_text(encoding="utf-8"))
    assert hist[0]["out_path"] == "<ROOT>/outputs/videos/a.mp4", hist
    assert "history.json" in res["indexes"]
    assert saved and saved[-1] == {"output_dir": ""}
    assert res["hidden_rebound"] == 0


def test_migrate_rebinds_hidden_entries(monkeypatch, tmp_path):
    proj, data, outside, _saved = _setup(
        monkeypatch, tmp_path, hidden=["a.mp4|2000-01-01T00:00:00"])

    res = por.migrate()

    assert res["hidden_rebound"] == 1, res
    rows = lib._scan(lib.VIDEOS, "video")
    want = lib._row_key(next(r for r in rows if r["name"] == "a.mp4"))
    assert json.loads((data / "gallery_hidden.json").read_text(encoding="utf-8")) == [want]


def test_migrate_noop_when_products_already_inside(monkeypatch, tmp_path):
    proj, _data, _outside, saved = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(paths, "OUTPUTS", proj / "outputs")

    res = por.migrate()

    assert res["copied"] == 0
    assert "不用搬" in res["note"], res
    assert not saved
