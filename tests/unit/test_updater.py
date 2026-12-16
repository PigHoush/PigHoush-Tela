"""在线更新：只动白名单、先备份、出错回滚。

这几条是这个功能的风险面，测试就压在这里：路径穿越能拦住、
运行期数据不进来、内容相同不重复写、写到一半失败能把前面的还原。
"""

import io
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


def test_status_reports_restart_needed_when_version_differs(tmp_path, monkeypatch):
    state = tmp_path / "update_state.json"
    state.write_text('{"version": "99.0.0", "previous_version": "1.0.0"}', encoding="utf-8")
    monkeypatch.setattr(updater, "STATE_FILE", state)
    assert updater.status()["restart_required"] is True
    state.write_text(f'{{"version": "{updater.settings.VERSION}"}}', encoding="utf-8")
    assert updater.status()["restart_required"] is False
