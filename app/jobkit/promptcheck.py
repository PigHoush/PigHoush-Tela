"""提示词结构体检：只报程序判得准的结构问题，不猜语义。

来源是 issue #16（peng9725）：49 秒那条提示词把两个镜头塞进第 1 段、`||` 落在引号里、
还引用了并不存在的 `<Audio 1/2>`。分窗再怎么对准拍数，一段里塞两镜，一个窗里就是
两个构图在打——这是分窗修不掉的那一半。

只做确定性判定：
- `||` 连用 / 首尾留空 → 空拍段
- 单拍（整段）里出现 2 个以上硬切标记 → 一窗多镜
- 单拍引号不成对 → `||` 把台词切开
- 有引号台词却没有 `<d>…</d>` → 台词不进语音标签
- 有 `<d>` 却没有 `(S1)`/`(S2)` 说话人 ID → 全部台词绑到同一个说话人
- 多拍里有一拍引用了 `<Subject N>` / `<Picture N>` 却没写 `subject_definitions` → 那一拍没有实体绑定（每拍独立编码，不会继承）。纯景物拍（不引用任何实体）不要求写，避免空镜误报
- 同一个 `<Subject N>` 在不同拍的定义文字不一致 → 那几拍会跑成不同的人（只比字符串，空白/标点/大小写不算差异）
- 同一个 `<Subject N>` 在不同拍绑了不同 `(S1)`/`(S2)` → 同一角色两个声线，台词串音
- 定义行没有 `→ <Picture N>` → 主体和参考图的绑定落空（只在 `subject_definitions:` 段内查，避免 `retention_analysis` 误报；这条不需要跨拍比较，单拍也查）
- `<Audio N>` 超出本次挂载的音频槽
- 每窗分到不足 73 帧（引擎最小窗长）→ 拍数过密

没有 `||` 的单镜提示词按「一拍」照样全查：单窗片同样有台词、`<Audio N>` 和一拍多镜。
（0.15.66 之前这里是直接返回空列表，单镜片一条都不查，等于 #16 那三条 warn 对单镜全哑。）

`<d>` / `(S1)` 这两条来自 issue #16 的第二轮复测（peng9725，0.15.62）：14 拍提示词写了
`… speaks: [Chinese] "台词"`（我们 6.2 节当时的写法），ASR 全程只有 `speaker=1`，老板台词
全落在老吴身上。上游模型卡是硬规则——台词必须包在 `<d>[Language] … </d>` 里，并必须带
稳定的 `(S1)`/`(S2)`。这两条都是「有没有这两个标记」的字符串判定，不猜语义。
例外：`--audio forced` 拷贝原视频音轨时规范要求**不写** `(S1)`/`<d>`，所以那条提示里出现
引号台词也会被报 — 消息里已写明该例外。

语言标签（`[Chinese]` 之类）本身仍不做硬校验：只要求有 `<d>` 壳，壳里写什么语言程序判不准。
"""

import re
import typing

SECTION_SPLIT = "||"
MIN_WINDOW_FRAMES = 73          # 引擎最小窗长，与 gpuplan.snap_window_frames 同源
BEAT_CHAR_SOFT_MAX = 1200       # 单段正文软上限：超过多半是塞了多镜

HARD_CUT = re.compile(r"\bhard[\s-]*cut\b|【?\s*硬切\s*】?", re.IGNORECASE)
AUDIO_REF = re.compile(r"<\s*audio\s*([0-9]+)\s*>", re.IGNORECASE)
DIALOGUE_OPEN = re.compile(r"<\s*d\s*>", re.IGNORECASE)
SPEAKER_ID = re.compile(r"\(\s*s\s*[0-9]+\s*\)", re.IGNORECASE)
SUBJECT_DEFS = re.compile(r"subject[_\s]*definitions\s*:", re.IGNORECASE)
ENTITY_REF = re.compile(r"<\s*(?:subject|picture)\s*[0-9]+\s*>", re.IGNORECASE)

