"""整链种子策略三档：fixed / increment / random。

口径与 `app/runner.py` 的 `batch_spec` / `seed_for` 完全一致——同一件事两种写法各自
漂移是上一轮的教训。老页面只发 `vary_seed` 布尔，这里靠 `_seed_mode` 兜回枚举。
"""

import pytest

from app.chain import _apply_seed, _seed_mode


@pytest.mark.parametrize("raw,expect", [
    ("fixed", "fixed"), ("increment", "increment"), ("random", "random"),
    ("  RANDOM ", "random"), ("same", "fixed"), ("weird", "increment"),
])
def test_explicit_mode(raw, expect):
    assert _seed_mode({"seed_mode": raw}) == expect


def test_legacy_vary_seed_true_is_increment():
    assert _seed_mode({"vary_seed": True}) == "increment"


def test_legacy_vary_seed_false_is_fixed():
    """老页面不勾就保持旧行为：各组同一个种子。"""
    assert _seed_mode({"vary_seed": False}) == "fixed"


def test_missing_everything_is_fixed():
    assert _seed_mode({}) == "fixed"


def test_empty_mode_string_falls_back_to_legacy():
    assert _seed_mode({"seed_mode": "  ", "vary_seed": True}) == "increment"


def test_explicit_mode_beats_legacy_flag():
    assert _seed_mode({"seed_mode": "fixed", "vary_seed": True}) == "fixed"


# ---- 三档落到 req["seed"] ----

def test_increment_by_index():
    req = {"seed": 100}
    _apply_seed(req, {}, 4, "increment")
    assert req["seed"] == 104


def test_fixed_keeps_base():
    req = {"seed": 100}
    _apply_seed(req, {}, 4, "fixed")
    assert req["seed"] == 100


def test_random_first_group_keeps_base():
    req = {"seed": 100}
    _apply_seed(req, {}, 0, "random")
    assert req["seed"] == 100


@pytest.mark.parametrize("index", [1, 5, 9])
def test_random_later_groups_differ(index):
    req = {"seed": 100}
    _apply_seed(req, {}, index, "random")
    assert req["seed"] != 100
    assert 1 <= req["seed"] <= 2 ** 31 - 1


def test_random_is_not_repeating_within_a_chain():
    """同一条链上各组的随机值不该扎堆（扎堆说明没真随）。"""
    seen = set()
    for i in range(1, 6):
        req = {"seed": 100}
        _apply_seed(req, {}, i, "random")
        seen.add(req["seed"])
    assert len(seen) >= 4


def test_group_seed_respected_in_every_mode():
    for mode in ("fixed", "increment", "random"):
        req = {"seed": 100}
        assert _apply_seed(req, {"seed": 7}, 3, mode) is None
        assert req["seed"] == 100


def test_engine_random_base_stays_engine_random():
    """-1 是引擎自己抽种子，fixed / increment 都不该动它。"""
    for mode in ("fixed", "increment"):
        req = {"seed": -1}
        _apply_seed(req, {}, 3, mode)
        assert req["seed"] == -1


def test_junk_base_is_left_alone():
    for mode in ("increment", "random"):
        req = {"seed": "abc"}
        _apply_seed(req, {}, 3, mode)
        assert req["seed"] == "abc"
