"""提示词结构体检：只跑确定性判定，不联网、不猜语义。"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from app.jobkit import promptcheck


def codes(prompt, **kw):
    return [one["code"] for one in promptcheck.check(prompt, **kw)]


def test_single_beat_prompt_is_clean():
    assert codes("一个人站在窗前抽烟", frames=1178, audio_slots=0) == []


def test_multi_cut_in_one_beat_is_flagged():
    prompt = "Shot 1 office, wide. Hard cut. Shot 2 close up. Hard cut to Shot 3 phone. || Shot 4 end"
    assert "W_BEAT_MULTI_CUT" in codes(prompt)


def test_chinese_hard_cut_counts_too():
    assert "W_BEAT_MULTI_CUT" in codes("一镜全景。硬切。二镜特写。硬切。三镜手部 || 收尾")


def test_quote_split_across_beats_is_flagged():
    prompt = '"老人说：报告我看过了 || 你们今年做得不错" || 收尾镜头'
    assert "W_BEAT_QUOTE_BREAK" in codes(prompt)


def test_paired_quotes_across_beats_stay_quiet():
    prompt = '"报告我看过了" || "你们今年做得不错"'
    assert "W_BEAT_QUOTE_BREAK" not in codes(prompt)


def test_empty_beat_is_flagged():
    found = promptcheck.check("第一镜 || || 第二镜")
    hits = [one for one in found if one["code"] == "W_BEAT_EMPTY"]
    assert hits and hits[0]["params"]["segments"] == "3" and hits[0]["params"]["count"] == "2"


def test_audio_ref_beyond_slots_is_flagged():
    prompt = "老人说话 <Audio 1> [Chinese] || 镜头二 <Audio 2>"
    assert "W_AUDIO_REF_MISSING" in codes(prompt, audio_slots=1)
    assert "W_AUDIO_REF_MISSING" not in codes(prompt, audio_slots=2)


def test_too_many_beats_for_frames_is_flagged():
    prompt = " || ".join([f"Shot {i} something" for i in range(1, 21)])
    assert "W_BEAT_TOO_DENSE" in codes(prompt, frames=1178)


def test_beats_that_fit_stay_quiet():
    prompt = " || ".join([f"Shot {i} something" for i in range(1, 9)])
    assert "W_BEAT_TOO_DENSE" not in codes(prompt, frames=1178)


def test_long_beat_is_info_not_warn():
    prompt = ("镜头描述" * 400) + " || 收尾"
    found = promptcheck.check(prompt, frames=1178)
    long_hits = [one for one in found if one["code"] == "I_BEAT_LONG"]
    assert long_hits and long_hits[0]["level"] == "info"


def test_params_are_strings_for_frontend_substitution():
    for one in promptcheck.check("硬切 硬切 || 二拍 <Audio 3>", frames=380, audio_slots=0):
        assert all(isinstance(v, str) for v in one["params"].values())
