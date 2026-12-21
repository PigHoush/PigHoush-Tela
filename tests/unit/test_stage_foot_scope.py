"""issue #13 防线：结果区脚注必须按页签取数，不允许再硬编码视频页控件 id。"""
import pathlib
import re

INDEX = pathlib.Path(__file__).resolve().parents[2] / "web" / "index.html"


def _foot_src() -> str:
    src = INDEX.read_text("utf-8")
    i = src.index("function footHtmlFor(sc){")
    j = src.index("function refreshFoot(){")
    return src[i:j]


def test_foot_has_scope_branches():
    body = _foot_src()
    assert "sc === 'img'" in body
    assert "sc === 'swp'" in body


def test_foot_does_not_hardcode_video_only_ids():
    """生图/换人分支里不能再出现 vid 专属控件（秒数、预设、帧汇总、视频种子）。"""
    body = _foot_src()
    head = body.split("/* 视频：")[0]   # 只查 img / swp 两个分支
    for bad in ("'pVidSec'", "'vidPresetSingleBtn'", "'vidWinSummaryTxt'", "'vidSeedInp'"):
        assert bad not in head, f"生图/换人分支里仍硬编码了 {bad}"


def test_foot_seed_label_is_localized():
    body = _foot_src()
    assert "en ? 'seed ' : '种子 '" in body
    assert "'种子 ' +" not in re.sub(r"en ?\? 'seed ' : '种子 '", "", body)
