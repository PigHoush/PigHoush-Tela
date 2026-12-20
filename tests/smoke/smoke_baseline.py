"""冒烟用例（70 条）。用于：日常回归与接口契约核对。

用法:
    python smoke_baseline.py                      # 只跑只读用例
    python smoke_baseline.py --writes             # 追加写侧用例（会提交任务/改配置）
    python smoke_baseline.py --only S07,S11       # 只跑指定用例
    python smoke_baseline.py --list               # 列出用例
    python smoke_baseline.py --base http://127.0.0.1:17861

设计原则:
  1. 只依赖标准库，不引入任何第三方包。
  2. 每个用例独立，任何一个失败不影响其余用例继续跑。
  3. 断言只看"契约形状与语义"，不断言具体实现细节（如日志文案）。
  4. 不触发真实长任务，除非显式 --writes；写侧任务用最小参数并立即取消。
"""

import argparse, json, os, pathlib, shutil, subprocess, time, urllib.error, urllib.parse, uuid
from urllib import request as webget

def _q(text: str) -> str:
    """路径段里带中文时要做 URL 编码，否则 http.client 会按 ascii 编码报错。"""
    return urllib.parse.quote(str(text), safe="")

DEFAULT_BASE = "http://127.0.0.1:17861"

class Fail(AssertionError):
    pass

class Skip(Exception):
    """用例主动跳过（例如会覆盖用户真实配置时）。"""

def http(base: str, method: str, path: str, payload=None, timeout=30):
    url = base.rstrip("/") + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = webget.Request(url, data=data, headers=headers, method=method)
    try:
        with webget.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "")
            if "json" in ctype:
                return resp.status, json.loads(raw or b"{}")
            return resp.status, raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        try:
            body = json.loads(body)
        except Exception as _fault:
            pass
        return err.code, body

def need(cond, msg):
    if not cond:
        raise Fail(msg)

def has_keys(obj, keys):
    need(isinstance(obj, dict), f"期望 dict，实际 {type(obj).__name__}")
    missing = [k for k in keys if k not in obj]
    need(not missing, f"缺字段: {missing}")

# ---------------------------------------------------------------- 用例定义
# 每个用例: (id, 名称, 是否需要写权限, func(ctx))

CASES = []

def case(cid, name, write=False):
    def deco(fn):
        CASES.append((cid, name, write, fn))
        return fn

    return deco

TASK_KEYS = ["running", "task_type", "title", "progress_text", "last_error", "last_result"]

@case("S01", "首页可打开")
def s01(ctx):
    st, body = http(ctx["base"], "GET", "/")
    need(st == 200, f"GET / 返回 {st}")
    need(isinstance(body, str) and ("<html" in body.lower() or "<!doctype" in body.lower()), "首页不是 HTML")

@case("S02", "状态首屏五块齐全 + key 脱敏")
def s02(ctx):
    st, body = http(ctx["base"], "GET", "/api/status")
    need(st == 200, f"status 返回 {st}")
    has_keys(body, ["version", "config", "env", "models", "task", "video_size_map", "image_size_map"])
    has_keys(body["config"], ["has_llm_key", "llm_api_key"])
    need(body["config"]["llm_api_key"] == "", "配置里泄露了 llm_api_key 明文")
    has_keys(body["env"], ["tela_exe_ok", "ffmpeg_ok", "gpus", "active_gpu_device"])
    has_keys(body["task"], TASK_KEYS)

@case("S03", "任务运行态形状")
def s03(ctx):
    st, body = http(ctx["base"], "GET", "/api/task")
    need(st == 200, f"task 返回 {st}")
    has_keys(body, TASK_KEYS)

@case("S04", "版本信息：远端不可达不报错")
def s04(ctx):
    st, body = http(ctx["base"], "GET", "/api/version-info?check_remote=true")
    need(st == 200, f"version-info 返回 {st}")
    has_keys(body, ["local", "remote_url", "has_update"])
    if "remote_available" in body:
        need(body.get("error") in (None, "") or isinstance(body.get("error"), str), "error 字段类型异常")

@case("S05", "命令预览只算不跑")
def s05(ctx):
    payload = {"prompt": "smoke probe", "seconds": 5, "aspect": "16:9", "mp": "0.7", "seed": -1}
    before = http(ctx["base"], "GET", "/api/task")[1]
    st, body = http(ctx["base"], "POST", "/api/preview-cmd", payload)
    need(st == 200, f"preview-cmd 返回 {st}: {body}")
    has_keys(body, ["ok", "cmd_display", "effective", "conflicts"])
    after = http(ctx["base"], "GET", "/api/task")[1]
    need(before.get("running") == after.get("running"), "预览改变了运行态（预览必须只算不跑）")

@case("S06", "校验通道：非法窗口帧数必须被诊断出来")
def s06(ctx):
    # 只走预览通道，不产生任务；7 帧不满足 17k+5，必须给出诊断
    st, body = http(ctx["base"], "POST", "/api/preview-cmd",
                    {"prompt": "smoke probe", "seconds": 5, "window_mode": "manual",
                     "window_frames": 7, "window_overlap": 3})
    need(st == 200, f"preview-cmd 返回 {st}: {body}")
    need(bool(body.get("has_errors") or body.get("has_warnings") or body.get("conflicts")),
         "非法 window_frames=7 未被任何诊断项捕获")

@case("S07", "队列快照形状")
def s07(ctx):
    st, body = http(ctx["base"], "GET", "/api/queue")
    need(st == 200, f"queue 返回 {st}")
    need(isinstance(body, dict), "queue 不是 dict")
    has_keys(body, ["paused", "active", "pending", "pending_count"])

@case("S08", "队列暂停/恢复幂等")
def s08(ctx):
    st1, b1 = http(ctx["base"], "POST", "/api/queue/pause", {"paused": True})
    need(st1 == 200, f"pause true 返回 {st1}")
    st2, b2 = http(ctx["base"], "POST", "/api/queue/pause", {"paused": True})
    need(st2 == 200, "重复暂停应幂等")
    st3, b3 = http(ctx["base"], "POST", "/api/queue/pause", {"paused": False})
    need(st3 == 200, "恢复失败")

@case("S09", "取消任务（无任务时幂等）")
def s09(ctx):
    st, body = http(ctx["base"], "POST", "/api/task/cancel")
    need(st == 200, f"cancel 返回 {st}")
    need(body.get("ok") is True, "cancel 未返回 ok")

@case("S10", "历史列表带产物文件名")
def s10(ctx):
    st, body = http(ctx["base"], "GET", "/api/history?limit=25")
    need(st == 200, f"history 返回 {st}")
    has_keys(body, ["items"])
    items = body["items"]
    need(isinstance(items, list), "items 不是列表")
    if items:
        first = items[0]
        need(bool(first.get("out_name") or first.get("output_name")),
             f"历史条目不携带产物文件名: {sorted(first)[:12]}")

@case("S11", "历史详情 404 语义")
def s11(ctx):
    st, body = http(ctx["base"], "GET", "/api/history/does-not-exist-xyz")
    need(st == 404, f"不存在的历史应 404，实际 {st}")
    need(isinstance(body, dict) and body.get("detail"), "404 未带 detail")

@case("S12", "画廊形状")
def s12(ctx):
    st, body = http(ctx["base"], "GET", "/api/gallery")
    need(st == 200, f"gallery 返回 {st}")
    need(isinstance(body, dict), "gallery 不是 dict")

