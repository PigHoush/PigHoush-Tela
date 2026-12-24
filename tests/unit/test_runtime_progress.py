"""结构化进度解析：输入是实测日志里的真实 HUD 行，不启引擎、不占显存。

这批字符串是从 1.0.3 那次 relayvsr 2× 超分（362 帧 loop363.mp4）的
`logs/last-run.log` 原样抄下来的，所以断言的是引擎真实打印的样子，
不是我想象的样子——上一版解析只认 `step i/n` / `loading i/n` / `encode|decode`
三个词，`done i/n`、`decode 37.6 s`、两趟超分的段头全被漏掉了。
"""

import time

import pytest

from app import runtime


def _armed(**state):
    """造一个「正在跑」的运行态，避免 `start()` 起真线程。"""
    rt = runtime.Runtime()
    rt._state = rt._blank()
    rt._state.update({"running": True, "task_type": "upscale", "title": "超分 2x",
                      "started_at": time.time()})
    rt._state.update(state)
    return rt


# ---- 实测原文（logs/last-run.log）----
TELA_P1 = "tela 0.29 MP · 362f · RTX 4080 SUPER (sm_89) · W8A8"
TELA_P2 = "tela 1.17 MP · 362f · RTX 4080 SUPER (sm_89) · INT8"
HUD_LOAD = "loading 47/50 blocks · 9.3 s / ~10 s · minimax_h3_fl2va_pruned_int8_convrot.safetensors"
HUD_STEP = "step 1/1 · 25.8 s / ~26 s"
HUD_ENCODE = "encode · ············· 0.6 s"
HUD_DECODE = "decode 37.6 s"
HUD_DONE = "done 1/1 11.2 s"
# 真实日志里这一行是绝对路径（带本机盘符）。CI 的「拦截本机绝对路径」会挡住
# 「盘符 + 本机目录名」的写法，而这里的解析只看 `saved <非空白>`（SAVED_RE），
# 不依赖路径前缀，所以按仓库相对形态落库。
HUD_SAVED = "saved outputs\\upscaled\\up2x_1223_133623_loop363.mp4"


# ---------------- 段号（超分两趟）----------------

def test_first_pass_opens_segment_one():
    rt = _armed()
    rt._absorb(TELA_P1)
    snap = rt.snapshot()
    assert snap["segment"] == 1
    assert snap["segment_mp"] == "0.29"
    assert snap["stage"] == "start"
    assert "第 1 段" in snap["progress_text"]


def test_second_pass_opens_segment_two_with_new_mp():
    rt = _armed()
    rt._absorb(TELA_P1)
    rt._absorb(TELA_P2)
    snap = rt.snapshot()
    assert snap["segment"] == 2
    assert snap["segment_mp"] == "1.17"
    assert snap["progress_text"].startswith("第 2 段")


def test_same_mp_repaint_does_not_advance_segment():
    """`tela x MP` 是 HUD 的固定一格，每帧都重画；像素量没变就还是同一趟。

    漏这条防线时，一次 50 秒的超分能被它数成 291 段（2026-12-23 实测踩过）。
    """
    rt = _armed()
    for _ in range(20):
        rt._absorb(TELA_P1)
    assert rt.snapshot()["segment"] == 1
    rt._absorb(TELA_P2)
    for _ in range(20):
        rt._absorb(TELA_P2)
    assert rt.snapshot()["segment"] == 2


def test_new_segment_clears_previous_counts():
    """上一趟的 50/50 blocks 不能漏到下一趟，否则细进度条一开场就是满的。"""
    rt = _armed()
    rt._absorb(HUD_LOAD)
    assert rt.snapshot()["current"] == 47
    rt._absorb(TELA_P2)
    snap = rt.snapshot()
    assert (snap["current"], snap["total"]) == (0, 0)
    assert snap["percent"] == 0.0
    assert snap["eta"] == ""


# ---------------- 各阶段的结构化字段 ----------------