# 跨拍一致性（1.0.2）：定义行、箭头、说话人绑定都只看字符串
# 大小写与全角冒号都要容忍：用户手写会写成 `<subject 1> → <picture 1>：…`，
# 只认一种形态时这些写法会被静默跳过，定义漂移就漏检了（1.0.2 实测 C/D 两组不报）。
DEF_LINE = re.compile(
    r"^<Subject\s+([0-9]+)>\s*(?:→|->)\s*<Picture\s+([0-9]+)>\s*[：:]\s*(.+?)\s*$",
    re.M | re.IGNORECASE)
SUBJECT_LINE = re.compile(r"<Subject\s+[0-9]+>", re.IGNORECASE)
SECTION_HEAD = re.compile(r"^[A-Za-z_][A-Za-z0-9_ ]*[：:]")
ARROW = re.compile(r"(?:→|->)\s*<Picture\s+[0-9]+>", re.IGNORECASE)
SPEAKER_BIND = re.compile(r"<Subject\s+([0-9]+)>\s*\(\s*S([0-9]+)\s*\)", re.IGNORECASE)


def _def_block(one: str) -> str:
    """取一拍里 `subject_definitions:` 之后、下一个段标题或空行之前的行。

    逐行扫描的原因：只靠空行收尾时，如果定义段后面紧跟 `detailed_description:`，
    那段正文里的 `<Subject 1> (S1) says …` 会被当成「定义行缺箭头」一路误报。
    `retention_analysis` 里的 `<Picture 1>: reference for …` 同理。
    """
    out: list[str] = []
    started = False
    for line in one.splitlines():
        s = line.strip()
        if not started:
            if SUBJECT_DEFS.match(s):
                started = True
            continue
        if not s or SECTION_HEAD.match(s):
            break
        out.append(line)
    return "\n".join(out)


def _norm_def(text: str) -> str:
    """定义文字归一化：空白、大小写、中英标点都不算差异。"""
    s = re.sub(r"\s+", " ", str(text or "").strip().lower())
    return re.sub(r"[，。、；：,.;:（）()]", "", s)


def _clip(text: str, limit: int = 90) -> str:
    s = re.sub(r"\s+", " ", str(text or "").strip())
    return s if len(s) <= limit else s[: limit - 1] + "…"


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


def _has_quoted_speech(text: str) -> bool:
    """有闭合的引号对：`"台词"` 或 `“台词”`。"""
    if text.count('"') >= 2:
        return True
    return text.count("\u201c") >= 1 and text.count("\u201d") >= 1


def _finding(level: str, code: str, message: str, **params) -> dict[str, typing.Any]:
    return {"level": level, "code": code, "message": message,
            "params": {k: f"{v}" for k, v in params.items()}}


