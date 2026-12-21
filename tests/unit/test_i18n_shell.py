"""前端壳层双语 PoC 回归：词典、取词约定与页面标记必须保持一致。

约定（见 Issue #11 / CONTRIBUTING.md）：`T(key, fallback)` 与 `const I18N = { zh, en }`
都放在 `web/index.html` 内，不新增 `web/i18n.js`、不加构建步骤；中文默认兼兜底，
英文缺失时回退中文；界面上不能出现空串或原始 key。
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = ROOT / "web" / "index.html"
ATTR_RE = re.compile(r'data-i18n(?:-html)?="([^"]+)"')
ENTRY_RE = re.compile(r"'([^']+)':\s*'([^']*)'")


def _html() -> str:
    return INDEX.read_text(encoding="utf-8")


def _dict_block(html: str, lang: str) -> str:
    start = html.index(f"  {lang}: {{")
    end = html.index("  },", start)
    return html[start:end]


def _entries(html: str, lang: str) -> dict[str, str]:
    return dict(ENTRY_RE.findall(_dict_block(html, lang)))


def test_no_separate_i18n_js_file():
    """作者定稿：取词与词典都在 index.html 内，不拆文件、不加构建。"""
    assert not (ROOT / "web" / "i18n.js").exists()


def test_t_helper_and_central_dictionary_exist():
    html = _html()
    assert "const I18N = {" in html
    assert re.search(r"function T\s*\(\s*key\s*,\s*fallback\s*\)", html)


def test_all_marked_dom_keys_exist_in_both_languages():
    html = _html()
    zh, en = _entries(html, "zh"), _entries(html, "en")
    keys = set(ATTR_RE.findall(html))
    assert keys, "页面里没有任何 data-i18n / data-i18n-html 标记"
    assert not (keys - zh.keys()), f"zh 词典缺少：{sorted(keys - zh.keys())}"
    assert not (keys - en.keys()), f"en 词典缺少：{sorted(keys - en.keys())}"


def test_zh_and_en_dictionaries_have_identical_non_empty_keys():
    html = _html()
    zh, en = _entries(html, "zh"), _entries(html, "en")
    assert zh.keys() == en.keys(), f"中英键不一致：{sorted(zh.keys() ^ en.keys())}"
    assert all(v.strip() for v in zh.values()), "zh 词典存在空文案"
    assert all(v.strip() for v in en.values()), "en 词典存在空文案"


def test_language_defaults_to_zh_and_persists_in_localstorage():
    html = _html()
    assert "let uiLang = 'zh'" in html
    assert "pighoush_tela_lang" in html
    assert 'id="langToggleBtn"' in html


def test_shell_error_message_uses_t_with_fallback():
    html = _html()
    m = re.search(r"T\('err\.load_status',\s*'([^']+)'\)", html)
    assert m and m.group(1).strip(), "读取后端状态失败的报错没有走 T(key, fallback)"
    assert "err.load_status" in _entries(html, "zh")
    assert "err.load_status" in _entries(html, "en")