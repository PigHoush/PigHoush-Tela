"""issue #14 防线：「没探测到算力档」不能写成「架构不支持」。"""
import pathlib
import re

INDEX = pathlib.Path(__file__).resolve().parents[2] / "web" / "index.html"


def _src() -> str:
    return INDEX.read_text("utf-8")


def test_top_summary_distinguishes_unknown_from_unsupported():
    s = _src()
    i = s.index("function topHardwareSummary(st) {")
    j = s.index("function renderTopHardware", i)
    body = s[i:j]
    # 未知分支：中性提示，不能出现「架构不支持」
    head = body.split("if (!st.doc.cc_supported)")[0]
    assert "架构待检测，先跑环境体检" in head
    assert "architecture not detected yet" in head
    assert "架构不支持" not in head
    # 不支持分支仍保留红色
    assert "architecture not supported" in body


def test_settings_gpu_tag_only_says_unsupported_when_cc_known():
    s = _src()
    assert "const unknownArch = uiLang === 'en' ? ' · arch not detected' : ' · 架构待检测';" in s
    i = s.index("const tag = blackwell")
    assert "!cc ? unknownArch" in s[i:i + 260]
    assert "supported === false ? ' · sm<86'" in s[i:i + 260]


def test_model_check_panel_has_no_sm_question_mark():
    s = _src()
    assert "sm_${esc(String(doc.gpu_cc || '?'))}" not in s
    assert "check.arch_unknown" in s


def test_arch_unknown_key_in_both_dicts():
    s = _src()
    assert s.count("'check.arch_unknown'") >= 3          # zh + en + 使用处
    zh = s.count("'check.arch_unknown': '架构待检测'")
    en = s.count("'check.arch_unknown': 'architecture not detected'")
    assert zh == 1 and en == 1
