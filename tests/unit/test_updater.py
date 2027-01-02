"""在线更新：只动白名单、先备份、出错回滚。

这几条是这个功能的风险面，测试就压在这里：路径穿越能拦住、
运行期数据不进来、内容相同不重复写、写到一半失败能把前面的还原。
"""

import base64
import hashlib
import http.client
import io
import json
import pathlib
import zipfile

import pytest

import app.updater as updater


def _build(entries: list[tuple[str, bytes]]) -> zipfile.ZipFile:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries:
            zf.writestr(name, data)
    buf.seek(0)
    return zipfile.ZipFile(buf)


def _zip(files: dict[str, bytes], top: str = "Tela-main") -> zipfile.ZipFile:
    return _build([(f"{top}/{name}", data) for name, data in files.items()])


def test_version_key_orders_numerically():
    assert updater.version_key("0.14.9") < updater.version_key("0.14.10")
    assert updater.version_key("v0.15.0") > updater.version_key("0.14.99")
    assert updater.version_key("") == ()


def test_parse_pyproject_version():
    text = '[project]\nname = "x"\nversion = "0.14.84"\nrequires-python = ">=3.11"\n'
    assert updater.parse_pyproject_version(text) == "0.14.84"
    assert updater.parse_pyproject_version("[project]\nname='y'\n") == ""


def test_parse_contents_json_reads_base64_pyproject():
    """contents API 的正文是 base64；读不出就返回空，交给下一个源。"""
    body = '[project]\nname = "pighoush-tela"\nversion = "0.15.9"\n'
    raw = json.dumps({"encoding": "base64", "content": base64.b64encode(body.encode()).decode()}).encode()
    assert updater.parse_contents_json(raw) == "0.15.9"
    assert updater.parse_contents_json(b'{"content": ""}') == ""
    assert updater.parse_contents_json(b"{}") == ""


def test_parse_release_atom_takes_latest_tag():
    atom = (b'<?xml version="1.0"?><feed><entry>'
            b'<id>tag:github.com,2008:Repository/1/v0.15.4</id><title>v0.15.4</title>'
            b'</entry><entry><title>v0.15.3</title></entry></feed>')
    assert updater.parse_release_atom(atom) == "0.15.4"
    assert updater.parse_release_atom(b"<feed></feed>") == ""
    assert updater.parse_release_atom(b"<feed><entry><title>no-tag</title></entry></feed>") == ""


def test_remote_version_falls_back_when_first_source_dies(monkeypatch):
    """第一个源连接被重置时要落到下一个源，并把失败原因留下来给界面看。"""
    calls = []

    def dead():
        calls.append("api")
        raise OSError("Connection reset by peer")

    def alive():
        calls.append("raw")
        return "0.15.7"

    monkeypatch.setattr(updater, "VERSION_SOURCES", (("api-contents", dead), ("raw", alive)))
    got, source, faults = updater.remote_version()
    assert (got, source) == ("0.15.7", "raw")
    assert calls == ["api", "raw"]
    assert "api-contents" in faults and "Connection reset" in faults


def test_remote_version_all_sources_fail(monkeypatch):
    monkeypatch.setattr(updater, "VERSION_SOURCES", (
        ("api-contents", lambda: ""),
        ("releases", lambda: ""),
    ))
    got, source, faults = updater.remote_version()
    assert (got, source) == ("", "")
    assert "api-contents: 空" in faults and "releases: 空" in faults


@pytest.mark.parametrize("rel,ok", [
    ("app/updater.py", True),
    ("web/index.html", True),
    ("tests/unit/test_x.py", True),
    (".github/workflows/ci.yml", True),
    ("run_tela.py", True),
    ("README.md", True),
    ("启动 PigHoush Tela.bat", True),
    ("data/settings.json", False),
    ("engine/tela.exe", False),
    ("models/x.safetensors", False),
    ("outputs/videos/a.mp4", False),
    ("app/__pycache__/x.pyc", False),
    ("tests/smoke/.fixture/src.mp4", False),
    ("app/x.pyc", False),
])


def test_allow_list_keeps_runtime_data_out(rel, ok):
    assert updater.is_allowed(rel) is ok


