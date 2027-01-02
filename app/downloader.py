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

import hashlib, json, pathlib, shutil, threading, time, typing
from urllib import request as webget

from .atomicio import write_json

UA = "PigHoush-Tela/0.11 (+https://github.com/PigHoush/PigHoush-Tela)"
CHUNK = 1 << 20
MIN_SPLIT = 32 << 20          # 小于 32MB 不值得分段
MAX_CONN = 8
SEG_MIN = 8 << 20             # 每段至少 8MB，避免开太多小段
RETRIES = 3                   # 每条线路断了自动续传重试次数（不含首次）


class _IntegrityError(RuntimeError):
    """文件下完但校验不过：换线路，不在同一份坏文件上原地重试。"""


def _open(url: str, headers: dict[str, str] | None = None, method: str = "GET",
          timeout: float = 30):
    req = webget.Request(url, method=method, headers={"User-Agent": UA, **(headers or {})})
    return webget.urlopen(req, timeout=timeout)


def _probe_range(url: str, timeout: float = 20) -> dict[str, typing.Any]:
    """用 1 字节 Range GET 探活：ModelScope 的 /resolve/ 对 HEAD 常回 content-length=0。"""
    out = {"url": url, "ok": False, "bytes": 0, "ranges": False, "error": ""}
    try:
        with _open(url, headers={"Range": "bytes=0-0"}, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            out["ok"] = status in (200, 206)
            out["final_url"] = resp.geturl()
            cr = str(resp.headers.get("content-range") or "").strip()
            total = 0
            if cr and "/" in cr:
                tail = cr.rsplit("/", 1)[-1].strip()
                if tail.isdigit():
                    total = int(tail)
            if not total:
                total = int(resp.headers.get("content-length") or 0)
            out["bytes"] = total
            out["ranges"] = status == 206 or \
                str(resp.headers.get("accept-ranges") or "").lower() == "bytes"
    except Exception as err:
        out["error"] = f"{type(err).__name__}: {err}"
    return out


def probe(url: str, timeout: float = 20) -> dict[str, typing.Any]:
    """探活：能不能连、多大、认不认 Range。HEAD 拿不到长度时再用 Range GET 兜底。"""
    out = {"url": url, "ok": False, "bytes": 0, "ranges": False, "error": ""}
    try:
        with _open(url, method="HEAD", timeout=timeout) as resp:
            out["ok"] = getattr(resp, "status", 200) == 200
            out["bytes"] = int(resp.headers.get("content-length") or 0)
            out["ranges"] = str(resp.headers.get("accept-ranges") or "").lower() == "bytes"
            out["final_url"] = resp.geturl()
    except Exception as err:
        out["error"] = f"{type(err).__name__}: {err}"
    if out["ok"] and out["bytes"] > 0:
        return out
    ranged = _probe_range(url, timeout)
    if ranged["ok"]:
        return ranged
    if out["ok"] and not out["error"]:
        return out
    if ranged["error"]:
        out["error"] = ranged["error"]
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
    """下一段；已存在的部分按字节续传。end < 0 表示总长未知，单连接读到 EOF。"""
    old_have = seg_path.stat().st_size if seg_path.exists() else 0
    if end >= 0:
        want = end - start + 1
        have = old_have
        if have >= want:
            on_bytes(0)
            return
        req_start = start + have
        mode = "ab" if have > 0 else "wb"
        with _open(url, headers={"Range": f"bytes={req_start}-{end}"}, timeout=60) as resp:
            status = getattr(resp, "status", 200)
            if status not in (200, 206):
                raise RuntimeError(f"分段请求被拒：HTTP {status}")
            if status == 200 and have > 0:
                if start != 0:
                    raise _IntegrityError("服务器未按 Range 返回分段，无法从中间续传")
                on_bytes(-have)
                have = 0
                mode = "wb"
            with seg_path.open(mode) as fh:
                while have < want:
                    if cancel():
                        raise RuntimeError("任务已取消")
                    buf = resp.read(min(CHUNK, want - have))
                    if not buf:
                        break
                    fh.write(buf)
                    have += len(buf)
                    on_bytes(len(buf))
        got = seg_path.stat().st_size if seg_path.exists() else 0
        if got < want:
            raise RuntimeError(f"连接提前断开，本段还差 {want - got} 字节")
        return

    # 总长未知：单连接；之前若下了半截，就用 Range 从断点接着读
    have = old_have
    headers = {"Range": f"bytes={have}-"} if have > 0 else {}
    mode = "ab" if have > 0 else "wb"
    with _open(url, headers=headers, timeout=60) as resp:
        status = getattr(resp, "status", 200)
        if status not in (200, 206):
            raise RuntimeError(f"分段请求被拒：HTTP {status}")
        if status == 200 and have > 0:
            on_bytes(-have)
            have = 0
            mode = "wb"
        with seg_path.open(mode) as fh:
            while True:
                if cancel():
                    raise RuntimeError("任务已取消")
                buf = resp.read(CHUNK)
                if not buf:
                    break
                fh.write(buf)
                on_bytes(len(buf))


def _clear_partial(part: pathlib.Path, seg_dir: pathlib.Path, meta_path: pathlib.Path) -> None:
    try:
        part.unlink(missing_ok=True)
    except OSError:
        pass
    shutil.rmtree(seg_dir, ignore_errors=True)
    try:
        meta_path.unlink(missing_ok=True)
    except OSError:
        pass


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
        if cancel():
            break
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

        if info["ranges"]:
            segs = _plan_segments(total)
        elif total > 0:
            segs = [(0, total - 1)]
        else:
            segs = [(0, -1)]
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

        attempt = 0
        while attempt <= RETRIES:
            attempt += 1
            if cancel():
                last_error = f"{url} → 任务已取消"
                break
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

                # 拼回前先确认每段真下满（断线时 read 到 EOF 不一定抛异常）
                for m in meta["segs"]:
                    seg = seg_file(m["idx"])
                    if not seg.exists():
                        raise RuntimeError(f"缺第 {m['idx'] + 1} 段产物")
                    if m["end"] >= 0:
                        need = m["end"] - m["start"] + 1
                        got_seg = seg.stat().st_size
                        if got_seg < need:
                            raise RuntimeError(f"第 {m['idx'] + 1} 段未下完，还差 {need - got_seg} 字节")

                # 拼回：按序写入 part，边写边校验总长
                with part.open("wb") as out:
                    for m in meta["segs"]:
                        seg = seg_file(m["idx"])
                        with seg.open("rb") as fh:
                            for buf in iter(lambda: fh.read(CHUNK), b""):
                                out.write(buf)
                got = part.stat().st_size
                if total and got != total:
                    raise _IntegrityError(f"拼接后大小不符：期望 {total} 实际 {got}")
                if want_sha:
                    if _sha256(part).lower() != want_sha:
                        raise _IntegrityError("sha256 不符，文件可能残缺")
                if dst.suffix.lower() == ".safetensors" and not _safetensors_head_ok(part):
                    raise _IntegrityError("safetensors 头部读不出来，按残缺处理")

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
                msg = str(err)
                if cancel() or "任务已取消" in msg:
                    last_error = f"{url} → 任务已取消"
                    break
                if isinstance(err, _IntegrityError):
                    last_error = f"{url} → {err}"
                    log(f"下载完整性没通过，清掉残片换下一条线路：{last_error}")
                    _clear_partial(part, seg_dir, meta_path)
                    break
                last_error = f"{url} → {type(err).__name__}: {err}"
                if attempt <= RETRIES:
                    wait = min(2 ** (attempt - 1), 8)
                    state["resumed"] = True
                    log(f"这条线路中断，{wait} 秒后自动续传重试（第 {attempt}/{RETRIES} 次）：{err}")
                    for _ in range(int(wait * 10)):
                        if cancel():
                            break
                        time.sleep(0.1)
                    continue
                log(f"这条线路重试 {RETRIES} 次仍失败：{last_error}")
                break

    if cancel():
        return {"ok": False, "error": "任务已取消"}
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
