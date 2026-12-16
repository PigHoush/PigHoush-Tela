"""素材与文字：上传、探测、抽帧、合并、拆词、导包。"""

import math, pathlib, typing

from fastapi import APIRouter, Body, File, HTTPException, UploadFile

from .. import chain, library, media, packs, wording
from ..paths import FPS, snap_frames

router = APIRouter()

def _pass_or_400(answer: dict, fallback: str) -> dict:
    """引擎/写作这类下游返回里 ok 为真就放行，否则转 400，省掉重复判断。"""
    if answer.get("ok"):
        return answer
    raise HTTPException(400, answer.get("error") or fallback)


def _resolve_media(raw: str, kind: str = "") -> str:
    """历史/素材组给的常常只是个文件名：成片在 videos、超分在 upscaled、图在 images。

    老写法只认 videos，导致从历史里对超分成片点「取尾帧」「合并」直接报源文件不存在。
    这里按 kind 优先，再依次兜底全部产物目录；绝对路径原样返回。
    """
    if not raw:
        return raw
    from ..paths import from_portable
    text = from_portable(str(raw))
    if pathlib.Path(text).is_absolute() or (len(text) > 2 and text[1] == ":") or text.startswith("\\\\"):
        return text
    from ..paths import IMAGES, INPUT, LEGACY_UPLOADS, OUTPUTS, UPS, VIDEOS
    first = {"video": [VIDEOS, UPS], "image": [IMAGES]}.get(kind, [])
    for base in first + [INPUT, LEGACY_UPLOADS, VIDEOS, UPS, IMAGES, OUTPUTS]:
        cand = base / text
        if cand.exists():
            return str(cand)
    return str(VIDEOS / text)   # 都不在就按老口径报错，提示里带着找过的地方




def _upload_meta(kind: str, info: dict, path: str) -> dict[str, typing.Any]:
    """上传回包里的素材画像：槽位卡要宽高与时长，角色替换还要一个建议画幅。"""
    if not info or info.get("ok") is not True:
        return {}
    width = int(info.get("width") or 0)
    height = int(info.get("height") or 0)
    meta: dict[str, typing.Any] = {
        "width": width,
        "height": height,
        "duration": 0.0 if kind == "image" else float(info.get("duration") or 0),
        "has_audio": bool(info.get("has_audio")),
    }
    if width > 0 and height > 0:
        from ..jobkit import swapkit
        meta["suggested_aspect"] = swapkit.guide_aspect(path) or ""
    return meta


_INPUT_DEFAULT_LIMIT = 300
_INPUT_MAX_LIMIT = 2000


@router.get("/api/input")
def api_input(kind: str = "", q: str = "", limit: int = 300, scope: str = "archive") -> dict[str, typing.Any]:
    """素材清单：`input/` 里的存档（老素材顺带列上 outputs/uploads）。

    页面上「存档」用它：同一张角色图不用每次重传，选一下就能挂进槽位。
    `scope=all` 时把产物目录（images/videos/upscaled/audio）也列进来，
    这样参考视频可以直接指某条成片，参考图可以直接指抽好的末帧。
    """
    import time as _time
    from ..paths import AUDIO, IMAGES, INPUT, LEGACY_UPLOADS, UPS, VIDEOS
    want = str(kind or "").strip()
    key = str(q or "").strip().lower()
    bases = [(INPUT, "/media/input/", "input"), (LEGACY_UPLOADS, "/media/uploads/", "uploads")]
    if str(scope or "").strip().lower() in ("all", "product", "products"):
        bases += [(IMAGES, "/media/images/", "images"), (VIDEOS, "/media/videos/", "videos"),
                  (UPS, "/media/upscaled/", "upscaled"), (AUDIO, "/media/audio/", "audio")]
    rows: list[dict[str, typing.Any]] = []
    for base, prefix, src in bases:
        if not base.is_dir():
            continue
        for p in base.glob("*"):
            if not p.is_file() or p.suffix.lower() in (".txt", ".json"):
                continue
            k = media.kind_of(p.name)
            if want and k != want:
                continue
            if key and key not in p.name.lower():
                continue
            st = p.stat()
            rows.append({
                "name": p.name,
                "path": str(p),
                "url": prefix + p.name,
                "kind": k,
                "src": src,
                "size": st.st_size,
                "size_mb": round(st.st_size / 1048576, 2),
                "mtime": _time.strftime("%Y-%m-%d %H:%M", _time.localtime(st.st_mtime)),
                "legacy": src in ("uploads", "images", "videos", "upscaled", "audio"),
            })
    rows.sort(key=lambda r: str(r["mtime"]), reverse=True)
    # limit 语义：不给/给 0 或负数 = 用默认条数；给大了夹到上限，免得一次把几千条塞给页面
    take = _INPUT_DEFAULT_LIMIT if limit <= 0 else min(int(limit), _INPUT_MAX_LIMIT)
    return {'ok': True, "items": rows[:take], "total": len(rows),
            "archive": str(INPUT), "prod": str(IMAGES.parent)}