def test_plan_skips_identical_and_picks_changed(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "app" / "same.py").write_bytes(b"v1")
    (root / "app" / "old.py").write_bytes(b"old")
    monkeypatch.setattr(updater, "ROOT", root)
    zf = _zip({"app/same.py": b"v1", "app/old.py": b"new",
               "data/settings.json": b'{"x":1}', "README.md": b"rm"})
    picked = dict(updater.plan_from_zip(zf))
    assert set(picked) == {"app/old.py", "README.md"}
    assert picked["app/old.py"] == b"new"


def test_plan_normalizes_bat_to_crlf(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    monkeypatch.setattr(updater, "ROOT", root)
    zf = _zip({"启动.bat": b"@echo off\npython run_tela.py\n"})
    picked = dict(updater.plan_from_zip(zf))
    assert picked["启动.bat"] == b"@echo off\r\npython run_tela.py\r\n"


def test_plan_fixes_lf_ps1_and_keeps_crlf_ps1(tmp_path, monkeypatch):
    """LF 的 .ps1 在 Windows PowerShell 5.1 下会解析报错，更新时统一改成 CRLF；
    已经是 CRLF 的不算改动，不重复写。"""
    root = tmp_path / "proj"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "lf.ps1").write_bytes(b"Write-Host 'hi'\n")
    (root / "tools" / "ok.ps1").write_bytes(b"Write-Host 'hi'\r\n")
    monkeypatch.setattr(updater, "ROOT", root)
    zf = _zip({"tools/lf.ps1": b"Write-Host 'hi'\n", "tools/ok.ps1": b"Write-Host 'hi'\n"})
    picked = dict(updater.plan_from_zip(zf))
    assert set(picked) == {"tools/lf.ps1"}
    assert picked["tools/lf.ps1"] == b"Write-Host 'hi'\r\n"


def test_plan_keeps_binary_bytes_intact(tmp_path, monkeypatch):
    """图片里也可能有 0x0D 0x0A，不能被当成文本改写行尾。"""
    root = tmp_path / "proj"
    (root / "docs" / "images").mkdir(parents=True)
    blob = b"\x89PNG\r\n\x1a\n\x00\x00\r\n\xff"
    monkeypatch.setattr(updater, "ROOT", root)
    zf = _zip({"docs/images/a.png": blob})
    picked = dict(updater.plan_from_zip(zf))
    assert picked["docs/images/a.png"] == blob


def test_plan_rejects_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "ROOT", tmp_path)
    zf = _build([("Tela-main/app/x.py", b"x"), ("Tela-main/../evil.py", b"x")])
    with pytest.raises(ValueError):
        updater.plan_from_zip(zf)


def test_apply_backs_up_then_rolls_back(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "app" / "a.py").write_bytes(b"old")
    (root / "app" / "b.py").mkdir()          # 目标是个目录 → 写入必失败
    monkeypatch.setattr(updater, "ROOT", root)
    stamp = tmp_path / "bak"
    with pytest.raises(OSError):
        updater._apply([("app/a.py", b"new"), ("app/b.py", b"x")], stamp)
    assert (root / "app" / "a.py").read_bytes() == b"old"
    assert (stamp / "app" / "a.py").read_bytes() == b"old"


def test_status_restart_flag_follows_process_boot(tmp_path, monkeypatch):
    state = tmp_path / "update_state.json"
    monkeypatch.setattr(updater, "STATE_FILE", state)
    monkeypatch.setattr(updater, "BOOT_TS", updater.time.time())
    state.write_text('{"version": "99.0.0", "applied_at": "1999-01-01 00:00:00"}', encoding="utf-8")
    assert updater.status()["restart_required"] is False     # 换机拷来的旧记录，不该一直喊重启
    state.write_text('{"version": "99.0.0", "applied_at": "2999-01-01 00:00:00"}', encoding="utf-8")
    assert updater.status()["restart_required"] is True      # 本次进程内刚写完，等重启
    state.write_text('{"version": "99.0.0"}', encoding="utf-8")
    assert updater.status()["restart_required"] is False     # 没写时间，按历史记录处理


