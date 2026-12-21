"""issue #14 防线：「没探测到算力档」不能写成「架构不支持」；
后端 doctor 已显式给 cc_known / cc_state，前端要优先信它，而不是靠 cc>0 猜。"""
import pathlib

INDEX = pathlib.Path(__file__).resolve().parents[2] / "web" / "index.html"


def _src() -> str:
    return INDEX.read_text("utf-8")


def _foot_summary() -> str:
    s = _src()
    i = s.index("function topHardwareSummary(st) {")
    j = s.index("function renderTopHardware", i)
    return s[i:j]


def test_top_summary_uses_backend_cc_known():
    body = _foot_summary()
    assert "st.ccKnown" in body
    assert "const archKnown" in body
    assert "if (!archKnown || !cc) {" in body


def test_top_summary_distinguishes_unknown_from_unsupported():
    body = _foot_summary()
    head = body.split("if (st.ccState === 'unsupported'")[0]
    assert "架构待检测，先跑环境体检" in head
    assert "architecture not detected yet" in head
    assert "架构不支持" not in head
    assert "st.ccState === 'unsupported'" in body
    assert "architecture not supported" in body


def test_settings_gpu_tag_only_says_unsupported_when_cc_known():
    s = _src()
    assert "const unknownArch = uiLang === 'en' ? ' · arch not detected' : ' · 架构待检测';" in s
    i = s.index("const tag = blackwell")
    blk = s[i - 200:i + 260]
    assert "const archKnown = ck == null ? !!cc : !!ck;" in blk
    assert "!archKnown || !cc ? unknownArch" in s[i:i + 260]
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
