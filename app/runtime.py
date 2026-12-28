"""单任务运行态：同一时刻只允许一个长任务，取消是“置标志 + 等它收尾”。"""

import os, re, subprocess, threading, time
import typing
from typing import Callable as Fn

from .paths import LAST_RUN_LOG, ensure_dirs

STEP_RE = re.compile(r"step\s+(\d+)\s*/\s*(\d+)")
LOAD_RE = re.compile(r"loading\s+(\d+)\s*/\s*(\d+)")
# 引擎每开一趟就重画这行：`tela 0.29 MP · 362f · RTX 4080 SUPER (sm_89) · W8A8`。
# 超分固定两趟（0.29 MP 低清 DiT → 1.17 MP 高清 pass），段号只能靠它数，
# 否则用户在底部看到的就是「编码参考帧 / 解码成片」来回横跳、不知道跑到第几趟。
SEG_RE = re.compile(r"\btela\s+([\d.]+)\s+MP\s+·\s+(\d+)\s*f\s+·\s+.+?\s+·\s+([A-Za-z0-9_]+)\s*$")
# 引擎收尾自报的段内总账：`done 1/1 11.2 s`
DONE_RE = re.compile(r"\bdone\s+(\d+)\s*/\s*(\d+)")
# 阶段钟表。带秒数的才认；`enc 5.2 s`（产物行里的缩写）不算，别把三种阶段混成一种。
# 点串是可选的：`decode 37.6 s` 引擎就不带点串，`encode ··· 0.6 s` 才带。
DECODE_RE = re.compile(r"\bdecode\s+·?[·\s]*(\d+(?:\.\d+)?)\s*s\b")
ENCODE_RE = re.compile(r"\bencode\s+·?[·\s]*(\d+(?:\.\d+)?)\s*s\b")
# 引擎「卸权重」有两条语义完全不同的日志，共用一个 \bdeloaded\b 会张冠李戴：
#   `deloaded base generator` —— 卸底模给超分腾显存，超分这才刚要开始（前置动作）
#   `upscaler deloaded` / `deloaded upscaler` —— 超分跑完卸超分权重（真收尾）
# 用过宽的 \bdeloaded\b 会把前者判成后者，横幅就全程挂着「卸载超分权重」。
BASE_DELOAD_RE = re.compile(r"deloaded[^\n]*\bbase\s+(?:generator|model)", re.I)
UPSCALER_DELOAD_RE = re.compile(r"\bupscal(?:er|e)?\b[^\n]*\bdeloaded|deloaded[^\n]*\bupscal(?:er|e)?\b", re.I)
# 引擎最后落盘的收尾行：`saved D:\...\up2x_xxx.mp4`
SAVED_RE = re.compile(r"\bsaved\s+\S+")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# 引擎 HUD 的字符画块：不同终端/字体下引擎会选不同的块字符（░▒▓█ 或 ▀▄▌▐），两套都要剥
HUD_RE = re.compile(r"[░▒▓█▀▄▌▐■□▪▫]{2,}")
ELAPSED_RE = re.compile(r"(\d+(?:\.\d+)?)\s*s\s*/\s*~?\s*(\d+(?:\.\d+)?)\s*s")
# 到了这些阶段之后，HUD 重绘里迟到的计数行（`step i/n` / `loading i/n blocks`）就不可信了：
# 照它更新会把已经转条纹的条子按回 1% 实心，用户看到的就是进度倒退。
# encode 不在名单里——超分第二趟本来就是 decode 之后再来一次 encode。
LATE_COUNT_BLOCK_STAGES = ("decode", "save", "unload", "finish")
# 把一行里的数字归一，用来判断「是不是同一类 HUD 行在重复刷新」
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
# 进度条那串点（encode ····· 3.2 s）长度每次都变，中间还会夹空格（· ········），
# 只认连续点会把同一条行当新行，刷起来能写满整份日志，所以点串里夹的空格也一起吞掉
SPAN_RE = re.compile(r"(?:[·•‥.\-=_]\s*){2,}")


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


_EXIT_REASON_RE = re.compile(r"(?i)\b(error|invalid|failed|exception|must\s+be\s+positive|no\s+such|cannot|unable|denied)\b")


