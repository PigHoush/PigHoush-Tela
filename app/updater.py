"""在线更新：从公开仓库直接取最新代码落到本机。

设计口径（这几条是硬线，改之前先想清楚）：
- 只覆盖代码与文档白名单，`data/`、`engine/`、`models/`、`input/`、`outputs/`、
  `.venv`、`.git` 一律不碰，用户的配置、素材、产物、历史都不受影响。
- 每个要覆盖的文件先备份到 `data/update-backup/<时间戳>/`，中途任何异常按备份回滚。
- 在线路径只认 main 分支快照（版本号以 main 的 pyproject 为准）；离线路径走
  `install_local()`，只认同目录 `SHA256.txt` 或调用方给的哈希，版本老于本地要显式强制。
- 下载体积与文件数量有上限，压缩包内路径做穿越校验，不信任远端文件名。
- 更新只写盘，不自动重启：服务跑的是内存里的旧代码，重启后才生效。
"""

import base64
import hashlib
import http.client
import io
import json
import pathlib
import re
import threading
import time
import typing
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from . import settings
from .paths import DATA, ROOT

REPO = "PigHoush/PigHoush-Tela"
BRANCH = "main"

API_COMMIT = f"https://api.github.com/repos/{REPO}/commits/{BRANCH}"
FEED_COMMIT = f"https://github.com/{REPO}/commits/{BRANCH}.atom"
RAW_PYPROJECT = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/pyproject.toml"
API_CONTENTS = f"https://api.github.com/repos/{REPO}/contents/pyproject.toml?ref={BRANCH}"
RELEASES_FEED = f"https://github.com/{REPO}/releases.atom"
# 统一更新协议：Release 附 update.json，检查源优先读它；旧的三条源只在它不可用时兜底
MANIFEST_URL = f"https://github.com/{REPO}/releases/latest/download/update.json"
MANIFEST_TOOL = "tela"
MANIFEST_LAYER = "webui"
ALLOWED_DOWNLOAD_HOSTS = ("github.com", "objects.githubusercontent.com",
                          "github-releases.githubusercontent.com")
ARCHIVE = f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}"
BLOB_PAGE = f"https://github.com/{REPO}/blob/{BRANCH}/"
UA = "PigHoush-Tela-Updater"

# 覆盖范围：代码、文档、工具脚本、测试与 CI；不含任何运行期数据
ALLOW_DIRS = ("app", "web", "tools", "docs", "tests", ".github")
ALLOW_ROOT = (
    "run_tela.py", "requirements.txt", "requirements.lock.txt", "requirements-dev.txt",
    "pyproject.toml", "README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md",
    "THIRD-PARTY.md", "LICENSE", ".gitignore", ".gitattributes", ".editorconfig",
)
ALLOW_SUFFIX = (".bat",)
SKIP_PARTS = {"__pycache__", ".fixture", ".venv", ".git", "node_modules"}
# Windows 脚本要 CRLF，远端压缩包是 LF
CRLF_SUFFIX = (".bat", ".cmd", ".ps1")
# 只对文本做换行归一：二进制（png/jpg/mp4/safetensors）里也常有 0x0D 0x0A 字节，
# 一律转换会把图片写坏，这类文件必须逐字节原样落盘
TEXT_SUFFIX = (".py", ".pyi", ".html", ".htm", ".js", ".mjs", ".css", ".json", ".md",
               ".txt", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".lock", ".sh", ".svg")
DOT_TEXT = (".gitignore", ".gitattributes", ".editorconfig")

MAX_BYTES = 200 * 1024 * 1024      # 压缩包上限
MAX_FILES = 4000                   # 包内文件数上限
HTTP_TIMEOUT = 20
DOWNLOAD_TIMEOUT = 90
# The archive download is retried on transient drops (IncompleteRead / reset / timeout);
# version probes keep one attempt because they already fall back across sources.
HTTP_ATTEMPTS = 3
HTTP_RETRY_DELAY = 1.0

STATE_FILE = DATA / "update_state.json"
BACKUP_ROOT = DATA / "update-backup"
# 进程启动时刻：只有这次启动之后写进去的记录才算「写完了还没重启」。
# 换机拷来的 update_state.json 属于历史记录，不能让它永久顶着「重启后生效」。
BOOT_TS = time.time()

