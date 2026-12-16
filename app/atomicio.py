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
import typing

# 同一路径的并发写串行化：临时名带 pid+序号，两次写不会互相覆盖临时文件
_guard = threading.Lock()
_seq = 0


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
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json(path: pathlib.Path | str, data: typing.Any, indent: int = 2) -> None:
    """原子写 JSON，口径固定成 UTF-8 中文不转义、两空格缩进。"""
    write_text(path, json.dumps(data, ensure_ascii=False, indent=indent) + "\n")