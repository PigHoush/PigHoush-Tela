"""拆词与 AI 写词：窗数、帧数一律本地算，LLM 只负责写正文；没 key 就降级不阻断。"""

import json, math, re
from urllib import request as webget
import typing

from . import settings
from .paths import FPS, snap_frames

SECTION_SPLIT = "||"
ONE_WINDOW = 1


def windows_for(frames: int, window_frames: int) -> int:
    if window_frames <= 0 or frames <= 0:
        return ONE_WINDOW
    return max(1, math.ceil((frames - window_frames) / window_frames) + 1)


def _checks(text: str, expect_sections: int) -> list[dict[str, typing.Any]]:
    findings: list[dict[str, typing.Any]] = []
    lines = [ln.rstrip() for ln in text.splitlines()]
    bare = [ln for ln in lines if SECTION_SPLIT in ln and ln.strip() != SECTION_SPLIT]
    if bare:
        findings.append({"level": "error", "code": "E_PIPE_NOT_ALONE",
                    "message": "|| 必须独占一行，不能挤在正文里", "count": len(bare)})
    single = [ln for ln in lines if re.search(r"(?<!\|)\|(?!\|)", ln)]
    if single:
        findings.append({"level": "error", "code": "E_SINGLE_PIPE",
                    "message": "出现单竖线 |，只允许 ||", "count": len(single)})
    sections = [s for s in text.split("\n" + SECTION_SPLIT + "\n")]
    if expect_sections and len(sections) != expect_sections:
        findings.append({"level": "warn", "code": "W_SECTIONS",
                    "message": f"分镜要求 {expect_sections} 段，当前 {len(sections)} 段"})
    empty = [i + 1 for i, s in enumerate(sections) if not s.strip()]
    if empty:
        findings.append({"level": "error", "code": "E_SECTION_EMPTY",
                    "message": f"第 {empty} 段是空的"})
    return findings


def _llm_body(s: settings.Settings, prompt: str, index: int, total: int) -> str | None:
    if not (s.llm.endpoint and s.llm.api_key):
        return str() or None
    turns = [
        {"role": "system", "content": "你是分镜写词助手。只输出这一段画面描述正文，"
                                      "不要输出分隔符、不要编号、不要解释。"},
        {"role": "user", "content": f"总时长镜头共 {total} 段，这是第 {index + 1} 段。"
                                    f"原始意图：{prompt}"},
    ]
    body = {"model": s.llm.model or "default", "messages": turns, "temperature": 0.7}
    req = webget.Request(
        s.llm.endpoint.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {s.llm.api_key}"},
        method=("POST"))
    try:
        with webget.urlopen(req, timeout=60) as resp:
            raw = json.loads(resp.read() or b"{}")
        return (raw.get("choices") or [{}])[0].get("message", {}).get("content", "").strip() or None
    except Exception as _fault:
        return str() or None