STATE: dict[str, typing.Any] = {
    "running": False, "stage": "", "stage_en": "", "done": 0, "total": 0,
    "unit": "", "error": "", "result": None, "started": 0.0, "finished": 0.0,
}
_LOCK = threading.Lock()


def _say(stage: str, done: int = 0, total: int = 0, stage_en: str = "", unit: str = "") -> None:
    """阶段文案同时记中英两份：英文界面取 `stage_en`，缺了退回中文。"""
    with _LOCK:
        STATE["stage"] = stage
        STATE["stage_en"] = stage_en
        STATE["done"] = done
        STATE["total"] = total
        STATE["unit"] = unit


def _http_get(url: str, timeout: int = HTTP_TIMEOUT, limit: int = MAX_BYTES,
              attempts: int = 1, retry_delay: float = HTTP_RETRY_DELAY,
              progress: typing.Callable[[int, int], None] | None = None) -> bytes:
    """GET url with bounded retries for transient read/connection errors (#5).

    传入 `progress` 时按块读取并回报累计字节数与 Content-Length（未知时为 0），
    版本探针等小请求不传，保持原来的单次 read 路径。"""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    tries = max(1, int(attempts))
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if progress is None:
                    buf = resp.read(limit + 1)
                    if len(buf) > limit:
                        raise ValueError("下载内容超出体积上限")
                    return buf
                raw_total = getattr(resp, "headers", None)
                total = 0
                if raw_total is not None:
                    try:
                        total = int(raw_total.get("Content-Length") or 0)
                    except (TypeError, ValueError):
                        total = 0
                chunks: list[bytes] = []
                got = 0
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    got += len(chunk)
                    if got > limit:
                        raise ValueError("下载内容超出体积上限")
                    chunks.append(chunk)
                    progress(got, total)
                return b"".join(chunks)
        except ValueError:
            raise
        except urllib.error.HTTPError as err:
            if err.code < 500 or attempt >= tries:
                raise
        except (http.client.IncompleteRead, urllib.error.URLError, OSError):
            if attempt >= tries:
                raise
        time.sleep(max(0.0, float(retry_delay)) * attempt)
    return b""


def version_key(raw: str) -> tuple[int, ...]:
    """把 "0.14.84" 变成可比较的元组；解析不出主版本号的返回空元组。"""
    nums = re.findall(r"\d+", str(raw or ""))
    return tuple(int(n) for n in nums[:6]) if nums else ()


def parse_pyproject_version(text: str) -> str:
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    return m.group(1).strip() if m else ""


def parse_contents_json(raw: bytes) -> str:
    """GitHub contents API 的返回：正文在 `content` 字段里，base64 编码。"""
    data = json.loads((raw or b"{}").decode("utf-8", "replace"))
    content = str((data or {}).get("content") or "").replace("\n", "").strip()
    if not content:
        return ""
    return parse_pyproject_version(base64.b64decode(content).decode("utf-8", "replace"))


def parse_release_atom(raw: bytes) -> str:
    """Releases Atom 源：最新一条的 `<title>` 就是 tag（如 v0.15.1）。"""
    text = (raw or b"").decode("utf-8", "replace")
    entry = re.search(r"<entry>(.*?)</entry>", text, re.S)
    if not entry:
        return ""
    title = re.search(r"<title>(.*?)</title>", entry.group(1), re.S)
    if not title:
        return ""
    raw_title = title.group(1).strip()
    tag = re.sub(r"^[vV]", "", raw_title.splitlines()[0] if raw_title else "").strip()
    return tag if re.fullmatch(r"[0-9][0-9.]*", tag) else ""


