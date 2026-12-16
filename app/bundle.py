"""版本升级整包：只打代码、不碰配置与密钥。

排除：.venv / .git / outputs / logs / data/settings.json / data/history.json 等运行期文件。
"""

import re, time, zipfile
import pathlib, typing

from . import settings
from .paths import OUTPUTS, ROOT, ensure_dirs

INCLUDE_DIRS = ("app", "web", "docs", "tests")
INCLUDE_FILES = ("README.md", "requirements.txt", "run_tela.py", ".gitignore")
SKIP_DIR_NAMES = {"__pycache__", ".venv", ".git", "outputs", "logs", ".fixture"}

# 打包前先过一遍内容：宁可拦住一次，也不把密钥带出去
SECRET_EXTS = {".py", ".md", ".txt", ".json", ".js", ".html", ".bat", ".ps1", ".cfg", ".ini", ".yaml", ".yml"}
SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{20,}"),
    re.compile(r"(?i)(api[_-]?key|access[_-]?key|secret|token|password)\s*[=:]\s*[\"'][^\"']{16,}[\"']"),
)


def scan_secrets(files: list[pathlib.Path]) -> list[dict[str, typing.Any]]:
    """扫一遍要打的文件，返回疑似密钥的位置。

    `blocking=False` 的是测试目录里的示例/占位值（含 smoke / test / fake / dummy 字样），
    只提醒不拦；其余命中一律挡住打包。
    """
    hits: list[dict[str, typing.Any]] = []
    for f in files:
        if f.suffix.lower() not in SECRET_EXTS:
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except Exception as _fault:
            continue
        for pat in SECRET_PATTERNS:
            m = pat.search(text)
            if m:
                sample = m.group(0)
                rel = f.relative_to(ROOT).as_posix()
                placeholder = bool(re.search(r"(?i)smoke|test|fake|dummy|placeholder|example|xxxx", sample))
                hits.append({"file": rel,
                             "sample": sample[:6] + "…" + sample[-2:],
                             "blocking": not (placeholder or rel.startswith("tests/"))})
                break
    return hits


def _iter_files() -> list[pathlib.Path]:
    picked: list[pathlib.Path] = []
    for sub in INCLUDE_DIRS:
        base = ROOT / sub
        for p in (base.rglob("*") if base.exists() else ()):
            if p.is_file() and not any(part in SKIP_DIR_NAMES for part in p.relative_to(ROOT).parts):
                picked.append(p)
    for name in INCLUDE_FILES:
        f = ROOT / name
        if f.exists():
            picked.append(f)
    return picked


def _safe_name(name: str) -> str:
    """用户给的名字只当前缀，别让它带路径或丢掉 .zip。"""
    stem = pathlib.Path(str(name or "")).name
    for ch in '\\/:*?"<>|':
        stem = stem.replace(ch, "_")
    stem = stem.strip().rstrip(".")
    if stem.lower().endswith(".zip"):
        stem = stem[:-4].strip()
    return stem


def build(name: str = "") -> dict[str, typing.Any]:
    ensure_dirs()
    from .paths import UPS
    UPS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%m%d_%H%M%S")
    tag = f"PigHoush-Tela-{settings.VERSION}-{stamp}"
    prefix = _safe_name(name)
    if prefix:
        tag = f"{prefix}-{settings.VERSION}-{stamp}"
    out_dir = OUTPUTS / "bundles"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{tag}.zip"
    files = _iter_files()
    leaked = [h for h in scan_secrets(files) if h.get("blocking")]
    if leaked:
        # 有疑似真密钥就整包不出，把位置交回去让人自己看
        return {'ok': False, "error": "检出疑似密钥，已中止打包",
                "hits": leaked, "count": len(leaked), "version": settings.VERSION}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, f.relative_to(ROOT).as_posix())
        # 附带一份升级说明，别让升级方覆盖自己的配置
        note = (
            "升级步骤：\n"
            "1. 解压覆盖到你的 PigHoush Tela 目录（不会带 settings.json / history.json，你的配置不会被覆盖）\n"
            "2. 若已有 .venv 直接复用；没有就 python -m venv .venv 后 pip install -r requirements.txt\n"
            "3. 启动：.venv\\Scripts\\python.exe run_tela.py --port 17861\n"
            f"4. 本包版本：{settings.VERSION}\n"
        )
        zf.writestr("升级说明.txt", note)
    return {'ok': True, "name": out.name, "path": str(out),
            "size": out.stat().st_size, "files": len(files),
            "version": settings.VERSION}