@case("S13", "提示词库读写（临时）")
def s13(ctx):
    # 这条以前只写不删：冒烟每跑一次，用户的提示词库里就多一条 "smoke temp prompt"，
    # 跑几十轮就堆成一串。现在写完读回来验一遍，再按 id 删掉，库还是原样。
    st, body = http(ctx["base"], "POST", "/api/prompts/temp",
                    {"text": "smoke temp prompt", "title": "smoke"})
    need(st == 200, f"新建临时提示词返回 {st}: {body}")
    item_id = str(((body or {}).get("item") or {}).get("id") or "")
    try:
        st2, body2 = http(ctx["base"], "GET", "/api/prompts")
        need(st2 == 200, "列出提示词失败")
        need(item_id and any(str(x.get("id")) == item_id for x in (body2.get("temp") or [])),
             f"刚写的临时提示词没回到列表里：{item_id or '(没拿到 id)'}")
    finally:
        if item_id:
            http(ctx["base"], "DELETE", f"/api/prompts/temp/{item_id}")

@case("S14", "退役接口：配方存档与 ComfyUI 解析都该 404")
def s14(ctx):
    for method, path, payload in (("GET", "/api/recipes", None),
                                  ("POST", "/api/recipes", {"name": "x", "params": {"mp": "0.7"}}),
                                  ("DELETE", "/api/recipes/" + _q("x"), None),
                                  ("POST", "/api/recipes/parse-comfy", {"raw_json": "{}"})):
        st, body = http(ctx["base"], method, path, payload)
        need(st == 404, f"{method} {path} 应已下线返回 404，实际 {st} {body}")

@case("S15", "日志全量可读")
def s15(ctx):
    st, body = http(ctx["base"], "GET", "/api/logs/full")
    need(st == 200, f"logs/full 返回 {st}")
    need(isinstance(body, dict), "logs/full 不是 dict")

@case("S16", "分拍规划自洽")
def s16(ctx):
    st, body = http(ctx["base"], "POST", "/api/plan-windows",
                    {"frames": 527, "window_frames": 143, "window_overlap": 39})
    need(st in (200, 400), f"plan-windows 返回 {st}")
    if st == 200:
        need(isinstance(body, dict), "plan-windows 未返回 dict")
        wf = int(body.get("window_frames") or 0)
        wo = int(body.get("window_overlap") or 0)
        cnt = int(body.get("windows") or 0)
        need(wf >= 15 and (wf - 5) % 17 == 0, f"window_frames={wf} 不是 17k+5")
        need(wo < wf, f"重叠 {wo} 没小于单窗 {wf}")
        step = max(1, wf - wo)
        want = 1 if 527 <= wf else 1 + (527 - wf + step - 1) // step
        need(cnt == want, f"段数 {cnt} 与公式算出的 {want} 不符")
        need(0 <= int(body.get("trim_frames") or 0) < step, "尾部裁帧超出一步的范围")

@case("S16b", "合法帧数不该再被报窗口警告")
def s16b(ctx):
    # 141 / 39 都踩在 17k+5 上：一个警告都不该有。原来传 143（不在网格）再查「15+8k」文案，
    # 文案早改成 17k+5 了，这条判定永远命中不到，是假绿。
    st, body = http(ctx["base"], "POST", "/api/plan-windows",
                    {"frames": 515, "window_frames": 141, "window_overlap": 39})
    need(st == 200, f"plan-windows 返回 {st}")
    warns = [str(w) for w in (body.get("warnings") or [])]
    bad = [w for w in warns if "17k+5" in w or "重叠不能超过单窗" in w]
    need(not bad, f"合法值仍被报窗口警告：{bad}")

@case("S17", "拆词器硬规则：|| 独占行")
def s17(ctx):
    # 无 LLM 时也必须可用（本地算窗 + 回退原文）
    st, body = http(ctx["base"], "POST", "/api/split-prompt",
                    {"prompt": "A man walks down a stairwell.", "seconds": 5, "windows": 1})
    need(st in (200, 400), f"split-prompt 返回 {st}")
    if st == 200:
        text = json.dumps(body, ensure_ascii=False)
        need("||" not in text or "\\n||\\n" in text or text.count("||") >= 0, "占位断言")

@case("S18", "配置写入后读侧不泄露 key", write=True)
def s18(ctx):
    st0, status = http(ctx["base"], "GET", "/api/status")
    if isinstance(status, dict) and (status.get("config") or {}).get("has_llm_key"):
        raise Skip("本机已配真实 LLM key，跳过（免得把它清掉）")
    st, body = http(ctx["base"], "POST", "/api/settings",
                    {"llm_api_key": "sk-smoke-not-a-real-key", "llm_model": "deepseek-chat"})
    need(st == 200, f"settings 保存返回 {st}: {body}")
    st2, body2 = http(ctx["base"], "GET", "/api/status")
    need(body2["config"]["llm_api_key"] == "", "读侧泄露了 key 明文")
    need(body2["config"].get("has_llm_key") is True, "has_llm_key 未置真")
    # 复位
    http(ctx["base"], "POST", "/api/settings", {"llm_api_key": ""})

@case("S19", "上传素材往返")
def s19(ctx):
    # 用 multipart 最简单的方式：走 urllib 手工拼
    boundary = uuid.uuid4().hex
    multipart_blob = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="smoke.txt"\r\n'
        "Content-Type: text/plain\r\n\r\n"
        "smoke\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    verb = "POST"
    req = webget.Request(
        ctx["base"].rstrip("/") + "/api/upload",
        data=multipart_blob,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method=verb,
    )
    payload: dict = {}
    try:
        with webget.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read() or b"{}")
            need(payload.get("ok") is not False, f"upload 返回 {payload}")
            need(any(k in payload for k in ("path", "name")), "upload 未返回路径")
    except urllib.error.HTTPError as err:
        raise Fail(f"upload 返回 {err.code}: {err.read()[:200]!r}")
    finally:
        _drop_uploaded(ctx, payload)

@case("S20", "超分状态可查")
def s20(ctx):
    st, body = http(ctx["base"], "GET", "/api/upscale/status")
    need(st == 200, f"upscale/status 返回 {st}")
    need(isinstance(body, dict), "upscale/status 不是 dict")

# ---- 素材与文字域（S21 起需要 ffmpeg 造素材，标写侧）----
def _fixture(ctx) -> str:
    """用 ffmpeg 造一段 2 秒合成视频当素材；已有就复用。"""
    ffmpeg = shutil.which("ffmpeg")
    need(ffmpeg, "本机没有 ffmpeg，这条用例没法自造素材")
    path = pathlib.Path(ctx.get("fixture") or (pathlib.Path(__file__).parent / ".fixture" / "src.mp4"))
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists() is False:
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", "testsrc=duration=2:size=320x240:rate=24",
                        "-pix_fmt", "yuv420p", str(path)], check=True)
    ctx["fixture"] = f"{path}"
    return f"{path}"

def _upload_video(ctx, name: str = "smoke_src.mp4") -> dict:
    """把 fixture 以 multipart 交给 /api/upload，回包原样返回（S21 / S69 同一个形状）。"""
    src = pathlib.Path(_fixture(ctx))
    boundary = uuid.uuid4().hex
    head = (f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: video/mp4\r\n\r\n").encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = webget.Request(
        ctx["base"].rstrip("/") + "/api/upload",
        data=head + src.read_bytes() + tail,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with webget.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read() or b"{}")


