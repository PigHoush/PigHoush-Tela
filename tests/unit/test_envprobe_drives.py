"""env.drives 的盘符枚举：K: 之后的盘也要列出来（回归 #3）。

原来 `_drives()` 写死 `for c in "CDEFGHIJ"`，模型放在 L: 盘的机器上，
/api/status 的 env.drives 里永远看不到 L:，设置页的盘符胶囊也就没有 L: 可点。
"""

import collections
import pathlib
import types

import app.envprobe as envprobe

Usage = collections.namedtuple("Usage", "total used free")


def _fake_usage(total_gb=1000.0, free_gb=400.0):
    total = int(total_gb * 1024 ** 3)
    free = int(free_gb * 1024 ** 3)
    return Usage(total=total, used=total - free, free=free)


def test_drives_lists_letters_beyond_j(monkeypatch):
    """L: 上有模型目录时必须出现在 env.drives 里（这条在旧实现上会失败）。"""
    monkeypatch.setattr(envprobe, "WINDOWS", True)
    monkeypatch.setattr(envprobe, "_drive_letters", lambda: ["C", "D", "L"])
    wants = {"C:\\", "D:\\", "L:\\"}
    monkeypatch.setattr(pathlib.Path, "exists", lambda self: str(self) in wants)
    monkeypatch.setattr(envprobe.shutil, "disk_usage", lambda _p: _fake_usage())

    drives = envprobe._drives()

    assert [d["drive"] for d in drives] == ["C:", "D:", "L:"]
    assert drives[2]["default_dir"] == "L:\\Tela_Models"
    assert drives[2]["total_gb"] == 1000.0
    assert drives[2]["free_gb"] == 400.0


def test_drive_letters_from_bitmask(monkeypatch):
    """GetLogicalDrives 位掩码：只把真正挂着的盘符给出来。"""
    fake = types.SimpleNamespace(windll=types.SimpleNamespace(
        kernel32=types.SimpleNamespace(GetLogicalDrives=lambda: (1 << 2) | (1 << 11))))
    monkeypatch.setattr(envprobe, "ctypes", fake)

    assert envprobe._drive_letters() == ["C", "L"]


def test_drive_letters_falls_back_to_all_letters(monkeypatch):
    """拿不到位掩码时退回 A–Z，宁可多试 26 个字母，也不能漏盘。"""
    def boom():
        raise OSError("no kernel32")

    fake = types.SimpleNamespace(windll=types.SimpleNamespace(
        kernel32=types.SimpleNamespace(GetLogicalDrives=boom)))
    monkeypatch.setattr(envprobe, "ctypes", fake)

    letters = envprobe._drive_letters()

    assert len(letters) == 26
    assert letters[0] == "A" and letters[-1] == "Z"
