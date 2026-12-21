# 接口契约（行为规格）

> 本文只描述**行为与接口面**，不含实现片段；路由、字段与模块的命名按本项目规范自定。

## 0. 全局约定

- 单机本地服务，仅监听回环地址；默认端口 **17861**（`--port` 可改）。
- 除 `GET /`（静态页面）与 SSE 流外，一律返回 JSON。错误统一走 HTTP 状态码 + `{"detail": "人话错误串"}`，前端直接展示 `detail`。
- **单任务模型**：同一时刻只允许一个长任务（生成 / 超分 / 队列消费）。对外暴露的运行态字段固定为：
  `running(bool) / task_type(str) / title(str) / progress_text(str) / last_error(str) / last_result(obj|null)`
- **队列模型**：可暂停的 FIFO；每项带 `id / kind / title / params / 状态`。支持整体快照、暂停、清空、单项上移下移、单项移除。
- **历史模型**：落盘 JSON；每条含 `id / kind / title / 产物文件名 / 完成时间 / params(可复跑参数) / 产物路径`。
- **配置模型**：单一 JSON 配置文件，含模型目录、浏览器路径、GPU 选择、显存策略、LLM 端点（key 只在写侧，读侧一律脱敏为空串）。
- 请求参数里凡是“路径”字段，都接受绝对路径、带引号路径、以及相对工程根的路径。
- **可搬迁存储**：一切落盘 JSON（`history.json` / `queue.json` / `groups.json` / 素材包里的 `pack.json`）里的路径一律存 token 写法——`<ROOT>`（工程根）、`<OUT>`（产物目录）、`<IN>`（素材存档 `input/`），读出来再展开成本机绝对路径。整份工程目录拷到别的盘、别的电脑，索引与素材仍能对上。
- **素材存档**：上传的图 / 视频 / 音频统一落工程内 `input/`，按文件名引用，经 `/media/input/<文件名>` 预览；0.14.22 之前在 `outputs/uploads` 的老素材继续能读（`/media/uploads/<文件名>`），不再往那里写新文件。
- 量化、注意力、CUDA Graph、显存策略等枚举字段统一用 `auto` 表示“交给引擎/自检决定”，不允许前端硬编码默认值。

---

## 1. 运行态、版本、诊断（6 条）

### `GET /` — 面板主页
返回静态页面。无鉴权，无参数。

### `GET /api/status` — 全量运行态（前端首屏唯一入口）
一次返回五块，避免前端多次往返：
- `version`：Studio 版本号
- `config`：脱敏后的配置（`llm_api_key` 恒为空串，另给 `has_llm_key` 布尔）
- `env`：工程根、物理内存/提交内存/页面文件、tela 可执行文件是否存在、cuBLAS 依赖是否齐、显卡驱动信息、GPU 列表与当前选中、CUDA_VISIBLE_DEVICES、ffmpeg/ffprobe 是否可用与路径、doctor 体检结果、按显存总量/可用量算出的显存档位预设、本机盘符列表
- `models`：扫描模型目录得到的清单（含每个槽位“有/缺/大小/家族判定”）
- `task`：当前任务运行态（字段同 §0）
- 另给两张画幅映射表：视频 `宽高比|像素档 → 实际分辨率`、图片同构
- 边界：模型目录未配置时不报错，`models` 返回空清单并带“待配置”标记

### `GET /api/version-info?check_remote=false`
返回 `{checked, error, has_update, local, remote, remote_url}`：`local` 是本地三套版本（Studio / 前端静态 / 引擎）与日期，`remote` 是远端清单，`has_update` 为比对结论。
- 边界：远端不可达时**不报错、不抛异常**，返回 `error` 字符串 + `has_update=false`，前端显示“无法检查”。

### `GET /api/stats` — 轻量统计 + 资源读数
一次返回两组字段，供首页数字卡与顶栏监控条共用：

- 产物：`count`、`bytes`、`videos`、`images`（与画廊一致）。
- 资源：`cpu`（整机占用 %，首次请求无基准时为 `null`）、`mem_used/mem_total`、`swap_used/swap_total`（MB）、`proc_ram`（本进程工作集 MB）、`gpu_util`、`gpu_temp`、`gpu_power`、`gpu_name`、`vram_used/vram_total`（MB）。
- 边界：取不到的项返回 `null`，前端显示「—」，不得用 0 冒充；GPU 读数 1 秒内复用上一次结果，避免每次请求起进程。

### `GET /api/logs/full` — 全量日志尾
返回最近日志行 + 日志文件路径。

### `GET /api/logs/stream` — 日志流（SSE）
持续推送结构化事件：日志行、进度行（可带 ANSI 原文）、HUD 行、HUD 状态。
- 边界：客户端断开即释放订阅；订阅者积压时丢最旧而非阻塞生产者。

---

## 2. 任务控制（3 条）

### `GET /api/task`
仅返回 §0 的运行态六字段。前端轮询用，必须廉价。