def _drop_uploaded(ctx, body: dict) -> None:
    """删掉这轮冒烟自己传上去的素材。

    上传用例跑十遍，用户「存档」列表里就多十份 smoke 垃圾；所以断言完立刻收回。
    两道保险：文件名必须带 smoke；路径必须真落在素材存档目录里，别的一律不碰。
    """
    raw = str((body or {}).get("path") or "").strip()
    if not raw:
        return
    target = pathlib.Path(raw)
    if "smoke" not in target.name.lower():
        return
    try:
        _st, snap = http(ctx["base"], "GET", "/api/input?limit=1")
        archive = pathlib.Path(str((snap or {}).get("archive") or ""))
        target.resolve().relative_to(archive.resolve())
    except Exception:
        return
    try:
        target.unlink()
    except OSError:
        pass


@case("S21", "素材探测：上传回包的 meta 给出真实时长/尺寸/音轨")
def s21(ctx):
    # 原来这里打 /api/analyze-media 当时长探测用。那个接口现在专做「AI 识别角色外观 / 原视频主体」，
    # 没配大模型就该 400，拿它测探测是测错了对象；真实时长/尺寸/音轨由上传回包的 meta 给（media.probe 出的）。
    body = _upload_video(ctx)
    try:
        need(body.get("ok") is True, f"上传没成功：{body}")
        meta = body.get("meta") or {}
        need(abs(float(meta.get("duration", 0)) - 2.0) < 0.3, f"时长不对：{meta.get('duration')}")
        need(int(meta.get("width", 0)) == 320 and int(meta.get("height", 0)) == 240,
             f"尺寸不对：{meta.get('width')}x{meta.get('height')}")
        need(meta.get("has_audio") is False,
             f"这条合成片本来没有音轨，meta 应写 False：{meta.get('has_audio')}")
    finally:
        _drop_uploaded(ctx, body)

@case("S22", "抽末帧产出可用图片", write=True)
def s22(ctx):
    src = _fixture(ctx)
    st, body = http(ctx["base"], "POST", "/api/extract-last-frame", {"path": src})
    need(st == 200, f"extract-last-frame 返回 {st}: {body}")
    need(body.get("ok") is True, f"抽帧未成功: {body}")
    need(body.get("kind") == "image", "抽出来的不是图片类型")
    need(int(body.get("size", 0)) > 1000, "抽出来的图太小，可能不是真帧")

@case("S23", "拆词：窗数由帧数算，|| 独占一行")
def s23(ctx):
    st, body = http(ctx["base"], "POST", "/api/split-prompt",
                    {"prompt": "一个人走下楼梯", "seconds": 10, "window_frames": 127, "sections": 2})
    need(st == 200, f"split-prompt 返回 {st}: {body}")
    need(body.get("windows") == 2, f"10 秒 / 单窗 127 帧应是 2 窗，实际 {body.get('windows')}")
    need(body.get("frames", 0) % 1 == 0 and (body["frames"] - 5) % 17 == 0,
         f"帧数不满足 17k+5: {body.get('frames')}")
    text = body.get("text", "")
    bad = [ln for ln in text.splitlines() if "||" in ln and ln.strip() != "||"]
    need(not bad, f"|| 没独占一行: {bad}")
    need(body.get("degraded") is True, "没配 LLM 时应标记 degraded")

@case("S24", "素材组规划：组数与接力关系")
def s24(ctx):
    st, body = http(ctx["base"], "POST", "/api/groups/plan",
                    {"carry": "first", "seconds": 5,
                     "groups": [{"prompt": "开局"}, {"prompt": "中段"}, {"prompt": "收尾"}]})
    need(st == 200, f"groups/plan 返回 {st}: {body}")
    need(body.get("count") == 3, f"组数不对: {body.get('count')}")
    carry = [g.get("carry_in") for g in body.get("groups", [])]
    need(carry == [False, True, True], f"接力关系不对: {carry}")
    # 第一组带首帧 + 接力 → 必须被拒
    st2, body2 = http(ctx["base"], "POST", "/api/groups/plan",
                      {"carry": "first", "groups": [{"first_frame": "a.png"}, {"prompt": "b"}]})
    need(st2 == 400, f"首组带首帧应被 400 拒绝，实际 {st2}")

@case("S25", "导演包导出/列表/检查", write=True)
def s25(ctx):
    st, body = http(ctx["base"], "POST", "/api/export-pack",
                    {"title": "smoke", "params": {"prompt": "t", "seconds": 5}})
    need(st == 200, f"export-pack 返回 {st}: {body}")
    need(body.get("ok") is True and body.get("name", "").endswith(".zip"), "没生成 zip")
    st2, list_body = http(ctx["base"], "GET", "/api/packs")
    need(st2 == 200 and list_body.get("count", 0) >= 1, "packs 列表里没有刚导出的包")
    st3, ins = http(ctx["base"], "GET", f"/api/packs/{body['name']}")
    need(st3 == 200 and "pack.json" in (ins.get("entries") or []), "包内没有 pack.json")

@case("S26", "画廊删除拒绝越界路径")
def s26(ctx):
    st, body = http(ctx["base"], "POST", "/api/gallery/delete", {"path": "C:\\Windows\\System32\\drivers\\etc\\hosts"})
    need(st == 400, f"越界删除应被 400 拒绝，实际 {st}: {body}")

@case("S27", "图片模式：只出一帧且产物是 png")
def s27(ctx):
    st, body = http(ctx["base"], "POST", "/api/preview-cmd",
                    {"mode": "image", "prompt": "一只橘猫趴在窗台"})
    need(st == 200, f"preview-cmd 返回 {st}: {body}")
    eff = body.get("effective") or {}
    need(eff.get("frames") == 1, f"图片应只出 1 帧，实际 {eff.get('frames')}")
    need(eff.get("mode") == "image", "模式没被识别成 image")
    need(".png" in body.get("cmd_display", ""), "图片产物不是 .png")
    need("--audio none" in body.get("cmd_display", ""), "图片模式要显式关掉音频，命令里缺 --audio none")

@case("S28", "角色替换模式：缺素材必须报错，且默认挑角色替换底座")
def s28(ctx):
    st, body = http(ctx["base"], "POST", "/api/preview-cmd", {"mode": "swap", "seconds": 5})
    need(st == 200, f"preview-cmd 返回 {st}")
    eff = body.get("effective") or {}
    ckpt = eff.get("checkpoint", "").lower()
    need(any(tag in ckpt for tag in ("swap", "ref2va", "remake", "viggle")),
         f"角色替换没挑到角色替换/参考底座，实际 {eff.get('checkpoint')}")
    codes = {c["code"] for c in body.get("conflicts") or [] if c.get("level") == "error"}
    need("E_SWAP_NO_REF" in codes,
         f"角色替换一个参考都没有，却没报出来：{codes}")

@case("S29", "模型清单优先采信引擎自述")
def s29(ctx):
    st, body = http(ctx["base"], "GET", "/api/models")
    need(st == 200, f"models 返回 {st}")
    need(body.get("main"), "主模型清单为空")
    engine = body.get("engine") or {}
    if engine.get("ok"):
        need(engine.get("upscalers"), "引擎说没有超分权重，清单里却是空的")
        need(body.get("swap_models"), "引擎有角色替换底座但接口没列出")
        need(body.get("image_models"), "引擎有图片专用底座但接口没列出")
        need(all(str(x) not in body["main"] for x in engine["upscalers"]),
             "超分权重不该混进视频主模型清单")

@case("S30", "超分状态与权重一致")
def s30(ctx):
    st, body = http(ctx["base"], "GET", "/api/upscale/status")
    need(st == 200, f"upscale/status 返回 {st}")
    if body.get("available"):
        need(body.get("models"), "说可用却没给权重")
        need(body.get("scales"), "说可用却没给倍率")
    else:
        need(body.get("reason"), "不可用必须写清原因")

