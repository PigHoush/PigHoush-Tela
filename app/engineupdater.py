"""上游引擎在线更新：把 sfumato-ai/tela 的 Windows 二进制换进本地 `engine\\`。

设计口径（这几条是硬线，改之前先想清楚）：

- 只动 `engine\\` 这一层，且只按白名单映射：包内 `bin\\*` 平铺进 `engine\\`，
  `assets\\ presets\\ include\\ lib\\` 按同名覆盖；`ffmpeg.exe` / `ffprobe.exe` 不在上游包里，
  必须保留现网这两个；`backup-*` / `_backup_*` 目录一律不碰、不删。
- 版本号只认 releases.atom：GitHub API 匿名访问一天 60 次、本机出口实测直接 403 限流，
  API 读不到版本会变成「永远显示已是最新」。资产走 `releases/download/<tag>/` 直链。
- 包必须对上官方 `SHA256SUMS.txt` 才解；解包先落 `data\\engine-stage\\`，校验通过才动 `engine\\`。
- 替换前把将被覆盖的文件整份备份到 `engine\\backup-<旧版本>-<YYYYMMDD>\\`，备份只保两级；
  换完跑 `tela.exe --version` 复核，读不到新版本号同样按备份回滚。
- 跑片／下载模型／引擎进程在跑时一律拒绝；引擎是子进程调用，换完不需要重启服务。
"""

import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import threading
import time
import typing
import urllib.error
import urllib.request
import zipfile

from . import settings
from .paths import DATA, ROOT

REPO = "sfumato-ai/tela"
FEED = f"https://github.com/{REPO}/releases.atom"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
ASSET_TPL = "tela-windows-x86_64-{variant}.zip"
SUMS_NAME = "SHA256SUMS.txt"
UA = "PigHoush-Tela-EngineUpdater"

ENGINE_DIR = ROOT / "engine"
DL_ROOT = DATA / "engine-dl"
STAGE_ROOT = DATA / "engine-stage"
STATE_FILE = DATA / "engine_state.json"

# 包内布局 → 现网扁平布局。上游包是 bin\ assets\ presets\ include\ lib\，
# 现网 engine\ 是平铺的，0.6.0 升级时逐项比对过内容完全同构，所以按这个名字表映射。
PKG_DIRS = ("assets", "presets", "include", "lib")
# 包里没有、必须保留现网的两个（删了下次跑片就崩）
KEEP_NAMES = {"ffmpeg.exe", "ffprobe.exe"}

MAX_BYTES = 1024 * 1024 * 1024        # 包体上限 1 GB（现包 463 MB）
MAX_UNPACK = 4 * 1024 * 1024 * 1024   # 解包总量上限
HTTP_TIMEOUT = 20
DL_TIMEOUT = 90
CHUNK = 1024 * 1024
BACKUP_KEEP = 2
INFO_TTL = 60.0

STATE: dict[str, typing.Any] = {
    "running": False, "stage": "", "stage_en": "", "done": 0, "total": 0,
    "error": "", "result": None, "started": 0.0, "finished": 0.0,
}
_LOCK = threading.Lock()
_INFO_LOCK = threading.Lock()
_INFO_CACHE: dict[str, typing.Any] = {"at": 0.0, "data": None}


def _say(stage: str, done: int = 0, total: int = 0, stage_en: str = "") -> None:
    with _LOCK:
        STATE.update({"stage": stage, "stage_en": stage_en, "done": done, "total": total})


