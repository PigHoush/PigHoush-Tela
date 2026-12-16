"""和兼容 OpenAI 协议的写作模型对话：只做两件事——列模型、测一次连通性。

key 只在请求里用一次，不落盘、不回传；报错一律翻译成看得懂的中文。
"""

import json, time, typing
from urllib import request as webget, error as webget_error


def _base(raw: str) -> str:
    base = str(raw or "").strip().rstrip("/")
    if base == "":
        raise ValueError("先填接口地址，例如 https://…/v1")
    return base


def _get(base: str, key: str, tail: str, timeout: float = 20) -> dict[str, typing.Any]:
    req = webget.Request(base + tail, method="GET",
                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with webget.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read() or b"{}")
    except webget_error.HTTPError as err:
        raise ValueError(f"接口返回 {err.code}：{_snippet(err)}")
    except Exception as err:
        raise ValueError(f"连不上接口：{_why(err)}")


def _post(base: str, key: str, tail: str, body: dict[str, typing.Any], timeout: float = 60) -> dict[str, typing.Any]:
    req = webget.Request(base + tail, method="POST",
                         data=json.dumps(body).encode("utf-8"),
                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with webget.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read() or b"{}")
    except webget_error.HTTPError as err:
        raise ValueError(f"接口返回 {err.code}：{_snippet(err)}")
    except Exception as err:
        raise ValueError(f"连不上接口：{_why(err)}")


def _snippet(err: typing.Any) -> str:
    try:
        body = err.read().decode("utf-8", errors="replace")
    except Exception:
        return "无法读取响应"
    body = " ".join(body.split())
    return body[:160] or "响应为空"


def _why(err: Exception) -> str:
    """把底层原因翻成人话：拒绝连接 / 名字解析失败 / 超时，各自的说法不一样。"""
    reason = getattr(err, "reason", None)
    text = " ".join(str(reason if reason is not None else err).split())
    low = text.lower()
    if "refused" in low or "10061" in low:
        return "对方拒绝连接（地址或端口不对，或本地网络不通）"
    if "name or service" in low or "getaddrinfo" in low or "11001" in low:
        return "域名解析失败（地址打错了，或本机 DNS 不通）"
    if "timed out" in low or "timeout" in low:
        return "等不到回应（超时，可能是地址不对或网络被墙）"
    if "certificate" in low or "ssl" in low:
        return "证书校验没过（地址可能不是 https 正规站点）"
    return text[:160] or type(err).__name__


def list_models(base_raw: str, key: str) -> list[str]:
    base = _base(base_raw)
    if not str(key or "").strip():
        raise ValueError("还没有填 key")
    data = _get(base, key, "/models")
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        rows = data.get("models") if isinstance(data, dict) else None
    names: list[str] = []
    for row in rows or []:
        if isinstance(row, dict):
            got = row.get("id") or row.get("name") or row.get("model")
        else:
            got = row
        if isinstance(got, str) and got.strip():
            names.append(got.strip())
    if not names:
        raise ValueError("接口没返回任何模型，确认这个地址是不是 /v1 结尾")
    return names


def test(base_raw: str, key: str, model: str) -> dict[str, typing.Any]:
    base = _base(base_raw)
    if not str(key or "").strip():
        raise ValueError("还没有填 key")
    used = str(model or "").strip()
    if not used:
        models = list_models(base, key)
        used = models[0]
    body = {"model": used, "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 16, "temperature": 0}
    at = time.time()
    data = _post(base, key, "/chat/completions", body, timeout=40)
    latency = int((time.time() - at) * 1000)
    choices = data.get("choices") if isinstance(data, dict) else None
    if not choices:
        raise ValueError("接口通了，但返回里没有 choices，可能不是对话模型地址")
    return {"ok": True, "model": used, "latency_ms": latency}