def split_prompt(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    s = settings.load()
    prompt = str(payload.get("prompt", "") or "").strip()
    seconds = float(payload.get("seconds", 0) or 0)
    window_frames = int(payload.get("window_frames", 0) or 0)
    sections_expected = int(payload.get("sections", 0) or 0)

    f_count = snap_frames(seconds) if seconds > 0 else 0
    total = windows_for(f_count, window_frames) if window_frames else max(1, int(payload.get("windows", 1) or 1))

    bodies: list[str] = []
    degraded = False
    for i in range(total):
        got = _llm_body(s, prompt, i, total) if payload.get("use_llm", True) else None
        if got:
            bodies.append(got)
        else:
            bodies.append(prompt)
            degraded = True

    text = ("\n" + SECTION_SPLIT + "\n").join(bodies)
    payload: dict[str, typing.Any] = {
        'ok': True,
        "frames": f_count,
        "seconds": round(f_count / FPS, 2),
        "windows": total,
        "degraded": degraded,
        "degraded_reason": "" if not degraded else ("没配 LLM，正文回退原文；窗数/帧数/分隔符仍由本地算" if not (s.llm.endpoint and s.llm.api_key) else "LLM 调用失败，回退原文"),
        "text": str(text),
        "checks": _checks(text, sections_expected),
    }
    return payload


def analyze_media(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """识别角色外观 / 原视频主体：看图看片是模型的活，本地只负责把素材交上去。

    页面按「角色图」「引导片」两个入口调同一个接口，字段名各是 role_image / guide_video；
    回包按页面读的键名给（role_desc / char_type / view_mode / target_desc / shot_note）。
    """
    import base64
    import pathlib as _path

    from . import media as mediakit

    kind = str(payload.get("kind", "") or "")
    raw = (payload.get("path") or payload.get("role_image") or payload.get("guide_video")
           or payload.get("image") or "")
    if not raw:
        return {'ok': False, "error": "先选一张角色图或一段引导片"}
    path = _path.Path(str(raw)).expanduser()
    if not path.is_file():
        return {'ok': False, "error": f"素材不在了：{path}"}
    info = mediakit.probe(str(path))
    if info.get("ok") is not True:
        return {'ok': False, "error": info.get("error", "探测失败")}

    s = settings.load()
    if not (s.llm.endpoint and s.llm.api_key):
        return {'ok': False, "error": "识别要配大模型：先在右上角设置里填接口地址与 Key（本地 Ollama 可留空 Key）"}

    if kind == "":
        kind = "role" if mediakit.kind_of(path.name) == "image" else "video"

    if kind == "role":
        prompt = ("看这张角色参考图，只输出 JSON，不要解释："
                  '{"role_desc":"中文描述人物外形、发型、服装、气质","char_type":"realistic|cartoon_3d|anime",'
                  '"view_mode":"single|dual|triple|multi","is_turnaround":true|false,'
                  '"multi_person":true|false,"extra_desc":"图里除主角外的服饰道具补充，没有就空字符串"}')
        extra = payload.get("extra_images") or []
    else:
        prompt = ("看这段视频的画面，只输出 JSON，不要解释："
                  '{"target_desc":"中文描述主体、动作、场景、镜头","shot_note":"一句拍摄提示，例如机位与节奏"}')
        extra = []
    content: list[dict[str, typing.Any]] = [{"type": "text", "text": prompt}]
    if mediakit.kind_of(path.name) == "image":
        try:
            data = base64.b64encode(path.read_bytes()).decode()
            suffix = path.suffix.lower().lstrip(".") or "png"
            content.append({"type": "image_url",
                            "image_url": {"url": f"data:image/{suffix};base64,{data}"}})
        except Exception as _fault:
            pass
    for one in extra[:2]:
        try:
            p = _path.Path(str(one)).expanduser()
            data = base64.b64encode(p.read_bytes()).decode()
            content.append({"type": "image_url",
                            "image_url": {"url": f"data:image/{p.suffix.lower().lstrip('.') or 'png'};base64,{data}"}})
        except Exception as _fault:
            pass
    if mediakit.kind_of(path.name) != "image":
        content.append({"type": "text", "text": f"文件名线索：{path.name}"})

    body = {"model": s.llm.model or "default",
            "messages": [{"role": "user", "content": content}], "temperature": 0.3}
    req = webget.Request(
        s.llm.endpoint.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {s.llm.api_key}"},
        method="POST")
    try:
        with webget.urlopen(req, timeout=90) as resp:
            raw_body = json.loads(resp.read() or b"{}")
        text = (raw_body.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
    except Exception as err:
        return {'ok': False, "error": f"大模型没回话：{err}"}

    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text).strip()
    hit = re.search(r"\{.*\}", text, re.S)
    got: dict[str, typing.Any] = {}
    if hit:
        try:
            got = json.loads(hit.group(0))
        except Exception as _fault:
            got = {}
    answer: dict[str, typing.Any] = {'ok': True, "path": str(path), "kind": kind,
                                     "width": info.get("width"), "height": info.get("height"),
                                     "raw": text[:600]}
    if kind == "role":
        answer.update({
            "role_desc": str(got.get("role_desc") or "").strip(),
            "char_type": str(got.get("char_type") or "").strip(),
            "view_mode": str(got.get("view_mode") or "").strip(),
            "is_turnaround": bool(got.get("is_turnaround")),
            "multi_person": bool(got.get("multi_person")),
            "extra_desc": str(got.get("extra_desc") or "").strip(),
            "extra_count": len(extra),
        })
    else:
        answer.update({"target_desc": str(got.get("target_desc") or "").strip(),
                       "shot_note": str(got.get("shot_note") or "").strip()})
    if not (got.get("role_desc") or got.get("target_desc")):
        return {'ok': False, "error": f"模型没给出可用的描述：{text[:120]}"}
    return answer


def simple_ai(payload: dict[str, typing.Any], mode: str) -> dict[str, typing.Any]:
    """写词 / 润色：有 key 走模型，没 key 原样返回并标记降级，绝不阻断提交。

    页面发的是 raw_text / user_text（三个按钮各用各的字段名），回包统一给 prompt，
    顺手留一份 text 给老调用点。
    """
    s = settings.load()
    text = str(payload.get("prompt") or payload.get("raw_text") or payload.get("user_text") or "").strip()
    if text == "":
        return {'ok': False, "error": "提示词为空"}
    if not (s.llm.endpoint and s.llm.api_key):
        return {'ok': True, "degraded": True, "text": text, "prompt": text,
                "degraded_reason": "没配 LLM，原文返回"}
    got = _llm_body(s, text, 0, 1)
    if not got:
        return {'ok': True, "degraded": True, "text": text, "prompt": text,
                "degraded_reason": "LLM 调用失败，原文返回"}
    return {'ok': True, "degraded": False, "text": got, "prompt": got, "mode": mode}