def _exit_reason(rc: int) -> str:
    """从引擎日志尾巴挑一条人读得懂的原因，挑不到就退回退出码。

    引擎崩的时候最后一行往往就是一句话病因（`checked_rgb_bytes: dimensions
    must be positive` 这种），只写进日志文件太浪费——用户看到「退出码 1」
    分不清是自己设置错了、还是引擎坏了。
    """
    try:
        with LAST_RUN_LOG.open("r", encoding="utf-8", errors="replace") as fh:
            lines = [ln.strip() for ln in fh.read().splitlines() if ln.strip()]
    except OSError:
        return f"引擎退出码 {rc}，详情见日志"
    skip = ("→", "loading", "step ", "[tela:perf]", "plan ", "stages ", "cache ", "model ", "schedule ")
    hit = ""
    for ln in reversed(lines[-40:]):
        if ln.startswith(skip):
            continue
        if _EXIT_REASON_RE.search(ln):
            hit = ln
            break
    if not hit:
        for ln in reversed(lines[-6:]):
            if not ln.startswith(skip):
                hit = ln
                break
    if not hit:
        return f"引擎退出码 {rc}，详情见日志"
    if len(hit) > 300:
        hit = hit[:297] + "…"
    return f"引擎退出码 {rc}：{hit}"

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


def _seg_prefix(state: dict[str, typing.Any]) -> str:
    """进度文案要不要挂段号。

    只有真跑到第二趟才挂：单趟任务（生图、文生视频）永远是第 1 段，
    给它们也标「第 1 段」只会让人以为后面还有一趟。
    """
    seg = int(state.get("segment") or 0)
    return f"第 {seg} 段 · " if seg > 1 else ""


def _stage(state: dict[str, typing.Any], stage: str, label: str) -> None:
    """切阶段的唯一入口：顺手打一个起点时间。

    `stage_at` 是给前端算「已用 Ns」用的（encode / decode 这类没分母的阶段）。
    时间戳必须由后端记：只在前端记的话，刷新页面就会从 0 重算，
    明明已经跑了 20 秒，条子却写着「已用 0s」。
    """
    if state.get("stage") != stage:
        state["stage_at"] = time.time()
    state["stage"] = stage
    state["stage_label"] = label


def _fmt_left(seconds: float) -> str:
    """引擎自估的剩余时间。它估到 0 之后还会再跑一会儿，
    写「剩约 0s」会让人以为卡死，所以一秒以下一律说「剩 <1s」。"""
    return "剩 <1s" if seconds < 1 else f"剩约 {seconds:.0f}s"


