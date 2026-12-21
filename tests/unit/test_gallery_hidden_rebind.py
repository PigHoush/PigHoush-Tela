"""搬迁后隐藏名单要按文件名重新登记 mtime。

0.15.26 的键是「文件名|mtime」。换机或搬产物时 mtime 会被重置（跨时区也会让本地
时间换算变），键对不上，被摘掉的卡片就会自己长回来。0.15.28 起 `library.rebind_hidden()`
在搬迁后按文件名重新登记。
"""

import json
import os

import app.library as library
import app.paths as paths


def _setup(monkeypatch, tmp_path):
    videos = tmp_path / "outputs" / "videos"
    images = tmp_path / "outputs" / "images"
    ups = tmp_path / "outputs" / "upscaled"
    for d in (videos, images, ups):
        d.mkdir(parents=True, exist_ok=True)
    hidden = tmp_path / "data" / "gallery_hidden.json"
    hidden.parent.mkdir(parents=True, exist_ok=True)
    hidden.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(library, "VIDEOS", videos)
    monkeypatch.setattr(library, "IMAGES", images)
    monkeypatch.setattr(library, "GALLERY_HIDDEN_FILE", hidden)
    monkeypatch.setattr(library, "ensure_dirs", lambda: None)
    monkeypatch.setattr(paths, "UPS", ups)
    return videos, hidden


def _make(dir_path, name, stamp):
    dir_path.mkdir(parents=True, exist_ok=True)
    target = dir_path / name
    target.write_bytes(b"x" * 16)
    os.utime(target, (stamp, stamp))
    return target


def _keys(hidden):
    return set(json.loads(hidden.read_text(encoding="utf-8")))


def test_entry_stays_when_mtime_matches(monkeypatch, tmp_path):
    videos, hidden = _setup(monkeypatch, tmp_path)
    _make(videos, "keep.mp4", 1_700_000_000)
    row = library._scan(videos, "video")[0]
    hidden.write_text(json.dumps([library._row_key(row)]), encoding="utf-8")

    assert library.rebind_hidden() == 0
    assert _keys(hidden) == {library._row_key(row)}


def test_entry_rebinds_after_mtime_changed(monkeypatch, tmp_path):
    videos, hidden = _setup(monkeypatch, tmp_path)
    _make(videos, "moved.mp4", 1_700_000_100)
    stale = "moved.mp4|2000-01-01T00:00:00"
    hidden.write_text(json.dumps([stale]), encoding="utf-8")

    assert library.rebind_hidden() == 1
    fresh = _row_key_of(videos, "moved.mp4")
    assert _keys(hidden) == {fresh}
    kept, _ = library._drop_hidden(library._scan(videos, "video"), [])
    assert kept == []


def test_entry_dropped_when_file_gone(monkeypatch, tmp_path):
    videos, hidden = _setup(monkeypatch, tmp_path)
    hidden.write_text(json.dumps(["gone.mp4|2026-01-01T00:00:00"]), encoding="utf-8")

    assert library.rebind_hidden() == 0
    assert _keys(hidden) == set()


def _row_key_of(dir_path, name):
    row = next(r for r in library._scan(dir_path, "video") if r["name"] == name)
    return library._row_key(row)