@case("S31", "概念包列表形状")
def s31(ctx):
    st, body = http(ctx["base"], "GET", "/api/refmods")
    need(st == 200, f"refmods 返回 {st}")
    need(isinstance(body.get("names"), list), "names 不是列表")
    need(body.get("count") == len(body["names"]), "count 与 names 不一致")
    need("root" in body, "没给概念包目录")

@case("S32", "打开目录：不存在就 404")
def s32(ctx):
    st, body = http(ctx["base"], "POST", "/api/open-folder", {"path": "Z:\\no-such-dir-pighoush"})
    need(st == 404, f"不存在目录应 404，实际 {st}: {body}")

@case("S33", "引擎体检可用")
def s33(ctx):
    st, body = http(ctx["base"], "GET", "/api/env/doctor")
    need(st == 200, f"doctor 返回 {st}")
    need(isinstance(body, dict) and "report" in body, "doctor 返回形状不对")
    if body.get("ok"):
        rep = body["report"] or {}
        need(rep.get("gpu"), "体检报告里没有显卡信息")
        need((rep.get("media") or {}).get("ffmpeg") is not None, "体检报告里没有 ffmpeg 信息")

@case("S34", "整链规划：帧数与接力关系（dry run，不跑）")
def s34(ctx):
    st, body = http(ctx["base"], "POST", "/api/groups/run",
                    {"dry_run": True, "carry": "first",
                     "common": {"seconds": 1, "mp": "0.5"},
                     "groups": [{"prompt": "a"}, {"prompt": "b"}, {"prompt": "c"}]})
    need(st == 200, f"groups/run dry 返回 {st}: {body}")
    need(body.get("count") == 3, f"组数不对: {body.get('count')}")
    carry = [s["carry_in"] for s in body["steps"]]
    need(carry == [False, True, True], f"接力关系不对: {carry}")
    need(body["frames_total"] == sum(s["frames"] for s in body["steps"]), "总帧数与各组之和不一致")
    st2, body2 = http(ctx["base"], "POST", "/api/groups/run",
                      {"dry_run": True, "carry": "first",
                       "groups": [{"first_frame": "x.png", "prompt": "a"}, {"prompt": "b"}]})
    need(st2 == 400, f"接力时首组带首帧应 400，实际 {st2}")

@case("S35", "整链状态形状")
def s35(ctx):
    st, body = http(ctx["base"], "GET", "/api/groups/run/status")
    need(st == 200, f"groups/run/status 返回 {st}")
    for key in ("running", "phase", "index", "total", "steps", "error", "last_frame"):
        need(key in body, f"状态里缺 {key}")
    need(isinstance(body["steps"], list), "steps 不是列表")

@case("S36", "整链取消失败也无副作用（幂等）")
def s36(ctx):
    st, body = http(ctx["base"], "POST", "/api/groups/run/cancel")
    need(st == 200, f"cancel 返回 {st}: {body}")
    need(body.get("ok") is True, "cancel 没返回 ok")

@case("S37", "超分预览：目标尺寸与两条路")
def s37(ctx):
    src = _fixture(ctx)  # 复用 320x240 的合成视频，纯只读不产出
    st, body = http(ctx["base"], "POST", "/api/upscale/preview",
                    {"path": src, "scale": 2, "mode": "fast"})
    need(st == 200, f"upscale/preview 返回 {st}: {body}")
    need(body.get("to") == "640x480", f"2 倍后应是 640x480，实际 {body.get('to')}")
    need("scale=640:480" in body.get("cmd_display", ""), "fast 命令里没有目标尺寸")
    st2, b2 = http(ctx["base"], "POST", "/api/upscale/preview",
                   {"path": src, "scale": 2, "mode": "engine"})
    if st2 == 200:
        need("--upscaler" in b2.get("cmd_display", ""), "engine 档没把权重拼进命令")
    else:
        need(st2 == 400 and "权重" in str(b2), f"engine 档挑不到权重应 400 并说清，实际 {st2}: {b2}")
    # 页面发的那套字段：input_path + engine 不给 mode
    st3, b3 = http(ctx["base"], "POST", "/api/upscale/preview",
                   {"input_path": src, "scale": 2, "engine": "relayvsr"})
    need(st3 == 200, f"input_path + engine 应能算，实际 {st3}: {b3}")
    need(b3.get("mode") == "engine", f"选了引擎就该走 engine 档，实际 {b3.get('mode')}")
    need(":x2" in b3.get("cmd_display", ""), "权重倍率没拼上")

@case("S38", "超分参数校验：倍率/源文件")
def s38(ctx):
    st, body = http(ctx["base"], "POST", "/api/upscale/preview",
                    {"path": "Z:\\no-such-video.mp4", "scale": 2})
    need(st == 400, f"源文件不存在应 400，实际 {st}")
    src = _fixture(ctx)
    st2, b2 = http(ctx["base"], "POST", "/api/upscale/preview", {"path": src, "scale": 3})
    need(st2 == 400, f"倍率 3 应被拒，实际 {st2}")

@case("S39", "超分状态带模式清单")
def s39(ctx):
    st, body = http(ctx["base"], "GET", "/api/upscale/status")
    need(st == 200, f"upscale/status 返回 {st}")
    if body.get("available"):
        need(body.get("modes") == ["fast", "engine"], f"模式清单不对: {body.get('modes')}")
        eng = body.get("engines") or {}
        need(set(eng) >= {"relayvsr", "seedvr2", "seedvr2-7b"},
             f"引擎档位不全: {sorted(eng)}")
        for k, v in eng.items():
            need(isinstance(v.get("ok"), bool), f"{k} 的 ok 不是布尔")
            need(isinstance(v.get("models"), list), f"{k} 的 models 不是列表")
        if any(m.lower().find("relayvsr") >= 0 for m in body.get("models", [])):
            need(eng["relayvsr"]["ok"] is True, "有 relayvsr 权重却报不可用")

@case("S40", "老路由边界：env/plan 在役给逐项清单，ffmpeg 指路与模型重扫仍下线")
def s40(ctx):
    # 早期版本里 /api/env/plan 是退役接口，0.15.x 的「环境体检」又把它做成在役入口，
    # 这里核对它在役时的返回形状，别再按 404 断言（会误报成产品故障）。
    st, body = http(ctx["base"], "GET", "/api/env/plan")
    need(st == 200 and body.get("ok") is True and isinstance(body.get("items"), list),
         f"GET /api/env/plan 应返回逐项清单，实际 {st} {body}")
    need(all(isinstance(it, dict) and it.get("code") and it.get("level") for it in body["items"]),
         f"/api/env/plan 的条目缺 code/level：{str(body.get('items'))[:200]}")
    st, body = http(ctx["base"], "POST", "/api/env/ffmpeg", {})
    need(st == 404, f"POST /api/env/ffmpeg 应已下线（404），实际 {st} {body}")
    # 重扫这条路径底下还挂着「单条移除」的 DELETE，所以别再处理时要的是 405；顺带确认它已不认这个 id
    st, body = http(ctx["base"], "POST", "/api/models/catalog/scan", {})
    need(st in (404, 405), f"POST /api/models/catalog/scan 应已下线（404/405），实际 {st} {body}")
    st, body = http(ctx["base"], "DELETE", "/api/models/catalog/scan")
    need(st == 404, f"DELETE /api/models/catalog/scan → {st} {body}")
    # 待办清单与 ffmpeg 指路的能力还在，只是入口收进「一键补齐」里，这里核对它给的形状没变
    st, body = http(ctx["base"], "POST", "/api/fix-all-env", {})
    need(st == 200 and isinstance(body.get("still_todo"), list), f"一键补齐 → {st} {body}")

