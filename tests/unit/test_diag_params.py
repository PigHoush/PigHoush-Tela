"""诊断的 code + params 与页面模板必须对得上：两边任何一侧改动都要在这里报出来。"""

import pathlib
import re

import pytest

from app.jobkit.diag import Diagnosis

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLAN = ROOT / "app" / "jobkit" / "plan.py"
HTML = ROOT / "web" / "index.html"


def _plan_params() -> dict[str, set[str]]:
    """plan.py 里带 params= 的诊断：code -> 参数名集合"""
    src = PLAN.read_bytes().decode("utf-8")
    out: dict[str, set[str]] = {}
    for m in re.finditer(r"Diagnosis\(", src):
        st = m.start()
        j, depth = st + len("Diagnosis"), 0
        while j < len(src):
            ch = src[j]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        call = src[st:j + 1]
        if "params={" not in call:
            continue
        code = re.search(r'"(E_[A-Z0-9_]+|W_[A-Z0-9_]+|I_[A-Z0-9_]+)"', call)
        if not code:
            continue
        keys = set(re.findall(r'"([a-z_]+)": f"', call))
        out.setdefault(code.group(1), set()).update(keys)
    return out


def _tpl_placeholders() -> dict[str, set[str]]:
    """页面 DIAG_EN_TPL 的 code -> 占位名集合"""
    src = HTML.read_bytes().decode("utf-8")
    st = src.index("const DIAG_EN_TPL = {")
    en = src.index("const FIX_EN = {", st)
    body = src[st:en]
    out: dict[str, set[str]] = {}
    for m in re.finditer(r"  '([EWI]_[A-Z0-9_]+)': '([^']*)',", body):
        out[m.group(1)] = set(re.findall(r"\{(\w+)\}", m.group(2)))
    return out


def test_as_dict_carries_params():
    d = Diagnosis("error", "E_SHOT_SNAP", "句子", {"frames": 5}, params={"idx": "2", "frames": "120"})
    row = d.as_dict()
    assert row["params"] == {"idx": "2", "frames": "120"}
    assert row["message"] == "句子"      # 句子仍是中文成品，参数只作补充
    assert row["code"] == "E_SHOT_SNAP"


def test_as_dict_omits_empty_params():
    row = Diagnosis("warn", "W_NO_MODELS_DIR", "没有模型目录").as_dict()
    assert "params" not in row


@pytest.mark.parametrize("code", sorted(_plan_params()))
def test_template_placeholders_are_all_filled(code):
    tpl = _tpl_placeholders().get(code)
    if tpl is None:
        pytest.skip(f"{code} 还没有英文模板")
    missing = tpl - _plan_params()[code]
    assert not missing, f"{code} 模板要的 {sorted(missing)} 后端没给"


def test_every_params_code_has_template():
    tpl = _tpl_placeholders()
    no_template = sorted(set(_plan_params()) - set(tpl))
    assert not no_template, f"这些 code 有参数却没有英文模板：{no_template}"
