"""取消收尾与进度解析：用假 `_spawn` 跑真实的 `Runtime._run`，不启引擎、不占显存。

关键约定（踩过坑才定下来的）：
- 只清**手动取消**那一条路径；引擎自己失败留下的产物要留给用户自查。
- 跑之前就存在的同名文件不许删（那是用户的老文件）。
- 取消后不进失败分支：`last_error` 空、`last_result` 为 None，历史里也不留空壳。
"""

import time

import pytest

from app import runtime


def _armed(**state):
    """造一个「正在跑」的运行态，避免 `start()` 起真线程。"""
    rt = runtime.Runtime()
    rt._state = rt._blank()
    rt._state.update({"running": True, "task_type": "image", "title": "测试任务",
                      "started_at": time.time()})
    rt._state.update(state)
    return rt


@pytest.fixture(autouse=True)
def _isolated_run_log(monkeypatch, tmp_path):
    """`_run` 会写 logs/last-run.log；测试里换到临时目录，仓库和用户日志都不碰。"""
    monkeypatch.setattr(runtime, "LAST_RUN_LOG", tmp_path / "last-run.log")


# ---------------- argv 里找产物路径 ----------------

@pytest.mark.parametrize("argv", [["-o", "a.png"], ["--out", "a.png"], ["--output", "a.png"]])
def test_output_target_reads_all_three_flags(argv):
    assert runtime._output_target(argv)[0] == "a.png"


@pytest.mark.parametrize("argv", [[], ["-o"], ["--input", "x.png"], ["--output"]])
def test_output_target_returns_empty_when_absent(argv):
    assert runtime._output_target(argv) == ("", False)


def test_output_target_flags_preexisting_file(tmp_path):
    old = tmp_path / "old.png"
    old.write_bytes(b"old")
    assert runtime._output_target(["-o", str(old)])[1] is True
    assert runtime._output_target(["-o", str(tmp_path / "new.png")])[1] is False


# ---------------- 删半截产物 ----------------

def test_drop_partial_removes_file_and_reports_name(tmp_path):
    half = tmp_path / "half.png"
    half.write_bytes(b"\x89PNG half")
    assert runtime._drop_partial(str(half)) == "half.png"
    assert not half.exists()


def test_drop_partial_is_quiet_when_nothing_to_drop(tmp_path):
    assert runtime._drop_partial("") == ""
    assert runtime._drop_partial(str(tmp_path / "ghost.png")) == ""
    # 目录不归它管
    assert runtime._drop_partial(str(tmp_path)) == ""


# ---------------- _run 的四种收尾 ----------------

def test_cancel_drops_partial_output(tmp_path):
    rt = _armed()
    out = tmp_path / "half.png"
    seen = {}

    def fake_spawn(argv, cwd, log_handle):
        out.write_bytes(b"\x89PNG\r\n\x1a\nheader-only")
        rt._cancel.set()                     # 模拟跑到一半用户点了取消
        return 0, str(out)

    rt._spawn = fake_spawn
    rt._run("image", "测试任务", ["-o", str(out)], None, lambda final: seen.update(final))

    snap = rt.snapshot()
    assert not out.exists(), "手动取消必须把半截产物删掉"
    assert snap["cancelled"] is True
    assert snap["dropped"] == "half.png"
    assert snap["last_error"] == ""
    assert snap["last_result"] is None
    assert "任务已手动取消" in snap["progress_text"]
    assert seen.get("cancelled") is True, "on_done 回调也要看到取消态"


def test_cancel_keeps_file_that_existed_before(tmp_path):
    rt = _armed()
    out = tmp_path / "user_old.png"
    out.write_bytes(b"user file")

    def fake_spawn(argv, cwd, log_handle):
        out.write_bytes(b"engine overwrote")
        rt._cancel.set()
        return 0, str(out)

    rt._spawn = fake_spawn
    rt._run("image", "测试任务", ["-o", str(out)], None, None)

    snap = rt.snapshot()
    assert out.exists(), "跑之前就存在的同名文件不许删"
    assert snap["dropped"] == ""
    assert snap["progress_text"] == "任务已手动取消"


def test_success_keeps_output_and_marks_done(tmp_path):
    rt = _armed()
    out = tmp_path / "ok.png"

    def fake_spawn(argv, cwd, log_handle):
        out.write_bytes(b"good frame")
        return 0, str(out)

    rt._spawn = fake_spawn
    rt._run("image", "测试任务", ["-o", str(out)], None, None)

    snap = rt.snapshot()
    assert out.exists()
    assert snap["cancelled"] is False
    assert snap["progress_text"] == "完成"
    assert snap["last_result"]["output"] == str(out)


def test_failure_keeps_output_for_user(tmp_path):
    rt = _armed()
    out = tmp_path / "broken.png"

    def fake_spawn(argv, cwd, log_handle):
        out.write_bytes(b"broken")
        return 3, str(out)

    rt._spawn = fake_spawn
    rt._run("image", "测试任务", ["-o", str(out)], None, None)

    snap = rt.snapshot()
    assert out.exists(), "引擎自己失败时产物要留着给用户自查"
    assert snap["cancelled"] is False
    assert snap["dropped"] == ""
    assert "3" in snap["last_error"]
    assert snap["progress_text"] == "任务未完成"


def test_busy_is_raised_while_a_task_runs():
    rt = _armed(title="正在跑的活", progress_text="step 1/50")
    rt._state["running"] = True
    with pytest.raises(runtime.Busy):
        rt.start("image", "第二个任务", ["-o", "x.png"])


# ---------------- 进度解析 ----------------

def test_absorb_reads_step_and_eta():
    rt = _armed()
    rt._absorb("step 12/50 · encode ····· 3.2 s / ~13 s")
    assert rt.snapshot()["progress_text"].startswith("step 12/50")


def test_absorb_reads_loading_blocks():
    rt = _armed()
    rt._absorb("loading 5/50 blocks")
    assert rt.snapshot()["progress_text"] == "loading 5/50 blocks"


@pytest.mark.parametrize("line,expect", [("encode ····· 0.6 s", "编码参考帧"),
                                         ("decode 37.6 s", "解码成片")])
def test_absorb_maps_encode_decode_stage(line, expect):
    """只认带秒数的钟表行（`enc 5.2 s` 那种产物行缩写不算），产品语义不变。"""
    rt = _armed()
    rt._absorb(line)
    assert rt.snapshot()["progress_text"] == expect


def test_absorb_leaves_progress_untouched_for_noise():
    rt = _armed(progress_text="step 3/50")
    rt._absorb("这里是普通日志，没有进度信息")
    assert rt.snapshot()["progress_text"] == "step 3/50"


# ---------------- HUD 状态行 ----------------

def test_hud_status_collapses_spaces_and_truncates():
    raw = "░▒▓█ loading ███▓▒░      12/50 blocks · 3.0 s / ~13 s · model-name.safetensors"
    got = runtime._hud_status(raw)
    assert "  " not in got
    assert "12/50 blocks" in got
    assert not got.endswith("·")
    assert len(got) <= 90


def test_hud_status_strips_half_block_tail():
    assert runtime._hud_status("▀▀▀▀") == ""