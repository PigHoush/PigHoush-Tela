"""启动入口用独立窗口（Edge/Chrome --app）而不是普通浏览器标签页。"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
START = ROOT / "tools" / "start-tela.ps1"
STOP = ROOT / "tools" / "stop-tela.ps1"
PORTABLE_NOTES = ROOT / "tools" / "portable-使用说明.txt"


def test_start_uses_chromium_app_window_with_fallback():
    txt = START.read_text(encoding="utf-8-sig")
    for token in (
        "function Get-AppBrowser",
        "function Open-TelaUi",
        "--app=$TargetUrl",
        "--user-data-dir=",
        "data\\app-window",
        "--window-size=1600,1000",
        "Start-Process $TargetUrl",
        "Open-TelaUi $url",
    ):
        assert token in txt, f"start-tela.ps1 缺少独立窗口启动逻辑：{token}"
    # 两个入口（服务已在跑 / 新起服务）都必须走 Open-TelaUi，不能残留 Start-Process $url
    assert txt.count("Open-TelaUi $url") == 2
    assert "if (-not $NoOpen) { Start-Process $url }" not in txt


def test_stop_closes_only_this_app_window():
    txt = STOP.read_text(encoding="utf-8-sig")
    assert "function Close-TelaAppWindow" in txt
    assert "data\\app-window" in txt
    assert "Close-TelaAppWindow" in txt
    assert txt.count("Close-TelaAppWindow") >= 3  # 定义 + 两个退出分支调用


def test_portable_notes_mention_standalone_window():
    txt = PORTABLE_NOTES.read_text(encoding="utf-8-sig")
    assert "独立窗口" in txt
    assert "--app" in txt
    assert "浏览器会自己打开" not in txt