# 版本号来源按「最贴近 main → 最不容易被掐」排。只有 raw.githubusercontent 一个源时，
# 网络把这个域重置就等于「永远没有更新」（界面显示已是最新，其实是没读到版本号），
# 所以先用 API 读 main 的 pyproject，再用 Releases 源的 tag 兜底。
VERSION_SOURCES = (
    ("api-contents", lambda: parse_contents_json(_http_get(API_CONTENTS, limit=512 * 1024))),
    ("raw", lambda: parse_pyproject_version(
        _http_get(RAW_PYPROJECT, limit=512 * 1024).decode("utf-8", "replace"))),
    ("releases", lambda: parse_release_atom(
        _http_get(RELEASES_FEED, timeout=HTTP_TIMEOUT, limit=2 * 1024 * 1024))),
)


def remote_version() -> tuple[str, str, str]:
    """逐个源取远端版本号，返回 (版本号, 命中的源, 各源失败原因)。

    拿到合法版本号就停；全失败时版本号为空，原因串列出每个源各自的错误，
    供界面原样显示（不写成笼统的「网络错误」）。
    """
    faults: list[str] = []
    for name, fetch in VERSION_SOURCES:
        try:
            got = fetch()
        except Exception as err:
            faults.append(f"{name}: {type(err).__name__}: {err}")
            continue
        if got:
            return got, name, "; ".join(faults)
        faults.append(f"{name}: 空")
    return "", "", "; ".join(faults)


def _parse_feed(raw: bytes) -> dict[str, str]:
    """提交 Atom 源：免 token、不限流，拿最新一条的 sha / 说明 / 时间。

    先走这条，GitHub API 匿名访问会被限流（403 rate limit），限流时连提交号都拿不到。
    """
    text = raw.decode("utf-8", "replace")
    entry = re.search(r"<entry>(.*?)</entry>", text, re.S)
    if not entry:
        raise ValueError("提交源里没有条目")
    body = entry.group(1)
    sha = ""
    m = re.search(r"Grit::Commit/([0-9a-f]{7,40})", body)
    if m:
        sha = m.group(1)
    title = ""
    m = re.search(r"<title>(.*?)</title>", body, re.S)
    if m:
        title = m.group(1).strip().splitlines()[0] if m.group(1).strip() else ""
    updated = ""
    m = re.search(r"<updated>(.*?)</updated>", body)
    if m:
        updated = m.group(1).strip()
    if not (sha or title):
        raise ValueError("提交源条目解析为空")
    return {"sha": sha, "notes": title, "published_at": updated}


