"""提示词结构体检：只报程序判得准的结构问题，不猜语义。

来源是 issue #16（peng9725）：49 秒那条提示词把两个镜头塞进第 1 段、`||` 落在引号里、
还引用了并不存在的 `<Audio 1/2>`。分窗再怎么对准拍数，一段里塞两镜，一个窗里就是
两个构图在打——这是分窗修不掉的那一半。

只做确定性判定：
- `||` 连用 / 首尾留空 → 空拍段
- 单段里出现 2 个以上硬切标记 → 一窗多镜
- 单段引号不成对 → `||` 把台词切开
- `<Audio N>` 超出本次挂载的音频槽
- 每窗分到不足 73 帧（引擎最小窗长）→ 拍数过密

语言标签（`[Chinese]` 之类）不做硬校验：程序判不准，误报比不报更烦人。
"""

import re
import typing

SECTION_SPLIT = "||"
MIN_WINDOW_FRAMES = 73          # 引擎最小窗长，与 gpuplan.snap_window_frames 同源
BEAT_CHAR_SOFT_MAX = 1200       # 单段正文软上限：超过多半是塞了多镜

HARD_CUT = re.compile(r"\bhard[\s-]*cut\b|【?\s*硬切\s*】?", re.IGNORECASE)
AUDIO_REF = re.compile(r"<\s*audio\s*([0-9]+)\s*>", re.IGNORECASE)


def segments(prompt: typing.Any) -> list[str]:
    """按 `||` 切段，保留空段（空段本身就是要报的问题）。"""
    text = str(prompt or "")
    if SECTION_SPLIT not in text:
        return [text]
    return text.split(SECTION_SPLIT)


def beats(prompt: typing.Any) -> list[str]:
    """有效拍段（去空白），与 gpuplan.count_beats 的口径一致。"""
    return [one.strip() for one in segments(prompt) if one.strip()]


def _quote_broken(text: str) -> bool:
    if text.count('"') % 2 == 1:
        return True
    return text.count("\u201c") != text.count("\u201d")


def _finding(level: str, code: str, message: str, **params) -> dict[str, typing.Any]:
    return {"level": level, "code": code, "message": message,
            "params": {k: f"{v}" for k, v in params.items()}}


def check(prompt: typing.Any, *, frames: int = 0, audio_slots: int = 0) -> list[dict[str, typing.Any]]:
    """返回一组诊断（dict，由调用方包成 Diagnosis）。空列表表示没查出错。"""
    text = str(prompt or "")
    if SECTION_SPLIT not in text:
        return []

    found: list[dict[str, typing.Any]] = []
    raw = segments(text)
    live = beats(text)

    empties = [i + 1 for i, one in enumerate(raw) if not one.strip()]
    if empties:
        found.append(_finding(
            "warn", "W_BEAT_EMPTY",
            f"第 {'、'.join(str(n) for n in empties)} 段是空的：`||` 连用或首尾留空，"
            f"实际只有 {len(live)} 拍，界面按 {len(raw)} 段算会对不上",
            count=len(live), segments=len(raw)))

    for idx, one in enumerate(live, 1):
        cuts = len(HARD_CUT.findall(one))
        if cuts >= 2:
            found.append(_finding(
                "warn", "W_BEAT_MULTI_CUT",
                f"第 {idx} 拍里有 {cuts} 个硬切标记，等于一个窗里塞了 {cuts + 1} 个镜头："
                "分窗只会按拍对齐，这一拍内部照样叠影。拆成多拍，或用 `||` 分开",
                beat=idx, cuts=cuts))

    for idx, one in enumerate(live, 1):
        if _quote_broken(one):
            found.append(_finding(
                "warn", "W_BEAT_QUOTE_BREAK",
                f"第 {idx} 拍的引号不成对：多半是 `||` 切在引号中间，删减时会把台词截成半句",
                beat=idx))

    for idx, one in enumerate(live, 1):
        if len(one) > BEAT_CHAR_SOFT_MAX:
            found.append(_finding(
                "info", "I_BEAT_LONG",
                f"第 {idx} 拍 {len(one)} 字，偏长：一拍一镜通常一两百字就够，"
                "这么长多半混了多个镜头描述",
                beat=idx, chars=len(one)))

    refs = [int(n) for n in AUDIO_REF.findall(text)]
    if refs and max(refs) > max(0, int(audio_slots)):
        found.append(_finding(
            "warn", "W_AUDIO_REF_MISSING",
            f"提示词引用了 <Audio {max(refs)}>，但这次挂载的音频槽只有 {max(0, int(audio_slots))} 个："
            "ref2va 只有 1 个音频槽，引用不存在的槽位，引擎会按无音频处理",
            index=max(refs), slots=max(0, int(audio_slots))))

    if frames > 0 and len(live) >= 2:
        per = frames / float(len(live))
        if per < MIN_WINDOW_FRAMES:
            found.append(_finding(
                "warn", "W_BEAT_TOO_DENSE",
                f"{len(live)} 拍分 {frames} 帧，每拍只有 {per:.0f} 帧，低于引擎最小窗长 {MIN_WINDOW_FRAMES} 帧："
                "拍数要先降下来，或者把时长拉长",
                beats=len(live), frames=frames, per=f"{per:.0f}"))

    return found
