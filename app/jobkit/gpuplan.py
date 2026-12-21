"""显存与分窗预算：这次参数在这张卡上怎么跑，能不能一口气吃完，吃不下给什么参数。

四个量各有台阶，全部可复算：

1. 常驻权重 —— 按底座精度定档（int4 12.8 / nvfp4 13.8 / int8 24.2 / bf16 42.0 GB），
   这是含 VAE、编解码、运行时缓冲的整体重量，不是光算权重文件。
2. 激活开销 —— 视频按「百万像素·秒」线性，生图按面积；参考图、CFG>1、关火花、
   换人/视频参考各乘一次系数。
3. 安全线 —— 按卡的总显存分台阶扣桌面预留与缓冲（≥28 扣 3.2+0.8、≥20 扣 2.8+0.8、
   ≥14 扣 2.2+0.8、≥9.5 扣 1.8+0.6、>7 扣 1.2+0.5、其余扣 1.1+0.4），卡基本空着
   （空闲≥45%）时再按真正空闲的量收一次。
4. 流式预算 —— 低/推荐/高/自定义四条线各有台阶表，超过安全线时注入
   --vram-budget 让引擎按块流式跑；非流式底噪（2 块环 + 激活）超过预算 0.3G 才算偏紧。

结论四档：提交内存不够（err）/ 流式偏紧（warn）/ 能用块流式或分窗兜住（ok）/
显存充裕（ok）。只有前两档亮灯。
"""

import math
import typing

from .. import sysmon

# 精度定档的常驻重量（GB）：照着本机实测的整体占用，不是权重文件的字节数
RESIDENT_GB = {
    "int4": 12.8,
    "w4a8": 12.8,
    "w4a4": 12.8,
    "nvfp4": 13.8,
    "int8": 24.2,
    "bf16": 42.0,
}
RESIDENT_FALLBACK_GB = 12.8

# 流式时留在卡上的 2 块环（GB）
RING_GB = {"bf16": 4.5, "int8": 3.1}
# issue #16：按 || 拍数真正下发分窗时的混合策略（auto/pin 这两个值引擎不收）
AUTO_WINDOW_BLEND = "warmup:4:5"
RING_FALLBACK_GB = 2.2

# 安全线的桌面预留与缓冲：(总显存下限, 桌面预留, 缓冲)，从上往下第一个命中的生效
CARD_STEPS = (
    (28.0, 3.2, 0.8),
    (20.0, 2.8, 0.8),
    (14.0, 2.2, 0.8),
    (9.5, 1.8, 0.6),
    (7.0, 1.2, 0.5),
    (0.0, 1.1, 0.4),
)
SAFE_FLOOR_GB = 3.5           # 安全线不低于这个数，再小就没法跑了
FREE_ENOUGH_RATIO = 0.45      # 空闲超过总量这个比例，才按空闲量校准安全线


def _norm_quant(quant: str | None) -> str:
    q = str(quant or "auto").strip().lower()
    if q in ("", "auto"):
        return ""
    if q in ("w4a8", "w4a4", "int4"):
        return "int4"
    if q.startswith("nvfp4"):
        return "nvfp4"
    return q


def precision_of(checkpoint: str = "", quant: str = "") -> str:
    """精度：量化参数优先，其次看底座文件名里的标记，都读不到按 int4 算。"""
    q = _norm_quant(quant)
    if q:
        return q
    low = str(checkpoint or "").lower()
    for tag in ("nvfp4", "w4a8", "int8", "int4", "bf16", "fp16", "fp32"):
        if tag in low:
            return "w4a8" if tag == "w4a8" else tag
    return "int4"


def resident_gb(precision: str) -> float:
    """常驻重量：按精度档取值，认不出的精度按 int4 算。"""
    return float(RESIDENT_GB.get(precision, RESIDENT_FALLBACK_GB))