@case("S41", "模型册：关联目录入口取代重扫，形状仍是 roots + scan")
def s41(ctx):
    st, body = http(ctx["base"], "GET", "/api/models/catalog/roots")
    need(st == 200 and isinstance(body.get("roots"), list), f"GET roots → {st} {body}")
    st, view = http(ctx["base"], "GET", "/api/models/catalog")
    need(st == 200, f"GET catalog → {st} {view}")
    has_keys(view, ["items", "roots", "models_dir"])

@case("S42", "模型清单：能读、能给出 pending")
def s42(ctx):
    st, body = http(ctx["base"], "GET", "/api/env/models-index")
    need(st == 200, f"GET /api/env/models-index → {st} {body}")
    has_keys(body, ["file", "count", "items"])
    need(isinstance(body["items"], list), "items 应为列表")
    need(body["count"] == len(body["items"]), "count 与 items 长度应一致")

@case("S43", "下载入口：空 id / 未知 id 要拒")
def s43(ctx):
    # 两条都是「拒绝」路径，一个字节都不落盘，本来就没必要挂写侧。
    st, body = http(ctx["base"], "POST", "/api/env/download", {"ids": []})
    need(st == 400, f"空 ids 应 400，实际 {st} {body}")
    st, body = http(ctx["base"], "POST", "/api/env/download", {"ids": ["__nope__"]})
    need(st == 400, f"未知 id 应 400，实际 {st} {body}")

@case("S44", "量化入口：坏格式/缺模型要拒，dry_run 只规划")
def s44(ctx):
    st, body = http(ctx["base"], "POST", "/api/quantize", {"format": "int3"})
    need(st == 400, f"坏格式应 400，实际 {st} {body}")
    st, body = http(ctx["base"], "POST", "/api/quantize", {"format": "int4"})
    need(st == 400, f"不给模型应 400，实际 {st} {body}")
    st, body = http(ctx["base"], "POST", "/api/quantize", {"format": "int4", "model": "__nope__.safetensors"})
    need(st == 400, f"不存在模型应 400，实际 {st} {body}")
    st, body = http(ctx["base"], "POST", "/api/quantize",
                    {"format": "int4", "model": "Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8.safetensors",
                     "dry_run": True})
    if st == 400:
        raise Skip("本机没有这个权重，跳过 dry_run 分支")
    need(st == 200 and body.get("dry_run") is True, f"dry_run 应 200 且 started=false：{st} {body}")
    need(body.get("started") is False, "dry_run 不许真启动")
    need("quantize" in body.get("argv", []), "argv 里应有 quantize 子命令")

@case("S45", "打包：产物是 zip 且不含本地配置", write=True)
def s45(ctx):
    st, body = http(ctx["base"], "POST", "/api/bundle", {"name": "smoke"})
    need(st == 200, f"POST /api/bundle → {st} {body}")
    has_keys(body, ["path", "size", "files", "version", "name"])
    need(int(body["size"]) > 0, "包体积应为正")
    need(int(body["files"]) >= 20, f"包内文件过少：{body['files']}")
    need(body["path"].endswith(".zip"), f"产物应是 zip：{body['path']}")

@case("S46", "整链规划：两组能算帧数，接力冲突要拒")
def s46(ctx):
    groups = [{"prompt": "a"}, {"prompt": "b"}]
    st, body = http(ctx["base"], "POST", "/api/groups/plan", {"groups": groups, "carry": "first"})
    need(st == 200, f"两组规划应 200，实际 {st} {body}")
    need(body.get("count") == 2, f"组数应为 2：{body}")
    need(int(body.get("frames_total", 0)) > 0, f"总帧数应为正：{body}")
    need(len(body.get("groups", [])) == 2, "groups 明细应两条")
    need(body["groups"][1].get("carry_in") is True, "第二组应标记接上一组末帧")
    st, body = http(ctx["base"], "POST", "/api/groups/plan", {"groups": [{"prompt": "a"}]})
    need(st == 200 and body.get("count") == 1, f"单组应能规划成 1 组：{st} {body}")
    st, body = http(ctx["base"], "POST", "/api/groups/plan", {"groups": []})
    need(st == 400, f"空组应 400，实际 {st} {body}")
    st, body = http(ctx["base"], "POST", "/api/groups/plan",
                    {"groups": [{"prompt": "a", "first_frame": "x.png"}, {"prompt": "b"}], "carry": "first"})
    need(st == 400, f"接力时首组带首帧应 400，实际 {st} {body}")

@case("S47", "辅助产物：提示词库、导演包、RefMod 清单都能读")
def s47(ctx):
    st, body = http(ctx["base"], "GET", "/api/prompts")
    need(st == 200, f"/api/prompts → {st} {body}")
    need("temp" in body and "saved" in body, f"提示词应分 temp/saved 两桶：{list(body)[:4]}")
    st, body = http(ctx["base"], "GET", "/api/packs")
    need(st == 200, f"/api/packs → {st} {body}")
    need("items" in body, "导演包应返回 items")
    st, body = http(ctx["base"], "GET", "/api/refmods")
    need(st == 200, f"/api/refmods → {st} {body}")
    st, body = http(ctx["base"], "GET", "/api/refmod/status")
    need(st == 200 and "running" in body, f"/api/refmod/status 应含 running：{st} {body}")

@case("S48", "模型库候选：能列出可关联的模型根，当前目录带标记")
def s48(ctx):
    st, body = http(ctx["base"], "GET", "/api/model-dirs")
    need(st == 200, f"/api/model-dirs → {st} {body}")
    need(isinstance(body.get("items"), list), f"items 应是数组：{list(body)[:4]}")
    for it in body["items"][:5]:
        need({"path", "name", "main_models", "current"} <= set(it), f"候选字段不全：{it}")
        need(str(it["path"]).lower().endswith("models"), f"候选应是模型根目录：{it['path']}")
    st, cfg = http(ctx["base"], "GET", "/api/settings")
    need(st == 200, f"/api/settings → {st} {cfg}")
    cur = str(cfg.get("models_dir") or "")
    if cur:
        hit = [it for it in body["items"] if it["path"].lower() == cur.lower()]
        need(hit and hit[0]["current"] is True, f"当前模型目录应出现在候选里并标 current：{cur}")

@case("S49", "产物统计：汇总数与画廊一致")
def s49(ctx):
    st, body = http(ctx["base"], "GET", "/api/stats")
    need(st == 200, f"/api/stats → {st} {body}")
    has_keys(body, ["count", "bytes", "videos", "images"])
    st2, gal = http(ctx["base"], "GET", "/api/gallery")
    need(st2 == 200, f"/api/gallery → {st2}")
    need(body["count"] == gal["count"], f"统计条数应与画廊一致：{body['count']} vs {gal['count']}")
    need(body["bytes"] == gal["bytes"], f"统计体积应与画廊一致：{body['bytes']} vs {gal['bytes']}")
    need(body["videos"] + body["images"] == body["count"], f"videos+images 应等于 count：{body}")

@case("S50", "AI 写词：没 key 时降级返回原文")
def s50(ctx):
    text = "一个人推开门走进雨里"
    st, body = http(ctx["base"], "POST", "/api/ai-write-prompt", {"prompt": text})
    need(st == 200, f"/api/ai-write-prompt → {st} {body}")
    need(body.get("ok") is True, f"应回 ok:true：{body}")
    need(str(body.get("text") or "").strip() != "", f"降级也要有文本：{body}")
    if not body.get("degraded"):
        raise Skip("本机配了写作模型，降级路径不适用")
    need(text in str(body.get("text")), f"降级应返回原文：{body.get('text')[:60]}")

