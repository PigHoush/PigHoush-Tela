"""系统资源读数：给顶栏监控条用的 CPU / 内存 / 页面文件 / 本进程占用 / GPU。

只读、无副作用；任何一项取不到就返回 None，前端显示「—」，不编数字。
GPU 走 nvidia-smi（1 秒内复用上一次结果，避免每秒起进程）。
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import threading
import time
import typing

WINDOWS = os.name == "nt"
MB = 1024 * 1024

_MEM_LAYOUT = (
    "dwLength u4 dwMemoryLoad u4 ullTotalPhys u8 ullAvailPhys u8 "
    "ullTotalPageFile u8 ullAvailPageFile u8 ullTotalVirtual u8 "
    "ullAvailVirtual u8 ullAvailExtendedVirtual u8"
)

_PROC_LAYOUT = (
    "cb u4 PageFaultCount u4 PeakWorkingSetSize u8 WorkingSetSize u8 "
    "QuotaPeakPagedPoolUsage u8 QuotaPagedPoolUsage u8 "
    "QuotaPeakNonPagedPoolUsage u8 QuotaNonPagedPoolUsage u8 "
    "PagefileUsage u8 PeakPagefileUsage u8"
)


def _struct(name: str, layout: str) -> typing.Any:
    spec = list(zip(layout.split()[0::2], layout.split()[1::2]))
    return type(name, (ctypes.Structure,), {
        "_fields_": [(k, ctypes.c_ulong if w == "u4" else ctypes.c_ulonglong)
                     for k, w in spec]})


_MEM_STATUS = _struct("MemoryStatusEx", _MEM_LAYOUT)
_PROC_MEM = _struct("ProcessMemoryCounters", _PROC_LAYOUT)

# CPU 占用按两次采样的差值算，进程级的累计计数器即可
_last_cpu: dict[str, typing.Any] = {}
_cpu_lock = threading.Lock()


def _read_times() -> tuple[int, int, int] | None:
    if not WINDOWS:
        return None
    idle = ctypes.c_ulonglong(0)
    kern = ctypes.c_ulonglong(0)
    user = ctypes.c_ulonglong(0)
    # GetSystemTimes 收 FILETIME*，用 64 位整数承接等价
    ok = ctypes.windll.kernel32.GetSystemTimes(  # type: ignore[attr-defined]
        ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
    if not ok:
        return None
    return idle.value, kern.value, user.value


def cpu_percent() -> float | None:
    """两次调用之间的整机 CPU 占用；首次调用没有基准，返回 None。"""
    if not WINDOWS:
        return None
    now = _read_times()
    if now is None:
        return None
    total_now = now[0] + now[1] + now[2]
    with _cpu_lock:
        prev = _last_cpu.get("pair")
        _last_cpu["pair"] = (now[0], total_now)
    if not prev:
        return None
    prev_idle, prev_total = prev
    d_total = total_now - prev_total
    if d_total <= 0:
        return None
    busy = 1.0 - max(0.0, now[0] - prev_idle) / d_total
    return round(max(0.0, min(1.0, busy)) * 100, 1)


def memory() -> dict[str, typing.Any]:
    """物理内存与页面文件（MB）。"""
    if not WINDOWS:
        return {}
    box = _MEM_STATUS()
    box.dwLength = ctypes.sizeof(_MEM_STATUS)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(box)):  # type: ignore[attr-defined]
        return {}
    return {
        "mem_used": round((box.ullTotalPhys - box.ullAvailPhys) / MB),
        "mem_total": round(box.ullTotalPhys / MB),
        "swap_used": round((box.ullTotalPageFile - box.ullAvailPageFile) / MB),
        "swap_total": round(box.ullTotalPageFile / MB),
    }


def proc_ram_mb() -> int | None:
    """本进程工作集（MB）。"""
    if not WINDOWS:
        return None
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ps = ctypes.WinDLL("psapi", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    ps.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,
                                        ctypes.POINTER(_PROC_MEM),
                                        wintypes.DWORD]
    ps.GetProcessMemoryInfo.restype = wintypes.BOOL
    box = _PROC_MEM()
    box.cb = ctypes.sizeof(_PROC_MEM)
    if not ps.GetProcessMemoryInfo(k32.GetCurrentProcess(),
                                   ctypes.byref(box), box.cb):
        return None
    return round(box.WorkingSetSize / MB)


_gpu_cache: dict[str, typing.Any] = {"at": 0.0, "data": {}}
_gpu_lock = threading.Lock()
_GPU_FIELDS = "utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,name"


def _gpu_raw(gpu_index: int) -> dict[str, typing.Any]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    try:
        raw = subprocess.run(
            [exe, "-i", str(gpu_index), "--query-gpu=" + _GPU_FIELDS,
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
    except Exception:
        return {}
    parts = [p.strip() for p in raw.splitlines()[0].split(",")] if raw else []
    if len(parts) < 6:
        return {}

    def num(v: str) -> float | None:
        try:
            return float(v)
        except ValueError:
            return None  # [N/A] 之类

    return {
        "gpu_util": num(parts[0]),
        "vram_used": num(parts[1]),
        "vram_total": num(parts[2]),
        "gpu_temp": num(parts[3]),
        "gpu_power": num(parts[4]),
        "gpu_name": parts[5],
    }


def gpu(gpu_index: int = 0, ttl: float = 1.0) -> dict[str, typing.Any]:
    """GPU 读数，ttl 秒内复用缓存。"""
    with _gpu_lock:
        if time.time() - float(_gpu_cache.get("at") or 0) < ttl and _gpu_cache.get("data"):
            return dict(_gpu_cache["data"])
        data = _gpu_raw(gpu_index)
        _gpu_cache["data"] = data
        _gpu_cache["at"] = time.time()
        return dict(data)


def snapshot(gpu_index: int = 0) -> dict[str, typing.Any]:
    """监控条一次性要的全部字段；缺失项为 None。"""
    out: dict[str, typing.Any] = {"cpu": cpu_percent(), "proc_ram": proc_ram_mb()}
    out.update(memory())
    got = gpu(gpu_index)
    for key in ("gpu_util", "gpu_temp", "gpu_power", "gpu_name",
                "vram_used", "vram_total"):
        out.setdefault(key, got.get(key))
    return out


# 导入时先取一次基准，首个请求就能算出 CPU 占用
if WINDOWS:
    cpu_percent()


def compute_vram_mb(gpu_index: int = 0) -> float:
    """这条卡上被计算进程（渲染、训练、别的 python）占掉的显存，单位 MB。

    nvidia-smi 有时候对某些进程报 [N/A]，那就跳过它，宁可少算也别算错。
    """
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0.0
    try:
        raw = subprocess.run(
            [exe, "-i", str(gpu_index), "--query-compute-apps=used_memory",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except Exception:
        return 0.0
    total = 0.0
    for line in (raw or "").splitlines():
        text = line.strip().replace("MiB", "").strip()
        try:
            total += float(text)
        except ValueError:
            continue
    return total


def vram_presets(total_gb: float, free_gb: float | None, busy_gb: float = 0.0) -> dict[str, typing.Any]:
    """按「物理总显存 − 桌面占用 − 安全缓冲」算三档预算，别写死数字。

    档位含义：low=后台多开最稳，recommended=默认防撞共享，high=清后台冲极速。
    """
    total = float(total_gb or 0)
    if total <= 0:
        return {"vram_total_gb": 0, "low_gb": 0, "recommended_gb": 0, "high_gb": 0,
                "min_custom_gb": 4.0, "max_custom_gb": 0, "vram_free_gb": 0}
    free = float(free_gb if free_gb is not None else total)
    free = max(0.0, min(total, free))
    # 注意：这里不把「计算进程占用」从桌面占用里减掉。
    # Windows/WDDM 下 nvidia-smi 常常把进程显存报成 [N/A]，减了就是瞎猜；
    # 宁可如实把余量算低，再用 busy 标记提醒「现在有东西在跑，等它结束再看」。
    busy = max(0.0, min(total, float(busy_gb or 0.0)))
    occupied = max(0.0, total - free)         # 已经被占掉的（桌面 + 计算进程）
    desktop = max(0.5, occupied)
    buffer = 2.0 if total >= 24 else 1.5      # 给驱动与峰值留的缓冲

    def step(v: float) -> float:
        return round(max(4.0, v) * 2) / 2     # 0.5 GB 粒度，最低 4 GB

    room = total - desktop - buffer        # 这一轮真正能用的预算
    high = step(room)
    rec = step(room * 0.78)
    low = step(room * 0.55)
    # 三档必须严格递增（低 < 中 < 高），彼此至少差 0.5 GB。
    # 显存被占满时 room 会很小，这时给出 4 / 4.5 / 5 —— 难看但如实，
    # 也不会再出现「三档全是 4.0」这种看着像坏了的读数。
    high = max(4.5, high)
    rec = min(step(rec), high - 0.5)
    low = min(step(low), rec - 0.5)
    low = max(4.0, low)
    if rec <= low:
        rec = low + 0.5
    if high <= rec:
        high = rec + 0.5
    return {
        "vram_total_gb": round(total, 1),
        "vram_free_gb": round(free, 1),
        "desktop_gb": round(desktop, 1),
        "occupied_gb": round(occupied, 1),
        "busy_gb": round(busy, 1),
        "busy": (busy >= 1.0) or (occupied >= total * 0.6),
        "low_gb": low,
        "recommended_gb": rec,
        "high_gb": high,
        "min_custom_gb": max(4.0, round((low - 2) * 2) / 2),
        "max_custom_gb": max(4.0, round((total - 1.0) * 2) / 2),
    }