def safe_line_gb(card_gb: float, free_gb: float = 0.0) -> float:
    """安全线：总显存按台阶扣掉桌面预留与缓冲；卡基本空着时再按空闲量收一次。"""
    total = max(0.0, float(card_gb or 0))
    if total <= 0:
        return 0.0
    reserve, pad = CARD_STEPS[-1][1], CARD_STEPS[-1][2]
    for floor, r, p in CARD_STEPS:
        if total >= floor:
            reserve, pad = r, p
            break
    idle_avail = max(SAFE_FLOOR_GB, total - reserve)
    free = max(0.0, float(free_gb or 0))
    if free > 0 and free >= total * FREE_ENOUGH_RATIO:
        return round(max(SAFE_FLOOR_GB, min(idle_avail, free) - pad), 1)
    return round(max(SAFE_FLOOR_GB, idle_avail - pad), 1)


def budget_flag(gb: float) -> str:
    """安全线的命令行写法：整数 GiB 写成 12gb，零头按百 MB 取整写成 4600mb。"""
    val = max(4.0, float(gb))
    if abs(val - round(val)) < 0.05:
        return f"{int(round(val))}gb"
    mb = max(4096, int((val * 1024.0) // 100.0) * 100)
    return f"{mb}mb"


def budget_presets(card_gb: float, free_gb: float = 0.0) -> dict[str, typing.Any]:
    """低/推荐/高三条安全线：按卡的大小分档，卡越大越敢用。"""
    total = max(0.0, float(card_gb or 0.0))
    safe = safe_line_gb(total, free_gb)
    if total <= 0:
        return {
            "card_gb": 0.0, "safe_gb": 0.0,
            "low_gb": 6.0, "low_flag": "6gb",
            "recommended_gb": 12.0, "recommended_flag": "12gb",
            "high_gb": 16.0, "high_flag": "16gb",
            "min_custom_gb": 4.0, "max_custom_gb": 24.0,
        }

    if total <= 7.0:
        rec = 4.5 if safe >= 4.4 else (4.2 if safe >= 4.1 else 4.0)
        low = 4.0
        high = round(min(total - 0.8, 5.0), 1)
    elif total <= 9.0:
        rec = 6.0 if safe >= 5.9 else 5.0
        low = 4.5
        high = round(min(total - 1.2, 6.8), 1)
    elif total <= 11.0:
        rec = float(max(6, min(8, int(math.floor(safe))))) if safe > 0 else 7.0
        low = 5.5
        high = round(min(total - 1.5, 8.5), 1)
    elif total <= 13.5:
        rec = float(max(7, min(9, int(math.floor(safe))))) if safe > 0 else 9.0
        low = 6.5
        high = round(min(total - 1.5, 10.5), 1)
    elif total <= 17.5:
        rec = float(max(10, min(12, int(math.floor(safe - 0.5))))) if safe > 0 else 12.0
        low = 8.0
        high = round(min(total - 2.0, 14.0), 1)
    elif total <= 27.5:
        rec = float(max(12, min(int(math.floor(safe - 2.0)), int(math.floor(total - 6.0)))))
        low = float(max(10, int(round(rec * 0.67))))
        high = float(max(rec + 1.0, int(math.floor(total - 3.0))))
    else:
        rec = float(max(16, min(int(math.floor(safe - 3.0)), int(math.floor(total - 7.0)))))
        low = float(max(12, int(round(rec * 0.75))))
        high = float(max(rec + 2.0, int(math.floor(total - 4.5))))

    low = max(4.0, min(low, rec))
    high = max(rec, high)
    max_custom = round(max(high, total - (0.5 if total <= 13.5 else 1.3)), 1)
    return {
        "card_gb": round(total, 1), "safe_gb": safe,
        "low_gb": round(low, 1), "low_flag": budget_flag(low),
        "recommended_gb": round(rec, 1), "recommended_flag": budget_flag(rec),
        "high_gb": round(high, 1), "high_flag": budget_flag(high),
        "min_custom_gb": 4.0, "max_custom_gb": max_custom,
    }


def stream_budget(
    card_gb: float,
    safe_gb: float,
    policy: str,
    active_gb: float,
    *,
    free_gb: float = 0.0,
    mode: str = "recommended",
    custom_gb: float = 0.0,
) -> tuple[str, float, bool, str]:
    """该给多少 --vram-budget：返回（命令行写法, 数值, 是否防击穿, 生效的档）。"""
    presets = budget_presets(card_gb, free_gb)
    bmode = (mode or "recommended").strip().lower()
    if bmode not in ("recommended", "low", "high", "custom"):
        bmode = "recommended"

    if bmode == "custom" and float(custom_gb or 0.0) >= 4.0:
        gb = float(custom_gb)
        if card_gb > 0:
            gb = min(float(presets["max_custom_gb"]), max(4.0, round(gb, 1)))
        else:
            gb = max(4.0, round(gb, 1))
        return budget_flag(gb), gb, False, "custom"

    if bmode == "low":
        return presets["low_flag"], float(presets["low_gb"]), False, "low"

    if policy == "low_vram":
        if 0 < card_gb <= 7.0:
            return "4600mb", 4.5, False, "low"
        return "6gb", 6.0, False, "low"

    if card_gb <= 0:
        return "", 0.0, False, bmode

    if bmode == "high":
        hi = float(presets["high_gb"])
        if card_gb <= 13.5:
            return presets["high_flag"], hi, False, "high"
        if active_gb > hi:
            return presets["high_flag"], hi, True, "high"
        return "", 0.0, False, "high"

    rec = float(presets["recommended_gb"])
    if card_gb <= 13.5:
        return presets["recommended_flag"], rec, False, "recommended"
    if safe_gb <= 0 or active_gb > safe_gb:
        return presets["recommended_flag"], rec, True, "recommended"
    return "", 0.0, False, "recommended"


def image_activation_gb(megapixels: float, *, refs: int = 0, cfg: float = 1.0) -> float:
    """单帧图：没有时间维，按面积算；CFG>1 与多参各乘一次。"""
    cfg_m = 1.55 if float(cfg or 1.0) > 1.0 else 1.0
    ref_m = 1.25 if refs >= 3 else (1.10 if refs >= 1 else 1.0)
    return round((0.8 + 0.25 * max(0.0, float(megapixels))) * cfg_m * ref_m, 2)


def activation_gb(
    megapixel_seconds: float,
    *,
    refs: int = 0,
    cfg: float = 1.0,
    is_swap: bool = False,
    has_video_ref: bool = False,
    spark_off: bool = False,
    spark_warmup: float | None = None,
) -> float:
    """视频激活：像素·秒线性；关掉火花或火花只在前几步生效时，密集段要乘 1.45。"""
    mp_sec = max(0.0, float(megapixel_seconds))
    dense_m = 1.45 if (spark_off or (spark_warmup is not None and spark_warmup >= 0.1 and mp_sec >= 5.0)) else 1.0
    cfg_m = 1.65 if float(cfg or 1.0) > 1.0 else 1.0
    ref_m = 1.25 if (is_swap or has_video_ref or refs >= 3) else (1.10 if refs >= 1 else 1.0)
    return round((0.75 + 0.42 * mp_sec) * dense_m * cfg_m * ref_m, 2)


def snap_window_frames(raw_frames: int) -> int:
    """窗长对齐到 17k+5 的相位网格，最小 73（17×4+5）。"""
    k = max(4, int(round((int(raw_frames or 141) - 5) / 17.0)))
    return 17 * k + 5


def snap_window_overlap(raw_overlap: int, window_frames: int) -> int:
    """重叠对齐到 17j+5，且保证步长（窗长减重叠）至少 17。"""
    max_j = max(1, (int(window_frames) - 5) // 17 - 1)
    j = max(1, min(max_j, int(round((int(raw_overlap or 39) - 5) / 17.0))))
    return 17 * j + 5


def windows_for(frames: int, window_frames: int, overlap: int) -> int:
    """按（总帧, 窗长, 重叠）数窗数，与引擎切法一致。"""
    frames = int(frames or 0)
    wf = int(window_frames or 0)
    if wf <= 0 or frames <= wf:
        return 1
    stride = max(17, wf - int(overlap or 0))
    return 1 + int(math.ceil((frames - wf) / float(stride)))


def count_beats(prompt: str) -> int:
    """数提示词里的 || 分段，决定自动分窗要切几窗。"""
    if not prompt or "||" not in prompt:
        return 1
    return max(1, len([p for p in str(prompt).split("||") if p.strip()]))


def window_for_beats(frames: int, beats: int, default_overlap: int = 39) -> tuple[int, int]:
    """反推能让引擎正好切出 beats 个窗的（窗长, 重叠）。"""
    if beats <= 1 or frames <= 73:
        wf = snap_window_frames(max(73, frames))
        return wf, snap_window_overlap(default_overlap, wf)

    total_k = max(4, (frames - 5) // 17)
    pref_o = max(1, (snap_window_overlap(default_overlap, frames) - 5) // 17)
    for overlap_k in [pref_o] + [o for o in (2, 1, 3) if o != pref_o]:
        w_start = max(4, overlap_k + 1, int(math.ceil((total_k + (beats - 1) * overlap_k) / float(beats))))
        for win_k in (w_start, w_start - 1, w_start + 1):
            if win_k < max(4, overlap_k + 1):
                continue
            wf = 17 * win_k + 5
            wo = 17 * overlap_k + 5
            if windows_for(frames, wf, wo) == beats:
                return wf, wo

    overlap_k = 1
    win_k = max(4, int(math.ceil((total_k + (beats - 1) * overlap_k) / float(beats))))
    wf = 17 * win_k + 5
    return wf, snap_window_overlap(17 * overlap_k + 5, wf)


def _commit_state() -> tuple[float, float]:
    """系统提交内存：可用 GB。读不到给 0，不硬报。"""
    mem = sysmon.memory() or {}
    try:
        avail = float(mem.get("mem_total", 0) - mem.get("mem_used", 0)) / 1024.0
        avail += float(mem.get("swap_total", 0) - mem.get("swap_used", 0)) / 1024.0
    except Exception:
        return 0.0, 0.0
    return round(avail, 1), 0.0


def commit_need_gb(precision: str, text_quant: str = "auto") -> float:
    """跑起来大约要吃多少提交内存：文本编码器量化省一半，int8/bf16 底座再多 22G。"""
    tq = str(text_quant or "auto").strip().lower()
    text_part = 16.0 if tq in ("int4", "w4a8", "nvfp4", "nvfp4a8") else 28.0
    model_part = 22.0 if precision in ("int8", "bf16") else 13.0
    return text_part + model_part


_MODE_CN = {"low": "余量最宽", "recommended": "按推荐", "high": "余量最紧", "custom": "手动自定义"}
# 同一句摘要的英文版：中文版留着给日志与接口兜底，页面按语言自己取
_MODE_CN_EN = {"low": "widest headroom", "recommended": "recommended", "high": "tightest headroom", "custom": "manual custom"}


def judge(
    *,
    width: int,
    height: int,
    frames: int,
    fps: int = 24,
    is_image: bool = False,
    is_swap: bool = False,
    has_video_ref: bool = False,
    refs: int = 0,
    cfg: float = 1.0,
    checkpoint: str = "",
    quant: str = "",
    spark_off: bool = False,
    spark_warmup: float | None = None,
    has_dwd: bool = False,
    window_mode: str = "auto",
    window_frames: int = 0,
    window_overlap: int = 0,
    prompt: str = "",
    text_quant: str = "auto",
    vram_policy: str = "",
    budget_mode: str = "recommended",
    budget_custom_gb: float = 0.0,
    gpu_index: int = 0,
    card_gb: float | None = None,
    free_gb: float | None = None,
) -> dict[str, typing.Any]:
    """给预览页算一条判断。card_gb/free_gb 只在测试里传，正常运行从本机读。"""
    if card_gb is None or free_gb is None:
        got = sysmon.gpu(gpu_index) or {}
        total_mb = float(got.get("vram_total") or 0)
        used_mb = float(got.get("vram_used") or 0)
        if total_mb > 0:
            card_gb = round(total_mb / 1024.0, 1)
            free_gb = round(max(0.0, total_mb - used_mb) / 1024.0, 1)
        else:
            card_gb = float(card_gb or 0.0)
            free_gb = float(free_gb or 0.0)

    precision = precision_of(checkpoint, quant)
    resident = resident_gb(precision)
    mp = (max(256, int(width or 0)) * max(256, int(height or 0))) / 1_000_000.0
    dur = 1.0 if is_image else max(0.5, int(frames or 1) / float(fps or 24))
    beats = count_beats(prompt)
    safe = safe_line_gb(card_gb, free_gb)

    def act(seg_dur: float) -> float:
        if is_image:
            return image_activation_gb(mp, refs=refs, cfg=cfg)
        return activation_gb(
            mp * max(1.0, seg_dur), refs=refs, cfg=cfg,
            is_swap=is_swap, has_video_ref=has_video_ref,
            spark_off=spark_off, spark_warmup=spark_warmup,
        )

    single_act = act(dur)
    single_pass = round(resident + single_act, 1)

    wf = snap_window_frames(window_frames)
    wo = snap_window_overlap(window_overlap, wf)

    use_window = False
    auto_windowed = False
    exceeds = bool(safe > 0 and single_pass > safe)

    if not is_image:
        if str(window_mode) == "manual":
            use_window = True
        elif str(window_mode) == "auto":
            if is_swap:
                can_split = frames > wf and not has_dwd
                if can_split and ((dur >= 12.0 and exceeds) or dur > 18.0):
                    use_window = True
                    auto_windowed = True
            elif beats >= 2 and not has_dwd and frames > 73:
                # issue #16：一拍一窗是文档 §7.2 的干净组合，这条判断本身没错；
                # 错的是算出来的 wf/wo 以前从没下发（flags 的 auto 分支当时返回空列表）
                wf, wo = window_for_beats(frames, beats, wo)
                use_window = True
                auto_windowed = True

    windows = windows_for(frames, wf, wo) if use_window else 1
    window_act = act(wf / float(fps or 24))
    window_pass = round(resident + window_act, 1)
    active = window_pass if use_window else single_pass
    active_act = window_act if use_window else single_act

    flag, budget_gb, anti_wddm, bmode = stream_budget(
        card_gb, safe, vram_policy, active,
        free_gb=free_gb, mode=budget_mode, custom_gb=budget_custom_gb,
    )
    custom_near_ceiling = bool(
        bmode == "custom" and card_gb > 0 and budget_gb > 0 and budget_gb >= card_gb - 1.5
    )

    ring = RING_GB.get(precision, RING_FALLBACK_GB)
    floor = round(ring + active_act, 1)
    floor_tight = bool(
        not is_image and flag and budget_gb > 0 and floor > budget_gb + 0.3
    )

    need_commit = commit_need_gb(precision, text_quant)
    avail_commit, _ = _commit_state()
    commit_tight = bool(avail_commit > 0 and avail_commit < need_commit)

    mode_cn = _MODE_CN.get(bmode, "按推荐")
    mode_en = _MODE_CN_EN.get(bmode, "recommended")
    size = f"{width}x{height}"
    mp_sec = round(mp * dur, 2) if not is_image else round(mp, 2)

    if commit_tight:
        level = "err"
        summary = (f"提交内存偏紧：当前可用提交 {avail_commit} GB（预计需 ~{need_commit:.0f} GB），"
                   f"建议在设置开启 text=int4 或调大虚拟内存。")
        summary_en = (f"Commit memory is tight: {avail_commit} GB available (about {need_commit:.0f} GB needed). "
                      f"Turn on text=int4 in Settings or raise the page file.")
    elif floor_tight:
        level = "warn"
        summary = (f"流式预算偏紧：当前安全线 ({mode_cn}) = {flag}，但本任务全流式底噪约 ~{floor}G"
                   f"（建议降分辨率档位、调高安全线或用 || 分段）。")
        summary_en = (f"Streaming budget is tight: current safety line ({mode_en}) = {flag}, "
                      f"but this job's streaming floor is about {floor}G. "
                      f"Lower the resolution tier, raise the safety line, or split with || .")
    elif custom_near_ceiling:
        level = "warn"
        summary = (f"自定义安全线偏高：已设定 --vram-budget {flag}"
                   f"（接近 {card_gb:.0f}G 物理上限，若开浏览器等可能触碰共享内存）。")
        summary_en = (f"Custom safety line is high: --vram-budget {flag} is close to the "
                      f"{card_gb:.0f}G physical limit, so a browser or similar can push into shared memory.")
    elif not is_image and not is_swap and auto_windowed:
        level = "ok"
        note = f" + 按块流式 --vram-budget {flag}({mode_cn})" if flag else ""
        note_en = f" + chunked streaming --vram-budget {flag} ({mode_en})" if flag else ""
        summary = (f"按 || 拍数分窗（已下发引擎）：{beats} 段剧情 → {windows} 窗"
                   f"（每窗 {wf}f≈{wf / float(fps or 24):.1f}s，重叠 {wo}f，"
                   f"blend {AUTO_WINDOW_BLEND}）{note}。")
        summary_en = (f"Windowed by the || beats (flags sent to the engine): {beats} beats -> {windows} windows "
                      f"({wf}f ≈ {wf / float(fps or 24):.1f}s each, {wo}f overlap, "
                      f"blend {AUTO_WINDOW_BLEND}){note_en}.")
    elif anti_wddm:
        if not use_window and not is_swap and dur <= 22.0:
            level = "ok"
            summary = (f"单次整段直出 + 按块流式护航：预计峰值 ~{active}G，"
                       f"已按「{mode_cn}」注入 --vram-budget {flag}（不分窗、剧情不重复）。")
            summary_en = (f"Single pass over the whole clip with chunked streaming: peak about {active}G, "
                          f"--vram-budget {flag} injected in {mode_en} mode (no windows, no repeated beats).")
        elif use_window:
            level = "warn"
            summary = (f"防击穿流式保护：单窗峰值约 {active}G > 安全显存 {safe}G，"
                       f"已启用滑窗 ({wf}/{wo}帧·{windows}窗) + --vram-budget {flag}。")
            summary_en = (f"OOM protection: one window peaks at about {active}G, above the {safe}G safe line, "
                          f"so windows are on ({wf}/{wo} frames, {windows} windows) with --vram-budget {flag}.")
        else:
            level = "warn"
            summary = (f"防击穿流式保护：单次直出峰值约 {active}G > 安全显存 {safe}G，"
                       f"已按「{mode_cn}」注入 --vram-budget {flag}。")
            summary_en = (f"OOM protection: a single pass peaks at about {active}G, above the {safe}G safe line, "
                          f"so --vram-budget {flag} is injected in {mode_en} mode.")
    elif auto_windowed:
        level = "warn"
        summary = (f"长片自动滑窗：{mp:.2f}MP × {dur:.1f}s 单次预计 {single_pass}G，"
                   f"已自动启用滑窗 ({wf}/{wo}帧·{windows}窗)，单窗约 {window_pass}G。")
        summary_en = (f"Long clip, auto windowed: {mp:.2f}MP × {dur:.1f}s would take {single_pass}G in one pass, "
                      f"so windows are on ({wf}/{wo} frames, {windows} windows), about {window_pass}G per window.")
    elif flag:
        level = "ok"
        mode_lbl = (f"{mp:.1f}MP 单帧" if is_image
                    else (f"手动滑窗 ({windows}窗)" if use_window else "单次整段直出"))
        mode_lbl_en = (f"single {mp:.1f}MP frame" if is_image
                       else (f"manual windows ({windows})" if use_window else "single pass over the whole clip"))
        preload = " + 按需卸载编解码" if (vram_policy == "low_vram" or (0 < card_gb <= 13.5)) else ""
        preload_en = " + codecs unloaded on demand" if (vram_policy == "low_vram" or (0 < card_gb <= 13.5)) else ""
        summary = (f"按块流式护航 ({mode_cn})：{card_gb:.0f}G 显存 · 预算 {flag}{preload}"
                   f" · 提交 {avail_commit}G · {mode_lbl}。")
        summary_en = (f"Chunked streaming ({mode_en}): {card_gb:.0f}G VRAM · budget {flag}{preload_en}"
                      f" · commit {avail_commit}G · {mode_lbl_en}.")
    else:
        level = "ok"
        mode_lbl = (f"{mp:.1f}MP 单帧直出" if is_image
                    else (f"手动滑窗 ({windows}窗)" if use_window else "单次整段直出"))
        mode_lbl_en = (f"single {mp:.1f}MP frame" if is_image
                       else (f"manual windows ({windows})" if use_window else "single pass over the whole clip"))
        summary = (f"显存充裕 · {card_gb}G 显存 (安全可用 ~{safe}G · 预计峰值 ~{active}G)"
                   f" · 提交 {avail_commit}G · {mode_lbl}")
        summary_en = (f"Plenty of VRAM · {card_gb}G card (about {safe}G safely usable · peak about {active}G)"
                      f" · commit {avail_commit}G · {mode_lbl_en}")

    if not is_image and not is_swap and beats >= 2 and not auto_windowed:
        summary = summary.rstrip("。") + "；|| 分拍只影响提示词，不决定分窗。"
        summary_en = summary_en.rstrip(".") + "; the || beats shape the prompt only, they do not pick the windows."

    return {
        "level": level,
        "summary": summary,
        "summary_en": summary_en,
        "budget": flag or "auto",
        "size": size,
        "frames": int(frames or 1),
        "megapixel_seconds": mp_sec,
        "use_window": use_window,
        "actual_windows": windows,
        # issue #15：分窗到底是谁定的、按几段剧情对齐的，给前端一个结构化来源，
        # 别让「已自动分窗」只活在 summary 那句话里
        "auto_windowed": bool(auto_windowed),
        # issue #16：只有这里非空，build_argv 才会真把四个 window 参数发给引擎
        "auto_window_params": (
            {"frames": int(wf), "overlap": int(wo), "blend": AUTO_WINDOW_BLEND,
             "rope": "local", "windows": int(windows)}
            if auto_windowed else {}
        ),
        "beats": int(beats),
        "window_mode": str(window_mode),
        "commit_tight": commit_tight,
        "stream_floor_tight": floor_tight,
        "anti_wddm_triggered": bool(anti_wddm),
        "note": "按卡上可用显存与本次负载估算，不是跑完的实测峰值",
        "card_gb": round(float(card_gb), 1),
        "safe_gb": safe,
        "resident_gb": resident,
        "peak_gb": active,
        "single_pass_gb": single_pass,
        "window_gb": window_pass,
        "floor_gb": floor,
        "window_frames": wf,
        "window_overlap": wo,
        "precision": precision,
        "budget_mode": bmode,
        "need_commit_gb": need_commit,
        "available_commit_gb": avail_commit,
    }


def judge_effective(eff: dict[str, typing.Any], gpu_index: int = 0, fps: float = 24.0) -> dict[str, typing.Any]:
    """把一份 effective 参数原样喂给 judge：预览页和真正出命令的地方共用这一套取值。

    issue #16：以前只有预览页调 judge，`build_argv` 拿不到 `auto_window_params`，
    于是界面按 || 拍数算出的窗长/重叠永远到不了引擎。现在两边都走这里。
    """
    refs = eff.get("ref_images") or []
    mode = str(eff.get("mode") or "video")
    raw_budget = str(eff.get("vram_budget") or "auto").strip().lower()
    budget_mode, budget_custom_gb = "recommended", 0.0
    if raw_budget in ("low", "high"):
        budget_mode = raw_budget
    elif raw_budget not in ("", "auto", "recommended"):
        gb = 0.0
        try:
            gb = float(raw_budget.rstrip("gbm")) if raw_budget.endswith(("gb", "mb")) else 0.0
            if raw_budget.endswith("mb"):
                gb /= 1024.0
        except ValueError:
            gb = 0.0
        if gb >= 4.0:
            budget_mode, budget_custom_gb = "custom", gb
    warmup = float(eff.get("spark_warmup") or 0.0)
    return judge(
        width=int(eff.get("width") or 0),
        height=int(eff.get("height") or 0),
        frames=int(eff.get("frames") or 1),
        fps=fps,
        is_image=mode == "image",
        is_swap=mode in ("swap", "ref2va", "replace"),
        has_video_ref=bool(eff.get("has_video_ref")),
        refs=len(refs) if isinstance(refs, list) else 0,
        cfg=float(eff.get("cfg") or 1.0),
        checkpoint=str(eff.get("checkpoint") or ""),
        quant=str(eff.get("quant_dit") or ""),
        spark_off=str(eff.get("spark") or "on").lower() == "off",
        spark_warmup=warmup if warmup > 0 else None,
        has_dwd=bool(str(eff.get("dwd_adapter") or "").strip()),
        window_mode=str(eff.get("window_mode") or "auto"),
        window_frames=int(eff.get("window_frames") or 0),
        window_overlap=int(eff.get("window_overlap") or 0),
        prompt=str(eff.get("prompt") or ""),
        text_quant=str(eff.get("quant_text") or "auto"),
        budget_mode=budget_mode,
        budget_custom_gb=budget_custom_gb,
        gpu_index=gpu_index,
    )