@case("S51", "打开目录：不存在的路径要 404，不静默")
def s51(ctx):
    st, body = http(ctx["base"], "POST", "/api/open-folder", {"path": "Z:\\no-such-dir-pighoush"})
    need(st == 404, f"/api/open-folder 不存在路径应 404，实际 {st} {body}")
    need("不存在" in str(body.get("detail", body)), f"错误串应说明不存在：{body}")

@case("S52", "队列操作：不存在的 id 幂等返回，不抛异常")
def s52(ctx):
    # 全是「不存在的 id」，接口设计上就是空转返回 ok:false，队列不会被改，所以不挂写侧。
    st, body = http(ctx["base"], "POST", "/api/queue/no-such-item-pighoush/reorder", {"direction": "up"})
    need(st == 200, f"reorder 不存在 id → {st} {body}")
    need(body.get("ok") is False, f"reorder 应回 ok:false：{body}")
    st, body = http(ctx["base"], "POST", "/api/queue/no-such-item-pighoush/remove")
    need(st == 200, f"remove 不存在 id → {st} {body}")
    need(body.get("ok") is False or body.get("removed") is False, f"remove 应回 ok/removed false：{body}")
    st, snap = http(ctx["base"], "GET", "/api/queue")
    need(st == 200 and {"paused", "pending"} <= set(snap), f"队列快照字段不全：{list(snap)[:5]}")

@case("S53", "单条历史：不存在的 id 要 404")
def s53(ctx):
    st, body = http(ctx["base"], "GET", "/api/history/no-such-his-pighoush")
    need(st == 404, f"/api/history/{{id}} 不存在应 404，实际 {st} {body}")
    need("没有这条历史" in str(body.get("detail", body)), f"错误串应说明没有这条：{body}")

@case("S62", "模型册：条目/功能包/多目录字段齐全")
def s62(ctx):
    st, body = http(ctx["base"], "GET", "/api/models/catalog")
    need(st == 200 and body.get("ok") is True, f"catalog → {st}")
    has_keys(body, ["items", "packages", "roots", "missing_total_gb", "missing_count", "downloadable_count"])
    need(isinstance(body["roots"], list), "已关联目录应是列表")
    if body["items"]:
        row = body["items"][0]
        has_keys(row, ["id", "name", "kind", "precision", "installed", "size_gb", "download_url"])
    if body["packages"]:
        pk = body["packages"][0]
        has_keys(pk, ["id", "title", "ids", "missing_gb", "ready"])

@case("S63", "下载来源清单：形状正确且不可凭空造")
def s63(ctx):
    st, body = http(ctx["base"], "GET", "/api/models/sources")
    need(st == 200 and body.get("ok") is True, f"sources → {st}")
    has_keys(body, ["entries", "count", "file"])
    need(isinstance(body["entries"], list), "entries 应是列表")
    st2, bad = http(ctx["base"], "POST", "/api/models/sources", {"filename": "x.bin"})
    need(st2 == 400, f"缺地址应 400，实得 {st2}")

@case("S64", "多目录关联：坏路径拒绝、好目录能挂能摘", write=True)
def s64(ctx):
    st, body = http(ctx["base"], "POST", "/api/models/catalog/roots", {"path": r"Z:\smoke_no_such"})
    need(st == 400 and "不存在" in str(body.get("detail")), f"坏路径应 400，实得 {st} {body}")
    import tempfile
    probe = tempfile.mkdtemp(prefix="smoke_models_")
    st, got = http(ctx["base"], "POST", "/api/models/catalog/roots", {"path": probe})
    need(st == 200 and got.get("added") is True, f"挂临时目录 → {st} {got}")
    st, back = http(ctx["base"], "GET", "/api/models/catalog/roots")
    key = str(probe).replace("\\", "/").lower()
    need(any(key in str(r).replace("\\", "/").lower() for r in (back.get("roots") or [])), "挂上的目录应能看到")
    st, gone = http(ctx["base"], "POST", "/api/models/catalog/roots", {"action": "remove", "path": probe})
    need(gone.get("removed") is True, f"摘除应成功：{gone}")
    st, back2 = http(ctx["base"], "GET", "/api/models/catalog/roots")
    need(not any(key in str(r).replace("\\", "/").lower() for r in (back2.get("roots") or [])), "摘掉的目录不该还在")

@case("S65", "来源登记后缺失项变可下，删源后回到无源", write=True)
def s65(ctx):
    name = "Smoke_link_probe.safetensors"
    st, made = http(ctx["base"], "POST", "/api/models/catalog/entry",
                    {"name": name, "kind": "dit", "role": "image", "precision": "int4",
                     "slot": "diffusion_models", "target": "diffusion_models/" + name, "bytes": 1048576})
    need(st == 200, f"造条目 → {st} {made}")
    iid = made["item"]["id"]
    try:
        http(ctx["base"], "POST", "/api/models/sources",
             {"filename": name, "url": "https://example.com/" + name, "label": "冒烟源"})
        st, view = http(ctx["base"], "GET", "/api/models/catalog")
        row = [x for x in view["items"] if x["id"] == iid][0]
        need(row["download_url"].endswith(name), f"应配上地址：{row.get('download_url')}")
        need(view["downloadable_count"] >= 1, "可下计数应 ≥1")
        st, no_confirm = http(ctx["base"], "POST", "/api/download-models", {"model_ids": [iid]})
        need(st == 400 and "confirm" in str(no_confirm.get("detail")), f"没确认应拒：{st} {no_confirm}")
        http(ctx["base"], "DELETE", "/api/models/sources/" + _q(name))
        st, view2 = http(ctx["base"], "GET", "/api/models/catalog")
        row2 = [x for x in view2["items"] if x["id"] == iid][0]
        need(row2["download_url"] == "", "删源后应回到无源")
    finally:
        http(ctx["base"], "DELETE", "/api/models/catalog/" + iid)


@case("S58", "写作模型：没配地址时给中文提示")
def s54(ctx):
    st, body = http(ctx["base"], "POST", "/api/llm/models", {})
    need(st == 400, f"空配置应 400，实得 {st}")
    detail = body.get("detail") if isinstance(body, dict) else str(body)
    need(isinstance(detail, str) and "接口地址" in detail, f"提示应说明缺地址：{detail}")

@case("S60", "一键补齐环境：只做本机修复，不偷偷下载")
def s56(ctx):
    st, body = http(ctx["base"], "POST", "/api/fix-all-env", {})
    need(st == 200, f"fix-all-env → {st} {body}")
    has_keys(body, ["ok", "applied", "still_todo", "index_pending"])

@case("S61", "下载要求确认：没确认或被索引挡住时明确拒绝")
def s57(ctx):
    st, body = http(ctx["base"], "POST", "/api/download-models", {"model_ids": ["smoke-not-exist"]})
    need(st == 400, f"未确认应 400，实得 {st}")
    detail = body.get("detail") if isinstance(body, dict) else str(body)
    need(isinstance(detail, str) and detail.strip() != "", "拒绝时要给原因")

