"""正向提示词的 + || 按钮必须在光标/选区处插入，分隔符还要独占一行。"""

import pathlib
import re

INDEX = pathlib.Path(__file__).resolve().parents[2] / "web" / "index.html"


def _html() -> str:
    return INDEX.read_text(encoding="utf-8")


def _insert_fn() -> str:
    m = re.search(r"function insertCutSymbol\(\) \{.*?\n\}", _html(), re.S)
    assert m, "页面里找不到 insertCutSymbol()"
    return m.group(0)


def test_cut_button_keeps_textarea_focus_and_selection():
    m = re.search(r'<button[^>]*onclick="insertCutSymbol\(\)"[^>]*>', _html())
    assert m, "找不到 + || 按钮"
    assert 'onmousedown="event.preventDefault()"' in m.group(0), "点击按钮前没有阻止 textarea 失焦"


def test_insert_cut_symbol_uses_selection_range():
    fn = _insert_fn()
    assert "el.selectionStart" in fn
    assert "el.selectionEnd" in fn
    assert "trimEnd()" not in fn, "不能再无条件追加到末尾"
    assert "'\\n||\\n'" in fn, "|| 必须独占一行"
    assert "el.focus()" in fn
    assert "el.setSelectionRange(pos, pos)" in fn


def test_empty_prompt_sample_keeps_separator_on_own_line():
    fn = _insert_fn()
    assert "第一段画面...\\n||\\n第二段画面..." in fn