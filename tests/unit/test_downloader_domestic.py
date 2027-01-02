# -*- coding: utf-8 -*-
"""模型下载：国内魔搭源优先 + 断线自动续传重试。"""
import http.server
import pathlib
import socketserver
import threading
from contextlib import contextmanager

import app.downloader as downloader
from app import registry


PAYLOAD = bytes(range(256)) * (8 * 1024)  # 2 MiB，走单段 Range，不触发 safetensors 头校验


class _FlakyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    hits: list[str] = []

    def log_message(self, *args):  # noqa: D401 - 测试静音
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(PAYLOAD)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range") or ""
        type(self).hits.append(rng)
        start, end = 0, len(PAYLOAD) - 1
        if rng.startswith("bytes=") and "-" in rng:
            a, b = rng[6:].split("-", 1)
            start = int(a or 0)
            end = int(b) if b else end
        body = PAYLOAD[start:end + 1]
        self.send_response(206)
        self.send_header("Content-Range", f"bytes {start}-{end}/{len(PAYLOAD)}")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        if len(type(self).hits) == 1:
            # 第一次故意只写 30% 就断线
            self.wfile.write(body[:len(body) * 3 // 10])
            self.wfile.flush()
            self.close_connection = True
            try:
                self.connection.shutdown(2)
            except OSError:
                pass
            return
        self.wfile.write(body)
        self.wfile.flush()


class _ZeroHeadHandler(http.server.BaseHTTPRequestHandler):
    """模拟魔搭 /resolve/：HEAD 回 200 但长度 0，GET Range 才给真实总长。"""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.send_response(206)
        self.send_header("Content-Range", "bytes 0-0/123456789")
        self.send_header("Content-Length", "1")
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.wfile.write(b"x")


@contextmanager
def _server(handler):
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()


def test_catalog_files_have_domestic_modelscope_first():
    rows = {r["id"]: r for r in registry.MODEL_CATALOG}
    lx = rows["lora_lightx2v_fl2va_8step"]
    assert lx["filename"] == "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"
    assert lx["ms_repo"] == "Comfy-Org/MiniMax-H3"
    assert lx["ms_path"].endswith("/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors")
    assert "768p" in lx["alt_filenames"][0], "旧文件名只留作别名，不能再拿它去请求 404"
    for mid in ("upscaler_relayvsr_x2", "upscaler_seedvr2_7b_sharp", "image_vae_2d"):
        assert rows[mid]["ms_repo"] and rows[mid]["ms_path"], f"{mid} 应补上魔搭国内源"


def test_probe_falls_back_to_range_get_when_head_has_no_length():
    with _server(_ZeroHeadHandler) as base:
        got = downloader.probe(base + "/zeros.bin")
    assert got["ok"] is True
    assert got["bytes"] == 123456789
    assert got["ranges"] is True


def test_fetch_auto_retries_and_resumes_after_disconnect(tmp_path):
    _FlakyHandler.hits = []
    logs: list[str] = []
    seen_total: list[int] = []
    with _server(_FlakyHandler) as base:
        url = base + "/model.bin"
        got = downloader.fetch(
            {"url": url, "bytes": len(PAYLOAD)},
            tmp_path / "model.bin",
            on_log=logs.append,
            on_total=seen_total.append,
        )
    assert got["ok"] is True, got
    assert (tmp_path / "model.bin").read_bytes() == PAYLOAD
    assert len(_FlakyHandler.hits) >= 2, "第一次断线后应自动再发请求续传"
    assert _FlakyHandler.hits[0].startswith("bytes=0-")
    assert not _FlakyHandler.hits[1].startswith("bytes=0-"), "重试应从上一次断点续传，而不是从头再来"
    assert any("自动续传重试" in x for x in logs), logs
    assert got["bytes"] == len(PAYLOAD)
    assert seen_total and seen_total[0] == len(PAYLOAD)
    leftovers = list((tmp_path / "model.bin").parent.glob("model.bin.*"))
    assert leftovers == [], f"下载完成后不应留下临时文件：{leftovers}"
