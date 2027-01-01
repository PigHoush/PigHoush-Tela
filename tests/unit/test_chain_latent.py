"""latent 中转链：段产物是 .safetensors，链尾才拼一次 mp4（1.0.16）。

背景（2026-12-28 实测）：`--extend <上一段.mp4>` 是像素锚点，每段要先解码再 VAE encode，
crf16 yuv420p（8bit 4:2:0）往返一次就让锚点掉 3.3 灰阶；17 拍链上锚点不断下移，
首帧 YAVG 71.1→60.6、接缝 psnr 37.6→35.1，末段肤色发蜡、白衬衫起彩斑。

改走 latent 中转后：4 段实测段间锚点 psnr 42.54/42.79/42.35（不衰减），
锚点亮度漂 -0.18/-0.04/-0.02 灰阶。这些用例锁住三件事：
① 每段都要求 latent_out；② 第 2 组起必须真的是续接（latent 抽不出末帧）；
③ 链尾 decode 的 overlap 与各组 `:39:tail` 对齐。
"""

import pathlib

import pytest

from app import chain


def test_latent_chain_flag_parsing():
    assert chain._latent_chain({"latent_chain": True}) is True
    assert chain._latent_chain({"latent_chain": "on"}) is True
    assert chain._latent_chain({"latent_chain": "latent"}) is True
    assert chain._latent_chain({"latent_chain": "off"}) is False
    assert chain._latent_chain({}) is False


def test_latent_chain_auto_only_for_all_extend():
    def auto(*groups, carry="first"):
        return chain._latent_chain({"latent_chain": "auto", "carry": carry, "groups": list(groups)})

    extend = {"prompt": "b", "mode": "extend"}
    assert auto({"prompt": "a"}, extend, {"prompt": "c", "mode": "extend"}) is True
    assert auto({"prompt": "a"}, {"prompt": "b", "mode": "first"}) is False
    assert auto({"prompt": "a"}, extend, {"prompt": "c"}) is False
    assert auto({"prompt": "a"}, {"prompt": "b", "mode": "extend", "link": False}) is False
    assert auto({"prompt": "a"}, extend, carry="none") is False
    assert auto({"prompt": "a"}) is False


def _fake_prepare(req):
    return {"effective": {"prompt": req.get("prompt", ""), "seconds": 20, "frames": 481,
                          "seed": req.get("seed"), "width": 1152, "height": 640,
                          "ref_images": []},
            "conflicts": []}


def test_plan_chain_marks_latent(monkeypatch):
    monkeypatch.setattr(chain.runner, "prepare", _fake_prepare)
    plan = chain.plan_chain({"latent_chain": True,
                             "groups": [{"prompt": "a"},
                                        {"prompt": "b", "mode": "extend", "extend_frames": 39}]})
    assert plan["latent"] is True
    assert plan["steps"][0]["latent"] is True
    assert plan["steps"][1]["latent"] is True
    assert plan["steps"][1]["extend_in"] is True


def test_plan_chain_auto_marks_extend_chain_latent(monkeypatch):
    monkeypatch.setattr(chain.runner, "prepare", _fake_prepare)
    plan = chain.plan_chain({"latent_chain": "auto",
                             "groups": [{"prompt": "a"},
                                        {"prompt": "b", "mode": "extend"}]})
    assert plan["latent"] is True
    assert all(step["latent"] for step in plan["steps"])


def test_plan_chain_latent_rejects_independent_group(monkeypatch):
    """latent 模式第 2 组必须续接：链上只有 .safetensors，抽不出末帧。"""
    monkeypatch.setattr(chain.runner, "prepare", _fake_prepare)
    with pytest.raises(ValueError, match="latent 模式下每段都要接上一段"):
        chain.plan_chain({"latent_chain": True,
                          "groups": [{"prompt": "a"}, {"prompt": "b"}]})


def test_plan_chain_latent_rejects_carry_none(monkeypatch):
    monkeypatch.setattr(chain.runner, "prepare", _fake_prepare)
    with pytest.raises(ValueError, match="carry=first"):
        chain.plan_chain({"latent_chain": True, "carry": "none",
                          "groups": [{"prompt": "a"}]})


def test_probe_latent_wire_uses_safetensors():
    """探针跟着模式走：latent 替身必须是 .safetensors，否则假绿灯。"""
    assert chain._probe_latent_wire({"extend_frames": 39}) == \
        ["__prev__.safetensors:39:tail"]


class _Run:
    def __init__(self, rc, stderr=""):
        self.returncode = rc
        self.stdout = ""
        self.stderr = stderr


def test_stitch_latents_argv(monkeypatch, tmp_path):
    """decode 的 argv：第 2 段起带 `:overlap=N`，overlap 与各组 extend_frames 对齐。"""
    seen = {}

    def fake_run(args, **kw):
        seen["args"] = args
        out = pathlib.Path(args[args.index("-o") + 1])
        out.write_bytes(b"x")
        return _Run(0)

    monkeypatch.setattr(chain.subprocess, "run", fake_run)
    out = tmp_path / "chain.mp4"
    engine = tmp_path / "tela.exe"
    engine.write_bytes(b"")
    st = chain._stitch_latents(["a.safetensors", "b.safetensors", "c.safetensors"],
                               out, [39, 39],
                               {"engine_path": str(engine), "models_dir": "M"},
                               {"crf": 16, "pix_fmt": "yuv420p"})
    args = seen["args"]
    assert args[1] == "decode"
    assert args[2] == "a.safetensors"
    assert args[3] == "b.safetensors:overlap=39"
    assert args[4] == "c.safetensors:overlap=39"
    assert st["ok"] is True


def test_stitch_latents_reports_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(chain.subprocess, "run",
                        lambda args, **kw: _Run(1, "boom"))
    engine = tmp_path / "tela.exe"
    engine.write_bytes(b"")
    st = chain._stitch_latents(["a.safetensors"], tmp_path / "x.mp4", [],
                               {"engine_path": str(engine), "models_dir": "M"}, {})
    assert st["ok"] is False
    assert st["rc"] == 1
