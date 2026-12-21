"""空态示例的本地化不能把光标位置写死成中文字面量（英文界面下 indexOf 会拿到 -1）。"""

import pathlib
import re

INDEX = pathlib.Path(__file__).resolve().parents[2] / "web" / "index.html"


def _html() -> str:
    return INDEX.read_text(encoding="utf-8")


def _fn() -> str:
    m = re.search(r"function insertCutSymbol\(\) \{.*?\n\}", _html(), re.S)
    assert m, "页面里找不到 insertCutSymbol()"
    return m.group(0)


def test_sample_goes_through_i18n_both_languages():
    html = _html()
    assert "'prompt.cut_sample'" in _fn(), "空态示例应该走 T('prompt.cut_sample')"
    zh = "    'prompt.cut_sample': '第一段画面...\\n||\\n第二段画面...',"
    en = "    'prompt.cut_sample': 'Shot one...\\n||\\nShot two...',"
    assert zh in html and en in html, "中英两份 key 都要在"


def test_cursor_after_separator_is_computed_from_sep_not_chinese_literal():
    fn = _fn()
    assert "indexOf('第二段画面')" not in fn, (
        "英文界面下 sample 是英文，按中文字面量 indexOf 会拿到 -1，"
        "setSelectionRange(-1) 会把光标丢到末尾"
    )
    assert "indexOf(sep)" in fn, "光标位置应该由分隔符 sep 算出来"


def test_separator_is_on_its_own_line():
    fn = _fn()
    assert "'\\n||\\n'" in fn
