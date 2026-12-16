"""文本精炼器驻留（--refiner-residency）：引擎 0.5.21 起才有的开关。

引擎只认 auto / host；host 把精炼器放系统内存（约 1.5 GiB），换出约 1.5 GiB 显存。
页面留 auto 时命令行里不能出现这个参数，否则等于每片都替用户做了决定。
"""

from app.jobkit import flags


def _argv(eff):
    return [x for sw in flags.T_SWITCHES for x in flags._one(eff, sw)]


def test_auto_is_not_sent():
    assert _argv({"refiner_residency": "auto"}) == []


def test_blank_is_not_sent():
    assert _argv({"refiner_residency": ""}) == []
    assert _argv({}) == []


def test_host_is_sent_with_value():
    assert _argv({"refiner_residency": "host"}) == ["--refiner-residency", "host"]


def test_switch_is_unique():
    caught = [sw.flag for sw in flags.T_SWITCHES if sw.flag == "--refiner-residency"]
    assert caught == ["--refiner-residency"]