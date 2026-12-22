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


def test_quoted_dialogue_without_d_tag_is_flagged():
    prompt = '<Subject 1> turns to <Subject 2> and says: [Chinese] "报告我看过了" || 收尾镜头'
    assert "W_DIALOGUE_UNTAGGED" in codes(prompt)


def test_dialogue_tag_without_speaker_id_is_flagged():
    prompt = '<Subject 1> says: <d>[Chinese] 报告我看过了</d> || 收尾镜头'
    assert "W_DIALOGUE_NO_SPEAKER" in codes(prompt)


def test_tagged_dialogue_with_speaker_id_stays_quiet():
    prompt = ('<Subject 1> (S1) turns to <Subject 2> (S2) and says: <d>[Chinese] 报告我看过了</d>'
              " || <Subject 2> (S2) replies: <d>[Chinese] 今年做得不错</d>")
    found = set(codes(prompt))
    assert "W_DIALOGUE_UNTAGGED" not in found and "W_DIALOGUE_NO_SPEAKER" not in found


def test_beat_without_subject_definitions_is_flagged():
    prompt = ("subject_definitions:\n<Subject 1> the boss, <Picture 2>\n镜头一\n"
              " || 镜头二 <Subject 1> 老板近景，说了一句话")
    hits = [one for one in promptcheck.check(prompt, frames=1178)
            if one["code"] == "W_BEAT_NO_SUBJECT_DEFS"]
    assert hits and hits[0]["params"]["beats"] == "2"


def test_scenery_beat_without_entity_ref_stays_quiet():
    prompt = ("subject_definitions:\n<Subject 1> → <Picture 2>: 老板\n镜头一\n"
              " || Wide shot of the empty street at dawn, rain on the asphalt.")
    assert "W_BEAT_NO_SUBJECT_DEFS" not in codes(prompt, frames=1178)


def test_single_beat_untagged_dialogue_is_flagged():
    # 单镜（没有 ||）同样要查：0.15.66 之前这里整段早退，单镜台词一条都不报
    assert "W_DIALOGUE_UNTAGGED" in codes('<Subject 1> says with a grin: [Chinese] "早啊？"')


def test_single_beat_tagged_dialogue_stays_quiet():
    found = set(codes('<Subject 1> (S1) says with a grin: <d>[Chinese] 早啊？</d>'))
    assert "W_DIALOGUE_UNTAGGED" not in found and "W_DIALOGUE_NO_SPEAKER" not in found


def test_single_beat_audio_ref_beyond_slot_is_flagged():
    assert "W_AUDIO_REF_MISSING" in codes("One shot, <Subject 1> speaks <Audio 2>", audio_slots=1)


def test_all_beats_with_subject_definitions_stay_quiet():
    prompt = ("subject_definitions:\n<Subject 1> the boss, <Picture 2>\n镜头一\n"
              " || subject_definitions:\n<Subject 1> the boss, <Picture 2>\n镜头二")
    assert "W_BEAT_NO_SUBJECT_DEFS" not in codes(prompt, frames=1178)


def test_no_subject_definitions_anywhere_is_flagged():
    # #19：全篇都没写定义（with_defs 为空）时，原来一条 warn 都不报
    prompt = ("镜头一 <Subject 1> 老吴走进办公室\n"
              " || 镜头二 <Subject 1> 老吴把文件递过去 <Picture 2>")
    found = set(codes(prompt, frames=1178))
    assert "W_NO_SUBJECT_DEFS_ANYWHERE" in found
    assert "W_BEAT_NO_SUBJECT_DEFS" not in found  # 两种措辞不重复报


def test_no_subject_definitions_but_scenery_stays_quiet():
    # 纯景物拍不引用实体，全篇没定义也不该报
    prompt = ("Wide shot of the empty street at dawn.\n"
              " || Close up of rain on the asphalt.")
    assert not [c for c in codes(prompt, frames=1178) if "SUBJECT_DEFS" in c]


