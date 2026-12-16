"""LoRA 到底配不配这个底座：只读 safetensors 头，不加载任何权重。

背景：剪枝底座的 AdaLN 投影是低秩形态（`blocks.N.adaln_proj.linear.weight` 存成
`[out, 8]`），而给未剪枝底座训的 LoRA 里同一条权重是 `[rank, 2688]`。两边输入维
对不上时引擎在**加载阶段**就报 `lora_A is [16, 2688], expected [rank, 8]` 退出，
一次跑片白等一轮。这里在提交前把头读出来比一遍，能提前拦住。

safetensors 头就在文件开头：8 字节小端长度 + 那段 JSON。读它只碰首部几百 KB，
不需要把 20 GB 权重读进来。
"""

import functools, json, os, pathlib, struct, typing

# 头再大也不会超这个量级；坏文件给出的长度是垃圾值，直接当读不了处理
_MAX_HEADER = 200 * 1024 * 1024
# 前缀在这两种存档里写法不同，比较前统一剥掉
_PREFIXES = ("model.diffusion_model.", "diffusion_model.", "model.")


def _strip(key: str) -> str:
    for pre in _PREFIXES:
        if key.startswith(pre):
            return key[len(pre):]
    return key


@functools.lru_cache(maxsize=64)
def _read_header(path: str, mtime_ns: int, size: int) -> dict[str, tuple[int, ...]]:
    del mtime_ns, size          # 只用于让缓存失效，不参与解析
    with open(path, "rb") as handle:
        raw = handle.read(8)
        if len(raw) < 8:
            return {}
        length = struct.unpack("<Q", raw)[0]
        if length <= 0 or length > _MAX_HEADER:
            return {}
        try:
            table = json.loads(handle.read(length))
        except (ValueError, OSError):
            return {}
    shapes: dict[str, tuple[int, ...]] = {}
    for key, value in table.items():
        if key == "__metadata__" or not isinstance(value, dict):
            continue
        shape = value.get("shape")
        if isinstance(shape, list):
            shapes[key] = tuple(int(x) for x in shape)
    return shapes


def header(path: str | pathlib.Path) -> dict[str, tuple[int, ...]]:
    """张量表：键 → 形状。读不了就返回空表，调用方一律当「查不了」处理。"""
    try:
        stat = os.stat(path)
    except OSError:
        return {}
    return _read_header(str(path), stat.st_mtime_ns, stat.st_size)


def resolve(models_dir: str | pathlib.Path, name: str, *slots: str) -> pathlib.Path | None:
    """把面板上那个文件名落到真实路径：先按槽位目录找，再退回根目录与一层子目录。"""
    text = str(name or "").strip()
    if not text:
        return None
    direct = pathlib.Path(text)
    if direct.is_absolute():
        return direct if direct.exists() else None
    root = pathlib.Path(str(models_dir or ""))
    for slot in slots:
        cand = root / slot / text
        if cand.exists():
            return cand
    cand = root / text
    if cand.exists():
        return cand
    for cand in root.glob("*/" + text):
        if cand.exists():
            return cand
    return None


def mismatches(base_path: str | pathlib.Path,
               lora_path: str | pathlib.Path,
               limit: int = 3) -> list[dict[str, typing.Any]]:
    """逐条对 LoRA 的 lora_A 与底座同名权重，输入维不一致就是挂不上。"""
    base = {_strip(k): v for k, v in header(base_path).items()}
    lora = header(lora_path)
    if not base or not lora:
        return []
    suffix = ".lora_A.weight"
    bad: list[dict[str, typing.Any]] = []
    for key, shape in lora.items():
        clean = _strip(key)
        if not clean.endswith(suffix) or len(shape) != 2:
            continue
        target = clean[: -len(suffix)]
        base_shape = base.get(target + ".weight")
        if not base_shape or len(base_shape) != 2:
            continue
        base_in, lora_in = int(base_shape[1]), int(shape[1])
        if base_in == lora_in:
            continue
        bad.append({"key": target, "base_in": base_in, "lora_in": lora_in})
        if len(bad) >= limit:
            break
    return bad