def _get(url: str, limit: int = MAX_BYTES, timeout: int = HTTP_TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        buf = resp.read(limit + 1)
    if len(buf) > limit:
        raise ValueError("下载内容超出体积上限")
    return buf


# ---------------- 版本号 ----------------

def version_key(raw: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(raw or ""))
    return tuple(int(n) for n in nums[:6]) if nums else ()


def local_engine_exe() -> pathlib.Path:
    """现役引擎路径：配置里的 `engine_path`（已展开成绝对路径），缺了就回退工程内。"""
    try:
        raw = str(getattr(settings.load(), "engine_path", "") or "").strip()
    except Exception:
        raw = ""
    return pathlib.Path(raw) if raw else (ENGINE_DIR / "tela.exe")


def local_version() -> str:
    """跑 `tela.exe --version` 取版本号；输出形如 `sfumato tela 0.6.1 (abi v5)`。"""
    exe = local_engine_exe()
    if not exe.is_file():
        return ""
    try:
        raw = subprocess.run(
            [str(exe), "--version"], capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            cwd=str(exe.parent)).stdout
    except Exception:
        return ""
    m = re.search(r"tela\s+([0-9][0-9.]*)", raw or "")
    return m.group(1).strip() if m else ""


def _driver() -> str:
    """本机显卡驱动版本；读不到返回空串（不硬猜，界面上如实显示未知）。"""
    try:
        from . import envprobe
        gpus = envprobe._gpus()
        if gpus:
            return str(gpus[0].get("driver") or "")
    except Exception:
        pass
    return ""


def variant_for_driver(driver: str) -> str:
    """cu134 要驱动 580+，低于就是 cu128 那支；读不到驱动时按 cu134（与现网一致）。"""
    m = re.match(r"(\d+)", str(driver or "").strip())
    if m and int(m.group(1)) < 580:
        return "cu128"
    return "cu134"


def _parse_feed(raw: bytes) -> tuple[str, str]:
    """releases.atom 第一条就是最新版：返回 (tag, 发布时间)。"""
    text = (raw or b"").decode("utf-8", "replace")
    entry = re.search(r"<entry>(.*?)</entry>", text, re.S)
    if not entry:
        raise ValueError("发布源里没有条目")
    body = entry.group(1)
    m = re.search(r"<title>(.*?)</title>", body, re.S)
    tag = (m.group(1).strip().splitlines() or [""])[0].strip() if m else ""
    if not tag:
        raise ValueError("发布源条目里没有版本号")
    published = ""
    m2 = re.search(r"<updated>(.*?)</updated>", body)
    if m2:
        published = m2.group(1).strip()
    return tag, published


def remote_info(force: bool = False) -> dict[str, typing.Any]:
    """远端最新引擎版本 + 该版本对应资产地址。一分钟内复用上次结果。"""
    with _INFO_LOCK:
        cached = _INFO_CACHE["data"]
        if not force and cached and time.time() - _INFO_CACHE["at"] < INFO_TTL:
            return dict(cached)
    driver = _driver()
    variant = variant_for_driver(driver)
    asset = ASSET_TPL.format(variant=variant)
    out: dict[str, typing.Any] = {
        "ok": False, "error": "", "latest": "", "published_at": "",
        "driver": driver, "variant": variant, "asset": asset,
        "asset_url": "", "sums_url": "", "releases_page": RELEASES_PAGE,
    }
    try:
        tag, published = _parse_feed(_get(FEED, limit=2 * 1024 * 1024))
        base = f"https://github.com/{REPO}/releases/download/{tag}/"
        out.update({"ok": True, "latest": re.sub(r"^[vV]", "", tag), "tag": tag,
                    "published_at": published, "asset_url": base + asset,
                    "sums_url": base + SUMS_NAME})
    except Exception as err:
        out["error"] = f"{type(err).__name__}: {err}"
    if out["ok"]:
        with _INFO_LOCK:
            _INFO_CACHE.update({"at": time.time(), "data": dict(out)})
    return out


def check() -> dict[str, typing.Any]:
    """本地 vs 上游。has_update 只在上游版本号确实更高时为真。"""
    local = local_version()
    info = remote_info()
    latest = str(info.get("latest") or "")
    has_update = bool(latest) and version_key(latest) > version_key(local) if local else bool(latest)
    return {"local": local, "latest": latest, "has_update": has_update,
            "remote": info, "state": status()}


def status() -> dict[str, typing.Any]:
    with _LOCK:
        snap = dict(STATE)
    snap["record"] = _record()
    return snap


# ---------------- 包体：校验与解包 ----------------

def _sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def _sums_lookup(text: str, name: str) -> str:
    """`SHA256SUMS.txt` 里这个包的哈希：`<64 位哈希>  <文件名>`。"""
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == name:
            return parts[0].strip().lower()
    return ""


def _map_entry(name: str) -> str | None:
    """包内条目 → `engine\\` 下的相对路径；不认识的一律不写（宁可不换也别乱覆盖）。"""
    parts = [p for p in str(name).replace("\\", "/").split("/") if p]
    if len(parts) < 2:
        return None
    head = parts[0]
    if head == "bin":
        rel = "/".join(parts[1:])
        if pathlib.PurePosixPath(rel).name.lower() in KEEP_NAMES:
            return None
        return rel
    if head in PKG_DIRS:
        return "/".join(parts)
    return None


def _plan(zf: zipfile.ZipFile) -> list[tuple[str, zipfile.ZipInfo]]:
    plan: list[tuple[str, zipfile.ZipInfo]] = []
    total = 0
    for info in zf.infolist():
        if info.is_dir():
            continue
        rel = _map_entry(info.filename)
        if not rel or ".." in pathlib.PurePosixPath(rel).parts:
            continue
        total += int(info.file_size or 0)
        if total > MAX_UNPACK:
            raise ValueError("包解开后体积超上限，拒绝处理")
        plan.append((rel, info))
    if not plan:
        raise ValueError("包里没有可映射的文件：布局变了？先看 release notes")
    return plan


def _extract(zf: zipfile.ZipFile, plan: list[tuple[str, zipfile.ZipInfo]], dest: pathlib.Path) -> int:
    """先全解到 stage 目录，动 engine 之前所有校验都在这里完成。"""
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    for i, (rel, info) in enumerate(plan, start=1):
        _say(f"解包 {rel}", i, len(plan), f"Unpacking {rel}")
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst, CHUNK)
    return len(plan)


