"""素材生效范围：参考图/视频限定到某几窗，音频只取其中一段。

引擎写法（`tela render --help`）：
- `--ref <path>[:<size>][:w<range>]`，range 是 0-based 窗号，`3` / `0-3` / `0,3` 三种
- `--audio <path>:<start>-<end>`

页面上的输入是顺手写的一行字，这里负责把它变成引擎认的样子，写错了就明确说错在哪。
"""

import re
import typing

# 窗号只认这三种：单个、闭区间、逗号并列（并列内部也用逗号，所以多槽位之间用分号隔开）
_WIN_RANGE = re.compile(r"^\d+(?:\s*-\s*\d+\s*|\s*,\s*\d+\s*)*$")
_SPAN = re.compile(r"^(\d+(?:\.\d+)?)\s*[-~到]\s*(\d+(?:\.\d+)?)$")


def parse_ref_windows(raw: typing.Any) -> dict[int, str]:
    """`1=0-3; 3=5` → `{1: "0-3", 3: "5"}`；槽位号从 1 起，和 Picture 1..N 对得上。"""
    out: dict[int, str] = {}
    text = str(raw or "").strip()
    if not text:
        return out
    for chunk in re.split(r"[;；\s]+", text):
        if not chunk:
            continue
        if "=" not in chunk:
            raise ValueError(f"「{chunk}」要写成 槽位=窗范围，例如 1=0-3")
        slot, rng = chunk.split("=", 1)
        slot = re.sub(r"^(?:picture|video|image|audio)\s*", "", slot.strip().lower()).strip()
        if not slot.isdigit():
            raise ValueError(f"「{slot}」不是槽位号：写 1、2、3… 表示第几张")
        num = int(slot)
        if num < 1:
            raise ValueError(f"槽位号从 1 起，「{slot}」不对")
        rng = rng.strip().replace(" ", "")
        if not _WIN_RANGE.match(rng):
            raise ValueError(f"窗范围「{rng}」只接受 3 / 0-3 / 0,3 这几种写法")
        out[num] = rng
    return out


def parse_span(raw: typing.Any) -> str:
    """`12.5-18` → `12.5-18`；空就返回空串（= 整条音频）。"""
    text = str(raw or "").strip().replace("，", "-").replace("～", "-")
    if not text:
        return ""
    found = _SPAN.match(text)
    if not found:
        raise ValueError(f"音频片段「{text}」要写成 起-止 秒，例如 12.5-18")
    start, end = float(found.group(1)), float(found.group(2))
    if end <= start:
        raise ValueError("音频片段的结束要大于开始")
    return f"{start:g}-{end:g}"


_SIZE = re.compile(r"^(\d+(?:\.\d+)?)mp$|^(\d+)\s*[xX×]\s*(\d+)$")


def parse_size(raw: typing.Any) -> str:
    """参考图像素档：`0.92mp` 或 `768x1344`；空 = 引擎默认。"""
    text = str(raw or "").strip().lower()
    if not text:
        return ""
    found = _SIZE.match(text)
    if not found:
        raise ValueError(f"参考图像素档「{text}」要写成 0.92mp 或 768x1344")
    if found.group(1):
        return f"{float(found.group(1)):g}mp"
    return f"{int(found.group(2))}x{int(found.group(3))}"


def scan_assets(payload: dict[str, typing.Any]) -> tuple[dict[int, str], str, str, list[str]]:
    """一次解析三项，返回 (窗号表, 音频片段, 像素档, 错误话术)。

    写错不在这里抛：页面有预览和体检两道关，错误要作为诊断显示出来，
    而不是让整个请求变成 500。真正拦提交由 plan 的诊断负责。
    """
    notes: list[str] = []
    wins: dict[int, str] = {}
    span = ""
    size = ""
    try:
         wins = parse_ref_windows(payload.get("ref_windows"))
    except ValueError as err:
        notes.append(str(err))
    try:
        span = parse_span(payload.get("audio_span"))
    except ValueError as err:
        notes.append(str(err))
    try:
        size = parse_size(payload.get("ref_size"))
    except ValueError as err:
        notes.append(str(err))
        size = ""
    return wins, span, size, notes


def with_window(spec: str, slot: int, wins: dict[int, str]) -> str:
    """给第 slot 个槽位的参考串补上 `:w<range>`（该槽位没写在输入里就原样返回）。"""
    rng = wins.get(slot)
    return f"{spec}:w{rng}" if rng else spec


_SLOT_LIST = re.compile(r"^\d+(?:\s*[-~到]\s*\d+)?(?:\s*[,，]\s*\d+)*$")


def parse_prompt_only(raw: typing.Any) -> set[int]:
    """`1,3` → `{1,3}`：这些槽位的参考图只进提示词编码器，不落 VAE latent（引擎的 `:prompt`）。"""
    text = str(raw or "").strip()
    if not text:
        return set()
    out: set[int] = set()
    for chunk in re.split(r"[;；\s]+", text):
        if not chunk:
            continue
        if not _SLOT_LIST.match(chunk):
            raise ValueError(f"「{chunk}」只接受槽位号，写 1 或 1,3；范围写 1-3")
        for part in re.split(r"[,，]", chunk):
            part = part.strip()
            if "-" in part or "~" in part or "到" in part:
                head, tail = re.split(r"[-~到]", part, maxsplit=1)
                start, end = int(head), int(tail)
                if end < start:
                    raise ValueError(f"槽位范围「{part}」的结束比开始还小")
                out.update(range(start, end + 1))
            else:
                out.add(int(part))
    if 0 in out:
        raise ValueError("槽位号从 1 起，「0」不对")
    return out


def with_prompt(spec: str, slot: int, prompt_only: set[int]) -> str:
    """给列进「只进提示词编码器」的槽位补 `:prompt`（必须排在最后一位修饰符）。"""
    return f"{spec}:prompt" if slot in prompt_only else spec


def with_span(path: str, span: str) -> str:
    """音频路径补上 `:起-止`。"""
    return f"{path}:{span}" if span else path