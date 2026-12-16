"""启动入口：只想把服务跑起来看，业务一律不进这个文件。"""

import argparse, os, uvicorn


def _port() -> int:
    """没显式给 --port 时按 环境变量 → 配置文件 → 17861 的顺序取。"""
    from app import settings

    return int(settings.load().port or 17861)


def serve() -> int:
    """解析命令行，然后交给 uvicorn；返回值给 shell 当退出码。"""
    ap = argparse.ArgumentParser(prog="pighoush-tela", description="PigHoush Tela 工作台")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--reload", action="store_true")
    opts = ap.parse_args()
    port = opts.port or int(os.environ.get("TELA_PORT", "0")) or _port()
    uvicorn.run("app.main:app", host=opts.host, port=port, reload=opts.reload,
                log_level="info")
    return int()


if __name__ == "__main__":  # 只有直接当脚本跑才启动；被 import 时保持安静
    raise SystemExit(serve())
