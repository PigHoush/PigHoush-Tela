"""FastAPI 装配：路由按域挂在 api/ 下，进程内单例在 state.py。"""

import asyncio

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles as Mounted

from .api import (assets_api, avatar_api, content, envfix_api, extras_api, groups_api, jobs,
                 library_api, mcp_api, portability_api, refmod_api, system,
                 update_api, upscale_api)
from .paths import INPUT, OUTPUTS, WEB, ensure_dirs
from .runner import record_interrupted, start_queue_worker
from .settings import VERSION
from .state import QUEUE, RUNTIME

app = FastAPI(title="PigHoush Tela", version=VERSION, docs_url="/api/docs")

app.include_router(system.router)
app.include_router(jobs.router)
app.include_router(content.router)
app.include_router(groups_api.router)
app.include_router(assets_api.router)
app.include_router(avatar_api.router)
app.include_router(portability_api.router)
app.include_router(library_api.router)
app.include_router(refmod_api.router)
app.include_router(upscale_api.router)
app.include_router(envfix_api.router)
app.include_router(extras_api.router)
app.include_router(update_api.router)
app.include_router(mcp_api.router)


@app.on_event("startup")
async def _quiet_transport_noise() -> None:
    """吞掉「对端已经走了」的收尾噪音。

    浏览器刷新/关页面时，Windows 的 proactor 传输层在 _call_connection_lost
    里对已断 socket 再 shutdown，会抛 WinError 10054，asyncio 默认处理器把它
    当异常打一整段 traceback 进 stderr——72 条这种东西能把真错误埋掉。
    """
    asyncio.get_running_loop().set_exception_handler(_conn_reset_tolerant)


def _conn_reset_tolerant(loop, context: dict) -> None:
    exc = context.get("exception")
    if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
        return
    callback = getattr(context.get("handle"), "_callback", None)
    if getattr(callback, "__name__", "") == "_call_connection_lost":
        return
    loop.default_exception_handler(context)

@app.on_event("startup")
def _boot() -> None:
    ensure_dirs()
    # 先给「上次没跑完的那条」补一笔中断记录，再让队列开工，顺序不能反
    record_interrupted(QUEUE)
    start_queue_worker(QUEUE, RUNTIME)


# 产物只读：页面内播放/预览用，写侧一律走 API（不暴露上传/删除）
# 素材存档挂 /media/input（工程内 input/），旧位置 outputs/uploads 仍由 /media 兜着
app.mount("/media/input", Mounted(directory=str(INPUT), follow_symlink=False), name="input")
app.mount("/media", Mounted(directory=str(OUTPUTS), follow_symlink=False), name="media")
app.mount("/ui", Mounted(directory=str(WEB), html=False), name="ui")


@app.middleware("http")
async def _ui_revalidate(request, call_next):
    """静态资源每次回源校验：升级后 词典/脚本 不会卡在浏览器缓存里。"""
    response = await call_next(request)
    if request.url.path.startswith("/ui/"):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response


@app.get("/")
def index():
    page = WEB / "index.html"
    if page.exists():
        # 单文件前端没有构建指纹，禁掉缓存：改完刷新就是新脚本
        return FileResponse(str(page), media_type="text/html",
                            headers={"Cache-Control": "no-store, must-revalidate"})
    return JSONResponse({'ok': True, "hint": "web/index.html 还没写", "api": "/api/docs"})


@app.get("/healthz")
def healthz() -> dict:
    return {'ok': True, "version": VERSION}

