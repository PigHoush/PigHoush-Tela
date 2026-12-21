"""环境体检清单必须带英文副本（i18n 3c 第九批）。

体检条目是后端吐的，前端切英文时取 `*_en` 字段，没有就退回中文原文。
所以任何一条新加的诊断都得把 title_en / fix_en / detail_en 一起给出，
否则英文界面会半中半英。这里按「空环境」把错项全逼出来，逐项验。
"""
import re
import types

import pytest

import app.envfix as envfix
import app.envprobe as envprobe


CJK = re.compile(r"[\u4e00-\u9fff]")


@pytest.fixture()
def broken_env(monkeypatch):
    """把本机当成什么都没有：没显卡、没引擎、没 ffmpeg、没 cublas、运行库缺、doctor 挂。"""
    fake = types.SimpleNamespace(
        engine_path=r"Z:\\definitely\\missing\\tela.exe",
        ffmpeg_dir="",
        models_dir="",
    )
    monkeypatch.setattr(envfix.settings, "load", lambda: fake)
    monkeypatch.setattr(envfix.doctorinfo, "catalogs", lambda: {"checkpoints": []})
    monkeypatch.setattr(envfix.doctorinfo, "report", lambda: {"report": None, "error": "boom"})
    monkeypatch.setattr(envfix, "find_cublas", lambda: None)
    monkeypatch.setattr(envfix, "load_index", lambda: [])
    monkeypatch.setattr(envprobe, "_gpus", lambda: [])
    monkeypatch.setattr(envprobe, "_find_ffmpeg", lambda *a, **k: "")
    return envfix.plan()


def test_every_item_has_english_title(broken_env):
    items = broken_env["items"]
    assert items, "空环境应当至少吐出一条错项"
    missing = [it["code"] for it in items if not str(it.get("title_en") or "").strip()]
    assert not missing, f"这些条目的 title 没有英文副本：{missing}"


def test_english_title_is_not_chinese(broken_env):
    zh = [it["code"] for it in broken_env["items"] if CJK.search(str(it.get("title_en") or ""))]
    assert not zh, f"title_en 里还有中文：{zh}"


def test_fixable_item_carries_english_steps(broken_env):
    """有 fix 就必须有 fix_en —— 否则「复制指引」复制出来还是中文。"""
    missing = [it["code"] for it in broken_env["items"]
               if str(it.get("fix") or "").strip() and not str(it.get("fix_en") or "").strip()]
    assert not missing, f"这些条目的 fix 没有英文副本：{missing}"


def test_chinese_detail_carries_english_copy(broken_env):
    """detail 是给人看的一句话（路径、显卡名这类纯数据除外），带中文就得给英文版。"""
    missing = [it["code"] for it in broken_env["items"]
               if CJK.search(str(it.get("detail") or "")) and not str(it.get("detail_en") or "").strip()]
    assert not missing, f"这些条目的 detail 有中文却没有 detail_en：{missing}"


def test_codes_are_stable(broken_env):
    """code 是前端和文档的锚点，别随手改名。"""
    codes = {it["code"] for it in broken_env["items"]}
    assert {"E_GPU", "E_ENGINE", "E_FFMPEG", "E_DOCTOR"} <= codes