def _templatize(clean: str) -> str:
    """把一行压成「同类行模板」，用来判断是不是同一行在反复刷新。

    HUD 的进度点串每次长度不同（`···········` / `· ···········`），
    先吞点串再归一数字，同一类行才会落到同一个键上、节流才真的生效。
    """
    text = SPAN_RE.sub(" #span ", clean)
    text = NUM_RE.sub("#", text)
    return re.sub(r"\s{2,}", " ", text).strip()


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
            # 结构化进度：底部细进度条与「第几段」胶囊都读这几项，
            # 不再靠前端去猜 progress_text 里那句中文是什么意思
            "stage": "",             # start / load / encode / denoise / decode / save / unload / finish
            "stage_label": "",       # 上面这些的中文名，前端直接显示
            "segment": 0,            # 第几趟（超分两趟，生图/生视频恒为 1）
            "segment_mp": "",        # 这一趟的像素量（0.29 MP / 1.17 MP），引擎自己报的
            "current": 0,            # 阶段内已完成
            "total": 0,              # 阶段内总数（0 表示这一阶段没有可信分母）
            "percent": 0.0,          # 0–100，含义看 percent_source
            "percent_source": "",    # 步数 / 块数 / 引擎估时 / 段账 / 完成
            "eta": "",               # 引擎自估剩余，形如「剩约 3s」；没有就空
            "stage_at": 0.0,         # 当前阶段的起点（epoch 秒），前端据此算「已用 Ns」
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
        # 起飞这一拍就把快照广播出去：不管任务是从页面按钮、命令行、还是队列 worker 起的，
        # 已经打开的页面都能立刻接上横幅与进度（#22 的第二条根因——别处提交的任务要等跑完才知道）
        self._emit({"type": "task", "task": self.snapshot()})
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
                self._state["last_error"] = _exit_reason(rc)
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
            tmpl = _templatize(clean)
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
        """把引擎 HUD 的一行翻成结构化进度（阶段 / 段号 / 计数 / 百分比 / 引擎自估剩余）。

        HUD 是 5 行一组轮着刷（tela / encode|loading / vram / compute / →产物），
        同一时刻只有一行带真进度，所以这里逐行判、命中就整体覆盖，不攒状态机。

        两条约定：
        - 段号只由 `tela x MP` 那行推进（超分两趟，像素量一变就是新一趟），
          同时把这一趟的计数清零，否则上一趟的 50/50 blocks 会漏到下一趟去。
        - `percent` 只在有可信分母时更新（步数 / 块数 / 引擎自估 / 段账），
          encode、decode 这种没有分母的阶段保持原值，前端用「不确定」样式，
          不做假进度——宁可停住也不给一个编出来的百分比。
        """
        with self._guard:
            state = self._state
            prefix = _seg_prefix(state)
            eta_pair = ELAPSED_RE.search(line)

            seg = SEG_RE.search(line)
            if seg:
                mp = seg.group(1)
                if mp == (state.get("segment_mp") or ""):
                    # 这行是 HUD 的固定一格，每帧都重画一次；像素量没变就还是同一趟，
                    # 不推进段号，否则一次 50 秒的超分能被它数成 291 段。
                    return
                state["segment"] = int(state.get("segment") or 0) + 1
                state["segment_mp"] = mp
                _stage(state, "start", "启动")
                state.update({"current": 0, "total": 0, "percent": 0.0,
                              "percent_source": "", "eta": ""})
                state["progress_text"] = f"第 {state['segment']} 段 · {mp} MP · 启动"
                return

            done = DONE_RE.search(line)
            if done:
                cur, total = int(done.group(1)), int(done.group(2))
                percent = round(cur / total * 100, 1) if total else 0.0
                _stage(state, "finish", "收尾")
                state.update({"current": cur, "total": total, "percent": percent,
                              "percent_source": "段账", "eta": ""})
                state["progress_text"] = _seg_prefix(state) + f"收尾 {cur}/{total}"
                return

            step = STEP_RE.search(line)
            if step:
                if state.get("stage") in LATE_COUNT_BLOCK_STAGES:
                    return
                cur, total = int(step.group(1)), int(step.group(2))
                # `step 12/50` 是「正在做第 12 步」，不是「已经做完 12 步」：
                # 用 (cur-1)/total，最后一步停在 98%，收尾再由段账 / 落盘顶到 100。
                # 起步至少给 1%：超分 DiT 只有 1 步，0% 会让细进度条看着像没动。
                percent = max(round((cur - 1) / total * 100, 1), 1.0) if total else 0.0
                source = "步数"
                eta_text = ""
                eta_left = ""
                if eta_pair:
                    used, guess = float(eta_pair.group(1)), float(eta_pair.group(2))
                    eta_text = f" · 已用 {used:g}s / 估 {guess:g}s"
                    eta_left = _fmt_left(max(guess - used, 0))
                    if guess > 0:
                        # 引擎自己也在估偏，这只是它给的时间进度，别当总进度用
                        percent = round(min(used / guess, 0.99) * 100, 1)
                        source = "引擎估时"
                _stage(state, "denoise", "去噪")
                state.update({"current": cur, "total": total, "percent": percent,
                              "percent_source": source, "eta": eta_left})
                state["progress_text"] = prefix + f"step {cur}/{total}" + eta_text
                return

            load = LOAD_RE.search(line)
            if load:
                if state.get("stage") in LATE_COUNT_BLOCK_STAGES:
                    return
                cur, total = int(load.group(1)), int(load.group(2))
                _stage(state, "load", "加载权重")
                state.update({"current": cur, "total": total,
                              "percent": round(cur / total * 100, 1) if total else 0.0,
                              "percent_source": "块数",
                              "eta": (_fmt_left(max(float(eta_pair.group(2)) - float(eta_pair.group(1)), 0))
                                      if eta_pair else "")})
                state["progress_text"] = prefix + f"loading {cur}/{total} blocks"
                return

            dec = DECODE_RE.search(line)
            if dec:
                # percent 保留原值给别处参考，但来源必须清掉：这个阶段引擎没给分母，
                # 前端要靠 percent_source 判「有没有可信分母」，不清就会一直画实心条。
                _stage(state, "decode", "解码成片")
                state.update({"current": 0, "total": 0, "eta": "", "percent_source": ""})
                state["progress_text"] = prefix + "解码成片"
                return

            enc = ENCODE_RE.search(line)
            if enc:
                _stage(state, "encode", "编码参考帧")
                state.update({"current": 0, "total": 0, "eta": "", "percent_source": ""})
                state["progress_text"] = prefix + "编码参考帧"
                return

            if SAVED_RE.search(line):
                _stage(state, "save", "写盘")
                state.update({"percent": 100.0, "percent_source": "完成", "eta": ""})
                state["progress_text"] = "完成"
                return

            if BASE_DELOAD_RE.search(line):
                # 卸底模是超分开始前的腾显存动作，不是收尾。percent 必须归零：
                # 上一阶段的 100% 留在这里，超分阶段就一直是满格，看着像已经跑完（#22 第三条）
                _stage(state, "unload_base", "卸载底模·进入超分")
                state.update({"eta": "", "percent": 0.0, "percent_source": ""})
                state["progress_text"] = prefix + "卸载底模，准备超分"
                return

            if UPSCALER_DELOAD_RE.search(line):
                _stage(state, "unload", "卸载超分权重")
                state.update({"eta": "", "percent": 0.0, "percent_source": ""})
                state["progress_text"] = prefix + "卸载超分权重"
                return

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


