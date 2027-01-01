"""体检「全部可下载模型」批量下载与失败重试。"""
import time
import types

import app.downloader as downloader
import app.envfix as envfix
from app.api import extras_api

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
INDEX = ROOT / "web" / "index.html"


def _fresh_state(**over):
    state = {"running": False, "kind": "", "item": "", "done": 0, "total": 0,
             "bytes": 0, "total_bytes": 0, "error": "", "log": [],
             "failed": [], "started": 0.0, "finished": 0.0, "cancel": False}
    state.update(over)
    return state


def test_batch_download_ui_has_checkboxes_and_retry():
    html = INDEX.read_text(encoding="utf-8")
    for token in (
        'id="mgrProgRetry"',
        "function mmMoreToggle(",
        "function downloadSelectedModels()",
        "function mmRetryFailed()",
        "model_ids: ids",
        "mmMoreToggleAll()",
    ):
        assert token in html, f"missing batch-download hook: {token}"


def test_download_models_accepts_deduped_batch(monkeypatch):
    rows = {
        "a": {"id": "a", "name": "A", "target": "a.bin", "installed": False,
              "download_url": "http://x/a", "download_urls": ["http://x/a"], "bytes": 10},
        "b": {"id": "b", "name": "B", "target": "b.bin", "installed": False,
              "download_url": "http://x/b", "download_urls": ["http://x/b"], "bytes": 20},
    }
    captured = {}
    monkeypatch.setattr(extras_api, "_catalog_rows", lambda: rows)
    monkeypatch.setattr(extras_api.envfix, "start_download",
                        lambda **kw: captured.setdefault("records", kw.get("records")) or {"ok": True})
    res = extras_api.api_download_models({"model_ids": ["a", "a", "b"], "confirm": True})
    assert res["queued_models"] == 2
    assert [r["id"] for r in captured["records"]] == ["a", "b"]


def test_fetch_many_keeps_failed_id_and_continues(tmp_path, monkeypatch):
    calls = []

    def fake_fetch(rec, target, **kwargs):
        calls.append(rec["id"])
        if rec["id"] == "bad":
            return {"ok": False, "error": "boom"}
        target.write_bytes(b"123456789")
        return {"ok": True, "resumed": False}

    monkeypatch.setattr(downloader, "fetch", fake_fetch)
    records = [
        {"id": "bad", "name": "Bad model", "target": "bad.bin", "url": "http://x/bad"},
        {"id": "good", "name": "Good model", "target": "good.bin", "url": "http://x/good"},
    ]
    got = downloader.fetch_many(records, tmp_path)
    assert calls == ["bad", "good"], "单项失败不能中断后面的文件"
    assert got["ok"] is False
    assert got["failed"] == [{"id": "bad", "target": "bad.bin",
                              "name": "Bad model", "error": "boom"}]
    assert got["done"] == [str(tmp_path / "good.bin")]


def test_cancel_when_idle_does_not_mark_cancelled(monkeypatch):
    state = _fresh_state()
    monkeypatch.setattr(envfix, "STATE", state)
    res = envfix.cancel()
    assert res["cancelling"] is False
    assert state["cancel"] is False


def test_status_exposes_failed_copy(monkeypatch):
    state = _fresh_state(failed=[{"id": "x", "name": "X", "error": "e"}])
    monkeypatch.setattr(envfix, "STATE", state)
    snap = envfix.status()
    assert snap["failed"] == [{"id": "x", "name": "X", "error": "e"}]
    snap["failed"][0]["id"] = "changed"
    assert state["failed"][0]["id"] == "x"


def test_start_download_records_failed_ids_and_error(monkeypatch, tmp_path):
    state = _fresh_state()
    monkeypatch.setattr(envfix, "STATE", state)
    monkeypatch.setattr(envfix.settings, "load",
                        lambda: types.SimpleNamespace(models_dir=str(tmp_path)))

    def fake_fetch_many(records, root, **kwargs):
        kwargs["on_item"](1, 2, "A")
        kwargs["on_log"]("[1/2] 完成：a.bin")
        kwargs["on_item"](2, 2, "B")
        kwargs["on_log"]("[2/2] 失败：B · boom")
        return {"ok": False, "done": ["a"],
                "failed": [{"id": "b-id", "target": "b.bin", "name": "B", "error": "boom"}]}

    monkeypatch.setattr(envfix.downloader, "fetch_many", fake_fetch_many)
    records = [
        {"id": "a-id", "name": "A", "target": "a.bin", "url": "http://x/a", "bytes": 10},
        {"id": "b-id", "name": "B", "target": "b.bin", "url": "http://x/b", "bytes": 20},
    ]
    envfix.start_download(records=records)
    for _ in range(100):
        if not state["running"]:
            break
        time.sleep(0.01)
    assert state["running"] is False
    assert state["failed"] == [{"id": "b-id", "target": "b.bin", "name": "B", "error": "boom"}]
    assert "1 项没下成" in state["error"]
    assert any(x["text"] == "已取消" for x in state["log"]) is False


def test_cancelled_download_is_not_reported_as_complete(monkeypatch, tmp_path):
    state = _fresh_state()
    monkeypatch.setattr(envfix, "STATE", state)
    monkeypatch.setattr(envfix.settings, "load",
                        lambda: types.SimpleNamespace(models_dir=str(tmp_path)))

    def fake_fetch_many(records, root, **kwargs):
        state["cancel"] = True
        return {"ok": True, "done": [], "failed": []}

    monkeypatch.setattr(envfix.downloader, "fetch_many", fake_fetch_many)
    envfix.start_download(records=[{"id": "a", "name": "A", "target": "a.bin",
                                    "url": "http://x/a", "bytes": 10}])
    for _ in range(100):
        if not state["running"]:
            break
        time.sleep(0.01)
    assert state["running"] is False
    assert state["error"] == ""
    assert any(x["text"] == "已取消" for x in state["log"])
    assert all(x["text"] != "全部完成" for x in state["log"])
