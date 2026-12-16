"""RefMod 概念包：编译、列表、删除。编译是重活，放后台线程，状态可查。"""

import json, shutil, subprocess, threading, time
import pathlib, typing

from . import settings

STATE: dict[str, typing.Any] = {"running": False, "name": "", "step": "idle",
                         "started": 0.0, "finished": 0.0, "error": "", "log_tail": []}
_LOCK = threading.Lock()


def refmod_root(models_dir: str) -> pathlib.Path:
    root = pathlib.Path(models_dir) if models_dir else pathlib.Path(".")
    return root / "refmods"


def list_refmods(models_dir: str) -> list[str]:
    d = refmod_root(models_dir)
    if not d.exists():
        return list()
    acc: list[str] = []
    for p in sorted(d.iterdir()):
        if p.is_file() and p.suffix.lower() in (".safetensors", ".pt", ".bin"):
            acc.append(p.name)
        elif p.is_dir():
            acc.append(p.name)
    return acc


def describe(models_dir: str) -> list[dict[str, typing.Any]]:
    """列表要带上页面要用的那几样：文件名 / 概念 / 大小 / 时间 / 精度 / 素材数。

    概念、精度这些优先读同名 sidecar json；读不到就留空，不编。
    """
    d = refmod_root(models_dir)
    if not d.exists():
        return list()
    acc: list[dict[str, typing.Any]] = []
    for p in sorted(d.iterdir()):
        if p.is_dir():
            files = [x for x in p.rglob("*") if x.is_file()]
            if not files:
                continue
            size = sum(x.stat().st_size for x in files)
            side = next((x for x in files if x.suffix.lower() == ".json"), None)
            stem = p.name
            ext = ""
        elif p.suffix.lower() in (".safetensors", ".pt", ".bin"):
            size = p.stat().st_size
            side = p.with_suffix(".json")
            stem = p.stem
            ext = p.suffix
        else:
            continue
        meta: dict[str, typing.Any] = {}
        if side is not None and side.exists():
            try:
                raw = json.loads(side.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    meta = raw
            except Exception:
                meta = {}
        acc.append({
            "filename": p.name,
            "name": stem,
            "concept": str(meta.get("concept") or meta.get("label") or ""),
            "size_mb": round(size / 1048576, 1),
            "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime)),
            "dtype": str(meta.get("dtype") or ""),
            "has_visual": bool(meta.get("has_visual") or False),
            "ref_count": int(meta.get("ref_count") or meta.get("refs") or 0),
            "ext": ext,
        })
    return acc


WEIGHT_SUFFIXES = (".safetensors", ".pt", ".bin")


def _clean_name(name: str) -> str:
    """界面传来的名字只允许是 refmods 下的一层名字，防止穿出目录去删别的东西。"""
    raw = str(name or "").strip().replace("\\", "/")
    parts = [x for x in raw.split("/") if x]
    if not parts or len(parts) != 1 or parts[0] in (".", ".."):
        raise ValueError(f"名字不合法：{name}")
    return parts[0]


def _resolve_target(root: pathlib.Path, name: str) -> pathlib.Path:
    """把界面上的名字落成实物：目录、带后缀的文件名、去掉后缀的名字都认。

    列表里单文件显示的是去后缀的名字（describe 给的 name 取的是文件 stem），
    所以按名字直拼路径会找不到，这里得逐种写法都试一遍。
    """
    clean = _clean_name(name)
    cand = root / clean
    if cand.exists():
        return cand
    for ext in WEIGHT_SUFFIXES:
        cand = root / (clean + ext)
        if cand.exists():
            return cand
    for p in sorted(root.iterdir()):
        if p.is_file() and p.suffix.lower() in WEIGHT_SUFFIXES and p.stem == clean:
            return p
    raise FileNotFoundError(f"没有这个概念包：{name}")


def delete_refmod(models_dir: str, name: str) -> dict[str, typing.Any]:
    d = refmod_root(models_dir)
    if not d.exists():
        raise FileNotFoundError(f"没有这个概念包：{name}")
    target = _resolve_target(d, name)
    removed = [target.name]
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink(missing_ok=True)
        side = target.with_suffix(".json")   # 同名 sidecar 跟着走，别留一条没有权重的元数据
        if side.exists():
            side.unlink(missing_ok=True)
            removed.append(side.name)
    return {'ok': True, "name": name, "removed": removed}


def status() -> dict[str, typing.Any]:
    with _LOCK:
        return dict(STATE)


def compile_refmod(payload: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """起一个后台编译任务；同一时间只允许一个。"""
    images = [str(x) for x in (payload.get("images") or []) if str(x).strip()]
    if not images:
        raise ValueError("至少要一张参考图")
    for img in images:
        if not pathlib.Path(img).exists():
            raise ValueError(f"参考图不存在：{img}")
    name = str(payload.get("name", "") or "").strip()
    if name == "":
        name = time.strftime("refmod_%m%d_%H%M%S")
    name = _clean_name(name)
    with _LOCK:
        if STATE["running"]:
            raise ValueError(f"已经在编译 {STATE['name']}，等它完成或先取消")
        STATE.update({"running": True, "name": name, "step": "starting",
                      "started": time.time(), "finished": 0.0, "error": "", "log_tail": []})

    s = settings.load()
    engine = str(s.engine_path or "")
    if not engine or not pathlib.Path(engine).exists():
        with _LOCK:
            STATE.update({"running": False, "error": "引擎路径不可用"})
        raise ValueError("引擎路径没配或文件不存在")

    argv = [engine, "refmod"]
    for img in images:
        argv += ["--ref", img]
    argv += ["-o", name, "--name", str(payload.get("label", name)),
             "--models", str(s.models_dir),
             "--retention", str(payload.get("retention", "balanced")),
             "--dtype", str(payload.get("dtype", "f16"))]
    # 概念类型（人物 / 服装 / 道具 / 场景…）引擎认 --concept；页面早就带了这个值，
    # 之前没拼进命令行，编出来的包概念恒为空。
    concept = str(payload.get("concept", "") or "").strip()
    if concept:
        argv += ["--concept", concept]
    if payload.get("mask"):
        argv += ["--mask", str(payload["mask"])]
    if payload.get("description"):
        argv += ["--description", str(payload["description"])]

    def work() -> None:
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=3600,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            tail = (proc.stdout or "").splitlines()[-40:] + (proc.stderr or "").splitlines()[-40:]
            with _LOCK:
                STATE.update({"running": False, "finished": time.time(), "log_tail": tail,
                              "step": "done" if proc.returncode == 0 else "failed",
                              "error": "" if proc.returncode == 0 else f"退出码 {proc.returncode}"})
        except Exception as err:
            with _LOCK:
                STATE.update({"running": False, "finished": time.time(),
                              "step": "failed", "error": f"{type(err).__name__}: {err}"})

    threading.Thread(target=work, daemon=True).start()
    return {'ok': True, "queued": True, "name": name, "argv_preview": " ".join(argv[:6]) + " ..."}
