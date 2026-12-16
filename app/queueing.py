"""队列：可暂停的 FIFO，暂停只停“取下一个”，不打断正在跑的。"""

import json, threading, time, uuid
import typing
from typing import Callable as Fn

from .atomicio import write_json
from .paths import QUEUE_FILE, ensure_dirs
from .paths import from_portable, map_paths, to_portable


class Queue:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._paused = False
        self._pending: list[dict[str, typing.Any]] = []
        self._active: dict[str, typing.Any] | None = None
        self._worker: Fn[[dict[str, typing.Any]], None] | None = None
        self._done_count = 0
        self._interrupted: list[dict[str, typing.Any]] = []
        self._load()

    # --- 落盘 ---
    def _load(self) -> None:
        ensure_dirs()
        if QUEUE_FILE.exists() is False:
            return  # 还没落过盘，按空队列起步
        try:
            raw = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
            raw = map_paths(raw, from_portable)      # 落盘是 token 写法，回来换成本机路径
            self._paused = bool(raw.get("paused", False))
            self._pending = list(raw.get("pending", []))
            self._done_count = int(raw.get("done_count", 0))
            active = raw.get("active")
            if isinstance(active, dict) and active.get("id"):
                self._interrupted.append(active)      # 上次退出时还在跑的这条，交给上层记一笔失败
        except Exception as _fault:
            self._paused, self._pending = False, []
        self._active = None

    def _save(self) -> None:
        ensure_dirs()
        write_json(QUEUE_FILE, {
            "paused": self._paused,
            "pending": map_paths(self._pending, to_portable),
            "done_count": self._done_count,
            "active": map_paths(self._active, to_portable),
        })

    # --- 读 ---
    def snapshot(self) -> dict[str, typing.Any]:
        with self._guard:
            payload: dict[str, typing.Any] = {
                "paused": self._paused,
                "active": dict(self._active) if self._active else None,
                "pending": [dict(x) for x in self._pending],
                "pending_count": len(self._pending),
                "history_count": self._done_count,
                "system_busy": self._active is not None,
                "system_title": (self._active or {}).get("title", ""),
            }
            return payload

    # --- 写 ---
    def set_worker(self, fn: Fn[[dict[str, typing.Any]], None]) -> None:
        self._worker = fn

    def take_interrupted(self) -> list[dict[str, typing.Any]]:
        """取出上次进程退出时还挂在 active 上的条目（取过就清空，只报一次）。"""
        with self._guard:
            items = list(self._interrupted)
            self._interrupted = []
            if items:
                self._save()
        return items

    def add(self, kind: str, title: str, params: dict[str, typing.Any]) -> dict[str, typing.Any]:
        item = {"id": uuid.uuid4().hex[:8], "kind": kind, "title": title, "params": params,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with self._guard:
            self._pending.append(item)
            self._save()
        return item

    def pause(self, paused: bool) -> dict[str, typing.Any]:
        with self._guard:
            self._paused = bool(paused)
            self._save()
        return self.snapshot()

    def clear(self) -> dict[str, typing.Any]:
        with self._guard:
            self._pending.clear()
            self._save()
        return self.snapshot()

    def reorder(self, item_id: str, direction: str = "", position: int | None = None,
                delta: int | None = None) -> dict[str, typing.Any]:
        moved = False
        with self._guard:
            idx = next((i for i, x in enumerate(self._pending) if x["id"] == item_id), None)
            if idx is not None:
                if position is not None:
                    target = max(0, min(len(self._pending) - 1, int(position)))
                elif delta is not None:
                    target = max(0, min(len(self._pending) - 1, idx + int(delta)))
                elif direction in ("up", "top", "first"):
                    target = 0 if direction in ("top", "first") else max(0, idx - 1)
                elif direction in ("down", "bottom", "last"):
                    target = (len(self._pending) - 1) if direction in ("bottom", "last") else min(len(self._pending) - 1, idx + 1)
                else:
                    target = idx
                item = self._pending.pop(idx)
                self._pending.insert(target, item)
                moved = target != idx
                self._save()
        return {**self.snapshot(), "ok": moved}

    def remove(self, item_id: str) -> dict[str, typing.Any]:
        with self._guard:
            before = len(self._pending)
            self._pending = [x for x in self._pending if x["id"] != item_id]
            removed = len(self._pending) != before
            self._save()
            snap = {
                "paused": self._paused,
                "active": dict(self._active) if self._active else None,
                "pending": [dict(x) for x in self._pending],
                "pending_count": len(self._pending),
                "history_count": self._done_count,
                "system_busy": self._active is not None,
                "system_title": (self._active or {}).get("title", ""),
                "ok": removed,
            }
        return snap

    # --- 消费 ---
    def take_next(self, is_idle: bool) -> dict[str, typing.Any] | None:
        with self._guard:
            if self._paused or not is_idle or self._active is not None or not self._pending:
                return  # 暂停 / 忙 / 已占位 / 空队列都轮不到取项
            item = self._pending.pop(0)
            self._active = item
            self._save()
            return dict(item)

    def finish_active(self, ok: bool) -> None:
        with self._guard:
            self._active = None
            if ok:
                self._done_count += 1
            self._save()


