"""素材包：把一次任务的输入打包带走，或把包摊开给人看。"""

import json, re, shutil, time, zipfile, os
import pathlib, typing

from .paths import OUTPUTS, ensure_dirs
from .paths import map_paths, to_portable

PACK_DIR = OUTPUTS / "packs"
_BAD_NAME = re.compile(r'[\\/:*?"<>|\r\n\t]+')


def _safe_name(text: str, limit: int = 40) -> str:
    """标题会拼进 zip 文件名，Windows 上不能出现 \\ / : * ? " < > | 这些字符。"""
    clean = _BAD_NAME.sub("_", str(text or "")).strip(" ._")
    return clean[:limit]


def _declared_assets(params: dict[str, typing.Any]) -> list[str]:
    keys = ("first_frame", "last_frame", "audio_file", "ref_images", "ref_mask", "canvas", "mask")
    acc: list[str] = []
    for k in keys:
        v = params.get(k)
        if isinstance(v, str) and v:
            acc.append(v)
        elif isinstance(v, list):
            acc.extend([x for x in v if isinstance(x, str) and x])
    return acc


def _collect_assets(params: dict[str, typing.Any]) -> list[str]:
    return [p for p in _declared_assets(params) if pathlib.Path(p).exists()]


def _url_of(path: pathlib.Path) -> str:
    """产物目录就是 /media 的根，包放在 outputs/packs 下，页面直接能下。"""
    try:
        rel = path.resolve().relative_to(OUTPUTS.resolve()).as_posix()
    except Exception:
        return ""
    return f"/media/{rel}"