### `POST /api/task/cancel`
请求取消当前任务；返回 `{"ok": true}`。
- 语义：置取消标志 + 终止子进程；**不强杀**，让引擎自行收尾写盘，避免产出半截文件。无任务在跑时也返回 ok（幂等）。

### `POST /api/preview-cmd`
“唯一事实来源”的命令预览：给定与提交相同的请求体，返回 `{ok, cmd_display, effective, vram_plan, conflicts, has_errors, has_hard_errors, has_warnings}`——`cmd_display` 是给人看的完整命令，`effective` 是归一化后的实际参数，`conflicts` 是分级诊断（硬错/警告分开计数）。
- 边界：只算不跑，不产生任何副作用；诊断为空时返回空数组而非省略字段。

---

## 3. 生成提交（6 条）

三条“直接跑”（同步占用单任务槽）、三条“入队”（进队列由消费者跑），**同一套请求体**。

### `POST /api/generate/video` / `POST /api/queue/video`
视频生成。请求体要点（语义分组，字段名按本仓约定）：
- 模型面：`checkpoint / lora / lora 强度 / lora 挂载模式 / 第二 LoRA / 额外 LoRA 栈 / DWD 适配器 / 文本编码器 / DiT 精度 / 注意力精度 / VAE 编解码精度 / CUDA Graph / 参考视觉模型丢弃 / ref-cache`
- 提示词面：`prompt / prompt_neg / 保留原始提示词`
- 参考面：`子模式(标准|多参考|首末帧) / 参考图 / 参考图列表 / 已编译 RefMod / 首帧 / 末帧`
- 重绘面：`canvas / mask(可带 invert|grow|feather 后缀) / denoise / diff-diffusion / facefix`
- 故事板面：`shots 列表（每镜只认 prompt / frames 或 seconds / seed；frames 与 seconds 互斥，优先帧数）+ shots_follow_first`。逐镜的 cfg、首末帧、refmod、参考图与「是否接力」引擎不认，页面保留这些列只为将来扩展，提交前给 `W_SHOT_CHAIN` 这类说明而不是假装生效
- 音频面：`audio_file / audio_mode(generate|forced|custom_file|none)`
- 画幅面：`宽高比 / 像素档 / 显式尺寸（宽高比+像素档优先） / 秒数`
- 采样面：`sampler / steps / cfg / shift / knots`。引擎没有 `spark` 与 `step_cache` 对应参数，页面这两组控件保留在 DOM 但界面隐藏、也不下发
- 长视频面：`window_mode(auto|off|manual) / window_frames / window_overlap / window_blend / window_rope`
- 批量面：`seed / batch_count / batch_seed_mode(random|increment|same)`
- 逃生口：`extra_args / expert_override`（置真则跳过上层校验直接透传给引擎）
必守规则：
1. 秒数 → 帧数换算由服务端统一做（24fps，帧数须满足引擎的 `15+8k` 约束），前端不得自行换算后传帧数。
2. 模型目录未配置 → 400「请先配置模型目录」。
3. 分窗与 `ref-cache`、`pins` 与 `ref-cache`、`facefix` 与 `remake` 等互斥对，必须在提交前拦下并给具体冲突项，不得只在引擎侧报错。
4. `expert_override` 为真时**只跳过互斥校验**，不跳过单任务锁与队列规则。

### `POST /api/generate/image` / `POST /api/queue/image`
图片生成。请求体为视频面的子集（去掉音频/分窗/spark，加入 `image_vae`、`megapixels`、`image_submode(standard|inpaint)`、重绘三件套、`facefix`）。
- 边界：`inpaint` 子模式必须带 `canvas`；`mask` 缺省时视为全图重绘并给警告。

### `POST /api/generate/swap` / `POST /api/queue/swap`
人物替换。请求体要点：
- 引擎选择 `swap_engine(ref2va | viggle_swap | viggle_edit)`
- 锚定 `pins`（帧号列表或 `none`，**项数必须等于参考图张数**）与 `keyframe_until(0..1)`；pins 与 ref-cache 互斥
- 素材 `role_image`（必填）/ `extra_ref_images` / `guide_video`（必填）/ `ref_mask` / `ref_tokens(full|codec|pcrg)`
- 描述面 `role_desc / target_desc / custom_prompt / prompt_neg / char_type / prompt_style / is_turnaround / view_mode(single|dual|triple|multi)`
- 画面面 `keep_bg / blur_mode(none|head_only|full_body) / guide_mp / aspect / mp / size`
- 时长面 `duration_mode(preview_5s|full)` + `start_sec`（试片起始秒）
- 其余同视频（采样 / 分窗 / 批量 / 逃生口）
必守规则：`role_image`、`guide_video` 缺失 → 400 且给出缺哪个；`pins` 项数与参考图数量不符 → 400 并在错误串里写出“期望 N 个，收到 M 个”。

### `POST /api/history/{id}/rerun` — 按历史原样复跑
读该条历史的 `params`，按 `kind` 重新入队。返回与入队同构。
- 404：历史里没有该 id；400：该条没存参数、或参数已不可用（模型/LoRA 已删除等，错误串要带原因）。

