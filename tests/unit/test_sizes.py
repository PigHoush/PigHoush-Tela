"""尺寸档位：页面下拉显示的尺寸与命令里发的尺寸必须同源。

这两张表（SIZE_TABLE / IMAGE_SIZE_TABLE）如果和前端写的不一致，
结果就是“页面写 2048×2048、命令发 1984×1984”，跑出来的片子尺寸不对还没人报错。
"""

import pytest

from app.jobkit.plan import (ASPECTS, IMAGE_MP_TIERS, IMAGE_SIZE_TABLE, SIZE_TABLE, resolve_image_size,
                             resolve_size, size_map, image_size_map)


def test_explicit_size_wins():
    assert resolve_size("16:9", "0.7", "1280x720") == (1280, 720)
    assert resolve_size("16:9", "0.7", "1280X720") == (1280, 720)


def test_broken_explicit_size_falls_back_to_table():
    assert resolve_size("16:9", "0.7", "abc") == resolve_size("16:9", "0.7")
    assert resolve_size("16:9", "0.7", "0x0") == resolve_size("16:9", "0.7")


@pytest.mark.parametrize("aspect", sorted(ASPECTS))
@pytest.mark.parametrize("mp", sorted(SIZE_TABLE))
def test_every_table_cell_is_a_usable_size(aspect, mp):
    w, h = resolve_size(aspect, mp)
    assert w > 0 and h > 0
    # 官方档位一律 32 对齐（不是 64：640×352、672×1216 这类尾数就是 32）
    assert w % 32 == 0 and h % 32 == 0
    assert w * h >= 200_000


def test_table_values_are_stable_and_cache_free():
    # 同一个参数永远同一个结果，页面预检和真正提交才不会各算一套
    assert resolve_size("16:9", "0.7") == resolve_size("16:9", "0.7")
    table = size_map()
    for aspect, row in table.items():
        assert set(row) == set(SIZE_TABLE)
        for mp, text in row.items():
            w, h = (int(x) for x in text.split("x"))
            assert (w, h) == resolve_size(aspect, mp)


@pytest.mark.parametrize("aspect", ["21:9", "2:1", "3:2", "2:3"])
def test_unlisted_aspect_falls_back_to_area_formula(aspect):
    # 这些画幅没有官方档，按目标像素量推，误差控制在 3% 以内
    w, h = resolve_size(aspect, "0.7")
    target = 0.7 * 1_000_000
    assert w * h >= target * 0.97
    assert w * h <= target * 1.6
    assert w % 64 == 0 and h % 64 == 0


@pytest.mark.parametrize("aspect", ["9:16", "3:4", "16:9", "1:1"])
@pytest.mark.parametrize("mp", IMAGE_MP_TIERS)
def test_image_tiers_match_published_table(aspect, mp):
    w, h = resolve_image_size(aspect, mp)
    assert f"{w}x{h}" == IMAGE_SIZE_TABLE[aspect][mp]


def test_unknown_image_tier_degrades_to_smallest():
    # 认不出的档位按 4MP 走，别悄悄放大到 16MP 把显存打爆
    assert resolve_image_size("1:1", "99mp") == resolve_image_size("1:1", "4mp")
    assert resolve_image_size("1:1", "") == resolve_image_size("1:1", "4mp")


def test_unlisted_image_aspect_uses_area_formula():
    w, h = resolve_image_size("21:9", "8mp")
    assert w % 64 == 0 and h % 64 == 0
    assert w * h >= 8_000_000 * 0.9


def test_image_size_map_is_a_copy_of_the_table():
    got = image_size_map()
    got["1:1"]["4mp"] = "1x1"
    assert IMAGE_SIZE_TABLE["1:1"]["4mp"] != "1x1"