def check(prompt: typing.Any, *, frames: int = 0, audio_slots: int = 0) -> list[dict[str, typing.Any]]:
    """返回一组诊断（dict，由调用方包成 Diagnosis）。空列表表示没查出错。

    没有 `||` 的单镜提示词按一拍处理：`segments()` 原样返回整段，`beats()` 返回 1 条，
    下面按拍遍历的规则（硬切 / 引号 / `<d>` / `<Audio N>`）全部照跑。
    """
    text = str(prompt or "")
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
        tagged = bool(DIALOGUE_OPEN.search(one))
        if _has_quoted_speech(one) and not tagged:
            found.append(_finding(
                "warn", "W_DIALOGUE_UNTAGGED",
                f"第 {idx} 拍有引号台词，但没有包 `<d>[Language] … </d>`：模型不会把它当语音，"
                "容易整段念成旁白或缺词（`--audio forced` 拷贝原音轨时可不写，其余情况都要写）",
                beat=idx))
        if tagged and not SPEAKER_ID.search(one):
            found.append(_finding(
                "warn", "W_DIALOGUE_NO_SPEAKER",
                f"第 {idx} 拍有 `<d>` 台词，但没有 `(S1)` / `(S2)` 说话人 ID：多个角色的台词会"
                "全绑到同一个声线，画面也会一路跟着那一个人",
                beat=idx))

    if len(live) >= 2:
        with_defs = [i for i, one in enumerate(live, 1) if SUBJECT_DEFS.search(one)]
        # 只查「引用了实体却没定义」的拍；纯景物拍（没有 <Subject N>/<Picture N>）不要求写定义，
        # 否则空镜拍会被一路误报，用户就会开始无视这条 warn
        missing = [i for i, one in enumerate(live, 1)
                   if not SUBJECT_DEFS.search(one) and ENTITY_REF.search(one)]
        if with_defs and missing:
            found.append(_finding(
                "warn", "W_BEAT_NO_SUBJECT_DEFS",
                f"第 {'、'.join(str(n) for n in missing)} 拍引用了实体却没写 `subject_definitions:`："
                "`||` 切出的每拍是独立编码的，前一拍的定义不会继承过来，人物会丢绑定",
                beats=f"{'、'.join(str(n) for n in missing)}", total=len(live)))
        elif missing:
            # #19：全篇都没写定义时上面那条不触发（with_defs 为空），等于最糟的写法静默通过。
            # 单独报一条，措辞写明"没有任何一拍给定义"，别和"某拍漏写"混在一起。
            found.append(_finding(
                "warn", "W_NO_SUBJECT_DEFS_ANYWHERE",
                "全篇没有 `subject_definitions:`："
                f"第 {'、'.join(str(n) for n in missing)} 拍都引用了 <Subject N>/<Picture N>，"
                "但没有任何一拍给出定义。`||` 切出的每拍是独立编码的，谁都没绑定实体，"
                "人物会逐拍漂、越跑越不像",
                beats=f"{'、'.join(str(n) for n in missing)}", total=len(live)))

    # 定义行缺箭头：不需要跨拍比较，所以单拍也查。单拍缺箭头＝参考图绑不上，
    # 整片白跑；而单拍（3s 短片）恰恰是跑得最多的形态，挂在「≥2 拍」里就等于不设防。
    for idx, one in enumerate(live, 1):
        for line in _def_block(one).splitlines():
            s = line.strip()
            if SUBJECT_LINE.match(s) and not ARROW.search(s):
                found.append(_finding(
                    "warn", "W_ARROW_MISSING",
                    f"第 {idx} 拍的定义行没有 `→ <Picture N>`：「{_clip(s, 60)}」。"
                    "模型不知道这个主体对应哪张参考图，`<Picture N>` 的绑定会落空",
                    beat=idx))

    if len(live) >= 2:
        # 跨拍一致性（1.0.2）：每拍独立编码，定义文字 / 说话人编号写岔了，画面和声线就会分叉。
        # 这两条只看字符串，不猜语义：同一 <Subject N> 的定义是否逐字一致、
        # 同一 <Subject N> 绑的 (Sn) 是否恒定。
        defs: dict[str, list[tuple[int, str]]] = {}
        binds: dict[str, list[tuple[int, str]]] = {}
        for idx, one in enumerate(live, 1):
            for m in DEF_LINE.finditer(one):
                defs.setdefault(m.group(1), []).append((idx, m.group(3)))
            for m in SPEAKER_BIND.finditer(one):
                binds.setdefault(m.group(1), []).append((idx, f"S{m.group(2)}"))

        for sid, items in defs.items():
            base = _norm_def(items[0][1])
            odd = [it for it in items[1:] if _norm_def(it[1]) != base]
            if odd:
                found.append(_finding(
                    "warn", "W_SUBJECT_DEF_CHANGED",
                    f"<Subject {sid}> 的定义跨拍不一致：第 {items[0][0]} 拍是"
                    f"「{_clip(items[0][1])}」，第 {'、'.join(str(o[0]) for o in odd)} 拍是"
                    f"「{_clip(odd[0][1])}」。每拍独立编码、定义不继承，这几拍会跑成不同的人",
                    subject=sid, first_beat=items[0][0],
                    other_beats=f"{'、'.join(str(o[0]) for o in odd)}"))

        for sid, items in binds.items():
            if len({s for _, s in items}) > 1:
                odd = [it for it in items if it[1] != items[0][1]]
                found.append(_finding(
                    "warn", "W_SPEAKER_DRIFT",
                    f"<Subject {sid}> 的说话人编号跨拍变了：第 {items[0][0]} 拍是 {items[0][1]}，"
                    f"第 {'、'.join(str(o[0]) for o in odd)} 拍是 {odd[0][1]}。"
                    "同一角色绑到两个声线，台词会串音、音色会跑",
                    subject=sid, first_beat=items[0][0], first_speaker=items[0][1],
                    drift_beats=f"{'、'.join(str(o[0]) for o in odd)}",
                    drift_speaker=odd[0][1]))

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