def test_params_are_strings_for_frontend_substitution():
    for one in promptcheck.check("硬切 硬切 || 二拍 <Audio 3>", frames=380, audio_slots=0):
        assert all(isinstance(v, str) for v in one["params"].values())


# --- 1.0.2 跨拍一致性三条 -------------------------------------------------

GRAY = "Lao Wu, 35, lean build, navy jacket over a grey tee"
SUIT = "Lao Wu, 35, lean build, charcoal suit, no tie"


def _two_beat(def_a=GRAY, def_b=GRAY, s1="S1", s2="S1"):
    """两拍，每拍都带 subject_definitions 与一条 <d> 台词，只改定义文字 / 说话人。"""
    return (f"subject_definitions:\n<Subject 1> → <Picture 1>: {def_a}\n"
            f"<Subject 2> → <Picture 2>: the boss, dark suit\n"
            f"detailed_description:\n<Subject 1> ({s1}) says <d>[Chinese] 一号。</d>\n"
            "|| "
            f"subject_definitions:\n<Subject 1> → <Picture 1>: {def_b}\n"
            f"<Subject 2> → <Picture 2>: the boss, dark suit\n"
            f"detailed_description:\n<Subject 1> ({s2}) says <d>[Chinese] 二号。</d>")


def test_same_subject_definition_across_beats_stays_quiet():
    assert "W_SUBJECT_DEF_CHANGED" not in codes(_two_beat())


def test_subject_definition_changed_across_beats_is_flagged():
    found = [o for o in promptcheck.check(_two_beat(GRAY, SUIT))
             if o["code"] == "W_SUBJECT_DEF_CHANGED"]
    assert found
    assert found[0]["params"]["subject"] == "1"
    assert found[0]["params"]["other_beats"] == "2"


def test_speaker_binding_consistent_stays_quiet():
    assert "W_SPEAKER_DRIFT" not in codes(_two_beat(s1="S1", s2="S1"))


def test_speaker_binding_drift_is_flagged():
    found = [o for o in promptcheck.check(_two_beat(s1="S1", s2="S2"))
             if o["code"] == "W_SPEAKER_DRIFT"]
    assert found
    assert found[0]["params"]["first_speaker"] == "S1"
    assert found[0]["params"]["drift_speaker"] == "S2"


def test_definition_line_with_arrow_stays_quiet():
    assert "W_ARROW_MISSING" not in codes(_two_beat())


def test_definition_line_without_arrow_is_flagged():
    prompt = ("subject_definitions:\n<Subject 1> Lao Wu, navy jacket\n"
              " || subject_definitions:\n<Subject 1> → <Picture 1>: Lao Wu, navy jacket")
    found = [o for o in promptcheck.check(prompt) if o["code"] == "W_ARROW_MISSING"]
    assert found and found[0]["params"]["beat"] == "1"


def test_lowercase_tags_still_detect_definition_drift():
    """1.0.2 实测缺口：只认 `<Subject 1>` 时，全小写的写法会被整段跳过、漂移静默通过。"""
    prompt = _two_beat(GRAY, SUIT).replace("<Subject", "<subject").replace("<Picture", "<picture")
    assert "W_SUBJECT_DEF_CHANGED" in codes(prompt)


def test_fullwidth_colon_still_detects_definition_drift():
    """手写常见 `<Subject 1> → <Picture 1>：…`（全角冒号），同样不能被跳过。"""
    prompt = _two_beat(GRAY, SUIT).replace("→ <Picture 1>: ", "→ <Picture 1>：")
    assert "W_SUBJECT_DEF_CHANGED" in codes(prompt)


def test_single_beat_missing_arrow_is_flagged_too():
    """单拍（3s 短片）缺箭头也要报：这条不需要跨拍比较，挂在「≥2 拍」里等于对最常用形态不设防。"""
    prompt = (f"subject_definitions:\n<Subject 1> {GRAY}\n"
              "detailed_description:\n<Subject 1> (S1) says <d>[Chinese] 走了。</d>")
    found = [o for o in promptcheck.check(prompt) if o["code"] == "W_ARROW_MISSING"]
    assert found and found[0]["params"]["beat"] == "1"
