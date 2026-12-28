"""落盘统一走这里：先写同目录临时文件，再原子替换。

以前各处都是 `path.write_text(json.dumps(...))`，写到一半崩了（断电、磁盘满、
进程被杀）就留下半截 JSON；下一次读取把它当坏文件吞掉、回退成空数据，
表现就是「设置没了」「历史空了」。改成先写 `.tmp` 再 `os.replace`，
最坏情况也只会丢掉这一次的改动，原文件仍然完整。
"""

import json
import os
import pathlib
import tempfile
import threading
import time
import typing

# 同一路径的并发写串行化：临时名带 pid+序号，两次写不会互相覆盖临时文件
_guard = threading.Lock()
_seq = 0


_REPLACE_ATTEMPTS = 5


def _replace_with_retry(tmp: str, target: pathlib.Path) -> None:
    """Windows 上目标被杀软/索引/别人开着时 os.replace 会抛 WinError 5。

    os.replace 本身是原子的：失败时原文件仍完整、临时文件也还在，所以原地
    退避重试是安全的，挤开一次瞬时占用就够了。真挤不开就抛给调用方，不能
    悄悄吞掉——那样这次改动就静默丢了。
    """
    delay = 0.05
    for attempt in range(1, _REPLACE_ATTEMPTS + 1):
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            if attempt == _REPLACE_ATTEMPTS:
                raise
            time.sleep(delay)
            delay *= 2

def write_text(path: pathlib.Path | str, text: str) -> None:
    """原子写文本：同目录临时文件 + fsync + 替换。"""
    global _seq
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with _guard:
        _seq += 1
        suffix = f".tmp{os.getpid()}-{_seq}"
    fd, tmp = tempfile.mkstemp(prefix=f".{target.name}.", suffix=suffix, dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        _replace_with_retry(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json(path: pathlib.Path | str, data: typing.Any, indent: int = 2) -> None:
    """原子写 JSON，口径固定成 UTF-8 中文不转义、两空格缩进。"""
    write_text(path, json.dumps(data, ensure_ascii=False, indent=indent) + "\n")