def test_step_reports_counts_percent_and_engine_eta():
    rt = _armed()
    rt._absorb(HUD_STEP)
    snap = rt.snapshot()
    assert (snap["stage"], snap["stage_label"]) == ("denoise", "去噪")
    assert (snap["current"], snap["total"]) == (1, 1)
    assert snap["percent_source"] == "引擎估时"
    # 引擎估时会顶到满，留 1% 给收尾，别在最后一步就报 100%
    assert snap["percent"] == pytest.approx(99.0, abs=0.1)
    assert snap["eta"].startswith("剩")
    assert snap["progress_text"] == "step 1/1 · 已用 25.8s / 估 26s"


def test_step_without_eta_uses_step_ratio():
    """`step 12/50` 是「正在做第 12 步」，落地成 11/50 = 22%，别报成 24%。"""
    rt = _armed()
    rt._absorb("step 12/50")
    snap = rt.snapshot()
    assert snap["percent"] == pytest.approx(22.0)
    assert snap["percent_source"] == "步数"
    assert snap["eta"] == ""


def test_first_step_never_reports_zero():
    """超分 DiT 只有 1 步：`step 1/1` 起步就报 1%，别让细进度条看着像没动。"""
    rt = _armed()
    rt._absorb("step 1/1")
    snap = rt.snapshot()
    assert snap["percent"] == pytest.approx(1.0)
    assert (snap["current"], snap["total"]) == (1, 1)


def test_loading_reports_blocks():
    rt = _armed()
    rt._absorb(HUD_LOAD)
    snap = rt.snapshot()
    assert (snap["stage"], snap["stage_label"]) == ("load", "加载权重")
    assert (snap["current"], snap["total"]) == (47, 50)
    assert snap["percent"] == pytest.approx(94.0)
    assert snap["percent_source"] == "块数"
    assert snap["progress_text"] == "loading 47/50 blocks"


def test_encode_and_decode_do_not_fake_percent():
    """没有分母的阶段不许编百分比：宁可停住，也不能给一个靠不住的数。"""
    rt = _armed()
    rt._absorb(HUD_STEP)          # 先把 percent 顶到 99.2
    rt._absorb(HUD_ENCODE)
    snap = rt.snapshot()
    assert (snap["stage"], snap["stage_label"]) == ("encode", "编码参考帧")
    assert (snap["current"], snap["total"]) == (0, 0)
    assert snap["percent"] == pytest.approx(99.0, abs=0.1), "encode 阶段不该改百分比"
    assert snap["eta"] == ""
    rt._absorb(HUD_DECODE)
    snap = rt.snapshot()
    assert (snap["stage"], snap["stage_label"]) == ("decode", "解码成片")
    assert snap["progress_text"].endswith("解码成片")
    # 来源必须清掉：前端就是靠 percent_source 判「有没有可信分母」，
    # 留着上一阶段的「引擎估时」会让 4px 条一直画在 99% 实心上。
    assert snap["percent_source"] == ""


def test_done_is_the_segment_ledger():
    rt = _armed()
    rt._absorb(TELA_P1)           # 第一趟
    rt._absorb(TELA_P2)           # 第二趟（超分收尾都在第二趟上）
    rt._absorb(HUD_DONE)
    snap = rt.snapshot()
    assert snap["stage"] == "finish"
    assert (snap["current"], snap["total"]) == (1, 1)
    assert snap["percent"] == pytest.approx(100.0)
    assert snap["percent_source"] == "段账"
    assert snap["progress_text"] == "第 2 段 · 收尾 1/1"


def test_saved_marks_complete():
    rt = _armed()
    rt._absorb(HUD_SAVED)
    snap = rt.snapshot()
    assert snap["stage"] == "save"
    assert snap["percent"] == pytest.approx(100.0)
    assert snap["progress_text"] == "完成"


def test_noise_keeps_previous_progress():
    rt = _armed(progress_text="step 3/50")
    rt._absorb("这里是普通日志，没有进度信息")
    assert rt.snapshot()["progress_text"] == "step 3/50"


def test_single_pass_keeps_legacy_wording():
    """生图/文生视频只有一趟，文案保持原样：不许凭空冒出「第 1 段」。"""
    rt = _armed()
    rt._absorb("step 12/50 · encode ····· 3.2 s / ~13 s")
    assert rt.snapshot()["progress_text"].startswith("step 12/50")


