"""历史、画廊、提示词、参数档：读为主，写只动索引不动文件。"""

import pathlib
import re
import typing

from fastapi import APIRouter, Body, HTTPException

from .. import library, store
from ..runtime import Busy
from ..state import QUEUE, RUNTIME

router = APIRouter()


# ---------------- 历史 ----------------
@router.get("/api/history")
def api_history(limit: int = 200, q: str = "", kind: str = "") -> dict[str, typing.Any]:
    return library.listing(query=q, limit=limit, kind=kind)


@router.get("/api/history/{item_id}")
def api_history_one(item_id: str) -> dict[str, typing.Any]:
    rec = library.get(item_id)
    if not rec:
        raise HTTPException(404, f"没有这条历史：{item_id}")
    return rec


@router.post("/api/history/delete-many")
def api_history_delete(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    ids = payload.get("ids") or []
    if not isinstance(ids, list):
        raise HTTPException(400, "ids 必须是数组")
    return {'ok': True, "deleted": library.delete_many([str(x) for x in ids])}


@router.post("/api/history/clear")
def api_history_clear() -> dict[str, typing.Any]:
    return {'ok': True, "deleted": library.clear()}


_ENGINE_TO_UI = (
    ("quant_dit", "dit_quant"),
    ("quant_attn", "attn_quant"),
    ("quant_vae_dec", "vae_dec_quant"),
    ("quant_vae_enc", "vae_enc_quant"),
)
_REF_TAIL = re.compile(r"^(?P<path>.*?)(?::(?:cap|pcrg|codec)\b.*|:\d*\.?\d+x?\d*\.?\d*)$")


def _rerun_payload(rec: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """复跑用「页面口径」那份：prepare 吃的是页面字段名，引擎口径那份会丢量化/槽位/批量。

    老记录（0.11.8 之前）只存了引擎口径，这里把能翻的键翻回去，翻不了的由 plan 用默认值兜。
    """
    ui = rec.get("ui_params") or {}
    if ui:
        return dict(ui)
    p = dict(rec.get("params") or {})
    for src, dst in _ENGINE_TO_UI:
        if p.get(src) and not p.get(dst):
            p[dst] = p[src]
    if not p.get("size") and p.get("width") and p.get("height"):
        p["size"] = f'{p["width"]}x{p["height"]}'
    if p.get("repeat") and not p.get("batch_count"):
        p["batch_count"] = p["repeat"]
    if p.get("seed_mode") == "fixed":
        p["batch_seed_mode"] = "same"
    elif p.get("seed_mode"):
        p["batch_seed_mode"] = p["seed_mode"]
    if p.get("ref_images") and not p.get("ref_items"):
        items = []
        for one in p["ref_images"]:
            hit = _REF_TAIL.match(str(one))
            items.append((hit.group("path") if hit else str(one)).strip())
        p["ref_items"] = [x for x in items if x]
    return p


@router.post("/api/history/{item_id}/rerun")
def api_history_rerun(item_id: str) -> dict[str, typing.Any]:
    rec = library.get(item_id)
    if not rec:
        raise HTTPException(404, f"没有这条历史：{item_id}")
    params = _rerun_payload(rec)
    if not params.get("prompt"):
        raise HTTPException(400, "这条历史没存下可复跑的参数")
    from .. import runner
    try:
        res = runner.enqueue_video(params, QUEUE)
    except ValueError as err:
        raise HTTPException(400, f"参数已不可用：{err}")
    res["rerun_from"] = "ui_params" if rec.get("ui_params") else "engine_params"
    return res


# ---------------- 画廊 ----------------
@router.get("/api/gallery")
def api_gallery() -> dict[str, typing.Any]:
    return library.gallery()


@router.post("/api/gallery/delete")
def api_gallery_delete(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """从生成历史移除一条：只摘列表记录与索引，产物文件留在 outputs/，不进回收站。"""
    path = str(payload.get("path", "") or "")
    if path == "":
        # 页面发的是 kind + name，按产物目录补出完整路径
        name = pathlib.Path(str(payload.get("name", "") or "")).name
        if name == "":
            raise HTTPException(400, "缺 path 或 name")
        sub = "images" if str(payload.get("kind", "")) == "image" else "videos"
        root = library.outputs_root()
        path = str(root / sub / name)
        # 超分产物落 outputs\upscaled，两个常规目录都没有时按这个目录再找一次
        if not pathlib.Path(path).exists():
            alt = root / "upscaled" / name
            if alt.exists():
                path = str(alt)
    if library.safe_output(path) is None:
        # 越界与“早就没了”分开说，页面提示才看得懂
        if not pathlib.Path(path).exists():
            raise HTTPException(404, f"文件不存在或已删除：{pathlib.Path(path).name}")
        raise HTTPException(400, "不在产物目录里，拒绝删除")
    ok = library.forget_output(path, str(payload.get("mtime", "") or ""))
    return {"ok": ok, "kept_file": True}


# ---------------- 提示词 ----------------
@router.get("/api/prompts")
def api_prompts(kind: str = "") -> dict[str, typing.Any]:
    return store.prompts_list(kind)


@router.post("/api/prompts/temp")
def api_prompts_temp(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    text = str(payload.get("text", "") or "").strip()
    if text == "":
        raise HTTPException(400, "内容为空")
    return {'ok': True, "item": store.prompt_add("temp", text,
                                                 str(payload.get("title", "")),
                                                 str(payload.get("kind", "")))}


@router.delete("/api/prompts/temp/{item_id}")
def api_prompts_temp_del(item_id: str) -> dict[str, typing.Any]:
    return {"ok": store.prompt_delete("temp", item_id)}


@router.post("/api/prompts/saved")
def api_prompts_saved(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    text = str(payload.get("text", "") or "").strip()
    if text == "":
        raise HTTPException(400, "内容为空")
    return {'ok': True, "item": store.prompt_add("saved", text,
                                                 str(payload.get("title", "")),
                                                 str(payload.get("kind", "")))}


@router.delete("/api/prompts/saved/{item_id}")
def api_prompts_saved_del(item_id: str) -> dict[str, typing.Any]:
    return {"ok": store.prompt_delete("saved", item_id)}


@router.post("/api/prompts/clean")
def api_prompts_clean(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    """打扫提示词库：dedupe 去重，clear 整栏清空。

    清空必须带 confirm=true：这是动用户攒下来的东西，误点就没了。
    """
    bucket = str(payload.get("bucket") or "temp")
    mode = str(payload.get("mode") or "dedupe")
    if bucket not in ("temp", "saved"):
        raise HTTPException(400, "bucket 只接受 temp 或 saved")
    if mode == "clear" and payload.get("confirm") is not True:
        raise HTTPException(400, "清空要带 confirm: true，避免误点")
    try:
        return store.prompts_clean(bucket, mode)
    except ValueError as err:
        raise HTTPException(400, str(err))


# ---------------- 6 格参数档 ----------------
# 整份读写：6 格是一张卡，分开存反而要处理「哪格被删了」。前端改名/写说明都走这里。
@router.get("/api/modelparams")
def api_modelparams() -> dict[str, typing.Any]:
    return {"modelparams": store.modelparams_get()}


@router.post("/api/modelparams")
def api_modelparams_put(payload: dict[str, typing.Any] = Body(default={})) -> dict[str, typing.Any]:
    return {"modelparams": store.modelparams_put(payload)}


