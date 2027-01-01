"""我们自己的下载器：多线路 + 多连接分段 + 断点续传 + 完整性校验。

设计取舍（跟“怎么才能快”直接相关）：
- 线路：一条记录可以带多个候选地址（主线路 + 备用线路）。先 HEAD 探活，挑真能用的那条，
  连不上就换下一条，不会一条线路卡死整批。
- 分段：服务器给 Accept-Ranges 且文件够大时，开 N 路 Range 并发，每路各写一个 .seg 文件，
  最后按顺序拼回 .part。国内走 CDN 时单连接经常只有几 MB/s，多连接能明显拉高。
- 续传：`.part.json` 记来源、总长与分段进度；重试时只补没下完的段，不从头再来。
- 校验：先比对总字节数，再按需比 sha256；.safetensors 额外读文件头，头不完整就当失败。
- 取消：外部给一个回调，任何时刻都能干净停下（保留 .part 供下次续传）。
"""

import hashlib, json, pathlib, threading, time, typing
from urllib import request as webget

from .atomicio import write_json

UA = "PigHoush-Tela/0.11 (+https://github.com/PigHoush/PigHoush-Tela)"
CHUNK = 1 << 20
MIN_SPLIT = 32 << 20          # 小于 32MB 不值得分段
MAX_CONN = 8
SEG_MIN = 8 << 20             # 每段至少 8MB，避免开太多小段


def _open(url: str, headers: dict[str, str] | None = None, method: str = "GET",
          timeout: float = 30):
    req = webget.Request(url, method=method, headers={"User-Agent": UA, **(headers or {})})
    return webget.urlopen(req, timeout=timeout)


def probe(url: str, timeout: float = 20) -> dict[str, typing.Any]:
    """HEAD 探活：能不能连、多大、认不认 Range。连不上就返回 ok=False，不抛异常。"""
    out = {"url": url, "ok": False, "bytes": 0, "ranges": False, "error": ""}
    try:
        with _open(url, method="HEAD", timeout=timeout) as resp:
            out["ok"] = getattr(resp, "status", 200) == 200
            out["bytes"] = int(resp.headers.get("content-length") or 0)
            out["ranges"] = str(resp.headers.get("accept-ranges") or "").lower() == "bytes"
            out["final_url"] = resp.geturl()
    except Exception as err:
        out["error"] = f"{type(err).__name__}: {err}"
    return out