---

## 4. 队列（7 条）

### `GET /api/queue`
队列快照：`{paused, active, pending[], pending_count, history_count, system_busy, system_title}`。`active` 是正在跑的项、`pending` 是待跑项，轮询用。

### `POST /api/queue/pause`
`{paused: bool}` → 返回新快照。暂停只停“取下一个”，**不打断正在跑的那条**。

### `POST /api/queue/clear`
清空待跑项（不含当前在跑的），返回快照。

### `POST /api/queue/{id}/reorder`
`{direction: up|down}` 或目标序号 → 返回快照。越界不报错（原地不动）。

### `POST /api/queue/{id}/remove`
移除单项；不存在时返回 `ok:false` 而非 404（前端轮询容错）。

---

## 5. 历史与产物（6 条）

### `GET /api/history?limit=200&q=`
历史列表，支持关键字过滤（匹配标题/文件名/提示词）。返回 `items[]`；每条含 `id / kind / out_name / output_name / created_at / finished_at / elapsed_text / batch_group / batch_index / batch_total / error`。**列表必须带产物文件名（`out_name` 与 `output_name` 至少其一非空）**，前端靠它和生成历史对齐。

### 历史里的两套参数（长期口径）
每条记录同时存两份参数，字段名不同、用途不同，都不得省略：

- `params`：引擎口径，用于「按原样复跑」与排障（`quant_dit / ref_images / repeat / window_frames` 这类）
- `ui_params`：页面口径，用于「套用参数」回填面板（`dit_quant / ref_items / batch_count` 这类）
- 两者都由提交时的原始请求派生，不得只存一份；老记录缺 `ui_params` 时页面要提示「这条是老记录，界面项可能套不全」
- 超分记录额外在 `params` 里带 `upscale`（倍率）与 `src`（源文件），页面据此识别并走超分面板的套用分支

### `GET /api/history/{id}`
单条详情（含完整 params 与全部产物路径）。

### `POST /api/history/clear` / `POST /api/history/delete-many`
清空历史 / 按 id 列表批量删。只删记录与索引，**不删磁盘产物**（产物清理由画廊页负责）。

### `GET /api/gallery`
产物画廊：扫描输出目录的视频/图片，带缩略图地址、时长、尺寸、文件大小、所属任务 id（能对上就填）。
### `POST /api/gallery/delete`
从「生成历史」摘掉这条列表记录，**不删文件**：产物与同名附属文件（`.json`/`.png` 预览）继续留在 `outputs/`，也不进系统回收站。隐藏名单写入 `data/gallery_hidden.json`，键为 `文件名|mtime`——同名文件重新生成后 mtime 变化会重新出现。返回 `{ok, kept_file: true}`。路径必须限定在输出目录内，拒绝越界（400）。
### `POST /api/packs` 系列（见 §9）

---

## 6. 素材组与故事板（6 条）

### `GET /api/groups` — 素材组与组模板（后端存档）
返回 `{q, steps, groups[], templates[], updated}`。每组的素材槽回来时是
`{name, path(本机绝对路径), url(预览地址)}`，路径不在工程内时 `url` 为空串。
- 边界：文件只在 `data/groups.json`；浏览器 `localStorage` 降级成"本机缓存 + 一次性迁移源"，
  服务端为空时页面打开会把本机那份迁上去，服务端有货则以服务端为准。

### `PUT /api/groups` — 覆盖写回
请求体同上。落盘前统一收拾：素材槽只留 `name` + 路径（`url` 是派生量，不落盘），
路径换成 token 写法（`<IN>/…`、`<OUT>/…`、`<ROOT>/…`）。组上限 300、模板上限 200。
- 边界：空槽统一补 `null`；`sec` 认数字，`carry` 取整，`mode` 只认 `first`/`ref`。

### `POST /api/groups/run`
素材组整链入队：一组一条链式任务，跑完**自动抽末帧**当下一组首帧。请求体 `{base, groups[], carry(first|none)}`。
`groups[]` 每项含该组的素材与提示词覆盖项。
- 边界：`carry=first` 时第一组不得带 `first_frame`（否则冲突）；组数 ≥ 2 才允许合并。

### `POST /api/groups/merge`
按给定顺序把分段拼成整片（`names[]`）。输出到产物目录，命名规则与单片一致并带 `merged` 标记。
- 边界：缺任一源文件 → 400 并列出缺哪个；顺序即拼接顺序。

### `POST /api/plan-windows`
长视频分拍规划：给定总帧数/单窗上限，算出窗数、每窗帧数、重叠、尾部裁切，并校验「窗数 = 拍数」。
- 边界：总帧数少于一窗时不规划，返回单窗方案并标记“不需分窗”。