@router.post("/api/upload")
async def api_upload(file: UploadFile = File(...)) -> dict[str, typing.Any]:
    data = await file.read()
    if len(data) == 0:
        raise HTTPException(400, "空文件")
    rec = media.save_upload(file.filename or "upload.bin", data)
    info = media.probe(rec["path"])
    rec["orig_name"] = file.filename or rec["name"]
    rec["media_type"] = rec["kind"]
    rec["url"] = "/media/input/" + rec["name"]
    rec["meta"] = _upload_meta(rec["kind"], info, rec["path"])
    rec["probe"] = info
    return rec


@router.post("/api/attach")
def api_attach(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """按路径把一份已有素材重新挂回槽位（历史「套用」用）。

    回包字段跟 `/api/upload` 对齐，前端可以走同一套放置逻辑；
    文件不在产物目录里时 `url` 为空——路径照样能进命令，只是页面上没缩略图。
    """
    from ..paths import INPUT, OUTPUTS
    raw = str(payload.get("path") or "").strip()
    if not raw:
        raise HTTPException(400, "缺 path")
    target = pathlib.Path(raw).expanduser()
    if not target.is_file():
        raise HTTPException(404, f"这个素材已经不在原位置了：{raw}")
    info = media.probe(str(target))
    kind = media.kind_of(target.name)
    url = ""
    for base, prefix in ((INPUT, "/media/input/"), (OUTPUTS, "/media/")):
        try:
            url = prefix + target.resolve().relative_to(base.resolve()).as_posix()
            break
        except Exception:
            url = ""
    return {
        "ok": True,
        "path": str(target),
        "name": target.name,
        "orig_name": target.name,
        "size": target.stat().st_size,
        "media_type": kind,
        "url": url,
        "meta": _upload_meta(kind, info, str(target)),
        "probe": info,
    }


@router.post("/api/extract-last-frame")
def api_extract_last(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    src = str(payload.get("path", "") or payload.get("name", "") or "")
    if not src:
        raise HTTPException(400, "缺源视频路径")
    src = _resolve_media(src, str(payload.get("kind", "") or ""))
    res = media.extract_last_frame(src)
    _pass_or_400(res, "抽帧失败")
    # 回包补预览地址：素材组拿末帧当参考图时直接就有缩略图，不用再等一次列表
    from ..paths import IMAGES
    try:
        rel = pathlib.Path(str(res.get("path") or "")).relative_to(IMAGES).as_posix()
        res["url"] = "/media/images/" + rel
    except Exception:
        res["url"] = ""
    return res


@router.post("/api/groups/from-video")
def api_group_from_video(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """历史成片一键进素材组：抽它的末帧当本组参考图，接着这一镜往下拍。

    只加一组，不动别的组；名字按现有组往后排（组N 已被占就顺延）。
    """
    from .. import store
    from ..paths import IMAGES
    src = str(payload.get("path", "") or payload.get("name", "") or "")
    if not src:
        raise HTTPException(400, "缺成片路径")
    src = _resolve_media(src, "video")
    frame = media.extract_last_frame(src)
    if not frame.get("ok"):
        raise HTTPException(400, frame.get("error") or "抽末帧失败")
    doc = store.groups_get()
    groups = list(doc.get("groups") or [])
    used = {str(g.get("name") or "") for g in groups}
    n = len(groups) + 1
    while ("组" + str(n)) in used:
        n += 1
    groups.append({
        "name": "组" + str(n), "sec": 8, "link": True, "mode": "first", "carry": 22, "fuse": False,
        "prompt": "",
        "refs": [{"name": frame.get("name") or "", "path": frame.get("path") or ""}],
        "vids": [], "auds": [],
    })
    store.groups_put({**doc, "groups": groups})
    url = ""
    try:
        url = "/media/images/" + pathlib.Path(str(frame.get("path") or "")).relative_to(IMAGES).as_posix()
    except Exception:
        url = ""
    return {"ok": True, "index": len(groups) - 1, "name": "组" + str(n), "count": len(groups),
            "frame": {"name": frame.get("name") or "", "path": frame.get("path") or "", "url": url},
            "src": str(src)}


@router.post("/api/analyze-media")
def api_analyze(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """识别角色外观 / 原视频主体。页面按 role_image、guide_video 两个键交素材。"""
    res = wording.analyze_media(payload or {})
    return _pass_or_400(res, "识别失败")


@router.post("/api/split-prompt")
def api_split(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    answer = wording.split_prompt(payload or {})
    return _pass_or_400(answer, "拆词失败")


@router.post("/api/ai-write-prompt")
def api_write(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    res = wording.simple_ai(payload or {}, "write")
    return _pass_or_400(res, "写词失败")


@router.post("/api/polish-prompt")
def api_polish(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    res = wording.simple_ai(payload or {}, "polish")
    return _pass_or_400(res, "润色失败")


# ---------------- 素材组 ----------------
@router.post("/api/groups/plan")
def api_groups_plan(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """整链规划：算组数、每段帧数、衔接关系，只算不跑。"""
    groups = payload.get("groups") or []
    if not isinstance(groups, list) or not groups:
        raise HTTPException(400, "至少给一组素材")
    carry = str(payload.get("carry", "first"))
    if carry not in ("first", "none"):
        raise HTTPException(400, "carry 只接受 first / none")
    if carry == "first" and len(groups) >= 2 and (groups[0] or {}).get("first_frame"):
        raise HTTPException(400, "接力模式下第一组不能再带首帧，会打架")

    plan = []
    total = 0
    for i, g in enumerate(groups):
        seconds = float((g or {}).get("seconds", payload.get("seconds", 5)) or 5)
        f_count = snap_frames(seconds)
        total += f_count
        plan.append({
            "index": i + 1,
            "seconds": seconds,
            "frames": f_count,
            "carry_in": (i > 0 and carry == "first"),
            "prompt": (g or {}).get("prompt", ""),
            "assets": len((g or {}).get("ref_images") or []),
        })
    overlapped = int(payload.get("window_overlap", 0) or 0)
    return {'ok': True, "carry": carry, "groups": plan, "count": len(plan),
            "frames_total": total, "seconds_total": round(total / FPS, 2),
            "note": "衔接靠抽末帧当下一组首帧，重叠帧只在分窗里用，不在这儿重复计",
            "overlap_ignored": overlapped}


@router.post("/api/groups/run")
def api_groups_run(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """整链开跑：一组一组来，跑完抽末帧喂下一组；dry_run=true 时只规划不跑。"""
    if payload.get("dry_run"):
        try:
            return {'ok': True, "dry_run": True, **chain.plan_chain(payload)}
        except ValueError as err:
            raise HTTPException(400, str(err))
    try:
        return chain.start_chain(payload)
    except ValueError as err:
        raise HTTPException(400, str(err))


@router.get("/api/groups/run/status")
def api_groups_run_status() -> dict[str, typing.Any]:
    return chain.status()


@router.post("/api/groups/run/cancel")
def api_groups_run_cancel() -> dict[str, typing.Any]:
    return chain.cancel()


def _probe_actual(path: str) -> dict[str, typing.Any]:
    """回读成片，键名按作品库卡片的口径（frames/seconds/width/height/has_audio/fps）。"""
    if not path:
        return {}
    try:
        got = media.probe(path)
    except Exception:
        return {}
    if not got.get("ok"):
        return {}
    return {"frames": int(got.get("frames") or 0),
            "seconds": round(float(got.get("duration") or 0), 3),
            "width": int(got.get("width") or 0), "height": int(got.get("height") or 0),
            "has_audio": bool(got.get("has_audio")), "fps": float(got.get("fps") or 0)}


@router.post("/api/groups/merge")
def api_groups_merge(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    names = payload.get("names") or []
    if not isinstance(names, list) or len(names) < 2:
        raise HTTPException(400, "至少两段才能合并")
    res = media.merge_segments([_resolve_media(str(x), "video") for x in names], str(payload.get("out_name", "") or ""))
    answer = _pass_or_400(res, "合并失败")
    if answer.get("ok"):
        # 合成出来的整片也进作品库，否则刷新页面就找不回来了
        seconds = float(answer.get("seconds") or 0)
        library.add(
            kind="video",
            title=f"整片 {len(names)} 段 / {seconds:g}s",
            params={"merged_from": [str(x) for x in names], "segments": len(names),
                    "seconds": seconds, "fps": 24},
            out_path=str(answer.get("path") or ""),
            out_name=str(answer.get("name") or ""),
            ui={"merged_from": [str(x) for x in names]},
            actual=_probe_actual(str(answer.get("path") or "")),
        )
    return answer


# ---------------- 素材包 ----------------
@router.post("/api/export-pack")
def api_export_pack(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    params = payload.get("params") or {}
    ui = payload.get("ui_params") or payload.get("ui") or {}
    title = str(payload.get("title", "") or "")
    include_output = bool(payload.get("include_output", False))
    if not params:
        # 页面发的是“产物 kind + name”：从历史里找回那次跑的参数，连成片一起打包
        name = pathlib.Path(str(payload.get("name", "") or "")).name
        if name:
            from .. import library
            hit = next((x for x in library.listing("", 500).get("items", [])
                        if str(x.get("out_name") or "") == name), None)
            if hit:
                params = dict(hit.get("params") or {})
                params.setdefault("out_name", name)
                if hit.get("out_path"):
                    params.setdefault("out_path", hit["out_path"])
                ui = ui or dict(hit.get("ui_params") or {})   # 页面口径一起进包，导回来能直接填表
                title = title or str(hit.get("title") or "")
                include_output = True
    if not isinstance(params, dict) or not params:
        raise HTTPException(400, "没有可打包的参数")
    return packs.export(params, title, include_output, ui if isinstance(ui, dict) else {})


@router.get("/api/packs")
def api_packs() -> dict[str, typing.Any]:
    return packs.listing()


@router.post("/api/packs/open")
def api_pack_open(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    res = packs.open_pack(str(payload.get("name", "") or ""))
    return _pass_or_400(res, "打不开")


@router.post("/api/packs/import")
def api_pack_import(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """把导出的包摊回本机：素材落进 outputs/imported，参数里的路径改本机路径。"""
    where = str(payload.get("name", "") or payload.get("path", "") or "")
    res = packs.import_pack(where)
    return _pass_or_400(res, "导回失败")


@router.get("/api/packs/{name}")
def api_pack_inspect(name: str) -> dict[str, typing.Any]:
    pack = packs.inspect(name)
    if pack.get("ok"):
        return pack
    raise HTTPException(404, pack.get("error", "没有这个包"))