def _sha256(path: pathlib.Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for buf in iter(lambda: fh.read(CHUNK), b""):
            hasher.update(buf)
    return hasher.hexdigest()


def _safetensors_head_ok(path: pathlib.Path) -> bool:
    """.safetensors 头 = 8 字节长度 + JSON；头读不出就说明文件被截断。"""
    try:
        with path.open("rb") as fh:
            raw = fh.read(8)
            if len(raw) < 8:
                return False
            size = int.from_bytes(raw, "little")
            if not (8 < size < 200 << 20):
                return False
            head = fh.read(min(size, 64 << 10))
            return head.lstrip()[:1] == b"{"
    except Exception:
        return False


def _plan_segments(total: int) -> list[tuple[int, int]]:
    if total <= 0:
        return [(0, -1)]
    count = max(1, min(MAX_CONN, total // SEG_MIN))
    if total < MIN_SPLIT:
        count = 1
    step = total // count
    segs: list[tuple[int, int]] = []
    for i in range(count):
        start = i * step
        end = total - 1 if i == count - 1 else start + step - 1
        segs.append((start, end))
    return segs


def _download_segment(url: str, start: int, end: int, seg_path: pathlib.Path,
                      on_bytes, cancel) -> None:
    """下一段；已存在的部分按字节续传。"""
    have = seg_path.stat().st_size if seg_path.exists() else 0
    want = end - start + 1
    if have >= want:
        on_bytes(0)
        return
    if have > 0:
        start += have
    mode = "ab" if have > 0 else "wb"
    with _open(url, headers={"Range": f"bytes={start}-{end}"}, timeout=60) as resp, \
            seg_path.open(mode) as fh:
        status = getattr(resp, "status", 200)
        if status != 206 and status != 200:
            raise RuntimeError(f"分段请求被拒：HTTP {status}")
        while True:
            if cancel():
                raise RuntimeError("任务已取消")
            buf = resp.read(CHUNK)
            if not buf:
                break
            fh.write(buf)
            on_bytes(len(buf))


def fetch(record: dict[str, typing.Any], dst: pathlib.Path, on_log=None,
          on_bytes=None, on_total=None, cancel=lambda: False) -> dict[str, typing.Any]:
    """按一条记录把权重下到 dst。返回 {ok, url, bytes, verified, error, resumed}。"""
    log = on_log or (lambda _t: None)
    add = on_bytes or (lambda _n: None)
    tell_total = on_total or (lambda _n: None)
    urls: list[str] = [str(u) for u in (record.get("urls") or []) if str(u).strip()]
    if record.get("url"):
        urls.insert(0, str(record["url"]))
    urls = [u for u in dict.fromkeys(urls) if u.startswith(("http://", "https://"))]
    if not urls:
        return {"ok": False, "error": "没有可用下载地址"}

    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_suffix(dst.suffix + ".part")
    seg_dir = dst.with_suffix(dst.suffix + ".seg")
    meta_path = dst.with_suffix(dst.suffix + ".part.json")

    want_sha = str(record.get("sha256") or "").strip().lower()
    want_bytes = int(record.get("bytes") or 0)

    last_error = ""
    for url in urls:
        info = probe(url)
        if not info["ok"]:
            last_error = f"{url} 连不上（{info['error']}）"
            log(f"这条线路不通，换下一条：{last_error}")
            continue
        total = int(info["bytes"] or want_bytes or 0)
        if total:
            tell_total(total)
        log(f"线路可用：{url}（{round(total / (1024 ** 3), 2)}G，"
            f"{'支持分段' if info['ranges'] else '单连接'}）")

        segs = _plan_segments(total) if info["ranges"] else [(0, -1)]
        seg_dir.mkdir(parents=True, exist_ok=True)
        state = {"resumed": False}

        def seg_file(idx: int) -> pathlib.Path:
            return seg_dir / f"{idx:03d}.part"

        # 生成阶段：给每段一份真实地址与范围，写进 meta 方便下次续传
        meta = {"url": url, "total": total, "ranges": bool(info["ranges"]),
                "segs": [{"idx": i, "start": s, "end": e} for i, (s, e) in enumerate(segs)],
                "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        old = {}
        if meta_path.exists():
            try:
                old = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                old = {}
        if old.get("total") == total and old.get("segs"):
            meta["segs"] = old["segs"]
            state["resumed"] = True
        write_json(meta_path, meta)

        errors: list[str] = []
        lock = threading.Lock()

        def worker(idx: int, start: int, end: int) -> None:
            try:
                _download_segment(url, start, end, seg_file(idx), add, cancel)
            except Exception as err:
                with lock:
                    errors.append(f"第{idx + 1}段 {type(err).__name__}: {err}")

        try:
            threads = [threading.Thread(target=worker, args=(m["idx"], m["start"], m["end"]),
                                        daemon=True)
                       for m in meta["segs"]]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            if cancel():
                raise RuntimeError("任务已取消")
            if errors:
                raise RuntimeError("；".join(errors[:3]))

            # 拼回：按序写入 part，边写边校验总长
            with part.open("wb") as out:
                for m in meta["segs"]:
                    seg = seg_file(m["idx"])
                    if not seg.exists():
                        raise RuntimeError(f"缺第 {m['idx'] + 1} 段产物")
                    with seg.open("rb") as fh:
                        for buf in iter(lambda: fh.read(CHUNK), b""):
                            out.write(buf)
            got = part.stat().st_size
            if total and got != total:
                raise RuntimeError(f"拼接后大小不符：期望 {total} 实际 {got}")
            if want_sha:
                if _sha256(part).lower() != want_sha:
                    raise RuntimeError("sha256 不符，文件可能残缺")
            if dst.suffix.lower() == ".safetensors" and not _safetensors_head_ok(part):
                raise RuntimeError("safetensors 头部读不出来，按残缺处理")

            if dst.exists():
                dst.unlink()
            part.replace(dst)
            for m in meta["segs"]:
                try:
                    seg_file(m["idx"]).unlink()
                except OSError:
                    pass
            meta_path.unlink(missing_ok=True)
            try:
                seg_dir.rmdir()
            except OSError:
                pass
            return {"ok": True, "url": url, "bytes": got, "verified": True,
                    "resumed": state["resumed"]}
        except Exception as err:
            last_error = f"{url} → {type(err).__name__}: {err}"
            log(f"这条线路失败：{last_error}")
            continue

    return {"ok": False, "error": last_error or "所有线路都失败"}


def fetch_many(records: list[dict[str, typing.Any]], dest_root: pathlib.Path,
               on_log=None, on_bytes=None, on_item=None, on_total=None,
               cancel=lambda: False) -> dict[str, typing.Any]:
    done, failed = [], []
    for i, rec in enumerate(records, 1):
        if cancel():
            break
        name = str(rec.get("name") or rec.get("target") or "?")
        target = dest_root / str(rec.get("target") or name)
        if on_item:
            on_item(i, len(records), name)
        if target.exists() and target.stat().st_size > 8:
            if on_log:
                on_log(f"[{i}/{len(records)}] 已存在，跳过：{target.name}")
            done.append(str(target))
            continue
        got = fetch(rec, target, on_log=on_log, on_bytes=on_bytes,
                    on_total=on_total, cancel=cancel)
        if got["ok"]:
            done.append(str(target))
            if on_log:
                on_log(f"[{i}/{len(records)}] 完成：{target.name}")
                if got.get("resumed"):
                    on_log("（这次是接着上次的进度下完的）")
        else:
            failed.append({"id": rec.get("id"), "target": rec.get("target"),
                           "name": name, "error": got.get("error", "")})
            if on_log:
                on_log(f"[{i}/{len(records)}] 失败：{name} · {got.get('error')}")
    return {"ok": not failed, "done": done, "failed": failed}