### `POST /api/groups/from-video` — 成片一键进素材组
请求体 `{path}`（成片路径或文件名，`_resolve_media` 会校验它在媒体目录内）。抽该成片末帧，
新建一组挂在末尾，回包 `{ok, index, name, count, frame{name,path,url}, src}`。
- 组默认值：`sec=8 / link=true / mode=first / carry=22 / fuse=false`，`refs` 只放这张末帧。
- 边界：只加一组，不动已有组；组名按现有数量往后排，`组N` 被占就顺延；抽帧失败或路径越界一律 400。

---

## 7. 配置、环境与安装（12 条）

### `GET /api/portability` — 换机器能不能直接用
`{portable, root, outputs, output_dir_set, rows[], machine_bound[], note}`。每行 = 一处配置：
`{key, label, value, exists, inside(是否在工程内), machine_bound, hint}`，覆盖产物目录、引擎、
ffmpeg、模型目录、落盘临时目录与额外模型根。空值视作"不用管"，不计入缺口。

### `POST /api/portability/migrate` — 把产物搬回工程内
必须 `{confirm: true}`，否则 400。按 `videos/images/upscaled/packs/audio/imported` 复制
（同名同大小跳过、同名不同大小改名 `_2`），只复制不删原件；随后清空 `output_dir`，并把
`history/queue/groups` 里的旧前缀改写后统一 token 化。回包 `{copied, skipped, bytes, from, to, indexes, problems, note}`。
- 边界：产物本来就在工程内时直接回 `copied=0` 并说明不用搬；重启服务后 `/media` 才切到新目录。

### `GET /api/settings`
读当前配置（脱敏视图）：`llm_api_key` 永远回空串，写侧才收；`gpu_device` 与内部 `gpu_index` 是同一个值的两个名字，读回来按 `gpu_device` 给。

### `POST /api/settings`
保存配置（部分字段可缺省）。**写侧才接受 `llm_api_key`**；读侧永远返回空串。
### `POST /api/pick-folder`
弹出系统文件夹选择框，返回选中路径（取消返回空串）。仅本机可用，必须在服务端弹而非前端。
### `POST /api/pick-file`
弹出系统文件选择框（`patterns` 默认 `*.exe`），返回选中路径（取消返回空串）。用途与 `pick-folder` 相同，只是挑单个文件（引擎、ffmpeg）。
### `POST /api/open-recycle-bin`
打开 Windows 系统回收站（`explorer.exe shell:RecycleBinFolder`），回 `{ok: true}`。
- 用途：0.15.26 起「生成历史」删除只摘列表记录（隐藏名单 `data/gallery_hidden.json`），不再挪文件，界面上的直达入口已撤；端点保留，供脚本或手动打开回收站。
- 边界：非 Windows 直接 400「只有 Windows 才有系统回收站」；拉起失败 500。**会在服务端调起本机程序**，所以别把这个端口暴露出去。
### `POST /api/setup-comfyui` / `POST /api/setup-newbie`
两条引导式初始化：分别面向“已有 ComfyUI 模型目录”和“全新用户”，做目录探测、缺失项提示、可选自动补齐。返回步骤结果列表（每步 ok/fail + 人话说明）。
### `POST /api/fix-cublas` / `POST /api/fix-ffmpeg` / `POST /api/fix-all-env`
环境修复：定位缺失依赖并从工程自带或官方源补齐，返回修复前后诊断对比。
- 边界：修复是**可重入**的，重复调用不破坏已修好的部分；失败时保留原文件不动。
### `POST /api/download-models` / `POST /api/download-bundle`
按清单下载模型/整套包。返回逐项进度与校验结果（大小 + 可选哈希）。
- 边界：断点续传；已存在且校验通过则跳过；不覆盖用户手工放入的同名文件（改名为 `.bak` 或直接跳过，需在返回里说明选了哪种）。
### `POST /api/quantize` / `POST /api/quantize-int4`
把 BF16/FP8 权重转 INT4。返回产物路径与体积对比。
- 边界：目标文件已存在时不静默覆盖，返回冲突提示。

---

## 8. 提示词与 AI 辅助（8 条）

