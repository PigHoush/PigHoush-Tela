"""单任务运行态：同一时刻只允许一个长任务，取消是“置标志 + 等它收尾”。"""

import os, re, subprocess, threading, time
import typing
from typing import Callable as Fn

from .paths import APP_LOG, LAST_RUN_LOG, ensure_dirs

STEP_RE = re.compile(r"step\s+(\d+)\s*/\s*(\d+)")
LOAD_RE = re.compile(r"loading\s+(\d+)\s*/\s*(\d+)")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# 引擎 HUD 的字符画块：不同终端/字体下引擎会选不同的块字符（░▒▓█ 或 ▀▄▌▐），两套都要剥
HUD_RE = re.compile(r"[░▒▓█▀▄▌▐■□▪▫]{2,}")
ELAPSED_RE = re.compile(r"(\d+(?:\.\d+)?)\s*s\s*/\s*~?\s*(\d+(?:\.\d+)?)\s*s")
STAGE_RE = re.compile(r"\b(encode|decode)\b")
# 把一行里的数字归一，用来判断「是不是同一类 HUD 行在重复刷新」
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
# 进度条那串点（encode ····· 3.2 s）长度每次都变，归一模板时一起压掉
SPAN_RE = re.compile(r"[·•‥.\-=_]{2,}")


EXIT_UNKNOWN = -1


def _output_target(argv: list[str]) -> tuple[str, bool]:
    """从 argv 里取 -o 指向的产物路径，并记下它跑之前是否已经存在。

    存在说明这个名字是复用（用户的老文件），取消时不能顺手删掉。
    """
    for i, arg in enumerate(argv):
        if arg in ("-o", "--out", "--output") and i + 1 < len(argv):
            path = str(argv[i + 1] or "")
            return path, bool(path) and os.path.exists(path)
    return "", False


def _drop_partial(path: str) -> str:
    """清掉手动取消留下的半截产物（引擎被 terminate 时可能只写进了文件头）。

    返回删掉的文件名；没删就返回空串。正常失败不走这里，产物留给用户自查。
    """
    if not path:
        return ""
    try:
        if os.path.isfile(path):
            os.remove(path)
            return os.path.basename(path)
    except OSError:
        return ""
    return ""


def _hud_status(plain: str) -> str:
    """HUD 状态行 → 纯文本胶囊：去块字符尾巴、压空格、截 90 字。

    原始长这样（已去 ANSI）：
    ░▒▓█ loading    ▓▒░·····················   4/50 blocks · 1.5 s / ~18 s · minimax-h3-image-int4.safetensors
    """
    text = plain.replace("\u2580", "")
    text = re.sub(r"\s{2,}", " ", text).strip()
    text = text.strip("·| ")
    return text[:90]


def _child_env() -> dict[str, str] | None:
    """把设置里的回退模型目录交给引擎（COMFYUI_MODELS 只当只读回退，不覆盖主目录）。"""
    try:
        from . import settings
        roots = [str(x).strip() for x in (settings.load().extra_model_roots or [])
                 if str(x).strip()]
    except Exception:  # noqa: BLE001
        return None
    for root in roots:
        if os.path.isdir(root):
            env = dict(os.environ)
            env["COMFYUI_MODELS"] = root
            return env
    return None


class Busy(RuntimeError):
    def __init__(self, label: str, progress: str):
        super().__init__(f"当前任务：{label} {progress}".strip())
        self.title = label
        self.progress = progress


