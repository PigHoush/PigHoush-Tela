"""版本号单一来源：代码、工程元数据、页面显示、静态资源破缓存四者不许各说各话。

踩过的坑：只改 `app/settings.py` 的 VERSION，页面 `#appVerTag` 写死旧值；
或者改了 CSS 忘了升 `?v=`，用户看到的是缓存里的旧样式，白排查半天。
"""

import pathlib
import re
import tomllib

import pytest

from app.settings import VERSION

ROOT = pathlib.Path(__file__).resolve().parents[2]
INDEX = ROOT / "web" / "index.html"


def _pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_version_looks_like_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION), VERSION


def test_pyproject_version_matches_code():
    assert _pyproject()["project"]["version"] == VERSION


def test_page_ver_tag_matches_code():
    html = INDEX.read_text(encoding="utf-8")
    m = re.search(r'id="appVerTag">\s*v?([\d.]+)', html)
    assert m, "页面里没有 #appVerTag"
    assert m.group(1) == VERSION, "页面版本标签和 VERSION 不一致"


def test_static_refs_all_carry_cache_busting_version():
    """静态资源要带 `?v=<VERSION>`，只查「有没有 ?v=」不算数。

    实测踩过：0.14.90 之后 CSS/JS 一路改到 0.15.27，`?v=` 却一直停在 0.14.90，
    老浏览器缓存下来的旧样式让「改了看不出变化」反复出现，而当时的测试只查有没有 ?v=，
    一路放行。所以这里查等于当前版本号。
    """
    html = INDEX.read_text(encoding="utf-8")
    refs = re.findall(r'(?:href|src)="(/ui/static/[^"?]+)(\?v=[^"]*)?', html)
    assert refs, "页面里没找到静态资源引用"
    # 共享的 pighoush/ 那几份 CSS/JS 跟着 APP 版本走：改样式基本都在这些文件里。
    # groups.html / splitter.html 是独立子页，用的是手写的内容戳（改了内容才换），
    # 这类只要求非空，不强求等于 VERSION。
    shared = f"?v={VERSION}"
    bad = []
    for path, query in refs:
        if path.startswith("/ui/static/pighoush/"):
            if query != shared:
                bad.append(f"{path}{query or ''}（应为 {shared}）")
        elif not query or query in ("?v=", "?"):
            bad.append(f"{path}（没带内容戳，会吃缓存）")
    assert not bad, "这些静态资源的破缓存版本不对：" + "；".join(bad)


def test_requirements_pin_exact_versions():
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    loose = [s for s in (line.strip() for line in lines)
             if s and not s.startswith("#") and "==" not in s]
    assert not loose, f"requirements.txt 里还有没锁版本的行：{loose}"


def test_lock_file_covers_runtime_deps():
    lock = (ROOT / "requirements.lock.txt").read_text(encoding="utf-8")
    for name in ("fastapi", "uvicorn", "python-multipart"):
        assert re.search(rf"^{name}==", lock, re.M), f"依赖快照里缺 {name}"


def test_requires_python_is_declared():
    spec = _pyproject()["project"]["requires-python"]
    assert spec.startswith(">="), spec