### `GET /api/prompts?kind=` — 提示词库列表（按类型过滤）
### `POST /api/prompts/temp` / `DELETE /api/prompts/temp/{id}` — 临时提示词（会话级，可自动过期）
### `POST /api/prompts/saved` / `DELETE /api/prompts/saved/{id}` — 收藏提示词（长期落盘）
- 边界：删除不存在的 id 返回 `ok:false`，不抛 404（前端轮询容错）。
### `POST /api/prompts/clean` — 提示词库打扫
请求体 `{bucket:"temp"|"saved", mode:"dedupe"|"clear", confirm?}`。`dedupe` 按正文（空白归一后）去重、保留最新一条；`clear` 整栏清空。
- 边界：`mode=clear` 必须带 `confirm:true`，否则 400；`bucket` 与 `mode` 取值非法一律 400。返回 `before/after/removed`，不动另一栏。
### `GET /api/modelparams` — 6 格模型参数档（整份读）
返回 `{modelparams:{active, slots, updated}}`。`slots` 最多 6 项，每项 `{name, note, params?, saved?}`；`params` 就是前端 `collectVideoParams()` 的结果，后端不解析内容、只按对象存。落盘 `data/modelparams.json`。
### `POST /api/modelparams` — 6 格模型参数档（整份写）
请求体同上（`updated` 可选，缺省补当前毫秒）。整份替换，不做逐格增量。
- 边界：`slots` 非数组按空处理；超过 6 格截断；`name` 去首尾空白、空则给 `参数档`；`note` 截 400 字；`params` 非对象或空对象不落键；`active` 夹在 0–5。
- 前后端一致性：谁带更新的 `updated` 听谁的——页面打开先读本机 `localStorage` 垫着，再从后端拉一次比对，后端新就覆盖页面，本地新就补推一次（旧版只存在浏览器里的那份靠这条搬上来）。
### `POST /api/llm/test` / `POST /api/llm/models`
连通性测试与模型列表。未配置 key 时返回明确“未配置”而非报错。
### `POST /api/ai-write-prompt` / `POST /api/polish-prompt`
AI 写词 / 润色。请求体含原始意图、画幅、时长、风格等上下文。
- 边界：LLM 不可达时**降级**——返回原文 + `degraded:true`，不阻断用户提交。
### `POST /api/split-prompt`
拆词器（AI 版）：**本地先算窗**，LLM 只负责按窗写正文，最后由**本地**校验并拼接固定头与 `||` 分隔。
- 硬规则（不可交给 LLM）：窗数/帧数/时长换算、`||` 独占一行、固定头一致性。
- 边界：LLM 某窗失败时该窗回退为原文照抄并标记，整体不失败。

---

## 9. 素材、导包、RefMod、模型清单（8 条）

### `GET /api/input` — 素材存档清单
入参 `kind`（`image`/`video`/`audio`，空=全部）、`q`（文件名子串，忽略大小写）、`limit`（默认 300，上限 2000）、`scope`（默认 `archive`）。
- `scope=archive`：只列 `input/` 存档 + 历史上的 `outputs/uploads`；
- `scope=all`：再把 `images / videos / upscaled / audio` 产物目录一并列出，这样参考视频能直接指某条成片、参考图能直接指抽好的末帧。
- 回包 `{ok, items[], total, archive, prod}`，每行 `{name, path, url, kind, src, size, size_mb, mtime("YYYY-MM-DD HH:MM"), legacy}`，按 `mtime` 倒序；`limit<=0` 走默认 300，超过上限夹到 2000。
- 边界：目录不存在时该项跳过而不是报错；同页「存档」按钮用它，避免同一张角色图每次重传。
### `POST /api/upload`
上传素材（视频/图片/音频）。返回统一结构：`{ok, path, name, size, kind, 附加信息}`，供首帧/尾帧/参考图直接引用。
- 附加信息必给这四件，缺一样页面就摆不出槽位：
  `orig_name`（用户原来的文件名）、`media_type`（`image` / `video` / `audio`，槽位按它决定收不收）、
  `url`（`/media/uploads/<落盘名>`，缩略图直接用）、
  `meta`（`width` / `height` / `duration` / `has_audio` / `suggested_aspect`，如 `"4:3"`）。
- `meta` 里的时长/宽高取自探测结果；图片 `duration` 为 0、`has_audio` 为 false。探测失败也要给四件，
  不明字段留空而不是省略。
- 边界：`url` 指向的文件必须能 `GET` 成 200，否则槽位卡会变破图。
### `POST /api/attach`
入参 `{path}`：把一份已存在的素材按路径重新挂回槽位（历史「套用」用）。回包与 `POST /api/upload` 对齐：
`{ok, path, name, orig_name, size, media_type, url, meta, probe}`。
- `url` 只在文件位于产物目录内时给 `/media/...`；不在产物目录里则留空——路径照样能进命令，页面只是没有缩略图。
- 边界：缺 `path` → 400；文件不存在 → 404（「这个素材已经不在原位置了」）；只读探测，不复制、不移动、不改名。

