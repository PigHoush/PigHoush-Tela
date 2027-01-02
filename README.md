# PigHoush Tela

**Windows 本地 AI 影像工作台（Studio 层）**：在 `tela` 引擎之上提供完整操作界面，覆盖角色替换、H3 生视频与生图片、参数档、素材组接力、队列、历史、高清超分与模型体检，双击一个启动脚本即可运行。

[![MIT](https://img.shields.io/badge/license-MIT-3da639.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776AB.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows-0078D4.svg)](#前置条件)
[![CI](https://github.com/PigHoush/PigHoush-Tela/actions/workflows/ci.yml/badge.svg)](https://github.com/PigHoush/PigHoush-Tela/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/PigHoush/PigHoush-Tela?label=release&color=2ea44f)](https://github.com/PigHoush/PigHoush-Tela/releases/latest)
[![Engine](https://img.shields.io/badge/engine-tela%20·%20BUSL--1.1-orange.svg)](THIRD-PARTY.md)
[![No build step](https://img.shields.io/badge/frontend-原生%20ES%20模块%20·%20无构建-555.svg)](#目录)

**当前源码版本 `v1.0.31`（引擎 0.6.3）** · [下载绿色包 `v1.0.19`](https://github.com/PigHoush/PigHoush-Tela/releases/tag/v1.0.19) · [全部版本](https://github.com/PigHoush/PigHoush-Tela/releases) · [变更记录](CHANGELOG.md) · [使用说明书](docs/user-guide.md)

> **最近一次构建的绿色包为 `v1.0.19`；`v1.0.20` 起只发布源码与变更说明，未重新打包。** 发布包分三种形态，请先确认下载的是哪一种。① **单包** `PigHoush-Tela-Win-<版本>-full.zip`：引擎、ffmpeg、cublasLt 已在 `engine\` 内（由 `tools\build-portable.ps1 -WithEngine` 打出），解压后双击即可打开界面，仅需另外下载权重；② **轻包** `PigHoush-Tela-v<版本>-win64-light.zip`：只含程序与运行时，引擎、ffmpeg 需自行准备（脚本不带 `-WithEngine` 时即为此形态）；③ **升级包** `PigHoush-Tela-<版本>-update.zip`：只含 `app / web / tools / docs / tests` 与根级文档，供已安装的用户升级版本，可在「设置 → 版本与更新 → 从本地包安装」中直接使用。
>
> **`v1.0.19` 的包体积实测**：单包 671 MB（引擎 0.6.1）、轻包 145.5 MB、升级包 21 MB，均为单连接下载。发行页不提供分卷（`v0.15.1` 时代使用的 `.001`–`.008` 八卷 + `merge-and-unzip.bat` 已不再需要）。国内网络下速度可能较低，建议在网络条件较好的时段下载；下载完成后请与同页 `SHA256.txt` 核对，确认文件未损坏。**`v1.0.1` 及更早的 `-full.zip` 仅 29 MB，实为不含引擎的轻包**，由该版本升级的用户需自行将引擎放入 `engine\`。
>
> **权重不随包分发。** 核心运行权重约 90 GB，可在「模型体检」中按用途下载；「全部可下载模型」另列出目录表内所有带下载源的缺件，不按显卡隐藏，逐件标注显卡适配性，支持勾选多件串行下载、多源、断点续传、失败项重试与 sha256 校验。也可将模型目录直接指向已有的 ComfyUI `models` 复用。
>
> **许可分为两层，请勿混淆。** 本仓代码为 **MIT**；运行必需的 `tela` 引擎为 **BUSL-1.1**（Licensor: ScrapeGraphAI Inc.），个人与非商业用途可用，商业营收或融资达到 100 万美元门槛需自行取得商业许可。单包随包分发引擎时保留完整许可原文（`engine\LICENSE-tela.txt`，源文件位于 `docs/licenses/`）。

## 界面

三个页签共用同一套外壳：顶栏为品牌与机器状态（显卡 / 引擎版本 / 显存 / 内存）及页签切换，左栏为模型与参数，中栏为结果舞台与生成历史，右栏为相关素材（参考图、提示词）与高清超分。以下三张为同一台机器（RTX 4080 SUPER 32 GB、引擎 0.6.3）上的首屏实拍，尺寸一致。

**角色替换**：一张角色图配一段原动作视频完成换人，可追加 8 个画风 / 道具 / 场景参考图（Picture 2–9）；右栏集中放相关素材、参考图槽、AI 识别与提示词，舞台支持双栏与拉幕对照。

![角色替换页：左侧模型与视频参数，中部对照舞台与生成历史，右侧相关素材与参考图槽](docs/images/main-ui.png)

**H3 生视频**：文生、单图、多参（≤9 图 + 3 视 + 3 音）、首尾帧与局部重绘，另有「故事板」模式；6 个自定义参数档点选即换；右栏为相关素材与提示词，含分镜脚本输入与拆词器。

![H3 生视频页：参数档、画幅与时长、相关素材与提示词、生成历史](docs/images/ui-video.png)

**H3 生图片**：原生 H3-Image 6 步直出 4–16MP；9 个参考图槽，支持局部重绘与人脸精修，产物可一键送去角色替换或作为首帧。

![H3 生图片页：画幅与像素级别、步数与 CFG、参考图槽、描述词、高清超分](docs/images/ui-image.png)

「任务中心」（历史 / 队列 / 提示词库）与「体检」（环境与模型两个页签，按用途列缺件并汇总「全部可下载模型」）由顶栏入口打开，位于同一套外壳内；顶栏另设中文 / EN 切换、浅色模式与日志入口。

## 第一次使用（拿到发布包的用户）

共四步，其中仅第三步需要手动准备权重：

1. **解压到本地磁盘**（不要放在 OneDrive 同步目录或网络盘上），双击 `启动 PigHoush Tela.bat`，浏览器会打开 `http://127.0.0.1:17861/`。
2. **进入顶栏「体检」**：驱动、引擎、ffmpeg、cublas、VC++ 运行库、权重逐项给出结论；缺失项会写明补法，可自动修复的提供「能补的自动补」。
3. **下载权重**：进入「模型体检」，按用途选择后下载（核心权重约 90 GB）；也可在「全部可下载模型」中查看所有带下载源的缺件、按显卡适配性排序，勾选多件一次串行下载，失败项可单独重试。若已有 ComfyUI，可在「设置 → 路径 → 模型目录」指向该目录复用，无需重新下载。
4. **开始生成**。停止服务使用 `停止 PigHoush Tela.bat`。

发布包之外只需准备三项，安装一次即可：

- **NVIDIA 驱动 580 或更新版本**（引擎为 CUDA 13.4 构建，低于该版本时体检会直接报错）；
- **VC++ 2015-2022 x64 运行库**（干净系统通常缺失，体检可检出）；
- **磁盘与显存**：核心权重约 90 GB；显存 12 GB 运行较宽裕（8 GB 仅能生成 5–6 秒片段）。

## 能做什么

| 面板 | 用户看到什么 / 能做什么 |
|---|---|
| **角色替换** | 一张角色图 + 一段原视频，一键换人；双栏 / 拉幕对照，可选 `--ref-mod` 替代角色参考图 |
| **H3 生视频** | 文生、单图、多参（≤9 图 + 3 视 + 3 音）、首尾帧、局部重绘与故事板；6 个自定义参数档，点选即换 |
| **H3 生图片** | 原生 H3-Image 6 步直出 4–16MP；局部重绘 / 人脸精修，生成后一键送去角色替换或当首帧 |
| **高清超分** | 已有产物直接超分：RelayVSR（×2 / ×4 快档）与 SeedVR2（3B / 7B Sharp 重绘）两套像素域引擎，精度与色彩匹配可调，另有 latent 超分实验入口；也能从生成历史里挑 |
| **生成历史** | 缩略图墙、单张删除、批量删除（全选 / 反选，删进回收站）、素材包导出、打开输出目录 |
| **任务中心** | 历史 / 队列 / 提示词库三个页签；整条停队列、重跑某条、看分步日志 |
| **模型体检** | 环境与模型两个页签；按用途列出待装权重，齐 / 缺与待下体积逐条写明；「全部可下载模型」列出所有带下载源的缺件并标注显卡适配性，支持勾选批量串行下载与失败项重试；权重目录可关联 / 扫描已有模型目录（只登记不搬文件） |
| **工坊** | 分镜拆词、整链接力（续接链默认自动走 latent 中转，首帧条件链保持 mp4）、素材组规划与合并、素材包导出与导回 |
| **多角色对白** | 提示词按拍切成多段（每段独立送编码），`(S1)/(S2)` 跨拍不变 → 每人一条声线；拍级体检抓「某拍没人」「台词没包 `<d>`」「某拍漏写定义」 |
| **界面语言** | 设置窗「中文 / EN」一键切，默认中文；英文缺条目回落中文、再回落 DOM 原文，不出现空白 |
| **成片后处理** | 模型偶尔把台词烧成画面底部字幕（提示词压不住）→ 出片后「裁底部 20% / 遮黑底部 20%」两式，默认关 |

## 前置条件

| 依赖 | 从哪来 | 放哪 |
|---|---|---|
| `tela` 引擎（`tela.exe` + `tela.dll` + CUDA 运行库） | [sfumato-ai/tela](https://github.com/sfumato-ai/tela)，BUSL-1.1；**单包已内置**，轻包要自己下 | `engine/`（默认路径，单包解压即命中） |
| 模型权重（checkpoint / LoRA / text encoder / VAE 等） | 界面内「模型体检」按清单下载，或复用已有 ComfyUI `models` | 工程目录内 `models/`，或设置里指外部目录 |
| `ffmpeg` / `ffprobe` | gyan.dev 构建；**单包已内置**，轻包自备 | 默认 `engine/`，或系统 PATH |
| NVIDIA 显卡 + 驱动 580+ | — | 引擎按画幅、帧数、步数吃显存，需求不是一个定值；实际占用看引擎日志里的 VRAM 行 |

`engine/`、模型目录、`data/`、`outputs/`、`input/` 均不入库（由 `.gitignore` 排除），换机器时需重新指定——设置页提供「换机器还要重指的配置」清单。

## 启动

双击 `启动 PigHoush Tela.bat`：服务没跑就起进程并等它可用，已经在跑就只打开页面；起不来会把错误日志贴在窗口里并停住，不会一闪就没；停服务用 `停止 PigHoush Tela.bat`。

端口写在 `data/settings.json` 的 `port`（默认 17861），启动器、停止脚本、`run_tela.py` 都读这一个值；想临时换端口就设环境变量 `TELA_PORT`（前面三个地方一样认它），平时改端口只改配置文件。

手工起也可以：

```pwsh
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_tela.py
```

`--port` 显式给了就优先用命令行，其次环境变量 `TELA_PORT`，最后才读配置文件。

## AI 控制（MCP）

`tools/mcp_server.py` 是一个 stdio MCP 服务，把本机界面上的能力交给支持 MCP 的客户端（Claude Code / Cursor / Codex / Claude Desktop）。

- 设置页「AI 控制（MCP）」点「复制 MCP 配置」，粘进客户端的 `mcpServers`；也可以直接打印：`.\.venv\Scripts\python.exe tools\mcp_server.py --print-config`
- 它只连 `127.0.0.1` 上正在跑的那个服务，本身不碰引擎：AI 改的参数、提交的任务都走和界面同一条 API，界面里立刻能看到，界面改的它读到的也是同一份
- 服务没开时没有可控制的对象；`tela_launch` 可以让它把工作台起来（起完等就绪再返回）
- 20 个工具：状态、体检、设置读写、参数档、分窗计算、命令预览、三个页签提交、队列暂停/撤单/清空、等出片、历史、画廊、提示词、拉起服务
- 安全边界与上一节一致：等同于把界面交给这个客户端，只在本机用，不要把端口放开

## 离线更新

设置页「版本与更新 → 从本地包安装」：选一个 `update` 或 `full` 的 zip，先看到版本、`SHA256.txt` 比对结果和要覆盖的文件数，二次确认后才写盘；比本地老的包要再确认一次。写盘口径与在线更新相同——只动 `app/web/tools/docs/tests` 与根级文档脚本，先备份，失败按备份回滚，不碰配置、素材、产物、引擎与模型。

## 安全边界（请先读这一节）

这是一个**本地单机工具**，按「只服务自己这台机器」设计：

- 默认只监听 `127.0.0.1`（`run_tela.py --host` 默认值），不带任何鉴权，也没有跨域白名单——它假定调用方就是本机的你自己。
- 接口能做的事不止生成：读写 `outputs/` 与 `input/`、删除产物、调用系统资源管理器与回收站、读取模型目录、启动引擎子进程。
- 所以**不要把端口暴露到公网**，也不要把 `--host` 改成 `0.0.0.0` 挂在共享网络上。真要远程访问，请套一层带认证的反向代理，并只在自己可信的网络里用。
- 静态目录挂载关掉了符号链接跟随（`follow_symlink=False`）；删产物先 `resolve()` 再校验是否在 `outputs/` 内。但界面里的「打开输出目录」「打开回收站」会真的调起本机程序，这点按设计如此。

发现安全问题请按 [`SECURITY.md`](SECURITY.md) 中的方式反馈，请勿提交公开 issue。

## 范围

- 包含：Studio 层的后端、前端、脚本、文档，全部在本仓维护
- 不包含：模型权重的分发（核心权重约 90 GB，其余可选项按需下载；均按各自条款在「模型体检」里下载或指向已有目录）；本机把引擎与 ffmpeg 放在项目的 `engine/` 目录，模型目录通过配置指向，都留在项目外
- 引擎与 ffmpeg 的**再分发只在单包里**，按各自许可随包分发（`tela` 引擎 BUSL-1.1，随包保留 `engine\LICENSE-tela.txt`；`ffmpeg` 为 gyan.dev 构建）；轻包不含引擎，由使用者自取

## 代码归属与许可

- 本仓源码 **MIT**（`LICENSE`），版权归 PigHoush
- Studio 层代码都在本仓内，结构与命名按本项目规范
- 本工具的交互结构与参数面板布局，参考了同类 H3 前端工具的通用做法；仓库内代码为本项目自行编写，未包含第三方源代码
- 第三方组件的来源与条款见 `THIRD-PARTY.md`；`tela` 引擎、模型权重、ffmpeg 各自按自己的条款，不随本仓再许可
- 文案、参数默认值、预设都在本仓内维护；引擎与模型信息运行时从引擎目录读取

## 文档

- `docs/user-guide.md` —— **使用说明书**（从装好到出片、逐参数说明、长片分窗、故障速查）
- `docs/contracts.md` —— 接口契约（每个路由的入参、返回与行为）
- `docs/features.md` —— 功能清单与验收方式（按面板逐项列“用户看到什么、能做什么、边界在哪”）
- `docs/mcp.md` —— AI 控制（MCP）的配置与工具清单
- `docs/findings.md` —— 缺陷登记（踩过的坑与本项目的处理方式）
- `CHANGELOG.md` —— 版本变更记录（每个版本改了什么、结论是什么）
- `docs/card-specs.json` —— 界面卡片的结构规格（编号、字段、素材位、按钮动作）
- `tests/smoke/` —— 冒烟用例

## 能力里程碑

- **0.14.x 壳层成型**：三页签 + 参数档 + 队列 / 历史 + 模型体检 + 素材组 + 离线 / 在线更新
- **0.15.x 引擎跟进**：分窗（`||` 对齐、窗长与重叠按引擎要求下发）、取消时清半截产物、量化档位、超分两路
- **0.15.65–0.15.66 拍级体检**：`<d>` / `(S1)(S2)` / 每拍 `subject_definitions` 三条判定；单镜不再整段跳过，空镜拍不误报
- **0.15.67 混合底座自动 LoRA**：`hybrid_fl2va_ref2va` 归到 ref2va 分支挂 pika，不再退成 `--lora none` 裸跑
- **0.15.68 字幕安全区**：底部字幕实测占画面高度 80%–94%，出片后「裁 20% / 遮黑 20%」兜底
- **0.16.x–1.0.19 前端整备**：参数档落位、素材生效范围行式化、多参槽位可视化、窄屏降级、停止与构建脚本在 PowerShell 5.1 下的编码问题
- **1.0.20 十项前端整改**：参数区说明常显与注块排版、多参槽位 3:2 / 试看试听、音频槽改矮条、参数与素材两列对调、窄屏尾栏落位
- **1.0.21–1.0.22 稳定性**：脚本补 UTF-8 BOM（PS 5.1 下不再 ParserError）、素材组保存保留 `extend` 衔接与 `ex*` 四字段、种子策略改跟随前端字段、静态缓存戳与 `VERSION` 强制一致
- **1.0.23–1.0.24 AI 拆词**：窗数对齐页面分窗规则、补齐 `beats` / `grid`、参考图送入多模态通道；按窗切分正文（一窗一段）、逐窗预算、超 / 欠预算阈值与页面本地拆法对齐，并在未配置 LLM 时明确标注「按原文逐窗切分」
- **1.0.25 顶栏品牌区**：品牌下方新增常驻副标题「本地 AI 影像工作台」，主名行与右侧显卡芯片同中线
- **1.0.26 引擎 0.6.3 与跳步保护**：引擎从 0.6.1 升到 0.6.3；新增默认开启的「跳步保护」，在未修复引擎上将 `tea` / `taylor` 等跳步档自动降级为 `off` 并给出提示，引擎 0.6.4 起自动放行
- **1.0.27–1.0.28 模型清单扩展**：模型体检增加在线源别名匹配；「全部可下载模型」列出所有带下载源的缺件、不按显卡隐藏，逐件标注「适配当前显卡 / 全卡通用 / 需 50 系」，目录表补齐 12 件并扩展模型扫描槽位
- **1.0.29 链式输出**：素材组链路默认 `auto`，第 2 组起全部续接时走 latent 中转，首帧条件链保持 mp4 直连
- **1.0.30 体检进度条**：模型下载进度区固定到体检弹窗顶部，滚动查看长列表时始终可见
- **1.0.31 批量下载与重试**：「全部可下载模型」支持勾选多件一次提交、后端串行下载、断点续传与失败项单独重试，并修复取消任务后误报「全部完成」
- **中英双语**：界面文案集中迁移，英文缺条目逐级回落

## 目录

```
app/            Studio 后端
  paths.py      目录定义（目录、FPS、15+8k 换算）
  settings.py   配置读写（读侧永不吐 key）
  runtime.py    单任务运行态 + 取消 + 日志流
  queueing.py   可暂停 FIFO，暂停不打断当前
  library.py    历史与产物索引（只动索引不动文件）
  store.py      提示词库 / 参数档 / 素材组与模板
  modelcatalog.py 模型目录扫描与体检清单
  envfix.py     环境体检与模型下载任务（串行、失败项记录）
  upscale.py    高清超分任务
  jobkit/       参数归一化（plan.py）+ 起进程（launcher.py）
  api/          HTTP 接口域：system / jobs / library_api / content / groups_api /
                extras_api / envfix_api / upscale_api / assets_api / avatar_api /
                mcp_api / portability_api / refmod_api / update_api
input/          素材存档：上传的图 / 视频 / 音频按文件名放这里
outputs/        产物、缓存、素材包（上传历史里的老素材在 outputs/uploads）
data/           配置与索引（settings / history / queue / groups / prompts …）
web/            前端（原生 ES 模块，无构建步骤）
tools/          启停脚本（start-tela.ps1 / stop-tela.ps1）
engine/         引擎与 ffmpeg（本地放置，不入库）
tests/smoke/    冒烟用例 + 实跑记录
```

## 换机器怎么带走

整个工程目录复制到新机器即可使用：素材在 `input/`，产物与素材包在 `outputs/`，索引在 `data/`。
落盘 JSON 里的路径一律存 `<ROOT>` / `<OUT>` / `<IN>` 这类 token，读出来再展开成本机绝对路径，
所以换盘符、换用户名都不影响历史、队列、素材组和素材包。

只有一种情况会断：把 `data/settings.json` 的 `output_dir` 指到工程外面——那时产物不在目录里，
拷走工程就没有那些片子。设置页会直接标出「可搬迁 / 不可搬迁」，工程外时给一个「把产物搬回工程内」
按钮（只复制不删原件）。引擎路径、ffmpeg、模型目录这些属于这台机器，设置页有一份「换机器还要重指的
配置」清单，按清单重新指定即可。

## 开发与测试

依赖分三层，按需要装：

| 文件 | 内容 | 什么时候装 |
|---|---|---|
| `requirements.txt` | 三条直接依赖，锁到实测版本（`==`） | 正常跑服务 |
| `requirements.lock.txt` | 完整快照，含 20 个传递依赖 | 想完全复现开发环境 |
| `requirements-dev.txt` | 上面那套 + pytest | 跑单元测试 |

`pyproject.toml` 只是元数据与工具配置（`requires-python` = **>=3.11**，开发与实测在 3.13.16）。
运行**不需要**安装成包，克隆下来 `python run_tela.py` 就行。

单元测试不需要引擎、不需要显卡、一秒钟跑完：

```pwsh
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/unit -q
```

覆盖的是「算错就静默出错」的那部分：帧网格吸附（17k+5）、尺寸档位表、取消时清半截产物、
版本号四处一致、源码能不能按 3.11 语法解析。引擎和显存的活归冒烟管，见下一节。

推上去之后 GitHub Actions 会在 3.11 / 3.12 / 3.13 三个版本上跑同一套单元测试，
外加一道闸：仓里出现本机盘符路径（`D:\` 之类）直接失败。

## 怎么跑冒烟

```pwsh
python tests\smoke\smoke_baseline.py --list                    # 看全部用例
python tests\smoke\smoke_baseline.py                           # 只跑只读用例
python tests\smoke\smoke_baseline.py --base http://127.0.0.1:17861
python tests\smoke\smoke_baseline.py --writes --only S18,S19    # 写侧用例要显式开
```

脚本前置会检查本机是否在跑任务，忙则直接中止（避免抢占显存，也避免把忙时的 409 误判成缺陷）。

## 参与

改动前请读 [`CONTRIBUTING.md`](CONTRIBUTING.md)：本地怎么起、测试怎么跑、PR 要带什么、提交信息怎么写。
行尾和编码跟着 `.gitattributes` / `.editorconfig` 走，别让编辑器把整文件重写。