# ---------------- HUD 行模板归一（刷屏根因）----------------

def test_templatize_folds_span_that_carries_spaces():
    """同一个 encode 行，点串一会儿在中间一会儿在左边、还夹空格，必须归同一个模板。

    不归一的话每一行都算「新行」，2 秒节流形同虚设，一次超分能刷出上百行重复日志。
    """
    a = runtime._templatize("encode · ············· 0.6 s")
    b = runtime._templatize("encode ············· · 2.8 s")
    c = runtime._templatize("encode ·············· 5.2 s")
    assert a == b == c == "encode #span # s"


def test_templatize_keeps_different_stages_apart():
    assert runtime._templatize(HUD_ENCODE) != runtime._templatize(HUD_DECODE)
    assert runtime._templatize(HUD_LOAD) != runtime._templatize(HUD_STEP)


def test_templatize_collapses_vram_rows():
    assert (runtime._templatize("vram 23.7 / 29.0 GiB · 50/50 res · ring idle")
            == runtime._templatize("vram 1.4 / 29.0 GiB · 30/30 res · ring idle"))


def test_templatize_keeps_compute_mode_apart():
    """dense 和 spark 是引擎两种执行模式，日志里要分开留档，别被模板抹平。"""
    assert (runtime._templatize("compute dense · 10.1 s/step · 284 TOPS")
            != runtime._templatize("compute spark 20% · 2.1 s/step · 1387 TOPS"))


# ---------------- 阶段起点时间戳（「已用 Ns」不能靠前端记）----------------

def test_stage_at_stamps_only_on_stage_change():
    """阶段起点由后端记：前端自己记的话，刷新页面「已用」就会从 0 重算。

    同一阶段里 HUD 反复刷同一行不能重置起点，否则「已用」永远停在 0s。
    """
    rt = _armed()
    rt._absorb(HUD_LOAD)                                  # 进「加载权重」
    first = rt.snapshot()["stage_at"]
    assert first > 0
    rt._absorb(HUD_LOAD)                                  # 同阶段继续刷
    assert rt.snapshot()["stage_at"] == first
    time.sleep(0.02)
    rt._absorb(HUD_DECODE)                                # 换阶段才重新打点
    assert rt.snapshot()["stage_at"] > first


# ---------------- 阶段不回退（进度条不能被迟到的计数行按回去）----------------

def test_late_step_after_decode_does_not_rewind_percent():
    """真机探针抓到的：解码成片那一拍又读到一条迟到的 `step 1/1`，
    条子从条纹（42% 定宽）被按回 1% 实心，看着像进度倒退。

    decode / save 之后的计数行一律不可信——只放行 encode，超分第二趟本来就是
    decode 之后再来一次 encode。
    """
    rt = _armed()
    rt._absorb(HUD_DECODE)
    after_decode = rt.snapshot()
    assert after_decode["stage"] == "decode"
    assert after_decode["percent_source"] == ""

    rt._absorb(HUD_STEP)                        # 迟到的计数行
    snap = rt.snapshot()
    assert snap["stage"] == "decode"            # 阶段不回退
    assert snap["percent_source"] == ""         # 仍是「没分母」，条子该走条纹
    assert snap["progress_text"] == "解码成片"


def test_step_still_works_after_second_encode():
    """第二趟 encode 之后的 step 必须照常生效，否则超分第二趟整个没进度。"""
    rt = _armed()
    rt._absorb(HUD_DECODE)
    rt._absorb(HUD_ENCODE)                      # 第二趟开始
    assert rt.snapshot()["stage"] == "encode"
    rt._absorb(HUD_STEP)
    snap = rt.snapshot()
    assert snap["stage"] == "denoise"
    assert snap["percent_source"] in ("步数", "引擎估时")
    assert snap["percent"] >= 1.0


def test_late_loading_after_decode_does_not_reopen_load_stage():
    rt = _armed()
    rt._absorb(HUD_DECODE)
    rt._absorb(HUD_LOAD)                        # 迟到的 loading 行
    snap = rt.snapshot()
    assert snap["stage"] == "decode"
    assert snap["percent_source"] == ""