### `POST /api/extract-last-frame`
抽成片末帧为 PNG，返回结构与 upload 一致，供“续拍当首帧”直接用。
- 边界：源视频无视频流 → 400 并说明。
### `POST /api/export-pack` — 素材包导出
把一次任务的全部输入（提示词、参数、参考图、首末帧、LoRA 清单、seed）打包成 zip，可选带产物。
### `GET /api/packs` / `POST /api/packs/open`
列出已导出的包 / 在资源管理器里打开某个包。
### `POST /api/packs/import` — 素材包导回
入参 `{name}` 或 `{path}`（包名走 `outputs/packs`，也可给 `.zip` 的绝对路径）。
把包摊回本机：`pack.json` 里的参数原样带回，素材落到 `outputs/imported/<包名>/`，参数里的
`first_frame / last_frame / audio_file / ref_images / ref_mask / canvas / mask / out_path` 改成本机路径；
找不到的素材清空并在 `missing` 里列出。
- 返回：`{ok, name, title, dir, params, placed, missing}`
- 边界：只认 `pack.json` / `assets/*` / `output/*` 三类成员，成员名一律取末段文件名（挡 zip 穿越）；坏 zip → 400；导回只回填参数，不提交渲染。
### `GET /api/refmods` / `POST /api/refmod` / `DELETE /api/refmods/{name}`
RefMod 编译产物管理：列表、编译（源素材 → 编译模块）、删除。
- 边界：删除只能作用于模型目录下 `refmods/` 的权重文件，必须做路径穿越校验；编译失败要保留源素材并返回失败步骤。
### `GET /api/models`（并入 `/api/status`）
模型清单的独立读取走 `status.models`，不单开接口。
### `GET /api/model-dirs`
列本机可关联的模型根：只看盘符下两层（`<盘>\<项目>\models`、`<盘>\<项目>\ComfyUI\models`），要求目录里有 `diffusion_models`。返回 `{ok, current, items:[{path, name, main_models, current}]}`；`main_models` 是该目录下 `.safetensors` 的数量。只读，不做全盘递归，扫描耗时以秒计。
### `POST /api/open-folder`
在资源管理器打开指定目录（限工程内或用户显式指定）。
### `POST /api/analyze-media`
素材分析：抽帧、时长、分辨率、音轨、镜头切点估算。供 AI 写词与分拍规划使用。

---

## 10. 前端与后端的契约层（重写重点）

- 前端**不得**出现裸 `/api/xxx` 字面量；全部经一层 `api` 映射对象调用（目的：后端改名时只改一处）。
- 前端**不得**自行做帧数换算、显存估算、互斥判断；一律由后端 `/api/preview-cmd` 回给前端展示。
- 后端**不得**返回“给前端猜”的字段；所有枚举值必须在契约里列全（本仓用 OpenAPI 自动生成校验）。

---

## 11. 验收基线（与 `docs/features.md` 对应）

冒烟用例 70 条（57 跑通 / 13 条需真渲染或写盘、默认跳过），覆盖：状态首屏、命令预览、单跑视频、入队视频、暂停/恢复、取消、历史列表与复跑、画廊与删除、超分、抽末帧、素材组整链、分拍规划、AI 写词降级路径、配置读写与 key 脱敏、模型扫描、模型库候选、日志流、上传、导包、RefMod 列表、6 格参数档读写、退役接口 404（配方存档、ComfyUI 解析、环境待办、ffmpeg 指路、模型重扫）、缺陷回归（秒数下限、分窗帧数、忙时 409 语义、日志路径）。

---

## 12. 路由补登（与实现对齐）

§1–§9 是按域写的行为规格，下面这些是实现里已经有、但前面没单独立条的路由，在此补齐行为与边界，避免规格落后于代码。

### `GET /healthz`
存活探针，回 `{ok, version}`；不查引擎、不扫盘、不碰显存，供启动脚本与外部监控轮询。

### `GET /api/env/doctor?device=-1`
转引擎自带体检：执行 `tela doctor --json` 并把 JSON 原样转出。引擎路径没配或文件不存在 → `{ok:false, error, report:null}`，不抛 500；`device>=0` 时把卡号透传给引擎。

### ~~`GET /api/env/plan`~~ —— 0.14.13 已下线
待办清单不再单独开路由，逻辑由 `/api/fix-all-env` 内部调用（`envfix.plan()` 仍在，只做内部函数）。界面上的体检结论统一走模型管理弹窗与一键补齐。

### ~~`POST /api/env/ffmpeg`~~ —— 0.14.13 已下线
ffmpeg 指路不再由界面单独提交，`envfix.set_ffmpeg()` 只被 `/api/fix-all-env` 调用（按体检给的 `hint` 自动指路，仍会当场跑 `-version` 验证）。

### `GET /api/env/models-index`
读 `data/models_index.json`（可编辑的下载清单），回 `{ok, file, count, items}`；文件不存在时先落一份空清单再读，不报错。

### `POST /api/env/download`
入参 `{ids:[...]}`，按清单在后台线程下载（续传、校验、不覆盖用户手工放的同名文件）。下载与量化同一时刻只允许一个，撞上 → 400；进度走 `/api/env/task/status`。

### `GET /api/env/task/status`
后台长任务态：`{running, kind, item, done, total, bytes, total_bytes, error, log:[{at,text}], started, finished}`。`log` 是该次任务的追加日志，前端直接渲染，不要自己拼。

### `POST /api/env/task/cancel`
取消后台下载 / 量化任务，回 `{ok, ...}`；没有任务在跑也是幂等成功，不报错。只停我们自己起的子进程，不动同机其他进程。

### `POST /api/bundle`
入参 `{name}`，打整包：代码、文档、清单入包；`data/`、`outputs/`、`.venv/`、引擎权重不入包。回包路径与大小，供换机器或另一个工作台导回去。

### `POST /api/queue/{item_id}/reorder`
入参 `direction: up|down`、`position`（绝对位置）或 `delta`（相对移动几格，前端上下移按钮用的就是这个）。越界自动夹到 `0..len-1`。找不到 id → 回快照并带 `ok:false`，不抛异常（前端轮询容错）。