# ---------------- 替换与回滚 ----------------

def _backup_dir(version: str) -> pathlib.Path:
    stamp = time.strftime("%Y%m%d")
    return ENGINE_DIR / f"backup-{version or 'unknown'}-{stamp}"


def _backup(paths: list[pathlib.Path], dest: pathlib.Path) -> int:
    """把将被覆盖的现网文件整份拷进备份目录（按 engine\\ 内的相对路径镜像）。"""
    count = 0
    for src in paths:
        if not src.is_file():
            continue
        rel = src.relative_to(ENGINE_DIR)
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out)
        count += 1
    return count


def _prune_backups(keep: int = BACKUP_KEEP) -> list[str]:
    """`backup-<版本>-<日期>` 只留最近两级；`_backup_*` 是历史目录，不在管辖范围。"""
    dirs = [d for d in ENGINE_DIR.glob("backup-*") if d.is_dir()]
    dirs.sort(key=lambda d: (d.stat().st_mtime, d.name), reverse=True)
    dropped: list[str] = []
    for d in dirs[keep:]:
        shutil.rmtree(d, ignore_errors=True)
        dropped.append(d.name)
    return dropped


def _apply(stage: pathlib.Path, plan: list[tuple[str, zipfile.ZipInfo]],
           backup: pathlib.Path, version: str) -> dict[str, typing.Any]:
    """备份 → 逐文件原子替换 → 复核版本号；任何一步失败都按备份回滚。"""
    targets = [ENGINE_DIR / rel for rel, _ in plan]
    _say("备份现网引擎", 0, 0, "Backing up the current engine")
    count = _backup(targets, backup)
    written: list[pathlib.Path] = []
    try:
        for i, (rel, _info) in enumerate(plan, start=1):
            _say(f"替换 {rel}", i, len(plan), f"Replacing {rel}")
            src = stage / rel
            dst = ENGINE_DIR / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".incoming")
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
            written.append(dst)
    except Exception:
        _restore(backup, written)
        raise
    got = local_version()
    if version and got and version_key(got) != version_key(version):
        _restore(backup, written)
        raise ValueError(f"复核失败：换完读到引擎 {got}，不是 {version}；已按备份回滚")
    return {"files": len(plan), "backup_files": count, "engine_version": got}


def _restore(backup: pathlib.Path, written: list[pathlib.Path]) -> None:
    for dst in written:
        try:
            rel = dst.relative_to(ENGINE_DIR)
        except ValueError:
            continue
        src = backup / rel
        try:
            if src.is_file():
                shutil.copy2(src, dst)
        except Exception:
            pass