class Runtime:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()
        self._subscribers: list[Fn[[dict[str, typing.Any]], None]] = []
        self._state: dict[str, typing.Any] = self._blank()

    def _blank(self) -> dict[str, typing.Any]:
        """跑之前的空态；只在内存里摆着，不落盘。"""
        payload: dict[str, typing.Any] = {
            "running": False,
            "task_type": "",
            "title": "",
            "progress_text": "",
            "last_error": "",
            "last_result": None,
            "cancelled": False,
            "dropped": "",
            "started_at": 0.0,
            "elapsed": 0.0,
        }
        return payload

    # --- 读 ---
    def snapshot(self) -> dict[str, typing.Any]:
        with self._guard:
            snap = dict(self._state)
        if snap["running"] and snap["started_at"]:
            snap["elapsed"] = round(time.time() - snap["started_at"], 1)
        return snap

    # --- 订阅（日志流用）---
    def subscribe(self, fn: Fn[[dict[str, typing.Any]], None]) -> Fn[[], None]:
        self._subscribers.append(fn)

        def drop() -> None:
            try:
                self._subscribers.remove(fn)
            except ValueError as _bad:
                pass

        return drop

    def _emit(self, event: dict[str, typing.Any]) -> None:
        for fn in list(self._subscribers):
            try:
                fn(event)
            except Exception as _fault:
                pass

    # --- 写 ---
    def mark_result(self, extra: dict[str, typing.Any]) -> None:
        """跑完之后补全产物信息（kind/name/url），页面靠它自动切到成片。"""
        if not extra:
            return
        with self._guard:
            base = dict(self._state.get("last_result") or {})
            base.update(extra)
            self._state["last_result"] = base

    def start(
        self,
        job_type: str,
        caption: str,
        argv: list[str],
        cwd: str | None = None,
        on_done: Fn[[dict[str, typing.Any]], None] | None = None,
    ):
        with self._guard:
            if self._state["running"]:
                raise Busy(self._state["title"], self._state["progress_text"])
            self._cancel.clear()
            self._state = self._blank()
            self._state.update({"running": True, "task_type": job_type, "title": caption,
                                "progress_text": "启动中…", "started_at": time.time()})
        ensure_dirs()
        threading.Thread(target=self._run, args=(job_type, caption, argv, cwd, on_done), daemon=True).start()

    def _run(self, job_type: str, caption: str, argv: list[str], cwd: str | None,
             on_done: Fn[[dict[str, typing.Any]], None] | None) -> None:
        log_handle = LAST_RUN_LOG.open("w", encoding="utf-8", errors="replace")
        log_handle.write(f"=== {caption} · {time.strftime('%Y-%m-%dT%H:%M:%S')} ===\n[CMD] {' '.join(argv)}\n")
        log_handle.flush()
        out_path = ""
        out_target, out_existed = _output_target(argv)
        try:
            rc, out_path = self._spawn(argv, cwd, log_handle)
        except Exception as err:
            rc = EXIT_UNKNOWN
            with self._guard:
                self._state["last_error"] = f"启动失败：{err}"
        # 收尾：关日志、松句柄；成功与失败都走到这里
        log_handle.close()
        with self._guard:          # 与 cancel() 的读取用同一把锁，别在锁外改 _proc
            self._proc = None

        canceled = self._cancel.is_set()
        # 手动取消：引擎被 terminate 时 -o 那个文件可能已经写出了文件头，
        # 留着就是一个打不开的半截产物。只清这一条路径，正常失败的文件不动。
        dropped = ""
        if canceled and not out_existed:
            dropped = _drop_partial(out_target)
        with self._guard:
            self._state["running"] = False
            self._state["elapsed"] = round(time.time() - self._state["started_at"], 1)
            if canceled:
                self._state["cancelled"] = True
                self._state["dropped"] = dropped
                self._state["last_error"] = ""
                self._state["progress_text"] = ("任务已手动取消（已清掉半截产物）" if dropped
                                                else "任务已手动取消")
            elif rc == 0:
                self._state["progress_text"] = "完成"
                self._state["last_result"] = {"output": out_path or "", "rc": rc}
                self._state["last_error"] = ""
            else:
                self._state["last_error"] = f"引擎退出码 {rc}，详情见日志"
                self._state["progress_text"] = "任务未完成"
            final = dict(self._state)
        # 先让回调补全产物信息（kind/name/url），再把完整结果推给页面
        if on_done:
            try:
                on_done(final)
            except Exception as _fault:
                pass
        with self._guard:
            # on_done 期间若有新任务起飞，_state 已被 start() 重置成新任务的空态；
            # 这时不能拿它当这一轮的完成态推出去，仍发本轮自己那份快照。
            if self._state.get("started_at") == final.get("started_at"):
                final = dict(self._state)
        self._emit({"type": "task", "task": final})

    def _spawn(self, argv: list[str], cwd: str | None, log_handle: typing.Any) -> tuple[int, str]:
        """起一次引擎进程：输出进日志、解析进度，返回 (退出码, 产物路径)。"""
        out_path = ""
        self._proc = subprocess.Popen(
            argv, cwd=cwd, env=_child_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        assert self._proc.stdout is not None
        # HUD 是「5 行一组轮着刷」：tela / encode / vram / compute / →产物，
        # 同一类行要隔 5 行才回来一次，所以节流必须按「每类各记一笔」，
        # 只跟上一行比永远比不上。
        seen_at: dict[str, float] = {}
        # 实时预览：引擎用 \r 重绘当前行、\n 换行，所以一个 \n 行里可能塞着
        # 「状态行 \r 像素行」。实测（生图 6 步一次跑完）：一帧 = 连续 15 行 × 每行 30 格，
        # 每格严格是 \x1b[38;2;r;g;b(上半像素) + \x1b[48;2;r;g;b(下半像素) + ▀。
        hud_rows: list[str] = []
        hud_last_emit = 0.0

        def _flush_hud(force: bool = False) -> None:
            """凑满一帧就把整帧原样推给页面（保留 ANSI），按 80ms 节流别淹掉 SSE。"""
            nonlocal hud_rows, hud_last_emit
            if not hud_rows:
                return
            rows, hud_rows = hud_rows, []
            now = time.monotonic()
            if not force and now - hud_last_emit < 0.08:
                return
            hud_last_emit = now
            self._emit({"type": "log", "hud_lines": rows})

        # 新任务一律先把上一轮的预览清掉（刷新页面后也能自己清干净）
        self._emit({"type": "log", "clear_hud": True})
        for line in self._proc.stdout:
            # 先把这一行里的 \r 段按「像素行 / 状态行」分流；像素行攒成帧再发
            for seg in line.rstrip("\n").split("\r"):
                if "\u2580" in seg:
                    hud_rows.append(seg)
                    if len(hud_rows) >= 64:  # 兜底：真有分隔符缺失也不至于无限攒
                        _flush_hud()
                    continue
                if not seg:
                    continue
                _flush_hud()
                plain = ANSI_RE.sub("", seg)
                if any(c in plain for c in "░▒▓█"):
                    status = _hud_status(plain)
                    if status:
                        self._emit({"type": "log", "hud_status": status})
            clean = ANSI_RE.sub("", line.rstrip())
            # 剥掉 HUD 字符画与它顶出来的连续空格：日志只留「loading 5/50 blocks · 1.4 s」这种人话
            clean = re.sub(r"\s{2,}", " ", HUD_RE.sub(" ", clean)).strip()
            if not clean:
                continue
            # 进度照常解析（前端进度条要它），但同一类 HUD 行每 2 秒才落一次日志：
            # HUD 每秒重画好几行、只变数字，全写进去就是几千行噪音
            self._absorb(clean)
            tmpl = re.sub(r"\s{2,}", " ", SPAN_RE.sub(" ", NUM_RE.sub("#", clean))).strip()
            now = time.monotonic()
            if now - seen_at.get(tmpl, 0.0) < 2.0:
                continue
            seen_at[tmpl] = now
            log_handle.write(clean + "\n")
            log_handle.flush()
            self._emit({"type": "log", "line": clean})
            m = re.search(r"→\s+(\S+\.(?:mp4|png|jpg|webm))", clean)
            if m:
                out_path = m.group(1)
        _flush_hud(force=True)  # 收尾那一帧别被节流吃掉
        return self._proc.wait(), out_path

    def _absorb(self, line: str) -> None:
        text = ""
        m = STEP_RE.search(line)
        if m:
            text = f"step {m.group(1)}/{m.group(2)}"
            # 引擎 HUD 同时给「已用 x s / 估 ~y s」，抓出来让用户知道还要多久
            e = ELAPSED_RE.search(line)
            if e:
                text += f" · 已用 {float(e.group(1)):g}s / 估 {float(e.group(2)):g}s"
        else:
            m = LOAD_RE.search(line)
            if m:
                text = f"loading {m.group(1)}/{m.group(2)} blocks"
            else:
                s = STAGE_RE.search(line)
                if s:
                    text = "编码参考帧" if s.group(1) == "encode" else "解码成片"
        if text != "":
            with self._guard:
                self._state["progress_text"] = text

    def cancel(self) -> bool:
        with self._guard:
            handle = self._proc
            running = self._state["running"]
        self._cancel.set()
        if handle and handle.poll() is None:
            try:
                handle.terminate()
            except Exception as _fault:
                pass
        return running