def _local_pkg(tmp_path: pathlib.Path, version: str = "9.9.9",
               files: dict[str, bytes] | None = None, manifest: str | None = None) -> pathlib.Path:
    """在临时目录里造一个「本地更新包」，可选配同目录 SHA256.txt。"""
    import hashlib
    entries = {"pyproject.toml": f'[project]\nname = "pighoush-tela"\nversion = "{version}"\n'.encode(),
               "app/x.py": b"new"}
    entries.update(files or {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(f"PigHoush-Tela-{version}/{name}", data)
    raw = buf.getvalue()
    pkg = tmp_path / f"PigHoush-Tela-{version}-update.zip"
    pkg.write_bytes(raw)
    if manifest is None:
        digest = hashlib.sha256(raw).hexdigest()
        (tmp_path / "SHA256.txt").write_text(f"{digest}  {pkg.name}\n", encoding="utf-8")
    elif manifest != "":
        (tmp_path / "SHA256.txt").write_text(manifest.format(name=pkg.name), encoding="utf-8")
    return pkg


def test_inspect_local_reports_version_and_verification(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    monkeypatch.setattr(updater, "ROOT", root)
    pkg = _local_pkg(tmp_path)
    got = updater.inspect_local(pkg)
    assert got["version"] == "9.9.9"
    assert got["verified"] is True and got["manifest"] is True
    assert got["older"] is False and got["count"] >= 2


def test_inspect_local_rejects_tampered_manifest(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    monkeypatch.setattr(updater, "ROOT", root)
    pkg = _local_pkg(tmp_path, manifest="0" * 64 + "  {name}\n")
    with pytest.raises(ValueError):
        updater.inspect_local(pkg)


def test_inspect_local_flags_older_version(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    monkeypatch.setattr(updater, "ROOT", root)
    pkg = _local_pkg(tmp_path, version="0.0.1")
    assert updater.inspect_local(pkg)["older"] is True


def test_install_local_writes_and_records(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "app" / "x.py").write_bytes(b"old")
    monkeypatch.setattr(updater, "ROOT", root)
    monkeypatch.setattr(updater, "BACKUP_ROOT", tmp_path / "bak")
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(updater.settings, "VERSION", "1.0.0")
    pkg = _local_pkg(tmp_path)
    got = updater.install_local(pkg)
    assert got["ok"] is True and got["restart_required"] is True
    assert (root / "app" / "x.py").read_bytes() == b"new"
    assert (tmp_path / "bak" / got["backup"].split("\\")[-1] / "app" / "x.py").read_bytes() == b"old"
    record = updater.status()["record"]
    assert record["source"] == "local" and record["verified"] is True


def test_install_local_refuses_older_without_force(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    monkeypatch.setattr(updater, "ROOT", root)
    monkeypatch.setattr(updater, "BACKUP_ROOT", tmp_path / "bak")
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(updater.settings, "VERSION", "9.9.10")
    pkg = _local_pkg(tmp_path, version="9.9.9")
    with pytest.raises(ValueError):
        updater.install_local(pkg)
    assert updater.status()["running"] is False


class _BrokenResponse:
    """Context manager whose read() fails like a dropped download."""

    def __init__(self, failures, body=b"payload"):
        self.failures = failures
        self.body = body
        self.calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self, _limit=-1):
        self.calls += 1
        if self.calls <= self.failures:
            raise http.client.IncompleteRead(partial=b"part")
        return self.body


def test_http_get_retries_after_incomplete_read(monkeypatch):
    responses = []

    def fake_urlopen(_req, timeout=0):
        responses.append(_BrokenResponse(failures=1 if len(responses) == 0 else 0))
        return responses[-1]

    sleeps = []
    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(updater.time, "sleep", lambda s: sleeps.append(s))

    assert updater._http_get("https://example.invalid/x", attempts=3, retry_delay=0.5) == b"payload"
    assert len(responses) == 2
    assert sleeps == [0.5]


def test_http_get_stops_after_last_attempt(monkeypatch):
    calls = []

    def fake_urlopen(_req, timeout=0):
        calls.append(1)
        return _BrokenResponse(failures=99)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(updater.time, "sleep", lambda _s: None)

    with pytest.raises(http.client.IncompleteRead):
        updater._http_get("https://example.invalid/x", attempts=3, retry_delay=0)
    assert len(calls) == 3


def test_http_get_does_not_retry_client_http_error(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=0):
        calls.append(1)
        raise updater.urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(updater.time, "sleep", lambda _s: None)

    with pytest.raises(updater.urllib.error.HTTPError):
        updater._http_get("https://example.invalid/x", attempts=3, retry_delay=0)
    assert len(calls) == 1


class _StreamResponse:
    def __init__(self, body: bytes, length: str | None = None):
        self.body = body
        self.offset = 0
        self.headers = {} if length is None else {"Content-Length": length}

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self, size=-1):
        if size is None or size < 0:
            size = len(self.body)
        chunk = self.body[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk


def test_http_get_streams_progress_with_content_length(monkeypatch):
    body = b"x" * (1024 * 1024 + 7)
    seen = []

    def fake_urlopen(_req, timeout=0):
        return _StreamResponse(body, str(len(body)))

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    got = updater._http_get("https://example.invalid/big", progress=lambda d, t: seen.append((d, t)))
    assert got == body
    assert seen[0] == (1024 * 1024, len(body))
    assert seen[-1] == (len(body), len(body))
    assert [d for d, _ in seen] == sorted(d for d, _ in seen)


def test_http_get_streams_progress_without_content_length(monkeypatch):
    body = b"abc"
    seen = []

    def fake_urlopen(_req, timeout=0):
        return _StreamResponse(body, None)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    got = updater._http_get("https://example.invalid/small", progress=lambda d, t: seen.append((d, t)))
    assert got == body
    assert seen == [(3, 0)]


def _manifest_raw(**over) -> bytes:
    data = {
        "schema": 1, "tool": "tela", "layer": "webui",
        "version": "1.0.35", "tag": "v1.0.35",
        "published_at": "2027-01-02T12:00:00+08:00",
        "notes": "统一更新协议试点",
        "page": "https://github.com/PigHoush/PigHoush-Tela/releases/tag/v1.0.35",
        "assets": {"update": {
            "url": "https://github.com/PigHoush/PigHoush-Tela/releases/download/v1.0.35/PigHoush-Tela-1.0.35-update.zip",
            "mirrors": [], "size": 1234, "sha256": "a" * 64,
        }},
    }
    data.update(over)
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def test_parse_update_manifest_ok():
    got = updater.parse_update_manifest(_manifest_raw())
    assert got["ok"] is True and got["latest"] == "1.0.35"
    assert got["version_source"] == "release-manifest"
    assert got["sha256"] == "a" * 64 and got["size"] == 1234
    assert got["asset_url"].startswith("https://github.com/PigHoush/PigHoush-Tela/releases/download/")
    assert got["commit_url"].endswith("/releases/tag/v1.0.35")


@pytest.mark.parametrize("over", [
    {"schema": 2},
    {"tool": "cut"},
    {"layer": "desktop"},
    {"version": "main"},
    {"tag": "main"},
    {"assets": {}},
    {"assets": {"update": {"url": "http://github.com/a.zip", "size": 1, "sha256": "a" * 64}}},
    {"assets": {"update": {"url": "https://evil.example.com/a.zip", "size": 1, "sha256": "a" * 64}}},
    {"assets": {"update": {"url": "https://github.com/a.zip", "size": 0, "sha256": "a" * 64}}},
    {"assets": {"update": {"url": "https://github.com/a.zip", "size": 1, "sha256": "xyz"}}},
    {"assets": {"update": {"url": "https://github.com/a.zip", "size": 1, "sha256": "a" * 64,
                           "mirrors": ["https://evil.example.com/a.zip"]}}},
])
def test_parse_update_manifest_rejects_bad(over):
    with pytest.raises(ValueError):
        updater.parse_update_manifest(_manifest_raw(**over))


def test_remote_info_prefers_release_manifest(monkeypatch):
    monkeypatch.setattr(updater, "_INFO_CACHE", {"at": 0.0, "data": None})
    monkeypatch.setattr(updater, "_http_get", lambda url, **kw: _manifest_raw())
    monkeypatch.setattr(updater, "remote_version", lambda: (_ for _ in ()).throw(AssertionError("不该走旧版本源")))
    got = updater.remote_info(force=True)
    assert got["ok"] is True and got["latest"] == "1.0.35"
    assert got["version_source"] == "release-manifest"
    assert got["notes"] == "统一更新协议试点"


def test_remote_info_falls_back_to_legacy_when_manifest_missing(monkeypatch):
    monkeypatch.setattr(updater, "_INFO_CACHE", {"at": 0.0, "data": None})
    monkeypatch.setattr(updater, "_fetch_release_manifest", lambda: (_ for _ in ()).throw(OSError("404")))

    def fake_get(url, **kw):
        if url == updater.FEED_COMMIT:
            return b"<feed/>"
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(updater, "_http_get", fake_get)
    monkeypatch.setattr(updater, "_parse_feed", lambda raw: {"sha": "", "notes": "", "published_at": ""})
    monkeypatch.setattr(updater, "remote_version", lambda: ("1.0.34", "raw", ""))
    got = updater.remote_info(force=True)
    assert got["latest"] == "1.0.34" and got["version_source"] == "raw"
    assert "release-manifest" in got["version_faults"]


def _manifest_zip() -> tuple[bytes, str]:
    zf = _zip({"app/x.py": b"new\n", "pyproject.toml": b'[project]\nversion = "1.0.35"\n'},
              top="PigHoush-Tela-1.0.35")
    buf = zf.fp
    buf.seek(0)
    raw = buf.read()
    return raw, hashlib.sha256(raw).hexdigest()


def _work_manifest_info(raw: bytes, sha: str, url: str) -> dict:
    return {
        "ok": True, "latest": "1.0.35", "tag": "v1.0.35", "notes": "n",
        "published_at": "", "sha": "", "sha256": sha, "size": len(raw),
        "source": url, "asset_url": url, "mirrors": [], "page": "",
        "commit_url": "", "version_source": "release-manifest", "version_faults": "",
    }


def test_work_manifest_downloads_verifies_and_applies(tmp_path, monkeypatch):
    raw, sha = _manifest_zip()
    url = "https://github.com/PigHoush/PigHoush-Tela/releases/download/v1.0.35/PigHoush-Tela-1.0.35-update.zip"
    monkeypatch.setattr(updater, "ROOT", tmp_path)
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "update_state.json")
    monkeypatch.setattr(updater, "BACKUP_ROOT", tmp_path / "update-backup")
    monkeypatch.setattr(updater, "remote_info", lambda force=False: _work_manifest_info(raw, sha, url))
    monkeypatch.setattr(updater, "_http_get", lambda u, **kw: raw if u == url else (_ for _ in ()).throw(AssertionError(u)))
    updater.STATE.update({"running": True, "error": "", "result": None, "stage": "", "stage_en": ""})
    updater._work()
    assert updater.STATE["error"] == ""
    assert (tmp_path / "app" / "x.py").read_bytes() == b"new\n"
    rec = json.loads((tmp_path / "update_state.json").read_text(encoding="utf-8"))
    assert rec["version"] == "1.0.35" and rec["source"] == "release-manifest"


def test_work_manifest_sha_mismatch_writes_nothing(tmp_path, monkeypatch):
    raw, _ = _manifest_zip()
    url = "https://github.com/PigHoush/PigHoush-Tela/releases/download/v1.0.35/PigHoush-Tela-1.0.35-update.zip"
    monkeypatch.setattr(updater, "ROOT", tmp_path)
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "update_state.json")
    monkeypatch.setattr(updater, "BACKUP_ROOT", tmp_path / "update-backup")
    monkeypatch.setattr(updater, "remote_info", lambda force=False: _work_manifest_info(raw, "0" * 64, url))
    monkeypatch.setattr(updater, "_http_get", lambda u, **kw: raw)
    updater.STATE.update({"running": True, "error": "", "result": None, "stage": "", "stage_en": ""})
    updater._work()
    assert "SHA256" in updater.STATE["error"]
    assert not (tmp_path / "app" / "x.py").exists()
    assert updater.STATE["running"] is False

