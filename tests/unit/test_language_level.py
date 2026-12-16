"""把声明的 `requires-python = ">=3.11"` 钉住：源码不许用 3.11 之后才有的语法。

只查语法，不查标准库 API（那些靠代码评审）。作用是在 CI 上先于真机实测
拦下 `match` / PEP 695 之类“本地 3.13 能跑、别人 3.11 装不上”的写法。
"""

import ast
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
TARGET = (3, 11)


def _sources():
    files = sorted((ROOT / "app").rglob("*.py"))
    files.append(ROOT / "run_tela.py")
    files += sorted((ROOT / "tests").rglob("*.py"))
    return files


@pytest.mark.parametrize("path", _sources(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_source_parses_with_py311_grammar(path):
    ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=TARGET)


def test_no_pep695_type_aliases():
    """PEP 695（type X = ... / class C[T]）是 3.12 才有的，3.11 直接语法错误。"""
    offenders = []
    for path in _sources():
        tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=TARGET)
        for node in ast.walk(tree):
            if type(node).__name__ in ("TypeAlias", "TypeVar", "ParamSpec", "TypeVarTuple"):
                offenders.append(path)
                break
    assert not offenders, f"这些文件用了 3.12+ 的泛型语法：{offenders}"