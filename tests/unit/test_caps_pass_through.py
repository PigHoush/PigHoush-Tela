"""整片级七项必须真的进命令行。

这组能力在 uiadapter 里都有值，但 plan 组 effective 时漏透传过一次：
页面上能点、请求里也有，命令里却一个参数都不出现（静默失效，不报错也不提示）。
所以这里不看 effective，直接查 argv。
"""

from app.jobkit.plan import build_argv, normalize_video

CFG = {"models_dir": "E:\\ComfyUI-MiniMaxH3Director\\ComfyUI\\models",
       "default_aspect": "16:9", "default_mp": "0.6"}


def _argv(extra):
    req = {"mode": "video", "seconds": 5, "aspect": "16:9", "mp": "0.6",
           "prompt": "a person walks", **extra}
    eff = normalize_video(req, CFG, [])["effective"]
    return build_argv(eff, CFG, "prompt.txt", "out.mp4")


def test_extends_and_latent_upscaler_reach_argv():
    argv = _argv({"extends": ["D:/prev.mp4:39:soft"],
                  "latent_upscaler": "minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors:x1.5"})
    assert "--extend" in argv
    assert argv[argv.index("--extend") + 1] == "D:/prev.mp4:39:soft"
    assert "--latent-upscaler" in argv


def test_control_guidance_slg_dial_metadata_from_reach_argv():
    argv = _argv({
        "controlnet": "controlnet_h3.safetensors",
        "control": "D:/ctrl.png",
        "guidance": "tcfg",
        "slg": "3:scale=0.5",
        "dials": ["mood:1.2", "speed:0.8:hold"],
        "metadata": "embed",
        "render_spec_from": "D:/prev.mp4",
    })
    assert "--controlnet" in argv and "--control" in argv
    assert "--guidance" in argv
    assert "--slg" in argv
    assert argv.count("--dial") == 2
    assert "--metadata" in argv
    assert "--from" in argv