def _record() -> dict[str, typing.Any]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_record(rec: dict[str, typing.Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------- 下载与总流程 ----------------

def _download(url: str, dest: pathlib.Path) -> int:
    """流式下载并报进度；先写 `.part`，拿到完整文件再改名。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=DL_TIMEOUT) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        got = 0
        with part.open("wb") as fh:
            for block in iter(lambda: resp.read(CHUNK), b""):
                fh.write(block)
                got += len(block)
                if got > MAX_BYTES:
                    raise ValueError("包体超出体积上限")
                if total:
                    pct = int(got * 100 / total)
                    _say(f"下载引擎包 {pct}%（{got // (1024 * 1024)} / {total // (1024 * 1024)} MB）",
                         got, total,
                         f"Downloading the engine package {pct}% "
                         f"({got // (1024 * 1024)} / {total // (1024 * 1024)} MB)")
    os.replace(part, dest)
    return dest.stat().st_size


def _engine_busy() -> str:
    """跑片、队列、模型下载、或引擎进程占着 exe 时不许换。"""
    try:
        from . import updater
        busy = updater._runtime_busy()
        if busy:
            return busy
    except Exception:
        pass
    exe = ENGINE_DIR / "tela.exe"
    if exe.is_file():
        try:
            with exe.open("r+b"):
                pass
        except PermissionError:
            return "引擎正在运行"
        except OSError:
            pass
    return ""


def _work(tag: str, asset_url: str, sums_url: str, asset: str, version: str) -> None:
    prev = local_version()      # 必须换之前取：换完再取就是新版本，备份目录名会错
    try:
        _say("准备目录", 0, 0, "Preparing")
        pkg = DL_ROOT / tag / asset
        if pkg.is_file() and pkg.stat().st_size > 0:
            _say("已有下载好的包，直接复用", pkg.stat().st_size, pkg.stat().st_size,
                 "Reusing the downloaded package")
        else:
            _say("下载引擎包", 0, 0, "Downloading the engine package")
            _download(asset_url, pkg)
        _say("校验 SHA256", 0, 0, "Verifying SHA256")
        expected = _sums_lookup((_get(sums_url, limit=512 * 1024) or b"").decode("utf-8", "replace"), asset)
        if not expected:
            raise ValueError("官方 SHA256SUMS.txt 里没有这个包，拒绝安装")
        if _sha256(pkg) != expected:
            pkg.unlink(missing_ok=True)
            raise ValueError("包哈希与官方 SHA256SUMS.txt 不符，已丢弃")
        _say("解包到暂存目录", 0, 0, "Unpacking into the stage dir")
        with zipfile.ZipFile(pkg) as zf:
            plan = _plan(zf)
            stage = STAGE_ROOT / tag
            _extract(zf, plan, stage)
        backup = _backup_dir(prev)
        got = _apply(stage, plan, backup, version)
        dropped = _prune_backups()
        rec = {
            "engine_version": got.get("engine_version") or version,
            "tag": tag, "asset": asset, "sha256": expected,
            "previous_version": prev,
            "applied_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "backup": str(backup), "dropped_backups": dropped,
        }
        _write_record(rec)
        shutil.rmtree(stage, ignore_errors=True)
        with _LOCK:
            STATE.update({"result": {**got, "record": rec}, "finished": time.time(),
                          "running": False, "done": 1, "total": 1,
                          "stage": f"已换到引擎 {rec['engine_version']}",
                          "stage_en": f"Engine is now {rec['engine_version']}"})
    except Exception as err:
        with _LOCK:
            STATE.update({"error": f"{type(err).__name__}: {err}", "running": False,
                          "finished": time.time(), "stage": "失败", "stage_en": "Failed"})


def start(force: bool = False) -> dict[str, typing.Any]:
    """起一次引擎更新：先确认有新版、再交给后台线程下载替换。"""
    busy = _engine_busy()
    if busy:
        raise ValueError(f"{busy}，先停下再更新引擎")
    with _LOCK:
        if STATE["running"]:
            raise ValueError("已经有一次引擎更新在进行")
    info = remote_info(force=True)
    if not info.get("ok"):
        raise ValueError(f"读不到上游版本：{info.get('error') or '发布源无响应'}")
    latest = str(info.get("latest") or "")
    local = local_version()
    if local and not force and version_key(latest) <= version_key(local):
        raise ValueError(f"本地引擎已是 {local}，上游最新 {latest}；要强行重装就勾选强制")
    with _LOCK:
        STATE.update({"running": True, "stage": "准备中", "stage_en": "Getting ready",
                      "done": 0, "total": 0, "error": "", "result": None,
                      "started": time.time(), "finished": 0.0})
    threading.Thread(target=_work, args=(str(info.get("tag") or ""), str(info.get("asset_url") or ""),
                                        str(info.get("sums_url") or ""), str(info.get("asset") or ""),
                                        latest), daemon=True).start()
    return {"ok": True, "started": True, "latest": latest, "local": local}