### `POST /api/queue/{item_id}/remove`
从待跑队列摘掉一项，回 `{paused, active, pending, removed}`；同样幂等，删不到就是 `removed:false`。

### `GET /api/history/{item_id}`
单条历史全文（含 `params`、产物信息）。不存在 → 404 并说明 id。

### `POST /api/history/{item_id}/rerun`
按该条历史存下的 `params` 原样再入队，**走队列、遵守暂停态**，不绕过队列直接开跑。记录不存在 → 404；参数里没有可复跑的提示词 → 400；模型/LoRA 已删除等导致参数不可用 → 400 并带原因。

### `DELETE /api/prompts/temp/{item_id}` / `DELETE /api/prompts/saved/{item_id}`
删一条提示词，回 `{ok}`；不存在返回 `ok:false`，不抛 404（与历史删除同一套容错语义）。

### ~~`GET /api/recipes` / `POST /api/recipes` / `DELETE /api/recipes/{name}`~~ —— 0.14.11 已下线
参数档改为前端内置四张（`BUILTIN_RECIPES`），存档这套东西不再需要：路由、`store` 里的读写函数、`RECIPES_FILE` 一并删除，`data/recipes.json` 已归档。现在三条路径都返回 404，冒烟 S14 专门盯着这一点。

### `GET /api/refmod/status`
RefMod 编译任务的运行态，字段与 `/api/env/task/status` 同构，前端复用同一套渲染。

### `GET /api/upscale/status`
有可用超分权重才 `available:true`；`scales` 从权重文件名里的 `x2/x4…` 解析，解析不出回 `[2]`；无权重时 `available:false` 并给 `reason`（缺什么），不报错。`modes: fast|engine`。

### `POST /api/upscale/preview`
只算不跑：回 `{ok, mode, from, to, scale, out, cmd_display, frames, conflicts}`，`cmd_display` 是给用户看的命令行字符串。参数非法 → 400，不做半截规划。

### `POST /api/upscale`
真跑超分：入参与预览一致，`submit` 交给运行器排队执行；同一时刻只能有一个任务，撞上 → 409 并念出当前任务名与进度；参数非法 → 400。产物落 `outputs/upscaled/`。

### `POST /api/groups/plan`
素材组整链规划，只算不跑。`groups[]` 至少一组；`carry` 只接 `first|none`；接力且组数 ≥2 时第一组不得带 `first_frame`（冲突 → 400）。回每组 `{index, seconds, frames, carry_in, assets}` 与 `frames_total / seconds_total`，并明确标注 `window_overlap` 不参与这里计时（重叠只在分窗里用）。

### `GET /api/groups/run/status` / `POST /api/groups/run/cancel`
整链运行态查询 / 取消；取消幂等，无链在跑也回 ok。

### `GET /api/packs/{name}`
看某个素材包的内容清单（参数、素材、可选产物）；包不存在 → 404 并说明。

### `GET /api/presets`
扫工程根 `presets/` 与引擎同目录 `presets/` 下的 `*.txt`（`key=value` 文本），回 `{ok, items:[{name,path,keys,summary}], count, dirs}`。只读，不写盘、不跑引擎；目录不存在就跳过，不报错。

### ~~`POST /api/models/catalog/scan`~~ —— 0.14.13 已下线
「重新扫描」不再单独开路由：`POST /api/models/catalog/roots` 的 `add` 分支会顺手扫一遍并回 `scan`，与它等价；`modelcatalog.scan_all()` 仍是内部函数。删掉后该路径上只剩 `DELETE /api/models/catalog/{id}`，所以拿其他方法敲会得到 405 而不是 404。

### `POST /api/models/catalog/entry`
手工登记或改单条：`{id?, name, kind/role/precision/slot/target/note/urls/tags/installed}`，`name` 必填，缺 → 400。带 `id` 就只改那一条里**传入的**字段（备注就走这条路），不带就往册子里加一条。回 `{ok, item, total}`。

### `GET /api/models/catalog`
读整本模型册的视图（含 `roots`、`models_dir`、条目与在位状态），只读，不扫盘。

### `DELETE /api/models/catalog/{item_id}`
从册子里删一条（只删登记，不删磁盘上的权重文件）。删不到 → 404 并说明「册子里没有这个 id」。

### `GET /api/models/catalog/roots` / `POST /api/models/catalog/roots`
读 / 改已关联的模型目录列表。`POST` 入参 `{action:"add"|"remove", path}`：`add` 会顺手扫一遍并回 `scan` 结果，`remove` 只取消关联（不动目录内容）。路径不存在 → 400。

### `GET /api/models/sources` / `POST /api/models/sources`
在线源清单（文件名 → 下载地址的对照表）。`POST` 有两种写法：单条 `{filename, url, label?, ...}` 走 `upsert_source` 覆盖同名项；传 `entries:[...]` 走批量导入。回 `{ok, entry|imported, scan}`。