_MANIFEST_RE = re.compile(r"^[0-9]+(?:\.[0-9]+){1,2}(?:[-+][0-9A-Za-z.-]+)?$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _check_https_asset(url: str) -> str:
    """更新包地址只认 HTTPS + GitHub 白名单，挡掉清单里被塞别的地址。"""
    url = str(url or "").strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_DOWNLOAD_HOSTS:
        raise ValueError(f"更新包地址不在允许的 GitHub 域名内：{url[:120]}")
    return url


def parse_update_manifest(raw: bytes | str) -> dict[str, typing.Any]:
    """解析并校验 Release 的 update.json（协议 schema=1）。

    只认本工具、本层级（webui）的清单；任何一项不合规都抛 ValueError，
    由 remote_info 回退到旧源，不拿可疑清单去下载或写盘。
    """
    if isinstance(raw, bytes):
        text = raw.decode("utf-8-sig", "replace")
    else:
        text = str(raw or "")
    data = json.loads(text or "{}")
    if not isinstance(data, dict):
        raise ValueError("更新清单不是对象")
    if data.get("schema") != 1:
        raise ValueError(f"更新清单 schema 不认识：{data.get('schema')!r}")
    if str(data.get("tool") or "") != MANIFEST_TOOL:
        raise ValueError(f"更新清单不是给 {MANIFEST_TOOL} 的：{data.get('tool')!r}")
    if str(data.get("layer") or "") != MANIFEST_LAYER:
        raise ValueError(f"更新清单层级不对：{data.get('layer')!r}")
    version = str(data.get("version") or "").strip().lstrip("v")
    if not _MANIFEST_RE.match(version):
        raise ValueError(f"更新清单版本号不合法：{version!r}")
    tag = str(data.get("tag") or f"v{version}").strip()
    if not tag.startswith("v"):
        raise ValueError(f"更新清单 tag 不合法：{tag!r}")
    assets = data.get("assets") or {}
    upd = assets.get("update") if isinstance(assets, dict) else None
    if not isinstance(upd, dict):
        raise ValueError("更新清单缺少 assets.update")
    asset_url = _check_https_asset(upd.get("url") or "")
    mirrors: list[str] = []
    for mirror in upd.get("mirrors") or []:
        mirrors.append(_check_https_asset(mirror))
    sha256 = str(upd.get("sha256") or "").strip().lower()
    if not _SHA256_RE.match(sha256):
        raise ValueError("更新清单 sha256 不是 64 位小写十六进制")
    try:
        size = int(upd.get("size") or 0)
    except (TypeError, ValueError) as err:
        raise ValueError("更新清单 size 不是整数") from err
    if size <= 0 or size > MAX_BYTES:
        raise ValueError(f"更新清单 size 超出允许范围：{size}")
    page = str(data.get("page") or f"https://github.com/{REPO}/releases/tag/{tag}").strip()
    if not page.startswith("https://github.com/"):
        page = f"https://github.com/{REPO}/releases/tag/{tag}"
    return {
        "ok": True, "latest": version, "tag": tag,
        "notes": str(data.get("notes") or ""),
        "published_at": str(data.get("published_at") or ""),
        "sha": "", "sha256": sha256, "size": size,
        "source": asset_url, "asset_url": asset_url, "mirrors": mirrors,
        "page": page, "commit_url": page,
        "version_source": "release-manifest", "version_faults": "",
    }


def _fetch_release_manifest() -> dict[str, typing.Any]:
    raw = _http_get(MANIFEST_URL, timeout=HTTP_TIMEOUT, limit=1024 * 1024)
    return parse_update_manifest(raw)


_INFO_LOCK = threading.Lock()
# 远端探测要打四个外网地址，国内网络常被掐，单次要几十秒。点「检查更新」之后
# 紧接着点「立即更新」时不该再走一遍——一分钟内复用上一份结果。
_INFO_CACHE: dict[str, typing.Any] = {"at": 0.0, "data": None}
_INFO_TTL = 60.0


def remote_info(force: bool = False) -> dict[str, typing.Any]:
    """远端最新状态：优先 Release update.json，失败再走提交/pyproject 旧源。"""
    with _INFO_LOCK:
        cached = _INFO_CACHE["data"]
        if not force and cached and time.time() - _INFO_CACHE["at"] < _INFO_TTL:
            return dict(cached)
    out: dict[str, typing.Any] = {
        "ok": False, "error": "", "sha": "", "commit_url": BLOB_PAGE,
        "published_at": "", "latest": "", "notes": "", "source": ARCHIVE,
        "version_source": "", "version_faults": "",
    }
    manifest_fault = ""
    try:
        out.update(_fetch_release_manifest())
        with _INFO_LOCK:
            _INFO_CACHE.update({"at": time.time(), "data": dict(out)})
        return out
    except Exception as err:
        manifest_fault = f"release-manifest: {type(err).__name__}: {err}"
    try:
        got = _parse_feed(_http_get(FEED_COMMIT, limit=2 * 1024 * 1024))
        out.update(got)
        if got.get("sha"):
            out["commit_url"] = f"https://github.com/{REPO}/commit/{got['sha']}"
        out["ok"] = True
    except Exception as err:
        out["error"] = f"{type(err).__name__}: {err}"
        try:   # 提交源没读到时再问 API 一次（有 token 才稳，没有就继续报错）
            commit = json.loads(_http_get(API_COMMIT, limit=2 * 1024 * 1024) or b"{}")
            meta = commit.get("commit") or {}
            out["sha"] = str(commit.get("sha") or "")
            out["published_at"] = str((meta.get("author") or {}).get("date") or "")
            out["notes"] = str(meta.get("message") or "").splitlines()[0] if meta.get("message") else ""
            if out["sha"]:
                out["commit_url"] = f"https://github.com/{REPO}/commit/{out['sha']}"
            out["ok"] = True
            out["error"] = ""
        except Exception as err2:
            out["error"] = f"{out['error']} / {type(err2).__name__}: {err2}"
    latest, source, faults = remote_version()
    out["latest"] = latest
    out["version_source"] = source
    if manifest_fault or faults:
        out["version_faults"] = " / ".join(x for x in (manifest_fault, faults) if x)
    if not latest:
        out["error"] = out["error"] or out["version_faults"]
    # 一个源都没读到就不缓存，否则「网络恢复后一小时内都显示旧结果」
    if out["ok"] or out["latest"]:
        with _INFO_LOCK:
            _INFO_CACHE.update({"at": time.time(), "data": dict(out)})
    return out


def check() -> dict[str, typing.Any]:
    """本地与远端对照。has_update 只在远端版本号确实更高时为真。"""
    local = str(getattr(settings, "VERSION", "") or "")
    info = remote_info()
    latest = str(info.get("latest") or "")
    has_update = bool(version_key(latest) and version_key(latest) > version_key(local))
    return {"current": local, "latest": latest, "has_update": has_update,
            "remote": info, "state": status()}


def _rel_from_zip(name: str, top: str) -> str:
    """压缩包条目名 → 工程内相对路径；不合规直接抛错，不做猜测性修正。"""
    if not name.startswith(top + "/"):
        raise ValueError(f"压缩包结构不认识：{name}")
    rel = name[len(top) + 1:].replace("\\", "/")
    if rel == "" or rel.startswith("/") or ".." in pathlib.PurePosixPath(rel).parts:
        raise ValueError(f"压缩包里有可疑路径：{name}")
    return rel


def is_allowed(rel: str) -> bool:
    parts = pathlib.PurePosixPath(rel).parts
    if any(p in SKIP_PARTS for p in parts):
        return False
    if len(parts) == 1:
        head = parts[0]
        return head in ALLOW_ROOT or head.endswith(ALLOW_SUFFIX)
    if parts[0] not in ALLOW_DIRS:
        return False
    return pathlib.PurePosixPath(rel).suffix != ".pyc"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_text(rel: str) -> bool:
    return rel.endswith(TEXT_SUFFIX) or rel.endswith(CRLF_SUFFIX) or rel in DOT_TEXT


def _normalize(rel: str, data: bytes, target: pathlib.Path) -> bytes:
    """换行规则：Windows 脚本一律 CRLF，其余文本跟着目标文件现状走。

    .bat/.cmd/.ps1 强制 CRLF：LF 的 .ps1 在 Windows PowerShell 5.1 下会解析报错
    （"Missing closing '}'"），LF 的 .bat 会把 if 块拆错。这两类不看本地现状。
    其它文本：本地是 CRLF 就继续 CRLF，是 LF 就保持 LF，避免整仓变成全文件改动。
    非文本（png/mp4/safetensors 等）原样返回，里面也有 0x0D 0x0A 字节。
    """
    if not is_text(rel):
        return data
    lf = data.replace(b"\r\n", b"\n")
    if rel.endswith(CRLF_SUFFIX):
        return lf.replace(b"\n", b"\r\n")
    if target.is_file():
        try:
            use_crlf = b"\r\n" in target.read_bytes()
        except OSError:
            use_crlf = False
    else:
        use_crlf = False
    return lf.replace(b"\n", b"\r\n") if use_crlf else lf


def _same(data: bytes, target: pathlib.Path) -> bool:
    """逐字节比对。data 已按目标文件的换行规则归一，所以这里不需要再做行尾宽容，
    否则 LF 的 .ps1 会被判成"没变"而永远修不成 CRLF。"""
    try:
        return target.read_bytes() == data
    except OSError:
        return False


def plan_from_zip(zf: zipfile.ZipFile) -> list[tuple[str, bytes]]:
    """把压缩包里属于白名单、且与本机内容不同的文件挑出来。"""
    names = [n for n in zf.namelist() if not n.endswith("/")]
    if len(names) > MAX_FILES:
        raise ValueError(f"压缩包文件过多（{len(names)}），不像正常发布包")
    tops = {n.split("/")[0] for n in names if "/" in n}
    if len(tops) != 1:
        raise ValueError("压缩包顶层目录不唯一，拒绝处理")
    top = tops.pop()
    picked: list[tuple[str, bytes]] = []
    for name in names:
        rel = _rel_from_zip(name, top)
        if not is_allowed(rel):
            continue
        info = zf.getinfo(name)
        if info.file_size > 8 * 1024 * 1024 * 1024:
            continue
        target = ROOT / rel
        data = _normalize(rel, zf.read(name), target)
        if _same(data, target):
            continue   # 内容没变，不备份也不写
        picked.append((rel, data))
    return picked


def _manifest_hash(package: pathlib.Path, digest: str) -> tuple[str, bool]:
    """同目录 `SHA256.txt` 里这个包的哈希；返回 (清单值, 是否找到清单)。

    清单格式与打包脚本一致：`<64 位哈希>  <文件名>`，允许前面带 `*`（sha256sum -b）。
    """
    for cand in (package.parent / "SHA256.txt", package.parent / "sha256.txt"):
        if not cand.is_file():
            continue
        try:
            for line in cand.read_text(encoding="utf-8", errors="replace").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[-1].lstrip("*") == package.name:
                    return parts[0].strip().lower(), True
        except OSError:
            continue
    return "", False


def _zip_version(zf: zipfile.ZipFile) -> str:
    """发布包里的版本号：取顶层 `pyproject.toml`。"""
    for name in zf.namelist():
        if name.endswith("pyproject.toml") and name.count("/") == 1:
            try:
                return parse_pyproject_version(zf.read(name).decode("utf-8", "replace"))
            except Exception:
                return ""
    return ""


def inspect_local(path: str | pathlib.Path, expected_sha: str = "") -> dict[str, typing.Any]:
    """只读预检：包可不可信、版本多少、要覆盖多少文件。不写盘、不改状态。"""
    p = pathlib.Path(str(path))
    if not p.is_file():
        raise ValueError(f"文件不存在：{p}")
    raw = p.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError("包超出体积上限")
    digest = _sha(raw)
    listed, has_manifest = _manifest_hash(p, digest)
    expected = str(expected_sha or "").strip().lower()
    if expected and digest != expected:
        raise ValueError("SHA256 与给定值不符，拒绝安装")
    if listed and digest != listed:
        raise ValueError(f"包哈希与同目录 SHA256.txt 不符（{digest[:12]}…），拒绝安装")
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        version = _zip_version(zf)
        picked = plan_from_zip(zf)
    local = str(getattr(settings, "VERSION", "") or "")
    older = bool(version_key(version) and version_key(version) < version_key(local))
    return {"path": str(p), "version": version, "local": local, "older": older,
            "sha256": digest, "verified": bool(listed or expected), "manifest": has_manifest,
            "count": len(picked), "files": [rel for rel, _ in picked][:200]}


def install_local(path: str | pathlib.Path, expected_sha: str = "", force: bool = False) -> dict[str, typing.Any]:
    """从本地包安装：预检 → 备份 → 覆盖 → 失败回滚。同步执行，返回结果。"""
    busy = _runtime_busy()
    if busy:
        raise ValueError(f"{busy}，先停下再更新")
    with _LOCK:
        if STATE["running"]:
            raise ValueError("已经有一次更新在进行")
        STATE.update({"running": True, "stage": "预检本地包", "stage_en": "Pre-checking the local package",
                      "done": 0, "total": 0, "unit": "",
                      "error": "", "result": None, "started": time.time(), "finished": 0.0})
    try:
        info = inspect_local(path, expected_sha)
        if info["older"] and not force:
            raise ValueError(f"包里是 v{info['version']}，本地已是 v{info['local']}；"
                             "确实要退回去就勾选强制")
        p = pathlib.Path(info["path"])
        with zipfile.ZipFile(io.BytesIO(p.read_bytes())) as zf:
            picked = plan_from_zip(zf)
        if not picked:
            result = {"count": 0, "changed": [], "backup": "", "restart_required": False,
                      "version": info["version"], "source": "local", "verified": info["verified"]}
            with _LOCK:
                STATE.update({"result": result, "stage": "内容与本地一致，无需写入",
                  "stage_en": "Contents already match; nothing to write",
                              "finished": time.time(), "running": False})
            return {"ok": True, **result}
        stamp = BACKUP_ROOT / time.strftime("%Y%m%d-%H%M%S")
        stamp.mkdir(parents=True, exist_ok=True)
        _say("写入本地包", 0, len(picked), "Writing the local package")
        got = _apply(picked, stamp)
        record = {
            "previous_version": str(getattr(settings, "VERSION", "") or ""),
            "version": str(info["version"] or ""),
            "sha": "",
            "sha256": info["sha256"],
            "verified": info["verified"],
            "source": "local",
            "package": p.name,
            "applied_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "backup": str(stamp),
            "changed": got["changed"][:200],
        }
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        restart = bool(record["version"]) and version_key(record["version"]) != version_key(record["previous_version"])
        result = {"count": got["count"], "changed": got["changed"], "backup": str(stamp),
                  "record": record, "restart_required": restart, "version": record["version"],
                  "source": "local", "verified": info["verified"]}
        with _LOCK:
            STATE.update({"result": result,
                          "stage": "写入完成，重启服务后生效" if restart else "写入完成",
                          "stage_en": "Write complete; restart to apply" if restart else "Write complete",
                          "finished": time.time(), "running": False})
        return {"ok": True, **result}
    except Exception as err:
        with _LOCK:
            STATE.update({"error": f"{type(err).__name__}: {err}", "running": False,
                          "finished": time.time(), "stage": "失败", "stage_en": "Failed"})
        raise


def _apply(picked: list[tuple[str, bytes]], stamp: pathlib.Path) -> dict[str, typing.Any]:
    """备份 + 覆盖，出错按备份回滚。"""
    done: list[tuple[str, pathlib.Path | None]] = []
    try:
        for i, (rel, data) in enumerate(picked, start=1):
            _say(f"写入 {rel}", i, len(picked), f"Writing {rel}", unit="files")
            target = ROOT / rel
            backup: pathlib.Path | None = None
            if target.is_file():
                backup = stamp / rel
                backup.parent.mkdir(parents=True, exist_ok=True)
                backup.write_bytes(target.read_bytes())
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            done.append((rel, backup))
    except Exception:
        for rel, backup in reversed(done):
            try:
                if backup is not None:
                    (ROOT / rel).write_bytes(backup.read_bytes())
                elif (ROOT / rel).is_file():
                    (ROOT / rel).unlink()
            except Exception:
                pass
        raise
    return {"changed": [rel for rel, _ in done], "count": len(done)}


def _work() -> None:
    try:
        info = remote_info()
        manifest_mode = info.get("version_source") == "release-manifest"
        download_url = str(info.get("asset_url") or "") if manifest_mode else ARCHIVE
        expected_size = int(info.get("size") or 0) if manifest_mode else 0
        expected_sha = str(info.get("sha256") or "") if manifest_mode else ""
        if manifest_mode:
            download_url = _check_https_asset(download_url)
        _say("下载更新包" if manifest_mode else "下载仓库压缩包", 0, 0,
             "Downloading the update package" if manifest_mode else "Downloading the release archive")

        def on_download(done: int, total: int) -> None:
            if total > 0:
                _say("下载更新包" if manifest_mode else "下载仓库压缩包", done, total,
                     "Downloading the update package" if manifest_mode else "Downloading the release archive",
                     unit="bytes")
            else:
                mb = done / (1024 * 1024)
                _say(f"下载更新包（已下载 {mb:.1f} MB）" if manifest_mode else f"下载仓库压缩包（已下载 {mb:.1f} MB）",
                     done, 0,
                     f"Downloading the update package ({mb:.1f} MB)" if manifest_mode
                     else f"Downloading the release archive ({mb:.1f} MB)", unit="bytes")

        raw = _http_get(download_url, timeout=DOWNLOAD_TIMEOUT, attempts=HTTP_ATTEMPTS, progress=on_download,
                        limit=max(MAX_BYTES, expected_size))
        if manifest_mode:
            if expected_size and len(raw) != expected_size:
                raise ValueError(f"更新包大小不对：收到 {len(raw)} 字节，清单写 {expected_size} 字节")
            if expected_sha and _sha(raw) != expected_sha:
                raise ValueError("更新包 SHA256 校验失败，已放弃写入；请重试或挂代理后重新下载")
        _say("解包与比对", 0, 0, "Unpacking and comparing")
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            if manifest_mode:
                pkg_ver = _zip_version(zf)
                if pkg_ver and version_key(pkg_ver) != version_key(str(info.get("latest") or "")):
                    raise ValueError(f"更新包版本 {pkg_ver} 与清单 {info.get('latest')} 不一致")
            picked = plan_from_zip(zf)
        if not picked:
            with _LOCK:
                STATE["result"] = {"count": 0, "changed": [], "backup": "", "restart_required": False}
                STATE["finished"] = time.time()
                STATE["running"] = False
                STATE["stage"] = "已是最新，无需写入"
                STATE["stage_en"] = "Already up to date; nothing to write"
            return
        stamp = BACKUP_ROOT / time.strftime("%Y%m%d-%H%M%S")
        stamp.mkdir(parents=True, exist_ok=True)
        got = _apply(picked, stamp)
        _say("收尾：核对版本信息", len(picked), len(picked), "Finalizing version info", unit="files")
        info = remote_info()
        record = {
            "previous_version": str(getattr(settings, "VERSION", "") or ""),
            "version": str(info.get("latest") or ""),
            "sha": str(info.get("sha") or info.get("sha256") or ""),
            "source": str(info.get("version_source") or ""),
            "applied_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "backup": str(stamp),
            "changed": got["changed"][:200],
        }
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        restart = bool(record["version"]) and version_key(record["version"]) != version_key(record["previous_version"])
        with _LOCK:
            STATE["result"] = {"count": got["count"], "changed": got["changed"],
                               "backup": str(stamp), "record": record, "restart_required": restart}
            STATE["finished"] = time.time()
            STATE["running"] = False
            STATE["stage"] = "写入完成，重启服务后生效" if restart else "写入完成"
            STATE["stage_en"] = "Write complete; restart to apply" if restart else "Write complete"
    except Exception as err:
        with _LOCK:
            STATE["error"] = f"{type(err).__name__}: {err}"
            STATE["running"] = False
            STATE["finished"] = time.time()
            STATE["stage"] = "失败"
            STATE["stage_en"] = "Failed"


def _runtime_busy() -> str:
    """跑片或下载中不替换代码：引擎子进程正读着这些文件。"""
    try:
        from .state import QUEUE, RUNTIME
        if RUNTIME.snapshot().get("running"):
            return "正在跑片"
        if QUEUE.snapshot().get("system_busy"):
            return "队列正在跑"
    except Exception:
        pass
    try:
        from . import envfix
        if envfix.STATE.get("running"):
            return "正在下载模型"
    except Exception:
        pass
    return ""


def start(force: bool = False) -> dict[str, typing.Any]:
    busy = _runtime_busy()
    if busy:
        raise ValueError(f"{busy}，先停下再更新")
    if not force:
        info = remote_info()
        latest = str(info.get("latest") or "")
        local = str(getattr(settings, "VERSION", "") or "")
        if version_key(latest) and version_key(latest) < version_key(local):
            raise ValueError(f"本地 v{local} 比远端 v{latest} 新（本地可能有还没推的改动）；"
                             "仍要按远端覆盖就勾选强制")
    with _LOCK:
        if STATE["running"]:
            raise ValueError("已经有一次更新在进行")
        STATE.update({"running": True, "stage": "准备中", "stage_en": "Getting ready", "done": 0, "total": 0,
                      "unit": "", "error": "", "result": None, "started": time.time(), "finished": 0.0})
    threading.Thread(target=_work, daemon=True).start()
    return {"ok": True, "started": True}


def _applied_ts(record: dict[str, typing.Any]) -> float:
    """记录里的写入时刻换算成时间戳；缺失或格式不对按 0 处理，视为历史记录。"""
    try:
        return time.mktime(time.strptime(str(record.get("applied_at") or ""), "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return 0.0


def status() -> dict[str, typing.Any]:
    with _LOCK:
        snap = dict(STATE)
    try:
        record = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        record = {}
    snap["record"] = record
    snap["restart_required"] = bool(record) and _applied_ts(record) > BOOT_TS
    return snap
