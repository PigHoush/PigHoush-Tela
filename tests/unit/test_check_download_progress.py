"""体检弹窗的下载进度条必须常驻可见，不能沉在滚动区底部。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = ROOT / "web" / "index.html"


def test_download_progress_is_above_scrollable_body():
    html = INDEX.read_text(encoding="utf-8")
    assert html.count('id="mgrProgWrap"') == 1
    prog = html.index('id="mgrProgWrap"')
    modal = html.index('id="mdlModalBox"')
    body = html.index('<div class="mm3-body">')
    assert modal < prog < body, "进度条要放在弹窗头部与滚动区之间，下载时始终可见"
    assert 'id="mgrProgBar"' in html and 'id="mgrProgTxt"' in html