### `GET /api/models/sources/probe?filename=...`
只做 HEAD 探活：这条线路现在通不通、多大、认不认分段。**不下载**。文件名不在清单里 → 404。

### `DELETE /api/models/sources/{filename}`
从在线源清单里删一条（不删已下载的权重文件）。

---

## 13. 工具型入口（8 条）

### `POST /api/llm/models`
入参 `{llm_api_base, llm_api_key}`（缺省取已保存配置）。按 OpenAI 兼容协议请求 `<base>/models`，回 `{ok, models:[模型名]}`。
- 边界：地址或 key 缺失、网络不通、返回里没有模型列表，一律 400 + 中文说明；key 只在这次请求里用，不回传。

### `POST /api/llm/test`
入参 `{llm_api_base, llm_api_key, llm_model}`。发一次极小对话请求测连通，回 `{ok, model, latency_ms}`。
- 边界：`llm_model` 为空时先列模型取第一个；返回里没有 `choices` 视为地址不对 → 400。

### ~~`POST /api/recipes/parse-comfy`~~ —— 0.14.11 已下线
ComfyUI 工作流解析随「导入配方」入口一起退场：路由、`app/comfyrecipe.py` 整个模块、冒烟里的对照用例都删了，现在返回 404。模型目录关联（`/api/setup-comfyui`、`/api/models/catalog/roots`）与这条无关，照旧在用。

### `POST /api/setup-comfyui`
入参 `{path}`：把已有目录登记为模型目录，并挂进册子的关联目录。回 `{ok, models_dir, scan, linked_count:0, root_added, note}`。
- `scan.available_dit[]` / `scan.available_loras[]` 每项都带**真实体积** `size_gb`（读不到给 0，不按名字猜），另给 `total_gb`；超分权重不进 `available_dit`（由超分面板单独管）。
- `linked_count` 恒为 0：这里不做硬链接、不移动任何文件；`root_added` 表示这次是否新挂了这个目录。
- 边界：目录不存在 → 400。

### `POST /api/setup-newbie`
入参 `{path}`：目录不存在则创建，再登记为模型目录并挂进关联目录。回 `{ok, models_dir, created, root_added, scan}`。
- 边界：路径指向已有文件 → 400；`created` 如实表示这次是否真的创建。

### `POST /api/fix-all-env`
一键补齐环境：只做本机自动修复（例如把 ffmpeg 指向引擎同目录那份），回 `{ok, applied:[做了什么], still_todo:[还差什么], index_pending, note}`。
- 边界：**不自动下载任何权重**；缺权重只报数量，下载走下面的接口并要显式确认。

### `POST /api/download-models`
入参 `{model_ids:[...], confirm:true}`。按下载清单入队，回 `{ok, queued_models}`。
- 边界：清单为空 → 400；`confirm` 不为真 → 400（不允许点一下就拉几十 GB）；已有下载/量化在跑 → 400。

### `POST /api/download-bundle`
入参 `{path, precision, playstyles:[...], confirm:true}`。按精度与玩法标签从清单挑出缺失项入队，回 `{ok, queued, models_dir}`。
- 边界：清单为空、筛完为空、未确认 → 400；已在目录里的同名文件跳过。



## 14. 前端入口对照（哪些路由是按钮、哪些只留接口）

以 `/openapi.json` 为准：**93 条路由、97 个方法**（同一条路径的 GET/POST 分开算）。除下表列出的
几个，其余每个方法都能在界面上找到对应按钮或面板；带 `{item_id}` 之类占位符的，前端用字符串拼接调用，
静态搜不到整串，不代表没接。

| 路由 | 为什么界面上没有 |
| --- | --- |
| `POST /api/generate/{video,image,swap}` | 同步生成，会直接占住请求直到出片。界面统一走 `/api/queue/*` 入队，串行队列才不会和别的任务撞车；这三条留给脚本直接调。 |
| `POST /api/groups/plan` | 素材组「先算一遍」走的是 `/api/groups/run` 的 `dry_run`，返回里已经带每条的完整命令与诊断，`plan` 是同一件事的早期入口。 |
| `GET /api/env/models-index` | 模型索引改由模型体检的扫描（`/api/models/*`）出，带目录范围与增量；这条是老的全量扫描。 |
| `POST /api/env/download` | 环境页的下载走 `/api/download-models` 与 `/api/download-bundle`，带进度、可取消；这条是单文件级的底层入口。 |
| `POST /api/setup-comfyui`、`POST /api/setup-newbie` | 一键安装向导。当前流程是「体检（`/api/env/doctor`）→ 按缺失项下载 → 复检」，装完即验，比一次性向导更可控；这两条作为脚本入口保留。 |
| `GET /healthz` | 给启动脚本和外部探活用的，界面不调。 |


判断口径：**界面上的每个按钮都必须有后端接得住；反过来不要求每条路由都有按钮**。上表这些属于
「后端能力已经在别处覆盖」或「只适合脚本调」，不是漏接。新增路由时按同一口径在本文登记一行。