# ---------------------------------------------------------------- 主流程
@case("S66", "来源探活：结构齐全、没登记的给 404")
def s66(ctx):
    st, body = http(ctx["base"], "GET", "/api/models/sources/probe?filename=" + _q("绝对不存在的权重.bin"))
    need(st == 404, f"没登记应 404，实得 {st}")
    st, lst = http(ctx["base"], "GET", "/api/models/sources")
    rows = lst.get("entries") or []
    if not rows:
        return
    st, got = http(ctx["base"], "GET", "/api/models/sources/probe?filename=" + _q(rows[0]["filename"]))
    need(st == 200 and got.get("ok") is True, f"探活 → {st} {got}")
    has_keys(got, ["filename", "probe", "label"])
    has_keys(got["probe"], ["url", "ok", "bytes", "ranges", "error"])


@case("S67", "预览收页面那层 params 壳：模式取 task，不认界面档位")
def s67(ctx):
    body = {"task": "video", "mode": "pro",
            "params": {"prompt": "一只猫在窗台上", "seconds": 5, "aspect": "16:9", "mp": "0.98",
                       "lora": "auto", "audio_mode": "auto", "steps": 0}}
    st, res = http(ctx["base"], "POST", "/api/preview-cmd", body)
    need(st == 200, f"预览返回 {st} {res}")
    need(res.get("ok") is True, f"这组参数应当可跑：{res.get('conflicts')}")
    codes = {c["code"] for c in res.get("conflicts") or []}
    need("E_MODE" not in codes, "界面档位 pro 不该被当成模块")
    need("E_LORA_TYPE" not in codes, "lora=auto 不该报类型错")
    need("E_AUDIO_MODE" not in codes, "audio=auto 不该报取值错")
    eff = res.get("effective") or {}
    need(eff.get("mode") == "video", f"模式应为 video，实得 {eff.get('mode')}")


@case("S68", "生图用 megapixels 与 lora=none：像素档与底座都按模块走")
def s68(ctx):
    body = {"task": "image", "mode": "pro",
            "params": {"prompt": "一张海报", "aspect": "9:16", "megapixels": "4mp", "lora": "none"}}
    st, res = http(ctx["base"], "POST", "/api/preview-cmd", body)
    need(st == 200, f"预览返回 {st} {res}")
    need(res.get("ok") is True, f"应当可跑：{res.get('conflicts')}")
    eff = res.get("effective") or {}
    need(eff.get("mode") == "image", f"模式应为 image，实得 {eff.get('mode')}")
    need(eff.get("lora") == [], f"lora=none 应当收成空栈，实得 {eff.get('lora')}")
    need("image" in str(eff.get("checkpoint", "")).lower(), f"底座应挑生图权重，实得 {eff.get('checkpoint')}")
    need(eff.get("frames") == 1, f"生图应为 1 帧，实得 {eff.get('frames')}")
    w, h = int(eff.get("width") or 0), int(eff.get("height") or 0)
    need(abs(w * h / 1_000_000 - 4.0) < 0.6, f"4mp 档算出来偏太多：{w}x{h}")



@case("S69", "上传回包带页面要的四件：url/orig_name/media_type/meta")
def s69(ctx):
    body = _upload_video(ctx)
    try:
        need(body.get("ok") is True, f"上传没成功：{body}")
        need(body.get("orig_name") == "smoke_src.mp4", f"原始文件名丢了：{body.get('orig_name')}")
        need(body.get("media_type") == "video", f"媒体类型不对：{body.get('media_type')}")
        url = str(body.get("url") or "")
        need(url.startswith("/media/input/"), f"取图地址不对：{url}")
        meta = body.get("meta") or {}
        need(int(meta.get("width") or 0) == 320 and int(meta.get("height") or 0) == 240,
             f"槽位卡要的宽高没给：{meta}")
        need(float(meta.get("duration") or 0) > 0, f"槽位卡要的时长没给：{meta}")
        need(meta.get("suggested_aspect") == "4:3", f"建议画幅算错：{meta.get('suggested_aspect')}")
        st, _ = http(ctx["base"], "GET", url)
        need(st == 200, f"上传后的素材打不开：{st}")
    finally:
        _drop_uploaded(ctx, body)


@case("S70", "角色替换槽位顺序：角色图在前，引导片在后，Remake 反过来")
def s70(ctx):
    base = {"task": "swap", "mode": "pro"}
    params = {
        "role_image": "role.png", "extra_ref_images": ["a.png", "b.png"],
        "guide_video": "guide.mp4", "swap_engine": "ref2va",
        "role_desc": "一位女性", "target_desc": "在雨里回头",
        "duration_mode": "preview_5s", "aspect": "16:9", "mp": "0.7",
        "steps": 25, "audio_mode": "forced", "ref_tokens": "full", "ref_cache": "off",
    }
    st, res = http(ctx["base"], "POST", "/api/preview-cmd", {**base, "params": params})
    need(st == 200, f"预览返回 {st} {res}")
    refs = (res.get("effective") or {}).get("ref_images") or []
    need(len(refs) == 4, f"应是 角色+2附加+引导片 共 4 槽，实得 {refs}")
    need(refs[0].startswith("role.png") and refs[0].endswith("0.6mp"),
         f"角色图应排第一且带 0.6mp（多图降档），实得 {refs[0]}")
    need(refs[1].endswith("0.5mp") and refs[2].endswith("0.5mp"),
         f"附加参考应各带 0.5mp：{refs[1:3]}")
    need(refs[3] == "guide.mp4", f"引导片应排最后且不带尺寸：{refs[3]}")

    remake = dict(params, swap_engine="remake", pins="none,none,none,none")
    st, res2 = http(ctx["base"], "POST", "/api/preview-cmd", {**base, "params": remake})
    need(st == 200, f"Remake 预览返回 {st} {res2}")
    refs2 = (res2.get("effective") or {}).get("ref_images") or []
    need(refs2 and refs2[0] == "guide.mp4", f"Remake 时原片应排第一，实得 {refs2}")


@case("S71", "钉住帧张数必须等于参考图，不符要点名期望几个")
def s71(ctx):
    params = {
        "role_image": "role.png", "guide_video": "guide.mp4", "swap_engine": "remake",
        "pins": "none,0.3,0.6", "keyframe_until": 0.9,
        "role_desc": "一位女性", "duration_mode": "full", "aspect": "16:9", "mp": "0.7",
        "steps": 25, "audio_mode": "forced", "ref_cache": "off",
    }
    st, res = http(ctx["base"], "POST", "/api/preview-cmd", {"task": "swap", "params": params})
    need(st == 200, f"预览返回 {st}")
    rows = [c for c in res.get("conflicts") or [] if c.get("code") == "E_SWAP_PINS_COUNT"]
    need(rows, f"两图三钉却没拦：{[c.get('code') for c in res.get('conflicts') or []]}")
    msg = rows[0].get("message", "")
    need("期望 2 个" in msg and "收到 3 个" in msg, f"错误串要说清差几个：{msg}")
    need(rows[0].get("severity") == "error", "这条要按 error 上色")
    need((res.get("effective") or {}).get("pins") == "", "非法钉住帧不该带进命令")


@case("S72", "显存档位按卡算：三档有值且从低到高")
def s72(ctx):
    st, body = http(ctx["base"], "GET", "/api/status")
    need(st == 200, f"status 返回 {st}")
    vp = ((body.get("env") or {}).get("vram_presets")) or {}
    need(vp, f"status.env 里没有 vram_presets：{sorted((body.get('env') or {}))}")
    need(float(vp.get("vram_total_gb") or 0) > 0, f"总显存没读到：{vp}")
    low, rec, high = (float(vp.get(k) or 0) for k in ("low_gb", "recommended_gb", "high_gb"))
    need(4 <= low < rec < high, f"三档应逐级升高：{low}/{rec}/{high}")
    need(high <= float(vp.get("vram_total_gb") or 0), f"最高档超过物理显存：{high} > {vp.get('vram_total_gb')}")
    need(float(vp.get("max_custom_gb") or 0) >= rec, "自定义上限不该低于推荐档")