def export(params: dict[str, typing.Any], title: str = "", include_output: bool = False,
           ui: dict[str, typing.Any] | None = None) -> dict[str, typing.Any]:
    ensure_dirs()
    PACK_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%m%d_%H%M%S")
    tail = _safe_name(title)
    name = f"pack_{stamp}{('_' + tail) if tail else ''}.zip"
    target = PACK_DIR / name
    assets = _collect_assets(params)
    missing = [pathlib.Path(p).name for p in _declared_assets(params) if not pathlib.Path(p).exists()]
    manifest = {"created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "title": title, "params": map_paths(params, to_portable),
                # 页面口径那套一并存：导回来要能直接回填面板，只有引擎口径会填不上
                "ui_params": map_paths(dict(ui or {}), to_portable),
                "assets": [str(pathlib.Path(p).name) for p in assets]}
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("pack.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        prompt = str(params.get("prompt") or (ui or {}).get("prompt") or "")
        if prompt:
            zf.writestr("prompt.txt", prompt)      # 单开一份，解压后不用翻 json 就能读到词
        for p in assets:
            src = pathlib.Path(p)
            zf.write(src, f"assets/{src.name}")
        acc = str(params.get("out_path", "") or "")
        if include_output and acc and pathlib.Path(acc).exists():
            zf.write(acc, f"output/{pathlib.Path(acc).name}")
    size = target.stat().st_size
    warnings = [f"素材不在这台机器上：{n}" for n in missing]
    return {'ok': True, "path": str(target), "name": target.name, "zip_name": target.name,
            "url": _url_of(target), "size": size, "zip_mb": round(size / 1048576, 2),
            "media_count": len(assets), "assets": manifest["assets"], "warnings": warnings}


def listing() -> dict[str, typing.Any]:
    """页面要的是一份能看懂的清单：包里装了什么、多少素材、什么参数、能不能再下。"""
    ensure_dirs()
    PACK_DIR.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, typing.Any]] = []
    for p in sorted(PACK_DIR.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        manifest: dict[str, typing.Any] = {}
        try:
            with zipfile.ZipFile(p) as zf:
                manifest = json.loads(zf.read("pack.json").decode("utf-8"))
        except Exception as _fault:
            manifest = {}
        params = manifest.get("params") or {}
        items.append({
            "name": p.name,
            "path": str(p),
            "size": st.st_size,
            "zip_mb": round(st.st_size / 1048576, 2),
            "zip_url": _url_of(p),
            "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime)),
            "created_at": manifest.get("created_at") or "",
            "title": manifest.get("title") or "",
            "assets": manifest.get("assets") or [],
            "asset_count": len(manifest.get("assets") or []),
            "tela_version": str(params.get("tela_version") or ""),
            "frames": params.get("frames") or 0,
            "size_tag": str(params.get("canvas") or params.get("aspect") or ""),
            "seed": params.get("seed"),
            "params": params,
            "bench": [],
        })
    return {"items": items, "packs": items, "count": len(items)}


def open_pack(name: str) -> dict[str, typing.Any]:
    target = PACK_DIR / pathlib.Path(name).name
    if not target.exists():
        return {'ok': False, "error": f"没有这个包：{name}"}
    try:
        os.startfile(str(target))  # type: ignore[attr-defined]
        return {'ok': True, "path": str(target)}
    except Exception as err:
        return {'ok': False, "error": f"打不开：{err}"}


def inspect(name: str) -> dict[str, typing.Any]:
    target = PACK_DIR / pathlib.Path(name).name
    if not target.exists():
        return {'ok': False, "error": f"没有这个包：{name}"}
    with zipfile.ZipFile(target) as zf:
        entries = zf.namelist()
        try:
            manifest = json.loads(zf.read("pack.json").decode("utf-8"))
        except Exception as _fault:
            manifest = {}
    return {'ok': True, "name": target.name, "entries": entries, "manifest": manifest}


# 包里的素材键；导回时只认这几个，把路径改成本机的
_ASSET_KEYS = ("first_frame", "last_frame", "audio_file", "ref_images", "ref_mask", "canvas", "mask")


def _resolve(where: str) -> pathlib.Path | None:
    """包名或绝对路径二选一：先按包名找 outputs/packs，再按路径找。"""
    if not where:
        return None
    guess = pathlib.Path(where).expanduser()
    if guess.is_absolute() and guess.is_file():
        return guess
    hit = PACK_DIR / pathlib.Path(where).name
    return hit if hit.is_file() else (guess if guess.is_file() else None)


def import_pack(where: str) -> dict[str, typing.Any]:
    """把包摊回本机：素材落到 outputs/imported/<包名>/，参数里的路径跟着改。"""
    target = _resolve(where)
    if target is None:
        return {'ok': False, "error": f"没有这个包：{where}"}
    try:
        with zipfile.ZipFile(target) as zf:
            names = zf.namelist()
            if "pack.json" not in names:
                return {'ok': False, "error": "这个包里没有 pack.json，不是素材包"}
            manifest = json.loads(zf.read("pack.json").decode("utf-8"))
            stem = target.stem
            room = OUTPUTS / "imported" / stem
            room.mkdir(parents=True, exist_ok=True)
            placed: dict[str, str] = {}
            for member in names:
                if member == "pack.json" or not member.startswith(("assets/", "output/")):
                    continue                      # 其它成员一律不落地
                plain = pathlib.Path(member).name
                if plain in ("", ".", ".."):
                    continue
                out = room / plain
                with zf.open(member) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                placed[plain] = str(out)
    except zipfile.BadZipFile:
        return {'ok': False, "error": "这个文件不是 zip，打不开"}

    params = dict(manifest.get("params") or {})
    missing: list[str] = []
    for key in _ASSET_KEYS:
        val = params.get(key)
        if isinstance(val, str) and val:
            hit = placed.get(pathlib.Path(val).name)
            if hit:
                params[key] = hit
            else:
                missing.append(pathlib.Path(val).name)
                params[key] = ""
        elif isinstance(val, list):
            kept = []
            for x in val:
                if not isinstance(x, str) or not x:
                    continue
                hit = placed.get(pathlib.Path(x).name)
                if hit:
                    kept.append(hit)
                else:
                    missing.append(pathlib.Path(x).name)
            params[key] = kept
    out_name = pathlib.Path(str(params.get("out_path", "") or "")).name
    if out_name and out_name in placed:
        params["out_path"] = placed[out_name]

    ui = _rebase_ui(manifest.get("ui_params") or {}, placed, missing)
    return {'ok': True, "name": target.name, "title": manifest.get("title", ""),
            "dir": str(room),
            # 优先回页面口径：包是给面板用的，引擎口径留一份备查
            "params": dict(ui or params),
            "engine_params": params,
            "ui_params": ui,
            "placed": placed, "missing": missing}


# 页面口径里的素材槽（命名与 uiadapter 收的一致）
_UI_ASSET_KEYS = ("ref_image", "ref_items", "ref_images", "extra_ref_images",
                  "first_frame", "last_frame", "guide_video", "audio_file",
                  "ref_mask", "canvas", "mask")
_SLOT_TAIL = re.compile(r"^(?P<base>.*?)(?P<tail>:(?:cap|pcrg|codec)\b.*|:\d*\.?\d+x?\d*\.?\d*)$")


def _rebase_ui(ui: dict[str, typing.Any], placed: dict[str, str], missing: list[str]) -> dict[str, typing.Any]:
    """页面参数里的素材路径换成本机路径，`:像素档` / `:cap` 这类后缀原样留着。"""
    out = dict(ui)
    for key in _UI_ASSET_KEYS:
        val = out.get(key)
        if isinstance(val, str) and val:
            hit = _SLOT_TAIL.match(val)
            base = hit.group("base") if hit else val
            tail = hit.group("tail") if hit else ""
            got = placed.get(pathlib.Path(base).name)
            if got:
                out[key] = got + tail
            elif base:
                missing.append(pathlib.Path(base).name)
        elif isinstance(val, list):
            kept: list[str] = []
            for x in val:
                if not isinstance(x, str) or not x:
                    continue
                hit = _SLOT_TAIL.match(x)
                base = hit.group("base") if hit else x
                tail = hit.group("tail") if hit else ""
                got = placed.get(pathlib.Path(base).name)
                if got:
                    kept.append(got + tail)
                elif base:
                    missing.append(pathlib.Path(base).name)
            out[key] = kept
    return out