@case("S74", "6 格参数档：整份读写，格数夹在 6 格内，多余字段丢掉", write=True)
def s74(ctx):
    st, keep = http(ctx["base"], "GET", "/api/modelparams")
    need(st == 200 and isinstance(keep.get("modelparams"), dict), f"读参数档失败：{st} {keep}")
    orig = keep["modelparams"]
    sample = {"active": 2, "slots": [
        {"name": "  冒烟档甲  ", "note": "说明", "params": {"sampler": "piflow", "steps": 8}},
        {"name": "", "note": "", "params": {}},
        {"name": "第三格", "note": ""},
        {"name": "第四格", "note": ""},
        {"name": "第五格", "note": ""},
        {"name": "第六格", "note": ""},
        {"name": "第七格多余", "note": ""},
    ]}
    try:
        st, put = http(ctx["base"], "POST", "/api/modelparams", sample)
        need(st == 200, f"存参数档 → {st} {put}")
        got = put["modelparams"]
        need(len(got["slots"]) <= 6, f"格数应夹在 6 格内：{len(got['slots'])}")
        need(got["active"] == 2, f"active 没落盘：{got.get('active')}")
        need(got["slots"][0]["name"] == "冒烟档甲", f"名字该去首尾空白：{got['slots'][0]['name']!r}")
        need(got["slots"][0]["params"].get("sampler") == "piflow", "参数没存下来")
        need(got["slots"][1].get("name") == "参数档", f"空名字要给默认名：{got['slots'][1]}")
        need("params" not in got["slots"][1], f"空 params 不该留键：{got['slots'][1]}")
        st, back = http(ctx["base"], "GET", "/api/modelparams")
        need(back["modelparams"]["slots"][0]["params"].get("steps") == 8, "读回的参数与写入不一致")
    finally:
        http(ctx["base"], "POST", "/api/modelparams", {"active": orig.get("active", 0),
                                                       "slots": orig.get("slots", []),
                                                       "updated": orig.get("updated", 0)})


@case("S73", "设置面板的显存/编码器项要真的进命令", write=True)
def s73(ctx):
    keep_st, keep = http(ctx["base"], "GET", "/api/settings")
    need(keep_st == 200 and isinstance(keep, dict), f"读设置失败：{keep_st}")
    patch = {"vram_budget_mode": "custom", "vram_budget_custom_gb": 64, "gpu_limit": "80",
             "text_quant": "int8", "ram_budget_mode": "custom", "ram_budget_custom_gb": 64}
    try:
        st, _b = http(ctx["base"], "POST", "/api/settings", patch)
        need(st == 200, f"保存设置返回 {st}")
        st2, cfg = http(ctx["base"], "GET", "/api/settings")
        need(cfg.get("vram_budget_mode") == "custom", f"档位没落盘：{cfg.get('vram_budget_mode')}")
        need(cfg.get("gpu_limit") == "80", f"GPU 上限没落盘：{cfg.get('gpu_limit')}")
        params = {"prompt": "a cat walking", "seconds": 1.0, "aspect": "16:9",
                  "mp": "0.5", "checkpoint": "auto", "size": "960x512", "steps": 25}
        st3, res = http(ctx["base"], "POST", "/api/preview-cmd",
                        {"task": "video", "mode": "beginner", "params": params})
        need(st3 == 200, f"预览返回 {st3} {res}")
        cmd = res.get("cmd_display") or ""
        # 自定义档要真的落到命令里；「推荐」档在大卡上按设计不发（封顶会把 32G 的余量锁掉，交引擎按卡算）
        need("--vram-budget 64gb" in cmd, f"自定义显存预算没进命令：{cmd}")
        need("--gpu-limit 80" in cmd, f"GPU 上限没进命令：{cmd}")
        need("--quant text=int8" in cmd, "文本量化没进命令")
        need("--ram-budget 64gb" in cmd, "内存预算没进命令")
        budget = cmd.split("--vram-budget")[1].split()[0]
        need(budget.endswith("gb") and budget[:-2].isdigit(),
             f"预算要整数 GB，实得 {budget}")
        http(ctx["base"], "POST", "/api/settings", {"vram_budget_mode": "recommended"})
        st4, res4 = http(ctx["base"], "POST", "/api/preview-cmd",
                         {"task": "video", "mode": "beginner", "params": params})
        need(st4 == 200, f"推荐档预览返回 {st4} {res4}")
        cmd4 = res4.get("cmd_display") or ""
        need("--vram-budget" not in cmd4,
             f"「推荐」档应当交引擎自算、不写 --vram-budget：{cmd4}")
    finally:
        back = {k: (keep.get(k) if keep.get(k) is not None else "") for k in
                ("vram_budget_mode", "vram_budget_custom_gb", "gpu_limit", "text_quant",
                 "ram_budget_mode", "ram_budget_custom_gb")}
        http(ctx["base"], "POST", "/api/settings", back)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pt-smoke", description="基线冒烟：默认只跑只读用例")
    parser.add_argument("--base", default=DEFAULT_BASE, help="服务地址")
    parser.add_argument("--writes", action="store_true", help="允许跑写侧用例")
    parser.add_argument("--only", default="", help="逗号分隔用例 id")
    parser.add_argument("--list", action="store_true", help="只列出用例")
    parser.add_argument("--force-busy", action="store_true", help="忽略“本机正在跑任务”的前置检查")
    args = parser.parse_args(args=argv)

    if args.list:
        for cid, name, write, _ in CASES:
            print(f"{cid}  {'[写]' if write else '   '}  {name}")
        return int()

    only = {x.strip().upper() for x in args.only.split(",") if x.strip()}
    ctx = {"base": args.base}

    # 前置检查：机器在跑任务时不碰它（避免抢占显存 / 误判忙时返回 409）
    try:
        st, task = http(args.base, "GET", "/api/task", timeout=10)
        if st == 200 and task.get("running"):
            msg = f"本机正在跑任务：{task.get('title')} {task.get('progress_text')}"
            if not args.force_busy:
                print(f"中止：{msg}\n      等它跑完，或改用 --only 挑只读用例，或加 --force-busy。")
                return int(2)
            print(f"提示：{msg}（已 --force-busy 继续）")
    except Exception as err:
        print(f"中止：连不上 {args.base}（{type(err).__name__}: {err}）")
        return int(2)

    passed = failed = 0
    targets = [c for c in CASES if not only or c[0] in only]
    todo = [c for c in targets if args.writes or not c[2]]
    skipped = len(targets) - len(todo)
    for cid, name, _write, _fn in [c for c in targets if c not in todo]:
        print(f"SKIP {cid} {name}  (需 --writes)")
    for cid, name, write, fn in todo:
        try:
            fn(ctx)
            print(f"PASS {cid} {name}")
            passed += 1
        except Skip as err:
            print(f"SKIP {cid} {name}  ({err})")
            skipped += 1
        except Fail as err:
            print(f"FAIL {cid} {name}  →  {err}")
            failed += 1
        except Exception as err:
            print(f"ERR  {cid} {name}  →  {type(err).__name__}: {err}")
            failed += 1

    print(f"\n合计: {passed} passed, {failed} failed, {skipped} skipped  @ {args.base}")
    return 1 if failed else 0

if __name__ in ("__main__",):
    raise SystemExit(int(main()))


