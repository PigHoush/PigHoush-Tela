# 变更记录

按版本倒序。每个版本记两件事：改了什么、结论是什么。更早的版本只保留能力里程碑，逐版过程记录不随仓库分发。

版本号的改动点是三处联动：`app/settings.py` 的 `VERSION`、`pyproject.toml` 的 `version`、`web/index.html` 里 `id="appVerTag"` 的显示值，测试里有一项查这个一致性。

**每个版本怎么写（规矩，别只写「修了几个 bug」）：**

1. **现象**——用户是怎么撞上的：原话、界面上哪一处、点了哪一步之后出现。写不出这一条，说明还没弄清问题。
2. **根因**——代码里具体哪一处不对，带文件名与函数名。像「两处判定口径不同」这种要写清是哪两处、各自怎么判。
3. **改法**——动了几处、为什么这么动；有没有顺手加兜底或诊断项。
4. **验证**——跑了哪些测试、接口实测数字（耗时、条数、尺寸），没验证的也要写「未验证」。
5. **回滚**——备份文件名、或对应的 git 提交。

用户报的每个问题都要按这五条留档，改动小也一样。日志是给下一个人（以及三个月后的自己）看的，不是给发布页凑字数的。


## v1.0.36 · 2027-01-02 · 顶栏品牌图标换成 Tela 专属派生图标（场记板）

- 现象：家族各工具顶栏/窗口原共用同一枚母版 logo（笔刷屋框 + 猪鼻），分不清是哪个工具。
- 根因：各工具顶栏/窗口一直沿用基座母版图标拷贝，没有本工具专属版本，26px 高度下彼此分不清。
- 处理：换成 `_PigHoush UI 基座\brand-icons\tela\` 派生的专属图标（屋框右上角斜靠一块场记板（打板器）；1600×1111 RGBA 透明底，黑墨 `icon.png` / 白墨 `icon-white.png`，沿用母版屋框且右上角留口）；替换 `web\static\pighoush\icon.png` / `icon-white.png`（`pig.js` 的 `themeIcon()` 顶栏 logo 与 `.logo-spin` 共用这两个文件，引用未改）。引用路径、显示尺寸与主题切换逻辑都未改。
- 校验：两个文件已换；`app/settings.py` 的 `VERSION`、`pyproject.toml` 的 `version`、`web/index.html` 的 `appVerTag` 三处联动为 1.0.36
- 换机还要不要改：不用。

## v1.0.35 · 2027-01-02 · 内置更新接入统一协议清单（试点：Release update.json 优先 + SHA256 校验）

**现象**：PigHoush WebUI 与桌面工具各有一套更新检查逻辑，Tela 在线更新只读提交 atom / pyproject 版本并下载 `main` 源码 zip，没有 Release 更新清单与下载后的端到端哈希校验；`v1.0.34` 的 Release 里也没有 `update.json` 附件。

**根因**：`app/updater.py` 的 `remote_info()` 固定先读提交源、再走 `remote_version()`；`_work()` 固定下载 `ARCHIVE`（codeload main zip），没有读取 Release 清单或校验 `size` / `sha256` 的路径。

**改法**：`app/updater.py` 新增 `MANIFEST_URL`（`https://github.com/PigHoush/PigHoush-Tela/releases/latest/download/update.json`）与 `parse_update_manifest()`，严格校验 `schema=1`、`tool=tela`、`layer=webui`、版本/tag、GitHub HTTPS 白名单、`size`、64 位 `sha256`；`remote_info()` 改为清单优先、失败回退旧源并把原因拼进 `version_faults`；`_work()` 在清单模式下下载 `assets.update.url`，校验字节数、SHA256 与包内版本一致后才解包写入，失败不落盘；`app/api/system.py` 透出 `sha256` / `size` / `tag` 与真实更新源；`tools/build-portable.ps1` 在第 9 步后调用 `tools/build-update-json.py` 生成 `_dist\update.json`；新增共享协议、schema 与清单生成脚本于 `D:\PigHoush Studio WebUI\_PigHoush Update Kit\`；版本联动升到 **1.0.35**（`app/settings.py`、`pyproject.toml`、`web/index.html` 四处 `?v=` 与 `appVerTag`，README 当前源码版本）。

**校验**：`pytest tests\unit\test_version.py tests\unit\test_updater.py -q` → **60 passed**（新增清单解析/坏字段拒绝、清单优先与旧源回退、清单模式下载校验/哈希不符不写盘用例）；用现有 `_dist\PigHoush-Tela-1.0.34-update.zip` 实测 `tools\build-update-json.py` 生成清单，大小 22,252,927 字节、SHA256 `f94db86b39d5…` 与 `SHA256.txt` 一致。`v1.0.35` 全量包与 Release 附件尚未重打（发版时执行 `tools\build-portable.ps1`，并把 `update.json` 与更新包上传 Release）。

**回滚**：`app\updater.py.bak-20270102-updpilot`、`app\api\system.py.bak-20270102-updpilot`、`app\settings.py.bak-20270102-updpilot`、`pyproject.toml.bak-20270102-updpilot`、`web\index.html.bak-20270102-updpilot`、`README.md.bak-20270102-updpilot`、`CHANGELOG.md.bak-20270102-updpilot`、`tools\build-portable.ps1.bak-20270102-updpilot`、`tests\unit\test_updater.py.bak-20270102-updpilot`。

## v1.0.34-docs · 2027-01-02 · README 发布包版本、形态与体积文案对齐

**现象**：README 顶部仍写着「下载绿色包 `v1.0.19`」「最近一次构建的绿色包为 `v1.0.19`；`v1.0.20` 起只发布源码与变更说明」，与实际已发布的 `v1.0.34` 绿色包和升级包不一致，新用户会点到旧版本或误以为没有现成包。

**处理**：`README.md` 顶部三处改为 `v1.0.34`（绿色包链接指向 `releases/tag/v1.0.34`；说明最近一次构建绿色包为 `v1.0.34`、引擎 0.6.3；发布包形态按实际发行页写为「单包」与「升级包」两种，补充不带 `-WithEngine` 的轻包形态说明并注明本版未单独上传轻包；包体积实测改为单包 671.8 MB（704,484,967 字节）/ 升级包 21.2 MB（22,252,927 字节））。版本号文件不变，仍为 `1.0.34`，本次仅文档修正并打文档快照 tag `v1.0.34-docs`。

**校验**：README 顶部 `v1.0.19` 旧文案清零；`pytest tests/unit/test_version.py` 通过（版本号三处一致仍是 `1.0.34`）。

**回滚**：`README.md.bak-20270102-readmever`、`CHANGELOG.md.bak-20270102-readmever`。

## v1.0.34 · 2027-01-02 · 启动默认改为独立应用窗口，避免在浏览器里被误关

**现象**：用户反馈「Tela 启动就是一个独立的界面，在浏览器很容易被误关窗口，很多用户说这个问题」——之前双击 `启动 PigHoush Tela.bat` 会用默认浏览器打开普通标签页，和日常网页混在一起，用户顺手关浏览器或关整组标签页就把界面关没了。

**根因**：`tools/start-tela.ps1` 在「服务已在跑」和「新起服务」两个分支都直接 `Start-Process $url`，走系统默认浏览器普通标签页；没有独立窗口入口，也没有区分「本应用窗口」与用户自己的浏览器。

**改法**：
- `tools/start-tela.ps1`：新增 `Get-AppBrowser`（按默认安装路径 + 注册表 App Paths 找 Edge / Chrome）与 `Open-TelaUi`。启动时用 Chromium 的 `--app=<url> --user-data-dir="<工程>\data\app-window" --window-size=1600,1000 --no-first-run --no-default-browser-check` 打开独立应用窗口：无标签页、无地址栏，独立进程与任务栏按钮，不和日常浏览器共用窗口；找不到 Edge/Chrome 时才回落到默认浏览器普通标签页。两个打开分支统一走 `Open-TelaUi`；`-NoOpen`（自动化/测试用）保持只起服务不开窗口。
- `tools/stop-tela.ps1`：新增 `Close-TelaAppWindow`，只关闭命令行里带本工程 `data\app-window` profile 路径的 msedge/chrome 进程，不碰用户自己的浏览器；停服务时一并关闭本目录启动的独立窗口（服务本来就没跑时也顺手清理残留窗口）。
- 文档同步：README、`docs/first-run.md`、`docs/user-guide.md`、`tools/portable-使用说明.txt` 改为独立窗口口径（找不到 Chromium 才回落默认浏览器）。
- 版本三处联动 `1.0.34`（`app/settings.py`、`pyproject.toml`、`web/index.html` 的 `appVerTag` 与共享静态 `?v=1.0.34`）；README 源码版本同步。备份 `*.bak-20270102-appwin`（`tools/start-tela.ps1`、`tools/stop-tela.ps1`、`tools/portable-使用说明.txt`、`README.md`、`docs/first-run.md`、`docs/user-guide.md`、`CHANGELOG.md`、`app/settings.py`、`pyproject.toml`、`web/index.html`）；新增 `tests/unit/test_app_window_launcher.py` 3 项测试。

**验证**：
- `pytest tests/unit --disable-warnings --tb=short`：712 passed in 7.15s；新增 3 项启动器测试通过；`tests/unit/test_version.py` 通过。
- `tools/start-tela.ps1` / `tools/stop-tela.ps1` 经 PowerShell 语法解析器检查无错误。
- 实机重启验证：`stop-tela.ps1` → `start-tela.ps1` 后 `/api/status` 版本 `1.0.34`；Edge 进程命令行含 `--app=http://127.0.0.1:17861/` 与 `--user-data-dir="D:\PigHoush Studio WebUI\PigHoush Tela\data\app-window"`；窗口 `MainWindowTitle=PigHoush Tela v1.0.34`、1600×1000，截图确认无标签页/地址栏（`_preview\check-app-window.png`）。服务已在跑时再次执行 `start-tela.ps1` 走「只重开窗口」分支，日志有「已打开独立窗口」，不重启服务。
- `stop-tela.ps1` 实测：停服务后独立窗口进程全部关闭（profile 进程数 0、窗口数 0），17861 端口已释放。
- `check-parity.ps1`：共享静态 4 项 PASS；退出码 2 为既有 Tela 侧差异，本轮未新增 DOM。
- **未验证**：没有在未安装 Edge/Chrome 的机器上实机验证回落默认浏览器分支（本机只验证到 Edge 路径与代码分支）。

**换机还要不要改**：不用。窗口逻辑在本仓启动/停止脚本内，profile 放在工程 `data\app-window`（随目录搬迁、已被 `.gitignore` 排除）；无新增依赖或配置项。

**回滚**：上述 `*.bak-20270102-appwin` 备份文件（含 `tools/start-tela.ps1`、`tools/stop-tela.ps1`、文档、版本与 `web/index.html`）。

## v1.0.33 · 2027-01-02 · 模型下载补魔搭国内源、修 LightX2V LoRA 404，下载器支持断线续传重试

**现象**：用户反馈模型体检里下载 LightX2V 8 步文生/首尾帧 LoRA 报 `HTTP Error 404: Not Found`（hf-mirror）；另一批超分权重即使挂代理也常断线，失败只能整项重新来；要求补国内下载地址并让下载更抗断线。

**根因**：
- `app/data/model_stack.json` 的 `lora_lightx2v_fl2va_8step` 文件名/路径写成 `minimax_h3_fl2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors`，上游 HF 与 ModelScope 实际文件名不带 `768p`，导致 404。
- 44 个模型条目中原仅 13 件带 `魔搭` 源；且本机 `data/model_sources.json` 是旧种子生成的，把 hf-mirror 排在前面，只在注册表补 `魔搭` 不改排序仍会走 HF。
- `app/downloader.py` 的 `probe()` 只用 HEAD 探活；ModelScope `/resolve/` 的 HEAD 返回 `200` 但 `Content-Length: 0`，被误判成单连接，`_download_segment(..., end=-1)` 里 `want = end - start + 1 = 0`，`have >= want` 直接 return，一个字节都没下；此外失败即换下一条线路，没有同线路自动重试与整段完整性校验。

**改法**：
- `app/data/model_stack.json`：修正 `lora_lightx2v_fl2va_8step` 文件与路径为 `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors`，旧 768p 名保留为别名；补齐 17 个官方 ModelScope 同仓库同路径 `魔搭` 源，目前 44 件中 30 件有国内源（其余 14 件多为 sfumato-ai 量化/实验件，继续走 hf-mirror）。
- `app/modelcatalog.py`：`_registry_rows()` 固定排序为「ModelScope 国内源 → 手工登记 `data/model_sources.json` → HF-Mirror 兜底」，不让旧种子文件把 hf-mirror 排前。
- `app/downloader.py`：`probe()` 在 HEAD 成功但长度 0 时再用 1 字节 Range GET 兜底（ModelScope 返回 206 + `Content-Range` 总长 + `accept-ranges: bytes`）；修复 `end=-1` 单流分支 `want=0` 直接返回的 bug；`_download_segment()` 支持 206/200，逐段校验实际字节不足抛「连接提前断开」；`fetch()` 每条线路最多自动重试 `RETRIES=3` 次（退避 1/2/4 秒），保留 `.seg` 分片断点续传；拼接前核对每段满额；完整性校验（总长/sha256/safetensors 头）失败清残片换下一条线路，取消仍保留已下载进度。
- 前端 `web/index.html`：`#mgrProgWrap` 增加 `#mgrProgHint`（i18n `check.dl_domestic_hint`，中英文同步），进度区提示「权重优先走魔搭国内直连，无需挂代理；下载中断会自动续传重试。若开了全局代理反而断线，可先关代理再下。」
- 版本三处联动 `1.0.33` + 共享静态资源 `?v=1.0.33`；README 当前源码版本与里程碑同步。备份 `*.bak-20270102-dlsrc`（`app/data/model_stack.json`、`app/modelcatalog.py`、`app/downloader.py`、`app/settings.py`、`pyproject.toml`、`web/index.html`、`CHANGELOG.md`、`README.md`）。

**验证**：
- `pytest tests/unit -q`：708 passed；新增 `tests/unit/test_downloader_domestic.py` 3 项通过（目录魔搭优先、HEAD 长度 0 Range 探活、断线后自动续传重试并校验内容）。
- 内联 `<script>` 9 段 `node --check` 全部 OK；`model_stack.json` JSON 解析 OK。
- 实测 ModelScope 直链 `https://modelscope.cn/models/Comfy-Org/RelayVSR/resolve/master/vae/relayvsr_flash_vae_x2_fp32.safetensors` 下载 127,759,464 字节，8.3 秒完成，`ok=True, verified=True`；ModelScope HEAD 返回 200 且 content-length=0、Range GET 返回 206 且总长 `1956193000`（LightX2V 文件）已实测。
- 重启（`tools\stop-tela.ps1` → `tools\start-tela.ps1 -NoOpen`，停前 `/api/task` running=false）后 `/api/status` 与 `/api/version-info` 本地版本均为 `1.0.33`。
- `check-parity.ps1`：共享静态 4 项 PASS；退出码 2 为 Tela 专有差异（本轮新增 `mgrProgHint`，以及此前已存在的 Tela 侧新增控件 `mgrProgActions`/`mgrProgFailed`/`mgrProgRetry`、`mm3More`/`cfgUpdateBar*`/`cfgEngBar*` 与 Tela 弹窗结构顺序差），不反向搬。
- **未验证**：未做 1.9GB LightX2V 全量真实下载与长时间代理断线浸泡；未逐一全量下载 30 个魔搭条目（已逐条核对 ModelScope 仓库文件清单与 HF 文件大小一致）。

**换机还要不要改**：不用。国内源写在仓库 `app/data/model_stack.json` 与 catalog 排序逻辑内，不依赖本机 `data/model_sources.json`；下载器与 UI 提示均为本仓代码，无新增配置项或依赖。

**回滚**：`app/data/model_stack.json.bak-20270102-dlsrc`、`app/modelcatalog.py.bak-20270102-dlsrc`、`app/downloader.py.bak-20270102-dlsrc`、`app/settings.py.bak-20270102-dlsrc`、`pyproject.toml.bak-20270102-dlsrc`、`web/index.html.bak-20270102-dlsrc`、`CHANGELOG.md.bak-20270102-dlsrc`、`README.md.bak-20270102-dlsrc`。

## v1.0.32 · 2027-01-02 · 设置「版本与更新」增加下载/写入进度条，并明确提示在线更新需先挂代理

**现象**：用户要求工具里的「版本与更新」也加进度条，并且要提醒用户在线更新必须能访问 GitHub、国内网络得先挂代理——此前点「立即更新」或「更新引擎」后只有一行文字，下载与写入阶段缺少进度条；失败时也看不出是网络连不上 GitHub。

**根因**：`app/updater.py` 的 `_http_get()` 只做一次性 `resp.read()`，没有下载回调；`STATE` 里只有 `stage/done/total`，没有单位字段，下载阶段拿不到字节进度；前端工具更新与引擎更新只有文字，没有进度条组件，提示文案也未说明需访问 GitHub/挂代理。

**改法**：
- 后端 `app/updater.py`：`STATE` 增加 `unit`，`_say()` 支持传入 `unit`；`_http_get(..., progress=None)` 传 `progress` 时按 1 MiB 分块读取并回报累计字节数与 `Content-Length`（未知为 0），未传时保持原单次读取路径；`_work()` 下载压缩包时传 `on_download`（有总长写 `done/total/unit=bytes`，无总长在 stage 里写已下载 MB），`_apply()` 写入文件按 `unit=files` 报第几件，写完后补「收尾：核对版本信息」阶段；`install_local()` / `start()` 初始化 `STATE` 时重置 `unit`。
- 前端 `web/index.html`：工具更新块与引擎更新块各新增 `.upd-hint` 提示框（`upd.proxy_hint` / `eng.proxy_hint`，中英文同步）与 `.upd-prog` 进度条（`cfgUpdateBarWrap` / `cfgUpdateBar`、`cfgEngBarWrap` / `cfgEngBar`，支持确定进度与不确定滑动条）；新增 `paintUpdBar()` 与 `updProgressText()`；工具「检查更新 / 立即更新 / 从本地包安装」、引擎「检查更新引擎 / 更新引擎」都接进度轮询（本地包安装并发轮询 `/api/update/status` 驱动写入进度）；确认框、超时与启动失败提示都补「先挂代理（如 PigHoush Fly）」提醒；`upd.timeout` 中英文同步明确挂代理或改用本地包。
- 版本三处联动 `1.0.32`（`app/settings.py`、`pyproject.toml`、`web/index.html` 的 `appVerTag` 与共享静态资源 `?v=1.0.32`）；README 当前源码版本与里程碑同步到 `1.0.32`。新增 `tests/unit/test_updater.py` 两项流式进度测试（有/无 Content-Length）。
- 备份：`*.bak-20270102-updprog`（`app/updater.py`、`web/index.html`、`app/settings.py`、`pyproject.toml`、`CHANGELOG.md`、`README.md`）。

**验证**：
- `pytest tests/unit -q`：704 passed（新增 2 项流式进度测试；`pytest tests/unit/test_updater.py` 37 passed）。
- 内联 `<script>` 9 段经 `node --check` 语法通过。
- 重启（`tools\start-tela.ps1 -NoOpen`）后 `GET /api/version-info` 本地与前端版本均为 `1.0.32`，`GET /api/update/status` 返回新增 `unit` 字段；无头 Edge 1600×1000 打开设置实测：工具在线更新显示「下载仓库压缩包 · 70.0 / 100.0 MB · 70%」与 70% 蓝条、引擎更新显示「下载引擎压缩包 35%」与 35% 蓝条，两处代理提示框正常显示；无总长状态显示滑动不确定条与已下载 MB。截图 `_preview/check-upd-progress.png`、`_preview/check-upd-indet.png`。
- 验证完成后已用 `tools\stop-tela.ps1` 停服务（无运行任务）。
- **未验证**：未发起真实 GitHub 在线下载/引擎更新（避免覆盖当前源码）；验证覆盖单测、状态接口、JS 语法与无头 UI 状态注入，未验证真实大包下载的进度条连续性与代理切换行为。

**换机还要不要改**：不用。进度条与提示均为本仓前后端代码，无新增配置项或依赖；`unit` 字段只是状态接口新增可选项，旧前端忽略、新前端兼容旧后端缺省值。

**回滚**：`app/updater.py.bak-20270102-updprog`、`web/index.html.bak-20270102-updprog`、`app/settings.py.bak-20270102-updprog`、`pyproject.toml.bak-20270102-updprog`、`CHANGELOG.md.bak-20270102-updprog`、`README.md.bak-20270102-updprog`。

## v1.0.31 · 2027-01-02 · 体检「全部可下载模型」支持勾选批量下载、失败项重试，并修取消态误报

**现象**：用户反馈刚下两套超分权重（含单文件模型）时，多模型只能一个个点、第二个下载被单任务锁拒绝，中途失败只能整批重来；原话「好像是不是不支持多个一起下载然后。失败了只能重新来？」。另外下载被用户取消后，顶部进度区仍会报「全部完成」。

**根因**：`web/index.html` 的 `mmPaintMore()` 只渲染单行下载按钮且 `downloadSingleModel()` 逐条 POST `/api/download-models`；`app/envfix.py` 的 `start_download()` 只保留一个 `STATE` 任务，运行中直接拒绝第二个，也没有失败项清单；`cancel()` 在空闲时也会置 `cancel=True`；`fetch_many()` 提前返回后任务走到收尾分支被统一当作成功，导致取消态仍显示完成。`app/downloader.py` 的 `fetch_many()` 失败记录只有 `name/error`，不带 `id/target`，前端无法按失败项重试。

**改法**：
- 前端 `web/index.html`：`mmPaintMore()` 每行加勾选框，工具栏加「全选 / 全不选」「已选 N 项 · X GB」「下载所选（N）」；新增 `mmMoreSel` / `mmMoreToggle` / `mmMoreToggleAll` / `downloadSelectedModels()`，一次提交选中的 `model_ids`，后端按数组串行下载、不并行；运行中批量、单行、用途下载按钮统一置灰并提示「当前批次下完再操作」。
- 失败与取消：进度区 `#mgrProgTxt` 下新增 `#mgrProgActions`（`#mgrProgFailed` 未下成清单 + `#mgrProgRetry`「重试失败项」）；`mmRetryFailed()` 只把失败项的 `id` 重新 POST，已完成的跳过、半截文件继续断点续传；新增 `mmTaskBusy()` / `mmStartTaskPlaceholder()`，各下载入口启动任务立即进入忙碌态；`mmPaintTask()` 取消态标题改「下载已取消」并隐藏失败操作区。
- 后端：`app/envfix.py` 的 `STATE` 增加 `failed`，`status()` 返回副本；`cancel()` 仅任务运行中才置取消标志；`start_download()` 重置 `failed`，收尾先判 `STATE.cancel` 写「已取消」并清空 `error`，有失败项时保存 `failed` 并抛「N 项没下成，首个…」；`app/downloader.py` 的 `fetch_many()` 失败记录补 `id` 与 `target`，异常后继续后面的文件；`app/api/extras_api.py` 的 `/api/download-models` 对 `model_ids` 保序去重。
- 版本三处联动 `1.0.31`；备份为 `*.bak-20270102-batchdl`。新增 `tests/unit/test_batch_download_retry.py`（7 项：前端钩子、批量去重、失败保留 id 继续后续、空闲 cancel 不置位、status 返回副本、start_download 保存失败、取消不报全部完成）。

**验证**：
- `pytest tests/unit -q`：702 passed in 4.75s。
- 重启（`tools\stop-tela.ps1` → `tools\start-tela.ps1 -NoOpen`，重启前确认无运行任务）后 `GET /api/status` 版本 `1.0.31`，`GET /api/env/task/status` 带 `failed: []`、`cancel: false`。
- 无头 Edge 实拍 1440×1000：展开列表 22 件可下载，勾选前两件显示「已选 2 项 · 40.2 GB」与「下载所选（2）」，全选从 22 切到 0；运行态批量/单行/用途下载按钮全部 disabled 且 `title=当前批次下完再操作`；注入失败态顶部显示「下载出错」、失败名单和可用的「重试失败项」；注入取消态显示「下载已取消」并隐藏失败操作区。截图 `_preview/check-batch-download.png`、`_preview/check-batch-retry.png`。
- `check-parity.ps1`：共享静态 4 项 PASS；退出码 2 为 Tela 专有（新增 `mgrProgActions`/`mgrProgFailed`/`mgrProgRetry`、`mm3-more-files`/`mm3-more-tools`/`mm-prog-actions` 等，Director 无此批量下载能力）及 Tela 侧弹窗结构顺序差，不反向搬。
- **未验证**：未发起真实大文件/多模型网络下载；本次验证覆盖接口、单测、状态注入与无头 UI，未验证真实网络失败重试与长时下载。

**换机还要不要改**：不用。后端 `failed` 字段与前端批量/重试均为本仓代码；没有新增配置项或依赖。旧客户端读到新状态只多一个未知字段；新前端连旧后端时不会出现失败重试按钮（因无 `failed`），重启即生效。

**回滚**：`web/index.html.bak-20270102-batchdl`、`app/envfix.py.bak-20270102-batchdl`、`app/downloader.py.bak-20270102-batchdl`、`app/api/extras_api.py.bak-20270102-batchdl`、`app/settings.py.bak-20270102-batchdl`、`pyproject.toml.bak-20270102-batchdl`、`CHANGELOG.md.bak-20270102-batchdl`；或 `git revert` 本次提交 / 回到 v1.0.30。

## v1.0.30 · 2027-01-01 · 体检下载进度条固定到弹窗顶部，滚动看列表也始终可见

**现象**：用户反馈「体检里面下载模型没有进度条」。在体检弹窗的「全部可下载模型」列表点「下载」确认后，只弹一条 toast，界面上看不到进度条；展开长列表并往下翻时尤其明显。

**根因**：进度块 `#mgrProgWrap` 虽然存在且 `/api/env/task/status` 也在正常回传 `bytes / total_bytes / item`，但它写在 `#mmMdlPane` 的 `.mm3-body` 滚动容器最底部（工具区之后）。体检首屏和展开后的 25 条模型列表都把进度块推到可视区之外，`mmPaintTask()` 即使把 `hidden` 摘掉，用户也看不到；toast 还写着「进度看弹窗底部」，与实际位置对不上。

**改法**：把 `#mgrProgWrap` 从 `.mm3-body` 内移到 `.mm3-hd` 与 `.mm3-body` 之间的固定区域（父级是 `display:flex; flex-direction:column` 的 `.modal.mm-sheet`，加 `flex: 0 0 auto`，不受滚动影响；切到「环境」页签也保留进度）；CSS 边距调整为 `margin: 10px 20px 0`；两处下载提示文案改为「进度看体检弹窗顶部」；`mmTaskPct()` 在任务已结束且无 error/cancel 时固定返回 100%，避免断点续传时已存在字节不计入 `bytes` 导致进度条完成后停在半截。新增 `tests/unit/test_check_download_progress.py` 锁住进度条位于弹窗头部与滚动区之间且唯一。版本三处联动升到 `1.0.30`。

**校验**：`pytest tests/unit -q` 全绿（新增 1 项）；无头 Edge 实拍 RTX 4080 SUPER：打开体检 → 展开「全部可下载模型」→ `.mm3-body.scrollTop=680`，注入下载中状态（`42 MB / 129 MB`），`#mgrProgWrap` 位于 modal 内 `top=143 / bottom=223`，`visible=true`，标题「下载中」，文本 `[1/1] RelayVSR x4 Flash VAE (FP32) · 43 MB / 132 MB（0/1 个文件）`，进度条宽度 `32.6%`；`mmTaskPct(finished)` 返回 `100`。截图 `_preview/check-dl-progress.png`。未发起真实大文件下载（只验证界面与状态映射，未改下载器与 `/api/env/task/status`）。

**换机还要不要改**：不用。进度条位置与 CSS 在 `web/index.html` 内，下载状态接口与后端未改。

**回滚**：`web\index.html.bak-20270101-dlprogress`、`app\settings.py.bak-20270101-dlprogress`、`pyproject.toml.bak-20270101-dlprogress`、`CHANGELOG.md.bak-20270101-dlprogress`；或 `git revert` 本次提交 / 回到 v1.0.29。

## v1.0.29 · 2027-01-01 · 链式输出默认自动：续接链走 latent，首帧条件链保持 mp4

**现象**：生成历史里的长视频越跑越脏（#23）。素材组链式输出默认是 mp4 直连，每段 `--extend <上一段.mp4>` 回填要经过 H.264 解码 → VAE 编码/解码，17 段链会累积色度、纹理和压暗；真正能去掉编码往返的 latent 中转开关在 `web/static/groups.html` 里默认关闭，只有手动切换过才会生效。

**根因**：`tela.latentChain` 没有保存值时 `latentOn=false`。不能简单把默认改成 latent：素材组默认模式是「首帧条件」，而 latent 链规划硬性要求第 2 组起全部是 `extend`，否则会直接报错；同时 `web/index.html` 两个 `/api/groups/run` 调用把 `latent_chain` 用 `!!` 压成布尔值，无法表达「自动」。

**处理**：新增 `latent_chain="auto"`：`carry=first` 且第 2 组起全部是续接原片时走 latent，否则回退 mp4。`groups.html` 在 localStorage 无设置时发送 `auto`；旧值 `'1'` 迁移为自动，显式 `'0'` 仍强制 mp4。按钮改为「链式输出：自动」/「mp4 直连」，提示和 toast 同步说明。`index.html` 原样透传 `latent_chain`；子页内容戳更新；版本三处联动升到 1.0.29。新增 `tests/unit/test_chain_latent.py` 覆盖 auto 判定与规划。模型侧亮度/色度趋势继承不在本次修复范围，仍由上游 issue #508 跟踪。

**校验**：`pytest tests/unit -q` 全过（新增 2 项）；`groups.html` 与 `index.html` 的内联脚本 `node --check` 通过。未跑完整 GPU 链；本次只改 latent/mp4 的选择与规划路径，未改采样或编码参数，因此没有新增画面质量结论。

**换机还要不要改**：不用。只改应用代码和浏览器 localStorage 的默认行为；没有保存值的机器自动选择，显式保存过 `'0'` 的机器仍走 mp4。模型权重与缓存无需重下。

**回滚**：`git revert` 本次提交，或回到 v1.0.28；localStorage 里显式保存的 `'0'`/`'1'` 兼容旧行为。

## v1.0.28 · 2027-01-01 · 体检改为「全部可下载模型」：不按显卡隐藏，借鉴 panxxpan 补齐 12 件

**现象**：v1.0.27 把体检的「更多可下载模型」按当前精度档过滤（非 50 系直接不列 NVFP4），用户明确纠正：「因为本来就支持 304050 系的，那就所有模型可以下载的都可以列出来。然后具体匹配显卡再显示对吧？看一下 GitHub，panxxpan 他的下载模型有哪些，我们可以借鉴一下。」

**根因**：
1. `web/index.html` 的 `mmOtherDownloadable(f)` 把当前显卡不支持的精度直接排除，且用 `used` 排除了当前用途/核心里的缺件，导致可下载清单既漏核心件又漏 NVFP4；显卡匹配被当成了隐藏条件，而不是展示标签。
2. `app/data/model_stack.json` 只有 32 件；对照 GitHub `panxxpan/Tela-H3-Studio` 的 `studio/catalog/definitions.py`（44 件目录），差 12 件。且 `app/modelcatalog.py` 的 `SLOT_DIRS` 只扫 `diffusion_models / text_encoders / vae / loras`，`vae_approx`、`latent_upscale_models`、`model_patches` 三个目录里的文件即使本机已有也扫不出来；`_role_of()` 忽略条目自带的 `role`，会把新类型猜成 `fl2va`。

**改法**：
- 前端 `mmOtherDownloadable()` 改为目录表里所有 `!extra && !installed && download_url` 的缺件全列（含当前用途/核心里的缺件），不再按精度/显卡过滤；新增 `mmGpuCompat(f, r)` 按当前显卡标「适配当前显卡 / 需 50 系 / 全卡通用」（NVFP4 按本机应用口径仅 50 系；INT4/INT8 标当前卡适配；LoRA/VAE/超分/附加件标全卡通用），并兼容优先 → 全卡通用 → 不适用排序。`#mm3More` 标题改为「全部可下载模型」，补 4 个中英文案标签。
- `app/data/model_stack.json` 参照 panxxpan 的 44 件目录补齐 12 件：`taeh3_preview_int8`、`dit_fasth3_omni_int8`、`lora_reframe_h3_v1`、`lora_anyflow2_ref2va_4step`、`lora_anyflow2_t2va_4step`、`relayvsr_x4_dit`、`relayvsr_x4_vae`、`latent_upscaler_3d_conv`、`latent_upscaler_lms_v01`、`latent_upscaler_taomate_refvsr`、`lora_taomate_refvsr_adapter`、`controlnet_union_v2_int8`；每条均带 HF / 魔搭源。12 条在线直链 HEAD 全部 200。
- `app/modelcatalog.py`：`SLOT_DIRS` 增补 `model_patches`、`latent_upscale_models`、`vae_approx`，`KIND_BY_CATEGORY` 补「ControlNet / 潜空间放大器 / 预览解码器」；`_role_of()` 优先返回条目声明的 `role`；`_registry_rows()` 优先使用条目声明的 `precision`（修掉 `lora_taomate_refvsr_adapter` / `latent_upscaler_lms_v01` 被推断成 auto 的毛病）。
- 版本三处联动升到 `1.0.28`（`app/settings.py`、`pyproject.toml`、`web/index.html` 的 `appVerTag` 与 3 个共享静态资源 `?v=`）；新增 `tests/unit/test_catalog_panxxpan.py` 锁住 12 件存在/唯一 id/有下载源、三个新槽位能扫到、显式 role 不被覆盖。

**验证**：
- `pytest tests/unit -q` 全绿（含新增 3 项）。
- 重启后 `/api/status`：`version=1.0.28`；目录表 44 件、已装 19、缺 25（25 件全部有下载源）；其中本机原本已放着的 `taeh3_decoder_int8.safetensors`、`minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors`、`anyflow2_h3_ref2va_33b_4step_bf16.safetensors` 3 件因新槽位/别名被正确识别为已装。
- 无头 Edge 实拍（RTX 4080 SUPER 32G / sm_89）：折叠条显示「全部可下载模型 · 25 件 · 198.8G · 展开」；展开 25 行、25 个下载按钮；排序为 9 件「适配当前显卡」（INT8/INT4）→ 10 件「全卡通用」→ 6 件「需 50 系」（NVFP4），无过滤隐藏。截图 `_preview/check-all-models-bar.png`、`_preview/check-all-models-list.png`。
- 12 条借鉴模型源 HEAD 实测全 200；`check-parity.ps1`：共享静态资源 4 项 PASS、顺序错位 0；退出码 2 的剩余差异为 Tela 专有 `vidStepCacheGuard` / `mm3More` / `brand-stack` / `brand-tagline` / `mm3-cmp` / `mm3-fprec`，未改动 Director。
- `push-tagged.ps1 -DryRun` 提交后复跑通过：领先 2 个提交，计划打 `v1.0.28` tag（尚未推送）。

**回滚**：`app\data\model_stack.json.bak-20270101-panxxpan-models`、`app\modelcatalog.py.bak-20270101-panxxpan-models`、`web\index.html.bak-20270101-panxxpan-models`、`app\settings.py.bak-20270101-panxxpan-models`、`pyproject.toml.bak-20270101-panxxpan-models`、`CHANGELOG.md.bak-20270101-panxxpan-models`；或回到本地提交 `4ae11a2`（v1.0.27）。

## v1.0.27 · 2027-01-01 · 体检里多出「更多可下载模型」：目录表内不在当前用途的缺件也能按件下

**现象**：用户说「tela 的体检里面，目前可选下载的模型有点少，看看匹配多一点」。模型体检弹窗的「用途」分组只列当前精度档 6 个用途包需要的 12 个文件 id；默认只勾「人物替换 & 多参」且已齐时，整页一个「下载」按钮都看不到；目录表 32 条里另有 16 条缺件、其中 16 条已配源，却没有任何入口能下。同时在线源匹配只拿主文件名查 `model_sources.json`，用户按别名登记源时会被判成「无源」。

**根因**：
1. `app/modelcatalog.py` 的 `_registry_rows()` 只用 `names[0]`（主文件名）查 `src_idx`，`alt_filenames` 完全没参与；`_extra_rows()` 同样只按 `name` 查，别名对应的在线源永远匹配不上。
2. `web/index.html` 的 `mmPaintPacks()` 只按 `f.packs` 的 `ids` 渲染文件，`mmFacts()` 里其余 `table` 缺件没有展示入口；底部「下载所选用途」也只汇总 `mmWantIds()`，用户不勾新用途就没有可下项。

**改法**：
- `app/modelcatalog.py`：新增 `_match_source(names, src_idx)`，按主文件名 → `alt_filenames` 顺序大小写不敏感匹配；`_registry_rows()` 与 `_extra_rows()` 都改走它，命中任一名即带出 `url` / `mirrors`。
- `web/index.html`：模型页签在用途表上方新增可折叠区块 `#mm3More`，标题实时给「更多可下载模型 · N 件 · X G · 展开」；`mmOtherDownloadable(f)` 取目录表内 `!installed && download_url`、且不属于当前精度档 6 个用途包或核心 5 件的条目，并按当前 `prec` 选项过滤掉本机不支持的精度的（非 50 系不列 NVFP4）；展开后每行复用 `.mm3-frow` 与既有 `downloadSingleModel(id)`（走 `/api/download-models`，带 confirm）。折叠态默认，沿用 `mm3Open` 持久化；中英文案补 `check.more_dl` / `check.more_dl_note`。
- 版本三处联动升到 `1.0.27`（`app/settings.py`、`pyproject.toml`、`web/index.html` 的 `appVerTag` 与 `?v=`）；新增 `tests/unit/test_catalog_source_alias.py` 锁别名匹配。

**验证**：
- `pytest tests/unit -q` 全绿；新增 3 项别名匹配单测通过。
- 无头 Edge 实拍体检弹窗：折叠态显示「更多可下载模型 · 5 件 · 55.4G · 展开」，展开后 5 行均带「下载」按钮（Viggle Remake edit int4 / swap int8 / edit int8、Pika Flex fl2va LoRA、CodecOPSD）；截图存 `_preview/check-more-bar.png`、`_preview/check-more-dl.png`。本机默认 INT4 档：原用途包缺 5 件 + 新增清单 5 件 = 10 件可下（改前只能看到用途包内 5 件）；NVFP4 6 条按当前显卡过滤，不误导。
- `check-parity.ps1`：3 份共享静态资源与 `pig.js` 全部一致；退出码 2 的 id 差异为既有 `vidStepCacheGuard` / `brand-stack` / `brand-tagline` 及本次新增 `mm3More`，均属 Tela 专有业务，未改动 Director。

**回滚**：`app\modelcatalog.py.bak-20270101-moremodels`、`web\index.html.bak-20270101-moremodels`、`app\settings.py.bak-20270101-moremodels`、`pyproject.toml.bak-20270101-moremodels`、`CHANGELOG.md.bak-20270101-moremodels`；或回到 tag `v1.0.26`。

## v1.0.26 · 2027-01-01 · 引擎升到 0.6.3，并加「跳步保护」开关：tea/taylor 不再把采样器历史顶错位

**现象**：用户说「tela 引擎更新了，你看一下」，核实上游发布 v0.6.3 后要求「升级，帮我加开关，我不想受到影响」。升级走面板链路完成（`0.6.1 → 0.6.3`，24 文件、11 项备份）；问题是 0.6.3 的 H3 跳步在短跑上会把结果做坏，而这一版没有开关能回避。

**根因**：`native/src/models/h3/dit_sampler.cpp` 的 `run_cached_step` 在 0.6.3 里多了一行 `if (step + 1 < steps) hist.push(b.denoised, b.latents.floats, stream);` —— 跳过的步也把外推出的 denoised 推进了 `StepHistory`，此后 `hist.d1(step)` / `hist.d2(step)` 的导数取样整体错位一位。0.6.1 没有这一行；删掉它的是 upstream/main 的 #679，尚未发版。跳步位本身（`should_skip_step`）两版逐字相同，所以症状不是「跳得更多」，而是「跳过之后的结果不可信」。

**改法**：
- `app/jobkit/plan.py`：新增 `STEP_CACHE_SKIP_FAMILY`（`tea` / `taylor` / `reuse+tea` / `reuse+taylor`；`reuse` 只复用块不跳步，不含）与 `_engine_ver()`（读 `tela.exe --version`，缓存 60s）、`_step_cache_fixed()`（≥0.6.4 视为已修）、`_step_cache_guard_on()`。在既有 step_cache 归一/降级段末尾加一道闸门：开关 on 且引擎未修时把这四档降级成 `off`，并出 `W_STEP_CACHE_GUARD` 说明原因。
- `app/jobkit/uiadapter.py`：`to_request` 按字段重建请求，原本会把新字段丢掉（实测 `guard=off` 仍被降级），补一行透传 `step_cache_guard`（默认 on）。
- `web/index.html`：步间缓存下拉下加「跳步保护」勾选框 `#vidStepCacheGuard`（默认勾选），配 `vidGuardValue()` / `vidGuardSet()` / `vidGuardChanged()`，接到参数收集、提交、存档回填、预设应用四处。

**验证**：`/api/preview-cmd` 实测（8 步 + tea）：不传 / 传 `on` → `effective.step_cache=off`、命令里无 `--step-cache`、带 1 条 `W_STEP_CACHE_GUARD`；传 `off` → `effective.step_cache=tea`、命令真下发 `--step-cache tea`、无提示。旁档：`reuse` 与 `liteca` 原样下发（未误伤），`reuse+tea` 正确降级。两个实例按成对脚本重启并复核版本一致。引擎到 0.6.4 后闸门自动放行。

**回滚**：`app\jobkit\plan.py.bak-20270101_0105-stepsguard`、`app\jobkit\uiadapter.py.bak-20270101_0105-stepsguard`、`web\index.html.bak-20270101_0105-stepsguard`；引擎侧从 `engine\backup-0.6.1-20270101\` 整份覆盖回 0.6.1。

## v1.0.25 · 2027-01-01 · 顶栏品牌区两行：副标题常驻，版本胶囊与显卡芯片同中线

**现象**：用户要求「在 PigHoush Tela 品牌下方写一个简短简介」，从四条候选里选了「本地 AI 影像工作台」。加完后用户连提两次：先说「版本号上下居中一点」，再纠正「不是，就按照右边显卡那个型号对齐就好，你现在偏上了」。也就是说，胶囊内部只是一个次要瑕疵，真正的问题是整条品牌行被副标题抬高了。

**根因**（两处，都在排版高度上）：
1. `.top-l` 是 `align-items:center` 的 flex 容器，自身高度由最高的子元素决定。副标题走流内时 `.brand-block` 合计 22.5（主名 15×1.5）+ 1（gap）+ 12.1（副标题 10.5×1.15）≈ 35.6px，超过右侧 `.gpu-chip` 的 30px，于是 `.top-l` 高 35.6px、在 56px 顶栏内居中到 10.2–45.8；主名行被 `justify-content:center` 顶到最上面，中心落在 21.45px，而 `.gpu-chip` 在这 35.6px 里居中、中心在 28px —— 差 6.5px，正是用户看到的「偏上」。
2. `.ver-tag` 原本只有 `padding:1px 7px`，没有自己的 `line-height`，继承 `body` 的 1.5 → 11px 等宽字落进 16.5px 行框，等宽字体的 ascent 大于 Inter，视觉上再往上偏一点。

**改法**：
- 新增 `.brand-stack`（`position:relative` + 竖向 flex，只装主名行）与 `.brand-tagline`（`position:absolute; top:100%; left:0; margin-top:1px`，**不参与 flex 高度**）。副标题挂出布局流后 `.brand-stack` 高度回到 22.5px，`.top-l` 改由 `.gpu-chip` 的 30px 决定，主名行中心 = 13 + 3.75 + 11.25 = 28px，与芯片中线重合；副标题落在 40–52px，仍在 56px 顶栏内不被裁。
- `.ver-tag` 改定高：`display:inline-block; box-sizing:border-box; height:19px; line-height:17px; padding:0 7px`，行框撑满内容区，不再靠 margin / 相对位移手调。
- 类名口径：基座的 `.brand-sub` 指「主名后的灰色后缀词」（如 `PigHoush` + `Studio` 同一行），本工具原本没有这个类。为避免与基座语义冲突、也为了让两边能互相搬运，副标题另起名 `.brand-tagline`。

**验证**：Tela 真实页面在 Edge `--headless=new` 下起不来 —— 三次尝试（裸跑 / `--virtual-time-budget=6000` / 后台等 75–90s）全部卡在首屏同步等显卡与内存检测接口，`load` 事件不触发，出不了图。改用最小复现页：把顶栏真实 CSS 逐条抄进约 60 行静态 HTML，`:root` 取近似色值并注明「只验几何不验配色」，`--window-size=880,150 --virtual-time-budget=1500`，再用 `System.Drawing` 裁切 + 2x NearestNeighbor 放大比对。结果：改前版本胶囊顶明显高于芯片中线（约 6px），改后两行中线齐平、胶囊内部上下均匀。基座侧用 1100×150 截图 + 3x 放大复核，同样齐平。

**回滚**：`web\index.html.bak-20261231_2359-brandsub`（加副标题之前的原版）；或回到 tag `v1.0.24`。

## v1.0.24 · 2026-12-31 · AI 拆词真正切开了：一窗一段、逐窗预算、每窗正文不再重复

**现象**：`1.0.23` 把窗数和 `grid` 修对之后，第一次在浏览器里真点「AI 拆」就露了底——4 个窗**字数完全一样**（都显示 `93 / 43 字·词`）、卡片正文也**一模一样的开头**（都是「雨夜，便利店门口的霓虹…」），四张卡像把全文复制了四份。同时预算被放大：每窗实际独占 3.33 秒，却按整窗 8.63 秒给了 43 字预算，本该「超预算」的窗标成了「预算内」。

**根因**（三处，都在「切分」这件事上）：
1. `split_prompt()` 在降级路径（没 key / 没传 `use_llm` / 模型失败）把 **整段原文**塞给每一窗（`bodies.append(prompt)`），所以每窗的 `words` 都是全文词数、`summary` 都是全文开头 40 字。
2. `_llm_body()` 每次调用都收到**全文**，只说「这是第 N 段」。模型看不到「哪部分属于第 N 段」，自然把全文复述一遍，于是 AI 路径出来的也是四份全文。
3. 预算口径与页面本地拆法不一致：页面 `split()` 用 `ownDur`（独占时长）算 `budget = ownDur × wps`，而 `aiSplit()` 传的 `words_per_beat = wps × wf/fps` 用的是**整窗**时长。窗 207 帧 / 重叠 127 帧时两者差 2.6 倍。另外 `over_budget` 阈值后端写 `> 预算`、页面本地写 `> 预算 × 1.05`，`under_budget` 后端 `× 0.75`、页面 `× 0.6`，两套口径并存。

**改法**：
- 新增 `_slice_by_windows()`：把原文切成一窗一段。`||` 段数正好等于窗数时直接一段一窗（最常见、无损）；段数多于窗数时按字数均衡合并；少于窗数时按句子铺开；句子还不够就由 `_char_split()` 按字符均分且切点尽量落在句末标点后。这样降级路径每窗拿到的都是**属于自己那一段**。
- `split_prompt()` 先切分再派活：`chunks = _slice_by_windows(prompt, total)`，模型与降级路径都吃 `chunks[i]`，不再出现「四份全文」。
- `_llm_body()` 的提问改成「只重写下面这一段原文，别的段一个字都不要写进来」并附该窗片段，模型有了明确边界。
- 逐窗预算：新增入参 `words_per_second`。传了就按各窗独占时长算 `budget = round(wps × own_dur)`（第 1 窗独占更长、预算自然更大）；只传 `words_per_beat` 的老调用点仍按整窗预算。每窗在 `beats` 里带上自己的 `budget` 与 `own_seconds`。
- 阈值与页面本地拆法对齐：`over_budget = words > budget × 1.05`、`under_budget = words < budget × 0.6`。
- `beats` 每窗补 `text`（完整正文，便于接口消费者与排查）+ `own_seconds`；`summary` 保留给卡片用。
- 页面 `splitter.html`：`aiSplit()` 增发 `words_per_second`；`renderAi()` 的分母改用每窗自己的 `b.budget`（回退到顶层 `words_per_beat`），并多显示一行「本段演 N s」，让「预算按独占算」这件事在界面上看得见。
- `renderAi()` 在 `degraded` 时不再写「AI 拆完成 · 模型 deepseek-chat」，改成告警样式 +「按原文逐窗切分 · 没配 LLM（接口或密钥为空）」。原因：本机 `data\settings.json` 的 `llm.endpoint` 是空、`api_key` 还是冒烟测试留下的假值 `sk-smoke-not-a-real-key`，`_llm_body()` 第一行 `if not (endpoint and api_key)` 就 return 了，**模型请求从未发出、一分钱没花**——但旧提示让人以为模型真的重写过正文。

**验证**：
- 单元·切片 9 项全过：4 段→4 窗原样且逐段不同、4 段→2 窗按字数合并（58/48 字符）、4 句→6 窗尽量铺满、无标点 100 字→4 窗各 25 字且总量守恒、空文本不炸。
- 单元·`split_prompt` 12 项全过：4 窗、`grid.cover=447/tail=0`、**每窗正文全非空且 4 份互不相同**（32/25/30/17 字符）、**每窗词数互不相同**（29/22/27/15）、窗1 预算 43（独占 8.625 s）、窗2–4 预算 17（独占 3.333 s）、`text` 用 `\n||\n` 连出正好 4 段、`degraded=True`；老入参（只给 `prompt`+`seconds`）仍出窗且有正文；`overlap == 窗长` 归零后出 3 窗不炸。
- 真实浏览器（`http://127.0.0.1:17861/ui/static/splitter.html`，服务实跑）：填 4 段剧情词 →「自动配参」得「4 段 = 4 窗 ✓ 可直接跑」（447 帧 / 窗 207 / 重叠 127 / stride 80）→「算窗」本地规则 4 张卡正常 →「AI 拆」返回 `AI 拆完成 · 模型 deepseek-chat · 4 窗 / 覆盖 447 帧 / 尾裁 0 帧 · 窗 207 / 重叠 127`，卡片区渲染出 4 张。
- `pytest tests` 418 项全绿。

**回滚**：`app/wording.py` 的备份在 `skill-log-bak/tela-wording/wording.py.bak-20261231-210450`，`web/static/splitter.html` 的备份在同目录 `splitter.html.bak-20261231-210450`。或回退到 git 提交 `27e59a3`（`1.0.23`）。

**遗留**：`_char_split()` 在「句子数 < 窗数且无标点」的极端输入下会切在词中间（如 4 句硬要 6 窗，末窗可能出现「第 / 四句 / 。」）。真实使用走「段数 = 窗数」不会触发；要修得引入中文分词，暂不动。

## v1.0.23 · 2026-12-31 · 接通 AI 拆词与看图写词：窗数对齐页面、补 beats/grid、参考图真正送进模型

**现象**：拆词页点「AI 拆词」，结果永远是 **1 个窗**、正文回的还是原文；下方逐窗卡片区一片空白，`planNote` 里「窗 / 覆盖 / 尾裁」全显示 `undefined`。写词页选好参考图再点「AI 写词」，产出的提示词与不选图时一模一样，图完全不起作用。

**根因**（四处，全在契约层）：
1. 页面 `splitter.html` 的 `aiSplit()` 发的是 `raw_text` + `frames` + `window_frames` + `overlap` + `fps` + `words_per_beat`；而 `split_prompt()` 只读 `prompt` + `seconds`。字段名全错位 → 原文恒空、`f_count` 恒 0 → `windows_for(0, wf)` 恒返回 1。
2. `windows_for()` 只按 `frames / window_frames` 算，**完全不看 overlap**；页面 `plan()` 用的是 `stride = wf - wo`。只要重叠不为 0，两边算出的窗数就不一致（页面预览 3 窗、后端只给 2 窗）。
3. 返回体只有 `ok/frames/seconds/windows/degraded/text/checks`，而 `renderAi()` 要读 `beats`（每窗 `i/start/end/safe_start/safe_end/words/over_budget/under_budget/summary`）、`words_per_beat`、`grid`（`count/cover/tail/window_frames/overlap`）、`model`——这些后端一个都没算过。
4. `/api/ai-write-prompt` 的 `simple_ai()` 只读 `prompt/raw_text/user_text` 文本，`images` 与 `other_refs` 收了不用；`_llm_body()` 也只发纯文本 messages。

**改法**：
- `split_prompt()` 改成两套入参都认（`raw_text` 优先、回退 `prompt`；`frames` 优先，没给才用 `seconds` 换算）；窗数改用页面同款公式 `total = 1 + ceil((frames - wf) / (wf - wo))`，`wo >= wf` 时把重叠归零防除零；补算 `cover / tail`。
- 新增 `_word_count()`：中文字按字、英文按词、标点不计。每窗预算取页面传来的 `words_per_beat`，没传则按 26 字/秒估（与页面 `el.wps` 默认一致）；`over_budget = words > 预算`、`under_budget = words < 预算 × 0.75`（对应页面那句「偏薄，建议补 40–60 词」）。
- `beats` 的 `safe_start` 跳过与前一窗重叠的 `wo` 帧、第 1 窗从 0 起，与页面 `ownStartS` 同口径。
- 新增 `_image_contents()`：把页面交上来的本地图片路径转 base64 data URL，最多 4 张、单张限 6 MB，读不到或超大直接跳过（一张坏图不该让整次写词失败）。
- `_llm_body()` 增加可选 `images` 参数：有图时 `user.content` 变成 `[{type:text},{type:image_url}…]` 多模态数组，并在 system 里补一句「人物外形、服装、场景与画风一律以图为准」；无图时仍是纯字符串，老调用点一字不改。
- `simple_ai()` 把 `images` 送进 `_llm_body`；`other_refs` 只是 `<Video 1>`/`<Audio 1>` 占位符（不是路径），拼进**提问**而不拼进返回的 `text`，保证降级时页面拿到的仍是干净原文。

**验证**：
- 单元·拆词 4 组全过：老入参 2 窗、`frames=243` 满足 17k+5；前端入参 3 窗，窗2 起于 `4.667s`、独占区起于 `5.292s`，`grid.cover=351 / tail=111`；`overlap=wf` 自动归零；空入参不炸。
- 单元·看图写词 4 组全过：拦截请求确认 `content` 是 list 且真含 `data:image/png;base64,`、坏图被跳过、无图时仍是 str、system 不误加看图口径。
- 真实 HTTP（服务 `1.0.23` 实跑，全程 `use_llm=false` 绕开真实模型计费）：前端入参 3 窗 + grid 正确；老入参 2 窗；`/api/ai-write-prompt` 与 `/api/polish-prompt` 空 body 均返回 400「提示词为空」；`splitter.html` / `groups.html` 静态页 200。
- `pytest tests` 全绿。
- 另验上一轮：真实 HTTP 往返 `PUT→GET /api/groups`，`mode=extend`、四字段、`seed_mode=increment`、`steps=6` 共 7 项全 PASS（含 `exNoAudio=False` 这个假值），验完已恢复原数据。
- **未验证**：没在页面上真点一次「AI 拆词」（会真实调用 `deepseek-chat` 计费），所以「预算 60 词下模型改写后的实际字数分布」未实测；也没真点「AI 写词」看模型对图的反应。

**回滚**：`app/wording.py` 与 `1.0.22` 同批备份在 `pighoush-family-dev` 外部备份根；本次改动见 git 提交。

## v1.0.22 · 2026-12-31 · 素材组保存丢配置：extend 衔接 / ex* 四字段 / 种子策略，静态缓存戳对齐

**现象**（来源：DeepSeek Harness 只读审查报 6 条，主 Agent 逐条对原文核验后 5 条成立、1 条误报）：
在「素材组」页把某组衔接方式从「接上组 · 首帧条件」切成「续接原片（整段锁画面与音轨）」，或调整扩展帧数／柔性／去音轨／锚点方向、切换种子策略，保存后刷新页面，设置全部回到默认值；`data/groups.json` 里根本查不到 `exFrames` 等四个键。
另一处独立问题：`web/index.html` 引用的 `next-ui.css` / `next-ui.js` 缓存戳停在 `1.0.19`，而 VERSION 已是 `1.0.21` —— 这正是 `tests/unit/test_version.py::test_static_refs_all_carry_cache_busting_version` 一直报的那条，「改了样式看不出变化」就是它。

**根因**：
- `app/store.py` 的 `_group_store()` 是白名单式序列化：只挑 `name/sec/link/mode/carry/fuse/prompt/refs/vids/auds` 这 10 个键写盘，而前端 `groups.html` 的 `docPay()` 一次提交 14 个，多出来的 `exFrames/exSoft/exNoAudio/exAnchor` 全被丢掉。
- 同一函数把 `mode` 写成 `"ref" if ... == "ref" else "first"`，但前端只有 `extend`/`first` 两个选项（`groups.html` 的 `<option value="extend">`），`app/chain.py:383` 也只认 `mode == "extend"`。`"ref"` 是从无消费方的遗留值，结果是 `extend` 被无条件抹成 `first`，链路层永远拿不到续接。
- `_groups_pack()` 顶部同样白名单，只返回 `q/steps/groups/templates/updated`，前端提交并读取的 `seed_mode` 从不返回，重载时 `applyDoc()` 读到空串就退回 `fixed`。
- 缓存戳：`index.html` 两处 `/ui/static/pighoush/next-ui.*?v=1.0.19` 与 VERSION 不同步。

**改法**：
1. `_group_store()` 改为「先整份保留前端提交的字段（`out = dict(raw)`），再覆盖规范化后的已知字段」。白名单式漏字段是根问题，继续往外加键名只会再漏一次，所以改成跟随前端字段。
2. `mode` 判定改为 `"extend" if ... == "extend" else "first"`，与实际值域和 `chain.py` 对齐；`"ref"` 一并废弃（全库已无消费方，现有 `data/groups.json` 5 组均为 `first`，无误伤）。
3. `_groups_pack()` 顶部同样改为「跟随字段 + 覆盖」，并显式规范化 `seed_mode`（只接受 `fixed/increment/random`，其余写空串，前端据此退回旧逻辑）；`steps` 的 `int()` 加 try 兜底，非数字不再抛异常。
4. `index.html` 两处缓存戳改 `?v=1.0.22`，`appVerTag` 与 `settings.py`、`pyproject.toml` 三处同步到 `1.0.22`。

**验证**：
- `py_compile app/store.py` 通过。
- 闭环脚本：按 `docPay()` 结构投 `mode=extend / exFrames=24 / exSoft=true / exNoAudio=true / exAnchor=head / seed_mode=increment`，经 `_groups_pack` 写盘 → `_group_load` 重载，五字段与种子策略全部保住；12 条判据全 PASS（含非法 `mode` 归 `first`、非 dict 返回 None、非法 `seed_mode` 清空、`steps="abc"` 不炸、空 payload 不炸）。
- 旧档兼容：真实 `data/groups.json`（5 组）经新逻辑打包，组数与字段数不变，`seed_mode` 得空串，`mode` 仍在两值域内，PASS。
- 全量 `pytest tests -q` 改动前 531 项通过、1 项失败（即上述缓存戳）；改后复跑见本轮末尾状态。
- 未验证：未在浏览器里做一次真实的「改设置 → 刷新 → 看是否留住」手工回归（本轮 Tela 未启动，改后未起服）。下次开服第一件事建议就验这一条。

**回滚**：
- `app/store.py` 备份在 `skill-log-bak/tela-store/store.py.bak-20261231-180656`
- `data/groups.json` 备份同目录 `groups.json.bak-20261231-180656`
- 其余改动见本次 git 提交。

## 遗留（同轮发现，未修）

- `store.py` 的 `steps` 用 `or 4`、`groups.html` 的 `applyDoc` 用 `Number(d.steps) || 4`，两边一致地把 `0` 当 `4`；若将来要支持「0 = 自动步数」，前后端需同时改。
- `CHANGELOG` 自身顺序有乱：`1.0.21` 条目被追加在 `1.0.20` 大块之后而不是最前面，导致按「首条」判断版本会误以为 1.0.21 没记录（`push-tagged.ps1` 读版本走 `^## vX.Y.Z ·` 全量匹配，不受此影响；人工翻文档时会误判）。

> 前一版留在这里的两条——拆词页 `beats` 缺失、写词参考图不参与——已在 `1.0.23` 修掉，见上。

## 整改（2026-12-31）· 参数区说明常显与注块排版、多参槽位可视化、参数/素材两列对调（1.0.20）

**现象**（用户原话，本轮十条诉求）：「PigHoush Tela 里面的 ⓘ 说明因此部分，都统一显示出来，但是说明内容排版要优化好」「这里也要重新排版」（素材生效范围面板 595×410 截图）「图1这里改成 3：2 方框，这样放横竖构图都可以，就不会看不出图片是什么」「图2，说明排版统一一点」「视频音频都做成可以播放预览，视频也可以做图片方框那个比例……音频有波形图，中间加播放键」「音频框不用那么大，波形可以参考 PigHoush Voice Studio 里面的」「视频参数、采样参数、高清超分菜单与相关参数菜单互换位置」「其他两个tab同理」「窄屏单独处理」。原状：长说明被折成 ⓘ 按钮、默认收起；标签里拆出的括号说明被 `space-between` 甩到卡片右端（404px 宽卡上间距 303px）；「素材生效范围」四字段挤在 `.g3` 三列格里，第 4 个孤儿落行、每条说明压成 5–6 行窄条；多参槽位是 56px 扁条（`v1.0.14` 压扁方案，`object-fit:cover`），竖图/竖屏视频两侧被裁掉看不出拍的是什么；音视频槽只有静态占位，没有就地试看试听；三页签的「相关素材」卡夹在参数流中间，参数卡被放到右栏。

**根因**：
- 说明收起：折叠循环把 `.card [class*="hint"], .card .sub` 里长度 ≥30 的说明拎出来生成 ⓘ 按钮，默认 `pv-fold-on` 关着；`.pv-fold-body` 是 `display:none`。
- 括号说明外飘：`.lbl` 用 `display:flex; justify-content:space-between`，`.sub` 带 `margin-left:auto; text-align:right`，标签与说明分居两端。
- 素材生效范围：markup 里是 `class="g3 sv-mt7"` 三列网格，`.sv-f` 没有纵向结构，说明只能挤在列宽里折行。
- 槽位扁条：`.mref-grid .mref-tile / .mref-row .mref-tile` 固定 `height:56px`（行内 44px），图片 `object-fit:cover`。
- 试看试听缺失：`mrefTileHTML()` 对音视频只出静态块，没有 `<video>` / `<audio>` 与播放键；波形只有 CSS 占位。
- 列序：`pane-*` 里是「模型参数 → 相关素材」，`p-*-tail` 里是「参数卡」——参数与素材被拆在左右两栏。

**改法**（共 10 项，全部前端，`web/index.html` + `web/static/pighoush/pig.css`，未动后端接口与数据文件）：
1. **说明常显**：折叠循环删掉了生成 ⓘ 的整段分支，改为给元素打 `pv-fold-body` 后直接 `pvFoldSet(el, true)`；CSS 里 `.pv-fold-body{display:block}`。
2. **注块排版**：`.pv-fold-body.pv-fold-on` 变成「左 2px 竖线 + `rgba(255,255,255,.022)` 极浅底衬 + `padding:4px 9px 4px 10px` + 右上小圆角」；浅色皮肤单独给 `#F3F5F8` 底 / `#5B6675` 字（白底上白色蒙层完全不可见，实测后补的）；`white-space:pre-line` 只给纯文本叶子（`:not(:has(*))`），保住作者按行写的多行文案。
3. **括号说明贴标签**：新增 `⑪b` 规则——`.lbl` 容器 `justify-content:flex-start; flex-wrap:wrap; row-gap:2px`，`.pv-lh:not([data-flag])` 改 `flex:0 1 auto; margin-left:6px; text-align:left; max-width:70%`；CLI 旗标（`[data-flag]`）保留贴标签的 `margin-right:auto`。实测 303px → 14px，三页签 49 行标签 `scrollWidth > clientWidth` 为 0 条。
4. **素材生效范围行式**：markup `class="g3 sv-mt7"` → `class="sv-scope-grid sv-mt7"`，新增 `⑯` 规则 `.sv-scope-grid{display:block}`、`.sv-f` 用 `grid-template-columns: minmax(0,1fr) 190px`（≤1200 降 150px），标签在 col1、`input` 在 col2、`.sv-tip` `grid-column:1/-1`，行间一道 hairline。说明从 5–6 行降到 1–2 行（先试过 2×2 双列，四框高矮不齐更乱，弃）。
5. **图片槽 3:2**：`.mref-grid/.mref-row .mref-tile{height:auto; aspect-ratio:3/2}`，`<img>` 加 `onload="mrefFitImg(this)"`；新增 `window.mrefFitImg` 按 `naturalHeight > naturalWidth*1.02` 打 `fit-contain`（整张缩进、留边，竖图不再被裁两侧）。实测 1600 下 164×109、1280 下 157×105、角色替换 4 列 122×81，比例均 1.50。
6. **槽位说明统一**：折叠循环对 `.mref-hint` 提前 return；三类标题行说明统一成右端单行小字（`flex:0 1 auto; min-width:0; max-width:66%; nowrap + ellipsis`），文案缩到同量级；「空 N 格不发送，编号按实际发送顺序自动改写」从标题行挪出，新增 `mrefHoleLine()` 挂在各组槽位下方（`.mref-hole` 注块）。
7. **音视频就地试看试听**：视频槽 `<video muted loop playsinline preload="metadata" #t=0.12>` + 中心播放键；音频槽 `<canvas.mref-wave>` + 隐藏 `<audio>` + 播放键；tile onclick 改 `mrefTileClick`（正在播的那格先停，避免误弹选文件）；`mrefPlayToggle` 做互斥（停其余 `.mref-media`），播放中格描蓝边、键切 `❚❚`。播放键踩坑：全站方角皮肤 `border-radius:3px !important` 会把它压方，已加进 `:is(.qc-ico, .qc-dot, .knob, .avatar, .spinner, .spin, .ph-spin, .pw-dot, .mref-play)` 的圆形例外表。
8. **音频槽压成矮条 + 波形对齐 Voice Studio**：音频格改 56px 固定高（不再 3:2，164×109 → 164×56），左侧 24px 圆播放键、右侧波形、底下一行「蓝色编号 + 文件名（103px）+ 右上角半透明 ×」；波形口径照 `PigHoush Voice Studio\omni\static\app.js` 的 `loadRefWave`（细竖条、居中对称、蓝 `#4E9BE8`／浅色 `#3F86D6`），条宽 1.4 + 隙 1.4，静默留 1.5px 基线；解码仍走既有 400 点包络 + `__phWavePeaks` 缓存，按格宽重采样。
9. **参数/素材整列对调**：三个页签的「相关素材」卡从 `pane-*` 移到 `p-*-tail` 顶部，参数卡（`vidCol3/4`、`swpCol3/4`、`imgCol3`）移到 `pane-*` 里「模型参数」之后；序号重排为 视频/角色替换「一 模型参数 / 二 视频参数 / 三 采样参数 / 四 相关素材」、图片「一 模型参数 / 二 图片参数 / 三 相关素材」。**搬的是 HTML 块不是 CSS order**，卡片 id 全保留（`#vidCol2 .sv-tools` 那处按容器取元素的写法仍成立），参数回填与超分套用不受影响。高清超分（`pup-1`）本就在尾部常驻，现跟在「相关素材」下面。
10. **窄屏单独处理**：≤1560 两栏时 `.p-left{grid-column:1;grid-row:1}`、`.p-mid{grid-column:2;grid-row:1/span 2}`、`.p-tail{grid-column:1;grid-row:2}`——右栏接到参数栏正下方，中栏跨两行，不再整块掉到历史之后；≤960 单栏显式复位 `grid-column/row:auto`。

**验证**（无头 Edge + CDP，`ai-voiceover-broll\scripts\cdp.py` 的 `Browser/Page`，真实鼠标点击用 `Input.dispatchMouseEvent`）：
- 版式：1600 下图片/视频槽 164×109（比例 1.4995）、音频槽 164×56；1280 下 157×105 / 157×56；音频播放态实测 `paused=false`、`currentTime` 递增、按钮切 `❚❚`、`mref-tile playing` 类在，再点复位。
- 三页签顺序与序号实测（实时 DOM）：视频/角色替换 `[vidCol1 一模型参数, vidCol3 二视频参数, vidCol4 三采样参数], tail=[vidCol2 四相关素材]`、图片 `[imgCol1 一, imgCol3 二图片参数], tail=[imgCol2 三]`；列宽 560 / 480。
- 窄屏坐标实测 1440：左栏 `y=108 h=1898`、素材栏 `y=2022`（紧接）、中栏 `856×1762`；900 单栏 `左 108 → 中 2003 → 右 3781`。
- 深浅两套均出图（`_preview\` 下 `final-*.png`、`slots-av-*.png`、`audio-strip-*.png`、`order-*-1800.png`、`order-narrow-*.png`），`Runtime.exceptionThrown` 0 条。
- **未做后端回归**：本轮全是前端样式与 DOM 位置，未重跑 `pytest`；`/api/status` 版本号要到下次启动才读到 1.0.20（进程仍是 1.0.19，未按规矩重启——用户在跑）。

**已知局限**：①说明全部常显后，单个参数卡纵向比原来长（折叠机制取消是用户明确要求，接受）；②「素材生效范围」在 ≤1200 时输入框列降为 150px，长数字会略挤；③窄屏两栏下素材栏与参数栏同列，宽度只有 460–520，多参 9 图格每格约 130px；④引用空格（删掉 `<Picture 2>` 后词里仍留着它）不告警，仍按 1.0.18 的已知局限。

**回滚**：`web\index.html.bak-20261230-info`（本轮十项改动前，1034729 B）、`web\index.html.bak-20261231-audio`（音频矮条前）、`web\index.html.bak-20261231-order`（列对调前）、`web\static\pighoush\pig.css.bak-20261231-audio`、`app\settings.py.bak-20261231-ver`、`pyproject.toml.bak-20261231-ver`；版本号三处同改回 1.0.19。

## 增强（2026-12-30）· 体检「模型」页补「整机硬盘」：按盘扫 / 全盘扫（1.0.19）

**现象**（用户原话：「Tela 这边没有电脑全部盘的那种吗？」「两项都做」）：体检 → 模型里只有一个目录框，「浏览」能挑一个目录、「关联并扫描」只扫这一个目录；要换一套 ComfyUI 就得自己记得路径手填。用户希望像在盘符列表里那样，把整机 7 块盘摊开，点哪块只看哪块里的 `models`，也能一次扫全机。

**根因**：前端没有盘卡——`web/index.html` 里留着注释「目录框只认手填或『浏览』；不再扫一排『某某目录 · N 个主模型』的胶囊」，`pickDriveDir()` 成了没人调用的遗留函数（只把路径填进目录框）；后端 `app/envprobe.py` 的 `_drives()` 一直在、`/api/status` 的 `env.drives` 稳定返回 7 条（`drive / free_gb / total_gb / default_dir`），但没有「只扫一块盘 / 扫整机」的入口，也没有任何前端元素画它。

**改法**：共四处。
- `app/envprobe.py`（备份 `.bak_034`）：新增 `_slots_in / _row / scan_drive(letter, models_dir, max_depth=4) / scan_all(models_dir, max_depth=4)`，复用既有 `MODEL_SUBDIRS` 六槽位（底 / 文 / VAE / LoRA / 参考视觉 / 音频编码）与 `_drive_letters`；`models_dir` 只作「这是不是当前目录」的判据。所有 `is_dir()` 改走 `_is_dir()` 容错包装——本机 I 盘有坏链目录，裸调用会抛 `WinError 1392` 把整条路由打成 500；`_walk_limited` 的 skip 表补 `programdata / program files` 等。
- `app/api/system.py`（备份 `.bak_034`）：新增 `GET /api/models/scan-drive?d=E&depth=4` 与 `GET /api/models/scan-all?depth=4`，当前目录一律读 `settings.models_dir`。
- `web/index.html`（备份 `.bak_034`、`.bak_035b`）：在「权重目录 + 浏览 + 关联并扫描」下面插 `.mm3-drv` 一栏——盘卡横排（写 `已用% · 余 N GB`）、点一块只扫一块、右上角「全盘扫」、下面按行列「路径 / 槽位件数 / 件数与体积 / 操作」。`openCheck()` 里补 `loadDrives()`；新增 `loadDrives / mmDriveMark / scanDrive / scanAllDrives / mmRenderScanRows / useScanRoot`，单盘与全盘共用同一套渲染（`grouped` 时按盘插小标题行）；12 个 `check.drives*` i18n 键中英双语。
- 行末按钮语义与衍生工具不同：本工具只认一个模型目录，所以按钮是「设为模型目录」——`useScanRoot(i)` 先把路径写进目录框，再复用既有 `applyComfyDir()`（`POST /api/setup-comfyui`）改 `models_dir` 并重扫，失败退 `/api/setup-newbie`；当前目录那条显示「当前目录」而不是按钮。

**验证**：`/api/models/scan-drive?d=E` 实测 7 处 / 356.65 GB / 2.9–3.0 s；`/api/models/scan-all` 与衍生工具同口径（depth=4 才扫到盘根下第 3 层的 `models`，depth=3 得 0 处）。无头 Edge 截 `docs/_preview/tela-drv-01.png`（7 块盘卡 + 全盘扫，760×907 弹窗，无溢出）、`tela-drv-02.png`（E 盘 7 行、首行「当前目录」），`Runtime.exceptionThrown` 0 条。修掉的排版缺陷：操作列原 74px 装不下「设为模型目录」（六字按钮压到「件数 · 体积」列，第一版截图里 `8 · 36.56G` 被遮平），改为 `minmax(0,1fr) 158px 74px 100px`。目录标题「全盘扫 · 扫到 N 处…」补 `·` 间隔。

**已知局限**：全盘扫耗时随盘数线性涨（本机 7 盘、3000+ GB 已用，17 s 上下），扫的过程中没有进度条，只有按钮置灰＋「正在扫这块盘」；盘数多时建议用单盘扫。

**回滚**：`app/envprobe.py.bak_034`、`app/api/system.py.bak_034`、`web/index.html.bak_034`（盘卡改造前）/ `.bak_035b`（改操作列与标题间隔前）；版本号三处（`app/settings.py` 的 `VERSION`、`pyproject.toml` 的 `version`、`web/index.html` 的 `appVerTag`）同改回 1.0.18。

**发版物料（2026-12-30 补）**：发布页 `v1.0.19` 挂三种包——单包 `PigHoush-Tela-Win-1.0.19-full.zip` 671 MB（`tools\build-portable.ps1 -WithEngine`，引擎 0.6.1；`_backup_*` 与 `backup-0.6.0-*` 两坨旧引擎备份不进包）、轻包 145.5 MB、update 包 21 MB，另附 `SHA256.txt`（两个 zip 各一行，已本地验算一致）。`v1.0.8`–`v1.0.18` 期间发布页一直没挂附件，README 里「发布页上最新的整包就是 v1.0.5」与「当前源码版本 v1.0.5」两句同步更正为三种形态 + `v1.0.19`（备份 `README.md.bak-20261230-fullpkg`）。

## 增强（2026-12-29）· 多参编号：框位号与发送号解耦，空位不发送、编号按实际发送顺序自动改写（1.0.18）

**现象**（用户原话：「引擎按发送顺序编号，就是现在按照这个框里面的 1~9 这个编号，没问题对吧。我让他在里面互换，就是因为下一主的提示词……图片一是场景，图片二是角色 A，图片三是角色 B，下一个剧本里面角色 A 不见了。然后角色 b 还是占用着图片 3，那我直接在图片 2 把它删掉就好了。什么都不会改变，它其实就是发送图片 2，就是一个空格进去」）：1.0.17 起删格不再自动补位（用户明确要求保留框位），但引擎按「实际收到的参考项顺序」编号。满格时框号与引擎号恒等，一旦中间留空，框上写 3 的那张到了引擎叫 `<Picture 2>`，提示词与画面对不上。

**根因**：编号在两处按不同口径生成——面板按框位（`multiSorted()` 保序、不重编号），发送链按 `multiSorted().filter(...)` 的实际顺序压缩；`web/index.html` 的 `videoPayload()` 直接把 `state.video.prompt` 原文送出去，中间没有任何映射。

**改法**：`web/index.html` 新增 `refSlotMap()`（按 kind 建 `{框号 → 发送序号}`）与 `remapRefTokens(prompt)`（按 `<Picture|Video|Audio n>` 正则替换，满格恒等），`videoPayload()` 的 `prompt` 字段改为走 `remapRefTokens(state.video.prompt)`。只改写「发出去的那一份」：`collectVideoParams()` 的 `s.params.prompt` 与 `planWindows()` 保持原文，避免改写后的编号被烘进参数档与拆窗规划。多参面板提示语改为「空 N 格不发送，编号按实际发送顺序自动改写」（英文 `ref numbers rewritten to send order`）。

**验证**：内建浏览器 `bib` 造 3 张 64×64 测试图按外部拖入落槽 1/2/3 → 删槽 2 → 提示词填 `<Picture 1> 巷口远景，<Picture 2> 角色A，<Picture 3> 角色B，镜头缓慢推近` → 后端落盘 `outputs/cache/preview.prompt.txt` 实读为 `<Picture 1> 巷口远景，<Picture 2> 角色A，<Picture 2> 角色B，镜头缓慢推近`：`<Picture 3>` 被改写为 2、`<Picture 1>` 不变、输入框原文保持未改写。`pytest tests/unit/test_version.py` 7 项过；`/healthz` 与顶栏均 1.0.18。三张测试上传图（`input\1229_2038*_remap*.png`）已删。

**已知局限（未做）**：留空后若提示词里仍留着指向空格（例如被删掉的 `<Picture 2>`）的引用，该编号原样保留，会与前移后的编号撞号（本例两者都是 `<Picture 2>`）。当前靠使用者同时删掉那一句引用；如需兜底，可在面板对「引用空格」的 token 出提示或阻断。

**与导演台行为的对照（2026-12-29 复核）**：`ComfyUI_MiniMaxH3_Director` 的链路是 `plan.refs_to_kwargs()` 按槽号写键（`reference_image_{index}`）→ `executor_core` 转成 `ref_image_{index}` → 官方 `nodes_minimax_h3.py:218` 遍历 `ref_images.values()` 时 `if img is None: continue` → `comfy/text_encoders/minimax.py:153-160` 用计数器给实际连上的图编号 `<Picture 1..N>`；前端删格只做 `refs.filter()`（`minimax_timeline.js:11956/12031`），不重排 `index`。即导演台同样「空格不占号」，只是它不改写提示词：删掉图 2 后图 3 会以 `<Picture 2>` 的标签送进去，词里留着的 `<Picture 3>` 成了空标签，图仍在上下文里，所以成片看着「对得上」。本版把这种隐式错位改成显式正确编号，图像内容与导演台完全一致。

**回滚**：`web/index.html.bak_1016` 是 1.0.17 三处修复前的备份；1.0.18 未另存副本，回退时把 `web/index.html` 由 `.bak_1016` 还原即可（会一并回到 1.0.17 面板行为），版本号三处同步回改。
## 修复（2026-12-29）· 多参面板三处：参考视频上方大空白、参考图不能整格拖动、删一格后自动补位（1.0.17）

**现象**（用户原话：「相关素材参考视频上面为什么多出这么大个空处？以及参考图不能自由拖拽替换，以及删其中一个参考图，后面的自动往前补上，这个不对」）：
- 多参面板「参考视频」标题行被撑到 161px（正常 24px），中间整块空白，提示语只显示到「编号」就断掉。
- 槽位里已有的图拖不动，只能整格替换成新上传的文件；想把第 1 张挪到第 3 格没有入口。
- 删掉中间某一格后，后面的图整体前移，位置记忆丢失。

**根因**：
- `renderVidMultiList()` 用模板字符串拼 `innerHTML`，文案 `'编号 <Video 1..N>'` / `'<Audio 1..N>'` / `'<Picture 1..9>'` 未经转义，浏览器把 `<Video …>` 当真正的 `<video>` 元素解析——元素默认 300×150 衬底，撑出 156px 空白；`<Picture …>` 则被当未知标签吞掉文字。`applyLang` 对 `data-i18n` 走 `textContent`（安全），只有 `data-i18n-html` 走 `innerHTML`，所以只有模板注入这几条会中招。
- `bindMultiDnD()` 只绑了外部文件 drop（落到哪格替换哪格），没有任何「已有图在槽位之间移动」的能力。
- `normalizeMultiItems()` 每次 `forEach((x,i)=>{x.slot=i})` 紧凑重编号，删一格就把后面的重排——这是刻意的旧设计（保证槽位号 == 提示词里的 `<Picture n>`），但和「保住位置」的用法冲突。

**改法**：
- 三条提示语里 `<…>` 全部改 `&lt;` / `&gt;`（中英各一份），文案照旧。
- `normalizeMultiItems()` 改成只按 kind 分组、按 slot 升序排序，**不动 slot**；新增 `multiSorted()` 给发送链路取序。
- 新增 `swapMultiSlots(kind, from, to)`（同类型两格互换，目标为空即搬家）；`bindMultiDnD` 给已占槽位加 `draggable` 与 `dragstart/dragend`，drop 时先看 `window.__mrefDrag`，同 kind 走互换，否则仍按外部文件替换处理。
- 新增 `mrefHoleNote()`：头部提示「· 空 N 格不发送，按实际顺序编号」。
- 发送链路三处改用 `multiSorted()`：`collectVideoRefs()` 的 `bag.imgs` 与 `<Video n>`/`<Audio n>` 计数、音频路径收集（约 14387）、`ref_items`。
- 版本 1.0.17：`app/settings.py`、`pyproject.toml`、`web/index.html` 五处 `?v=` 与 `appVerTag`。

**验证**：
- 内建浏览器实测（`http://127.0.0.1:17861/`，H3生视频 → 多参）：三个 `.mref-head` 高 **24 / 24 / 21px**（改前 161px），面板内 `video/audio/picture` 元素 **0 个**，提示语完整显示。
- 用 canvas 造 3 张 64×64 PNG 模拟外部拖入，落槽 0/1/2 成功（`参考图 3 / 9`）；删槽 1 后剩 `0:IMG 1:- 2:IMG`，**未前移**，头部出现「空 1 格不发送，按实际顺序编号」。
- 槽 0 ↔ 槽 2 派发 `dragstart`→`drop`：两张缩略图对调成功（`416_mtest0.png` ↔ `419_mtest2.png`）。
- 测试图与面板临时项已清空，`input\1229_*mtest*.png` 三张已删除。
- `pytest tests/unit/test_version.py` 7 项通过；`stop-tela.ps1` + `start-tela.ps1 -NoOpen` 重启后 `/healthz` 报 `1.0.17`，重载页面版本标签一致。
- 未验证：真实多图 + 长提示词的一次完整发送（需占卡，本次未跑）。

**回滚**：`web\index.html.bak_1016`（改前三处修复的原始文件，1,020,355 B）；版本号回退改 `app/settings.py`、`pyproject.toml`、`web/index.html` 五处。

## 新增（2026-12-28）· 长链走 latent 中转：段产物存 .safetensors，链尾一次 decode 成片（1.0.16）

**现象**：17 拍逐句续接（`--extend 上一段.mp4:39:tail`）跑完，首尾对比肉眼可见——肤色转蜡黄偏橙、白衬衫起彩虹彩斑、木吸音板变油画状火焰纹、反差拉高且暗部丢失。硬指标：16 道接缝 y-PSNR 从 37.58 单调滑到 35.07（10→11 最低），每拍首帧 YAVG 71.1→60.6（-10.5 灰阶，约 1/6 档光），色度 V 从 130.79 涨到 134.12。链越长越差，不是某一拍的偶发。

**根因**：累积来自锚点本身被降质，不是模型漂移。`--extend <mp4>` 是像素锚点，每段都要先把上一段 mp4 解码、再 VAE encode；crf16 yuv420p（8bit 4:2:0）往返每次都让锚点掉 3.3 灰阶。下一段以这个已经变暗的锚点为条件，等价于把降质当成"原片内容"继续生成，17 次下来就是 -10.5 灰阶与色度累积。

**改法**：
- `app/paths.py`：新增 `LATENTS = OUTPUTS / "latents"`，纳入 `ensure_dirs()`。
- `app/jobkit/launcher.py`：`prepare_video` 新增 `latent_out` 分支——产物名 `{tag}_{frames}f_{w}x{h}_{slug}.safetensors`、落 `outputs/latents`、标题写「latent 段 …」。
- `app/runner.py`：`submit_video` 返回值加 `out_path`，链里不再靠拼 `VIDEOS/out_name` 猜目录（latent 段的产物不在 videos 下）。
- `app/jobkit/plan.py`：`effective` 白名单补 `latent_out`；`app/jobkit/uiadapter.py`：`to_request` 透传 `latent_out`。这两处是同一个坑——翻译层是白名单，漏键的后果不是报错，而是整链静默退回 mp4 直连（首轮验收就这么白跑了一段）。
- `app/chain.py`：`_latent_chain()` 读开关（true/1/on/yes/latent）；规划层硬校验（latent 模式必须 `carry=first`、第 2 组起必须 `extend`，因为 .safetensors 抽不出末帧）；每组 `req["latent_out"]=True`；续接源改用上一段 `.safetensors`；`_stitch_latents()` 在链尾跑 `tela decode seg1 seg2:overlap=N … -o xxx.mp4`，每段丢的帧数取该组 `extend_frames`，成片登记进 `STATE["outputs"]`（`stitched: true`）。
- 前端：`web/static/groups.html` 顶栏加「链式输出：mp4 直连 / latent 中转」开关（localStorage `tela.latentChain`，默认 mp4 直连），`chainPayload` 与两处 postMessage 带 `latent_chain`；`web/index.html` 两处 `/api/groups/run` 透传。
- 新增 `tests/unit/test_chain_latent.py`（7 项）：开关解析、规划打 latent 标记、拒绝非续接组、拒绝 `carry=none`、探针换 `.safetensors`、decode argv 的 overlap 对齐、失败上报。

**验证**：
- `pytest tests/unit -q` 全绿，673 项；新增文件 7 项全过。
- 真机 HTTP 全链路（不手工拼 CLI）：`POST /api/groups/run` 2 组 175 帧 / 1344×768 / seed 999 / 6 步 / 双 LoRA，`latent_chain: true` → 第 1 段 20,206,144 B、第 2 段 20,206,488 B 的 `.safetensors`（`outputs/latents/`），`phase=stitch` 后自动产出 `chain_1228_231211_2seg.mp4`（6,640,605 B / 311 帧 / 12.95 s / h264 yuv420p 1344×768）。成片字节数与此前手工 CLI 实验的 `latchain_2seg.mp4` **完全一致**，说明工具路径与实验等价。
- 机制侧数字（同参数 4 段实验）：段间锚点 psnr 42.54 / 42.79 / 42.35（不衰减，均值 42.56），锚点亮度漂 -0.18 / -0.04 / -0.02 灰阶；同口径 mp4 链是 37.58→35.07 单调下滑、锚点 -3.34 灰阶。
- 未验证：17 拍全量 latent 链未重跑（只做了 2 段端到端 + 4 段手工实验）；latent 段的音频链未与 `--audio generate` 全量对齐听测；开关两态点击只在页面渲染层确认，未做点击矩阵。
- **17 拍全量 latent 链补测（mp=0.5 → 960×544，175 帧×17，seed 999 / 6 步 / 双 LoRA）**：17 段各约 10 MB `.safetensors`，链尾自动出 `chain_1228_234431_17seg.mp4`（36,740,194 B / 2351 帧 / 97.96 s），17 段 23 分钟、decode 约 1 分钟。
  - 每拍首帧 YAVG 66.8 → 78.1（**+11.3 灰阶，约 +0.71/段**），VAVG 130.74 → 134.21（+3.47）；对照 mp4 链 71.1 → 60.6（-10.5，约 -0.66/段）。
  - 两者幅度接近、符号相反 → 累积里有两股力：编码往返（约 -1.3 灰阶/段，latent 已消除）+ 段内亮度趋势被下一段锚点继承（约 +0.7 灰阶/段，未消除）。
  - **结论修正**：latent 中转解决的是"编码降质被逐段继承"这一半（画面不再起彩斑、不再油画化、肤色不再蜡黄，见 `web/_preview/lowres_17seg_firstlast.png`）；色度偏红（V +0.2/段）与亮度趋势继承属模型侧、与载体无关，**本版本未解决**——要压住得在锚点上做亮度/色度归一（等于动用户原片）或限制链长，均未做。
  - 补测仍未覆盖：高分辨率 17 拍（只跑 960×544）、17 段逐段锚点 psnr（只做了 4 段）。

**回滚**：`app/paths.py` / `app/chain.py` / `app/jobkit/launcher.py` / `app/jobkit/plan.py` / `app/jobkit/uiadapter.py` / `app/runner.py` 均留 `.bak-20261228-latentchain`；`web/index.html` 用 `.bak-20261228m`；版本三处（`app/settings.py` VERSION、`pyproject.toml`、`web/index.html` `appVerTag`）同改。

## 修复（2026-12-28）· 续接规格加硬校验与双键名兜底（1.0.15）

**现象**：1.0.14 修完素材组续接之后，同类事故仍然可能发生——`plan_chain` 的 `extend_in` 只是规划时的显示标记，不参与翻译；只要中间任何一层再换一次键名，界面上仍旧显示「续接已开启」，命令里却没有 `--extend`，而 dry-run 与页面都看不出来。1.0.12 到 1.0.14 之间的事情正是这样藏了三个版本。

**根因**：口径只有一处（`uiadapter._extend_specs`）而检查为零。显示标记与实际命令是两条独立的路径，没有一处把「翻译后的结果」读回来对账。

**改法**：
- `app/jobkit/uiadapter.py`：`_extend_specs()` 除 `extend_items`（dict）外，也认 `extends`（外层已拼好的字符串）：自带方向/开关的原样发，只有路径的按缺省补 `:tail`，同一路径与 `extend_items` 重复时只留一条（两边都写不会重复挂锚点）。
- `app/chain.py`：新增 `_wired_extends(req)`——把请求真过一次 `uiadapter.to_request("video", …)`，回读引擎最终会看到的 `extends`；翻译层自身抛异常也按「没接上」处理。`_probe_extends(group)` 用替身路径 `__prev__.mp4` 在规划阶段探形状。
- `plan_chain()`：每组 `extend` 在规划时跑一次探针，空则 `ValueError`（dry-run 当场暴露，而不是显示「已开启」）。
- `start_chain()`：真正拼好 `extend_items` / `extends` 之后、提交前再查一次，空则 `RuntimeError` 停下整条链，不空烧显卡。
- `tests/unit/test_chain_extend_items.py` 扩到 11 项：单写 `extends` 也能进命令、裸路径补 `tail`、两键同写去重、探针能读到 `:39:tail`、plan 接受正常续接、plan 拒绝坏 wiring（monkeypatch 探针返回空）。

**验证**：
- `pytest tests/unit -q` 全绿，673 项。
- 真机 HTTP `POST /api/groups/plan` 用 8 拍长口播 payload（第 2 拍起 `extend/tail/39`）：`ok=true count=8 frames=3848`，校验没有误伤正常配置。
- 未验证：故意把键名改坏的真机拦停（只做了单测级 monkeypatch 覆盖）。此轮未跑新片（1.0.15 只加校验与兜底，不改产物）。

**回滚**：`app/chain.py.bak-20261228m`、`app/jobkit/uiadapter.py.bak-20261228m`、`tests/unit/test_chain_extend_items.py.bak-20261228m`。

## 修复（2026-12-28）· 素材组的续接一次都没进引擎命令；音色参考被判成没有音频槽（1.0.14）

**现象**：用 8 拍真素材跑长口播链（每组手挂 `mode=extend` / `extend_anchor=tail` / `extend_frames=39`），dry-run 报告 8 组里 7 组 `extend_in=true`，界面上一切正常；但真机跑出来的第 2 拍首帧和第 1 拍末帧根本不是同一画面——人物与相机构图整体推近了一档，`tail 39 帧` 与上一段末 39 帧的 PSNR 只有 y=20.7 dB（同一段像素应当 ≥36 dB）。另有一条：挂了 `<Audio 1>` 音色参考的 8 拍提示词，每拍都报 `W_AUDIO_REF_MISSING`，实际命令里 `--ref .../voice.mp3` 明明在。

**根因**：
1. `app/chain.py` 的 `start_chain` 把拼好的规格串放进 `req["extends"]`，而翻译层 `app/jobkit/uiadapter.py` 的 `to_request()` 有一行 `req["extends"] = _extend_specs(payload)`，`_extend_specs()` 只遍历 `payload["extend_items"]`——素材组从来没写过这个键，于是每拍的 `extends` 都被覆盖成 `[]`。`extend_in` 只是 `plan_chain` 的显示标记，不参与翻译，所以 dry-run 看起来是通的。1.0.11 修的方向锚点只走「主页续接面板」那条 `extend_items` 通路，素材组这条自 1.0.12 起一直是死的。
2. `app/jobkit/plan.py` 的提示词体检把音频槽算成 `audio_slots = 1 if (audio_mode in ("forced","custom_file") and audio_file)`，只认独立音轨，完全不计参考音色槽（`--ref *.mp3` → `<Audio N>` 那一路），于是所有带音色参考的多参提示词都被误报。

**改法**：
- `app/chain.py`：新增 `_extend_item(group, prev_out)` 产出 `{path, frames, anchor, noAudio, soft}` 的 dict（锚点非法回落 `tail`），`start_chain` 在 extend 分支同时写 `req["extend_items"]`（给翻译层）与 `req["extends"]`（留给日志与 dry-run 显示）。`_extend_spec()` 保留，字符串口径不变。
- `app/jobkit/plan.py`：音频槽先数 `req["ref_images"]` 里以音频扩展名结尾的条数，再与 forced/custom_file 的 1 取 max。
- 新增 `tests/unit/test_chain_extend_items.py` 6 项，其中一项是回归钉子：只写 `extends` 不写 `extend_items` 时翻译层会清空。

**验证**：
- `pytest tests/unit -q` 全绿（旧 661 项 + 新 6 项）。
- 真机 8 拍 fixed 档重跑，引擎命令里出现 `--extend .../vid_1228_193541_174....mp4:39:tail`；接缝 PSNR 由修前 y=20.7 dB（avg 22.5）升到 y=36.9 dB（avg 38.5），第 1 拍末帧与第 2 拍首帧肉眼为同一姿态同一机身。
- dry-run 8 组警告清零（`W_AUDIO_REF_MISSING` 不再出现）。
- 未验证：`--extend` 在视频/图片混编组、以及 `anchor=head` / `soft` 在真机上的表现。

**回滚**：`app/chain.py.bak-20261228i`、`app/jobkit/plan.py.bak-20261228i`。

## 功能 + 修复（2026-12-28）· 整链种子三档：固定 / 递增 / 随机（1.0.13）

**现象**：1.0.12 给链加了「每组种子递增」，但只有开/关两态，字段名是 `vary_seed` 布尔；主页面连跑用的却是另一套词——`app/runner.py` 的 `batch_spec()` / `seed_for()` 早就是三档枚举（`fixed` / `increment` / `random`）。用户要把「同种子 vs 随机种子」当两档做对照实验（判断 seed 到底参不参与跨拍劣化），发现链上根本没有随机这一档；同一件事两种写法，也意味着以后两边会各自漂移。

**根因**：`app/chain.py` 里种子策略只记了一个 `vary_seed: bool`，`_apply_seed()` 认这个布尔；`random` 分支只存在于 `runner.py`。两处口径独立，链缺一档，存档字段名也不一致。

**改法**：
- `app/chain.py`：新增 `_SEED_MODES = ("fixed", "increment", "random")` 与 `_seed_mode(payload)`——优先读 `seed_mode`，大小写与空格容错、`same` 归一成 `fixed`、未知回落 `increment`（与 `runner.py` 的回落口径一致）；payload 里没有 `seed_mode` 时读旧的 `vary_seed` 布尔（true→increment、false/缺→fixed），老工程与老页面照旧能跑。
- `_apply_seed(req, group, i, mode)` 由布尔改吃枚举：`fixed` 直接返回；`increment` 仍为 `base + i`；`random` 下第 0 组保持 base、之后各组 `random.randint(1, 2**31 - 1)`（与 `seed_for()` 同区间）。组内显式 `seed` 在任何档位下都不覆盖；`-1`（引擎随机）与空/非数字 base 在 fixed / increment 下都不动。
- `plan_chain` 与 `start_chain` 两处改为各自 `seed_mode = _seed_mode(payload)`，保证 dry-run 显示的种子与实际跑一致。改签名时这里立刻暴露过一次：`plan_chain` 内那处调用仍传旧布尔变量，`start_chain` 那处已换，两处不同步会直接 NameError，现已一并修正。
- `web/static/groups.html`：顶栏「每组种子递增」勾选换成「整链种子」三档下拉（固定 / 递增 / 随机，各带一句说明）；`state.varySeed` → `state.seedMode`（默认 `fixed`，与旧行为一致）；`docPay` / `chainPayload` / 两处 `postMessage` 改发 `seed_mode`；`applyDoc` 兼容老文档（有 `seed_mode` 读三档，没有则按 `vary_seed` 布尔折算）；`applyLongChain()` 把种子置 `increment` 并同步下拉；新增 `syncSeedMode()` 供 `applyDoc` 之后回填显示。
- `web/index.html`：两处接收端改为 `seed_mode: d.seed_mode || (d.vary_seed ? 'increment' : 'fixed')`；子页戳 `20261228chain` → `20261228seed`。

**验证**：
- `pytest tests/unit` 661 项全绿（40 个文件）；`ruff check app tests run_tela.py` → All checks passed。
- 新增 `tests/unit/test_chain_seed_mode.py` 22 项：三档显式值 / 大小写与空格 / `same` 归一 / 未知回落 / 旧 `vary_seed` 两种 / 空串回落旧口径 / 显式值压过旧布尔 / 三档落到 `req["seed"]` / random 首组不动 base / random 后续各组不等于 base / 同链不扎堆 / 组内 seed 三档都尊重 / `-1` 不动 / junk base 不动。
- 旧 `tests/unit/test_chain_extend_spec.py` 里 5 处布尔调用按新签名改成枚举：口径变了就得连断言一起改，不能只改实现。
- 端到端（真调 `plan_chain`，base seed 100 + 4 组）：`fixed` → `[100,100,100,100]`；`increment` → `[100,101,102,103]`；`random` → `[100, 957289886, 483872946, 1296164618]`；旧 `vary_seed=true` → 同 increment、`false` / 缺 → 同 fixed。
- 页面实测（headless 驱动真实 DOM）：三档齐全、首屏默认 `fixed`；切 increment / random 后 `chainPayload().seed_mode` 与 `docPay().seed_mode` 同步；点「长口播链预设」后 `state.seedMode=increment`、下拉回填「递增」、i>0 组全部 `extend / tail / 39`；`applyDoc` 喂老文档 `vary_seed:true` → `increment`、`false` → `fixed`；存盘字段已是 `seed_mode`。
- 未验证：真机整链 A/B——三档对跨拍曝光/反差的实际影响，要等 6 拍对照跑完才有数。

**回滚**：`app/chain.py.bak-20261228h`、`web/static/groups.html.bak-20261228h`、`web/index.html.bak-20261228h`、`CHANGELOG.md.bak-20261228h`。

## 功能 + 修复（2026-12-28）· 素材组整链：续接方向 / 每组种子递增 / 长口播链预设（1.0.12）

**现象**：素材组弹层（`groups.html`）的「串行接力跑」走的是 `app/chain.py`，与 1.0.11 刚修的续接面板（`app/jobkit/uiadapter.py`）是**两套独立拼串代码**。1.0.11 只让 UI 那条带上了方向，链这条仍然不拼 `:tail`/`:head`——卡片上写「接上一组原片」，实际引擎 `extend_uses_tail()` 对视频恒返回 false，锁的是上一组的**开头**。另一件：链里每组都是独立任务，主页面连跑用的 `seed_for(base, index, mode)` 递增策略不适用，所有组沿用同一个 base seed；issue #23 报的「同一噪声结构沿链反复叠加」在这条路径上没有任何止血手段。

**根因**：① `app/chain.py` 的 `_extend_spec()` 只拼 `路径[:帧数][:no-audio][:soft]`，从不产出方向；② `plan_chain` / `start_chain` 把 base 的 `seed` 原样带进每组，没有「按组递增」这一步；③ 界面上既没有方向控件，也没有「整条链怎么设才不容易变差」的入口。

**改法**：
- `app/chain.py`：`_extend_spec()` 加 `extend_anchor`（白名单 `tail`/`head`/`auto`，未知回落 `tail`），拼装顺序改为 `路径[:帧数][:方向][:no-audio][:soft]`；新增 `_apply_seed()`——`vary` 开且组内没显式写 `seed` 时 `seed = base + i`，base 空/非数字/`-1`（引擎随机）都不动，组内显式 seed 一律尊重。
- `plan_chain` 与 `start_chain` 各自读 `vary_seed` 并调 `_apply_seed`（两处必须一致，否则 dry-run 与实际跑出来的种子不同）；`plan_chain` 的 steps 增加 `seed` 输出，界面能直接核对。
- `web/static/groups.html`：顶栏加「每组种子递增」勾选与「长口播链预设」按钮；每组续接行加「锚点方向」下拉（尾部／头部／引擎默认）；`docPay` / `applyDoc` / `exportOne` / `blockText` / `chainPayload` 全线带上 `exAnchor` 与 `vary_seed`；新增 `applyLongChain()`——一键把 i>0 的组设成「续接原片 + 尾部 + 39 帧」并打开种子递增，隔拍承接不自动做（那会改剪辑点，留给用户取消个别组的「接上一组」）。
- `web/index.html`：两处 postMessage 接收端（「先算一遍」与实跑）把 `vary_seed` 透传给 `POST /api/groups/run`；`app/api/content.py` 原样转发，无需改。
- 子页内容戳 `groups.html?v=20261218caps` → `20261228chain`。

**验证**：
- `pytest tests/unit` 639 项全绿；`ruff check app tests run_tela.py` → All checks passed。
- 新增 `tests/unit/test_chain_extend_spec.py` 15 项（默认 tail / 无帧数也带方向 / head / auto / 未知回落 / 方向排在 no-audio+soft 之前 / 大小写与空格不敏感 / vary_seed 递推 / 关掉不变 / 组内 seed 优先 / `-1` 跳过 / junk base 容错）；`test_chain_carry.py` 三条旧断言按新口径改为带 `:tail`，另补一条 `auto` 保留裸路径。
- 端到端（真调 `plan_chain`）：base seed 100 + 4 组 + `vary_seed=1` → steps 依次 `100 / 101 / 102 / 103`，第 2、3 组 `carry_in` 与 `extend_in` 均为 true；规格串 `:39:tail` / `:39:head` / `:39` 三种都对。
- 页面实测（headless 驱动真实 DOM）：点「长口播链预设」后 4 组 → 后 3 组变为 `mode=extend`、`exAnchor=tail`、`exFrames=39`，`varySeed` 勾选，`chainPayload()` 返回 `vary_seed:true` 且每组带 `extend_anchor`；`blockText()` 的 guide 行输出 `--extend 上一组成片.mp4:39:tail`。
- **未验证**：真机跑整链的量化效果。方向 + 递增种子能否改善 #23 的跨拍曝光/反差，仍需 A/B——等 peng 回答「他那边种子是固定还是递增」「是否每拍都挂 `:tail`」。

**行为变更**：素材组整链的续接默认方向由「隐式取头部」改为「显式 `:tail`」，与 1.0.11 的 UI 续接口径对齐。要旧行为，把该组「锚点方向」选「引擎默认（视频＝头部）」。顶栏「每组种子递增」默认关（`vary_seed` 缺省 false），只有「长口播链预设」会打开它。

**回滚**：`app/chain.py.bak-20261228a`、`web/static/groups.html.bak-20261228a`、`web/index.html.bak-20261228g`、`CHANGELOG.md.bak-20261228b`。

## 行为变更 + 修复（2026-12-28）· 续接锚点显式方向（1.0.11）

**现象**：两件事要分开看。

① issue #23（peng9725）报长口播链跨拍劣化：1344×768、每拍独立任务、beat2–17 手写 `--extend <上一拍>.mp4:39:tail`（**方向写对了**），动作连续但曝光与反差逐拍跳（亮度 43 → 12 → 回拉 40 → 21 → 43 → 31），tail PSNR 40.35–42.31 dB 单步无衰减。核实引擎后确认机制：`:tail` 取的 39 帧不是「条件参考」而是**像素级锚点**——`encode.cpp:472-481` 取尾 39 帧再过一次 VAE encode，`pack.cpp:624-631` 把它们 memcpy 进 `clean_video`、`mask_video` 填 0，去噪每个 step 原样保留。也就是每次 extend 都是一次「H.264 解码 → VAE 往返 → 再编码」，同一批像素在 16 拍里累计往返 15 次；他的 PSNR 只量单步，量不出这个累积。

② 本仓自身缺陷：`_extend_specs()` 只拼 `路径[:帧数][:at=][:no-audio][:soft]`、**不带方向**；引擎 `encode.cpp:384-388` 的 `extend_uses_tail()` 对视频恒返回 false → 裸 `path:N` 取的是**头部** 39 帧。UI 用户以为自己接的是上一段结尾，实际锁的是上一段开头，方向一直是反的。

**根因**：① 本仓 `app/jobkit/uiadapter.py` 的 `_extend_specs()` 从不产出 `:head`/`:tail`（引擎 `options.cpp:497-504` 一直支持，UI 从未暴露）；② `web/index.html` 续接面板只有「路径 / 帧数 / at / no-audio / soft」，没有方向控件；③ peng 那条的根因不在本仓参数层，而在引擎锚点机制（VAE 往返逐拍累加），属上游议题——本仓能做的是先把方向显式化、把可验证路径交给他。

**改法**：
- 后端 `_extend_specs()` 加 `anchor` 字段，白名单 `tail` / `head` / `auto`，未知值回落 `tail`；方向排在 `:at=` 之后、`:no-audio` 之前；只有 `auto` 才不拼（保留旧语义给需要裸路径的场景）。
- `web/index.html` 续接面板新增「锚点方向」下拉（尾部：接上一段结尾 / 头部：接上一段开头 / 引擎默认（视频＝头部）），默认 `tail`；`state.video.extendAnchor` 落默认、`syncExtendOpts` 读回填、`renderCapsRows` 显示、`videoPayload` 提交、中英词条各 4 键。
- 新增单测 `tests/unit/test_extend_specs_anchor.py` 9 项（默认 tail / head / auto / at 顺序 / no-audio + soft / 未知回落 / 仅路径 / latent 路径 / 空值）。

**验证**：
- `pytest tests/unit` 620 项全绿（含新增 9 项与原有 `test_extend_frames` 6 项）；`ruff check app tests run_tela.py` → All checks passed；`compileall` 退出码 0；`test_version.py` 六项一致（`app/settings.py`、`pyproject.toml`、`#appVerTag`、静态资源 `?v=` 全部 1.0.11）。
- 端到端拼装实测：请求体 `{"path":"D:/prev/beat16.mp4","anchor":"tail","frames":39,"at":0,...}` → 规格串 `['D:/prev/beat16.mp4:39:tail']` → 命令行 `['--extend', 'D:/prev/beat16.mp4:39:tail']`；`head` → `:39:head`；`auto` → `:39`（不带方向）。
- 服务重启后页面实测：`#appVerTag` = v1.0.11，下拉三项文本正确、默认值 `tail`，`videoPayload().extend_items` 带 `anchor`。
- **未验证**：引擎侧 A/B。显式 `:tail` 能否实质改善 #23 报的跨拍劣化，需要在真机上跑两条链对比量化。本轮只保证「方向不再取反」，不宣称劣化已解决。

**行为变更**：续接默认方向由「隐式取头部」改为「显式 `:tail`」。升级后同样的操作会拿到与之前**不同**的锚点帧。要保留旧行为，把「锚点方向」改选「引擎默认（视频＝头部）」。

**回滚**：`app/jobkit/uiadapter.py.bak-20261228a`、`web/index.html.bak-20261228f`、`CHANGELOG.md.bak-20261228a`。

## 修复（2026-12-28）· 配置文件类型校验 / 启动日志轮转

**现象**：`POST /api/settings` 传 `{"port":"abc"}` 返回 200，且把字符串 `"abc"` 原样写进 `data/settings.json`。之后 `GET` 回来的 `port` 是 String 类型，`run_tela.py` 与 `tools\stop-tela.ps1` 都靠 `int(load().port)` 取端口——这一处一崩，**下次启动直接起不来、停服脚本也读不出端口**，而界面上没有任何报错。排查时用同一请求实测复现，确认不是理论风险。另一处：`logs\server.out.log` 与 `server.err.log` 纯追加、从不切档，`serve.out.log` 已涨到 1033 KB。

**根因**：① `app/settings.py` 的 `save()` 是裸 `setattr(cur, k, v)`，只判断「字段名存在」，不做任何类型或范围转换；`_coerce()` 的 `known = {k: raw[k] for k in raw if k in Settings.__dataclass_fields__}` 同样只过滤字段名。② `app/api/system.py` 的 `api_settings_post` 直接调 `settings.save(patch)`，`ValueError` 没有出口。③ `tools/start-tela.ps1` 把 stdout/stderr 重定向到固定路径，启动前不做任何体积检查。

**改法**：
- `app/settings.py` 新增 `_as_bool`、`_normalize(key, value)`、`_normalize_patch(patch)`：按 `Settings.__dataclass_fields__` 里该字段的默认值类型推断目标类型——`bool` 优先判（它是 `int` 子类）、`port` 限 1–65535、`gpu_index` 限 0–4096、其余 `int` 要求可转、`float` 非负、`str` 拒绝 dict/list、`extra_model_roots` 必须是数组、`extra` 必须是对象；认不出就抛 `ValueError`。`save()` 最前面调 `_normalize_patch`，非法值在入库前拦住。
- `app/api/system.py`：`api_settings_post` 把 gpu 校验与 `settings.save` 一并包进 `try`，`ValueError` 转 `HTTPException(400, str(bad))`，用户能看到中文原因（如「port 必须是整数」）。
- `tools/start-tela.ps1`：启动前对 `server.out.log` / `server.err.log` 做体积检查，超 2 MB 就 `Move-Item` 成 `.1`（只保一份旧档），并打印「已滚档」。

**验证**：
- `_normalize` 单元自测 29 项全过：该拒的 13 项（`port=abc/70000/0/-1/""`、`gpu_index=abc/-3`、`preview_scale=abc/-1`、`extra_model_roots` 非数组、`extra` 非对象、`llm_auto_analyze=maybe`、`models_dir` 传对象）全部抛 `ValueError`；该过的 16 项（含 `" 8080 "` 去空格、`17861` 数字/字符串两路、`1` 转 `1.0`、`"true"/"off"/0` 转布尔、数组去空项）类型与值都对。
- API 实测：`port=abc`、`port=70000`、`port=0`、`gpu_device=abc`、`preview_scale=abc`、`bool=maybe` 六个非法请求全部 400；`port=17861`、`bool=true`、`scale=1.0` 三个合法请求全部 200。400 返回体为 `{"detail":"port 必须是整数"}`。
- 日志轮转实测：把 `server.out.log` 造到 3.03 MB 后启动，脚本打印「日志超过 2 MB，已滚档」，`.1` 为 3.03 MB、新档 0.1 KB。
- `ruff check app tests run_tela.py` → All checks passed；`pytest tests/unit` 611 项 5.4 秒全绿；`import run_tela, app.settings, app.api.system` OK。
- 配置文件复检：`port = 17861 (Int64)`，服务 `1.0.10` 正常。

**回滚**：`app/settings.py.bak-20261228d`、`app/api/system.py.bak-20261228d`、`tools/start-tela.ps1.bak-20261228d`。

## 修复（2026-12-28）· 运行环境脱离外部运行时 / 停服脚本兼容搬迁态

**现象**：`tools\start-tela.ps1` 打印「解释器：`.venv\Scripts\python.exe`」，但服务进程实际加载的基座是 `...\sandbox_runtime\bases\ca52cca8393ceb2a8741a52854fa7fa0\python`（助手沙箱里的 Python）。工程一旦离开这台机器、或外部运行时目录被清理/升级，`.venv` 内的标准库失去来源，服务直接起不来。另一面：把 `.venv` 挪走后 `tools\stop-tela.ps1` 报「缺少 .venv，读不到配置里的端口」并 `exit 1`——搬迁态能启动却停不掉。

**根因**：① `.venv` 当初是用外部运行时的 Python 建的，`pyvenv.cfg` 的 `home` / `executable` / `command` 全指向 `sandbox_runtime\bases\<id>\python`，`sys.base_prefix` 同理；`start-tela.ps1` 只是优先取 `.venv`，逻辑没错，错在 venv 的基座不在工程内。② `stop-tela.ps1` 读端口只认 `.venv\Scripts\python.exe`，没有 `runtime\python` 回退分支。

**改法**：
- 把外部运行时那份 CPython 3.13.16（343.9 MB / 6668 文件）整体复制到工程 `runtime\python`，作为工程自带运行环境。
- 用 `runtime\python\python.exe -m venv .venv` 重建虚拟环境，装 `requirements.txt`；重建后 `pyvenv.cfg` 与 `sys.base_prefix` 均指向 `runtime\python`。旧的沙箱挂靠版 venv（72.3 MB / 2069 文件）已送回收站。
- 同时给 `runtime\python` 自身装一份运行依赖，使「删掉 `.venv` 直接跑」这条路也成立（配合 `start-tela.ps1` L21-25 已有的两处回退）。
- `tools\stop-tela.ps1` L8-14 补同样的回退：先认 `.venv`，无则认 `runtime\python`，两者皆无才报错退出，提示文案同步改为「缺少 .venv 与 runtime\python」。
- `.gitignore` 追加 `/runtime/`：该目录属体积物，不入版本库；发布用便携包由 `tools\build-portable.ps1` 从 python.org embeddable 包另建，与本目录互不覆盖。新增 `runtime\README.txt` 说明结构、启动优先级与重建方法。

**验证**：
- `.venv` 态启动：`start-tela.ps1 -NoOpen` 1 秒起，`/api/status` = 1.0.10，进程路径为工程内 `.venv` + `runtime\python`，`sys.base_prefix` = `<工程根>\runtime\python`。
- 搬迁态启动（临时把 `.venv` 改名为 `.venv-hold`）：脚本自动落到 `runtime\python\python.exe`，1 秒起服务、version 1.0.10。
- 搬迁态停服（原 bug 点）：`.venv` 不在时 `stop-tela.ps1` 正确读出端口并停掉进程，端口释放。
- 接口实测：`/`、`/api/status`、`/api/task`、`/api/queue`、`/api/history`、`/api/settings` 均 200；四个静态资源 `/ui/static/pighoush/{pig,next-ui}.{css,js}?v=1.0.10` 均 200 且带 `Cache-Control: must-revalidate, no-cache`。
- `import run_tela` 退出码 0；`logs\server.err.log` 仅 4 行正常启动日志。
- 未验证：`tools\build-portable.ps1` 的便携包构建未在本轮重跑（其 runtime 走 python.org embeddable，与本次改动无交集）。

**回滚**：`tools\stop-tela.ps1.bak-20261228c`、`.gitignore.bak-20261228c`；`runtime\` 目录可整体删除，`runtime\python\python.exe -m venv .venv` 可随时重建。

## 修复（2026-12-28）· 静态资源版本 / 引擎失败原因 / 原子写重试 / 日志降噪

**现象**：升级到 1.0.8–1.0.10 后，`web/index.html` 引用的四个静态资源仍带 `?v=1.0.7`；`/ui/` 有 `_ui_revalidate` 的 `no-cache` 兜着，多数机器看不出差异，但缓存键与版本对不上，这层兜底等于白设。排查期另发现两处隐患：引擎崩溃时界面只回显「退出码 N」，用户分不清是自己参数错还是引擎坏；`data/history.json` 有一次 `WinError 5` 让整个请求 500。

**根因**：① 发版只改三处联动版本号，漏了 `index.html` 静态资源的 `?v=` 查询串（L2804 / L2805 / L18309 / L18310）。② `app/runtime.py` 失败分支只写 `f"引擎退出码 {rc}，详情见日志"`，引擎日志里已经打出的可读病因没被带出来。③ `app/atomicio.py` 的 `os.replace` 在目标文件被瞬时占用时抛 `PermissionError`，无重试。④ `serve.err.log` 里 72 条 `ConnectionResetError 10054`，来自 asyncio proactor 的 `_call_connection_lost`，是浏览器关页面/刷新的常态收尾，被默认异常处理器当异常打了整段 traceback。

**改法**：
- `web/index.html`：四处 `?v=1.0.7` → `?v=1.0.10`。
- `app/runtime.py`：新增 `_exit_reason(rc)`，从 `LAST_RUN_LOG` 尾部 40 行挑第一条含 `error / invalid / failed / exception / must be positive / no such / cannot / unable / denied` 的行，跳过 `→`、`loading`、`step`、`[tela:perf]`、`plan`、`stages`、`cache`、`model`、`schedule` 等进度行；挑不到退回「详情见日志」，超 300 字符截断。失败分支改调它。
- `app/atomicio.py`：新增 `_replace_with_retry(tmp, target)`，`os.replace` 命中 `PermissionError` 时退避重试 5 次（50 / 100 / 200 / 400 ms 递增），仍失败抛出，不静默吞。
- `app/main.py`：新增独立 startup 钩子 `_quiet_transport_noise`，给事件循环装 `_conn_reset_tolerant`——`ConnectionResetError / ConnectionAbortedError / BrokenPipeError` 及 `_call_connection_lost` 回调引起的上下文直接吞掉，其余交回默认处理器。

**验证**：
- `pytest tests` 全绿；此前唯一红的 `tests/unit/test_version.py::test_static_refs_all_carry_cache_busting_version` 已转绿。
- `atomicio` 行为自测：模拟前两次 `PermissionError` → 第三次成功（重试 3 次、文件内容正确）；模拟 5 次全失败 → 正确抛出、尝试 5 次。
- `app.main` 导入通过，startup 钩子 2 个。
- 未验证：真实浏览器端缓存行为（需下次启动服务后手工确认）；`_quiet_transport_noise` 只在下次重启后生效，本轮未重启服务。

**回滚**：`web/index.html.bak-20261228b`、`app/runtime.py.bak-20261228b`、`app/atomicio.py.bak-20261228b`、`app/main.py.bak-20261228b`。

**顺手清理**：60 个历史 `*.bak-*` 送回收站（按「备份只保两级」保留 `20261228a` / `20261228b` 两批 6 个）；`_dist` 7 文件 671.8 MB 直删（1.0.7 打包产物，已发 Release 可重建）。


## 验证（2026-12-28）· 超分 engine 档 spill 崩溃 A/B 实证：官方 0.6.1 复现，#579 修复版通过

**现象**：超分走 engine 档（`relayvsr`）对视频做 canvas 重绘时，引擎在 `upscaler deloaded base generator (release_vram): upscaler_deload_base_mib=22728 free_vram_mib=31371` 之后紧接着一行就报 `tela: checked_rgb_bytes: dimensions must be positive` 退出，没有产物、也没留可读的错误码。现场是 12-26 23:50 那次（`logs\v061_relayvsr.log`，608x352 / 22 帧 / denoise 1.00 / mask=yes）。用户口径：「超分一选引擎档就崩」。

**根因**：在引擎侧，不是 Tela 传参。`app\upscale.py` 下发的 `prompt` / `seconds` / `mp` / `steps` / `size` / `upscaler` / `upscale_scale` / `canvas` / `denoise` 全是引擎支持的参数。`native/src/engine/engine.cpp:664-667` 先把 `stage1_spill_sink->ranges()` 用 `std::move` 搬进 `xfer.spilled_ranges`，下一行才读 `stage1_spill_sink->frame_count()`；而 `native/src/engine/media.h:173` 的 `frame_count()` 就是 `return static_cast<int>(ranges_.size())`，被 move 走之后恒为 0，这个 0 一路传到 `engine.cpp:212` 的 `os::checked_rgb_bytes(frame_count, height, width)` 抛错。触发条件与 CLI / serve 无关：`engine.cpp:626-636` 只看三个能力位（配了超分器、pipeline 支持 streaming sink、超分器支持 streaming source），满足就建 `SpillFrameSink`。本机容易命中还有一层概率因素：host RAM 分层判得保守，127.9 GB 物理 / 119.7 GB 可用的机器上仍打 `[tela:perf] event=weight_spill reason=tight_host_ram impact=nvme_stream`，把 stage1 帧真落到 NVMe。

**改法**：本段**零代码改动**，只把「修好了没有」实证钉死；修复本体是上游 PR #579（`engine.cpp:666-667` 先取 `frame_count()` 再 move）。

**验证**：本机 4080S，同一条 `render` 命令只换 exe。命令骨架为 `tela render --checkpoint minimax_h3_ref2va_pruned_int8_convrot --text-encoder qwen3vl_32b_minimax_h3_int8_convrot --quant dit=int8 --quant vae-video-dec=int8 --vram-budget 28gb --steps 8 --cfg 1.0 --size 608x352 --frames 22 --canvas <608x352 / 73 帧素材> --denoise 0.15 --upscaler relayvsr_x2_lightx2v_int8_convrot.safetensors:x2 --spark on --prompt @<提示词文件>`。

- 官方 `engine\tela.exe`（0.6.1，12-25 20:44）：exit=1，日志停在 `checked_rgb_bytes: dimensions must be positive`，无产物，墙钟 31.7 s。
- 修复版 `H:\DevTools\tela-build\build577\tela.exe`（#579 编译产物）：exit=0，出片 `1216x704 / 22 帧 / h264 / 0.92 s`（608x352 的 2x，超分确实生效），墙钟 63.1 s；日志出现 `[tela:perf:warn] upscaler_stage_spilled(x1: StageTransfer frames spilled to disk to stay under host RAM cap)`，证明本次真走进 spill 分支、不是绕开了它。这一行也是 A/B 是否有效的判据：官方那侧缺这行，因为它在告警之前就崩了。

**未验证**：只在 4080S / int8 / relayvsr x2 / 22 帧单点实测，未覆盖 SeedVR2 权重（本机没有）、x4 长片、多卡与 sm_120。

**回滚**：本段只动本文档；`engine\tela.exe` 与 `tela.dll` 保持 0.6.1 未被替换（A/B 用独立 `build577` 目录跑），本地没有回滚动作。若要停在上游修复版，覆盖 `engine\` 之前先备份原 exe 与 dll。

## 发布（2026-12-28）· 补齐 v1.0.8 / v1.0.9 / v1.0.10 的 tag 与 Release + 桌宠补丁包独立仓 + 技能日志同步

**背景**：1.0.8 / 1.0.9 / 1.0.10 三段代码早已提交并推上 main，但只 commit 没打 tag——远端 tag 列表停在 `v1.0.7`，发布页最新也停在 `v1.0.7`，于是「发布页显示新版本、能下的还是旧包」这个老毛病（`v1.0.3` / `v1.0.4` / `v1.0.6` 都这么漏过）在 1.0.8–1.0.10 上重演了一次。同时桌宠补丁包只有工程目录这一份，没有异地副本；技能侧 `app-log.md` 也还没进 `PigHoush-Skills`。

**做法**：

- tag：`v1.0.8 → b7efc4b`、`v1.0.9 → 43c594c`、`v1.0.10 → 37e77f6`，沿用既有 lightweight 形态（`v1.0.7` 的 `cat-file -t` 也是 `commit`，非 annotated），`git push origin v1.0.8 v1.0.9 v1.0.10` 一次推完。
- Release：正文取本文件对应三段，按「一句话主题 + 要点列表 + 未验证项」写；本机 `gh` CLI 未安装，走 REST `POST /releases`，token 由 `git credential fill` 现取、只留在变量里不落盘。
- 补丁包独立仓 `PigHoush/Tela-Pets-Patch`（private / main）：首个快照 23 个文件——两个入口 bat、两个内核 ps1、`install.ps1` / `uninstall.ps1` 包装层、`patch\` 八件、`pets\` 三件示例素材、`assets\` 三件说明书配图、`README.md`、`使用说明.html`。`.backup\`（96 文件 / 29.6 MB）与 `*.bak-*` 进 `.gitignore` 不入库。
- 技能日志同步：`tela-minimaxh3/references/app-log.md` 走 `PigHoush-Skills` 仓自带的 `sync-skills.ps1` 镜像 → 提交 → 推送，本次快照带入 12-27 五段（a–e）与 12-28 八段（a–h）。

**新踩的坑**：本机 `core.autocrlf = true`，`git add` 时会把 bat 的 CRLF 转成 LF 入库——首次提交后两个 bat 的 blob 分别只有 1155 / 1472 B（工作区是 1191 / 1511 B），相当于把「LF-only 被 cmd 拆断」那个坑又埋回仓库里，谁 clone 下来都可能复发。补 `.gitattributes` 的 `*.bat -text`（外加 gif/webp/png 标 binary）后用 `git add --renormalize .` 重新规范化，blob 回到 1191 / 1511 B 才算对。**判据：`git ls-tree -l -r HEAD` 里 bat 的字节数必须等于工作区字节数。**

**验证**：远端 tag 列表 `v1.0.0 … v1.0.10` 连续无断档；三个 Release 均返回 `html_url`、`draft=false`；`PigHoush/Tela-Pets-Patch` 回读 `private=true / default_branch=main`，`git ls-tree -l -r HEAD` 24 项（含 `.gitignore` / `.gitattributes`），bat blob 字节数与工作区一致，工作区 `git status` 干净；`PigHoush-Skills` 由 `18e9095` 推到 `7a09ee2`，diff 只动 `app-log.md`（+214 行）与 `engineering-log.md`（+157 行），无删除项。**未验证**：补丁包仓没有从零 `clone` 到新目录再跑一次装/卸——首版无 Release，这一步留到下次改补丁时一并验。

**回滚**：tag 用 `git push origin :refs/tags/v1.0.8`（1.0.9 / 1.0.10 同理）；Release 用 `DELETE /repos/PigHoush/PigHoush-Tela/releases/<id>`；补丁包仓两个提交 `aa10488`（初始化）+ `9911c0f`（bat 行尾修正），整仓可直接删、本机目录不受影响；技能快照回滚到 `18e9095`。本段只动文档，代码零改动，`web/index.html` 与三处版本号仍是 1.0.10。

## 界面（2026-12-28）· 桌宠（电子宠物）改走独立补丁包：不占主线版本号，任意版本可装

**定位调整（12-28）**：12-27 那版是直接改主线——新增 `app/pets.py`、`app/api/pets_api.py`，`app/main.py` 挂 router 与 `/pets`，`app/paths.py` 加 `PETS`，`web/index.html` 加三段，版本号升到 1.0.11。用户随后要求「这个功能单独做一个不限版本都可以安装的补丁包，不要跟主线走」。于是把 1.0.11 整版撤回：三处版本号回 1.0.10、`web/index.html` 回 `bak-20261227f`、`app/main.py` 去掉 `pets_api` 导入 / `include_router` / `/pets` mount 三处、`app/paths.py` 去掉 `PETS` 常量与 `ensure_dirs` 里的那一项，两个模块文件移出工程。功能改由工程外的补丁包提供：与工程同级的 `Tela-Pets-Patch` 目录。

**补丁怎么做到「不限版本」**：注入器 `patch/inject.py` 不认行号也不认版本号，只认三处结构性锚点——`</head>` 前、`</body>` 前、设置弹窗 `.modal-f` 前；注入的每一段都用注释标记自证（`<!-- tela-pets-patch:style -->` / `:settings` / `:stage` / `:script`），后端只在 `app/main.py` **末尾**追加一段（`from .api import pets_api` + `include_router` + `mount /pets`，整段 try/except 包住，补丁坏了不拖垮主程序）。补丁自带的 `pets.py` 用 `PETS = ROOT / "pets"` 自己算目录，不改主线 `app/paths.py`，所以卸载后主线文件是原样。安装 / 卸载都幂等：重装走「整段替换」，卸载按标记原样删段、两个模块文件挪进补丁包 `.backup/` 下、素材 `pets/` 保留。Tela 升级覆盖 `index.html` / `main.py` 后补丁会失效，重跑一次安装脚本即可回装（已验证重装走 replaced 分支，不重复插段）。

**首装实测发现并修掉一个真 bug（12-28 00:45）**：`#petStage` 那条规则里 `filter:drop-shadow(0 10px 18px rgba(0,0,0,.45)` 少了一个右括号，CSS 解析在此处出错，把紧随其后的 `#petStage.on{display:block}`、`#petStage img`、`#petBub`、`#petClose`、`.pet-repo-*` 全部一起吞掉。结果是浮层 `class="on"` 却 `display:none`——接口、DOM、状态一切正常，屏幕上就是什么都看不到。这一条在 12-27 的 1.0.11 主线版里同样存在（同一份 CSS 字符串），也就是说那一版其实从未真的显示过。已补右括号并重新注入（补丁包 `patch\front\front_css.css` 同步更新），修后实测 `display=block`、`filter=drop-shadow(rgba(0,0,0,.45) 0px 10px 18px)`、浮层 rect 492×320 落在视口内、`#petImg` `/pets/leader.webp` 220×143 加载完成。HTML 是每次请求现读，改完刷新页面即生效，不用重启服务。

**入口与可搬迁（12-28 追加）**：用户要求「做成拷贝到别的地方都可以用的，用法直接放 PigHoush Tela 根目录」。做法：① 新增 `安装桌宠补丁.bat` / `卸载桌宠补丁.bat`（内容全 ASCII + `chcp 65001`，转调 ASCII 名包装 `install.ps1` / `uninstall.ps1`，再调回内核 ps1；双击跑完停在 `Press any key`）。② 工程定位抽成 `patch/findroot.ps1` 的 `Find-TelaRoot`，顺序为 `-Root` → `TELA_ROOT` → 补丁包自身往上四层 → 隔壁 `PigHoush Tela` / `Tela` → 当前目录 → 本机历史位置；给了 `-Root` 就独占，指错直接失败，不会偷偷装到别的工程。③ bat 自身多路径找补丁包（同目录 / 同目录下 `Tela-Pets-Patch`、`pets-patch` / 上级与上上级的 `Tela-Pets-Patch`），把工程目录拖到 bat 上即当作 `-Root`。④ 五份 ps1（含 `findroot.ps1`）统一转 **UTF-8 with BOM**——Windows 自带 PowerShell 5.1 读无 BOM 的中文脚本会乱码。⑤ 两个 bat 另复制一份到工程根目录，双击即从根目录装/卸。

**顺带修掉的缺陷**：原探测段 `Join-Path $Root 'web\index.html'` 遇到不存在的盘符（手滑写 `-Root Z:\nope`）会抛 `DriveNotFoundException`、刷一屏红色错误；改为先 `Resolve-Path` 再探测，只回一句「找不到工程目录，用 -Root 指定」。

**验证**：四条通路实测全部 `replaced`、退出码 0——补丁包内 bat、工程根目录 bat（经 `..\Tela-Pets-Patch` 命中）、整包拷到 `%TEMP%` 后跑（自动落到历史工程）、把工程路径当 `%1` 拖进来；错误分支 `-Root Z:\nope` 回「找不到工程目录，用 -Root 指定」、退出码 1，中文不乱码。临时副本已删。本轮未改主线任何文件（补丁包在工程外，工程内只多了两个 bat 入口）。

**补丁包说明书（12-28 追加）**：补丁包根目录新增 `使用说明.html`（单文件自包含，配套 `assets\` 里设置弹窗截图 + 示例宠物动图），七节：三分钟装好 / 补丁包放哪（三种摆法与六步定位顺序）/ 宠物怎么玩 / 桌宠仓库（按钮、格式与手放规则）/ 命令速查与装-卸动了哪些文件 / 常见问题（装完看不到、Tela 升级后失效、卸载不重启仍显示等）/ 目录结构。同时发布了一份在线版供手机端查看。内容按实际实现写，未写的（如拖动与点击手感）不编。

**桌宠仓库「字贴左」修正（12-28 追加）**：用户截了设置弹窗里「桌宠仓库」那块的图，反馈「这些字太贴近左边了」。量 DOM 得到真相：注入段的锚点是 `.modal-f`（弹窗页脚）前，所以整块被插在 `.modal` 的直接子级上，而真正的滚动内容区 `.modal-b`（`padding:18px 20px`）是它的**前面一个兄弟**——段落在内容区之外，既拿不到那 20px 内边距（标题左边距实测 0px，紧贴弹窗左缘 731），又把内容区高度顶掉一块（弹窗内固定占 210px 且不随内容滚）。改法：给段容器加 `id="petRepoWrap"`，前端脚本里加 `petMountRepo()` 把它 `appendChild` 进「含『模型目录』的 `.modal-b`」末尾，并在点到「设置」按钮后再挂一次兜住懒渲染。改后实测：父级 `modal-b`（`padding:18px 20px`、`overflow:auto`），标题左边距 21px 与其它分区对齐，容器是内容区最后一个子元素（进滚动流，scrollHeight 2526 > client 872），三个按钮同一行（导入动图 x=752 / 刷新 829 / 收起桌宠 882）、宠物行 `display:flex / direction:row`、高度滑杆 400px 宽。改前两份前端文件备份在补丁包 `.backup\20261228-010546-repo-margin\`，重注入的原文备份在 `.backup\20261228-010558\`。HTML 每请求现读，刷新即生效，未重启服务、未重启渲染。

**（以下为 12-27 那一版的内容与实测，功能本身没变）**

**现象**：用户拍了段视频（棕皮沙发上举绿色道具枪、结尾指镜头，960×720 / 24fps / 121 帧 / 5.04s），要求「把这个视频人物部分抠图出来，做成 GIF 放在 tela 里面作为类似电子宠物那种小插件，循环播放的，设置里面做个小仓库」。Tela 此前没有任何常驻动画层，`web/static` 只有品牌资源，`app/api` 下没有素材型小仓库，设置弹窗只有目录 / 显卡 / 显存 / LLM 四类配置。

**根因**（属新能力）：素材侧的难点不在工程侧而在抠像路线。MediaKit `matte-portrait-video` 的 WEBM、MOV 两次输出下载后都是 h264 yuv420p、不带 alpha、画面仍是原片，只有 `--format MP4 --background-color green` 给真抠像；而绿底直接 chromakey 会连白 T 一起削成半透明，rembg 的 `u2net_human_seg` 抠人干净但把手里那把枪整块丢掉（alpha 图只剩手臂）。两条都不能直接用。

**改法**：

- 素材（离线工序，不进仓库代码）：绿底版逐帧转 RGBA——`d = ‖rgb − #0AA642‖`，`(d−9)/24` 做 alpha 渐变，1 px 腐蚀 + 0.7 px 羽化；despill 只压 G 通道 `G = min(G, max(R,B)×1.04+4)`；取 2.25–5.04 s（帧 54–121，68 帧）、裁到膝上、缩到 220×143；末尾 8 帧与前 8 帧线性交叉淡化做无缝循环，15 fps 出 60 帧。产出 `pets/leader.gif`（601,399 B）与 `pets/leader.webp`（335,976 B）。
- 后端：新增 `app/pets.py`（扫 `pets/`：同名 webp 优先、gif 兜底、可选同名 json 存显示名；状态存 `data/pets.json`）、`app/api/pets_api.py`（`GET /api/pets`，`POST /api/pets/state|active|import|rename|delete`）；`app/main.py` 挂 `pets_api.router` 与 `app.mount("/pets", ...)`；`app/paths.py` 加 `PETS = ROOT / "pets"` 并纳入 `ensure_dirs()`。导入按文件头嗅探 GIF/WebP/PNG（不信扩展名），上限 16 MB；删除不写系统回收站，只挪进 `pets/.trash`。
- 前端（只动 `web/index.html`）：右下角 `#petStage` 常驻层（`--pet-h` 控高度、3.6 s 上下 4 px 呼吸、可拖动并回存坐标、点一下说一句话、hover 出收起键、`z-index:700`）；设置弹窗新增「桌宠仓库」分区——导入动图 / 刷新 / 显示桌宠、清单（缩略 + 显示名 + 格式·体积·像素尺寸 + 启用 / 删除）、70–320 px 高度滑杆。

**验证**：`app/pets.py` 在临时目录自测 11 项全通过（空仓库、dataURL 导入、同名自动 `-2`、height 999 夹到 420、坏值忽略、改名、删除挪进 `.trash` 且 active 落到剩余第一只、非图片按文件头拒绝）；`web/index.html` 10 个内联 script 块 `node --check` 全通过；（当时）版本号三处同步 1.0.11，现已撤回 1.0.10，本功能不再占用主线版本号。重启后的接口与页面实测见下面「实测量」一节（当时是主线内置形态；补丁形态的重装幂等与跨版本注入另测，见本节开头「定位调整」）。

**实测量**：等渲染队列空闲 90 s 后 `tools\stop-tela.ps1` + `tools\start-tela.ps1 -NoOpen` 重启（未抢占在跑的片子）。`GET /api/pets` → `items=1 / active=leader / enabled=true / height=150 / url=/pets/leader.webp / fallback=/pets/leader.gif / bytes=335,976 / name=举枪领导`；`/api/status` 回 `1.0.11`；`GET /` 916,344 B，含 `id="petStage"` 与 `id="petRepoList"`；headless Edge 渲染后 `--dump-dom`：`#petStage` 为 `class="on"`、`style="--pet-h: 150px; right: 18px; bottom: 104px;"`，`#petImg` 的 `src=/pets/leader.webp`、`data-fb=/pets/leader.gif`；设置弹窗「桌宠仓库」实渲染一行：46×46 缩略 + 举枪领导 + 当前徽章 + `WEBP · 328 KB · 220×143` + 已选 / 删除。踩坑两处：① `.modal-b > div` 那条全局规则把仓库行压成竖排、缩略图不受尺寸约束，最终把行与缩略的 flex/尺寸改成内联样式才稳；② headless Edge 截图拍不出带 `filter: drop-shadow` 的 fixed 浮层（与 v1.0.10 那条抽屉截图失效同一现象），浮层是否启用改以 dump-dom 为准。未验证：真实浏览器里的拖动、点击说话、hover 收起键手感。

**回滚**：主线撤回桌宠后的状态以 `web\index.html.bak-20261227f`（1,018,845 B，= 1.0.10）、`app\main.py.bak-20261228a`、`app\paths.py.bak-20261228a` 为准；带桌宠的主线版本留在 `web\index.html.bak-20261227g`。补丁侧卸载走 `Tela-Pets-Patch\卸载桌宠补丁.ps1`（按标记删段，模块移进补丁包 `.backup/`）。

## 界面（2026-12-27）· v1.0.10 提示词页签接上入队自动攒 + 队列页签卡片化 + 加载指示换成品牌 logo 旋转

**现象**：任务中心「提示词」页签两段（本次会话 / 收藏）永远是 0 条，看着像坏了；队列页签里的排队项还是老的窄行，跟历史卡不是一个长相；任务条的加载环是通用蓝色圆环，任务中心活跃卡那个在皮肤下被压成小方块。用户原话「进度条前面的圈圈以及列队前面的正方形旋转，都换成品牌logo缩小在转试试」。

**根因**：① 提示词页签只有读与删的接线——前端 `qcPromptRow()` / `qcCopyPrompt()` 会 GET `/api/prompts`、DELETE `/api/prompts/temp|saved/{id}`，但全工程没有一处调用 `POST /api/prompts/temp`（`api_prompts_temp` 定义在 `app/api/library_api.py:136` 却没有调用方），`data/prompts.json` 从 12-21 起一直停在 `{"temp":[],"saved":[]}`；收藏只能从「本次会话」点 ★ 得来，源头空着，收藏栏也就永远空。② 队列页签的 `qcQueueRow()` 仍是 `.qc-row` 单行拼装，没沿用历史卡的 `.qh-*` 三段式。③ `.qc-spin`（`web/index.html` 约 2061 行）本是 13px 圆形描边环，而 `html.ph-ui *{border-radius:3px !important}` 只在白名单里给 `.qc-ico` / `.qc-dot` / `.knob` / `.avatar` / `.spinner` 放回圆形，`.qc-spin` 不在名单内，圆环被压成 3px 圆角方块。

**改法**：① `app/runner.py` 新增 `_note_prompt(kind, text)`，在 `enqueue_video()` 返回前调用——视频 / 图片 / 换人 / 重跑四个入口都走这一个函数，入队成功即把 `effective["prompt"]` 记进临时栏；整段吞异常，写提示词失败不影响入队。② `app/store.py` 的 `prompt_add()` 加同正文合并：空白归一后正文相同的旧条目先摘掉再插新的（置顶），避免重跑 / 连跑把同一段词刷成几十条；临时栏上限仍是 200。③ `web/index.html` 详情弹窗「复制提示词」右侧新增「★ 收藏」，`qdSavePrompt()` 直接 `POST /api/prompts/saved` 并刷新页签，收藏不再只能从临时栏点星。④ 队列页签 `qcQueueRow()` 重写为 `.qh-*` 三段式卡片（左侧 64px 序号块 + 标题 / 元信息 / 三项参数 / 提示词预览 + 底部四枚按钮），`#qcQueueList` 由 `.qc-card` 换成 flex 列 + 8px gap；队列项没有 `output_url`，缩略位放序号而不是首帧。⑤ 新增 `.logo-spin`（20×14，按 logo 原始 1600×1111 比例，`icon-white.png` 做背景、contain 居中、0.95s 匀速转，边框与圆角清零），主面板任务条 `#tskSpinBox`（`.spinner`）与活跃卡 / 整链条（`.qc-spin`）同时挂上；浅色皮肤由 `html[data-pighoush="light"] .logo-spin` 换成 `icon.png`，否则白图标在浅底上等于隐形。

**验证**：`prompt_add` 单测（落盘指到临时文件、不碰真 prompts.json）：同文合并成 1 条并置顶、重复收藏合并 1 条、塞 205 条后临时栏留 200、`_note_prompt` 空词跳过、非空写入且 `kind=video`，全部通过；真 `data/prompts.json` 仍为 32 B。前端 9 个内联 script 块逐个 `node --check` 通过（最大块 497,224 字符）。内置浏览器实读：`#tskSpinBox` 与活跃卡 `.qc-spin` 均为 20×14、背景 `icon-white.png`、动画 `qcsp 0.95s infinite`、边框 0；把 `data-pighoush` 切 `light` 两张背景变 `icon.png`、切回 `dark` 恢复。未验证：重启后入队自动攒这一条要等下一次真实入队才看得到；队列卡片观感要等有排队项才目视。注：内置浏览器截图对该页抽屉与浮层画不出（DOM 侧 `getBoundingClientRect` 证明浮层 703×848 覆盖视口仍截不到），logo 外观改用 headless Edge 同款 CSS 渲染对照图交用户确认。

**回滚**：`web/index.html.bak-20261227e`（1,017,104 B）、`app/runner.py.bak-20261227e`、`app/store.py.bak-20261227e`；队列卡改动前备份 `web/index.html.bak-20261227d`。

## 界面（2026-12-27）· v1.0.9 任务中心历史卡重排（首帧缩略 + 三项参数单行 + 按钮收底）+ 详情弹窗导出提示词与参数

**现象**：历史里 65 条全是纯文字行，肉眼认不出哪条是哪条片子；参数与按钮全挤在同一行，抽屉一窄就折到第二行，按钮条吃满右侧又把标题压成省略号。用户原话「视频要出现首帧图，相应参数排列好一点，所有按钮放在底部，这样就不会浪费空间」；随后两道收敛指令「去掉步数、CFG、窗口、LoRA、画幅」「剩下三项参数，直接一行就可以搞定啦！」；最后追加「详情里面，多加一个功能，可以导出提示词和参数」。

**根因**：`qcHistRow()` 原样拼 `.qc-row` 单行——时间、标题、8 个参数 chip、6 枚按钮同处一条 flex，而 `.qc-row` 是 `display:flex;align-items:center;gap:8px` 且没有换行与宽度约束，抽屉 420px 宽时必然折行；`/api/history` 其实一直回 `output_url`（`/media/videos/xxx.mp4`），前端从未取用它，所以历史里一直没有画面；详情弹窗只有「复制参数」/「复制提示词」两键，没有文件级导出。

**改法**（只动 `web\index.html`，无后端改动、无接口变更）：

- 样式：新增 `.qh-*` 块（紧跟 `.qc-sw.on i::after` 之后），`#qcHistList` 特化成 flex 列 + 8px gap、去掉 list 边框；`.qh-item` 三段式（左 96×66 缩略 / 中标题 + 元信息 / 底操作条）。`.qh-thumb` 底色用 `var(--soft)`、占位字色 `var(--ink-3)`，不硬编码 `#0b0e13`，浅色主题下不留黑底。
- 首帧：`qhThumb(it,durTxt)` 视频条目用 `<video preload="metadata" muted>` 直接吃 `output_url`（首帧即封面），图片条目走 `<img>`，右上角叠时长角标。为不让 65 条一起拉片头，`qhLoadThumbs(box)` 用 `IntersectionObserver`（rootMargin 160px）把 `data-qh-src` 延迟赋给真实 `src`，挂上即 unobserve。
- 参数收敛：`qhSpec(it)` 只出三项——帧数 / 时长 / 种子（无种子时改显底座）；`.qh-spec` 由网格改 `display:flex;flex-wrap:wrap;gap:2px 14px`，三项单行横排。
- 操作条：播放 / 详情 / 套用 / 重跑 / 素材组（仅视频）/ 移除，统一下移进卡片底部一行，`移除` 用 `margin-left:auto` 靠右。
- 导出：`.modal-f` 里「复制参数」右侧加「⤓ 导出」；新增 `QD_EXPORT_ORDER`（约 40 键优先输出序）与 `qdExport()`：合并 `params` 与 `ui_params`、`seed` 覆盖、剔除 `prompt`，输出一个 txt 三段（记录元信息 / 提示词全文 / 参数按优先级其余按字母序，跳过 `auto`/`none`/空值），`Blob` + 隐藏 `<a download>` 触发下载，4s 后 revoke；文件名 `提示词与参数_<成片名>_<MMDDHHmm>.txt`。

**验证**：

- `node --check` 抽最大内联 script 块（497,224 字符）通过。
- 页面实测：65 条历史全渲染为卡片；视频条目 `videoWidth=1344 / videoHeight=768 / readyState=4`（首帧确实加载）；图片条目 8 个走 `<img>`；无产物占位 0；点卡片开详情 `display:flex`、`qdBody` 7,229 字符、无 error 事件。
- 导出实点一次：落盘 17,262 B（`提示词与参数_vid_1227_213732_438_226f_1344x768_subject_definitionsSub_12272144.txt`），头部字段齐、提示词全文完整、参数段逐行核对（`checkpoint` / `lora` / `lora2` / `text_encoder` / `steps` / `cfg` / `seed` / `aspect` / `frames` / `window_*` / `ref_items` 均在，`auto` / `none` 项已跳过）。
- **未验证**：队列页签仍是旧 `.qc-row` 单行样式（本轮未动）；导出按钮未加 `data-i18n`，英文界面下文案仍为中文；抽屉主体的视觉验收由用户在本机刷新页面完成（内置浏览器 `tab.screenshot()` 对该抽屉只画得出顶部 tabs 条）。

**回滚**：`web\index.html.bak-20261227c`（1,016,122 B）；版本号三处（`app\settings.py` 的 `VERSION`、`pyproject.toml` 的 `version`、`web\index.html` 的 `appVerTag`）由 1.0.8 → 1.0.9，`app\settings.py` 侧备份 `app\settings.py.bak-20261227`。

## 功能（2026-12-27）· v1.0.8 设置页新增「上游引擎」面板，工具内直接更新引擎二进制

**现象／背景**：用户提出「更新功能现在只更新我们自己的版本，能不能把上游引擎一起更新」。第一轮我先给了「另起模块、只读版本 + 直链、替换仍交给用户」的保守方案，用户否掉手动替换（原话「不手动替换，用工具」）。手动替换之所以不能作为交付路径，是因为引擎包与现网布局不是一一对应：包内是 `bin\` + `assets\ presets\ include\ lib\`，现网 `engine\` 是扁平的（`bin\*` 要平铺进去，四个子目录整体覆盖）；包内**不含** `ffmpeg.exe` / `ffprobe.exe`，手动清空目录再解压会把这两个一起删掉（各 217 MB，工程里没有第二份）；服务开着时 `tela.dll` 被占用，会在「exe 已换、dll 没换」这种半截态上留下一个起不来的引擎。

**根因**（原来只有一个更新通道的直接原因）：`app/updater.py` 的文件头把可覆盖范围写死成 `ALLOW_DIRS = ("app","web","tools","docs","tests",".github")`，并明确声明 `data/ engine/ models/ input/ outputs/ .venv/ .git` 一律不碰——工具自更新刻意绕开引擎目录，所以引擎既没有检查入口也没有替换入口；`app/api/system.py` 的 `_engine_version()` 只是把 `tela.exe --version` 读出来展示。

**改法**（三处新文件 + 两个改动，均不触碰 `updater.py` 的既有边界）：

- 新增 `app/engineupdater.py`（约 250 行，独立模块，不复用 `updater.py` 的 ALLOW_DIRS）：版本源读 `https://github.com/sfumato-ai/tela/releases.atom`（本机出口匿名访问 `api.github.com` 恒 403 限流，不能作为版本源）；资产直链 `releases/download/<tag>/tela-windows-x86_64-<variant>.zip`，variant 由 `envprobe._gpus()` 读到的驱动版本决定（≥580 → `cu134`）；下载后与同目录 `SHA256SUMS.txt` 逐位比对；`_map_entry()` 只认 `bin\`（平铺）与 `assets/presets/include/lib`（同名覆盖），`readme`、目录条目、`..` 一律丢弃，`bin\ffmpeg.exe` / `bin\ffprobe.exe` 命中 `KEEP_NAMES` 后也丢弃（保住现网那两个）；先进 stage 目录全解、全部校验通过后才动 `engine\`；替换前按相对路径镜像备份到 `engine\backup-<旧版本>-<YYYYMMDD>\`，只保最近两级（`_backup_*` 历史目录不在管辖范围）；逐文件写 `.incoming` 临时名再 `os.replace`；换完跑 `tela.exe --version`，与目标版本不一致就按备份回滚；`_engine_busy()` 复用 `updater._runtime_busy()` 并用 `open('r+b')` 探 `tela.exe` 占用；状态落 `data/engine_state.json`；总包上限 1 GB、解开上限 4 GB、远端读数 60 s 缓存。
- `app/api/update_api.py`：加 `GET /api/update/engine/check`（`?force=1` 刷新缓存）、`POST /api/update/engine/apply`（`?force=1` 跳过占用检查）、`GET /api/update/engine/status`，进度沿用现有 SSE 通道。
- `web/index.html`：在「版本与更新」之后、「AI 控制（MCP）」之前插入独立块 `settings.engine`——标题「上游引擎（sfumato-ai/tela）」、一行说明（版本分开管、只换 engine 内二进制）、读数行（左 `引擎 0.6.1`／右 `上游 v0.6.1 · 已是最新`）、元信息行（适配包 + 驱动 → variant + 发布日）、三键 `检查引擎更新` / `更新引擎` / `打开发布页`、进度行；中英各补 6 个 i18n 键；设置弹窗打开时 `refreshEnginePanel()`。
- 版本卡读数行同版本内改文案：去掉「改造版」标签，中英都直接写产品名 —— `PigHoush Tela v1.0.8 · 前端 v1.0.8 · tela sfumato tela 0.6.1 (abi v5)`（英文 `PigHoush Tela v… · frontend v… · tela …`）。原来那个词的本意是区分「上游原版」，但容易被读成「魔改／非正版」，用户口径是直接叫产品名。
- 刻意不做的三件事：① 不做「自动跟随上游」（0.6.1 就带出过 relayvsr 崩溃回归，升级必须用户点一次确认）；② 更新前不弹 release notes（正文仍在发布页，界面只显示版本与进度）；③ `更新引擎` 按钮不写死包体积（进度行按 `Content-Length` 算百分比）。

**验证**（全部在本机实测，只读为主）：

- 版本源与包：atom 读到 `v0.6.1 / v0.6.0 / v0.5.26 / v0.5.25`；`HEAD` 直链 `302 → 200`、`Content-Length: 485543112`（463 MB）；`SHA256SUMS.txt` 1161 B，其中该包哈希 `eaf963b01386ad2d49f3e07035a7bedd369d617e4195a7fb362415fee385b076`，`_sums_lookup()` 取到同一 64 位串。
- 本机读数：`tela.exe --version` = `sfumato tela 0.6.1 (abi v5)`；驱动 621.14 → variant `cu134`。
- 接口（在完工工程 17861 端口实测）：`/api/version-info` 回 `studio 1.0.8 / engine sfumato tela 0.6.1`；`/api/update/engine/check` 回 `local=0.6.1 latest=0.6.1 has_update=false asset=tela-windows-x86_64-cu134.zip variant=cu134`；`/api/update/engine/status` 回 `running=false record={}`。
- 映射表逐例（`_map_entry`）：`bin/tela.exe→tela.exe`、`bin/ffmpeg.exe→None`、`bin/ffprobe.exe→None`、`bin/avcodec-59.dll→avcodec-59.dll`、`assets/models.json→assets/models.json`、`lib/x.dll→lib/x.dll`、`readme.txt→None`、`bin/→None`、`../evil/x.dll→None`。
- 界面：以临时 worktree 副本在 17999 端口起服务、headless 截图核对读数行与三个按钮已正确渲染（同一份 `web/index.html` 固化进本版本）。
- **未验证**：真实下载 463 MB + 真替换 + 真回滚这条完整链路一次没跑过——现网已是 0.6.1，上游没有更新版本可换，`apply` 会被 `has_update=false` 拦下；首次真实链路要等上游发 0.6.2 时第一时间验，届时重点看备份目录、`ffmpeg.exe`/`ffprobe.exe` 是否原样保留、`--version` 复核与回滚。

**回滚**：`git revert` 本提交即可（新增文件 `app/engineupdater.py` 删掉，`update_api.py` / `index.html` 回退）；改前备份 `app/api/update_api.py.bak-20261227`、`web/index.html.bak-20261227`、`app/settings.py.bak-20261227`、`pyproject.toml.bak-20261227`。引擎侧一旦真替换过，现网会多出 `engine\backup-<旧版本>-<日期>`，回退时把备份内的文件按相对路径铺回 `engine\` 即可。

## 补包（2026-12-27）· v1.0.6 补齐整包 / update 包 / SHA256

不涉及代码与版本号（`VERSION` 仍 1.0.7，补的是历史版本 1.0.6 的产物）。

**现象／背景**：`v1.0.6` 发布时只发了正文、没挂包（`assets=0`），正文里写「请用 `v1.0.5` 整包」，等于这个版本对外没有任何可下载的安装包。原因是当时当作代码级修复处理，没跑打包这一步。

**改法**：

- 用 `git worktree add --detach %TEMP%\tela-106 d79e844` 建临时工作树，`app/settings.py` 读到 `1.0.6`。
- 引擎按发布当时的组合复刻：把 `engine\_backup_0.5.26-20261225\` 整份铺进工作树 `engine\`，再补 `ffmpeg.exe` / `ffprobe.exe`（这两个不在引擎包内，取自现网）；`tela.exe --version` 读到 `sfumato tela 0.5.26 (abi v5)`。
- 工作树里没有 `.venv`（它是 gitignore 的，不进版本树），脚本第 32 行会直接 `throw`；用 junction 指回主工程的 `.venv` 解决，没复制。
- `tools\build-portable.ps1 -OutDir %TEMP%\tela-106-dist -WithEngine` → `PigHoush-Tela-Win-1.0.6-full.zip` 690584451 B（658.6 MB）、`PigHoush-Tela-1.0.6-update.zip` 2145601 B、`SHA256.txt`。
- 三个附件上传到 Release `498613470`（full `947683822`、update `947698039`、SHA256 `947698331`），并改写释放说明的「说明」段：注明整包是 0.5.26 复刻、要最新引擎用 `v1.0.7`。

**验证**：包内 2242 条目，`engine\tela.exe`（134.2 MB）、`tela.dll`（132.8）、`ffmpeg.exe`（217.3）、`ffprobe.exe`（217.1）、`cublasLt64_13.dll`（470.6）、`LICENSE-tela.txt` 全在；`app/settings.py` 的 `VERSION` 读到 `1.0.6`。Release 资产数 0 → 3。下载链接按第⑤步验收：`302 → 200`、`Content-Length: 690584451`（与本地包一致）、`-r 0-1023` 回 `206`、首 4 字节 `50-4B-03-04`。

**回滚**：Release 附件可删；临时工作树用 `git worktree remove --force` 清掉，临时目录整份删除。

## 整理（2026-12-27）· 清掉 11.7 GB 冗余备份与构建中间物，目录数 2510 → 686

不涉及代码与版本号（`VERSION` 仍 1.0.7），只动磁盘体积物。

**现象／背景**：工程目录到 16.6 GB、2510 个目录、最深 12 层。其中 `_dist` 6.1 GB（7 份解包树 3.9 GB + 12 个旧安装包 1.45 GB）、`engine` 8.2 GB（8 份历史引擎备份合计 6.6 GB）、`_engine-test` 1.2 GB。目录树看着复杂，真正的复杂来源就这两处——自有代码（`app` / `web` / `docs` / `tools` / `tests`）最深 4 层，`.venv` 另占 47 个深层目录。

**改法**：

- `engine\` 删 7 份历史引擎：`_backup_0.5.19`、`_backup_0.5.20`、`_backup_0.5.23`、`_backup_0.5.23-exe-20261218`、`_backup_0.5.24-exe-20261219`、`_backup_0.5.25`、`_backup_0.5.25-20261222`（6.0 GB）。判据是「可重建」：引擎二进制在上游 release 都带 `SHA256SUMS.txt`，要旧版重下即可。保留 `_backup_0.5.26-20261225`（0.5 线最后一版）与 `backup-0.6.0-20261226`（上一版，日常回滚点）。
- `_dist\` 删 7 份解包树与 12 个旧安装包（5.35 GB），只留 1.0.7 的 `-full.zip` / `-update.zip` / `SHA256.txt` 与两份 release notes。
- `_engine-test\` 整目录删（1.2 GB）：0.5.26 的对比实验已完成，结论已进 1.0.7 的引擎升级段。
- 一次性备份 `.bak-20261218-engine0524\`、`__pycache__` 与零散 `*.pyc`（`.venv` 内不动）、`.pytest_cache`、`.ruff_cache`。
- `tools\build-portable.ps1` 新增第 10 段收尾：打包成功后删掉 `_dist` 下的解包树（它只是打包源），旧 `-full.zip` / `-update.zip` 各只留最近 2 版。根因是这三类东西同层堆在 `_dist`，正是目录树变复杂的来源。
- `_preview\crop_align_tela.png`、`crop_std_tela.png` 从仓里撤出（`git rm --cached` 并删文件）：`.gitignore` 第 61 行已声明 `_preview/` 不入库，这两个是 12-21 裁剪对齐调试时误入库的，全仓零引用（CHANGELOG、docs、README 都查过）。

**验证**：D 盘余量 117.5 → 129.2 GB（实测释放 11.7 GB）；目录数 2510 → 686，最深 12 → 6 层，总占地 16.6 → 4.2 GB；`git status` 干净、HEAD 仍 `53a3998`。打包脚本改完在 `%TEMP%\tela-build-test` 跑了两轮：第一轮解包树被清、三个产物留下；第二轮预置 1.0.5 / 1.0.6 两份旧产物后重跑，只删 1.0.5、留 1.0.6 与 1.0.7，「保留最近两版」生效。

**回滚**：引擎回滚点 `engine\backup-0.6.0-20261226\` 未动；被删的 0.5.x 从上游 release 重下；日志回滚用 `CHANGELOG.md.bak-20261227`，脚本回滚用 `tools\build-portable.ps1.bak-20261227`。

## 发版（2026-12-27）· 补 1.0.7 的 tag / Release / 整包，并补齐 1.0.3、1.0.4、1.0.6 的 tag

不涉及版本号（`VERSION` 仍 1.0.7）。

**现象**：发布页停在 `v1.0.5`，`v1.0.6` / `v1.0.7` 都没有安装包；本地 tag 只有 `v1.0.5`、`v1.0.2` 及更早，`v1.0.3` / `v1.0.4` / `v1.0.6` 这三个已经升过版本号的版本从来没打过 tag。结果是：外部用户打开发布页看到最新是 1.0.7，能下的整包却是 1.0.5。

**根因**：发版动作一直只做到「commit + push」，`打 tag → 发 Release → 出整包上传` 这三步没被当成收尾必做项，三次发版（1.0.3 / 1.0.4 / 1.0.6）都只留了提交。另有隐情：`v1.0.6` 在 12-25 建过一个 draft Release（`created_at` 12-25 06:01 UTC）但从未发布，所以发布页看不到。

**改法**：

- 补 tag（lightweight，与既有一致）：`v1.0.3` → `1089291`、`v1.0.4` → `531a2e1`、`v1.0.6` → `d79e844`、`v1.0.7` → `969229d`；`git push origin` 四条一次推完。
- 发 `v1.0.7` Release（notes = 1.0.7 五条 + 引擎升级 + 已知限制三条）；把 12-25 遗留的 `v1.0.6` draft 就地发布，notes 用本版正文重写（原 draft 正文被覆盖，措辞未备份）。
- 出整包：`tools\build-portable.ps1 -WithEngine` → `PigHoush-Tela-Win-1.0.7-full.zip`（658.9 MB / 690857271 B）、`PigHoush-Tela-1.0.7-update.zip`（2.1 MB / 2153595 B）、`_dist\SHA256.txt`；脚本自检打印「已打入引擎：0.6.1」「运行时自检通过：1.0.7」。

**验证**：本地 `Get-FileHash` 两包 SHA256 与 `_dist\SHA256.txt` 逐位一致（full `42be10da…6d32`、update `f11457c0…bf20`）。上传后 `GET /releases/498598906` 三附件 `state=uploaded`：full `947438279`、update `947450778`、SHA256 `947437161`；发布页 `HTTP 200`。远端 tag 核对 `v1.0.0`–`v1.0.7` 连续八个。

**坑**：curl 直传 658 MB 到 `uploads.github.com` 首轮三个文件全部失败、响应体为空，原因是默认走 HTTP/2 且带 `Expect: 100-continue`；改 `--http1.1 -H "Expect:"` 后 201 通过（用时 164 s，约 5 MB/s）。小文件（196 B）在同样条件下却能一次成功，所以首轮误判成偶发。

**回滚**：包在 `_dist\` 下，删掉即回滚上传动作；tag 用 `git tag -d v1.0.x` + `git push origin --delete v1.0.x` 删。

## 引擎升级（2026-12-26）· tela.exe 0.6.0 → 0.6.1（cu134）

不涉及应用版本号（`VERSION` 仍 1.0.7），只记录引擎二进制升级。

**动机**：0.6.0 上像素域超分必崩（`checked_rgb_bytes: dimensions must be positive`，见下 1.0.7 段「顺带发现」）。上游 12-25 20:53 发 v0.6.1，先升级复测，确认是否已修。

**做法**：取 `tela-windows-x86_64-cu134.zip`（463.0 MB），SHA256 对上 `SHA256SUMS.txt` 的 `eaf963b01386ad2d49f3e07035a7bedd369d617e4195a7fb362415fee385b076`。解包后逐项对比，`assets/`（三份 act-scales + `qwen2-tokenizer`）、`presets/`（`recipes.json` 等六件）、`include/`、`lib/` 与本地现有文件长度**完全一致**，因此只替换 `bin\tela.exe`（140993024）与 `bin\tela.dll`（139631616）两个二进制，其余 dll（av*、cudart64_13、cublasLt64_13）包内与现役同尺寸，不动。

**验证**：`tela.exe --version` → `sfumato tela 0.6.1 (abi v5)`；`render --help` 的 `--upscaler / --canvas / --denoise / --latent-upscaler` 语法与 0.6.0 一致，应用层拼命令不需要改。

**复测结论：未修**。同一最小案例（608x352 / 22 帧 / ref2va int8 三件套 / `--spark on` / `--vram-budget 29gb` / white mask / denoise 1.0）在 0.6.1 上仍然：`render` 完整跑完（`render · 0.9 s at 0.20 MP`，VAD 解码完成）→ 打印 `upscaler deloaded base generator (release_vram): upscaler_deload_base_mib=22728 free_vram_mib=31371` → 立即 `tela: checked_rgb_bytes: dimensions must be positive`、exit 1。三组对照：

| 组 | 命令差异 | 结果 |
|---|---|---|
| A | 不传 `--upscaler` | exit 0，`out_off.mp4` 正常落盘 |
| B | 全名 `relayvsr_x2_lightx2v_int8_convrot.safetensors:x2` | 崩，同一条错误 |
| C | `relayvsr:x2:vae=relayvsr_flash_vae_x2_fp32.safetensors` | 崩；日志可见 `model relayvsr vae=… [explicit]` 加载成功后才崩 |

崩溃点固定在「底模卸载完成、超分还没开始采样」那一刻，与超分器名字解析方式、显式 VAE 指定都无关。`checked_rgb_bytes` 来自上游 PR #489（`fix(media,relayvsr): O(1)-RAM streaming video I/O + upfront host-RAM guard`，12-20 merged，merge_commit `8127f215`）的 host-RAM 前瞻保护；推测是 deload 之后帧尺寸/字节数被清零、guard 读到 0 尺寸 —— 仅推测，未在引擎源码层面证实，对外不做结论外推。

**回滚**：`engine\backup-0.6.0-20261226\`（`tela.exe` 140902912 / `tela.dll` 139549184）。

## v1.0.21 · 2026-12-31 · 停止/构建脚本补 UTF-8 BOM（PS 5.1 下不再 ParserError）
- 现象：双击对应「停止」bat（或构建脚本）在 PowerShell 5.1 下报解析错误；本机未安装 pwsh，bat 兜底走系统自带的 `powershell`。
- 根因：脚本存为 UTF-8 无 BOM，5.1 按 GBK 解码中文，字符串里的引号/括号被咬断，`Parser.ParseFile` 直接报错（修前实测有错）。
- 处理：`tools\build-portable.ps1` 前置 UTF-8 BOM（正文一字未改，仅 +3 字节）；修前/修后均用 5.1 解析器实测，改后 0 错误。

## 1.0.7（2026-12-26）· 竞速任务横幅五条（#22）

**现象**（issue #22，用户在 engine 档 `SeedVR2 7B` 超分上撞到的，逐条对应 issue 原文）：

1. 从「生成历史」里挑一条重跑，横幅标题一直是页面里写死的「任务执行中 / Task running」，看不出到底在跑哪一条。
2. 用命令行或另一个窗口提交任务，本页横幅根本不动。
3. 超分两趟的模型卸载阶段，横幅一直显示「卸载模型」，分不清是卸底模还是卸超分权重，而且进度百分比在卸载阶段还挂着上一段的 100%。
4. `SeedVR2` 的某些阶段引擎压根不往 stdout 输出进度，界面只有一根条纹条在走，「已用 N 秒」一直涨，看不出是引擎没报数还是页面卡死。
5. 任务在跑时刷新/关闭页面，提示语只是「离开页面」，没说是任务会继续、重开能接上。

**根因**：

1. `pupRun()` 提交成功后只用了 `res.ok`，丢掉了后端已经知道的标题与阶段；横幅靠 `startTaskWatch([])` 的默认文案起步，要等 800ms 轮询第一拍才可能改。
2. 页面只在**打开日志面板**时才 `openLogStream()`，没开日志就没有 SSE；而运行中后端只推 `log` 帧，`task` 快照只在收尾推一次 —— 两件事叠加，外部入口起的任务本页永远不会知道。
3. `runtime._absorb()` 里只有一条 `DELOAD_RE = r"\bdeloaded\b"`，把 `upscaler deloaded base generator`、`upscaler deloaded` 两类行认成同一件事，都写成「卸载模型」；且两处都没把 `percent` 归零，上一段的 100% 残留到下一阶段。
4. 条纹态（`indet`）下 `renderTaskBar()` 只显示「已用 Ns」，没有说明为什么没有百分比。
5. `beforeunload` 忙时文案与任务真实行为不一致。

**改法**（四个文件）：

- `app/api/upscale_api.py`：`POST /api/upscale` 成功时把 `RUNTIME.snapshot()` 一并塞进 `res["task"]` 返回，前端拿到就能立刻按真标题挂监控。
- `app/runtime.py`：`start()` 起飞这一拍 `_emit({"type":"task","task": self.snapshot()})`，任何入口（页面按钮、命令行、队列 worker）起的任务都会广播，已开着的页面都能接上。
- `app/runtime.py`：`DELOAD_RE` 拆成 `BASE_DELOAD_RE`（`deloaded…base generator/model`）与 `UPSCALER_DELOAD_RE`（`upscaler…deloaded` / `deloaded…upscaler`），分别落 `stage=unload_base`（卸载底模·进入超分）与 `stage=unload`（卸载超分权重），两者都把 `percent` 归零、`percent_source` 清空，不再继承上一段 100%。
- `web/index.html`：`pupRun()` 用 `res.task` 挂 `startTaskWatch`；`applyLogStreamMessage()` 认 `msg.task` 帧（在跑就校正标题/阶段，未在盯就延后一拍挂监控，收尾帧仍交给 800ms 轮询，避免双 toast）；新增 `idleWatchTick()` + `startIdleWatch()` 空闲守望（2.5s 一次 `/api/task`，页面隐藏时不轮询，`visibilitychange` 切回前台补一拍）；`renderTaskBar()` 条纹态「已用」≥8 秒时补一句「引擎未输出进度」；`beforeunload` 忙时文案改为「任务仍在后台运行：关闭或刷新只断开本页，任务与产物不受影响，重新打开页面会自动接上」。

**验证**：

- 静态：两个 py 过 `py_compile` + `ruff`；`index.html` 九个内联 `<script>` 过 `node --check` 0 失败；`DELOAD` 两条正则六条用例逐条命中正确（`deloaded base generator (releasing VRAM)` → `unload_base`；`upscaler deloaded` → `unload`；旧 `\bdeloaded\b` 对 base 行也 True，作为反证）。
- 服务重启后 `/api/version-info` 三处均 1.0.7。
- **外部入口实测**（页面不点任何按钮、不开日志面板，从命令行 `POST /api/upscale`）：横幅在 2.5s 内自动拉起，标题立刻是真实标题（`超分 2x · 1536x640 → 3072x1280 · vid_1225_…`），不再是写死文案；运行中 `Task running` 态下转圈、取消按钮、条纹条齐备；跑到第 8 秒自动出现`已用 8s · 引擎未输出进度`；收尾 800ms 内切到 `Task finished: … 100% done` 满绿并出现「关闭」，产物 `up2x_idlewatch_v107.mp4` 落盘。
- **未验证**：`unload_base` / `unload` 两个阶段在真片上的显示 —— 本机 `SeedVR2` 未装，唯一装了的 `relayvsr` 在 0.6.0 上跑 engine 档必崩（见下条），所以这两段只有正则与状态机的直接喂入验证（`_absorb()` 逐行喂 `deloaded base generator` / `upscaler deloaded` → `unload_base/0/''`、`unload/0/''`，符合预期）。

**顺带发现（另案，不在本版修）**：引擎 0.6.0 上 `--upscaler relayvsr…:x2` 在 render 完成后必崩，报 `tela: checked_rgb_bytes: dimensions must be positive`（exit 1）。用 `608x352 / 22 帧`、裸名 `relayvsr:x2` 与全名 `relayvsr_x2_lightx2v_int8_convrot.safetensors:x2`、带 / 不带 `--canvas` 四种组合都复现；同一支片在 0.5.26 上正常（记录见技能侧 `run-log.md` 第 20 条）。命令本身由应用层拼，但四种拼法全崩，判断落在引擎侧，待上游定位。

**回滚**：`web/index.html.bak-20261226`、`app/runtime.py.bak-20261226`、`app/api/upscale_api.py.bak-20261226`（`settings.py` 与 `pyproject.toml` 只是版本号）。

## 引擎升级（2026-12-25）· tela.exe 0.5.26 → 0.6.0（cu134）

不涉及应用版本号的记录（`VERSION` 不变），只记录引擎二进制升级。

**现象／背景**：上游 `sfumato-ai/tela` 于 12-25 14:37 发 v0.6.0，本地 engine 停在 0.5.26（12-20 的版本）。差的那一版里有两项直接决定「两段换人能不能无缝接上」：`--extend <clip.safetensors>[:head|:tail]`（100% 无损 AV latent 续接，第二段从上一段 latent 尾部继续，不走 Video/Audio VAE 往返，`#500`）、`--prefix-noise-aug <0..0.5>`（`--extend` 链里对冻结前缀 token 的非对称噪声增广，默认 0 逐位一致，`#499`），外加 `tela decode <seg1> [<seg2>:overlap=<N|auto>] -o out.mp4` 的多段 latent 一次连续解码。

**改法**：

- 取 `tela-windows-x86_64-cu134.zip`（463 MB）：本机驱动 621.14，满足 cu134 要求；`curl.exe --noproxy '*'` 直连即通，无需代理；SHA256 与官方 `SHA256SUMS.txt` 一致（`97DEA9646EDF…48EBFA`）。
- 覆盖前把将被替换的文件整体备份到 `engine\_backup_0.5.26-20261225\`（755.8 MB：tela.exe / tela.dll / 5 个运行时 dll + assets / presets / include / lib）。
- 包内是 `bin\ assets\ presets\ include\ lib\` 布局，现网 engine 是扁平布局：`bin\*` 平铺进 `engine\`，四个子目录按同名覆盖（比对过内容完全同构，没有一份是工程自定义文件）。**新包 bin 不含 ffmpeg.exe / ffprobe.exe**，所以这两个保留原有未动。
- 六个历史目录 `_backup_0.5.19`、`_backup_0.5.20`、`_backup_0.5.23`、`_backup_0.5.23-exe-20261218`、`_backup_0.5.24-exe-20261219`、`_backup_0.5.25`、`_backup_0.5.25-20261222` 未触碰（2026-12-27 整理时已清掉，需要时从上游 release 重下，见「整理」段）。

**验证**：`engine\tela.exe --version` → `sfumato tela 0.6.0 (abi v5)`；`render --help` 已出现 `:head|:tail` 与 `--prefix-noise-aug <0..0.5>`；`decode --help` 存在且支持 `:overlap=<N|auto>`。覆盖时后端 python 仍在运行且未报文件占用，说明引擎是子进程调用、dll 不被后端常驻加载。**未验证**：WebUI 侧版本显示与真实跑片链路（升级时后端未重启）；`--extend` 在两段换人上的实际效果尚未跑探针。

**回滚**：`engine\_backup_0.5.26-20261225\` 整目录拷回 `engine\` 即退到 0.5.26；日志本身回滚用 `CHANGELOG.md.bak-20261225`。

## 1.0.6（2026-12-25）· 角色替换「起点切片」三处修复（九人换人真跑撞出来的）

**现象**：拿一个 19 秒原片拆两段做九人换人（0–9.5s / 9.5–19s），两段同时入队。第一段跑完画面全是错的；第二段直接失败——`tela: the render needs the clip's sound (forced audio); pass --audio generate or --audio none for silent inputs`，退出码 1。

**根因（三处，全在入队／落盘这条链上）**：

1. `launcher._stamp()` 只到秒。同一秒提交两个任务拿到同一个 `vid_MMDD_HHMMSS` tag，两个任务共用一份 `{tag}.prompt.txt`、一份 `{tag}.guide.mp4`，后写的覆盖先写的。队列先跑的那条读到的其实是后一条的提示词（历史可对：`a86612d95cf1` 的 out_name 写 Subject1，画面却是第二段的人）。
2. `launcher.prepare_video()` 拿 `effective["mode"]` 判断要不要切引导片，但这个键要到 `plan.build_argv()` 才补（`plan.py:1074`），入队与直跑都比它早 → 取不到，切片从未触发；就算取到，`_trim_guide()` 找的是 `effective["guide_video"]`，而归一化后引导片只以 `ref_images` 末项存在（`uiadapter` 不给单独键）→ 又一次提前返回。两条叠加的结果是 `guide_trimmed` 在历史里始终为空、`notes` 也空：这个功能写了但从来没生效。
3. 切片命令带 `-an`。`--audio forced` 要求引导片自带音轨，切掉声音引擎直接拒跑。

**改法**（`app/jobkit/launcher.py`、`app/jobkit/plan.py`）：

- `_stamp()` 补毫秒三位；新增 `_unique_tag()`——同毫秒撞了就在时间戳后顺延 `_2`、`_3`，判据是 `{tag}.prompt.txt` / `{tag}.guide.mp4` 已存在。
- `plan.normalize_video()` 造 effective 时把 `mode` 一并写进去（源头修）；`prepare_video()` 再兜一层：`mode` 为空且 `swap_engine` + `guide_video` 齐备时按 swap 处理。
- `_trim_guide()` 取不到 `guide_video` 时，从 `ref_images` 末尾按扩展名（mp4/mov/webm/mkv/avi）把引导片挑出来。
- 切片命令去 `-an`，改 `-c:a aac -b:a 192k`，切出的片段带音轨。

**验证（真跑，不是单测）**：19s 原片拆两段，各 9.5s / 226 帧 / 1280×832 / 24fps，int4 底座（`minimax-h3-ref2va-int4` + `ref2v_turbo_4step_v0.1` + `h3_character_swap_v1.5`，euler / 6 步 / CFG 1.0），单段 ~373s、显存峰值 30.8 / 29.0 GiB（ring 外溢，未 OOM）。两段 tag 分别是 `vid_1225_134225_476` 与 `vid_1225_134225_942`（毫秒不同、prompt md5 不同）；seg2 的 `guide_trimmed` 命中 `vid_1225_134225_942.guide.mp4`（8.23 MB，带 aac），notes 写「已从第 9.5s 起切了 9.5s 引导片」。成片抽帧核对：首段开场护目镜位 → 黑 T 恤 + 黑银细框方镜；4.0s 长棍位 → 圆脸微胖 + 黑粗框；7.0s 持盾位 → 短碎发 + 金细圆框，盾牌与动作全保留，无原英雄脸残留，无双视图拼进画面；二段 6.0s 白衬衫 + 米白针织内搭 + 银细圆框 + 手持闪电，8.6s 大红围巾短波波头女 + 右侧持盾，与上一段连续。**未验证**：新增的 `mode` 字段在导出路径（`/api/presets`、导演包 zip）上的读取，未复跑。

**回滚**：`_backup\20261225_swapfix\`（launcher.py / plan.py / settings.py / pyproject.toml / index.html）；或回退到 1.0.5 的 `3a1f4f1`。

## 验收（2026-12-25）· `#21` 遗留两项：刷新接流 / 队列交接（真跑通过，无代码改动）

不涉及版本号（产品行为不变），只留验收记录，单独记一条。

**现象**：`#21` 前序三版（1.0.3 修运行中日志面板空白、1.0.4 做结构化进度 + 横幅细条 + 后端接流、1.0.5 资产区整改）都已落，贡献者已验 1.0.5，只剩两项要真跑片子才能验——①任务跑到一半按 F5 刷新，进度条与「已用 Ns」会不会从 0 重算；②队列挂两条，第一条跑完第二条是否自动接力，而不是停在 pending。

**根因（这两项的设计口径）**：刷新接流靠**服务端算时间**——`/api/task` 返回 `RUNTIME.snapshot()`，其中 `elapsed` 由 `started_at` 与当前时刻相减得出（`app/api/system.py:65` 直接回 snapshot），前端渲染一律取服务端值、不维护自己的计时器，所以刷新后重新拉一次状态就接上了。队列交接靠 `app/runner.py` 的 worker 循环：`drain_once`（`runner.py:294` 被循环调用）在 `runtime.snapshot()["running"]` 为真时早返回（`runner.py:234`），任务一结束就取队首，队列自动排空。

**改法**：本版没有代码改动，纯验收。口径是「改过的地方不再动，把没验的验掉」。

**验证**：五个真任务，全部 16:9 / `mp 0.2` → 608x352 / 124 帧 / 5 秒 / `euler` / 6 步 / `minimax_h3_fl2va_pruned_int8_convrot`：

| 任务 | 提交路径 | 耗时 | 历史 id | 产物（`outputs/videos`） |
|---|---|---|---|---|
| A 橘猫窗台眨眼 | `/api/queue/video`（队列首发） | 31.9s | `76ed85594350` | `vid_1225_120724_…橘猫….mp4` |
| B 灰白猫跳窗台 | `/api/queue/video`（A 跑时入队） | 31.3s | `655beaa1a764` | `vid_1225_120734_…灰白猫….mp4` |
| C 黑猫打哈欠 | `/api/generate/video` 直跑 | 30.3s | `bfa20be29d87` | `vid_1225_120854_…黑猫….mp4` |
| D 白猫木椅理毛 | `/api/generate/video`（刷新取证） | 29.7s | `83624063d266` | `vid_1225_121928_…白猫….mp4` |
| E 玳瑁猫伸懒腰 | `/api/generate/video`（刷新复现） | 28.9s | `6fd68c1126b5` | `vid_1225_122038_…玳瑁猫….mp4` |
| F 橘猫 2x 超分 | `/api/upscale`（超分，刷新取证） | 24.6s | `6051c5322d6e` | `up2x_1225_122431_…橘猫….mp4`（608x352 → 1216x704） |
| G 灰白猫 2x 超分 | `/api/upscale`（超分，`stage_at` 核对） | 23.6s | `f4866ece4190` | `up2x_1225_122606_…灰白猫….mp4`（608x352 → 1216x704） |

- **队列交接（通过）**：A（`queue_id=333c7c10`）跑起来的同一时刻入队 B（`c487192d`），`/api/queue` 读 `pending=1`；A 一结束 `active` 立刻变成 `c487192d`、`pending=0`，B 已在跑（`elapsed 17.8s`），B 结束后队列清空、`active` 为空。
- **刷新接流（通过）**：D 跑到 `step 2/6 · 已用 19.9s / 估 20s` 时用 CDP 触发 `location.reload()`，刷新后首屏读到同一行 `step 2/6 · 已用 19.9s / 估 20s`、次行 `剩 <1s`，同一时刻 `/api/task` 为 `running=True stage=denoise percent=99 elapsed=21`；E 复现一次，页面 `已用 18.5s / 估 19s` vs 后端 `elapsed=19.7`。两次差值 1–1.5s（前端 1s 轮询），**未出现从 0 重算**。
- **超分场景复验（#21 的原始场景）**：在 `/api/upscale` 跑 RelayVSR 2x（608x352 → 1216x704 / 124 帧，F 24.6s、G 23.6s）时刷新页面，页面读 `已用 9s`，同一刻后端 `stage_at` 与当前时间差 **10.0s**（任务总 `elapsed` 11.0），而这次刷新只过了 5.5s——说明「已用」取自后端 `stage_at`（`web/index.html:15476`），不是从页面加载算起，刷新不归零。同处口径：`已用` 只在「进度不确定且无 `eta`」时出现（`index.html:15507`），显示的是**本阶段**已用、不是任务总耗时；超分两趟 MP 差一个量级，因此不做跨段总 ETA（1.0.4 既定口径）。
- **附带记档（不是缺陷）**：`--headless=new` 的 Edge 把页面当后台标签，定时器被浏览器节流，所以「刷新前」那次读不到进度行、刷新后立刻拉一次状态才有值。真实可见标签不受影响，取证时别把这个当成接流失效。

**回滚**：无代码改动，不涉及；本条只新增记录。issue 侧已在 `#21` 留验收评论（`#issuecomment-8055906936`，2026-12-25）。

## 发版（2026-12-24）· `v1.0.5` 补整包

不涉及版本号（产品行为不变），只补发布物与打包脚本一处，单独记一条。

**现象**：发布页 `v1.0.5` 只有 2 MB 的 update 包，整包仍停在 `v1.0.2`（667.4 MB），README 自己也写着「`v1.0.3` / `v1.0.4` / `v1.0.5` 都没有重新打包」。想「解压双击就用」的人拿不到 1.0.5 的整包，只能从源码起或下 1.0.2 再拿 update 覆盖。

**根因**：不是脚本能力问题，是发版流程漏了——`tools\build-portable.ps1 -WithEngine` 每次都能出整包，但 1.0.3 / 1.0.4 / 1.0.5 三次只发了 update 包。打包脚本另有一处长期问题：`engine\assets` 与 `engine\presets` 里各自套着一层同名目录（`assets\assets`、`presets\presets`），是早前打包把产物误拷回源目录留下的，`robocopy /E` 会把它们连同名一起打进包。

**改法**：跑 `tools\build-portable.ps1 -WithEngine` 出 `PigHoush-Tela-Win-1.0.5-full.zip`（首轮 667.5 MB，含脏嵌套）。脚本第 4.5 段两处 `robocopy` 加 `/XD $d` 排除同名子目录，源里那两份脏目录（15 文件 / 14.8 MB）已送回收站，重打后 658.6 MB、2242 条目、嵌套条目 0。

**验证**：包内 `engine\tela.exe`、`tela.dll`、`cublasLt64_13.dll`、`ffmpeg.exe`、`ffprobe.exe`、`assets\qwen2-tokenizer`、`presets\*.txt`、`docs\licenses\tela-BUSL-1.1.txt`、`runtime\python\python.exe`、`启动 / 停止 PigHoush Tela.bat`、`使用说明.txt` 齐全；`app/settings.py` 的 `VERSION = "1.0.5"`；`tests/unit/test_runtime_progress.py` 已是脱敏版（无盘符）；包内无 `.env` / `settings.json` / `credentials` / `logs`，`app/data` 只有模型清单 `model_stack.json`（无密钥）。脚本第 6 步用包内 runtime 自检打印「运行时自检通过：1.0.5」。`_dist\SHA256.txt` 已按新包重算。

**回滚**：包在 `_dist\` 下，删掉即回到上一轮；脚本改动回退本提交；脏目录在回收站里。

## 维护（2026-12-24）· CI 盘符闸误拦测试里的真实日志样本

不涉及版本号（产品行为不变，只动测试文件），单独记一条。

**现象**：12-23 08:39 的 `main` 上 CI 三个 Python job（3.11 / 3.12 / 3.13）一起红，失败步骤是「拦截本机绝对路径」，日志只有一行命中：

```text
tests/unit/test_runtime_progress.py:34:HUD_SAVED = "saved D:\…\outputs\upscaled\up2x_1223_133623_loop363.mp4"
```

（原行里本机工程目录那段已按仓库规矩脱敏，避免这条闸拦到变更记录自己。）

**根因**：1.0.4 加结构化进度测试时，为了「断言引擎真实打印的样子」，把这批 HUD 行从本机 `logs/last-run.log` 原样抄进了用例常量，`saved` 那一行便带上了本机盘符。`.github/workflows/ci.yml:52` 的闸是全仓 `git grep -nIE '[A-Za-z]:\\{1,2}(PigHoush|Users)'`，命中即红——这条闸本身是对的，是样本不该原样落库。解析侧不看路径前缀：`app/runtime.py` 的 `SAVED_RE = re.compile(r"\bsaved\s+\S+")`，只认 `saved` 后面那个非空白 token。

**改法**：只改 `tests/unit/test_runtime_progress.py` 一处常量，改成仓库相对形态 `saved outputs\\upscaled\\up2x_1223_133623_loop363.mp4`，并在上面加三行注释写清「真实行带盘符、CI 不允许落库、解析不看前缀」，免得下次又照抄真实日志。后端、前端、版本号一个没动。

**验证**：`pytest tests/unit/test_runtime_progress.py -q` 21 passed；`pytest tests/unit -q` 306 passed；`ruff check app tests run_tela.py` All checks passed；`compileall -q app run_tela.py` 退出码 0；用 CI 同一条正则本地 `git grep` 自查 0 命中。

**回滚**：`%TEMP%\test_runtime_progress.py.bak-20261224`（改前副本），或回退本提交。

## 1.0.5 —— 资产区「站在用户角度」整改（2026-12-23）

**现象**（都是把资产页当用户去用一遍撞出来的）：

1. 选中「大马」，右栏标题写的是 **`char:dama`** —— 内部 id 直接当标题；
2. `input/` 里明明躺着一堆图，登记资产却只能**重新上传**一遍，上传完盘上再多一份副本（18 MB 的关键帧这样堆两次）；
3. 点「+ 新建人物」之后，左栏列表看不出任何变化，右栏那块也**没有退出按钮**，不想要了只能刷新页面，草稿静默丢掉；
4. 「形象档」占四个筛选段的 1/4，但它只能由数字人入档产生，筛出 0 条时界面上只写「没有匹配的资产」，用户会以为是自己没建；
5. 标题写「资产库 · 全局一层」，计数写「清单 4 条 · 库内共 4 条」——没筛选时两个数字一模一样，纯噪音；
6. 音色资产在列表里**不能试听**，想听一段得先进详情、再滚到 `<audio>`；
7. 资产填的 `tags` **只存不用**：参与搜索，但一个都不显示，也不能点着筛。

**根因**：

- `web/index.html::phAssetDetail()` 的 head 写死 `<h4>${d.id ? esc(d.id) : …}</h4>`；
- 后端 `app/api/assets.py` 的 `GET /api/assets/files`（`assets.input_files()`，注释原话「给『新建资产』挑图用」）一直在跑，但**前端全文 0 次调用**——`/api/assets/files`、`astFiles`、`input_files` 在 `index.html` 里一个都搜不到；
- `phAssetNew()` 只往 `AST.draft` 塞对象，草稿态与「已保存」在界面上没有任何差别，foot 的「删除」又只在 `d.id` 存在时才出现；
- `phAssetsRender()` 的空态只有一句三元表达式，不分「库空 / 这类空 / 筛选无结果 / 形象档」；
- 列表项 `parts` 只放 chip 和计数，`it.audio` 没进模板；`tags` 只在 `astFiltered()` 里拼进 haystack；
- 另查出一条**既有**样式缺陷：`.ast-pick-grid` 的容器高度被 `.ast-pick{max-height:78vh}` 的 flex 分配固定后，`auto` 行被等分压缩（实测 `gridTemplateRows` 是 15 × 28.8px），96px 的缩略图撑出行框又被 `overflow:hidden` 裁掉，文件名整个看不见——「从资产库选」的老弹层一直是这样，只是没人细看。

**改法**（只动 `web/index.html`，后端接口一个没改）：

- 详情标题改 `d.name || d.id`，草稿态显示「新建人物 / 新建音色 / 形象档」；
- 新增「从素材目录挑」入口：`phAssetPickLocal(media)` 读 `GET /api/assets/files`，按扩展名过滤（图 `png/jpg/jpeg/webp/bmp`，音频 `wav/mp3/flac/ogg/m4a/aac`），弹层复用 `.ast-mask/.ast-pick/.ast-pick-*` 样式，点选描边、底部「加入（N）」按选中数变字；无文件时直接说明「用上传新文件放一份进来，之后就能在这里挑」。参考图支持多选、样本音频取第一条。原「+ 加入图片 / 选样本音频」改成两颗并列按钮：**从素材目录挑** + **上传新文件**；
- 草稿可退出：新增 `phAssetCancel()`（清 `AST.draft`、回空态、toast），草稿态 foot 换成「保存 + 取消」，左栏 `#astNewHint` 亮一枚「新建中」徽标（判据 `AST.draft && !AST.draft.id`）；
- 空态分四类：`astEmptyHtml(filtering)` —— 库空给两颗新建按钮、形象档筛空给「形象档来自素材·形象入档（拆帧），不能手工新建」+ 清空筛选、其他筛空给「没有匹配的资产」+ 清空筛选、无筛选但这类为空给「这一类还没有资产」；
- 文案：标题「资产库」+ 副标「一次登记，四个页签都能引用」；计数合成 `#astStatLine` 一行，无筛选只写「清单 N 条」，有筛选才写「筛出 N 条 · 库内共 M 条」；
- 音色试听：列表项加 `.ast-play` 按钮，`astVoicePlay()` 用 `new Audio(url)`，同一条再点即停，`onended` / `onerror` 复位按钮，并保证同一时刻只响一条；
- 标签可点：每行露前 2 枚 `#tag`（`data-tag` + `astTagFilter()`），点一下把标签填进搜索框并立即筛（`astFiltered()` 本来就把 tags 拼进 haystack，这里只是把它露出来 + 给个入口）；
- 弹层行高修复：`.ast-pick-grid` 加 `align-content:start; grid-auto-rows:max-content`；文件名加 `title` 悬停看全名；
- i18n：新增 `ast.unit` / `ast.audition` / `ast.empty_lib` / `ast.empty_none` / `ast.empty_kind` / `ast.empty_avatar` / `ast.clear_filter` / `ast.lib_note` / `ast.filtered_n` / `ast.new_hint` 十个键（zh + en 各一份），`sec.asset_lib_global` 从「资产库 · 全局一层」改成「资产库」。

**验证**（Edge headless + CDP，端口 9231/9232/9233，纯前端注入、不写 `assets.json`）：

- 列表态：标题「资产库」、副标命中、`stat = "清单 3 条"`、试听键 1 个且 `data-a=/media/input/__lipvoice_m1.wav`、标签 4 枚（`#主角 #江门 #旁白 #数字人`，每类最多 2）；
- 详情：`head = "大马"`（不再是 `char:dama`），按钮组 `从素材目录挑 / 上传新文件 / 保存 / 删除`；
- 草稿：`hintShown=true`（「新建中」）、按钮组 `…/ 保存 / 取消`、`head = 新建人物`；
- 从素材目录挑：列出 **72 张真图**、首条真名 `1219_223253_kp_28_chikan_arch_diaolou.png`、未选时「加入」禁用、选 2 张后「加入（2）」、真点 → `slots=2` 且弹层关闭；
- 行高修复后：`itemH 128.0 / thH 96.0 / metaH 30.0 / nameH 18.0`（修前 `itemH 28.8`）；
- 筛选计数：`"筛出 1 条 · 库内共 3 条"`；点 `#江门` → `q=江门`、同样只筛出 1 条；
- 音色详情：`head = 男声 m1`、两颗挑素材按钮、`<audio>` 一个；
- 试听真点：按钮变「■」、`on=true`、`playing=true`；
- 回归：`pytest tests/unit` 610 项全绿、`ruff check app tests` 干净、9 个内联 `<script>` 块 `node --check` 全过；
- **未验证**：真机上「从素材目录挑音频」的完整流程（弹层代码与图片同一条路径，只验了按钮存在与 `audio` 槽写入逻辑）。

**回滚**：`web\index.html.bak-20261223i`（1,003,741 B）；对应提交见 `git log`。

**本轮明确不做**（下次别重开）：三列宽度配比调整、1280 单列重构、RefMod 模块搬家、资产多级分组、参考图卡「整宽红框移除」改角标。

## 1.0.4 —— 结构化进度 + 横幅细条 + 刷新能接上（#21 第二部分，2026-12-23）

**现象**：接着 #21 往下做。① 底部任务条只有「编码参考帧」「加载权重」这类**没有分母**的纯文本，超分跑了 50 秒也说不清走到哪、还剩多久；② 超分是两趟（`0.29 MP · W8A8` → `1.17 MP · INT8`），界面上完全看不出在第几趟；③ **页面刷新或另开一个页面，接不上正在跑的任务**——横幅不出现，要等下一次从页面自己提交才看得见；④ 跑片途中展开/收起日志、往队列里塞任务、切三个页签、窗口拉窄，横幅和条子各有各的毛病（详见下）。

**根因**（逐条对应）：

- `app/runtime.py::_absorb()` 只认 `step i/n`、`loading i/n blocks`、`encode|decode` 三类行，`Runtime.snapshot()` 没有结构化字段（`percent`、`eta`、`segment` 全缺），前端只能拿 `progress_text` 一个字符串自己猜；
- 段号没有来源：两趟超分的行头是 `tela 0.29 MP` / `tela 1.17 MP`，原实现没有「同一 MP 重复刷不算新段」的判断，第一版把一次 50 秒的超分数成了 **291 段**（`logs\last-run.log` 里 `tela … MP` 行会随重绘反复出现）；
- `decode` / `encode` / `unload` 分支只更新 `stage` 和 `eta`，**没有清 `percent_source`** → 前端看到「引擎估时」就当成有分母，实心条死停在 99% 不转条纹；
- 第二趟 decode 之后引擎还会补发 `step` / `loading` 行，`_absorb()` 照收 → 百分比从 92% 掉回 1%（真机 trace 抓到条子宽度 1242px → 11.95px）；
- `startTaskWatch()` 只在「提交任务 / 队列续跑 / 历史重跑」三处调用，`DOMContentLoaded` 里不查 `/api/task`，所以任务从别处起来时页面看不见；
- i18n 缺 7 个来源键（`st.src_steps` / `st.src_blocks` / `st.src_engine` / `st.src_ledger` / `st.src_done` / `st.seg_n` / `st.elapsed_n`），英文界面这几处回落成中文；
- `finishTaskBar()` 没把来源写成「完成」，界面显示「—%」；
- 入队时 `startTaskWatch()` 一进门就执行整段重置，把正在看的预览和日志面板一起清零（实测 `termChars` 从 545 变 0）；
- 资产库页（`html.ast-mode`）把三个 `stg*` 全遮住，舞台右上那颗「停止任务」按不到，而横幅那颗又被 `html.ph-ui #tskBannerBox #tskCancelTaskBtn{display:none!important}` 收掉 → **这一页跑着片时没有任何停止入口**，只能关窗口。

**改法**（后端 `app/runtime.py` + 前端 `web/index.html`，不改引擎参数、不动 SSE 协议）：

- 后端 `snapshot()` 增 9 个字段：`stage` / `stage_label` / `segment` / `segment_mp` / `current` / `total` / `percent` / `percent_source` / `eta`（外加 `stage_at` epoch 秒），`_absorb()` 重写为「八类命中即整体覆盖」；新增 `_stage()` 统一打点，`stage` 变化时才盖时间戳，刷新后「已用 Ns」不会从 0 重算；
- 同一 MP 重复刷不推进段号（补回归用例 `test_same_mp_repaint_does_not_advance_segment`）；`decode` / `encode` / `unload` 清 `percent_source`；新增常量 `LATE_COUNT_BLOCK_STAGES = ("decode", "save", "unload", "finish")`，这些阶段之后不再接受 `step` / `load` 行（`encode` 故意不在名单，第二趟本来就是 decode 之后再来 encode）；
- 前端把细条嵌进任务横幅、与标题同一区域：`task-main` > `task-head`（spinner + 标题 + 原 `tskProgTxt`）+ `#tskProgLine`（段胶囊 + 轨道 `#tskBarFill` + ETA 胶囊 + 百分比），有分母走实心、无分母走条纹（`background-position` 动画，不用 `translateX`，headless 截图不会跑出可视区）；
- `startTaskWatch(ownIds, resume)` 加 `taskWatchOn` / `taskWatchOwn` 防重入：已在看任务时再提交只并入 own 列表、不清预览；队列交接那一拍显式切回不确定态；收尾才 `finishTaskBar`（满绿 + `100% 完成`）；
- `DOMContentLoaded` 末尾查 `/api/task`，`running` 就把 `{title, progress_text, state}` 直接喂给 `startTaskWatch`，页面一打开就接上；
- i18n 补 7 键 + `SRC_I18N` / `srcLabel()`；`finishTaskBar` 补「完成」来源；
- `.task-track` 加 `min-width:72px`（窄窗口条子不被压成一条线）；
- 资产库页单独开一条口子：`html.ph-ui.ast-mode #tskBannerBox #tskCancelTaskBtn{display:inline-flex!important}`。

**验证**（全部本机实测，未上真机以外的环境）：

- `pytest tests/unit` **610 项全绿**（新增 `tests/unit/test_runtime_progress.py` 19 项）；`ruff check app tests` 干净；9 个内联 `<script>` 块 `node --check` 全过；
- 五支 CDP 探针（Edge headless，不抢桌面）：① 四态截图，`decode` 转条纹（条纹区间 x=17..544 ≈ 42% 宽，轨道 560–1250 实测 RGB 231,236,244）、第 2 段显示 `第 2 段 · 1.17 MP`、完成态 `1328px` 满绿 `100% 完成`；② 新开页面自动接上 `已用 4s`；③ 跑到一半 reload 接上 `已用 11s`，与后端 `stage_at` 一致；④ 展开→收起日志后横幅与条子都在、英文界面 `elapsed 9s / Copy path / Show log`；⑤ 入队后预览未被清（`termChars` 545 → 645 递增、`hud:true`）、decode/save 被按回步数 **0 次**、800px 窗口轨道最小 330px；⑥ 跑片中依次切 角色替换 / H3视频 / H3图片 / 资产库：前三页 `actHost` 120ms 内跟随新页签、横幅与 `已用` 连续（4→6→7→8→11s）、HUD 文本 754 字符不变，资产库页 `bannerCancel: shown` 且真点一下 → `running=false cancelled=true 任务已手动取消`；
- **未验证**：队列交接（`stillQueued`）分支——超分在跑时再提交会被后端 `409` 拦住，本地造不出队列，只有视频页连跑×N 或真入队才能触发。

**回滚**：后端 `app\runtime.py.bak-20261223f`（14,110 B）、前端 `web\index.html.bak-20261223g`（991,123 B）与 `.bak-20261223h`（999,387 B）；对应提交见 `git log`。

## 1.0.3 —— 运行中展开日志面板不再空白（#21 第一部分，2026-12-23）

**现象**：贡献者报 #21（v0.15.33 / 引擎 0.5.25，SeedVR2 7B Sharp INT8 4x 超分，608×352、1433 帧）：底部任务条长期停在「编码参考帧」，跑了 1 小时既没有百分比也没有 ETA，而这时展开日志面板是**一块空白**——内容其实都在 `logs\last-run.log` 里（`/api/status` 返回 `progress_text="编码参考帧"`、`elapsed=5197.1`）。人看到的是「卡死 + 没有任何输出」，实际引擎在正常出活，只是前端不给看。

**根因**（三条叠加，都在前端）：

- `/api/logs/stream` 只推**连接之后**产生的行，不补历史（`app/api/system.py` 的 SSE 端点只发 `hello`）；
- `web/index.html::applyLogStreamMessage()` 把新行追加进 `taskLogText` 并写进 `#appTermPane`，但 `taskLogText` 只在 `startTaskWatch()`（**提交任务那一刻**）被清空并建立流——页面刷新之后既没有流在跑、`taskLogText` 也是空的；
- 顶栏「日志」`openLogConsole()` 在 `running=true` 时直接 `return`，把刚 fetch 到的 `/api/logs/full` 的 `lines` **直接丢掉**（注释原话「SSE 正在实时写入，不重复拉取正文」）；底部「展开日志」`toggleLogBox()` 则只写一句「暂无输出」，从不补历史。

叠加起来：超分这种**长时间没有新输出**的阶段，只要面板不是「从提交那一刻起一直开着」，就必然是空白——越跑得久越像卡死。

**改法**（只动 `web/index.html`，不改 SSE 协议、不改进度语义）：

- 新增 `prefillTaskLog()`：面板为空且 `taskLogText` 为空时，用 `/api/logs/full` 的 `lines` 铺底；已有内容则直接返回，不覆盖（避免和 SSE 抢同一个终端）；
- `openLogConsole()` 的 `running` 分支：`await prefillTaskLog()` 之后再 `if (!sseSource) openLogStream()`——刷新过的页面在这里重新接上流，继续追新行；
- `toggleLogBox()` 改 `async`，展开时先 `prefillTaskLog()`，补到内容就不再显示「暂无输出」；
- 版本 `1.0.2 → 1.0.3`：`app/settings.py` / `pyproject.toml` / `web/index.html` 的 `appVerTag`，外加 4 处静态资源 `?v=` 一起跟（`test_version.py` 会把它们比对到 `VERSION`）。

**验证**：

- `pytest tests/unit -q` 全绿；中途 `test_version.py::test_static_refs_all_carry_cache_busting_version` 先因 `?v=1.0.2` 报错，同步到 1.0.3 后通过（正好证明这条联动测试在守门）。`ruff check app tests` All checks passed。
- 未验证：真任务在跑时展开面板的观感（要一次运行中的超分/生视频任务；本机写这版时服务未起、无在跑任务）。结构化进度（`stage/current/total/percent/eta`）与超分 token 解析属于 #21 第二部分，不在本版。

**回滚**：`git revert` 本版提交；改前备份 `web/index.html.bak-20261223e`。

## 1.0.2 —— 提示词跨拍一致性三条体检（2026-12-22）

**现象**：1.0.0 的拍级体检只查「有没有写 `subject_definitions`」（`W_BEAT_NO_SUBJECT_DEFS` / `W_NO_SUBJECT_DEFS_ANYWHERE`），不查「各拍写的定义是否一致」。所以第 1 拍写「深灰夹克、短寸头」、第 3 拍写成「西装、背头」，体检照样全绿，跑出来却像两个人——长片「越跑越不像」里属于写入侧的那一半，当时没有任何拦截。同理 `(S1)` 在某一拍变成 `(S2)` 不报（结果是音色串位），定义行漏写 `→ <Picture N>` 不报（主体与参考图绑定落空）。

**根因**：`app/jobkit/promptcheck.py` 的 `check()` 里，`SUBJECT_DEFS` 只判「本拍有没有 `subject_definitions:` 这个标题」，没有任何跨拍比对；`SPEAKER_ID` 也只判「本拍有没有 `(Sn)`」，不跟踪同一主体绑的是哪个号。

**改法**：

- `check()` 新增三条 warn，都只在 ≥2 拍时跑，全部是字符串判定、不猜语义：
  - `W_SUBJECT_DEF_CHANGED`：同一 `<Subject N>` 的定义文字跨拍不一致（空白、大小写、中英标点归一后再比）；
  - `W_SPEAKER_DRIFT`：同一 `<Subject N>` 绑的 `(Sn)` 跨拍变了；
  - `W_ARROW_MISSING`：定义行没有 `→ <Picture N>`。
- 新增 `_def_block()` 逐行取定义段：只在 `subject_definitions:` 之后、下一个段标题（`summary:` / `detailed_description:` 等）或空行之前判定箭头。**这一步是误报防线**：第一版按空行收尾，遇到定义段后面紧跟 `detailed_description:` 的写法，正文里的 `<Subject 1> (S1) says …` 全被当成缺箭头，6 拍样例一次报出 12 条；`retention_analysis` 的 `<Picture 1>: reference for …` 同样被误报。
- 前端 `web/index.html` 的 `DIAG_EN_TPL` 补三条英文模板（中文界面仍用后端 message）。
- 版本 `1.0.1 → 1.0.2`（三处联动：`app/settings.py` / `pyproject.toml` / `web/index.html` 五处）。

**验证**：

- 新增 `tests/unit/test_promptcheck.py` 6 条（三条规则各一脏一净）。全量 `pytest tests` 退出码 0；`ruff check app tests` All checks passed。
- 样例取自 `data/history.json` 里一条真实 6 拍提示词（5,511 字符：每拍重复同一份定义、`(S1)=老吴`、`(S2)=老板`、箭头齐全）：**干净跑 0 命中**，零误报。
- 故意改坏三处（第 3 拍服装改成 `charcoal suit, no tie`、第 4 拍老吴写成 `(S2)`、第 5 拍删掉箭头）后重跑：**恰好 3 条命中**，与三处改动一一对应。
- 未验证：真片；未做：`retention_analysis` 等段落的语义一致性（属于语义，程序判不准，不做）。

**发布前实测修正（同日）**：把真链路跑了一遍（`/api/preview-cmd` 四组写法 + 42 个 GET 路由 + 静态资源 + 日志尾），测出两个口径缺口——定义行只认 `<Subject 1> → <Picture 1>: …` 一种写法，用户手写成全小写 `<subject 1>` 或全角冒号 `：` 时定义段整段匹配不上，**定义漂移会被静默跳过**（实测两组都不报）。改法：`DEF_LINE` / `SUBJECT_LINE` / `ARROW` 加 `re.IGNORECASE`、冒号改 `[：:]`、段标题匹配同时容忍全角冒号；补 2 条单测锁住这两个形态。再测：原样 0 命中，半角 / 小写 / 全角 / 通篇小写四组都报 `W_SUBJECT_DEF_CHANGED`。

**单拍也查箭头（同批）**：按实测结论把 `W_ARROW_MISSING` 从「≥2 拍」的块里提出来，改成每拍独立检查——它不需要跨拍比较，而单拍（3s 短片）是跑得最多的形态，挂在多拍条件里等于对最常用写法不设防。另两条（定义漂移、说话人漂移）天然需要两拍比对，保持原样。接口复核：单拍缺箭头报 `W_ARROW_MISSING`、单拍带箭头不报、6 拍四组写法行为不变；补 1 条单测。

**图片模式不再报窗口类诊断（同日）**：切到文生图时 `frames` 固定为 1，而 `window_frames` 还留着上次视频的 73，于是每次都提示「单窗 73 帧比整段 1 帧长，实际只跑一窗」——这句话描述的是分窗参数，跟这一张图毫无关系，属于纯噪音。改法：`window_mode=manual` 的诊断块加 `mode != "image"`，图片模式整块跳过（图片不跑分窗，窗口值也不进命令行，跳过无副作用）。补单测 2 条（图片不报 / 视频照报）。复核：`mode=image` 只剩 `W_QUANT_FROM_CKPT`，video / 故事板 / swap 行为不变。

**英文界面补齐 39 条缺词（同批，2026-12-23）**：主页交互全量检查时发现——切到 EN 后，任务提示与图库按钮仍整句中文（如「批量删」「已入队，轮到就自动开跑」）。根因：`web/index.html` 的 `I18N.en` 只有 1163 键，`I18N.zh` 有 1202 键，缺的 39 键共 46 个 `T()` 调用点在 en 下走 `T()` 的中文兜底，于是中文露在英文界面上。改法：只给 `I18N.en` 补这 39 条（toast 类 22、`gal.btn_*` 4、`log.*` 3、`btn.*` 3、`cli/task/oombar/common` 共 7），值里避开单引号以免破字符串字面量；版本号与 `?v=` 都不动（本次只改 `index.html` 内的字典，`pig.css` / `pig.js` 未动，不需要刷静态缓存键）。验证：审计脚本回读 `I18N.zh 1202 / I18N.en 1202`、双向差集均为 0；页面重载 `appVerTag=v1.0.2`、`data-i18n` 节点 668 个、console warn/error 0 条、「批量删」已显示为 `Batch delete`；`ruff check app tests` All checks passed、`pytest tests` 退出码 0。另核出 `pg.that_slot` / `pg.mp_empty_tt` / `status.ready` 三个键两本字典都没有，但调用处都带中文 fallback（不会显示裸 key），判不做。

**主页交互全量检查（同日，无代码改动）**：417 个内联 `onclick` 元素引用 209 个不同函数，源码定义 788 个、**引用缺失 0**；11 个 `<script>` 全是普通脚本（`type=module` 为 0），顶层函数都在全局，内联 `onclick` 必然可解析；8 处 `addEventListener` 裸函数名 handler 全部有定义（共 59 处监听）；89 个 `<select>` 配 103 个 `onchange` 属性 + 1 处全局 change 委托；重复 id 0、console warn/error 0。页签与面板状态自洽（`nav-video` 带 `active` 时可见面板恰为 `vidCol1/2/3/4` + `pup-1`，`swpCol*` / `imgCol*` 高 0）。唯一易碎点：`gmpPlayAll` 同时是函数名与元素 id（DOM id 映射被函数声明覆盖，当前行为正确，仅记录）。取证限制：内置浏览器离屏（`winH=0`、`viewport=0x0`）下无法真实点击，结论来自源码静态核对 + 接口实测。

**README 与发布包形态对齐（同日，发版时发现）**：`tools\build-portable.ps1` 默认出轻包，加 `-WithEngine` 才把 `engine\` 打进去。1.0.0 / 1.0.1 发上去的 `-full.zip` 都只有 29 MB、不含 `engine/`，而 README 第 15 行承诺「单包已含引擎，解压双击即可」、第 17 行承诺「8 个 81 MB 分卷 + `merge-and-unzip.bat`」——后者是 v0.15.1 时代的方案（见 `docs/releases/v0.15.1.md`），v1.0.0 起打包脚本改成默认轻包后再没产出分卷，承诺一直空转。处理：1.0.2 改用 `-WithEngine` 重打成 667.4 MB 真单包（699,850,536 B，sha256 `881bc05a…`，与 `SHA256.txt` 逐位一致；下载链 302→200）；README 第 15 行补「自 `v1.0.2` 起才真正把引擎打进去」并注明更早的 `-full.zip` 是轻包，第 17 行删掉分卷与 `merge-and-unzip.bat` 整段，改成「约 667 MB、单连接下载、与同页 `SHA256.txt` 校验」。`docs/releases/v0.15.1.md` 属历史存档（记录当时确有其事），不改。用户选的是「不做分卷」。

**回滚**：`app/jobkit/promptcheck.py.bak-20261222h`（首版）、`app/jobkit/promptcheck.py.bak-20261222i`（口径修正前）、`app/jobkit/plan.py.bak-20261223a`（图片模式改动前）、`web/index.html.bak-20261222h`、`web/index.html.bak-20261223b`（英文补词前）、`README.md.bak-20261223c`（README 改写前）、`app/settings.py.bak-20261222h`、`pyproject.toml.bak-20261222h`、`CHANGELOG.md.bak-20261222h`；单拍那条改动前的回滚点是提交 `58926b5`。

## 1.0.1 —— 引擎升 0.5.26（2026-12-22）

**背景**：1.0.0 发布时随包引擎仍为 0.5.25；上游 12-20 发的 0.5.26 在 Ada（sm_89）INT8 + Spark ON 上有 1.31× 端到端提速（上游实测 4090 27.54s→21.03s，SSIM 0.9317 / PSNR 32.43 dB，标注 zero quality loss），本机显卡正是 Ada sm_89 + INT8，收益直接落在主渲染路径。

**改法（只换引擎，应用代码零改动）**：

- `engine\tela.exe` / `tela.dll` 换成 0.5.26（140,701,184 B / 139,299,840 B，2026-12-20 16:33），`abi` 仍为 **v5**，无接口变更；代码里也没有钉死引擎版本（`/api/status` 是实时 `tela.exe --version` 读出来的）。
- `engine\presets\` 随版本更新：`ideogram4.6.txt` 95 B → 58 B；新增 `recipes.json`（5,221 B），对应 0.5.26 新的 `tela pull <recipe>`（带 SHA 校验）。
- `engine\assets\` 七个文件（3× act-scales + `qwen2-tokenizer` 4 件）与 0.5.26 发行包同名同尺寸，保持不动。
- `engine\ffmpeg.exe` / `ffprobe.exe`、`avcodec-59`/`avformat-59`/`avutil-57`、`cudart64_13`/`cublasLt64_13` 全部保留——**0.5.26 发行包的 `bin\` 不带 ffmpeg，不能整包覆盖**。
- 新补 `engine\include\`（`tela engine.h`、`tela w4a4_c.h`）与 `engine\lib\tela.lib`（发行包自带的 C 头与导入库，本应用不用，留给以后写扩展）。

**验证**：

- `engine\tela.exe --version` = `sfumato tela 0.5.26 (abi v5)`。
- 重启本地实例（`tools\stop-tela.ps1` → `tools\start-tela.ps1`）后读 `/api/status`：`doctor.tela_version = 0.5.26`、`gpu_cc = 89`、`cuda_runtime = 13.5`、`vram_presets.busy = false`、`task.running = false`。
- 应用侧 `pytest tests` + `ruff check app tests` 全绿（见下「校验」）。
- **实测跑片（冒烟）**：走应用 `/api/preview-cmd` → `/api/generate/video` 真提交（fl2va INT8 + Spark ON + euler 8 步 + 608×352 + 73 帧 + `--audio generate`），`rc=0`，总墙钟 **26.4 s（含 19.5 GB INT8 底座冷加载）**，`progress=完成`、`last_error` 空。产物 `outputs\videos\vid_1222_221035_73f_608x352_Beat1subject_definitionsSubj.mp4`（298,210 B）：ffprobe 复核 h264 608×352、`nb_frames=73`、24 fps、`duration=3.0417 s`、AAC 音轨 97 帧；1.5 s 处抽帧 `_preview\smoke-1222-0526.png` 画面干净无噪点。顺带验证体检链路未受引擎升级影响：首版词缺 `(S1)` 立刻报 `W_DIALOGUE_NO_SPEAKER`，补上后 `has_warnings=false`。

**已知代价（沿用 1.0.0 段记录，不是本版新问题）**：超分（RelayVSR flash VAE）路径 0.5.26 比 0.5.25 慢 1.6–1.9×（本机 sm_89 两组实测：608×352→1216×704 73f 5.61s vs 4.34s；736×1312→1472×2624 13.66s vs 8.34s），主渲染不受影响；0.5.26 的超分在 sm_86（RTX A4000）有噪点，上游 #514，本机 sm_89 复现不出。

**回滚**：

- 引擎：`engine\_backup_0.5.25-20261222\`（整目录 1.2 GB，备份时排除了历次 `_backup_*`）。把其中的 `tela.exe`（136,782,848 B，2026-12-18 16:52）、`tela.dll`（135,557,632 B）、`presets\` 覆盖回 `engine\` 即可；`include\`/`lib\` 删掉不补也行。
- 应用侧：`app\settings.py.bak-20261222g`、`pyproject.toml.bak-20261222g`、`web\index.html.bak-20261222g`、`README.md.bak-20261222g`、`docs\user-guide.md.bak-20261222g`、`CHANGELOG.md.bak-20261222g`。
## 1.0.0 —— 首个正式版（2026-12-22）

**定位**：0.15.x 线的收口版，从此按“正式版”维护 —— 默认设置下长片可跑通、体检不漏报、字幕兜底可用。

- **能力集合**（这版承诺的范围）：ref2va 多角色对白（`(S1)/(S2)` + `<d>[Chinese]`）、中英双语界面（默认中文可切英文）、字幕后处理（裁切 / 遮黑 `bar`，比例上限 20%）、拍级体检、自动分窗（按 `||` 一拍一窗，真下发 `--window-frames/--window-overlap/--window-position`）、RelayVSR 超分、RefMod、导演包导出、提示词库、连跑与队列。
- **本次唯一代码改动（#19 体检漏报）**：
  - **现象**：整支片每一拍都引用 `<Subject 1>` / `<Picture 2>`，但全篇没有一行 `subject_definitions:` —— 体检一条都不报，直接放行。peng9725 在 #19 报的就是这条（`W_BEAT_NO_SUBJECT_DEFS` 在所有拍都缺定义时不告警）。
  - **根因**：`app/jobkit/promptcheck.py` 里判断是 `if with_defs and missing:`。`with_defs` 是“写了定义的拍”列表，全篇没写时它是空的，于是最糟的写法恰好绕过告警；只有“部分拍漏写”才会报。
  - **改法**：补一个 `elif missing:` 分支，新增码 `W_NO_SUBJECT_DEFS_ANYWHERE`（中文文案写明“没有任何一拍给出定义”，与“某拍漏写”的 `W_BEAT_NO_SUBJECT_DEFS` 互斥、不重复报）；纯景物拍（不引用实体）仍然不报，避免空镜误报把这条 warn 变成噪音。前端 `web/index.html` 的 i18n 文案表补了对应英文。
  - **验证**：`tests/unit/test_promptcheck.py` 新增 2 条（全篇无定义必报且不与旧码重复、纯景物不报），该文件 22 条全绿；全量 `pytest tests` 全绿，`ruff check app tests` 全过。
  - **回滚**：`app/jobkit/promptcheck.py.bak-20261222f`、`tests/unit/test_promptcheck.py.bak-20261222f`、`web/index.html.bak-20261222f`。
- **同期收口的两个 issue（代码早已落地）**：#11 中英双语（0.15.27 起壳层 + 全站铺开）已关；#16 长片自动分窗（0.15.65–0.15.68 三处落地，`docs/user-guide.md:186` 为准）已关。
- **已知限制（写清楚，别当 bug 反复报）**：① 末拍台词仍可能被模型画成画面字幕 → 用字幕后处理遮黑兜底（0.15.69 已修“差一行漏末行”）；② 一拍内部多镜仍会叠影，体检 `W_BEAT_MULTI_CUT` 会拦，修法是拆成多拍；③ 引擎 0.5.26 的超分在 sm_86 卡上有噪点（上游 #514，本机 sm_89 复现不出），且 0.5.26 比 0.5.25 VAE 解码慢 1.6–1.9 倍。
- **回滚整版**：`app/settings.py.bak-20261222f`、`pyproject.toml.bak-20261222f`、`web/index.html.bak-20261222f`、`README.md.bak-20261222f`、`CHANGELOG.md.bak-20261222f`。

## 0.15.69

- **现象**（0.15.68 上线后第一次真跑：`POST /api/generate/video` 带 `safe_crop_pct=20 / safe_crop_mode=bar`，6 拍 549 帧）：成片 `…_safe.mp4` 生成成功、608×352 尺寸不变，但抽帧量亮度发现**画面最后一行（y=351）仍是原片**——199 个亮像素、峰值 232，正好把字幕最底一条露出来。y=280 以上已全黑（≤5），说明只漏末行。
- **根因**：`app/media.py::bar_filter()` 用的是小数表达式 `y=ih*0.8000` / `h=ih-ih*0.8000`。`drawbox` 的坐标按整数落地，`h` 被截断（352×0.2=70.4 → 70 行），于是盖区只到 y=350，末行留给原画面；yuv420p 色度按 2×2 采样，边界行对齐错位时会更明显。
- **改法**：`bar_filter()` 的起盖行先按偶数取整再算高度——`y=trunc(ih*<keep>/2)*2`、`h=ih-trunc(ih*<keep>/2)*2`，盖区一直贴到底边；docstring 写明这次实测数字。UI 侧不动（选项与文案不变），`crop` 分支本来就用 `trunc(ih*keep/2)*2`，不受影响。
- **验证**：`tests/unit/test_safe_crop.py` 对 `bar_filter` 的断言改成新表达式（全量单测全绿、`ruff` 全过）。真片离线复测（同一支 6 拍原片）：修正后 280–351 行最大亮度 5、亮像素 0，y=278/279 仍是原画面正常过渡；走 `media.crop_bottom(mode="bar")` 代码路径确认返回 608×352 且 filter 就是新串。未验证：再跳一次整片回调（本次已用 0.15.68 跑通回调链，只改了滤镜串，重跑留给下次跑片顺手复核）。
- **回滚**：`app/media.py.bak-20261222e`、`tests/unit/test_safe_crop.py.bak-20261222e`、`CHANGELOG.md.bak-20261222e`。

## 0.15.68

- **现象**（0.15.67 之后跑 6 拍全量时实测）：末拍（20.6–22.6 s）模型自己把台词画成画面底部字幕「那就按这个版本报上去」，engine 的 `[CMD]` 行里没有任何 sub/caption 参数，提示词加 `No on-screen text or subtitles anywhere in frame.` 同 seed 复跑仍然照画（还顺手改了道具），即生成侧行为、壳层无开关可关。
- **根因**：不是提示词能压住的东西（known-issues #14 已记 A/B 结论）。唯一确定可控的是壳层成片后处理：把画面底部那条字幕区处理掉。实测该片（608×352）字幕占行 y=282–331，即高度 80.1%–94.0%，所以裁 6/8/10% 只能削掉一部分、留残影，必须 ≥20% 才彻底清；而裁 20% 会把桌面与人物脚部一起丢掉。
- **改法**：
  1. `app/media.py`：`SAFE_CROP_MAX` 15→20；新增 `SAFE_MODES=("crop","bar")`、`safe_mode()`、`bar_filter()`（`drawbox=…color=black:t=fill`，画面尺寸不变、只底部遮黑）、`safe_filter()`；`crop_bottom()` 增加 `mode` 参数（crop=裁掉 / bar=遮黑），返回值带 `mode`。
  2. `app/jobkit/plan.py`：`_safe_crop_pct()` 上限跟着到 20（注释写清 80%–94% 实测依据）；新增 `_safe_crop_mode()`（只认 crop/bar，其它退回 crop）；`effective` 里加 `safe_crop_mode`。
  3. `app/jobkit/uiadapter.py`：`to_request` 透传 `safe_crop_mode`。
  4. `app/runner.py`：`_apply_safe_crop()` 读 `safe_crop_mode` 交给 `media.crop_bottom()`，notes 文案带上方式与比例（`底部安全区处理没做成（bar 20%）…`）。
  5. `web/index.html`：`vidSafeCropSel` 选项改成「关 / 裁底部 10%（减轻，仍留残影）/ 裁底部 20%（彻底清掉，构图略损）/ 遮黑底部 20%（保留构图）」；新增 `safeCropPick()` / `safeCropKey()` 把选项值解析成 `{safe_crop_pct, safe_crop_mode}`，提交与参数快照改用它、读回参数按 `mode:pct` 还原；中英 label/tooltip 重写（写明实测行位与两种方式的代价）。
  6. `tests/unit/test_safe_crop.py` 5→9 条：上限 20、mode 回退、`bar_filter` 不变尺寸、`safe_filter` 分派、bar 关掉回空串。
- **验证**：全量 `tests/unit` 全绿、`ruff check app tests` 全过、`import app` 正常。真片离线实测（拿 6 拍原片当输入，非重跑引擎）：`crop 8%`→608×322、`crop 10%`→608×316、`crop 20%`（`vid_6beat_crop20.mp4`）→608×280、`bar 20%`（`vid_6beat_bar20.mp4`）→608×352 尺寸不变；抽 21.0 s 帧确认 crop20 与 bar20 都能把字幕完全盖掉，crop20 丢桌面下沿、bar20 保留构图但留一条黑边；音频 `-c:a copy` 保留（32 kHz stereo）。未验证：UI 上真点一次出片（需重启实例后手点或真跑一拍）。
- **回滚**：`git revert` 本版提交；改前备份 `app/media.py.bak-20261222d`、`app/runner.py.bak-20261222d`、`app/jobkit/plan.py.bak-20261222d`、`app/jobkit/uiadapter.py.bak-20261222d`、`web/index.html.bak-20261222d`（更早 0.15.66/0.15.67 批为 `…-b` / `…-c`）。

## 0.15.67

- **现象**（自查，不是用户报）：`data/model_catalog.json` 里参数档 1 指向的混合底座 `minimax_h3_hybrid_fl2va_ref2va_b25-49-int8`，`lora=auto` 时生成日志里出现 `--lora none`——角色 LoRA 一条都没挂，ref2va 底座裸跑，成片明显发糊。同一台机上手工指定 `pika_h3_flex_ref2va_v1_bf16:0.8` 就正常（2 拍验证片即如此跑出）。
- **根因**：`app/jobkit/plan.py::_auto_lora_pick()` 先判 `if "fl2va" in low` 再判 `role_of(...)=="ref2va"`。混合底座名字里同时带 `fl2va` 与 `ref2va`，`"fl2va" in low` 先命中，于是去 `loras/` 里找 `fl2v_turbo_8step` 或名字带 `fl2v` 的权重；本机没有纯文生权重，`first()` 返回空，最终落到 `--lora none`。
- **改法**：`plan.py` 两处分支各加一个 `and "ref2va" not in low`——混合底座归到 ref2va 那条（`_lora_rank` 已把 pika 6 步置顶，取到的就是它）；纯 `fl2va` 底座行为不变。无新增兜底，只改判定归属。
- **验证**：新增 `tests/unit/test_auto_lora.py` 5 条（混合底座挂 pika、只有纯文生权重时宁可空着、纯 fl2va 仍取 `fl2v_turbo_8step`、生图不挂、loras 目录空回空）；全量 `tests/unit` 全绿、`ruff check app tests` 全过。未验证：真片复跑（重启实例后由 `preview-cmd` 复核 `--lora` 一行，再决定是否跑片）。
- **回滚**：`app/jobkit/plan.py.bak-20261222c`（另含 settings/pyproject/index.html/CHANGELOG 同后缀备份）。

## 0.15.66

- **现象**（0.15.65 发布后自查，不是用户报）：①单镜片（提示词里没有 `||`）整段跳过体检——`data/history.json` 里 6 条视频任务全是单镜，一条都查不到，0.15.65 刚加的三条 warn 对单镜全哑，而 issue #16 里能正常出声的 5 秒对照恰恰是单镜带台词；②多拍里纯景物拍（不引用任何实体）也被 `W_BEAT_NO_SUBJECT_DEFS` 报，误报攒多了人会习惯性无视这条。
- **根因**：①`app/jobkit/promptcheck.py::check()` 第一行 `if SECTION_SPLIT not in text: return []`，没有分隔符就直接返回空列表，下面所有按拍判定的规则（硬切 / 引号 / `<d>` / `(S1)` / `<Audio N>`）全部不执行；②`W_BEAT_NO_SUBJECT_DEFS` 的判定只看「这一拍有没有 `subject_definitions:`」，不看这一拍到底有没有引用实体，空镜拍因此被误报。
- **改法**：①去掉早退，单镜按一拍处理（`segments()` 原样返回整段、`beats()` 返回 1 条），台词与 `<Audio N>` 规则照跑；②新增 `ENTITY_REF` 正则（`<Subject N>` / `<Picture N>`），该条 warn 改成「既引用实体、又没写定义」才报，纯景物拍放过；③`app/jobkit/plan.py:637` 那段注释改成与 0.15.65 实际行为一致（原文还写着「语言标签一律不碰」，已不成立）；④`docs/user-guide.md` 6.2 / 6.4 / 7.4 同步口径（每拍自带定义、空镜可不写、单镜照样全查）；⑤`web/index.html` 的 `W_BEAT_NO_SUBJECT_DEFS` 英文模板改成「references <Subject N> / <Picture N> but has no subject_definitions」；⑥版本三处 0.15.65→0.15.66，四个静态资源 `?v=` 同步。
- **验证**：`tests/unit/test_promptcheck.py` 16→20 条（单镜缺 `<d>` 报、单镜写全安静、单镜 `<Audio 2>` 越界报、空镜拍不报定义）；全量单测全绿、`ruff check app tests` 全过。进程内实测：`<Subject 1> says with a grin: [Chinese] "早啊？"` 在 0.15.65 上返回 `[]`，现在返回 `W_DIALOGUE_UNTAGGED`；`/api/preview-cmd` 走真实接口复测（`expert_override=false`）三条 warn 正常出现在 `conflicts` 里。未验证：真片复跑（等 peng 新提示词 / 显卡空出）。
- **回滚**：`git revert` 本版提交；改前备份 `promptcheck.py.bak-20261222b`、`test_promptcheck.py.bak-20261222b`、`plan.py.bak-20261222b`、`user-guide.md.bak-20261222b`、`index.html.bak-20261222b`、`settings.py.bak-20261222b`、`pyproject.toml.bak-20261222b`。

## 0.15.65

- **现象**（issue #16，peng9725 的 14 拍复跑）：0.15.62 上分窗已经修好（14 窗、280/280 步、`peak_vram=26.93GiB`、全片无叠影），但 6–49 秒的 13 拍全部画成老吴近景，老板（`<Picture 2>`）再没出现，老板的台词由老吴的声线和口型承载；两轮 ASR 全程只有 `speaker=1`。他把人物改成内联 `the boss (<Picture 2>)` 重写一遍，结果完全一致。
- **根因**（在我们的文档，不在他的写法）：`docs/user-guide.md` 6.2 节第 4 条教的是 `… then speaks with a smug grin: [Chinese] "台词"` —— 缺 `<d>[Language] … </d>` 外壳、缺 `(S1)/(S2)` 说话人 ID。上游模型卡（`skills/tela/models/minimax-h3.md`）第 1、2 条硬规则正是「台词不许省 `<d>`」「`<d>` 必须配 `(S1)/(S2)`，跨拍跨窗不变」。另外 6.2 的 `subject_definitions` 示例写的是 `… defined by <Picture 2>.` 这种散文句，规范里没有这个写法，要求的是显式 `→ <Picture N>` 绑定身份、外观、服装、参考来源四项。还有一层结构性原因：`||` 切出的每一拍是独立送 text encoder 的（`models/h3/pipeline/encode.cpp` 的 `window_prompts()` 逐窗编码本拍文本），全局前言段不会被后面的拍继承，所以「5 秒单镜能成、14 拍不能成」。
- **改法**：
  1. `app/jobkit/promptcheck.py` 新增三条确定性判定（不猜语义，只查标记在不在）：`W_DIALOGUE_UNTAGGED`（有引号台词却没 `<d>`）、`W_DIALOGUE_NO_SPEAKER`（有 `<d>` 却没 `(S1)/(S2)`）、`W_BEAT_NO_SUBJECT_DEFS`（多拍里有一拍漏写 `subject_definitions:`，那条是 warn，因为定义不继承）；`check()` 的模块说明同步改写成新规则清单，并写明 `--audio forced` 例外。
  2. `web/index.html` 的 `DIAG_EN_TPL` 补三条英文模板，英文界面不再回落到中文原文。
  3. `docs/user-guide.md`：6.1 硬规矩从三条扩到四条（加「每拍独立编码、定义不继承」）；6.2 的 `subject_definitions` 改用 `→ <Picture N>` 箭头写法并给出三条绑定要点；6.2 第 4 条台词改成带 `<d>` + `(S1)/(S2)` 的完整示例与四条说明；6.4 反例补「缺 `<d>`/缺 ID」「某拍漏写 `subject_definitions`」并指向拍级结构检查；7.4 自检清单补两条新体检码；第十章排障表把「某拍没声」的处置改成写 `<d>[Chinese] …</d>`，并新增「台词全落到一个人身上」一行。
- **验证**：`tests/unit/test_promptcheck.py` 从 11 条加到 16 条（缺 `<d>` 报、有 `<d>` 缺 ID 报、全对安静、漏写定义报、全写安静）；全量单测全绿（含版本三处一致、`test_diag_params` 的模板占位核对）。未验证：真片复跑（peng 那版 49 秒提示词还没发来）；未做：`<d>` 里语言标签本身的校验（只认壳在不在）。
- **回滚**：`git revert` 本版提交；改前备份 `docs/user-guide.md.bak-20261222`、`app/jobkit/promptcheck.py.bak-20261222`、`tests/unit/test_promptcheck.py.bak-20261222`、`web/index.html.bak-20261222`。
## 0.15.64

- **现象**（0.15.63 合并后自查发现，还没人报）：英文界面下点空提示词的「+ ||」，示例文案正确变成英文 `Shot one...` / `Shot two...`，但光标落在整段末尾（第二段结尾），不是第二段开头。
- **根因**：peng 那版空态分支用 `sample.indexOf('第二段画面')` 定光标。0.15.63 把 sample 换成 `T('prompt.cut_sample')` 后，英文界面 sample 是英文，`indexOf('第二段画面')` 拿回 `-1`，`setSelectionRange(-1, -1)` 不成立，光标留在 `syncVidField` 写值后的默认位置（末尾）。这是 0.15.63 那次 i18n 改造留下的口子。
- **改法**：`web/index.html::insertCutSymbol()` 把 `sep = '\n||\n'` 提到函数第一行，空态光标改成 `sample.indexOf(sep) + sep.length`（找不到就退到 `sample.length`），不再依赖任何中文字面量。新增 `tests/unit/test_prompt_cut_sample_i18n.py` 3 条：空态走 i18n、中英 key 都在、函数里禁止出现 `indexOf('第二段画面')` 且必须有 `indexOf(sep)`。
- **验证**：全量 550 条全绿。浏览器实点（自带浏览器 17861，英文界面）三组：①光标停在正文中间点按钮 → 在 20 字符处插入 `\n||\n`，长度 77→81，光标落到 24；②空态点按钮 → 得 `Shot one...\n||\nShot two...`，光标在分隔符之后；③`onmousedown` 的 `defaultPrevented=true`、`document.activeElement` 仍是 textarea、`selectionStart` 点前点后都是 20 —— 焦点与选区没丢。
- **回滚**：`git revert` 本版提交；与 0.15.63 只差这一个函数 + 一个新测试文件。
## 0.15.63

- **现象**（issue #17，peng9725 报的）：正向提示词里点「+ ||」，分隔符永远追加到末尾，光标停在中间也不动；连点两次底部会叠出两个 `||`。他自己提了 PR #18 修这个。
- **根因**（三处叠一起）：
  1. `insertCutSymbol()` 直接 `state.video.prompt.trimEnd() + '\n|| '`，从不读 `selectionStart/selectionEnd`；
  2. 按钮只有 `onclick`，没有 `onmousedown="event.preventDefault()"`——点下去的瞬间焦点从 textarea 跑到按钮，选区当场丢；
  3. `syncMirror()` 里 `el.value = val`，写回时把光标重置到末尾。
  另外他顺手指出：原来插的是 `'\n|| '`（`||` 后直接接正文），与手册第 252 行「`||` 独占一行，前后留空行」相反；0.4.36 及更早只认两侧带空格的 ` || `，独占行会被静默跳过，所以这个写法本来就是坑。
- **改法**：合并 PR #18（`afc2646` + `8475273`，merge commit `57efb3f`，保留他的署名为贡献值）：
  1. 按钮加 `onmousedown="event.preventDefault()"`；
  2. `insertCutSymbol()` 读选区插入 `'\n||\n'`，`focus()` 后 `setSelectionRange(start+len, ...)`，并恢复 `scrollTop`；空提示词时插示例骨架并把光标放到第二段开头；
  3. 新增 `tests/unit/test_prompt_cut_symbol.py` 3 条（正则核 `web/index.html` 的按钮属性与函数体内四件事）。
  我们补的一处（他版本里示例文本是硬编码中文，英文界面也显示中文）：空态示例走 `T('prompt.cut_sample', …)`，中英两份 key 都加。
- **验证**：本地全量 542 条全绿（他分支 worktree 里跑一遍 + 合并后主干再跑一遍）；他 PR 的四项 CI（3.11 / 3.12 / 3.13 / DCO）全绿，`mergeable: clean`。未验证：浏览器里真点一遍（合并时显卡被占用，没抢桌面；等空下来补截图）。
- **回滚**：`git revert 57efb3f`（merge commit），或按 `_backup` 惯例单独回退 `web/index.html` 与新增测试。
- **评审结论**：可合。两个小瑕疵留档——①他的测试用正则锚定 JS 字面量，以后动这个函数要连带改测试；②在 worktree 里跑测试必须 `cd` 进 worktree，否则 `test_version` 的根目录检测指回主仓会假红三条。

## 0.15.62

- **现象**：issue #16 那条 49 秒提示词里，第 1 段 3096 字塞了两个 `Hard cut`（等于三个镜头）、`||` 落在引号里、还引用了不存在的 `<Audio 1/2>`。分窗修好之后，这一拍内部照样是两三个构图在打——叠影的另一半在提示词里，不在参数里。
- **根因**：程序只认 `||` 的数量（`gpuplan.count_beats`），从不看「一拍里有几个镜头」。用户看到「8 段 / 8 窗」以为对齐了，其实一拍里塞了多镜，任何窗长都救不回来。
- **改法**：新增 `app/jobkit/promptcheck.py`（确定性判定，不联网、不猜语义），`plan.py` 在 `mode=video` 归一化后调用，结果作为普通诊断进诊断区：
  1. `W_BEAT_EMPTY`：`||` 连用或首尾留空，实际拍数 ≠ 段数；
  2. `W_BEAT_MULTI_CUT`：单段 ≥2 个 `Hard cut` / `硬切` → 一窗多镜；
  3. `W_BEAT_QUOTE_BREAK`：单段引号不成对 → `||` 把台词切开；
  4. `I_BEAT_LONG`：单段 >1200 字（软提示，`info` 不占警示位）；
  5. `W_AUDIO_REF_MISSING`：`<Audio N>` 超过挂载的音频槽（ref2va 只有 1 个）；
  6. `W_BEAT_TOO_DENSE`：每拍分到 <73 帧（引擎最小窗长）。
  前端 `DIAG_EN_TPL` 补了这 6 条的英文模板，英文界面不再落回中文原文。手册 §7.4 加了对应说明。
- **验证**：新增 `tests/unit/test_promptcheck.py` 11 条；全量单测 540 条全绿。进程内预览按 #16 那样的提示词（2028 字首拍 + 2 个 Hard cut + `<Audio 2>` + 无音频）实测输出：`W_BEAT_MULTI_CUT`（2 个硬切 = 3 个镜头）、`I_BEAT_LONG`（2027 字）、`W_AUDIO_REF_MISSING`（Audio 2 / 0 槽），同时窗口参数照发（6 段 → 6 窗，243f/39f/warmup:4:5）。未验证：真片；未做：`[Chinese]` 这类语言标签校验（程序判不准）。
- **回滚**：删 `app/jobkit/promptcheck.py`、撤 `plan.py` 那段调用即可；其余是文案与版本号。

## 0.15.61

- **现象**（issue #16，peng9725 报的）：1920×1088 / 49s / 8 拍，`window_mode=auto`，界面绿字写「对齐 8 窗（每窗 192f≈8.0s，重叠 39f）」，成片却从第 3 秒起老人大脸与办公室全景持续双曝光、台词跟着错乱。同 prompt 同种子降到 1056×608 单趟直出，叠影轻很多但分镜仍不对——因为单窗还是装了两镜。
- **根因**（两处，各算一遍）：
  1. `app/jobkit/flags.py` 的 `_window()` 只在 `window_mode == "manual"` 时展开 `--window-frames/--window-overlap/--window-rope/--window-blend`；`auto` 一律返回 `[]`。于是 `app/jobkit/gpuplan.py` 里 `window_for_beats()` 反推出来的 `wf/wo`（它本来就保证 `windows_for(...)==beats`）只进了文案，没进 argv。
  2. 调用顺序也是帮凶：`app/api/jobs.py` 原先「先 `build_argv` 再 `_vram_plan`」，`gpuplan` 的判定结果根本无处落地。引擎拿不到窗参数就按显存自己切，一窗塞两镜 → 两构图 50/50 混合。
- **改法**（4 个后端文件 + 1 个测试，前端只改一句文案）：
  1. `gpuplan.py`：auto + 多拍分支仍无条件分窗（与 `docs/user-guide.md` §7.2「一拍一镜：窗数等于镜头数」一致）；返回值新增 `auto_window_params`（`frames/overlap/blend/rope/windows`），blend 固定 `warmup:4:5`（引擎不收 `auto`/`pin`）；新增 `judge_effective()` 把原先散在 `api/jobs.py` 的取值逻辑收进来；诊断文案改成「按 || 拍数分窗（已下发引擎）」。
  2. `flags.py`：`_window()` 认 `window_auto_params`，`auto` 有参数时照发四件套。
  3. `plan.py`：新增 `_auto_window_eff()`，`build_argv()` 首行先注入 auto 算出来的窗参数；只 `window_mode=auto` 且非生图、异常时维持原样不硬发。
  4. `api/jobs.py`：`_vram_plan()` 收敛成一行委托。
  5. `web/index.html`：`toast.split_auto` 中英各一句改口径（「窗数按 || 拍数对齐，每窗多长不在这里定」）。
- **验证**：全量单测 529 条全绿（新增 `tests/unit/test_auto_window_flags.py` 4 条：两种分辨率多拍都得 8 窗 + 四参数 + 文案含「已下发引擎」；单拍不发；`flags._window` auto 无参数仍 `[]`、off 仍是 `--window-frames 0`；`_auto_window_eff` 有参数才注入且不改原 dict）。
  - 就地对照（同一台 4080S、同一 payload 1920×1088/49s/8 拍/int8）：
    - 运行中的 0.15.60 → 文案「对齐 8 窗（每窗 192f≈8.0s，重叠 39f）」，`cmd_display` 里 **无** 任何 `--window*`；
    - 新代码临时实例（17899，验完即关）→ 文案「按 || 拍数分窗（已下发引擎）」，`cmd_display` 里 `--window-frames 192 --window-overlap 39 --window-rope local --window-blend warmup:4:5`，`auto_window_params.windows=8`。
  - 未验证：真跑一条 49s 成片确认叠影消失（需占卡，等用户开口）。叠影/未剪枝底座等归因问题按用户要求排在修复之后，尚无结论。
- **回滚**：`_backup/2026-12-21-0161-autowin/`（gpuplan.py / flags.py / plan.py / jobs.py / index.html 五个原文件）。

## 0.15.60

- **背景**：0.15.59 把「未探测」从「不支持」里分出来了，但判定依据仍是前端自己猜的 `cc>0`；后端 `app/modelcat.py` 的 `doctor_block` 其实早就给了 `cc_known` 与 `cc_state`（`unknown` / `unsupported` / `ok`），前端一直没用。同一个事实两处各算一遍，迟早再次分叉。
- **改法**（纯前端，后端契约不动）：
  1. `renderTopHardware()` 把 `doc.cc_known` / `doc.cc_state` 传进 `topHardwareSummary`。
  2. `topHardwareSummary` 先算 `archKnown = st.ccKnown === undefined || null ? cc > 0 : !!st.ccKnown`（老后端没有该字段时回退旧口径），未知分支用 `!archKnown || !cc`；不支持分支优先看 `st.ccState === 'unsupported'`，只有老后端（`ccState` 未定义）才回退 `!doc.cc_supported`。
  3. 设置页显卡下拉：`const ck = g.cc_known != null ? g.cc_known : doctor.cc_known; archKnown = ck == null ? !!cc : !!ck`，`· 架构待检测` 由它决定。
- **验证**：node 抽出函数喂五组状态——后端 unknown（`cc_known:false, cc 0`）、老后端无字段（`cc 0`）、unsupported（`cc 75`）、ok（`cc 89`）、以及「`cc_known:false` 但 `cc` 有值」的异常组合（必须不报不支持），中英十种输出全对。本机 `/api/status` 的 doctor 实测 `{'gpu_cc': 89, 'cc_known': True, 'cc_state': 'ok', 'cc_supported': True}`。单测 524 passed（新增/改写的 `test_hardware_unknown_arch.py` 5 条断言落在 `ccKnown` 上）；后端 `test_doctor_cc_state.py` 4 条原有断言继续覆盖三态。
- **回滚**：`_backup\2026-12-21-01560-ccknown\index.html`（改动前 = 0.15.59 状态）。

## 0.15.59

- **现象**（issue #14）：全新克隆、还没配 `engine/tela.exe` 时，顶栏红点写着 `NVIDIA GeForce RTX 4090 D (sm_0) · 架构不支持`；设置 → 运行显卡写 `48 GB · CUDA · sm<86`；模型体检写 `sm_?`。用户看到的是「这张卡不被支持」，实际只是**还没探测**。
- **根因**：后端 `app/modelcat.py` 在读不到 doctor 时给占位值 `gpu_cc: 0, cc_supported: false`；前端把「占位 false」和「已探测且不支持」压成同一个 `!cc_supported` 分支（`topHardwareSummary`），并用 `doc.gpu_cc || 0` 拼出 `sm_0`。设置页显卡下拉的 `sm<86` 标签早前已加过 `cc &&` 护栏，但缺 `cc=0` 时的中性文案；模型体检面板则直接 `sm_${doc.gpu_cc || '?'}`。
- **改法**（3 处前端 + 1 个词表键）：
  1. `topHardwareSummary`：`cc=0` 分支按「卡名有没有拿到」给两种中性提示——有名 `… · 架构待检测，先跑环境体检`，无名 `… · 未检测到显卡，先跑环境体检`，灯由 `dot err` 改 `dot warn`；`(sm_0)` 不再出现。同时把该函数四条结论（架构不支持 / 需补装运行库 / 待配置模型 / 提交 xG）全部走 `uiLang`，英文态 `architecture not supported` / `commit`。
  2. 设置页显卡下拉：`cc=0` 时标签给 `· 架构待检测`（en `· arch not detected`），只有 `cc>0 && cc_supported===false` 才 `· sm<86`。
  3. 模型体检硬件头：`gpu_cc` 为空时显示 `架构待检测`（新键 `check.arch_unknown`，zh/en 各一条），不再 `sm_?`。
- **验证**：把 `topHardwareSummary` 抽出来在 node 里喂三组假状态——`cc=0` → `dot warn | NVIDIA GeForce RTX 4090 D · 架构待检测，先跑环境体检`（en：`architecture not detected yet — run the health check`）；`cc=75 + cc_supported:false` → `dot err | (sm_75) · 架构不支持`；`cc=89` → `dot | (48G) · 提交 60G`（en `commit 60G`）。本机截图 `i14_top_en.png`（0.15.59 顶栏英文态 `commit 101.6G`）。新增 `tests/unit/test_hardware_unknown_arch.py` 4 条断言，全量单测 523 passed。
- **回滚**：`_backup\2026-12-21-01559-arch\index.html`（改动前 = 0.15.58 状态）。

## 0.15.58

- **现象**（issue #13）：H3 生图页右侧结果区那行灰字，显示的是 `16:9 横屏 · 5s · 自然长镜头 · 124 帧 / 5.17s · 种子 -1`；角色替换页显示的是 `跟随原片 · 5s · 自然长镜头 · 124 帧 / …`。也就是**明明在生图/换人页，脚下那行却在讲视频页的秒数、长镜头和帧数**——秒数、124 帧这两项跟图、跟换人都不存在任何关系。
- **根因**：`web/index.html` 的 `refreshFoot()` 早期只有一套取数逻辑，固定读 `vidAspectSel / pVidSec / vidPreset*Btn / vidWinSummaryTxt / vidSeedInp` 一组视频页控件，再把同一段 HTML 写进 `SECS = ['stgSwap','stgVid','stgImg']` 三个 section 的 `.pv-stage-foot`。后来按页签拆出 `footHtmlFor(sc)`，但换人分支仍走了视频路径（`pSwapDurSec` + 预设按钮 + `swpWinSummaryTxt`），生图分支的尺寸又取了胶囊里括号那段（换人页括号是「自动(9:16)」，于是把比例当尺寸打出来）。另外 `种子 ` 前缀是硬编码中文，英文态显示 `种子 1489`。
- **改法**（3 处，全在 `footHtmlFor`）：
  1. 抽 4 个小工具函数 `aspectText / mpText / pillSize / pushSeed`，三个分支共用；`pushSeed` 按 `uiLang` 出 `seed` / `种子`。
  2. **生图分支**：比例 · 实际尺寸（WxH）· 像素档 · 种子，不再出现秒数/预设/帧数。
  3. **换人分支**：比例（可为「跟随原片」）· 实际尺寸 · 像素档 · 种子；时长与帧数由原片决定，不重复显示。
  4. `pillSize` 改成只抓 `数字x数字`：生图页 `9:16 · 4MP (1536x2720)`、换人页 `自动(9:16) · 640x1152` 都能命中，且不会像上一版那样把 `4MP (1536x2720)` 整串当尺寸、再跟像素档 `4MP` 重复；`mpText` 顺带切掉括号尾巴（`0.7 MP (均衡)` → `0.7 MP`）。
  5. 视频分支保留原样，只把超长告警 `（超长会吃显存）` 与种子前缀改成双语。
- **验证**：无头 Edge 抓 `?lang=zh|en&p=image|swap` 的 DOM——生图页 `9:16 竖屏 · 1536x2720 · 4MP · 种子 -1` / 英文 `9:16 portrait · 1536x2720 · 4MP · seed -1`；换人页 `跟随原片 · 640x1152 · 0.7 MP · 种子 1489` / `Follow the source · 640x1152 · 0.7 MP · seed 1489`，两页都不再出现 `5s`、`自然长镜头`、`124 帧`。截图 `i13_image_zh.png`、`i13_swap_en.png`（1500×1250）。新增 `tests/unit/test_stage_foot_scope.py` 3 条断言：`footHtmlFor` 必须有 img/swp 分支、生图/换人分支里不得出现 `pVidSec`/`vidPreset*Btn`/`vidWinSummaryTxt`/`vidSeedInp`、种子前缀必须是 `uiLang` 三元。全量单测 518 passed。
- **回滚**：`_backup\2026-12-21-01558-foot\index.html`（改动前 = 0.15.57 状态）。

## 0.15.57

- **拆碎的说明块整段翻**：给 7 处「半句中文」的说明块补 `data-i18n-html` 整段替换（槽位号提示、`--mask` 文件名、单段上限三段、三句快览的三条尾巴、RefMod 强度尾巴、换人页 RefMod 整句），词表 zh/en 各 +10（`hint.slot_map` / `hint.mask_name` / `hint.seg_limit` / `hint.seg_len_body` / `hint.seg_overlap_body1` / `hint.seg_overlap_body2` / `hint.split_count_body` / `hint.refmod_strength` / `hint.refmod_swap_pre` / `hint.refmod_swap_post`）。
- **折叠体也跟语言走**：`applyLang()` 处理 `data-i18n-html` 后，同步刷新 `.pv-fold-body` 的 `data-pv-fold-text` 与 `title`（收起状态显示的正是这两个值，否则切语言后折着的说明仍是旧语言）。
- **JS 拼的提示条双语化**：`formatWinLongHint()` 里三行键值 + 一行弱提示改成 `uiLang === 'en' ? … : …`（单段上限 / 段长看显存 / 重叠 / 脚注）。
- **出图引擎说明**：`el.innerHTML` 那句改三元，英文 `Defaults to <b>native H3-Image</b> …`。
- `DYN_TEXT` +2（`视频 / 帧序列 latent.safetensors …`、`秒，直接填数字`）、`DYN_RULES2` +5（`填 Xs → 实际 Xs（N frames…）`、`留空走像素域引擎；本机扫到 N 个 latent 权重…`、`按块流式护航 (手动自定义)：… 单次整段直出。`、`N frames · Xs · 分窗参数不传…`、`自动(…) · WxH`）。
- **英文态实测（口径修正）**：用 HTMLParser 只数真实文本节点（旧脚本 `>…<` 正则会把 `title`/`data-pv-fold-text`/`data-i18n-html-zh` 这些**属性值**也当文本，0.15.55/56 报的 224 / 64 都偏高）。真实值：**0.15.55 = 192 → 0.15.56 = 32 → 0.15.57 = 10**。余下 10 个全是数据（8 条素材文件名、`RTX 4080 SUPER (32G) · tela 0.5.25 · 提交 X G`）＋语言开关自己的「中文」。
- 校验：`node --check` 9 块 0 错、`pytest tests\unit` 514 passed、`ruff` 干净、`/healthz` 0.15.57。

## 0.15.56

- **DYN_TEXT 补表 + 跳过规则修正**：英文态实测残留中文文本节点 **224 → 64**（唯一串 179 → 约 50）。
  - `DYN_TEXT` 新增约 154 条 zh→en：画质档（`0.2 MP（极省）`…`2.0 MP（官方上限）`，全角/半角括号两套）、编码档四选、`dna:4/8/16 (4 步)` 两套括号、`liteca（…）`、`0.23MP/0.46MP/0.70MP` 三档、`不用预设 · 直接用本页参数`、`RelayVSR 极速`、`— 或直接从生成历史里选 —`。
  - 按钮与字段名：`下载/下载视频/保存原图/浅色/展开日志/停止任务/全选/取消/双栏对照/拉幕对照/取尾帧 → 首帧/复用参数/导出素材包/同步播放/同步暂停/归零对齐/预览旋转 90°/→ 送去角色替换/→ 送去生视频/多留余量/常规/少留余量` 等；参数区 `重绘强度/差异扩散/面部修复/外扩 px/羽化 px/负向提示词/参考图像素档/关键帧锚定/关键帧释放点/视频 CRF/色彩格式/视频编码器/NVENC 预设/合成引导/步间缓存/附加 CLI 参数/自定义参考遮罩/latent 超分/续接上一段/整段视频 + 音轨当锚点/时长/单段上限/段长看显存/段间重叠/预热步数/从上段带几帧` 等。
  - `DYN_RULES2` 新增 5 条兜底：`N 组 · 无可用素材`、`图片 WxH`、`视频 Xs / N帧 / WxH`、`角色替换 Xs / N帧 / WxH`、`Failed：引擎退出码 N，详情见日志`。
- **关键修（真正的根因）**：`__dynNode()` 原来只要祖先带任意 `data-i18n*`（含 0.15.54 铺的 `data-i18n-tt/-ph/-al`）就整棵子树跳过，导致「属性已标但文本仍中文」的元素一个都翻不了；现改为只跳过 `data-i18n-html`（含 `<code>` 的内联段），`data-i18n` 元素也允许动态兜底——这样按钮被 JS 重写成中文后观察者还能再翻回来。
- **切语言立即重扫**：`setUiLang()` 补调 `applyLangDyn(document)`，不再等 MutationObserver 的 60ms 防抖。
- 校验：`node --check` 9 块 0 错、`pytest tests\unit` 514 passed、`ruff` 干净、`/healthz` 0.15.56。
- 遗留：仍余 64 个中文节点，其中约 20 个是数据（素材文件名、`RTX 4080 SUPER · tela 0.5.25 · 提交 XG`、`124 frames · 5.17s`、`自动(9:16) · 640x1152`），不应翻；其余是**被内联标签拆碎的整段说明**（`b`/`div`/`code` 里的半句），需把这些说明块挂 `data-i18n-html` 整段替换，留到 0.15.57。

## 0.15.55

- i18n：JS 侧中文文案第一批（46 处）改走 `T()` / `uiLang` 分支——覆盖按窗拆词的 5 条前置提示与结果 toast、参数档/LoRA 栈/命令预览/入队/预览旋转/素材组合并 6 条状态提示、任务条与日志区 13 条（含「展开日志/收起日志/历史日志」按钮与两条空态）、单条与批量删记录的 confirm 与结果 toast、生成历史工具条按钮（批量删/删除所选/全选/取消）。
- 词表 zh/en 各 +39 键（1145 → 1184，两边键序列一致、无空值）。
- 已知口径：`title` / `aria-label` 里剩下的中文以数据型为主（文件名、模型名、参数摘要、`label--flag` 拼接），不属于界面文案，留待生成点改造那一批。

## 0.15.54 · 2026-12-21

### i18n 属性批：静态 `title` / `placeholder` / `aria-label` 的中文挂上词表

- **现象**：切到 EN 后，界面上的可见文本基本是英文，但鼠标悬停出来的说明、输入框里的灰字提示、读屏用的 `aria-label` 仍然整套中文。比如「任务历史与队列」「查看运行日志（任务未运行时也能看）」「复制这条命令」「点选上传，或直接把图片拖进来」。
- **根因**：`applyLang()` 早就有属性通道（`data-i18n-tt → title`、`data-i18n-ph → placeholder`、`data-i18n-al → aria-label`），但只有 13 / 46 / 14 处挂了，绝大多数静态属性的中文从来没有进过词表。
- **改法**：
  - 用 `scan_attrs_01554.py` 扫出「属性值含中文、且元素上没有对应 `data-i18n-*`」的 113 处；再用一条规则剔掉 19 条 JS 里拼出来的属性（值里带 `${` / `T(` / 字符串拼接），剩 **77 条唯一值 / 91 处**。
  - 69 条 `title` 挂 `data-i18n-tt`（`tip.*`），7 条 `placeholder` 挂 `data-i18n-ph`（`ph.*`），1 条 `aria-label` 挂 `data-i18n-al`（`optv.lang_toggle`）。
  - 词表 zh/en 各 **+77 条**（1067 → 1144，两边键数一致、无重复、无空串）。英文里带撇号的 6 条按 `\'` 转义（`tip.groups_open` / `tip.extend_anchor` / `tip.sec_from_groups` / `tip.warmup_steps` / `tip.cq` / `tip.sec_from_source`）。
  - 所有属性插入汇成一个 `(位置, 文本)` 列表、一趟倒序执行，避免 0.15.52 那种「先插一批再按原坐标动下一批」的坐标漂移。
- **验证**：
  - `node --check` 9 块 0 错；`pytest tests\unit -o addopts=""` **514 passed**（含 `test_i18n_shell` 的键数/空串校验）；`ruff` 干净；重启后 `/healthz` = `0.15.54`。
  - `?lang=en&p=video` 的 `--dump-dom`：`title` 抽到 `Character swap` / `H3 text to video` / `H3 text to image` / `Asset library: character and voice profiles shared by all four tabs` / `Switch UI language`；`placeholder` 抓到 `Chinese shot-by-shot scripts, || cut markers, or H3 three-/six-part English prompts...`；截图里生视频页整排版未变形。
  - 英文态仍余中文：`title` **127** / `placeholder` **4** / `aria-label` **17**，逐条追到来源——全部是 JS 里拼的属性（`index.html` L12831 的 `mref-tile`、L10676 的分镜 textarea、L19461/19465 的资产库输入框）或外部 `pig.js` / `next-ui.js`（`切换 PigHoush 深浅主题`、`重绘强度--denoise` 这类 `label + flag` 拼出来的 aria）。
- **坑（本批最贵的一条）**：`data-i18n-tt` 只对**源码里就存在**的节点有效。JS 模板插进 DOM 的属性（分镜行、素材槽、资产库面板）挂在源码里是白挂；`applyLang()` 先跑、模板后插，颜色一律是中文。这一半必须在生成时就走 `T()`，或在渲染后再调用一次 `applyLang(容器)`。
- **回滚**：`_backup\2026-12-21-01554-attrs\index.html`（本批开始前的原样）。

## 0.15.53 · 2026-12-21

### issue #15：长片「需要分窗」不再与自动分窗打架，也不再带截短时长的修正

- **现象**：H3 生视频页选「整段生成」（`window_mode=auto`），49 秒 + `||` 分 8 段剧情。核对完成后提示带**同时**出现两行：主行「1 条提示：49 秒超出单段上限 30 秒，需要分窗或多段衔接」，副行「按 || 提示词自动分窗：检测到 8 段剧情，对齐 8 窗」；同一个带子上自相矛盾。更糟的是「按建议改一遍」会把 49 秒直接改成 30 秒，把用户要的长片截短。
- **根因**（三处，各自独立）：
  1. `app/jobkit/plan.py:normalize_video()` 里 `elif seconds > 30:` 在 `shots` 为空的分支下**无条件**发 `W_SECONDS_LONG`，既不看 `window_mode`，也不数提示词里的 `||` 段数（`window_mode` 的解析在这段之后，根本还没读到）；诊断自带 `fix={"seconds": 30}`。
  2. `app/jobkit/gpuplan.py:plan_vram()` 在 `window_mode=auto` + 非 swap + `beats>=2` + `frames>73` 时调用 `window_for_beats()` 自动分窗、`auto_windowed=True`，返回 `level=ok` 与「按 || 提示词自动分窗…」的 `summary` —— 副行就是它。
  3. `web/index.html` 的 `paintPreflightStrip()` 主行取第一条 `warn`、副行取 `vram_plan.summary`，两个来源拼在一条带子上；`pendingFixPatches()` 又把那条 warn 的 `{"seconds": 30}` 原样交给 `applyFixPatch()`，所以一点「按建议」就截短。
- **改法**：
  - `W_SECONDS_LONG` 加判据，与 gpuplan 那条 beats 分支逐字对齐：只有「不会自动分窗」时才发 —— `mode != video`、或 `window_mode` 不是 `auto`、或挂了 `dwd_adapter`、或 `count_beats(prompt) < 2`、或 `frames <= 73` 才保留；`window_mode=manual` 也不发（用户已经把窗长/重叠指定好了）。
  - 这条诊断**不再带 `fix`**：长片不应该被「一键修正」截短。`E_SECONDS`（时长必须大于 0）那条仍带 `{"seconds": 5}`，不受影响。
  - `gpuplan.py` 返回新增 `auto_windowed` / `beats` / `window_mode` 三个结构化字段，「已按 || 分成 N 窗」不再只活在 `summary` 那句话里。
  - `pendingFixPatches()` 过滤 `seconds` 类补丁：只有当补丁的秒数 **≥ 当前输入框 `pVidSec` 的值**（也就是只会加长或补空）时才收集；带其它字段的补丁不在此过滤。
- **验证**：新增 `tests/unit/test_seconds_long_autosplit.py` 5 条（自动分窗时不发、单段长片仍发且无 `fix`、手动滑窗不发、挂 DWD 时仍发、短片永不发）。`pytest tests\unit -o addopts=""` **514 passed**；`ruff check app tests` 干净；`node --check` 9 块 0 错；重启后 `/healthz` 回 `0.15.53`。**未验证**：真机上点一次「按建议改一遍」肉眼确认时长没被改小（需要挂模型目录跑一次核对，本轮只做了纯逻辑断言与页面加载检查）。
- **回滚**：`_backup\2026-12-21-01553-issue15\`（`plan.py` / `gpuplan.py` / `index.html` 三件原样）。

## 0.15.52 · 2026-12-21

### i18n 3e 静态面批次：写死在 HTML 里的中文标签挂 data-i18n

- 新增扫描器 `scan_static2.py`（HTMLParser 树式）：只报「自身/祖先都没有 data-i18n 覆盖、且直接文本含中文」的元素，共 235 处；再与 `?lang=en` 的真实 DOM 比对，筛出「运行时仍然显示中文」的 123 处静态节点，避免给已被 `applyLangDyn` 运行时词表覆盖的节点重复挂属性。
- 第一批：97 条新键 + 100 个节点挂 `data-i18n`（顶栏日志条、三个生成页的参数面板标签与长说明、结果卡片、素材包、LoRA 栈、素材组/拆词器标题、CLI 预览）。
- 补漏：另 30 条键 + 25 个节点挂属性；11 处 `label`/`div` 含子元素（checkbox、mono span）改为把文本包成 `<span data-i18n>`，不动原有 `input`；2 处 `title` 工具提示补 `data-i18n-tt`。
- 词表 1067 键（zh/en 对齐、无重复、无空串）。
- 校验：`node --check` 9 块 0 错；`pytest tests\unit` 508 全过；`ruff` 干净；`/healthz` 回 0.15.52。

遗留：运行时仍中文的剩余项已经确认落在 JS 写入侧（舞台卡片标题、`startTaskWatch`/`openLogConsole` 写的日志条按钮、时长提示行、`--preset` 档位名等），归入 3d 第四批；另有一批 `placeholder`/`option`/`title` 属性里的中文待单独一轮处理。

## 0.15.51 · 2026-12-21

### i18n 3d 第三批：生成页守卫 / AI 按钮 / 素材槽 / 超分 / 参数档

- 词表新增 `pg.*` 共 76 条（含 `pg.that_slot`、`pg.mp_empty_tt` 两条语序句）。
- 生成页守卫与算时提示双语：`videoCfgGuardBlocked`、`shrinkVideoForVram` / `shrinkSwapForVram`、`oomPointToSettings`、`forceStepCacheOffForFastFlow`、`warnManualSigmaConflict`、`alignSamplingForLora`、`dropDwdForCkpt`、`onVideoDwdChange`、`onPresetChange`、`applyLabEmpty`（补丁/向量计数与空表提示）。
- 时长与续接算账双语：`useSwapTotalSec`、`updateSwapSecHint`（填 Xs → 实际 Ys 一行与合计行）、`syncExtendCalc` 四态（无锚帧 / 跑不动 / 偏紧 / 正常，全部整句分支避免中英标点混排）、`useGroupsTotalSec`、`secAutoFromGroups`。
- AI 与素材槽双语：`aiAnalyzeSwap`（视图标签映射、多人提示、识别回执）、`aiPolishSwap`、`aiVideoPrompt`（分段/整段两种回执）、`placeSwapExtra` / `bindSwapExtraDnD` / `placeImgRef` / `bindImgRefDnD` 的拒绝与超额提示、`placeMultiItem` 两条（槽位类型不符 / 已达上限）、`clearSwapMask`、`paintAutoPicks` 备注。
- 超分双语：`pupSetSrc` 三态、`pupLoadStatus` 安装计数与「未安装」后缀、`pupPreview` 的帧数提示与 confirm 三行（放大档位/输出/提示/命令）、`pupRun` 权重未装、`resetSwapCustomPrompt`。
- 参数档双语：`mpSelect`（套用回执 / 空档提示）、`mpStore`（存参回执）、`mpApply` / `mpClearParams`、`mpNoteInput` 与 `mpSeg` 的 title。
- `setHudStatus` / `markCtasQueuing` / `refreshModels` 的残余串一并收敛。
- 校验：`node --check` 9 块 0 错；`pytest tests\unit` 508 全过；`ruff` 干净；`/healthz` 回 0.15.51。
- 扫描结果：残余中文 138 → 74 处、79 → 36 个函数（`gmp*`/`buildRefMod`/`watchRefmodBuild` 已清零）。

## 0.15.50 · 2026-12-21

**现象**：RefMod 那一整套反馈在英文界面里全中文——「先填模块名」「先选择参考素材」「正在提交...」「已提交，正在编译…」「编译中：step · name」「编译失败：…」「已结束」「还没有编译过 RefMod 模块」「已清空 RefMod 挂载」。素材组分段页同理：「先勾选要预览的段」「连播结束：共 N 段」「至少选 2 段」「拼接中…」「已合成 12.3s（4 段）：xxx.mp4」；画廊底部统计行还是「N 条 · 共 xG」。

**根因**：这批字符串都在 `buildRefMod` / `watchRefmodBuild` / `gmpShow` / `gmpPlayOne` / `gmpPlayAll` / `gmpMerge` / `loadGallery` 里，是「状态行 + toast」类实时反馈，3c 的词表与 `DYN_TEXT` 都接不住（后者的键是完整的静态文本，拼接过的句子永远对不上）。

**改法**：新增 `rm.*` 18 键、`gmp.*` 14 键共 32 条词（zh/en 成对、无空值），改写 26 处：RefMod 的提交三段状态、编译轮询四态与两个 toast、失败分支、空列表态、清空挂载；分段的可勾选提示、单段预览与连播序号（模板字面量走整句分支）、至少两段守卫、拼接中与合成回执、后端没返回整片的错误；画廊统计行与读失败那行。带变量的一律整句分支，不做半句拼接。

**验证**：`node --check` 9 块 0 错；`pytest tests/unit -o addopts=""` 508 全过（含 `test_i18n_shell` 的 en 非空约束）；`ruff` 干净；词条校验脚本读回 zh 881 / en 881 键、`rm.` 18 与 `gmp.` 14 全部成对且非空；升版 0.15.50 重启后 `/healthz` 回 0.15.50；静态扫描 164 → 138 处、90 → 79 个函数，`buildRefMod` / `watchRefmodBuild` / `gmpMerge` / `gmpPlayAll` 从清单消失。

**未验证**：RefMod 区块折在资产库右栏 `#astRefmod` 里、点开才渲染，分段面板也要先有素材组才出内容，两处本次都没有真实数据可点，只在代码与词表层核过；有素材后需补一次点击核对。

## 0.15.49 · 2026-12-21

**现象**：切到英文后，队列 / 历史 / 提示词三个页签里的即时反馈还是中文——「已刷新」「已删除这条记录」「队列里没有待跑任务，不用清」、历史行的「完成 12s」「失败：…」、详情弹窗的每个小节标题（「模型与量化」「采样」「尺寸与时长」……）全套英文界面里夹着中文。队列抽屉的静态文案更明显：本会话、收藏、去重、清空、搜索框 placeholder 全中文。

**根因**：i18n 3c 只覆盖了壳层静态文本与设置/体检等弹窗；`web/index.html` 里直接写在 JS 字符串里的中文（`appToast('…')`、`textContent = '…'`）没有被词表接住，共 215 处 / 117 个函数。运行时兜底 `DYN_TEXT` 只认得完全相同的整串文本，带变量拼接的 toast 与动态生成的 HTML 一律漏过；抽屉里那几条静态标签则压根没挂 `data-i18n`，也就没人翻。

**改法**：
1. 队列 / 历史 / 详情弹窗 / 提示词库这一区先收口（3d 第一批）：新增 `q.*` 28 键、`qd.*` 24 键、`qc.*` 14 键共 66 条词，改写 51 处 JS 中文串 + 14 处静态标签。凡是句子里带变量的（作品统计行、去重结果、清空确认、套用回执、末帧进素材组、`请求 N 帧` 这类）统一走 `uiLang === 'en' ? 整句英文 : 整句中文` 分支，不拆半句拼——`test_i18n_shell` 禁止空串值，半边拼句会直接挂测试。
2. 抽屉静态面补 `data-i18n` / `data-i18n-ph` / `data-i18n-tt`：搜索框 placeholder（历史「搜标题 / 提示词 / 任务号」、提示词「搜提示词 / 标题」）、作品统计读取中、全部类型下拉四个 option、本次会话 / 收藏两个小节头、去重 / 清空按钮的文案与 tooltip、底部「队列串行」说明、两处「收起」。
3. 加 dev 调试参数 `?open=qc&tab=history|queue|prompts` 直接开抽屉，和既有 `?open=settings|check` 同一套写法，截图与回归用。

**验证**：`node --check` 9 块 0 错；`pytest tests/unit -o addopts=""` 508 全过；`ruff` 干净；升版 0.15.49（`settings.py` / `pyproject.toml` / `#appVerTag` / 4 处 `?v=`）后重启，`/healthz` 回 `{"ok":true,"version":"0.15.49"}`。英文态三个页签（1500 视口）逐个截图核对：历史空态 `No works yet, they appear here after generating`、提示词页 `This session / 0 items / Dedupe / Clear` + `No prompt submitted this session yet` + `Saved / Nothing saved yet…`、队列页 `Running / Idle / No task running right now / Pending queue / Clear pending`，底部串行说明与 `Collapse` 均英文。静态扫描复核：残余中文 215 → 164 处，117 → 90 个函数，`qc*`/`qd*` 整簇从清单里消失。

**未验证**：本机历史库为空，带数据的行（完成/失败徽标、按钮行 tooltip、末帧进素材组回执）与详情弹窗正文本次没有真实数据可点，只核了空态与静态文案。

## 0.15.48 · 2026-12-21

设置弹窗里最后一批中文清掉：`.sub.note-lh` 长段说明 14 段全部双语。

- ComfyUI 只读回退目录（不搬文件、不建硬链接、兜底取第一个存在的目录、要并库走「模型管理 → 关联并扫描目录」）
- 显存上限的实算口径（物理总显存 − 桌面占用 − 安全缓冲，拖动即生效，三页共用）
- Attention chunking（长片段小卡爆 OOM 时往下调；32G 留默认）
- Text encoder residency（H3 专用，LoRA 挤爆又不降分辨率时选 host）
- Live preview（网页抓管道不画 auto，停在「启动中」；on 看得见进度，off 只省开销）
- Preview scale（0.5~4 默认 1，只影响预览画多大）
- Plato key file（引擎可选键，填错直接报错，不确定留空）
- Hessian capture（只给量化校准，开着变慢并写一堆文件）
- Text encoder precision（Qwen3-VL 32B；nvfp4 仅 50 系 sm_120，40 系留 auto/int8/int4）
- RAM budget（自定义 ≥4GB 才发 `--ram-budget Ngb`；内存撞墙压 48~64GB）
- 默认画幅与默认分辨率 (MP)：视频/角色替换的初值，生图页仍 9:16 起
- 产物目录（成片/超分/上传中转都落这里，换盘后 `/media` 跟着换，必须重启）
- 开跑核对（提示类走生成条不遮挡；阻断类无法启动，只在弹窗里给修正入口）

其中两条正文里嵌着 `--ram-budget Ngb` 与 `/media` 的等宽代码，拆成「前段 + code + 后段」两个 `data-i18n`，避免 `textContent` 覆盖把代码块吃掉。新增词表 16 条。

至此设置弹窗正文已无中文残留；`#cfgPortableNote`（可搬迁检查结论）本来就取后端 `note_en`，不重复翻译。

## 0.15.47 · 2026-12-21

3c 最后一批：「版本与更新」段、MCP 段、页脚与导出升级包全部双语。

- 后端 `app/updater.py`：`STATE` 增 `stage_en`，`_say()` 加第四个参数；更新的四个阶段（预检本地包 / 下载仓库压缩包 / 解包与比对 / 写入本地包与逐文件写入）和九处直接赋 `stage` 的收尾态（内容与本地一致、写入完成（含重启与否）、失败、已是最新、准备中）都补了英文。
- 前端读进度改取 `s.stage_en`（英文界面下），中文界面仍用 `s.stage`，缺英文时自动退回中文。
- 版本卡片：本机版本行（改造版/前端/tela 三版本 + 发布日 + 备注）、检查更新结果（远端版本、有新版本提示、已是最新、查看改动链接、发版仓库还没有这一版）、更新全程提示（确认框、核对远端倒计时、3 分钟超时、本机比仓库新时的强制覆盖确认、下载/解包/写入进度、失败回滚、写完后“重启生效（新版本 v）”）。
- 从本地包安装：选包、拒绝安装原因、SHA256 校验/缺失、退回旧版与覆盖确认（两句带文件数的长确认中英各一份）、写入中、包内容一致、安装失败。
- MCP 段：静态副标题（只连本机 127.0.0.1…）拆成中英两段包住等宽的 mono；复制成功/剪贴板不可用/读配置失败/找不到 mcp_server.py。
- 页脚与导出升级包：配置保存在 studio_config.json、打包中、被拦下（N 处见控制台 + toast）、打包失败、已生成（文件名/体积/文件数）、升级包落地提示；两个页脚按钮与两个更新按钮的悬停说明（title）也接入中英。
- 新增词表 63 条（`upd.*` / `mcp.*` / `bundle.*` / `settings.mcp_sub_*` / `upd.ph` / 4 条 `*_tt`）。

至此 3c（JS 动态文本与后端文案）收口：设置弹窗、体检弹窗、开跑核对、版本与更新、MCP、资产库、三个生成页全部走词表。

## 0.15.46 · 2026-12-21

**设置弹窗下半双语（Phase 3c 第十一批）**

覆盖 AI 写词与识图接口、新建任务默认值、产物目录与可搬迁检查、开跑核对三档。

- `set.*` 词表 25 条：LLM 三个占位与「自动触发识别」标签、连接成功/已获取模型数/测试中、产物目录占位与可搬提示、开跑核对三档的四条副标题、未设置、正在搬、没搬成、错误前缀。
- 动态：`refreshSettingsUI` 里 API Key 的两句占位（已保存 / 新填）、`fetchLlmModels` 的「已获取 N 个」、`paintLlmStatus` 的成功与错误行、`testLlmConn` 的按钮态、`migrateOutputs` 的确认框与三处 toast、`refreshPortability` 的读不到后端。
- **后端** `app/api/portability_api.py`：`_row()` 增加 `label_en / hint_en`，`report()` 增加 `note_en`。路径类数据不翻，只翻句子：`Moves with the project folder` / `Outside the project: a copy of the project will not include it…` / `Outputs live inside the project; copy the whole folder and it just works`。
- 前端 `paintPortableRows` 取 `label_en / hint_en`，摘要行改按语言分支，并修了英文单复数（`1 needs` / `2 need`）。

验证：`node --check` 9/9、pytest 507（新增 `test_portability_en.py` 3 条）、ruff 全过、重启后 `/api/portability` 逐条带英文、英文态长视口截图核过（AI prompt & vision API / Default aspect ratio / Output folder / Machine-bound settings: 1 needs repointing (of 4, expand to see) / Pre-run checks 三档 / Remember confirmed notice groups）。

**按既有口径不动**：`.sub.note-lh` 长段说明（画幅与 MP 的解释、产物目录与 /media 挂载、开跑核对的提示类与阻断类说明）仍是中文。

遗留：版本与更新（`cfgVerLocal` / `cfgVerRemote` / `cfgUpdateProg`，其中进度 `stage` 是后端中文串，要加 `stage_en`）、MCP 段、页脚与导出升级包，留给下一批。

## 0.15.45 · 2026-12-21

**设置弹窗上半双语（Phase 3c 第十批）**

覆盖到「内存预算」为止（模型目录 / ComfyUI 回退 / 运行显卡 / 显存调度 / 换页目录 / 注意力分块 / 精炼器驻留 / GPU 上限 / 实时预览 / 预览缩放 / 柏拉图键 / Hessian 捕获 / 文本精度 / 内存预算）。

- `set.*` 词表 16 条：ComfyUI 回退占位、显存图例三项、预算倾向四段（Auto / Speed / Quality / Low VRAM）、三颗刻度（Leave headroom / Balanced / Tight）、未识别显卡、三个「留空 = …」占位、内存预算的自定义提示。
- 动态跟着走：`paintVramGauge` 的总显存读数、`mark()` 三颗刻度名、`paintVramCardInfo` 的空闲显存取法、`paintCudaVisibility` 的多卡张数、`paintVramBusyNote` 的占用提醒长句、`paintVramTiers` 的允许范围、`renderVramPolicySegs` 的四段标签。
- **顺手修一个界面 bug**：`#setVramPolicySel` 注释写着「真正的取值在这颗隐藏 select 上」，但它其实没挂 `hidden`，所以界面上多出一颗内容重复的中文下拉（截图里「按显卡容量自动调度（推荐）」那行）。加上 `class="hidden" aria-hidden="true" tabindex="-1"`，控件没删、取值照旧，视觉上回到设计意图。

**按既有口径不动**：`.sub.note-lh` 那批长段说明（ComfyUI 回退解释、显存上限算法、QKV 爆显存、refiner、preview auto 坑、预览缩放、柏拉图、Hessian、文本精度、内存预算）仍是中文 —— 之前定过「长段说明不做」，等单独批次再说。

验证：`node --check` 9/9、pytest 504、英文态设置弹窗截图核过（Models folder / ComfyUI fallback placeholders / VRAM budget / Desktop in use · Safety buffer · Engine can use / Total 32.0 GB / Budget bias Auto·Speed·Quality·Low VRAM / Leave headroom·Balanced·Tight / Blank = engine default / Save settings）。

## 0.15.44 · 2026-12-21

**环境体检（env 页签）双语（Phase 3c 第九批）**

体检清单是后端吐的，前端没法自己翻——所以这批走的是「后端带英文副本 + 前端取用」的路子，跟 0.15.41 的 `summary_en`、0.15.42 的诊断 `params` 一个思路。

- `app/envfix.py`：14 个 code（`E_GPU / E_DRIVER / OK_DRIVER / E_ENGINE / OK_ENGINE / E_FFMPEG / OK_FFMPEG / E_CUBLAS / OK_CUBLAS / E_VCRUNTIME / OK_VCRUNTIME / E_DOCTOR / E_MODEL_NONE / E_MODEL`）逐条补 `title_en`；有 `fix` 的补 `fix_en`；`detail` 是中文句子时补 `detail_en`（路径、显卡名这类纯数据不加）。带插值的照中文那份的格式来：`Driver 580 too old (580+ required)`、`Found on this machine in torch\lib\, one click copies it over`。
- 前端 `eq(field, it)`：英文态优先取 `it[field + '_en']`，没有就退回中文原文——后端漏给也不会露出 `undefined`。
- `env.*` 词表 20 条：正在体检 / 读驱动那行副标题 / 接口没应 / 都齐了 / 可自动补 / 复制指引及其两个 toast / 已通过 N 项 / 引擎路径 / 权重目录 / 分隔符 / 自动修复的四种提示。
- `renderEnvPlan` 的通过项列表、`copyEnvFix` 复制出来的正文也跟着换语言。

顺手修：英文态分隔符原本是中文全角 `；` 和 `　｜　`，现在按语言切半角 `; ` / `  |  `。

坑：`env.fix_done_more` 这种「前段 + 数字 + 后段」的空串占位又踩了一次 `test_i18n_shell` 的「不许空文案」——第二次栽同一个坑，说明规则得记死：**任何以空串做占位的键都不行，要么给真有意义的文本，要么整句分支**。这处改成 `uiLang === 'en' ? ... : ...` 整句了。

新增 `tests/unit/test_env_plan_en.py` 5 条：造一个「什么都没有」的假环境把错项全逼出来，验每条都有非中文 `title_en`、有 `fix` 必有 `fix_en`、`detail` 含中文必有 `detail_en`、code 不变。第一次跑就抓到 `E_GPU` 的 detail「nvidia-smi 没返回设备」漏了英文版。

验证：`node --check` 9/9、pytest 504、ruff 全过。

## 0.15.43 · 2026-12-21

**体检弹窗双语（Phase 3c 第八批）**

- 新增 `check.*` 词表 80 条（zh/en 各一套，前缀取 `check.` 而不是 `block.`，避免与后续可能由他人提交的体检改动撞键）。
- 静态壳：装配结论、四道闸（显卡 / 引擎 / 运行库 / 权重目录）、目录输入占位、浏览 / 关联并扫描、补齐运行库、全选及其 title、表格三列表头、本机压制与 RefMod 两块工具标题+说明、INT4 / NVFP4 两个选项、开始压制、挑选素材 / 清空素材 / 未选择、编译 RefMod / 刷新已编译、下载进度 / 取消、底部已装 / 补齐环境 / 下载所选用途。
- 开跑前核对弹窗的静态兜底：标题、副标题、返回修改、按建议改一遍、忽略提示照常开跑。
- 动态正文（`mmPaintHardware` / `mmPaintPacks` / `mmPaintDetail` / `mmPaintSummary` / `syncPkgAllBtn`）：显卡未检测、引擎未识别、缺运行库 + 提示、目录表 N 项 · 已装 M 项、装配结论四种状态、档位说明、文件表头、已装 / 下载 / 无源、缺 N 件 / 齐、收起 / 展开、表外文件句、不兼容提示、底部“待下 N 件”。
- **顺手修掉一个语义 bug**：底部汇总原来在“一个用途都没勾”时也说「所选用途已齐，无需下载」，现在分三种态：未选用途 / 待下 N 件 / 已齐。

坑：`syncPkgAllBtn()` 每次都会重写 `#mgrPkgAllBtn` 的 `textContent`，光在 HTML 上挂 `data-i18n` 会被它盖回中文 —— 这类“JS 每轮重写”的节点一律要走 `T()`，`data-i18n` 只当首帧兜底。

坑：把模板字符串改拼串时漏删一个反引号，`+ '</button>`'` 直接把整块 `<script>` 打成语法错误，连 `T` 都变成未定义（报的是 `ReferenceError: T is not defined`，看起来像翻译函数没加载，实际是上一行的语法坑）—— 所以 `node --check` 必须逐块跑，只看界面不看闸会误判成“函数没定义”。

验证：`node --check` 9/9 全过、英文态 `open=check&scope=mdl` 0 处 `Uncaught`、截图肉眼核对（Verdict / GPU / Engine / Libraries / Weights folder / Link & scan / Select all / On demand / Optional / Download selected 全英）、`pytest` 498、`ruff` 全过。

遗留：体检 **Env 页签**的正文（`envplan` 逐步清单、`正在体检`、`目录表 N 项`、`已装 X 档`）仍是中文，下一批做；设置弹窗（`setModalBox`）也还是中文。

## 0.15.42 · 2026-12-21

**诊断拆成 code + params，插值文案也能双语（Phase 3c 第七批）**

- `Diagnosis` 增 `params` 字段，`as_dict()` 有参数才带 `"params"`；句子 `note` 仍是原来的中文成品，不改成模板串 —— 日志、CLI 报错、测试断言都还在读它。
- `plan.py` 32 处带插值的诊断各补一份 `params`：`{idx}`、`{frames}`、`{fixed}`、`{seconds}`、`{max}`、`{checkpoint}`、`{picked}`、`{anchors}`、`{total}`、`{need_sec}` 这类，值按原句子里的格式说明先 `f"{...:g}"` / `:.2f` 格式化好，页面拿到就能直接拼。
- 页面新增 `DIAG_EN_TPL` 32 条英文模板，`diagMsg()` 先认模板再认静态 `DIAG_EN`；**占位少一个就整条回中文**，不出半截英文。
- 新增 `tests/unit/test_diag_params.py`（36 条）：`Diagnosis` 序列化、模板占位必须被后端参数全覆盖、有参数的 code 必须都有模板。

坑：`params` 的键名顺序必须跟句子里占位的顺序一一对上，而句子是**多段 f-string 隐式拼接**的（`f"…{a}…" f"…{b}…"`），拼出来的占位顺序才是真正的语序。改造脚本按「顶层实参切分 → 只从 note 实参里取占位」来算，用 `{…}` 正则通吃会连 `{"seconds": 5}` 这种 fix 字典里的花括号一起抓走。

坑：后端自己写的兜底词（`base or '没写底座'`、`step_cache_raw or '空'`）在英文模板里必须换掉，所以 `params` 用 `or 'none'` 单独取一份，中文 `note` 保持原词 —— 一个词两种受众，别为了统一把中文句子也改成 `none`。

验证：`pytest tests/unit` 498 通过（含新 36 条）、`ruff` 全过、`node --check` 9/9、节点侧直跑 `diagMsg()` 核过模板填充与缺参回退（`Shot 2: 120 frames is off the 17k+5 grid, snapped to 121` ↔ 缺 `params` 时回中文）、`/api/preview-cmd` 回包带 `params`、英文态 0 处 `Uncaught`。

遗留：`app/modelcat.py` 拼的体检弹窗正文（`装配结论 / 显卡 / 引擎 / 运行库 / 权重目录 …`）仍未双语，那块留给社区那位；长段说明 54 条按约定不做。

## 0.15.41 · 2026-12-21

**开跑前核对条与明细弹窗双语（Phase 3c 第六批）**

- 提示带：阻断前缀、风险条数的单复数、说明条数、就绪、`按建议修正` / `查看明细` 两个自建按钮全部接词表；`pf.*` 新增 31 条。
- 明细弹窗：三种结论的标题与副标题、`参数无冲突，实时显存校验通过。`、`确认提示并开跑`、缺参 toast 全部走 `T()`。
- 冲突条目左侧的层级标签（提示词 / 权重 / 参数 / 替换）从写死的 `LAYER_CN` 改成 `layerCn()` 按语言取。
- 顶部小标签条：底座 / 画布 / 分窗 / 单次整段生成 / 按块流式 / 全块常驻 六个前缀。
- **后端诊断按 `code` 翻译**：`DIAG_EN` 27 条 + `FIX_EN` 16 条，前端 `diagMsg()` / `diagFixLabel()` 取码，取不到回后端原文。诊断本来就带 `code`（`Diagnosis.as_dict` 一直有），不用动后端就能翻掉静态文案。
- **显存摘要后端出双语**：`gpuplan.judge()` 每个分支相邻再给一条 `summary_en`，返回值多一个键；页面按 `uiLang` 取。`_MODE_CN` 旁边加 `_MODE_CN_EN`。

坑：条数徽标原来靠 `DYN_RULES` 的 `^(\d+) 条阻断$` 正则翻，英文得到 `1 blockers` —— 单复数不对，而且正则抢在模板前面。改成直接拼串判定单复数，规则只留给运行时整句。

坑：`summary_en` 与 `summary` 写在同一分支里而不是二次组装，是为了不让两边的判断条件漂移；只有中文摘要里带了 `||` 分段、`--vram-budget` 这类引擎原文的参数，英文版必须原样保留，翻错等于教用户填错参。

验证：`node --check` 9/9、无头 Edge 英文态 0 处 `Uncaught`、`pytest tests/unit` 462 通过、`ruff` 全过、`gpuplan.judge()` 直调核对中英两版（`按块流式护航 (手动自定义)：32G 显存…` ↔ `Chunked streaming (manual custom): 32G VRAM · budget 29gb…`）。

遗留：带插值的 36 条诊断（`第 N 镜…`、`底座 X 是预量化 INT4…`、`续接要锁 N 帧…`）仍是中文原文，需要后端把模板拆成 `code + params` 才能翻；体检弹窗的动态正文（`app/modelcat.py` 拼串）与长段说明按约定不做。

## 0.15.40 · 2026-12-21

i18n Phase 3c 第四批：视频页「参数档」整卡双语。

### 改法

- 参数档卡头标题（顺手把源码里的 ⚡ 去掉）、说明框 placeholder、`DiT 精度 & 注意力精度`、`文本编码器（Text Encoder）`、`主 LoRA 与强度` 旁新增的 `pi-H3 DWD 适配器`、两个 `<summary>`（`可选扩展…` / `进阶实验室…`）、`LoRA 叠加（副 LoRA 起，可继续加）`、`w4a8（INT4）` 选项全部接词表。
- 舞台主按钮 `#vidRootBtn` 的文字是 `setTask()` 里按页签写死的纯中文，改为 `T('btn.start_generate', ...)`；CTA 定宽 92px 装不下 `Start generating`（截图里被裁成 `tart generating`），改成 `min-width: 92px + width: auto + padding 0 12px`。
- `ⓘ 说明`、参数档 `说明 ▾` 开关、六格档名、`⚙ LoRA 栈管理` 这四个都是**脚本建出来的**，挂不上 `data-i18n`：`applyLang` 末尾补一遍重写；`LoRA 栈管理 · N` 徽标那段拼串也换成 `T()`。
- 六格档名 `mpShowName()`：默认名按语言显示，英文缩成 `P1..P6`（`Preset 1` 塞不进一格），用户改过的名字原样保留；`mpDefaultName()` 与「是否有内容」判定共用同一生成器，避免改名后误判为空档。
- 多参子模式条 `多参 (≤9图+3视+3音)` 与它的 `title` 也补上（3a 漏的）。

### 验证

`node --check` 9/9、控制台 0 命中、`pytest` 462、`ruff` 全过。视频页截图：`Presets (six custom slots…)`、`P1..P6`、`Save current params to this preset`、`Apply this preset`、`Clear this preset's params`、`DiT precision & attention precision`、`Text encoder`、`Optional extras…`、`LoRA stack manager`、`pi-H3 DWD adapter`、`Advanced lab…`、`Start generating`、`Multi-ref (≤9 img + 3 vid + 3 audio)` 全部英文。

### 遗留

- 阻断条正文仍是中文：`存在阻断冲突，无法启动：提示词为空…` + 第二行 `按换流式护帧（手动自定义）：32G 显存 · 预算 29gb · 提交 208.1G · 单次最理直出`。这段由后端拼串、变量多，得前后端配 key，不是前端能兜的。
- 顶栏左侧版本号仍显示 `v0.15.30`（服务进程还是旧版，未重启）。

## 0.15.39 · 2026-12-21

「ⓘ 说明」点开后的排版修正（中文长句在半个卡片宽里被折成三四行窄条）。

### 改法

- 新增 `pvFoldSet(el, on)`：展开时把说明正文从所在字段格里**拎出来**，插到最近的整行容器后面（`.mref-head` → 卡头下方、`.sw-field` → 该字段所在网格的下一行、`.sw-pair` → 整对之后），并挂 `.pv-fold-span`（`grid-column: 1 / -1`）占满整行；收起时按记住的 `parent` / `nextElementSibling` 放回原位。
- 展开态样式：`margin-top: 6px`、`padding-top: 5px`、顶部一条 1px 虚线分隔；素材头里的提示原本右对齐，拎出来后强制左对齐、清掉 `max-width`。
- 新增 dev 参数 `?fold=on`：加载 3 秒后把全部 `.pv-fold-body` 展开（走同一个 `pvFoldSet`），用于截图核对展开态排版。

### 验证

`node --check` 9/9；控制台 `Uncaught` 0 命中。角色替换页前后对比：`参考系统模型` 的说明原本折成两行窄条、`引擎预设` 折成「本页底 / 座的设置本次不生效」两截，现在两者都整行单行；`参考缓存 DnA` 从三段窄条变一整行。生图页 `引擎预设` 说明亦整行。

### 遗留

- 展开态没有缩进层级，正文与控件左边缘齐平；如需更清晰可加 8px 左内缩 —— 先按现在这版看实际手感。
- 视频页参数档卡片仍是中文（下一批）。

## 0.15.38 · 2026-12-21

i18n Phase 3c 第三批：资产库整页英文 + 素材头改 T() 拼装。

### 改法

- 资产库三个空态整句（清单空、大窗空、右栏详情空）与中缝 `· 库内共` 标签全部接到词表；`没有匹配的资产`、`库还是空的：点上面「新建人物」开始登记` 进 `DYN_RULES3`。
- 顶栏计数 `0 条 · 库内共 0 条` 改成 `<span data-i18n="ast.lib_total">`，不再靠规则替换整节点 —— 规则替换会把节点两侧空格吞掉，渲染成 `library total0 items`。
- 五个素材头 `参考图 <b>N</b> / 9`、`参考视频 / 参考音频`、`追加参考图 N / 8（+ 角色图 = M / 9）` 改 `T()` 拼装。原因是 `<b>` 把句子切成三个文本节点，DYN 只能命中碎片，`参考图` 单独翻成复数在别的语境里是错的。
- 生图描述框 placeholder 接 `data-i18n-ph`。

### 验证

`node --check` 9/9；控制台 `Uncaught` 0 命中；资产库页截图全英文（左栏、空态、右栏长说明、底栏「资产是引用」）。

### 坑（两处，都是「看起来成功」的静默错误）

1. **I18N 两个字典的收尾不是 `};` 而是 `},`**，上面还挂着 preset 对象。我拿 `\n};` 当锚点插新条目，36 条全落到 `const I18N` 的**最外层对象**里 —— JS 合法、`node --check` 通过、但不进 `I18N.en`，表现就是「词表里明明有、界面就是不翻」。修法是用花括号配对算出 `zh:` / `en:` 的真实边界再插入（`fix_i18n_place.py`），并顺手把已跑偏的 36 条按「含中文→zh / 纯英文→en」搬回原位。
2. 中缝标签用规则替换会吞掉两侧空格，`0 items · 库内共 0 items` 被压缩成 `library total0 items`；能放进 HTML 里的标签一律挂 `data-i18n`，别用规则。

### 遗留

视频页参数档卡片大半还是中文：`参数档 1..6` 页签、`保存当前参数到本档 / 应用本档 / 清空本档参数`、`可选扩展：副 LoRA、pi-H3 DWD 适配器、视频编解码 VAE 精度`、`LoRA 叠加`、`文本编码器`、`DiT 精度 & 注意力精度`、`① 说明`、`加密/注意力度` 等，下一批处理。

## 0.15.37 · 2026-12-21

i18n Phase 3c 第二批：补 DYN 表，覆盖任务抽屉、更新弹窗、日志开关、素材面板与模式名。

### 改法

- `DYN_TEXT` 75 → 135 条：状态词（`已取消 / 生成中... / 就绪 / 硬件就绪 / 未知 / 省显存 / 极速 / 稳`）、报错前缀（`上传失败 / 删除失败 / 错误： / 存在阻断冲突，无法启动： / 作品统计读不到： / 启动更新失败：`）、任务与更新（`任务历史与队列 / 展开日志 / 收起日志 / 立即更新 / 更新中… / 从本地包安装 / 把所有功能包都勾上`）、素材与提示词（`搜索 LoRA 文件名… / 搜标题 / 提示词 / 任务号 / 页内放大预览 / 只转预览，不改文件 / 同一段文字只留最新一条 / 清空本次会话攒的临时词，收藏不动`）、模式名（`Pika 6 步 / LightX2V 8 步 / 原生 25 步 / pi-H3 DWD 4 步 / H3六段式 / Tela简洁单句`）。
- 新增 `DYN_RULES2` 3 条，处理带变量的句式：`^已将 (.+) 从记录中移除$ → Removed $1 from the record`、`^共 (\d+) 段$`、`^已合成 (\S+)（(\d+) 段）：(.+)$`。

### 验证

- 「加载后抓控制台」闸首次跑通：`--enable-logging=stderr` + `Select-String 'Uncaught'`，本轮 0 命中（0.15.36 那种 `ReferenceError` 一抓就能看到）。
- `node --check` 9/9 通过；`pytest` 462 通过；`ruff` 全过。
- 生图页截图核对：`Image result`、`Follow the base · prefer 2D de-gridding`、`No LoRA (native denoise)`、`Pick image from library`、底栏 `9:16 portrait · 1536x2720 · 4MP · Seed -1`。

### 遗留

生图页还剩：`默认 H3-Image 医生 · 6 步 PDD` 徽标、`默认走 原生 H3-Image（6 步·4–16MP）…` 长句、`参考图 0 / 9`、`点选或拖入，按槽位编号 <Picture 1.9>`、`画面描述 / 提示词`、`可用 <Picture 1.9> 指代上面各格`、`引擎预设`、`① 说明`。其中长句按约定不做；`① 说明` 带符号前缀，得单独加条目；`参考图 0 / 9` 是计数模板，等下一批加规则。

## 0.15.36 · 2026-12-21

i18n Phase 3c 第一批：给前端加「动态文本兜底翻译器」，吃掉 JS 拼串写死的中文。

### 现象

3b 之后，凡是由 JS 拼 `innerHTML` / `textContent` 生成的中文仍旧原样：下拉值 `按模型体检自动匹配`、`随底座自动配`、`不使用 DWD`、`无`、`Qwen3-VL 32B INT8（默认）`，历史空态 `暂无作品，生成后自动显示在此`，冲突条 `1 条阻断`、`查看明细`、`批量删`，底栏 `16:9 横屏 · 124 帧 · 种子 -1`。

### 根因

这些字符串根本不经过 HTML：它们在 `renderGpuOptions()`、历史渲染、`footHtmlFor()` 等函数里拼进 `innerHTML`，或直接赋给 `textContent`。静态挂 `data-i18n` 无论挂在哪都无效，改 890 处调用点又不现实。

### 改法

在 `applyLang()` 之外加一条运行时通道：

1. `DYN_TEXT`：整节点文本 → 英文的精确表（75 条，含下拉值、短状态词、高频 toast）。
2. `DYN_RULES`：整节点正则（14 条），处理带数字的模板，如 `^(\d+) 条阻断$ → $1 blockers`、`^清空失败：(.+)$ → Clear failed: $1`。
3. `DYN_SUBS`：子串替换（7 条），兜住拼接出来的复合句，如 `16:9 横屏 → 16:9 landscape`、`124 帧 → 124 frames`、`种子 -1 → Seed -1`。
4. `applyLangDyn()` 走 TreeWalker，跳过 `SCRIPT/STYLE/CODE/PRE/TEXTAREA` 与已挂 `data-i18n*` 的子树；英文态写入并记原文进 WeakMap，中文态按 WeakMap 还原。
5. `MutationObserver`（60ms 防抖）跟随后续渲染，让后出现的动态文案也能翻；用 `__dynPumping` 挡住自触发。

### 验证

- 英文态截图：`Video result`、`Follow the health check`、`Qwen3-VL 32B INT8 (default)`、`None`、`No DWD`、`Delete selected`、`Show details`、`1 blockers`、`No works yet; they appear here after generating`、底栏 `16:9 landscape · 5s · Natural long take · 124 frames / 5.17s · Seed -1` 全部生效。
- `node --check`（9 个内联 script）0 失败；`pytest` 462 通过；`ruff` 全过。

### 坑（这一版踩了两个，都值钱）

1. **`DYN_SKIP` 里误把 `OPTION` 列入**，导致所有 `<option>` 的文本节点被跳过——下拉值一条都不翻，但其它文案正常，非常像「表里没加词条」。
2. **补丁脚本留了个裸占位 `function__END`**，`node --check` 只查语法，**裸标识符是合法语句**，检查通过；真跑起来在初始化阶段抛 `ReferenceError`，后面整段初始化代码（含页签切换、面板渲染）全部没执行——截图表现为右侧面板整块消失、`?p=video` 不生效。教训：语法闸之外必须加一条「加载后抓控制台 `Uncaught`」的闸。

### 回滚

`_backup/2026-12-21-01535-i18n3c/index.html`（0.15.35 状态）。

### 遗留

`DYN_TEXT` 目前 75 条，JS 里还有约 800 处中文字面量没进表（按 `scan3c.json` 统计，已排除 `I18N` 词表自身 424 条与长段说明）。后续按界面分区逐批补表，不影响已生效的部分。

## 0.15.35 · 2026-12-21

i18n Phase 3b：下拉选项、占位符、aria-label 接上双语（并补出属性类机制）。

### 现象

3a 之后正文标签已英文，但下拉框里仍是 `跟随底座判定 / 不使用 DWD / 按模型体检自动匹配 / 无`，输入框提示仍是 `写外观，或点 AI 识别 / 单人镜头不用填`。

### 根因

两个独立问题：

1. `<option>` 元素不在 3a 的映射里（分类时就归到 3b），没有 key。
2. `applyLang()` 只处理 `data-i18n`（`textContent`）与 `data-i18n-html`（`innerHTML`），**改不到 `placeholder` / `aria-label` / `title` 这类属性**——之前给这些控件挂 `data-i18n` 是静默无效的。

### 改法

1. `applyLang()` 增加属性通道：`data-i18n-ph → placeholder`、`data-i18n-al → aria-label`、`data-i18n-tt → title`，写法与文本通道一致（首次把原值存进 `*-zh` 作兜底，之后按当前语言回填）。`title` 通道本轮先建好，接线留给 3c。
2. 3b 映射 138 条唯一文本，前缀 `optv.*`（下拉值）与 `ph.*`（占位符）。带拉丁前缀的选项保留原文、只译括号里的说明，例如 `auto（有卡走显卡·无卡回落)` → `auto (GPU when present, otherwise fall back)`；`liteca（≥10 步确定性 ODE，提速 1.7–1.8×）` → `liteca (deterministic ODE at ≥10 steps, 1.7–1.8× faster)`。
3. 接线：`<option>` 132 处挂 `data-i18n`；`placeholder` 32 处挂 `data-i18n-ph`；`aria-label` 14 处挂 `data-i18n-al`。词表 286 → 424。

### 验证

- JS 语法闸：把 9 个内联 `<script>` 逐块抽出来跑 `node --check`，0 失败（这是 0.15.34 踩过裸引号坑之后新增的闸，比看截图可靠）。
- 英文态截图（`i18n5_video_en / i18n5_swap_en`）：`Follow the base`、`auto (int8 by default)`、`int8 (recommended default)`、`auto` 等下拉值已生效；输入框提示改英文。
- `pytest` 462 通过、`ruff` 全过。

### 回滚

`_backup/2026-12-21-01534-i18n3b/index.html`（0.15.34 状态）。

### 遗留

选项里还剩 `按模型体检自动匹配 / 随底座自动配 / 不使用 DWD / 无 / Qwen3-VL 32B INT8（默认）` 这类中文——它们**不是静态 HTML**，是 `renderGpuOptions()` / LoRA 选项等 JS 函数拼进 `innerHTML` 的，静态挂 `data-i18n` 无论怎么挂都不生效，必须在拼字符串时走 `T()`，属 3c。

## 0.15.34 · 2026-12-21

i18n Phase 3a：主页正文的分节标题、字段名、按钮全部接上双语。

### 现象

切到 `EN` 后，`模型参数 / 相关素材 / 生成历史 / 开始生成 / 查看明细 / 这条片子怎么做` 这些正文短标签仍是中文，只有壳层（顶栏、页签、设置、任务状态）是英文。

### 根因

Phase 1 的壳层与 Phase 2 的设置/任务区覆盖的只是「外壳 + 两个弹窗」，主页正文那 723 行里绝大多数短标签既没有 key 也没有 `data-i18n`，之前从未统计过。先做了一次全量扫描：`<main>` 区间里未英文化的中文共 615 处，剔除 HTML 注释残段与 `--refmod 名称:强度` 这类 CLI 写法（32 处，翻了反而看不懂）后落到 583 处。

### 改法

1. 分档：短标签（≤12 字且无标点）归 3a；`<option>` 与 `placeholder / aria-label` 归 3b；长句、tooltip、动态 toast 归 3c。
2. 3a 映射 160 条唯一文本，按语义加新前缀：`sec.*`（分节标题与页签）、`fld.*`（字段名）、`btn.*`（按钮）、`opt.*`（模式选项）、`hint.*`（短提示）、`status.*`（状态词）。
3. 接线策略改了两段：元素内容只有这段文字时给起始标签挂 `data-i18n`（177 处）；元素里还有子元素时**不能**挂父元素（`applyLang` 的 `textContent` 赋值会把子元素一起抹掉），改为把这段文字单独包成 `<span data-i18n>`（26 处）。
4. 词表 zh/en 各 +160 条（126 → 286）。

### 验证

- 计数：`data-i18n` 113 → 303（含 13 处 `data-i18n-html`），distinct key 249，`T()` 调用仍 27 处。
- 英文态截图三张（`i18n4_swap_en / i18n4_video_en / i18n4_image_en`）：`Model parameters / Swap engine / Reference main model / Related material / History / Material package / Output folder / Model health check / Save current params to this preset / Apply this preset / Clear this preset's params / Main DiT model / Text encoder / LoRA mount mode / VAE encode / VAE decode / Tokenizer / AI polish` 全部生效。
- `pytest` 462 通过、`ruff` 全过、`compileall` 通过。

### 回滚

`_backup/2026-12-21-01533-i18n3a/index.html`（0.15.33 状态，未接线前）。

### 坑

- **英文值里的单引号会截断整个字符串**。`Don't pin previous audio track` 直接让 `const I18N = {...}` 语法报错，整段 JS 不执行，表现为「点了 EN 全站还是中文」——比缺词条严重得多。三条这类词条已转义为 `\'`，并在落盘后加了「裸引号扫描」。
- 同一条中文散在多个元素（`清除` 6 处、`模型参数` 3 处、`相关素材` 3 处…，共 31 个 key）要逐个挂，只挂第一处会留下大片中文。
- `title="…"` 属性的中文不属于这一步：给元素挂 `data-i18n` 只改可见文本，改不到属性，得另建 `data-i18n-title`。这类 7 条已剔出 3a，挪到 3b。

## 0.15.33 · 2026-12-21

i18n Phase 2 固化：设置页与任务/队列状态的中英双语从预览件搬进正式 `index.html`。

### 现象

切到 `EN` 之后，顶栏与页签标题已经是英文，但打开「设置」仍是 `模型目录 / 运行显卡 / 显存调度 / 保存设置 / 清除会话`，任务中心里仍是 `历史 / 队列 / 提示词 / 清空历史 / 排队中 / 运行中`，状态栏仍是「任务完成：…」「任务已取消（手动）」。

### 根因

Phase 1 只覆盖壳层（`nav.* / top.* / empty.* / settings.* / btn.*` 这一层），设置弹窗的字段标题、下拉选项，以及任务中心与状态的动态串，全都没有 key，也没有 `data-i18n` / `T()` 接线；这批改动此前只存在于预览副本 `preview_i18n2.html`，没进正式文件。

### 改法

1. 词表：把预览件里的 62 条（`opt.*` 24、`qc.*` 6、`btn.*` 11、`settings.*` 2、`status.*` 18、`btn.migrate_outputs`）合并进 `I18N.zh/en`，按字母序追加，词表 64 → 126 条。
2. 静态属性：48 处 `data-i18n` 按「预览元素 id → index 同 id」优先、「元素内文本唯一 → 按文本」兜底搬到 index；三处同一中文出现在多个元素（`刷新` 5、`9:16 竖屏` 2、`auto（引擎自选）` 2）逐个补挂。`top.models` / `top.env` 两条不搬（0.15.31 已把顶栏两个体检按钮并成一个「体检」）。
3. 动态串：21 处 `T()` 调用落到 `tskTitleBox` / `tskProgTxt` / `appToast` / 队列抽屉 / `phaseMap`，其中 `status.pending_n` 的 `{n}` 用 `.replace('{n}', …)` 填数。`phaseMap.starting` 保持原文「准备中」，不拿 `status.starting`（那一条是「正在启动...」，换掉会改中文文案）。

### 验证

- 属性接线计数：`data-i18n` 66 → 113（61 → 102 keys），`T()` 调用 1 → 27（22 keys），与预览件（111 / 26）对齐。
- 无头 Edge 英文态截图三张：设置弹窗（`Settings / Close / Models folder / ComfyUI fallback folders / GPU / VRAM budget / Safety buffer / Attention chunking / Text refiner residency / GPU usage limit / Clear session / Export package / Save settings` 全部英文，下拉选项 `Default (engine decides)`、`auto (engine decides)` 生效）；体检-模型页签（`Health check / PH · CHK / Model / Env / Close`）；体检-环境页签（`Re-check / Fix what can be fixed / Close`）。
- 仍未英：设置页的长段说明与浮点刻度标签（`桌面占用 / 安全缓冲 / 引擎可用` 属于 3b/3c）、体检弹窗的动态正文（`装配结论 / 显卡 / 引擎 / 运行库 / 权重目录 / 重新扫描 / 互补运行库`）——归后续批次。
- `pytest tests/unit`、`ruff check`、`compileall` 全过（本次只改前端词表与调用点）。

### 回滚

`_backup/2026-12-21-01532-fixes/index.html`（0.15.32 状态）与 `_backup/2026-12-21-01530-i18n2/preview_i18n2.html`（Phase 2 预览原件，已归档不再随仓库分发）。

## 0.15.32 · 2026-12-21

社区报的两条 issue（#13 / #14）一起修：底部信息栏按页签各算各的、顶栏硬件状态拆成三态。

### 现象

1. #13：切到「H3生图片」或「角色替换」，舞台底部那行摘要永远写着 `16:9 横屏 · 5s · 自然长镜头 · 124 帧 / 5.17s · 种子 -1` —— 视频页的默认参数，跟本页存的参数无关。
2. #14：没配引擎（或还没探到显卡）时，顶栏红点写着 `未检测到 GPU (sm_0) · 架构不支持`，截图里还有一种 `sm_undefined` —— 用户以为自己的卡真的不被支持，其实是压根没检测。

### 根因

1. `refreshFoot()`（`web/index.html`，`phUiLayer` 内）只有一套取数逻辑，读的全是视频页控件（`vidAspectSel`/`pVidSec`/`vidPreset*Btn`/`vidWinSummaryTxt`/`vidSeedInp`），算完把这同一个字符串写进 `SECS`（`stgSwap`/`stgVid`/`stgImg`）里每一个 `.pv-stage-foot`。于是另外两页拿到的是视频页的结论。
2. `topHardwareSummary()` 第一句就是 `if (!st.doc.cc_supported) → 架构不支持`，而 `cc_supported` 在后端是 `support == "supported" or cc >= 86`：没检测到卡时 `cc` 为 0、文本为 `sm_0`（`undefined` 则是前端拿到空值后拼的），同一个 false 同时表示「未知」和「不支持」。`renderGpuOptions()` 里 `supported === false ? ' · sm<86'` 是同一口径的第二处。

### 改法

1. `refreshFoot()` 拆成 `footHtmlFor(sc)` + 按 `SECS` 逐个渲染：`swp` 用 `swpAspectSel`/`pSwapDurSec`/`swpPreset*Btn`/`swpWinSummaryTxt`/`swpSeedInp`；`img` 用 `imgAspectSel`/`imgSizePillTxt` 的实际尺寸/`imgMpSel`/`imgSeedInp`（生图页没有秒数与分窗，就不显示这两段）。新增 `hookFootInputs()` 给这 10 个控件挂 `input`/`change`，预设按钮换的是 class 不触发事件，所以在 `updateWinSummary()` 末尾补一次刷新；`window.__phFootRefresh` 把函数挂出去给上层调用。
2. 后端 `doctor_block()`（`app/modelcat.py`）新增 `cc_known` 与 `cc_state`（`unknown` / `unsupported` / `ok`），并把 `cc` 先归一成整数（引擎偶尔给字符串或浮点）。前端 `topHardwareSummary()` 按三态分支：`cc=0` → `dot warn` + 「未检测到显卡，先跑环境体检」，不再拼 `sm_`；`cc<86` 才是 `dot err` + 架构不支持。`renderGpuOptions()` 的 `· sm<86` 只在 `cc` 有值时才标。

### 验证

- `pytest tests/unit -q`：462 通过（新增 `tests/unit/test_doctor_cc_state.py` 6 条，锁「unknown / unsupported / ok」三态与 `cc` 归一）。
- `ruff check app tests run_tela.py`、`python -m compileall -q app run_tela.py`：均通过。
- 无头截图三页签（生图 / 视频 / 角色替换）逐张核对底部摘要取的是各自控件值；未验证：真跑一条生图任务看底部与产物参数是否一致（本轮不跑片）。

### 回滚

`_backup/2026-12-21-01532-fixes/`（`index.html`、`modelcat.py`、`settings.py`、`pyproject.toml` 改动前副本）；或回退到提交 `c436957`。

## 0.15.31 · 2026-12-21

一条界面整改 + 一条体检合并：语言开关从设置弹窗搬到顶栏（深浅色左边），模型体检与环境体检合并成一页两个页签。

### 现象

1. 切到英文后要先开「设置」才能找到 `中文 / EN` 开关，而顶栏其余控件还是中文 —— 等于给不会中文的人设了一个找不到的入口。用户原话：「那个中英切换的按钮，直接就放在主页的切换深色浅色的按钮左边吧」。
2. 顶栏并列「模型体检」「环境体检」两个同类入口，弹窗标题都叫「体检」；用户要连点两次才知道自己缺的是权重还是运行库。用户原话：「这两个分开感觉有点啰嗦」。

### 根因

1. Phase 1 把 `#langToggleBtn` 放在设置弹窗标题栏（`setModalBox` 头部那行 flex）里，因为那里改动最小、不碰顶栏布局。但顶栏右侧控件簇 `.top-r` 的排布由 `pig.js` 在 boot 时插 `#pighThemeBtn` 决定，用的是 `topR.insertBefore(btn, topR.firstChild)` —— 静态 HTML 里放的任何按钮都会被它挤到右边。
2. 环境体检是独立弹窗 `envModalBox`，模型体检是 `mdlModalBox`；两者共用 `mm3-hd` 头部样式，内容互不相知，`openEnvCheck()` 只开 env 那一个。

### 改法

1. `#langToggleBtn` 搬到 `.top-r` 最前，`.lang-toggle` 样式沿用；`pig.js` 的插入点从 `firstChild` 改成「语言按钮之后」，最终顺序：`中文/EN` → `浅色/深色` → 任务中心 → 体检 → 日志 → 设置。设置弹窗标题栏只留标题与关闭。
2. 删掉 `envModalBox` 整块，把 `envPlanList` / `envPlanNote` / 重新体检 / 能补的自动补 原样搬进 `mdlModalBox` 的第二页签 `#mmEnvPane`（id 全部保留，`renderEnvPlan()` 一行没改）；`mm3-body` 上半加 `#mmScopeTabs`（模型 / 环境）与 `#mmMdlPane` 包裹层；新增 `mmScope(s)` 切页签、`openCheck(scope)` 统一入口，`openEnvCheck()` 转发到 `openCheck('env')`；环境页签下隐藏模型侧 `.mm3-foot`。顶栏两个按钮并成「体检」，显卡胶囊与卡片头入口都走 `openCheck('mdl')`。
3. 顺手三件：`mm-sheet` 定宽 760（原来只有 max-width，切到 env 页签内容变窄会把标题挤成两行）；标题 / `PH · CHK` 代号 / 关闭按钮加 `white-space: nowrap`；弹窗头改成中性「体检 / PH · CHK」+ 中英副标题。
4. `index.html` 末尾加 dev 调试参数：`?lang=en`、`?open=check&scope=mdl|env`、`?open=settings`，供无头截图回归。不带参数时行为与之前一致。

### 验证

- 无头 Edge 截图四张（顶栏中文 / 体检-模型英文 / 体检-环境英文 / 设置英文）：顶栏顺序正确、只剩一个「体检」；环境页签显示 `Re-check` / `Fix what can be fixed`；`Close` 已英。
- `pytest tests/unit` 455 全过；`compileall` 0；只读冒烟 62/0/8。
- 未验证：真机鼠标逐个点（截图走的是 URL 参数直开弹窗，没走点击链路）。

### 回滚

`_backup/2026-12-21-01531-uimove/`（改动前的 `index.html` 与 `pig.js`）。

## 0.15.30 · 2026-12-21

上一条窄口子的静态检查闸：只开 ruff 的 `F` + `E9`，顺手清掉 30 处真错（27 处自动修复、3 处手工），不碰风格规则。

### 现象

仓里没有任何静态检查，只有「单元测试 + 语法编译 + 盘符路径拦截」三道闸。语法编译只看「能不能 import」，抓不到「导入了没用」「赋了值没读」这种沉默问题——它们不报错，但会让代码越来越难读，也容易藏住「本来想用却漏用」的真 bug。

### 根因

从来没配过 linter。全量 ruff（默认 `E4/E5/E7` + 一堆风格）在这个仓上会刷出成百上千条，而 102 处 `except Exception` 是「兜底不让接口 500」的有意写法，全量开等于让主线长期红着，最后一定是关掉闸。

### 改法

- `pyproject.toml` 加 `[tool.ruff]`：`target-version = "py311"`、`extend-exclude` 排掉 `_backup/_dist/_preview/engine/.venv`；`[tool.ruff.lint] select = ["F", "E9"]`，风格类一律不开。
- `requirements-dev.txt` 加 `ruff>=0.9,<1`；`.github/workflows/ci.yml` 在单元测试之后加一步 `python -m ruff check app tests run_tela.py`，三个 Python 版本都会跑。
- 首扫 30 处 `F`，处理如下：
  - 自动安全修复 27 处（`--fix`，不跑 unsafe）：未使用导入（`math`/`os`/`shutil`/`pathlib`/`urllib.request`/`subprocess` 及 `Busy`、`RUNTIME`、`APP_LOG`、`AUDIO`、`LEGACY_UPLOADS`、`GROUPS_FILE`/`HISTORY_FILE`/`QUEUE_FILE`、`WINDOW_MIN`、`json`、`settings` 若干）、`system.py` 重复的 `from .. import settings`、`upscale.py` 函数内重复导入。
  - `jobs.py` 的 `except Busy as busy:` 去掉没用的绑定（409 文案用的是 `RUNTIME.snapshot()`，本来就不读这个变量）。
  - `assets.py` 的 `doc = _save(...)` 改成直接 `_save(...)`（返回值从来没用，副作用要保留）。
  - `envprobe.py` 的 `free = live.get("vram_free")` 整行删掉（三档显存档位算的是 `total_gb - used`，这个 `free` 是早期遗留的死变量）。
- 三处版本号 0.15.29 → 0.15.30，静态资源 `?v=` 同步（测试现在要求等值）。

### 验证

- `python -m ruff check --select F,E9 app tests run_tela.py` → **All checks passed!**
- `python -m compileall -q app run_tela.py` → 0
- `pytest tests/unit` **455 项全过**
- 只读冒烟 62 passed / 0 failed / 8 skipped（改后跑，接口层未动）
- 逐条通读 diff：20 个文件、+17/−25，全是删未使用导入与死变量，无逻辑改动

### 回滚

改前副本在 `_backup/2026-12-21-01530-ruff/`（20 个涉及文件的逐份副本 + `ruff_before.json` 原始命中清单）。

### 遗留

- 风格类（行宽/空行/引号）仍不开，等真要统一时再单独决策。
- `app/` 下 27 个历史 `.bak` 已送回收站（336 KB），`_backup/` 里的保留。

## 0.15.29 · 2026-12-21

体检出来两件真问题加两处收口：静态资源的破缓存版本号停在 0.14.90、隐藏名单重登没进锁、搬迁后的索引存的是绝对路径、说明书的「适用版本」还写着 0.15.24。

### 现象

1. **静态资源吃旧缓存**。`web/index.html` 里 pig.css / next-ui.css / pig.js / next-ui.js 四处都是 `?v=0.14.90`，但 `pig.css` 最后一次改动在 12-17、`next-ui.css` 在 12-16，都在 0.14.90 之后。缓存过旧样式的浏览器升级到新版仍拿到旧 CSS，看起来像「改了没生效」。
2. **隐藏名单重登可能丢写**。0.15.28 新增的 `library.rebind_hidden()` 是「读名单 → 算 → 写名单」，全程在 `_LOCK` 之外，而 `_hidden_write` / `forget_output` 都在锁内。一边删记录一边点搬迁时会互相覆盖。
3. **搬迁后的索引存绝对路径**。`portability_api._rewrite_index()` 的 docstring 写「再统一存成 token 写法」，代码却返回 `new_str`（绝对路径）。产物搬回工程内之后历史里存的是本机盘符路径，下次拷到别的机器又找不到片子。
4. **说明书适用版本过期**。`docs/user-guide.md` 顶部写「适用版本：0.15.24（引擎 0.5.25）」，引擎那半句是对的（实测 `tela.exe --version` = 0.5.25），应用版本落后 5 个版本。

### 根因

1 的根因是测试太松：`test_static_refs_all_carry_cache_busting_version` 只断言「有没有 `?v=`」，没断言「等于 VERSION」，所以 `?v=` 从 0.14.90 起再没跟过版本，一路被放行。
2 是 0.15.28 我自己引进来的，函数没挂 `@_locked`。
3 是 `_rewrite_index` 里三段 `return` 直接返了绝对路径，docstring 描述的 token 化没落地。

### 改法

- `web/index.html`：四处 `?v=0.14.90` → `?v=0.15.29`。
- `tests/unit/test_version.py`：共享的 `/ui/static/pighoush/` CSS/JS 改成断言 `?v=` 等于当前 `VERSION`，不等的逐个列出来；`groups.html` / `splitter.html` 是独立子页、用手写内容戳，只要求戳非空（原来「有没有 ?v=」这条对它们是对的，对共享资源是漏的）。
- `app/library.py`：`rebind_hidden()` 加 `@_locked`（`_LOCK` 是 `RLock`，内部再调 `_hidden_write` 不会死锁）。
- `app/api/portability_api.py`：`_rewrite_index.fix()` 两处 `return` 改成 `to_portable(...)`，索引落盘就是 `<ROOT>/outputs/…` 这类 token 写法。
- `docs/user-guide.md`：适用版本 0.15.24 → 0.15.29（引擎 0.5.25 不动）。
- 新增 `tests/unit/test_portability_migrate.py` 三条：复制产物 + 索引存 token + 清 output_dir；隐藏名单重登记；产物本来就在工程内时不搬（不动配置）。`migrate()` 之前完全没有单测。

### 验证

- `pytest tests/unit` **455 项全过**（原 451 + 新 4）。
- 只读冒烟 62 passed / 0 failed / 8 skipped（改前跑的，改动不碰接口层）。
- 首页 `/` 200，版本标签 v0.15.29；`/healthz` 报 0.15.29。
- 未验证：真机换盘/换机器的搬迁（同 0.15.28，只在临时目录里模拟）。

### 回滚

改前副本在 `_backup/2026-12-21-01529-p1fix/`（`app__library.py`、`app__api__portability_api.py`、`web__index.html`、`tests__unit__test_version.py`、`docs__user-guide.md`、`app__settings.py`、`pyproject.toml`、`CHANGELOG.md`）。

### 遗留

- 全仓 lint 暂不上（102 处 `except Exception` 多为兜底不让接口 500，一次性上规则会刷出海量噪音）；要做只加 `ruff check --select F,E9`。
- i18n 正文（Phase 2）未动，壳层之外的文案仍是硬编码中文，计划只做「设置页 + 任务状态提示」两屏。

## 0.15.28 · 2026-12-21

换机器时「生成历史」里隐藏过的卡片会自己长回来——0.15.26 的隐藏名单键对不上新机器上的 mtime。

### 现象

0.15.26 把删除改成「只摘列表记录」后，被摘掉的卡片靠 `data/gallery_hidden.json` 压着不显示。但那会儿就把一条遗留写进了日志：这份名单没接进 `portability_api` 的搬迁流程。实际后果是：用户把工程目录搬到另一台机器（或换个盘、用不保留 mtime 的工具拷），隐藏名单的键是「文件名|mtime」，mtime 一变，键全部对不上，之前删掉的卡片在新机器上又列了出来。

### 根因

`app/library.py` 的 `_row_key()` 用 `time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st_mtime))` 生成键：既是本地时间换算（跨时区会变），也依赖 mtime 本身（复制工具重置 mtime 就会变）。`app/api/portability_api.py` 的 `migrate()` 只重写了 `history.json` / `queue.json` / `groups.json` 三个索引里的路径，对隐藏名单一无所知。

### 改法

- `app/library.py` 新增 `rebind_hidden()`：按文件名把名单条目重新对到 `outputs/`（含 `upscaled/`）里的实际文件，mtime 变了的条目用新 mtime 重新登记；文件已经不在了的条目直接丢掉。返回重新登记的条数。
- `app/api/portability_api.py` 的 `migrate()` 在搬完产物、改完三个索引之后调用它，返回体新增 `hidden_rebound` 字段，`note` 里报出重新登记了几条；docstring 同步写明。
- 文档：`docs/user-guide.md` 第 14 节「换机器」那条补了一句隐藏名单会重新登记；`docs/features.md` C5 的键说明后补「搬迁/换机时按文件名重新登记 mtime」。

### 验证

- 新增 `tests/unit/test_gallery_hidden_rebind.py` 三条：键有效则不动、mtime 变了则重登并让 `_drop_hidden` 继续滤掉、文件没了则清条目。
- `pytest tests/unit` 451 项全过（含新增 3 条）。
- 未验证：真实换机器（跨时区）场景没有第二台机器可试；只在同一个时区里用 `os.utime` 模拟 mtime 变化。

### 回滚

改前副本在 `_backup/2026-12-21-gallery-hidden-portability/`（`app__library.py`、`app__api__portability_api.py`、`docs__user-guide.md`、`docs__features.md`、`app__settings.py`、`pyproject.toml`、`web__index.html`、`CHANGELOG.md`）。

### 遗留

无。这条把 0.15.26 记下的遗留关掉；真换了机器之后仍建议跑一次「可搬迁」检查确认产物与名单都在工程内。

## 0.15.27 · 2026-12-21

合并社区 PR #12（作者 peng9725）：前端壳层中英双语（Phase 1）。代码来自贡献者，本地合入后按仓库口径补版本号、文档与两处日志。

### 现象

社群用户在 issue #11 提需求：要一个中英双语界面，默认中文、能一键切英文，且不要为了 i18n 引入构建步骤。仓库 `CONTRIBUTING.md` 写着「前端文案走 `t()`」，但 `web/` 下并没有这个实现——约定在、实现不在。

### 根因

`web/` 里 i18n 命中 0，既没有取词层也没有字典；`const t =` 的 21 处全是局部变量（DOM 元素、`Date`、临时值）。取词函数若叫小写 `t`，在声明了局部 `t` 的作用域里调 `t(key)` 会静默拿到 DOM 元素，不报错也不提示。因此取词函数定名 `T(key, fallback)`。

### 改法

- 合并 `feat/i18n-shell-poc`（2 条提交，作者 peng9725 的作者信息原样保留），merge commit 走 `-s` 带 DCO 签名。
- 取词层只加在 `web/index.html` 主脚本里：一处 `const I18N = { zh: {...}, en: {...} }` + `T(key, fallback)`；不新增 `web/i18n.js`、不引入构建步骤。
- 回退链：英文缺条目 → 回落中文 → 回落 DOM 原文；界面不出现空串，也不出现裸 key。
- 覆盖范围（Phase 1 只做壳层）：顶栏 4 个页签与 Tasks / Models / Env / Logs / Settings、三个页签空态、设置窗壳层（标题、Close/Save、Browse、Fetch、Test、更新 / MCP / 会话按钮、分组标题、带代码的字段名走 `data-i18n-html`）、`loadStatus()` 失败 toast 一条。
- 切换入口放设置窗标题栏（`#langToggleBtn`「中文 / EN」），偏好存 `localStorage` 键 `pighoush_tela_lang`，刷新后保持。不放顶栏是因为 1280px 下顶栏本来就溢出（`scrollWidth`≈1351）。
- 新增 `tests/unit/test_i18n_shell.py`：守字典键、DOM 标记、回退逻辑与 localStorage 持久化同步。

### 验证

- `pytest tests/unit` 447 项全过（含新增 6 项）。
- PR 自身 CI 4/4 success：DCO 签名 + 单测 3.11 / 3.12 / 3.13。
- 合并后在 0.15.26 的 main 上复核上一版的生成历史口径没被回退：`web/index.html` 里「只删列表记录」「不进回收站」文案仍在（3 处），`openRecycleBin` 只剩一行注释、没有按钮。
- 生成历史删除接口探针：4 KB 探针 → `/api/gallery` 命中 1 → `POST /api/gallery/delete` 返回 `{"ok":true,"kept_file":true}` → 文件仍在、列表命中 0、隐藏名单写入 `_probe_i18n_121943.mp4|2026-12-21T12:19:43` → 清理探针并把名单重置为 `[]`。
- 行尾：合并后 `web/index.html` 按 `.gitattributes`（`* text=auto eol=lf`）落 LF；暂存 diff 只有 275 增 48 删，没有整文件换行噪声。
- 未验证：Phase 2 范围（页内帮助文本、下拉选项、徽标、`pig.js` 注入的「浅色」标签）仍是中文；外部静态资源的 `?v=` 未动。

### 回滚

`git revert -m 1 e21f7ee` 可退回 0.15.26 的壳层。改前副本在 `_backup/2026-12-21-i18n-pr12/`（`web__index.html`、`app__settings.py`、`pyproject.toml`、`CHANGELOG.md`）。

### 遗留

Phase 2：页内帮助文本、`pig.js` 注入文案、任务 / 故事 / 图片工作区里的徽标与下拉选项待接 `T()`。`data/gallery_hidden.json` 仍未进 `portability_api.py` 搬迁清单（沿用 0.15.26 的遗留）。

## 0.15.26 · 2026-12-21

生成历史删除改成「只摘列表记录，产物文件留在 `outputs/`」。只有一处行为变化，但它是用户可见的删除语义，前后端一起动。

### 现象

社群用户反馈：在「生成历史」里删掉一条不想看的记录，产物文件被挪进了系统回收站——本想清理列表，结果得去回收站把文件捞回来。原话：「删个记录结果文件没了，体验不好」。

### 根因

`app/library.py` 的 `delete_output()` 走 `_to_recycle_bin()`（`shell32.SHFileOperationW` + `FOF_ALLOWUNDO`），删列表项时把文件一起送进回收站，再把 `history.json` 里同名记录摘掉。

麻烦在于「生成历史」的卡片不是数据库里的行，是 `gallery()` **扫 `outputs/` 目录扫出来的**。所以不能只摘 `history.json` 记录——文件还在，刷新一下卡片会原样长回来。要「只删记录」，必须另有一份「哪些不显示」的持久化名单。

### 改法

- `app/paths.py`：新增 `GALLERY_HIDDEN_FILE = DATA / "gallery_hidden.json"`
- `app/library.py`：新增 `_row_key()` / `_hidden_read()` / `_hidden_write()` / `_drop_hidden()`；`gallery()` 在拼好 `videos`/`images` 后调 `_drop_hidden()` 过滤
- `app/library.py`：`_to_recycle_bin` + `delete_output` 整段替换为 `forget_output(path, mtime="")`——写隐藏名单、摘 `history.json` 同名 `out_name` 记录，**不搬文件**
- 名单键取 `文件名|mtime`：同名文件将来被重新生成时 mtime 变了会正常显示，不被旧记录连坐；名单里文件已消失的项在扫描时自动清掉
- `app/api/library_api.py`：`api_gallery_delete` 改调 `forget_output`，返回 `{ok, kept_file: true}`
- `web/index.html` 六处文案改「移除 / 文件保留」；撤掉画廊工具条的「回收站」按钮与 `openRecycleBin()`（`/api/open-recycle-bin` 端点保留）
- 版本三处 → 0.15.26

### 验证

探针法实测（不碰用户真产物）：造 4 KB `outputs\videos\_probe_forget_115254.mp4` → `/api/gallery` 可见、条数 1 → `POST /api/gallery/delete` 返回 `{"ok":true,"kept_file":true}` → **文件仍在 `outputs`**、刷新后列表不再出现（条数 0）、隐藏名单写入 `_probe_forget_115254.mp4|2026-12-21T11:52:54`、系统回收站命中数 **0** → 清掉探针、名单重置 `[]`、画廊回基线 0 条。

`py_compile` 三个 py 全过；`node --check` 8 段内联脚本 `errors=0`；`pytest tests/unit` 384 项全过；`GET /` 200。

### 回滚

`_backup/2026-12-21-history-forget/`：`app__paths.py`、`app__library.py`、`app__api__library_api.py`、`web__index.html`、`app__settings.py`、`pyproject.toml`、`CHANGELOG.md`。

### 遗留

- `data\gallery_hidden.json` 是运行时文件，尚未纳入 `portability_api.py` 搬迁清单——换机后隐藏过的卡片会重新出现，其余历史不受影响。

## 0.15.25 · 2026-12-21

这一版不加功能、不改交互：把「配音 / 说话镜头 / 数字人」这条已封掉的方向在仓库里彻底抹掉。0.15.24 清的是用户可见文案，这次清剩下的三类——给维护者的墓碑注释、旧分析文档里的举例、模型栈里的能力描述措辞。

### 现象

用户明确：这条方向不做，仓库里不想再看到这些词。0.15.24 复扫时留了三处没动：`web/index.html:6883` 那段「说话镜头已于 2026-12-20 下线」的块注释；`docs/reference-gap-analysis.md` 两处拿「口型」当举例；`app/data/model_stack.json` 三处把模型能力写成「口型说话 / 口型语音」。

### 根因

0.15.24 的清理口径是「用户可见文案优先」，所以刻意保留了两类：给维护者的墓碑注释、模型能力描述。但用户的要求是「这些词不要出现」，不是「按钮不要出现」——墓碑和措辞同样会让人以为这功能还在。

### 改法

- `web/index.html`：删掉那 4 行块注释（连同多余空行），`loadRefMods` 直接接在 `deleteRefmod` 之后
- `docs/reference-gap-analysis.md`：B3 的「先 5 秒试拍验证构图与口型」改「验证构图与表演」；价值栏「换人/口型」改「换人/改提示词」
- `app/data/model_stack.json`：`音乐与人物口型语音` → `音乐与人物语音`；两处 `口型说话` → `角色说话`
- 版本三处 → 0.15.25
- **`CHANGELOG.md` 的历史段（0.15.14–0.15.24）保留原样**：那是变更留档，记的是「什么时候删了什么」。删掉它，以后没人能回答「这功能哪一版没的」

### 验证

`git grep` 全仓（排除 `CHANGELOG.md`）零命中；`index.html` 16705 行、纯 CRLF、无 BOM，`node` 8 段内联脚本 `errors=0`；`pytest tests/unit` 全绿；`compileall` 通过；重启后 `/healthz` 报 version=0.15.25。

### 回滚

`_backup/2026-12-21-purge2/`：`index.html.bak`、`reference-gap-analysis.md.bak`、`model_stack.json.bak`、`settings.py.bak`、`pyproject.toml.bak`、`CHANGELOG.md.bak`。

### 遗留

本机目录里还有旧物：`_dist/`（0.14.99 / 0.15.0 / 0.15.1 三个旧发行包）、`_preview/`（数字人三段式设计稿 3 个）、散落的 `*.bak-20261220-*`（30 余份）。这些都在 `.gitignore` 里，不进仓库，需要另行清理。

### 跟进（同日）

社区成员在 #11 指出我一句口误：「仓库里已经有 `t()`」。复核结果是没有——`web/` 里 `i18n` 命中 0、不存在取词函数，21 处 `const t =` 全是局部变量（DOM 元素、`Date`、临时值）。`CONTRIBUTING.md:22` 那句只是**约定**，写得像现状，任何人照着读都会以为实现已经存在。这属于文档把人骗了，不是别人的误解。

改法：把 `CONTRIBUTING.md:22` 改成 `T(key, fallback)` 并标明「尚未全量铺开」，同时把「为什么不用小写 `t`」写进同一行——那 21 处局部 `t` 会让 `t(key)` 静默取到 DOM 元素或 `Date`，不报错但值是错的。不改版本号，只动一行文档。

验证：`git grep -n "t()" -- CONTRIBUTING.md` 归零；文件仍 65 行纯 LF、无 BOM；其余条目未动。


## 语言规则再调整 · 2026-12-21（不升版本）

### 现象

对外沟通规则与实际读者对不上。`CONTRIBUTING.md` 的「## 语言」写的是「对外一律英文（English-first）」，而 issue 区的读者、社群反馈、这个项目的日常沟通基本都是中文。结果是社区成员被要求用英文写反馈，写不快也写不准；同时又不该反过来逼非中文开发者先学中文。

### 根因

把「读者不一定懂中文」错推成了「所以只准写英文」。真正要守的只有一条：**谁都不用靠翻译才能看懂**，而不是让某一种语言独占。

### 改法

`CONTRIBUTING.md`「## 语言」改成分层规则：

- issue / PR 评论：中文写正文，同一内容用 `<details><summary>English</summary>` 折叠附在下面；两段各自独立完整
- 提交信息、代码注释：中文即可
- 非中文读者必须据此行动的内容（对外 release notes、API 文档、PR 描述）：英文写全
- 仓库内文档（`README` / `CHANGELOG` / `docs/*` / 本文件）保持中文

同步在 issue #2 发一条修正说明，避免「issue 说一套、仓库写一套」。

### 验证

纯文档改动，无代码路径。核对 `CONTRIBUTING.md` 与本节措辞一致；已在 #2 发出修正说明（英文为主段改为折叠块，中文正文在前）：`https://github.com/PigHoush/PigHoush-Tela/issues/2#issuecomment-7890390747`。

### 回滚

`_backup/2026-12-21-lang2/CONTRIBUTING.md.bak`、`CHANGELOG.md.bak`。

### 踩坑

这类约定只写在 issue 评论里、不落进 `CONTRIBUTING.md`，就会漂——后来的贡献者只读仓库文件，不会翻两年前的评论。反过来也一样：仓库改了、issue 没说，正在按旧规则动笔的人不会知道。改约定必须两边同时动。

## 0.15.24 · 2026-12-21

这一版不加功能，只把「配音 / 说话镜头」下线之后仍留在文档与界面上的说法清干净。用户 2026-12-21 明确：这条产品方向封掉，后续不再投入。代码层在 0.15.21 已拆完，这次补的是「代码删了、话还留着」。

### 现象

- 照文档找不到入口：`docs/user-guide.md` 目录仍是「8. 三种衔接：首尾帧 / 续接 / 只配音」，能力表写着「…首尾帧、续接、只配音」，参数表里分辨率和帧数两行还挂着「只配音不发」——界面上那个按钮 0.15.21 就没了
- 照界面提示找不到页面：资产库形象档详情的说明是「形象档是『数字人 → ① 形象入档』的产物…要改抽帧参数就回那一步同名重入档」，数字人整页早已移除，「那一步」不存在
- 形象档帧序列上方的副标题还写「（第 3 步口型默认用它）」，同样指向不存在的步骤

### 根因

0.15.21 只把代码与前端交互拆了；文档那次只改了 user-guide 第 8 节表格和参数表下半段（CRF / 色彩 / 编码器那几行），**目录、能力表、分辨率与帧数两行漏改**。数字人页与说话镜头下线时，资产库形象档的提示文案与 `app/avatar.py`、`app/api/avatar_api.py` 的注释也没跟着清。代码层当时是干净的：`app/lipsync.py`、`app/api/lipsync_api.py` 不在树里，`/api/dh/lip` 404，`git grep dub` 零命中。

### 改法

- `docs/user-guide.md` 4 处：目录改「两种衔接：首尾帧 / 续接」；能力表去掉「只配音」；分辨率备注改「宽高 32 的倍数」；帧数备注改「故事板模式不发」
- `web/index.html` 5 处：形象档提示去掉「第 3 步口型默认用它」；详情页说明改成「形象档是一类资产…要改抽帧参数就重新上传同名视频覆盖」；三处注释不再指数字人页与第 3 步；模式条注释「三态互斥（…/只配音）」改「两态互斥」
- `app/assets.py`（参考音注释）、`app/avatar.py`（模块说明与 `list()` 的说明）、`app/api/avatar_api.py`（路由注释）：形象档定位改成「资产库里的一类资产」，参考音写成「这类资产的附带音源」
- `app/jobkit/plan.py` 删 1 行、`uiadapter.py` 改 2 行：只讲 dub 的注释清掉，说明性提示的举例换成「续接与首帧互斥」
- 三处版本号 → 0.15.24
- 保留 `web/index.html` 里「说话镜头已于 2026-12-20 下线」那段注释——那是给以后维护者的墓碑，不是用户可见文案

### 验证

- `pytest tests/unit` **423 项全绿**（exit=0）；`compileall -q app` 无错
- `node` 抽 8 段内联脚本做 `new Function` 语法检查：`inline blocks=8 errors=0`
- 全仓复扫 `数字人|第 3 步|只配音|说话镜头|音色克隆|dub`：只剩 `index.html:6883` 的下线说明，以及 `model_stack.json` 里描述模型能力的「口型说话」字样（那是模型参数，不是应用功能）
- 换行体检：`plan.py` 1157/1157、`uiadapter.py` 453/453、`index.html` 16709/16709、`settings.py` 407/407 为纯 CRLF；`assets.py` / `avatar.py` / `user-guide.md` 纯 LF；全部无 BOM
- 重启走 `tools\stop-tela.ps1` + `start-tela.ps1 -NoOpen`，重启前查过 `running=False`、无 `tela.exe` 子进程、GPU 1% / 1543MiB；起来后 `/healthz` `{"ok":true,"version":"0.15.24"}`、`/api/status` version=0.15.24
- **未验证**：资产库形象档详情页在浏览器里的实际渲染——文案是模板字符串拼接，靠语法检查 + 字符串核对保证，没有真点开那条资产

### 回滚

备份在 `_backup/2026-12-21-clean/`，共 10 份 `.bak`：`user-guide.md` / `index.html` / `assets.py` / `avatar.py` / `settings.py` / `pyproject.toml` / `CHANGELOG.md` 为改前拷贝，`plan.py` / `uiadapter.py` / `avatar_api.py` 从 `c3fa633` 取出。整体回滚也可 `git revert` 本版提交。

### 跟进：社区四个 PR 合并（2026-12-21）

`peng9725` 接受邀请后连开四个 PR，全部 rebase merge（保留他的提交与 DCO 签名，主线保持线性）：

| PR | 提交 | 改了什么 |
|---|---|---|
| #7 | `b41b6c4` + `589a594` | `OK_DRIVER` 的显存取 `vram_total_mb`（原代码读不存在的 `memory_total`），补 3 条单测（关 #6） |
| #10 | `5e04ec8` + `677fa94` | `media.find_tool()` 与 `envprobe._find_ffmpeg()` 共用一套查找：`ffmpeg_dir` → `ffmpeg_dir\bin` → `engine/` → `engine\bin` → PATH，修掉「体检过、抽帧却报找不到 ffmpeg」的双口径漂移 |
| #8 | `8f3ebc0` + `cc63a02` | `_http_get()` 加有界重试（3 次、线性退避），`IncompleteRead` 不再一次就把整次在线更新标成失败（关 #5） |
| #9 | `bb2ccf1` | `docs/user-guide.md` 同步 0.15.21–0.15.23：进阶实验室折条、CFG 门控、latent 下拉、控制项参数说明 |

`#9` 的文档头写的是「适用版本 0.15.23」，比当前版本旧；合并后本节所在提交把它补成 0.15.24。合并完复扫 `docs/user-guide.md`，`只配音` / `第 3 步` / `数字人` 三个词均为 0，「只配音」没有被 PR 带回。

合并后本地全量单测通过、`compileall` 通过。三个 fix 的测试文件都是新增（`test_envfix_driver.py`、`test_tool_paths.py`、`test_updater.py` 各扩一段）。

## 语言约定补充 · 2026-12-21（不升版本）

### 现象

上一版定了「对外英文优先」，但只写了「对外的用英文、仓库文档用中文」，没说清「能不能附中文」。用户补了一条：社区里有非中文母语的开发者，中文不能是唯一载体——要求 @peng9725 一律用英文，中文只能当附属对照。

### 改法

`CONTRIBUTING.md` 的「## 语言」第一条补三句：英文不必写得漂亮（短句、平实即可）；可以附中文对照，但英文必须完整、自己就能读；不能只留中文等别人翻。仓库内文档（`README.md` / `CHANGELOG.md` / `docs/*` / 本文件）仍保持中文，这条不变。

### 验证

纯文档改动，无代码路径，不涉及单测。已按新口径在 #2 给 @peng9725 发说明（英文为主 + 中文对照）：[issuecomment-7890023632](https://github.com/PigHoush/PigHoush-Tela/issues/2#issuecomment-7890023632)。

### 回滚

改 `git revert` 即可；上一版内容在 `_backup/2026-12-20-dco/CONTRIBUTING.md.bak`。

## 仓库治理 · 2026-12-20（不升版本）

这一节不动 `app/`、不动版本号，只处理仓库对外协作的一道闸。

### 现象

给 @peng9725 发出 write 邀请之后，用户问「邀请进来要不要签那个东西（忘了叫什么）」。查下来：本仓**没有任何签署环节**——`.github/workflows/` 只有 `ci.yml`，`LICENSE` 是 MIT，全仓搜 `CLA` / `Licence Agreement` / `Signed-off-by` / `DCO` 零命中；他那个 PR #4 从提交到合并也没有任何签名提示。也就是说，谁进来、交了什么代码，历史上没有一句话能证明他授权了。

### 根因

不是代码问题，是流程缺一步。可选的两个做法：

- **CLA**（Contributor License Agreement）：要维护一份协议正文、装 CLA Assistant GitHub App，贡献者还得在 PR 里回一句签名。适合版权归公司、以后要换许可证或做商业授权的项目。
- **DCO**（Developer Certificate of Origin）：不签协议文本，只在提交末尾一行 `Signed-off-by: 名字 <邮箱>`，声明「这份代码是我写的，或我有权按本仓库许可证提交」。`git commit -s` 自动生成。

本仓是个人 MIT 项目，按改动成本选 DCO。

### 改法

- 新增 `tools/git-hooks/commit-msg`：缺 `Signed-off-by` 拒绝提交；签名邮箱与**提交作者邮箱**不符也拒绝（大小写不敏感，多作者各签一行、其中含本人即算过）。逃生阀 `TELA_SKIP_DCO=1`，只给导入历史 / 批量重放用。
- `tools/install-git-hooks.ps1`：`$hookNames` 加 `commit-msg`，末尾多输出一行 DCO 提示。
- `.github/workflows/ci.yml`：新增 `dco` job，只在 `pull_request` 上跑（这道闸之前的主线提交没有签名，回溯会让老提交一直红），`checkout` 用 `fetch-depth: 0` + `ref: head.sha`，逐条 `git rev-list base..head`，缺签名或签名与作者不符都打 `::error` 注解并失败，失败时直接给出补签命令。
- `CONTRIBUTING.md`：新增「## 提交签名（DCO）」一节——为什么签、`git commit -s`、怎么补签、本地钩子与 CI 各拦什么。

### 验证

- 临时仓库 `D:\tmp\dco-test`（`git init` + 装钩子）5 个用例：无签名 exit=1；`-s` exit=0；签名换成别人邮箱 exit=1；多签名含本人 exit=0；`TELA_SKIP_DCO=1` exit=0
- 同仓库用 Git Bash 跑 CI 那段 shell：全签名区间 exit=0（「1 条提交签名齐全」）；区间里混一条无签名 exit=1 并输出 `::error title=缺少 DCO 签名`；空区间 exit=0（「跳过」）
- 真实仓库手动喂消息测已装钩子（`sh .git/hooks/commit-msg <消息文件>`）4 例：无签名拒 / 本人签名过 / 大写邮箱过（大小写不敏感）/ 冒名拒
- `yaml.safe_load` 解析 `ci.yml` 通过，`jobs = ['unit', 'dco']`；文件 CR=0 / LF=98
- 安装脚本用 `powershell`（5.1）实跑：`已安装：pre-commit / pre-push / commit-msg`
- **未验证**：GitHub 上 `dco` job 的真跑——要等下一个外部 PR 才会第一次执行

### 回滚

备份在 `_backup/2026-12-20-dco/`（`ci.yml.bak`、`CONTRIBUTING.md.bak`、`install-git-hooks.ps1.bak`）。恢复旧行为：删 `tools/git-hooks/commit-msg` 与 `.git/hooks/commit-msg`、还原 `ci.yml`、删 `CONTRIBUTING.md` 那一节。

### 踩到的坑

- `tools/install-git-hooks.ps1` 原本是**带 BOM 的 UTF-8**。用 `UTF8Encoding($false)` 写回会丢 BOM，`powershell`（5.1）按 GBK 解码 → 中文全成乱码 → 语法直接崩（报 `Unexpected token 'tools/git-hooks'`）。**含中文的 `.ps1` 必须用 `UTF8Encoding($true)` 写。**
- `commit-msg` 钩子由 Git 自带的 sh 执行，必须 LF、无 BOM，否则首行 shebang 失效；`.gitattributes` 里 `* text=auto eol=lf` 已覆盖 `tools/git-hooks/*`。

## 0.15.23 · 2026-12-20

这一版是社区贡献者 @peng9725 报上来的两条：一条是他自己提交的 PR（快速超分找 ffmpeg 找不对），一条是 issue（盘符枚举写死到 J）。两处都属于「同一件事在两处代码里各有一套口径」，与他报的 #1 属同一类。

### 现象

- **快速超分挂掉（PR #4）**：`engine\ffmpeg.exe` 在位、顶栏与体检都显示 ffmpeg 可用，但走「快速档」超分时直接失败——因为快速档只查 PATH，不认 `settings.ffmpeg_dir`；本机 ffmpeg 不在 PATH 时，`shutil.which("ffmpeg")` 返回 `None`，`if ffmpeg == ""` 判空永远为假，那句「本机没有 ffmpeg」的提示从来没生效过，`argv[0]` 直接拿到 `None`
- **L: 盘看不见（issue #3）**：模型放 `L:` 盘的机器上，`/api/status` 的 `env.drives` 只回 C: / D:，设置页那排盘符胶囊里没有 L:，想改落点只能手打 `L:\Tela_Models`

### 根因

- `app/upscale.py` 的 `mode == "fast"` 分支用的是 `shutil.which("ffmpeg")` + `if ffmpeg == ""`：一是 which 找不到时返回 `None` 而不是空串（判空失效），二是只查 PATH 不看 `settings.ffmpeg_dir`。而 `app/media.py` 的 `tool()` 早就实现了「先认 ffmpeg_dir、再退回 PATH」，`app/envfix.py` 在 0.15.20 也改成了共用 `envprobe._find_ffmpeg` —— 快速超分是漏掉的第三处
- `app/envprobe.py` 的 `_drives()` 写死 `for c in "CDEFGHIJ"`，K 之后的盘（L: / M: 很常见，模型盘）根本不进入枚举

### 改法

- **PR #4（作者 @peng9725，squash 合并 `6ec4f9b9`）**：`app/upscale.py` 改为 `ffmpeg = media.tool("ffmpeg")` + `if not ffmpeg:`，去掉不再使用的 `shutil` import；新增 `tests/unit/test_upscale_ffmpeg.py` 4 条（优先 ffmpeg_dir、回退 PATH、两处都没有要抛 ValueError、单图选 engine 落到快速档也认 ffmpeg_dir）
- **#3**：`app/envprobe.py` 新增 `_drive_letters()`——优先 `GetLogicalDrives()` 位掩码（只回真正挂着的盘符，含网络盘），异常时回退 `string.ascii_uppercase` 逐个试；`_drives()` 改用它，`if WINDOWS is False` 的 POSIX 分支不变。新增 `tests/unit/test_envprobe_drives.py` 3 条（K 之后要能出现、位掩码、回退 26 字母）

### 验证

- 单测：0.15.22 的 416 项 + PR #4 的 4 项 = 420 项，本版再加 3 项 = **423 项全绿**（`pytest tests\unit -q` exit=0）
- PR #4 合并前在隔离 worktree（`D:\tmp\pt-pr4`，fetch `refs/pull/4/head`）跑过 420 项 exit=0，`test_upscale_ffmpeg.py` 单跑 4 条 exit=0
- 盘符实测：`python -c "import app.envprobe as e; e._drives()"` → `['C:', 'D:', 'E:', 'F:', 'G:', 'H:', 'I:']`（本机无 J:，旧实现会停在 I/J 且 K 之后一律漏掉）
- 未验证：没有在有 L: 盘的机器上重跑 `/api/status`（本机无 L 盘；回归由 `test_envprobe_drives.py` 覆盖），也没在「ffmpeg 只在 engine/ 不在 PATH」的机器上真跑一条快速超分

### 回滚

- 本版提交：`git revert <本版 sha>`
- PR #4 部分单独回滚：`git revert 6ec4f9b9`

## 0.15.22 · 2026-12-20

这一版不加功能，只把五处「填了也不会有反应」的参数位置收拾明白：ControlNet 补丁、steering 向量、合成引导 `--guidance`、跳层引导 `--slg`、latent 超分。全部只在界面上加口径与门控，主线参数逻辑一行没动。

### 现象

- 用户贴三张截图，原话：「这些位置大家都反馈没什么用，具体是用来做什么的？」
- 三张分别指向：`ControlNet 结构控制补丁` + `steering 向量 --dial`（并排在「可选扩展」折条里）、`合成引导 --guidance` + `跳层引导 --slg`（在采样卡里）、`latent 超分`（超分页，标着「实验」）
- 社群的实际遭遇是三种沉默失败：填了补丁名 → 引擎不报错也不生效；填了 dial 名 → 同上；CFG 保持默认 1.0 时 guidance / slg 压根不下发；latent 栏照占位符示例填 → 加载不到权重

### 根因

五处控件全是「有前置条件才生效」的参数，但界面上没有任何一处写出前置条件：

- `--controlnet <file>[:强度:起:止]` 要 `--control <图|视>` 配对，且补丁得是 **H3 版**、放在 `models/model_patches/`。本机该目录只有一个 `put_model_patches_here` 占位文件 → 填任何名字都加载不到
- `--dial 名字:强度[:hold]` 裸名只去 `models/dials` 或 `models/loras/dials` 里找。本机 `dials/` 不存在、`loras/dials/` 空 → 零可用向量
- `--guidance` / `--slg` 由 `flags.py` 的 `Switch("guidance", "--guidance", skip=("", "off", "linear"))` 与 slg 同款判定下发，而 `plan.py` 里 `cfg_scale = float(req.get("cfg", 1.0) or 1.0)`、CFG 输入框默认 `1.0`（label 就写着「1.0=关」）→ 负向提示词为空，两项在默认状态下永远空操作，`plan.py:949` 还专门有一条 `W_CFG_NO_NEG` 警告
- `--latent-upscaler <name|path>[:S1+S2:size=WxH:steps=]` 要 `models/latent_upscale_models/` 里有权重。本机确实有 `minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors`（0.64GB），但界面占位符示例写的是 `tela_latent_upscaler_3d_conv_v1_bf16.safetensors`（名字对不上，照抄必失败）

### 改法

三处，全程只动前端与一个只读接口：

- **ControlNet + steering 摘成独立折条**：从「可选扩展：副 LoRA、pi-H3 DWD 适配器、视频编解码 VAE 精度」里剪出两个 `.mv-field`，新建 `<details id="vidLabBox">`「进阶实验室：结构控制补丁、steering 向量（需自备权重）」。标题行挂 `#vidLabMeta`（「补丁 N 个 · 向量 N 个」）；本机两者皆空时 `#vidLabEmptyHint` 出橙字说明并把 `#vidLabBody` 置 `opacity .55`；两个输入框各挂 `list`，下拉直接列可用权重
- **新增只读接口 `GET /api/models/advanced`**（`app/api/extras_api.py`）：按 `ADVANCED_SLOTS` 扫 `model_patches`、`dials`+`loras/dials`、`latent_upscale_models`，滤掉占位文件，回 `{patches, dials, latent_upscalers}`，每项带 `filename / dir / size_gb`。前端 `loadAdvancedModels()` 一次拉取填三个 `datalist`
- **guidance / slg 按 CFG 门控**：两处 `.sm-field` 打 `data-cfg-gate="1"`，CFG 字段下加一句 `#vidCfgGateNote`「CFG &gt; 1 才出现「合成引导 / 跳层引导」」；`applyGuideGate()` 按 `#vidCfgInp` 的值切 `hidden`，CFG=1 时两块收起、提示亮，>1 时反过来
- **latent 超分改下拉 + 修错名占位符**：`pupLatent` 挂 `list="pupLatentList"`，placeholder 换成真实存在的 `minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors:6+2:size=1920x1088`；静态说明改成 `#pupLatentHint`，由 `applyLatentHint()` 按扫描数改写（有 N 个 / 一个都没有）
- **排版**：`#vidLabBody` 用 `grid repeat(auto-fit, minmax(260px, 1fr))`（够宽两列、窄了自动一列），`#vidLabEmptyHint` 加 `margin-bottom: 8px`；四处新提示加进「长说明折叠」白名单，避免被 `.pv-hint` 的 `line-clamp: 2` 截成「…」（文案相应压到两行以内）

### 验证

- 单测：416 项全绿（本版没动后端逻辑，只加只读接口）
- 内联脚本：`node --check` 8 段 `errors=0`；`compileall app` 无错
- 接口实测：`/api/models/advanced` → `patches=0 dials=0 latent=1`（0.64GB `minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors`）
- 重启后 `/healthz` `{"ok":true,"version":"0.15.22"}`，`/api/status` version 0.15.22
- CDP 真点 1600×1000（`cdp_v22_final.js`）：页面版本 `v0.15.22`；折条 meta「补丁 0 个 · 向量 0 个」、橙字提示文案正确、body opacity 0.55、`cnPatchList` 0 项 / `dialNameList` 0 项 / `pupLatentList` 1 项；latentHint「留空走像素域引擎；本机扫到 1 个 latent 权重，点框可选（多驻留一份模型）」；CFG=1 → 两块全隐 `2/2` 且提示亮，CFG=2 → `0/2` 全展开且提示隐，回 1.0 恢复
- 未验证：真正加载 ControlNet 补丁 / dial 权重出片（本机两类素材都没有，只能验「空目录时界面怎么说话」）

### 回滚

- 前端：`web\index.html.bak-20261220-lab`
- 后端：`app\api\extras_api.py.bak-20261220-lab`（回滚后 `/api/models/advanced` 一并消失，前端 `loadAdvancedModels()` 会拿到 404，需与前端一起回滚）
- 提交：`4866089`（0.15.21 与 0.15.22 合并为一次提交，已推 `origin/main`）

## 0.15.21 · 2026-12-20

这一版只做减法：把「只配音」和「说话镜头」两个入口整体取消，工具回到一条主线（文生 / 参考图 / 多参 / 首尾帧 / 局部重绘 / 故事板 / 续接）。主线参数一行没动。

### 现象

- 社群反馈原话：「配音跟说话镜头太混乱，不建议加在 Tela，应该好好深耕现在的功能」；作者自己也测过，结论是「确实不明所以」
- 界面上是两处：视频参数卡的模式条冒出第三个按钮「只配音」，三视频参数区的子模式条多出第五项「说话镜头」
- 「只配音」的互斥关系要读复选框后面那句小字才知道，而且选上之后画幅 / 时长 / 预设 / 编码器 8 个字段照样亮着（值其实一个都不下发）
- 「说话镜头」要另备一张形象图 + 一条音频，出片链路与主线的提示词 / 故事板完全不同，用户看不出它属于哪条路线

### 根因

两条都不是主线能力的延伸，而是并进来的第二套出片路线：

- 只配音：整片级锁源片画面、只重算音轨。`uiadapter` 会清掉首尾帧 / canvas / mask / shots 并把 `audio_mode` 钉成 `generate`；`plan` 刻意不发 `--size` / `--frames` / `--crf` / `--pix-fmt` / `--video-codec`；`flags` 只补一个 `--dub`
- 说话镜头：独立一套 `app/lipsync.py` + `/api/dh/lip`，按形象图比例推断尺寸、按音频时长定帧
- 两者都占用主线的字段位置（前者占模式、后者占子模式），但语义与「文生 / 参考 / 故事板 / 续接」不在同一层，界面上无法自解释

### 改法

全部是减法，没有改主线任何参数逻辑。

- 前端 `web/index.html`：删说话镜头样式块、子模式条按钮、`#vid-talk-box` 面板、`SHOT` 常量与 `shotOpen`/`shotPayload`/`shotCheck`/`shotSubmit` 等 7 个函数、`boxes` / `PICK_ACCEPTS` / 上传分派里的 `shot*` 键；删「只配音」按钮、`#vidDubChk`、`#vidDubSrcRow`、`onDubModeChange` / `clearDubSrc`、`state.video.dub*`、payload 的 `dub_mode` / `dub_source`、`fillSlot.vidDub`；模式条由三态降为两态（整段生成 / 续接上一段），`applyVidOutModeUI` 去掉 `[data-dub-off]` 灰化与 dub 摘要，`data-dub-off` 8 处标记与 `.vp-off` CSS 一并清掉；`video_submode` 的 `talk → standard` 兼容分支删除
- 后端：删 `app/lipsync.py`、`app/api/lipsync_api.py`、`tests/unit/test_lipsync_aspect.py`；`main.py` 摘掉 `lipsync_api` 的 import 与 `include_router`；`uiadapter` 删 dub 取值、清画面、与 `extends` 互斥三段，`shots` 恢复直取；`plan` 删 `effective["dub"]` 透传与 4 处 dub 分支（尺寸 / CRF 编码器 / 提示词 / 锚帧核算）；`flags` 删 `_dub()`
- 文档：`docs/user-guide.md` 第 8 节「三种衔接」改为「两种衔接」，参数表里 3 处「只配音不发」说明与 `--dub` 行删掉
- 保留：`size` 显式尺寸通道（`plan.resolve_size` 的 explicit）留着当通用「贴合原图」入口，只去掉注释里的「说话镜头」字样

### 验证

- 单测：0.15.20 的 461 项 → 416 项全绿。减掉的 45 项正是说话镜头 43 项 + 只配音 2 项用例
- 内联脚本：8 段 `node --check` errors=0
- 服务重启后 `version=0.15.21`，`/healthz` ok
- `/api/dh/lip`、`/api/dh/lipsync` 均 404；`openapi.json` 111 条路由里 `lip|dub|talk` 零命中
- 干跑两单：整段生成 `--size 1056x608 --frames 124 --crf ...` 齐全；续接 `--extend` 下发且 `--size` / `--frames` 仍在，无 error 项
- CDP 真点 1600×1000：子模式条 5 项（文生 / 多参 / 首尾帧 / 局部重绘 / 故事板）、模式条 2 个按钮；`vid-talk-box` / `vidDubChk` / `vidDubSrcRow` / `shotRunBtn` 等 6 个 id 与 7 个函数全部取不到；`.vp-off` 规则与 `[data-dub-off]` 计数为 0；切「续接」出橙字「还没选上一段成片」，切回「整段生成」橙字消失、锚点行收起

### 回滚

- 前端：`web\index.html.bak-20261220-dhremove`
- 后端与测试：`app\lipsync.py.bak-*`、`app\api\lipsync_api.py.bak-*`、`app\main.py.bak-*`、`app\jobkit\uiadapter.py.bak-*`、`plan.py.bak-*`、`flags.py.bak-*`、`tests\unit\test_lipsync_aspect.py.bak-*`、`test_caps_pass_through.py.bak-*`
- 被删的三个文件同时送进了回收站（`app/lipsync.py`、`app/api/lipsync_api.py`、`tests/unit/test_lipsync_aspect.py`）

## 0.15.20 · 2026-12-20

这一版四件事：资产库改成「中间一扇大窗」的三栏满高版面（0.15.19 之后的候选），以及三条别人装完 Tela 撞上的链路断裂——扫描完模型下拉是空的、体检说缺 ffmpeg 而点补齐说已经齐了、点「立即更新」没反应没进度。三条都不是「功能没做」，是**两处代码各用各的口径**，界面上就成了自相矛盾的死循环。

### 资产库：中间一扇大窗

- 版面从「两列三卡 + 详情在下」改成三栏单行满高：左 320（搜索 + 四分类 + 两个新建 + 统计「清单 N 条 · 库内共 N 条」+ 行式清单 54px 缩略）、中 800（`#astStage` 整块大窗）、右 404（详情吃满高度自滚 + RefMod 折成 35px 标题行，点开占 64%）
- 多图时大窗底部出 64px 缩略条；单图 / 空态 / 音色档整条收起（空态大窗因此从 635 变 715）
- 大窗左上胶囊显「名字 · 视图 · 第 x/y 张」，右下显真实像素；双击进 `.ast-lb` 全屏，Esc 退出
- 实测 1600×900：wrap 768 高、三栏等高、stage 635/715，任意状态 `bodyScroll 912/912` 不出整页滚动（改造前选中一条是 987）
- 顺带修掉 5 处：空态/音色档残留 70px 空缩略条、≤1280 窄屏三卡被裁、RefMod 展开后不能滚、双击拼 onclick 被名字里的单引号打断、详情 3 列把「视图」下拉压成细条

### 扫描完成但模型下拉空（三个根因叠在一起）

- **下拉吃的是引擎自述，不是扫目录**：`available_dit` 来自 `tela doctor --json` 的 `models.checkpoints`，而「扫描」只往册子里记条目。两条链路本来是分开的
- **doctor 没把 Studio 的目录交过去**：`_run_doctor` 只跑 `tela doctor --json`，引擎就用它自己记下的目录（`roots.source="tela"`）。别人的机器上引擎从没配过 → `checkpoints=[]` → 下拉全空，而 Studio 自己扫 L: 盘扫得挺好，界面就成了「添加完成 + 已装 5 项 + 下拉空」
- **「关联并扫描」不设主目录**：`POST /api/models/catalog/roots` 只 `add_root` 记册子，不写 `models_dir`。状态栏、doctor 都还按旧目录走
- 改法：`doctorinfo._run_doctor` 显式带 `--models <models_dir>`（且缓存 key 加目录，改目录立刻重扫）；`_register_models_root` 与 roots 接口都 `settings.save({"models_dir"})` + `doctorinfo.invalidate()`；`modelcat.build` 加兜底——doctor 一个主模型都没报时，用 `diffusion_models\` 里扫到的文件合成候选（精度按文件名推 int4/int8/w4a4/w4a8/nvfp4），宁可是 `auto` 也不让下拉空着
- 体检新增 `E_MODEL_NONE`：引擎跑起来了却零主模型时单独提示「引擎没认到任何主模型」，不再让人误判成扫描失败

### 缺 ffmpeg 与「已经补齐了」打架

- **两处判定口径不同**：顶栏与素材链路走 `_find_ffmpeg`（先看配置目录，再看 PATH，docstring 写着「最后看引擎同目录」但代码没实现）；`envfix.plan` 只 `shutil.which("ffmpeg")`。于是 ffmpeg.exe 放在引擎目录时，顶栏报缺、体检说可用，点补齐返回「运行库已经齐了」——修不动，也解释不了
- 改法：`_find_ffmpeg(ffmpeg_dir, engine_dir)` 统一四个候选（配置目录 → 配置目录\bin → 引擎同目录 → PATH）；`plan()` 直接调它，两边同源；`set_ffmpeg` 允许传目录（自动翻 `bin\`，找不到就明说，不再静默记空路径）

### 点「立即更新」没反应

- 原来点击后先同步问一遍远端（`/api/update/check` → 再 `/api/update/apply` 里又查一次），每个源 20s 超时，国内直连 GitHub 最坏一两分钟；这段时间按钮不灰、一个字也不出，看着就是点了没反应
- 改法：点击立刻置灰并起秒表（每秒刷新「正在核对远端版本…（已等 N 秒）」）；去掉前置 check，直接 POST apply，本地比远端新时由后端 409 回来再问「是否强制覆盖」；前端 180s 超时后明确提示「改用本地包安装或挂代理」；`remote_info` 加 60s 缓存（点过「检查更新」再点「立即更新」不再重跑一遍外网）
- 实测（本机）：`/api/update/check` 首次 3.22s（api-contents 被匿名限流 403，raw 命中），第二次 0.01s（缓存）；`/api/update/status` 0.10s

校验：`pytest tests/unit` 全绿（461 项）；`node --check` 8 块内联 JS `errors=0`；接口实测见下表；重启后 `/api/status` `version=0.15.20`。

| 用例 | 结果 |
|---|---|
| 空配置 + PATH 无 ffmpeg + 引擎目录有 exe | 认到 `engine\ffmpeg.exe`（修复前判缺） |
| ffmpeg 传解压根目录（exe 在 `bin\`） | 认到 `bin\ffmpeg.exe` |
| `set_ffmpeg` 传目录 | 校验通过并记下真实 exe 路径 |
| models_dir 指向「有假权重、引擎读不动」的目录 | `available_dit=1`（来自 scan，role=ref2va，precision=int8）；体检出 `E_MODEL_NONE` |
| 切回原目录 | `available_dit=9`，体检无红项 |

回滚：`app\envprobe.py.*` / `envfix.py.*` / `doctorinfo.py.*` / `modelcat.py.*` / `updater.py.*` / `api\extras_api.py.*` / `web\index.html.*` 的 `.bak-20261220-v01520fix`；资产库改版的备份是 `web\index.html.bak-20261220-v01520a`。

## 0.15.19 · 2026-12-20

上一轮口型首条真片（跑片记录第 16 跑）顺手量出画幅判定的两个洞：`_aspect()` 只认「方 / 竖 / 横」三档，1040×1330 的半身胸像（0.78）被判成 9:16；传表外的 aspect（`4:5`、`1040:1330`、`0.782`）又会被 `plan.resolve_size` 静默当成 16:9，竖图秒变横片还不报错。这版把画幅改成三档优先级，把「静默回落」换成明确报错。

- **`_aspect()` 改就近取档**：新增 `_nearest_aspect(w, h)`，按**对数距离**匹配官方 5 档（16:9 / 4:3 / 1:1 / 3:4 / 9:16）。比差值会让竖横不对称；1040×1330 → 3:4（旧行为 9:16）
- **`size` 直传（像素级）**：新增 `_explicit_size()`，认 `1040x1330` / `1040×1330` / `1040*1330` / `native`（`native` = 贴合主静帧原始像素），统一对齐 32（与官方档位表同口径），单边 64–2048、面积 ≤ 4 MP；落进 `req["size"]` 后走 `plan.resolve_size` 的 explicit 通道，压过档位表与 `mp`
- **画幅优先级**：`_pick_aspect()` = 显式 `size` > 显式 `aspect` > 按主静帧就近取档
- **白名单拦住静默回落**：aspect 只认 5 档 + 表外能走面积公式的 4 档（21:9 / 2:1 / 3:2 / 2:3）；`4:5` / `5:4` / `2.35:1` / `1040:1330` / `0.782` 一律 400，报错里指路 `size`
- **修 `uiadapter.to_request` 漏键（本次最关键的一处）**：这个函数是白名单式重建请求，里面**没有 `size`**。第一次实测就栽在这——`lipsync.build` 里 `req["size"]` 写得好好的，重建成不带 size，出片照样 640×832；补上 `"size"` 后 `native` 才真的出 1056×1344。新增单测 `test_to_request_keeps_size` 钉住
- **`/api/dh/lip/check` 回包加 `size`**：页面读数才能显示「· 贴原图 1056×1344」
- **前端**：画幅下拉首项文案「跟图（按图的真实比例）」→「跟图（就近取档）」，新增「贴合原图（像素级，32 对齐）」（`value="native"`）；`shotPayload()` 选 native 时传 `size:'native'`、不再传 aspect；读数行拼上 `· 贴原图 …`
- 校验：`pytest tests/unit` 全绿（新增 `tests/unit/test_lipsync_aspect.py` 39 项：档位一致性、就近取档 13 组、`_align32`、`_explicit_size` 解析与拒错、画幅优先级、白名单拒绝、to_request 保 size）；`node --check` 8 块内联 JS `errors=0`；接口实测 8 组（下表）；重启后 `/api/status` `version=0.15.19`
- 未覆盖：本轮没跑真渲染（1056×1344 的像素量是 640×832 的 2.8 倍，真跑要先算耗时）
- 回滚：`app\lipsync.py.bak-20261220-v01519`、`web\index.html.bak-20261220-v01519`、`app\settings.py.bak-20261220-v01519`、`CHANGELOG.md.bak-20261220-v01519`；`app\jobkit\uiadapter.py` 与 `app\api\lipsync_api.py` 只改了 1–4 行、没单做备份，旧态在 git `f1df37d`

接口实测（`input\__lipface_lingfeng.png` 1040×1330 + `input\__lipvoice_m1.wav` 6.72s，`mp=0.5`）：

| 传参 | HTTP | 出片尺寸 | 画幅 | 说明 |
|---|---|---|---|---|
| 不传 aspect（跟图） | 200 | 640×832 | 3:4 | 旧行为是 544×960 / 9:16 |
| `size: native` | 200 | 1056×1344 | 3:4 | 贴合原图，32 对齐 |
| `size: 1040x1330` | 200 | 1056×1344 | 3:4 | 同上，显式数值 |
| `aspect: 3:4` | 200 | 640×832 | 3:4 | 档位表 |
| `aspect: 9:16` | 200 | 544×960 | 9:16 | 档位表 |
| `aspect: 4:5` | 400 | — | — | 「画幅只认 …，收到的是「4:5」」 |
| `aspect: 1040:1330` | 400 | — | — | 旧坑，现在明确拒 |
| `size: 1040` | 400 | — | — | 「尺寸要写成 宽x高」 |

## 0.15.18 · 2026-12-20

上一版只把数字人页的入口摘了，`#pane-dh` 整块还留在 DOM 里不可达（HTML 207 行 + JS 442 行 + CSS 62 行）。这版把残留清干净，避免以后接手时误以为它还在用。

- **删 HTML**：`#pane-dh` 整块（3807–4013，207 行）连同上方三条错位注释（"角色替换页签"、"资产库：实体档案层"——它们描述的不是这块，位置也是历史遗留）
- **删 JS**：`DH` / `DH_STEPS` / `DHLIP` 状态与 21 个函数（`dhSetStage` `dhLog` `dhRenderChain` `dhRenderVoices` `dhSetNote` `dhPickVideo` `dhOnVideo` `dhFrameGrid` `dhRenderOut` `dhNum` `dhTrain` `dhSetPick` `dhRenderAvatars` `dhLipOnAvatar` `dhLipBody` `dhLipSetAudio` `dhOnAudio` `dhOnAudioAsset` `dhLipCheck` `dhLipRun` `dhLipPoll`）+ `dhBindDrop` 拖拽绑定 + 启动时的 `try { dhSetStage(1); }`
- **删 CSS**：`html.dh-mode` 三栏折叠规则、`#pane-dh` 网格、`.dh-*` 共 62 行（含 `#dhDrop`、`.dh-frames`、`.dh-frame`、`.dh-aud`、`.dh-lip-out` 等）
- **清理 8 处外部引用**（删块后不断链）：
  - `setTask()`：页签循环数组去掉 `'dh'`；`ctas` 去掉 `dh: ''`；`rootBtn` 显隐判断去掉 `|| t === 'dh'`；整段 `if (t === 'dh') { … return; }` 与随后的 `classList.remove('dh-mode')` 删除（`__phDhOnShow` 从未定义）
  - `PICK_ACCEPTS` 去掉 `dhVideo` / `dhAudio`；`onFileInputChange` 去掉 `filePickTarget === 'dhVideo'` 分支；`UPLOAD_HANDLERS` 去掉 `dhAudio`
  - 页签快照 `saveLastSession` / `snapshotNow` 的排除条件从 `t === 'assets' || t === 'dh'` 收成 `t === 'assets'`
  - 长提示折叠白名单去掉 `'dhLipPlan'`
  - `phAssetsLoad()` 里 `if (typeof dhRenderVoices === 'function') dhRenderVoices()` 删除（那条是给数字人页音色下拉刷新的）
- **保留**：后端 `/api/dh/lip`、`/api/dh/lip/check`、`/api/avatar*` 一律不动 —— 说话镜头（`#vid-talk-box`）走的是这两条 lip 接口，资产库的形象档详情读的是 avatar 数据，跟前端数字人页无关
- 校验：`node --check` 8 块内联 JS `errors=0`；`pytest tests/unit` 全绿（exit 0）；DOM 实测 `#pane-dh` / `#nav-dh` 均为 null、页签只剩 `角色替换 / H3生视频 / H3生图片 / 资产库`、`dh*` 函数全部不存在；说话镜头面板填图音后 `/api/dh/lip/check` 回 `90 帧 / 3.75s / 736×736 / 1:1` 并列出 4 条建议；资产库形象档详情（7 帧序列 + 主静帧 + 参考音）正常；全文 CRLF、无 BOM
- 净减 731 行（17311 → 16580）
- 未覆盖：没跑真渲染
- 回滚：`web\index.html.bak-20261220-v01518a`（清理前快照）

## 0.15.17 · 2026-12-20

用户原话：「资产库的各个版面排版太不合理了，重新排一次把」。上版把 RefMod 塞成跨行区块后，三列各自高度参差、中栏右半和右栏一大块空白、RefMod 表单全挤在左侧 1/3。

- **三列等高**：`.ast-wrap` 的 `align-items:start` 改 `stretch`，`.ast-card` 改 `display:flex;flex-direction:column`，三张卡底边对齐（1600 宽实测 300 / 832 / 392，同为 279 高），不再出现中列短、右列长
- **左栏分组**：搜索、四段选、两个新建按钮、统计各自成组（`.ast-side` flex column，间距 10）；段选改 `grid 4 等分`（原来 flex，四个按钮宽窄不一、右侧留白）；「新建人物 / 新建音色」改两等分撑满卡片宽
- **中栏清单**：缩略图 92 → 118，网格 `minmax(176px,1fr)`，1600 宽下排 4 列（193 宽），库里有图时一眼能看清画面；`#astGrid` 加 `flex:1` 让清单区吃掉卡片剩余高度
- **右栏详情**：空态从「贴顶一句话」改成两行结构化提示（标题 + 说清楚这里能改什么），整块垂直居中；`.ast-row label` 加 `white-space:nowrap / flex:0 0 auto`，修掉「提示词片段」「默认视图」被压成两行的问题
- **RefMod 区块改两栏**：左边 330 固定宽编译表单（名字 / concept+dtype 一行两列 / 描述 / 挑素材+清空 / 状态 / 编译），右边已编译模块铺成自适应多列（`minmax(268px,1fr)`，1600 宽下 4 列 287）。模块卡片改「名字 + 删除」一行、`concept · 大小 · dtype · 时间` 一行，名字去掉 `.safetensors` 后缀（hover 显示全名）；顶部计数 `已编译模块 3 个` 紧跟标题，不再甩到最右
- 空态统一：RefMod 空态给「还没有编译过模块 + 三步操作提示」，居中虚线框；资产库空态文案同步换成两段式
- 校验：`node --check` 8 块内联 JS `errors=0`；CDP 实测三列等高、`refmodCols=330px 1174px`、列表 4 列；文件保持 CRLF（17281 行）/ 无 BOM
- 未覆盖：没跑真渲染；RefMod 列表的 4 列排布是用前端注入的假数据量的（库里暂无已编译模块）
- 回滚：`web\index.html.bak-20261220-v01517a`（本版改动后的快照；本版为纯前端样式/结构改动，无后端改动）

## 0.15.16 · 2026-12-20

用户判定：数字人这条 5 步流水线跟自己手上的专用口型工具重复，稳定性还不如那边，**整页不要**；只留它独占的一件事 —— 一张图 + 一条外部音频 → 会说话的镜头，挪到 H3 生视频页「二 相关素材」卡里；RefMod 那一套（编译 / 列表 / 删除）整合进资产库。

- **数字人整页下线（入口层面）**：删掉 `#nav-dh` 页签按钮，`setTask()` 里对导航元素改成存在才取（原来对 `nav-dh` 直接取 `classList`，按钮一删就会抛错）、页签存档回读白名单去掉 `dh`。`#pane-dh` 整块代码保留在 DOM 里但已无任何入口可达，后续要连代码一起清再单独做一次（那是一次大改，不适合和本轮混在一起）
- **`app/lipsync.py` 支持任意一张图**：新增 `_source(payload)` 三段取源 —— `image`（本地路径）/ `image_asset`+`image_index`（资产库任意一条的任意一张）/ 都不给才退回老的 `avatar` 形象档主静帧。图就是图，不裁不拆不判视图；`audio_of()` 的 `item` 参数改成可空（任意图没有所属资产，也就没有自带参考音可借）
- **H3 生视频页「二 相关素材」子模式条新增第 6 项「说话镜头」**（排在「故事板」之后），卡头 `.sv-tools` 保持原来三个按钮不动：面板内两行投放口（形象图 / 音频），每行都给「本地文件」和「资产库」两条路（复用 `pickFile` 与 `phPickOpen`），画幅默认「跟图」，右侧实时显示「对齐音频 3.321s → 90 帧」。点「检查」走 `/api/dh/lip/check` 先看帧数、尺寸、冲突；点「出片」走 `/api/dh/lip` 提交，占单任务槽，忙则报当前任务
- `#vidSubSeg` 从 5 项变 6 项后一行放不下（最后一项被 `.seg` 的 nowrap 裁掉）：只对这一条加 `gap:3px / padding:2px / flex-wrap:wrap` + `.seg-item{padding:5px 4px; font-size:11.5px}`，六项回到一行；窄屏兜底换行而不是裁掉
- `setVidSubmode('talk')` 直接返回：说话镜头不走视频页表单链路（它自己提交 `/api/dh/lip`），所以不排舞台预览、不调底座匹配；`video_submode` 在 payload 里把 `talk` 归一成 `standard`，万一在这页点了「开始生成」也不会把未知子模式递给引擎
- 说话镜头原来那个独立弹层（`#shotModalBox`）整段删掉，入口只剩子模式标签；`shotOpen()` 改为切到该标签，`shotPlanPaint()` 负责切回来时把上次读数补上而不重跑接口
- **资产库里加 RefMod 区块**（`#astRefmod`，跨整行）：模块名 / concept / dtype / 描述 + 挑选素材 + 编译，下面直接列已编译模块（名字、concept、大小、dtype、时间、删除）。编译接口仍是 `/api/refmod`，列表 `/api/refmods`，删除 `/api/refmods/{name}`；进资产库页时自动刷一次
- RefMod 的编译表单原来是写死读 `mdlRm*` 那组 id，现在抽成 `REFMOD_FORMS` 两份（模型体检 `mdl` / 资产库 `ast`）+ `refmodForm(key)`，`buildRefMod(form)`、`watchRefmodBuild(form)` 都带表单键，两处共用一套逻辑；`renderRefModItems()` 同时更新两处的「已选 N 个素材」
- 校验：`pytest tests/unit` 全绿；8 块内联 JS 过 `node --check`（`inline blocks=8 errors=0`）；接口实测「普通 jpg + ref.wav」→ `/api/dh/lip/check` 回 `frames=90 / 3.75s / 736×736 / 1:1 / custom_file`，冲突只有 4 条 info（底座默认、w4a8 推断、pika LoRA、pika 6 步曲线）；页面实测页签只剩 `角色替换 / H3生视频 / H3生图片 / 资产库`，子模式条 6 项一行排开且「说话镜头」可点开、面板读数正常，资产库 RefMod 区块正常渲染
- 未覆盖：没跑真渲染（按规矩跑片前先问）。`#pane-dh` 的代码仍在（约 500 行 HTML + 900 行 JS），只是不可达
- 回滚：`web\index.html.bak-20261220-v01516`、`app\lipsync.py.bak-20261220-v01516`

## 0.15.15 · 2026-12-20

- 数字人页三栏改 `320px minmax(0,780px) minmax(380px,1fr)`。原来固定 `300/780/380`，1552 的容器里三栏只占 1488，右边空 64px，看着左沉右空；现在右栏吃掉余量（1600 宽下实算 320/780/424），左右边界都贴到容器，中栏仍封顶 780 不拉宽
- `app/lipsync.py` 的 `build()` 增加 `lora_mode` 透传：接口直调时可以传 `off` 关掉自动挂的 LoRA，做「底座裸跑 + 指定步数/采样器」的对比跑片。页面上不暴露这个字段（取样仍由用户定，工具不替人挑流派）
- 真跑两条验证通路（同一造型档、同一音频 3.28s / 90 帧 / 736×736）：
  - A 默认档（pika 6 步 / lcm / 7 点蒸馏曲线）：48s 出片，采样段 43s
  - B 裸跑档（不挂 LoRA / euler / 25 步）：100s 出片，采样段 ~85s，约 2 倍耗时
  - 两条都 `rc=0`、时长帧数对齐、成片落 `outputs/videos/`
- 结论：链路侧（音频驱动口型、帧数吸附、出片）通了；**口型质量这条没验成** —— 临时联调档的主静帧取自冒烟片，画面是雨夜街景人物背身，没有正脸，6 步与 25 步的差别无从比较。要比口型得换一条有正脸的形象档
- 校验：`compileall` 通过；8 块内联 JS `node --check` 全过；三栏 DOM 实测 `320/780/424`、容器 1552 无横向溢出；两次跑片 `/api/task` 全程 `running` 正常收尾
- 回滚：`app\settings.py.bak-20261220-v01515`、`pyproject.toml.bak-20261220-v01515`、`web\index.html.bak-20261220-v01515`、`app\lipsync.py.bak-20261220-v01514c`、`CHANGELOG.md.bak-20261220-v01514`

## 0.15.14 · 2026-12-20

- **数字人第 3 步「口型合成」按「只吃外部音频」定口径**：工具自己不产音频，拉一条音频进来，用形象档主静帧当首帧、按这条音频对口型出 mp4。原先占位的 `/easy/submit` + `/easy/query` 外部口型服务设计整条删掉，改为走本地引擎的 `--audio`
- 新增 `app/lipsync.py`（领域层）：`frames_for()` 把音频时长**向上**吸到 `17k+5` 帧网格（`FPS=24`，`FRAME_FLOOR=5`，`FRAME_STEP=17`，`FRAME_MAX=515`≈21.46s），只加不减，不切尾字；`audio_of()` 支持三种音源 —— 本地路径 `audio`、资产 id `audio_asset`、形象档自带参考音 `use_ref`；`_avatar()` 取形象档主静帧与档名；`_aspect()` 按静帧实际比例给 1:1 / 9:16 / 16:9
- 请求组装：`first_frame` 与 `ref_image` 都挂主静帧、`audio_mode="custom_file"`、`audio_file` 给音频绝对路径、`seconds=frames/24`。提示词默认一句「`<Picture 1>` 里的人物正面面对镜头说话，口型与音轨逐字对齐…」，可覆盖
- `build()` 会带 `warns`：超过 21.5s 提示分窗跑；帧数比音频多出 0.5s 以上提示尾部静音
- 新增 `app/api/lipsync_api.py` 三条路由：`POST /api/dh/lip/check`（组装 + `runner.prepare` 干跑，回 frames / aspect / effective / conflicts，**不渲染**）、`POST /api/dh/lip`（组装 + `submit_video`，忙则 409）、`GET /api/dh/lip/audio`（带音轨的资产 + 形象档参考音清单）。`app/main.py` 挂上
- 前端第 3 步整块重写：形象档下拉 → 音频条（本地文件 / 资产库二选一，带 `<audio>` 试听）→ 画幅 / 像素档 / 种子 → 提示词 → 计划行 → 「检查参数」「开始口型合成」→ 成片卡。删掉帧率 25/30、背景、人像裁剪、输出命名这些假控件（引擎固定 24fps，输出名由 `launcher.prepare_video` 自动生成）。出片后自动 `done[3]` 并跳到第 4 步
- 左栏步骤③副标题与产物链文案改为「拉一条音频 → 对口型出片」；右栏「接口进度」把配音一项写成 `配音（外部音频）→ 拉到音频即可`
- 产物链与左栏步骤的状态改按「当前选中的形象档」反推：第 3 步能选到某个档就说明它在库里，①形象入档直接算完成、链上显示「档名 / N 帧 · 带参考音」，不会因为本轮没重新入档就一直挂「未入档」。换档下拉带 `onchange`，换完清掉上一次的检查结果
- 顺手修掉一个通用坑：`#dhLipPlan` 这类脚本实时写的一行读数会被全局「长提示折叠成 ⓘ 说明」逻辑吃掉（检查完那行结果整行消失）。把 `dhLipPlan` 加进 `tidyLabels()` 的一行读数白名单，读数固定原样显示
- 校验：`compileall` 三个 py 通过；8 块内联 JS 过 `node --check`；建临时形象档（3.28s 源片、0.5s 间隔、512px）→ 7 帧 + `ref.wav`，`/api/dh/lip/check` 回 `frames=90 / 3.75s / 736×736 / aspect 1:1 / audio_mode=custom_file`，冲突只有 4 条 info（底座默认、w4a8 推断、pika LoRA 自动挂、pika 6 步曲线）；UI 走真接口后计划行显示「帧数 90（3.75s）· 736×736 · 画幅 1:1 · 可提交」
- 未覆盖：没跑真渲染（按规矩跑片前先问）。长音频（>21.5s）分窗对 `--audio` 的切片行为未实测
- 回滚：`app\settings.py.bak-20261220-v01514`、`pyproject.toml.bak-20261220-v01514`、`CHANGELOG.md.bak-20261220-v01514`、`web\index.html.bak-20261220-v01514`、`app\main.py.bak-20261220-v01514`；新增文件直接删 `app\lipsync.py`、`app\api\lipsync_api.py`

## 0.15.13 · 2026-12-20

- **数字人第 1 步「形象入档」后端接通**：`app/avatar.py` + `app/api/avatar_api.py`，三条路由 —— `POST /api/avatar/train`（抽静帧 + 抽参考音 + 登记资产）、`POST /api/avatar/pick`（换主静帧）、`GET /api/avatar/list`（第 3 步下拉用）。全程只用工程已有的 ffmpeg 封装，没有引入新依赖、不加载任何模型
- 抽帧口径：`-ss 起 -t 时长` 输入侧快进，`scale+crop` 按「画幅适配」出方图（默认居中裁成方，另有等比留黑边 / 只缩不裁），再走 `fps=1/间隔`，单次硬上限 240 帧。帧名 `frames/f_001.jpg`，按 1 秒一帧时 60 秒视频是 60 张、约 3 MB
- 参考音：同区间抽 `ref.wav`（16k 单声道 pcm_s16le）。视频没音轨或勾了关就跳过，不报错
- 落盘 `outputs/avatar/<档名>/`：`frames/` + `ref.wav` + `meta.json`（原视频、坐标区间、参数、逐帧时间点、主静帧）。重名重跑先删旧 `frames/` 再抽，避免残留旧帧
- 资产库新增第三类 **`avatar`（形象档）**：帧序列复用 `images`（上限放宽到 240），参考音复用 `audio`，另有 `avatar:{video, dir, pick, params}`。`assets._pick()` 的 audio 分支支持 avatar，所以形象档的 `ref.wav` 能直接当音源喂给口型；`expand_slots` 出图出音都已验过
- 前端第 1 步接真调用：「开始入档」不再 disabled；拖拽/点选都能上传视频（`/api/upload` → `dhOnVideo`），自动填档名与「止」时刻；跑完显示帧网格 + 参考音播放器 + 原视频信息，**点帧设主静帧**（双击放大），成功即 `done[1]` 并跳到第 2 步。原「人脸检测阈值」字段删掉了——工具不猜人脸框，那是后面口型模型的活
- 资产库页支持形象档：清单卡片显示「形象档 · N 帧 · 带参考音」（缩略图取主静帧）、类型筛选多一个「形象档」、详情页是只读的原料视图（原视频/抽帧参数/参考音/帧序列＋逐帧时间点／设为主静帧）。取料弹层也认形象档：选图给主静帧，选音给参考音
- 校验：8 块内联 JS 过 `node --check`；`pytest tests/unit` 全绿；真视频联调（3.28s 片、0.5s 间隔、512px）→ 6 帧 + ref.wav，`avatar:` 资产落库，主静帧切换写回成功；资产库详情渲染 6 帧、类型筛选 4 项、第 3 步下拉列出形象档
- 未接：第 2 步配音（`/v1/invoke`）、第 3 步口型（`/easy/submit` + `/easy/query`）。第 4/5 步等成片出来再说
- 回滚：`app\settings.py.bak-20261220-v01513`、`pyproject.toml.bak-*`、`CHANGELOG.md.bak-*`、`web\index.html.bak-*`、`app\assets.py.bak-*`、`app\main.py.bak-*`

## 0.15.12 · 2026-12-20

- 新增第 5 个页签**数字人**（排在资产库之前，资产库仍是最后一个）：左栏竖排五步「形象入档 → 配音合成 → 口型合成 → 超分增强 → 成片导出」，点任一步中栏切到对应面板；右栏是产物链（随 `DH.done` 推进）+ 服务日志 + 要接的四个接口清单
- 页面排版按预览稿落地：`300px / 780px / 380px` 三栏（中栏封顶 780，避免输入框被拉成一整屏宽），步骤用 `.dh-step` 的「当前 / 完成 / 待开始」三态，产物链 `.dh-ci` 的 `ok / run / wait` 三态都由 `DH.stage` 与 `DH.done` 推出来，不另存状态
- **本版只落界面与流程状态，四个后端口一个都没接**：`POST /avatar/train`（入档）、`POST /v1/invoke`（音色克隆）、`POST /easy/submit` + `GET /easy/query`（口型合成）。每个阶段的按钮都是 `disabled`，按钮下方一条黄框写明缺哪个口，避免看着像能用
- 配音素材与两个音色下拉直接读资产库的 `voice` 资产（`AST.items` 过滤 `kind==='voice' && audio.path`）：现在库里没有音色，所以显示空态。以后接 TTS 时不用再造一套音色目录，资产库就是音色的唯一来源
- 页签隔离沿用资产库那套：`setTask()` 的页签循环加 `dh`、该页加 `dh-mode`（把共用的 `.p-mid` / `.p-tail` 藏掉、`#vidProPane` 单列化）、不挂舞台不跑预览、`saveLastSession` / `snapshotNow` 跳过 dh、右下角「开始生成」在 dh 页隐藏
- 校验：8 块内联 JS 过 `node --check`；CDP 真页 —— `?p=dh` 直进后 `nav-dh` 高亮、`pane-dh` 显示、`pane-assets` 隐藏、`vidRootBtn` 隐藏、三栏实算 `300px 780px 380px`、5 个步骤节点、默认只显示 stage 1、产物链 5 项；`dhSetStage(3)` 后可见面板只剩 stage 3、当前步骤 em 转「当前」、产物链 `run` 落在第 3 项；`setTask('assets')` → `setTask('video')` 往返后 `dh-mode` 摘掉、`pane-video` 正常
- 未覆盖：四个后端口的任何真实调用（本版不接）；形象档 `avatar:` 资产类型尚未加入 `assets.KINDS`（决定接入方式后再加）
- 回滚：`app\settings.py.bak-20261220-v01512`、`pyproject.toml.bak-20261220-v01512`、`CHANGELOG.md.bak-20261220-v01512`、`web\index.html.bak-20261220-v01512`

## 0.15.11 · 2026-12-20

- 新增第 4 个页签**资产库**：人物（`char:`）与音色（`voice:`）两类实体入档，一条资产可以挂多张参考图，每张图标一个视图（单视/双视/三视/多视），以及默认视图、提示词片段、标签、备注。左中右三栏（检索+筛选 / 卡片网格 / 详情），缩略图 92px、点一下看大图、双击开灯箱（Esc 关），`?p=assets&ast=char:xxx` 可直链到某条。页签顺序按用户要求排在最后
- 资产库是**引用语义**，不是拷贝：槽位里只记 `{ref, index}` 加一份路径快照，提交/预览时按引用现查资产当前的图。资产换图后，已排好的镜头下次跑片自动跟上；资产被删则退回快照路径，老镜头不会凭空失效
- 三个生成页签都能从资产库取料：角色替换页给「用资产库角色图」（直接设为 Picture 1）与「追加资产图」（Picture 2..9）；H3生视频多参页给「从资产库选图」「选音色」（落进 9 图 / 3 视 / 3 音槽位）；H3生图片页给「从资产库选图」（落进 9 个参考图槽）。选材弹层挂 `body` 上，任何页签都能唤起，空格子状态直接给「去资产库新建」入口
- 后端新增 `app/assets.py`（读写/upsert/删除/引用展开/input 目录枚举）与 6 条路由：`GET|PUT /api/assets`、`POST /api/assets/item`、`POST /api/assets/item/delete`、`POST /api/assets/resolve`、`GET /api/assets/files`。数据落 `data/assets.json`，路径统一走 `paths` 的 token 口径（`<IN>/xxx.png`），搬家不坏
- `app/api/jobs.py` 的 `_flatten()` 出口加一层 `_resolve_refs()`：`ref_image` / `role_image` / `first_frame` / `last_frame` / `audio_file` 与 `ref_items` / `ref_images` / `extra_ref_images` 里的 `{ref,...}` 一律换成真路径；**纯字符串原样保留**（包括空串），行为与以前逐字节一致。`assets.ref_file(ref, index)` 决定取图还是取音（音色取 `audio`，人物取 `images[index]`）
- 视图（单/双/三/多）只是**图上的标签**，工具不裁不拆：一张图就是一个槽位，双视三视由用户自己准备成品图，页面上的视图下拉仍可覆盖标签
- 停服前先查 `/api/task` 的 `running`，走 `tools\start-tela.ps1` / `stop-tela.ps1`，不裸 `Stop-Process`
- 校验：8 块内联 JS 全过 `node --check`；`py_compile` 通过；`_flatten` 单测三态（有效引用→展开、纯字符串→原样、资产不存在→丢格）；CDP 真实点击三页签入口各一次 —— 生视频多参落 `slot 0 / ref char:dama / index 0`、缩略图进 DOM、弹层自动关；音色弹层无资产时给空态与建仓入口；角色替换落 Picture 1 与 Picture 2；生图片落 `ref char:dama`；换图联动实测：把 `char:dama` 的图改成另一张后 `phAssetsLoad(true)` → 槽位路径与 payload 同刻切到新图，改回后复原
- 未覆盖：真片跑一轮带引用的渲染（只验到 CLI 与 payload 形状）；音色资产的实机落位（库里暂无音色样本）
- 回滚：`app\settings.py.bak-20261220-v01511`、`pyproject.toml.bak-20261220-v01511`、`CHANGELOG.md.bak-20261220-v01511`、`web\index.html.bak-20261220-v01511`、`app\api\jobs.py.bak-20261220-v01511`、`app\assets.py.bak-20261220-v01511`

## 0.15.10 · 2026-12-20

- 模型体检补回「全选 / 全不选」功能包按钮。`toggleAllPkgs()` / `syncPkgAllBtn()` 两个函数和对应的 `mgrPkgAllBtn` 读取从 0.14.90 初始提交起就在仓里，但按钮节点从来没进过 DOM，于是 `syncPkgAllBtn()` 靠 `if (!btn) return` 空转、`toggleAllPkgs()` 全仓零调用 —— 6 个功能包只能一个个点。现在在表格上方右侧补一个 `.mm3-pkbar` 行放按钮，`mmPaintPacks()` 末尾调 `syncPkgAllBtn()`，勾选一变文案就跟着翻（勾齐显示「全不选」，否则「全选」）；顺带去掉 `toggleAllPkgs()` 里 `['swap','image','video']` 那个假兜底（列表为空时不再凭空写进三个不存在的包），空列表时按钮置灰
- 修一处**测试陈旧**导致的假红：`smoke_baseline.py` 的 S40 断言 `GET /api/env/plan` 已退役（404），但 0.15.x 的「环境体检」把它重新做成了在役接口。S40 改为核对在役形状（`ok:true` + `items[]` 每项带 `code` / `level`），`POST /api/env/ffmpeg` 仍断言 404、模型重扫的 405/404 与 `/api/fix-all-env` 的 `still_todo` 形状都不动
- `media._run()` 固定 `encoding="utf-8", errors="replace"`：ffmpeg / ffprobe 的 stderr 里会带非本地编码的字（文件名、字体名），在非 UTF-8 locale 的机器上原来会直接抛 `UnicodeDecodeError`，把「探测失败」变成「500」
- `media.extract_last_frame()` 输出名加同秒去重：同一秒对同一源抽两次帧，原来后一张直接盖掉前一张
- `runtime.cancel()` 与 `_run()` 对 `self._proc` 的读写收进同一把锁；终态推送（`_emit`）前比对 `started_at`，`on_done` 回调期间若有新任务起飞，不会把新任务的空态当成上一轮结果推给页面
- 校验：`py_compile` 三个文件通过；`pytest tests/unit` 413 全绿；S40 单跑 PASS；只读冒烟 **62 passed / 0 failed / 8 skipped**（原 61 / 1 / 8）；7 块内联 JS 过 `node --check`；headless Edge 打真页验按钮 —— 6 个功能包，初始勾 1 个，点一下变 6 个且文案转「全不选」，再点回 1 个且文案回「全选」，手动勾单个包文案同步；按钮 47×27px，右缘贴表头右边界、间距 7px
- 未覆盖：`--writes` 侧冒烟（会真提交任务吃显存）、UI 全量点击矩阵
- 回滚：`web/index.html.bak-20261220-auditfix`（改前）、`app/media.py.bak-20261220-auditfix`、`app/runtime.py.bak-20261220-auditfix`、`tests/smoke/smoke_baseline.py.bak-20261220-auditfix`、`app/settings.py.bak-20261220-v01510`、`pyproject.toml.bak-20261220-v01510`、`CHANGELOG.md.bak-20261220-v01510`、`web/index.html.bak-20261220-v01510`

## 0.15.9 · 2026-12-19

- 把 0.15.8 留下的两件事一次做完：`--slg` 的失效边界、以及「显式 CFG 但缺负向」不只在面板提示、后端也要拦一道
- `--slg` 的真因不是「lcm 特有」，是 sigma 窗口。`guidance.h` 里 `slg_start` / `slg_end` 默认 `0.01` / `0.15`，映射成 sigma ∈ [0.85, 0.99]；6 步采样的节点全在这个窗口外，所以等于没开。实测：euler + cfg 5.0 + 负向 + 25 步，加 `--slg 12:scale=1.0` 与不加差到 PSNR y 14.53 dB；同样条件压到 6 步则是 `inf`（逐位相同）。lcm 只有 6 步，所以「lcm 无效」其实是「步数太少」，与是否 lcm 无关
- 顺带确认 slg 不吃负向：6 步下 euler + cfg 5.0 带负向与不带负向，加 slg 后都是 `inf` —— 零变化来自窗口，不是 cfg
- 面板 slg 提示改为 `只认整数 0..49；需 CFG>1；默认窗口 σ0.85–0.99，步数少就不生效`，把「lcm 无效」这个以偏概全的说法换掉
- 后端加一条 `W_CFG_NO_NEG`：`plan.normalize_video()` 里当 CFG ≠ 1 且负向提示词为空时给出警告「引擎会把 CFG 压回 1.0，guidance / slg 都不会生效」。这样即使用户不看提示行、直接点生成，预览区也会明确拦一句
- 校验：`/api/preview-cmd` 干跑三态 —— cfg 5 无负向 → 命中 `W_CFG_NO_NEG`；cfg 5 有负向 → 不命中；cfg 1.0 无负向 → 不命中；`pytest tests/unit` 全绿
- 回滚：`web/index.html.bak-20261219-v0159`、`app/settings.py.bak-20261219-v0159`、`pyproject.toml.bak-20261219-v0159`、`CHANGELOG.md.bak-20261219-v0159`、`app/jobkit/plan.py.bak-20261219-v0159`

## 0.15.8 · 2026-12-19

- **推翻 0.15.6 / 0.15.7 的一条错误结论**。那两版面板写着「apg / zero-star / tcfg / norm=<f> 在本模型上实测零像素变化」，并据此暗示这些模式等于没用。真片复跑证明这条不成立：`--guidance apg` 与 linear 在同等条件下差到 PSNR y=12.09 dB，是明确生效的
- 错误的来源：那轮复核的对照片没给 `--prompt-neg`。引擎侧 `h3/pack.cpp` 的 `set_cfg_fields()` 只在 `cfg_scale > 1.0f && !prompt_neg.states.empty()` 时才把 `cfg_scale` 写进 request；负向为空时 cfg 停在 1.0，`has_cfg()` 为假，`dit_sampler.cpp` 里 `if (request.guidance.needs_cfg())` 整段被跳过 —— 于是 apg / tcfg / norm 全部静默变成空操作，看起来就是「零像素变化」
- 三组对照（euler / cfg 5.0 / 6 步 / 22 帧 / 512×288 / seed 1）：apg 带负向 vs 不带 → PSNR y 24.82 dB；apg+负向 vs linear+负向 → 12.09 dB；说明 cfg 是否真启用、以及 apg 与 linear 的差异都是实的
- 面板提示改成 `apg/zero-star/tcfg/norm=<f> 需 CFG>1 且填负向，否则 CFG 被忽略；裸写 norm 被拒`，并给 `syncGuideHints()` 加第二条黄字条件：CFG>1 但负向为空时补「← 未填负向，CFG 被忽略」；负向输入框 `oninput` 一并挂钩
- 顺带修掉一个误报：`linear` / `off` 本来不吃 CFG，0.15.6 之后只要填了值、CFG≤1 就变黄喊「不生效」，等于长期喊狼来了。`syncGuideHints()` 现在先判断该值是否真的需要 CFG，`linear` 与空值一律灰字
- 校验：四态 headless 实测 —— cfg5+apg+无负向 → `rgb(251,191,36)` 带「未填负向」；cfg5+apg+有负向 → `rgb(122,130,142)` 无尾注；cfg1+apg → 黄字带「CFG 1.0」；cfg1+linear → 灰字无尾注；高度均 37px（两行未折叠）；`pytest tests/unit` 全绿
- 引擎侧遗留（未改：引擎不是本仓代码）：显式 `--cfg > 1` 但缺 `--prompt-neg` 时，引擎静默忽略 CFG、不报错也不告警（`options.cpp` 有 `has_explicit_cfg` 标志却未用于校验）。合理修法是校验期直接报错或至少告警，待定是否对外提
- 回滚：`web/index.html.bak-20261219-v0158`、`app/settings.py.bak-20261219-v0158`、`pyproject.toml.bak-20261219-v0158`、`CHANGELOG.md.bak-20261219-v0158`

## 0.15.7 · 2026-12-19

- 拿 `tela render --help` 的官方语法回校 0.15.6 写的提示，发现 `--guidance` 的 `norm` 在引擎里是 `norm=<f>` 这种带值写法、不是独立阶段：真片复核时写的「norm 实测零像素变化」会把人在裸写 `norm` 的路上带歪，而裸写根本到不了渲染
- 解析层对照确认：`--guidance norm` 报 `guidance=norm: unknown stage 'norm'`（exit 1，未进模型加载）；`--guidance norm=1.2` 解析通过、继续走模型解析；`--slg 0-3` 报 `slg=0-3: '0-3' is not a whole number`
- 两条提示按实测口径重写并压到两行内（原来加完「裸写会被拒」会溢出、把动态尾注挤出可视区）：guidance 改 `apg / zero-star / tcfg / norm=<f> 实测零变化；裸写 norm 被拒；非 linear 需 CFG>1（与分窗 1.0 互斥）`，slg 改 `只认整数 0..49；0-3 会被拒；需 CFG>1（lcm 无效）`；尾注从「← 当前 CFG x.x 不生效」压成「← CFG x.x，不生效」
- 同轮核对 `--dial` 与 `--controlnet` 的官方语法：`--dial <name|path>[:strength[:hold]]`（可重复、裸名先搜 `dials/` 再 `loras/dials/`、`:hold` 是正交化其它 dial、`--dial none` 清空）、`--controlnet <file>[:strength[:start[:end]]]` 配 `--control <image|video>` —— 与面板占位一致，占位不动
- 校验：headless Edge 打真页，CFG 1.0 时两条提示均两行、`rgb(251,191,36)`、尾注完整可见；CFG 5.0 时回落 `rgb(122,130,142)`；`display:flow-root` 未被折叠；`pytest tests/unit` 全绿
- 仍旧验证不了的：`--controlnet` 与 `--dial` 的「挂上料之后是否真的改变画面」——本机 `models\model_patches\` 只有 `put_model_patches_here` 占位（0.00 MB），`models\dials` 与 `models\loras\dials` 均不存在，缺料无解
- 回滚：`web/index.html.bak-20261219-v0157`、`app/settings.py.bak-20261219-v0157`、`pyproject.toml.bak-20261219-v0157`、`CHANGELOG.md.bak-20261219-v0157`

## 0.15.6 · 2026-12-19

- 把七项整片级能力的真片复核结论写回面板，避免「填了看着生效、其实没动」：`--guidance` 的占位提示改成 `linear（默认）或 off`，并写明 apg / zero-star / tcfg / norm 在本模型上实测零像素变化、非 linear 需 CFG 大于 1.0 且与分窗的 1.0 互斥；`--slg` 写明只认整数块号 0..49（`0-3` 会被引擎拒）、lcm 采样器下实测无效
- 这两处的提示行跟着 CFG 走：填了值但 CFG 压在 1.0（含分窗被强制压回 1.0）时变黄字并在末尾补「当前 CFG 1.0 不生效」，CFG 抬起来自动复原灰字
- 这两项原来和三列挤在同一行（每格约 120px），提示被折成三四行还越界；改为独占整行，提示一行读完
- `--from` 加扩展名拦截：只放 `mp4` / `json` / `safetensors` / `png`，其它文件在选完当场提示「`--from` 只认本工具产出的 mp4 或 sidecar 的 .json」并清掉选择，不再等提交后吃引擎的「找不到内嵌元数据」；选上之后提示行改写成「已选 xxx；自带 LoRA 与面板重复会自动跳过」
- `--controlnet` 占位从整句说明改成 `补丁名:0.8:0:1`（原串在 186px 输入框里显示不全），搜索目录与写法移进提示行；`--dial` 补一行说明：裸名只在 `models/dials` 或 `models/loras/dials` 里找，都没有就填绝对路径
- 修提示行被「说明折叠」吞掉：`vidGuidanceHint` / `vidSlgHint` / `vidFromHint` / `vidControlHint` / `vidDialNote` 一并进白名单常显（`vidFromHint` 所在格改为跨三列，原来只有 120px 宽）
- 校验：headless Edge 打真页验收 —— CFG 1.0 时两条提示 `rgb(251,191,36)` 带「不生效」尾注、CFG 5.0 时回落 `rgb(122,130,142)` 且尾注消失；`--from` / `--controlnet` / `--dial` 三处提示可见且 `display:flow-root`（未被折叠）；`pytest tests/unit` 全绿
- 回滚：`web/index.html.bak-20261219-panel`（本轮改动前）、`web/index.html.bak-20261219-v0156`、`app/settings.py.bak-20261219-v0156`、`pyproject.toml.bak-20261219-v0156`、`CHANGELOG.md.bak-20261219-v0156`

## 0.15.5 · 2026-12-19

- 模型清单的默认精度档改为「按本机已装权重推断」：数已装项落在哪一档，多的那档胜出，同票才按选项顺序。原来无条件取选项列表第一项，cc 支持的机器选项是 `int4, int8`，于是 int8 全栈的机器被判成 int4 档
- 「缺多少」改成只算当前档真正要用到的：核心件 + 六个功能包里缺的那几项；整张清单的旧口径另存为 `missing_all_count` / `missing_all_gb`，两个数分开给
- 影响：本机从「int4 档缺 14 项 157.3 GB」变成「int8 档缺 2 项 10.3 GB」。前者把 nvfp4 全栈、int4 的 FL2VA、viggle 等别档条目都算了进去，看上去像整机缺料
- 现状仍有两个真缺口（可下载，非误判）：`lora_lightx2v_fl2va_8step`（1.96 GB，文生视频包需要它才点亮）、`upscaler_seedvr2_7b_sharp`（8.33 GB，超分 7B 包需要）
- 校验：新增 `tests/unit/test_catalog_precision.py` 七项（多数胜出、无已装项回落第一项、同票按选项顺序、忽略不在选项里的精度、三档 video 包 id 正确、known 空时包不 ready、全装才 ready）；`pytest tests/unit` 全绿；探针在同一份模型目录上输出 `options=['int4','int8'] chosen=int8 missing=2/10.3GB all=14/157.3GB`
- 回滚：`app/modelcatalog.py.bak-20261219-prec`、`app/settings.py.bak-20261219-v0155`、`pyproject.toml.bak-20261219-v0155`、`web/index.html.bak-20261219-v0155`、`CHANGELOG.md.bak-20261219-v0155`

## 0.15.4 · 2026-12-19

- 启动脚本改为「每一步都落盘」：`tools/start-tela.ps1` 全程写 `logs/start.log`（进入、解释器、端口、发起命令、结果、失败原因）。被隐藏窗口、计划任务或别的地方调起时，出问题不再只剩「没有 python、没有日志」这一个现象
- 修两处静默失败：取配置端口改成 `try/catch` + 输出非数字时回落默认值（原来 `[int](& $py -c …)` 抛异常会中止整个脚本）；`Start-Process` 也加了兜底，重定向目标被上一轮残留进程占住时给出明确原因而不是直接死掉
- 「已在运行」不再只看端口：先请求 `/api/status` 确认响应里带 `version`，端口被别的程序占着时报占用进程并退出 1，不再误报启动成功、也不再打开别人的页面
- 视频页补「续接帧数核算」实时提示（`vidExtendCalc`）：锚帧吃的是整段总帧数，锚帧 ≥ 总帧数时红字写明「跑不动」并给出合法帧数建议（锚帧 + 51 吸到 17k+5），不足 22 帧时黄字写「偏紧」，正常时灰字写「锚帧 + 生成 = 整段」。判定口径与后端 `E_EXTEND_FRAMES` / `W_EXTEND_TIGHT` 一致
- 修这条提示被「说明折叠」吞掉的问题：皮肤会把 `.card` 里超过 30 字的 `.sub` 统一折成 ⓘ 按钮，实时读数类节点本有白名单（`GeoInfo$|SecGrid$|SecInfo$|SizePill$` 与几个固定 id），把 `vidExtendCalc` 加进白名单后常显
- 结论：启动失败从此有痕可查；续接「帧数填错跑不动」在点提交前就能看见，不用等引擎退出码 1
- 校验：脚本语法解析 706 token 无错、UTF-8 BOM；三种调用方式实测 —— 已在运行（报 PID 与版本，退出 0）、停服后前台拉起（PID 9120，约 1 秒就绪）、停服后隐藏窗口拉起（PID 10328，2 秒就绪，`logs/start.log` 四行留痕）；前端用 headless Edge 走 `http://127.0.0.1:17861/` 实测三态：1.62 秒/锚 39 显示红字「需 ≥ 3.75 秒（90 帧）」、2.67 秒显示黄字「偏紧：只剩 17 帧」、5 秒显示灰字「锚帧 39 + 生成 85 帧 = 整段 124 帧」；离线断言 8 组通过；单测全绿
- 已知边界：提示里的建议时长按「锚帧 + 51 帧」算，分窗（`--window-frames`）大于 51 时后端建议会更长，前端未读窗口值
- 回滚：`tools/start-tela.ps1.bak-20261219-startlog`、`app/settings.py.bak-20261219-v0154`、`pyproject.toml.bak-20261219-v0154`、`web/index.html.bak-20261219-v0154`、`CHANGELOG.md.bak-20261219-v0154` 覆盖回去

## 0.15.3 · 2026-12-19

- 修整片级能力的静默失效：`plan.normalize_video()` 组 `effective` 时漏了七项透传，`uiadapter` 把 `dub` / `extends` / `latent_upscaler` / `controlnet`+`control` / `guidance`+`slg` / `dials` / `metadata` / `render_spec_from` 放进了请求，`flags.emit()` 读的却是 `effective` —— 页面上能点、值也有，命令里一个参数都不出现。现在这十项在 `effective` 里逐项落地，`build_argv` 能看到
- 修「只配音」必然提交失败：`uiadapter` 的说明性话术（「只配音会锁住源片画面」「续接与首帧互斥」等 8 条）和真正的素材范围错误混在同一列 `_asset_notes`，被 `plan` 一律判成 `E_ASSET_SCOPE(error)`。新增 `_asset_infos` 走 `I_ASSET_NOTE(info)`，`preflight=block_only` 下不再把 dub 挡在门外
- 新增续接帧数校验：`--extend` 的锚帧吃的是目标总帧数。锚帧 ≥ 整段帧数时报 `E_EXTEND_FRAMES(error)` 并给出可用时长建议（锚帧 + 至少一拍，吸到 17k+5）；只剩不足一拍新生成时报 `W_EXTEND_TIGHT(warn)`。真片上锚帧吃满会以 `tela: pack: --extend clips cover 100% of target video leaving zero generated frames` 退出（码 1）
- 结论：七项能力从「参数层写了、命令里没有」变成真下发；dub / extend / latent 超分 / 分窗组合都已在 0.5.25 真片冒烟（产物在 `outputs\smoke-1219\`）
- 校验：单测 407 项全绿（新增 `tests/unit/test_extend_frames.py` 5 项、`tests/unit/test_caps_pass_through.py` 4 项）；重启后 `/api/preview-cmd` 三组干跑：dub 无 error 且带 `--dub`（且不发 `--size` / `--frames` / `--crf`）、短时长 + 续接被 `E_EXTEND_FRAMES` 挡住并给出 3.75 秒建议、3.75 秒 + 续接放行并带 `--extend` 与 `--metadata`；超分页 engine 档探针确认 `--latent-upscaler` 下发
- 已知边界：视频页没有 latent 超分入口（只在超分页 engine 档，走 `/api/upscale`）；`--latent-upscaler` 与像素域 `--upscaler` 同发时引擎按谁优先未实测
- 回滚：`app/jobkit/plan.py.bak-20261219-extendframes`、`app/settings.py.bak-20261219-v0153`、`pyproject.toml.bak-20261219-v0153`、`web/index.html.bak-20261219-v0153`、`CHANGELOG.md.bak-20261219-v0153` 覆盖回去（`uiadapter.py` 未留 `.bak`，改动是把 8 处 `asset_notes.append` 换成 `asset_infos.append` 并加一行定义/一行透传）

## 0.15.2 · 2026-12-19

- 引擎升到 0.5.25（cu134）：本版修掉 Spark + Spectral 分块音频嗡声与分块 attention 统计的计数错误，加了一组静态/运行时/CPU 快路径守卫，并让模型目录能只读解析 HuggingFace Hub 缓存。本应用固定显式下发 `--steps` / `--sampler` / `--spark` / `--lora` / `--checkpoint`，`presets\default.txt` 不会被自动套用，命令行为与 0.5.24 一致
- 修「一键更新」的陈旧状态误报：`app/updater.py` 的 `status()` 不再用「记录版本 ≠ 当前版本」判是否待重启，改为按进程启动时刻（`BOOT_TS`）比较记录里的 `applied_at` —— 换机器拷过来的 `data\update_state.json` 属于历史记录，不会再让设置页永久显示「已更新到 v0.14.84，重启服务后生效（备份在 F:\…）」
- 结论：一键更新只在「本次进程内确实写过盘」时才提示重启；历史记录仍可从 `/api/update/status` 的 `record` 读到，不丢信息
- 校验：`tela.exe --version` = `sfumato tela 0.5.25 (abi v5)`；`doctor --json` 报 `abi_version=5`、`cuda_toolkit=13.4`、`l2_hints=true`、`gpu.cc=89`、`vram_free_mb≈31383`；`/api/status` 的 `doctor.tela_version` 自动读成 `0.5.25`；单测全绿
- 已知边界：一键更新只覆盖 `app` / `web` / `tools` / `docs` / `tests` / `.github` 与根级文档脚本，`engine\` 不在范围内，引擎升级要单独换二进制
- 回滚：`app/updater.py.bak-20261219-restartstale`、`tests/unit/test_updater.py.bak-20261219-restartstale`、`app/settings.py.bak-20261219-v0152`、`pyproject.toml.bak-20261219-v0152`、`web/index.html.bak-20261219-v0152` 覆盖回去；引擎回滚见 `engine\_backup_0.5.25`

## 0.15.1 · 2026-12-19

- 打包口径改为「单包」：`tools/build-portable.ps1` 新增 `-WithEngine`，把 `engine\` 的跑片必需件（`tela.exe`、`tela.dll`、`av*.dll`、`cublasLt64_13.dll`、`cudart64_13.dll`、`ffmpeg.exe`、`ffprobe.exe`、`assets\`、`presets\`）打进 `engine\`，跳过 `_backup_*`；随包附 `engine\LICENSE-tela.txt`（源文件 `docs/licenses/tela-BUSL-1.1.txt`）。不带开关仍出轻包，两种形态同一脚本
- 新增「环境体检」：`GET /api/env/plan` 返回逐项清单（驱动 / 引擎 / ffmpeg / cublas / VC++ 运行库 / 权重），每项写清缺什么、怎么补、能不能自动补；顶栏加入口，第一次启动且有 error 项时自动弹一次（`localStorage` 记一次，不重复打扰）
- `app/envfix.py` 新增两项体检：驱动版本（`nvidia-smi` 读 `driver_version`，低于 580 判 error，引擎是 CUDA 13.4 构建）与 VC++ 运行库（`System32` 里查 `msvcp140.dll` / `vcruntime140.dll` / `vcruntime140_1.dll`）；`E_ENGINE` 的指引补上版本要求与下载页
- cublas 从「只提示」升级为「能自动补」：新增 `find_cublas()` / `copy_cublas()`，扫 `runtime\python\...\torch\lib`、`.venv\...\torch\lib`、`CUDA_PATH` 与 CUDA Toolkit 目录，找到就把 `cublasLt64_*` / `cublas64_*` 拷进引擎目录；`/api/fix-all-env` 一并执行
- 新增 `POST /api/env/set-ffmpeg`（把已有实现接上路由）
- 文档：重写包内 `使用说明.txt`（四步 + 包外三样 + 许可，引擎步骤按是否带引擎切换）；README 增「第一次用」四步与前置条件改口径；新增 `docs/first-run.md`（含故障对照表）；`THIRD-PARTY.md` §1/§3 改成双形态口径（单包随包分发引擎与 ffmpeg 的许可义务写清）
- 结论：单包解压即用（引擎、ffmpeg、cublas 齐），只剩权重要在界面里下；模型 90 GB 永不进包
- 测试：内联脚本 `node --check` 9 块 0 失败；`envfix.plan()` 在本机实跑为 5 项全 OK；打包器 dry-run 见 `_dist`
- 分发补一条：发布资产除单包外，同时放 8 个 81 MB 分卷（`PigHoush-Tela-Win-0.15.1-full.zip.001`~`.008`）与 `merge-and-unzip.bat`，脚本负责合并 → SHA256 校验 → 解压。实测本机到 GitHub 单连接只有 45~55 KB/s，8 路并发聚合约 590 KB/s（648 MB 用 19 分钟传完）；合并后得到的 zip 哈希与单包一致（`e7f6d569…`）

## 0.15.0 · 2026-12-18

- 新增 `tools/mcp_server.py`：stdio MCP 服务（纯标准库，20 个工具），覆盖状态/体检/设置读写/参数档/分窗/命令预览/三页签提交/队列控制/等待/历史/画廊/提示词/拉起服务；所有动作打本机 `/api/...`，不另存状态；`--print-config` 直接打印客户端配置片段
- 新增 `app/api/mcp_api.py` 与 `GET /api/mcp/config`：设置页「AI 控制（MCP）」给一个「复制 MCP 配置」按钮，配置里的解释器与脚本路径按当前进程实时取
- 更新器新增 `inspect_local()` / `install_local()`：同目录 `SHA256.txt` 有则逐包比对（没有则只比版本），版本老于本地必须显式强制；写入前备份、失败按备份回滚；记录里写 `source=local` 与包名
- 新增 `POST /api/update/pick-local`、`/api/update/inspect-local`、`/api/update/install-local`；设置页「版本与更新」加「从本地包安装」，流程为选包 → 预检（版本/校验/文件数）→ 二次确认 → 写入并提示重启
- 结论：MCP 与界面共用同一条 API，不存在第二份真相；离线更新不引入签名密钥，校验依赖发布资产里的 `SHA256.txt` 与 HTTPS 获取渠道
- 测试：`tests/unit/test_updater.py` 增 5 项（预检版本与校验、清单被改、老版本标记、真实写入与备份、老包拒装）；前端内联脚本过 `node --check`

## 0.14.99 · 2026-12-18

- `tools/start-tela.ps1` 解释器二选一：先找 `.venv\Scripts\python.exe`（开发机），没有就退到 `runtime\python\python.exe`（便携包）；两处都没有才报错，并把两条路一起写出来
- 同一处加启动前自检：缺 `engine\tela.exe` 时提示去引擎 release 自取并说明放哪几个文件；`models_dir` 不存在或为空时提示去设置页指路径。两条都只提示、不拦启动——界面能开、路径能在界面里改，先让人看见缺什么
- 新增 `tools/build-portable.ps1`：读 `pyproject.toml` 的版本，按 `.venv` 的解释器版本下官方 embeddable 包（缓存到 `_dist\.cache`），解压后写 `python313._pth`（含 `Lib\site-packages` 与 `..\..` 包根，开 `import site`），复制 site-packages 与代码，生成 `使用说明.txt`，用 `tar.exe -a` 打 zip；自检不过直接 fail
- 新增 `tools/portable-使用说明.txt`：首次启动的四步（双击 / 放引擎 / 指模型 / 停止）、包里有什么与不含什么、首次启动会生成哪些目录、许可口径
- 结论：产物 `_dist\PigHoush-Tela-Win-<版本>-full.zip` 约 20.6 MB、1789 个文件，解压到不同路径深度的目录实测能起服务，`/api/status` 版本与包一致；包内无 `engine\`、`models\`、`data\`、`logs\`
- 同一脚本顺手出 `PigHoush-Tela-<版本>-update.zip`（只装代码与说明，不含 `runtime\`，1.7 MB / 135 条目）与 `SHA256.txt`：full 给换机器的人，update 给已有安装升版本的人，两者不混用
- 未做：update 包与 `update.json` 清单；应用内更新仍按 main 分支快照，未改认 release 资产
- 依据：不含引擎按 `THIRD-PARTY.md` §1（BUSL-1.1，分发不打包），不含模型与 ffmpeg 同文件 §2–§3

## 0.14.98 · 2026-12-18

- 接入引擎 0.5.24 的两项输出与加速入口：`--step-cache liteca`（≥10 步确定性 ODE 采样提速 1.7–1.8 倍）与 `--video-codec` / `--video-preset`（libx264 / h264_nvenc / auto，NVENC 档 p1–p7）。`plan.py` 的 `STEP_CACHES` 增 `liteca`，`effective` 增 `video_codec` / `video_preset`，`build_argv` 在 `--crf` / `--pix-fmt` 之后按白名单下发
- 编码器口径：白名单 `""/auto/libx264/h264_nvenc`，认不出的值回落 libx264 并给 `W_VIDEO_CODEC`；`--video-preset` 只认 p1–p7，且只在明确 `h264_nvenc` 时下发（`auto` 可能回落到 libx264，NVENC 档传过去是非法预设），其余给 `I_VIDEO_PRESET_IDLE` / `W_VIDEO_PRESET`。面板给了值就显式下发（含 libx264），面板选择压过 `$TELA_VIDEO_CODEC`，无键时仍走引擎默认
- liteca 口径：`I_STEP_CACHE_LITECA_SAMPLER`（非确定性采样器会被引擎静默跳过）、`I_STEP_CACHE_LITECA_STEPS`（真实步数 <10；手填 `--knots` 时按点数 − 1 算，不再拿 `--steps` 的值顶替）、`I_STEP_CACHE_WINDOW_AUTO`（自动分窗只在 >241 帧的长片提示，短片不刷噪声）
- 视频页：编码画质折叠区在 `--pix-fmt` 后加「视频编码器」与「NVENC 预设」两个下拉，步间缓存下拉插入 `liteca`；`pvOutputFields()`、参数档回落、快照保存、从成片读回参数四处接线；CRF 标签补注「h264_nvenc 下引擎当 -cq 用」
- 页面联动：预设跟编码器走（`syncVideoPresetEnabled()`，libx264 / auto 下整格置灰并写明原因）；liteca 跟步数 / 曲线点数 / 采样器 / 蒸馏链路走（`syncLitecaOption()`，不满足则选项置灰并追加原因，已选中的自动退回「关闭」）。两者都挂在 `updateCli()` 与 `enforceManualFoolproofing()` 末尾统一落，避免被 `lockSelectValues()` 的整批重设冲掉
- 默认编码器从 libx264 改为 auto（有卡走显卡、无卡回落）；要逐帧可复现的 A/B 实验仍选 libx264
- 结论：新旧树 13 组配置剥离新 flag 后 argv 与 effective 13/13 一致；边界 14 组（大小写与空格归一、拼错回落、预设写数字被清空、两键缺失不崩）；单测 384 项全过；`index.html` 七段内联脚本 `node --check` 通过；DOM 断言覆盖编码器三态、liteca 四态、曲线两态；另用自带 ffmpeg 实测 `h264_nvenc` + `yuv444p` 输出 High 4:4:4 Predictive，与本机 4080S 无冲突；只配音（`dub_mode` + `dub_source`）下编码器 / CRF / 像素格式 / 尺寸一律不发
- 未做：liteca 与 `--ref-cache dna` 叠加的显存与收益未跑真片；liteca 在 latent 超分阶段是否同样生效未验证
- 文档：新增 `docs/user-guide.md` 整体使用说明书（17 章，含参数↔命令行 24 行对照与 12 行故障速查），README 文档段挂上索引；文中口径全部取自代码与 `docs/features.md`、技能侧参数表，不写未验证能力

## 0.14.97 · 2026-12-18

- 整片级能力一次接入七项：`--dub`（只配音）、`--extend`（续接原片）、`--controlnet` + `--control`（结构控制）、`--guidance` / `--slg`（合成与跳层引导）、`--dial`（steering 向量）、`--metadata`、`--from`（从成片读回参数）；`--latent-upscaler` 落在超分页的实验入口，不进主渲染链
- 视频页：三视频参数加「只配音」勾选与源片行——勾上时画面锁源片，只重算音轨，尺寸/帧数/CRF 一律不发，首帧、末帧、底片、遮罩、故事板让位，音轨模式固定 generate；加「续接上一段」源片行（帧数 / at / 不锁音轨 / soft），续接与首末帧两种锚点互斥，冲突时续接优先并给诊断
- 视频页：一 模型参数加 ControlNet 补丁与控制媒体（补丁没挂时媒体自动丢弃并提示），steering 向量列表（可多条，`名字:强度[:hold]`）；四 采样参数在 CFG 下方加合成引导与跳层引导，CFG ≤ 1.0 时清空不发；编码画质折叠区加元数据三档（跟随设置 / embed / sidecar / none）与「从成片读回参数」
- 素材组：组卡「接力方式」改成两档——首帧条件（抽末帧重建，已验证）/ 续接原片（整段锁画面与音轨）；退役「末帧参考（旧法·会漂）」那档，老工程里的 ref 值读进来按首帧条件处理。续接档带续接帧（跟随边界 / 22 / 39 / 56）、soft、不锁音轨；走续接时不再抽末帧，整段成片即锚点
- 超分页：engine 档新增 latent 超分输入框，值原样进 `--latent-upscaler`，留空即走原来的像素域引擎
- 结论：七项不再是「引擎有、应用没有」。单元测试 384 项全过（新增 5 项接力口径），`index.html` 与 `groups.html` 的内联脚本 `node --check` 通过；参数层干跑 16 组符合预期——dub 不带 `--size/--frames/--crf`、续接 39 帧拼成 `prev.mp4:39`、控制媒体缺补丁被挡、CFG 1.0 下引导不下发
- 未做：`tela serve` 常驻（仍每单冷启动）；真片冒烟待单独安排
- 本机自带引擎同步到 **0.5.24**（abi v5，cu134 构建，cuda 13.4 / cc 86,89,120）：换 `engine\tela.exe` / `tela.dll` / `cudart64_13.dll` / `cublasLt64_13.dll`，并新增随包下发的 `avcodec-59.dll` / `avformat-59.dll` / `avutil-57.dll`（codec_gazer 走这套 LGPL 编解码）；`assets\` 与 `presets\` 五个 preset 一并覆盖，旧件留在 `engine\_backup_0.5.23-exe-20261218` 可回滚。`engine\` 不入库，应用代码与版本号不联动
- 0.5.24 给应用侧留了四处没接的入口：`--step-cache liteca`（≥10 步确定性 ODE 采样提速 1.7–1.8 倍，本仓 `STEP_CACHES` 仍只认 off/reuse/tea/taylor/reuse+tea/reuse+taylor）、`--video-codec h264_nvenc|auto` + `--video-preset`（默认仍是 libx264）、`--latent-upscaler` 新后缀 `:split= / :steps= / :size= / :x`、量化页的 `--av-lambda` 与 `--keep-int8-blocks`；另有 `--spectral speed` 新档与 Ideogram4 原生遮罩重绘、TaoMate-RefVSR 2K 视频超分。本轮只升二进制，不动命令构造

## 0.14.96 · 2026-12-18

- 多参页的参考音频槽接通：1→3 条不再被丢弃，按槽位顺序随 `--ref` 下发，成为 `<Audio 1..N>`，音轨模式固定 `generate`；独立「外部音轨」仍走 `--audio <路径>`，两者只取其一
- 素材组每组 3 个音槽同步接通：此前 ≥2 条会退回 generate 并把音频全部丢掉，现在整排按图 → 视 → 音的顺序进 `--ref`；组内音槽优先于主页面外部音轨
- 两种例外明确不发参考音频，并在预览诊断里写清原因：已填外部音轨（避免同一条音频被驱动两遍）、选了静音输出（避免 `<Audio>` 与 `--audio none` 冲突）
- 语音槽文案改口径：多参面板「按 1→3 依次编号 `<Audio 1..N>`，音轨模式固定 generate」，素材组导出提示同步；删掉「引擎只收一条音轨」的旧说法
- 结论：只改音频槽的落地路径与文案；图像/视频参考的槽位顺序、像素档、窗范围、采样与显存参数一律未动。单元测试全过，`index.html` 与 `groups.html` 的内联脚本 `node --check` 通过；参数层实测（三图两音）命令行为 `--ref p1 … --ref p3 --ref k1.wav --ref k2.wav --audio generate`

## 0.14.95 · 2026-12-18

- 快照写入时机改成**输入即存**：三个任务页签（生视频 / 生图片 / 角色替换）里任何 `input` / `change` / `paste` / `drop`，以及点按钮后异步改 state 的动作，都在 300ms 闲手后落盘。原来只在关页与切页签写一次，浏览器崩溃、任务管理器强杀、断电这几种情况一次都不写，打开就是空的
- 增 `scheduleSaveLastSession()` / `snapshotNow()` / `armSnapshots()` 三个函数，事件用 capture 挂在 `document` 上按 pane 过滤一次，不给上百个控件逐个绑；内容与上次相同（比对 `fields + state`，不比 `savedAt`）就不写，滚动、聚焦这类事件不会反复刷 localStorage
- 三道闸防「半截状态盖掉好存档」：① 恢复还没跑（`__lastRestored` 假）不写；② 正在回填（`__bpRestoring`）不写；③ 恢复完成后 **12s 静默期**不写——模型下拉在 4s / 10s 各有一次补选，这段里写盘会把还没补上的 `auto` 存进去。静默期内的改动靠关页硬写兜底
- `restoreTabIfAny()` 补上 `__bpRestoring` 包裹与 arm：切页签补现场时同样不进回填中的半截状态
- 关页 / 切页签仍走原来的 `saveLastSession()` 硬写；`pagehide` 与 `beforeunload` 逻辑不变，与「离开确认一律拦」共用同一个 handler
- 结论：只改落盘时机与它前面的三道闸，快照结构（`v1 / tab / savedAt / fields / state`）、键名、恢复流程、模型下拉补选全部未动；切页签各存各的仍成立

## 0.14.94 · 2026-12-17

- 离开确认改成一律拦：`beforeunload` 原来只在 `window.__phBusy` 为真（出片 / 排队中）时弹，静着的时候一次手滑刷新就把整页参数丢掉。现在不分忙闲都 `preventDefault`：忙时文案说明会中断当前任务与 Tela 子进程，闲时说明参数已存、下次打开接着上次
- 拦之前先 `saveLastSession()` 硬写一次快照，关页那一下的最后一笔输入一定进存档；快照本身仍是「关页 / 刷页存一次」，不做周期落盘、不做输入实时落盘（避免把「套用到一半」的中间态存进去），结构与恢复流程没动
- 与 DigitalHuman 同一口径（那边是无条件拦），已收进家族基座标准，后续工具照此执行
- 版本三处联动同步到 0.14.94：`app/settings.py` 的 `VERSION`、`pyproject.toml` 的 `version`、`web/index.html` 的 `#appVerTag`

## 0.14.93 · 2026-12-17

- 版本胶囊 `.ver-tag` 收口到家族口径（跟 DigitalHuman 一致）：`pig.css` 的 `--mono` 补 `ui-monospace` 与 `"Liberation Mono"`（原来少这两项，字形推进与家族其它工具不同）；`index.html` 的 `.mono` 改为 `font-family: var(--mono)` 不再抄字面量；删掉 `html[data-pighoush="dark"] .ver-tag { background: var(--soft) … }` 这条主题覆盖，深色下胶囊不再被染成 `#262A33` 浅灰底，改为直接取 `--ph-canvas`（`#16181D`）/ `--ph-hairline` / `--ph-text-dim`
- 日志/终端（`.term-box`）从「深蓝底 + 浅字」改成跟基座 v2 同一套：底色取舞台那一档浅灰（`--ph-panel-soft`，深色 `#262a33`），字色改走灰阶 `--ph-log-fg`（`#8A919C`），不再是一片近白
- 新增细边 `1px solid var(--ph-hairline)`，让日志块与卡片底色分层，不再靠重色块区分
- 只动外观：日志写入仍是 `textContent` 纯文本、滚动与流式刷新逻辑没碰，`appTermPane` 的 id/class 保持原样
- 自带引擎同步到 **0.5.23**（abi v5）：换 `engine\tela.exe` / `tela.dll` / `cudart64_13.dll` / `cublasLt64_13.dll` 与 `presets\default.txt`，旧件留在 `engine\_backup_0.5.23` 可回滚；`engine\` 不入库，应用代码与版本号不联动。0.5.23 的 preset 头注释新增「显式 `--checkpoint` 命中该 checkpoint 时也套用」的分支，但应用固定发 `--steps` / `--sampler` / `--spark` / `--lora`，`overrides_stack` 恒真，本仓命令行行为与取值不变

## 0.14.92 · 2026-12-16

- 删掉主页左下角那块参数冲突列表（`#vidBox`）：同一批冲突原本在「生成入口上方提示带」「开跑前核对弹窗」与左下角三处各画一遍，读起来像重复报警
- 冲突现在只走两条出口：提示带给一句摘要 + 「查看明细」，「开跑前核对」弹窗给完整分行（含等级配色与修复按钮）；字段高亮与 OOM 条不受影响
- 连带清掉只为那块列表服务的 `conflictItemHtml` / `paintConflictList` 与调用点，弹窗用的 `.conflict-box` 样式保留
- 常态的显存口径（「按块流式护航 … 预算 … 提交 … 单次整段直出」）改到提示带上显示：无阻断无风险时提示带转绿、徽标显示「就绪」，左栏那条 OOM 条只在真吃紧（warn / err）时才现身，仍带「一键防 OOM」
- 提示带文案由单行截断改为最多两行，长句（显存预算 + 提交量）不再被切掉一半
- 提示带再拆成「主行 + 次行」：主行说冲突或结论，次行固定显示显存护航口径；有阻断时绿信息也不跟着消失
- 修「H3 生视频」页的视频参数卡被角色替换那份顶替：切页签时尾部卡片 id 一直按 `pane-<页签>-tail` 拼，实际元素是 `p-<页签>-tail`，取不到就整段不切；角色替换那份又没初始 `hidden`，于是它一直压在所有页签上。改成按真实 id 切换，三份初始态统一为 hidden
- 结论：纯前端去重与显隐修正，参数判定、冲突规则、修复补丁落盘路径均未动；单测通过

## 0.14.91 · 2026-12-16

- 配置里的三条路径改存工程内写法：`engine_path`、`ffmpeg_dir` 落盘成 `<ROOT>/engine/…`，读配置时再展开成本机绝对路径；工程搬到别的盘、整个目录拷到另一台电脑都不用改配置
- 路径为空时落工程内默认（`engine\tela.exe` / `engine\` / `models\`）；旧配置把引擎钉在已经不存在的绝对路径上时，自动回退到工程内自带那份
- 外部模型目录（不在工程内的绝对路径）原样保留，不塞 token；`extra_model_roots` 同样支持 token 往返
- 页面与接口看到的仍是绝对路径，前端逻辑、`--models` 传参、体检面板都不受影响
- 结论：新增 6 项单测钉住「token 展开 / 空值落默认 / 保存回写 token / 外部目录原样保留 / 失效路径回退 / 多根往返」，全量单测通过

## 0.14.90 · 2026-12-16

- 生图片页删掉「摄影模板」按钮及其写入函数：不再有预置人像描述一键灌进画面描述，模板填充只保留视频页的骨架模板
- 删后该卡片右上只剩「AI 润色」，与角色替换页、视频页的工具条排布一致
- 清理模型参数里遗留的「自动选择」文案参数：底座下拉的首项文案本来已是「按模型体检自动匹配」，死参数一并去掉

## 0.14.89 · 2026-12-16

- 模型参数里的「自动选择」不再作为一条选项写在下拉里：主模型首项改为「按模型体检自动匹配」，LoRA 首项改为「随底座自动配」，取值仍是原来的 auto
- 新增「本次会用」一行：底座与 LoRA 的真实文件名由预览接口返回的 effective 回填，换子模式、换引擎、换素材时跟着更新，看得到到底挂了哪个权重
- 主模型与 LoRA 从并排改竖排：长文件名不再被截断；引擎预设、DiT 精度、文本编码器、参考 Token 裁剪三列布局不变
- 替换路线三条描述改为本项目说法：参考切片 · 角色图对齐原片（可挂 LoRA）／重制换人 · 6 步固定档／重制改戏 · 6 步固定档；底座标签同步为参考系主模型、Remake swap 主模型、Remake edit 主模型，提示语各自重写
- 其余「自动」措辞改成规则式：DiT 精度「跟随底座判定」、生图 VAE「按底板判定 · 2D 去网格优先」、引擎预设「不用预设 · 直接用本页参数」，参考缓存收起 auto 项，只留 off 与各 Dna 档
- 结论：取值与判定理路未动，三个页签的 /api/preview-cmd 命令行改前改后逐字一致（底座、量化、LoRA、采样档、步数全部相同），只换了界面说法与排布

## 0.14.88 · 2026-12-16

- 模型体检改成装配单：首行给一句装配结论（所选用途缺几件、大概多少 GB），下面一条四格信息带只讲事实（显卡 / 引擎 / 运行库 / 权重目录），主区按用途分组列缺件
- 每个用途行给状态与待下体积，点「展开」就地列文件级清单（名称、路径、精度、体积、已装或下载），不再单开明细页；表外文件收成一行可展开的附注
- 去掉原来的评估绿框与四张折叠卡：OOM 只在提交内存或显存真偏紧时给一行提示；本机压制与 RefMod 改成表内工具行，下载进度留在同一窗口
- 方角铺开到此前漏掉的面：LoRA 栈窗口、素材包窗口、日志抽屉、任务中心三页签与搜索框、开跑核对选项、对比窗格、OOM 条、舞台空态框、能力标签、顶栏统计胶囊
- 圆角的收口方式改成「先全站压到 3px，再单独放回真正的圆形件」：历史圆钮、状态圆点、滑杆钮、加载环保留圆，其余一律方角；所有遮罩窗统一加 2px 钢蓝顶线
- 结论：分组与缺件仍由同一份功能包 ids 与目录表算，下载计划、单件下载、环境补齐行为不变；窗口改方角细边、钢蓝顶线，颜色全走主题变量，浅色与深色同一套结构
## 0.14.87 · 2026-12-16

- 界面与文案对齐自有口径：对比钮改为「双栏对照 / 拉幕对照」，舞台空态说明同步为「双栏 / 拉幕双屏对照」
- 设置页显存三刻度改为余量口径：多留余量 / 常规 / 少留余量；后端显存结算档中文名同步为余量最宽 / 按推荐 / 余量最紧
- 统一称呼「模型体检」「已装」：顶栏入口、诊断提示、环境修复建议、契约文档一并改口径；流程注释中文化（开跑前核对与提交、实时显存与冲突校验），皮肤层菜单改「核对明细」
- 删除未使用的 `user_ui_mode` 死字段，`/api/status` 不再回显；配置读写与既有字段口径不变
- 结论：只改文案与称呼，判定理路、引擎参数（FL2VA、`--ref-cache`、17k+5、0.4–2.0MP 档位）均未动；内联脚本七段 `node --check`、皮肤层脚本、CSS 花括号配对与 pytest 全部通过

## 0.14.86 · 2026-12-16

- 开跑前核对分级：阻断冲突仍在弹窗内拦截，且不提供继续运行入口；提示类问题调整为生成条提示带，挂在「开始生成」上方，随参数实时刷新，带「按建议修正」与「查看明细」
- 设置页新增「开跑核对」三档：每次开跑都弹窗 / 仅阻断时弹窗（默认）/ 从不弹窗；可勾选记住已确认的提示组，同一组提示不再弹窗，指纹存浏览器本地、不进配置文件
- 新增后端配置项 `preflight_mode`、`preflight_remember`，走既有 `/api/settings` 读改写，并由 `public_view` 回显
- 修复按钮文案统一为「调整为 / 修改成」口径：`调整为 5 秒`、`调整为 30 秒`、`量化调整为 w4a8`、`CFG 调整为 1.0`、`关闭参考缓存`、`清除预设`
- 结论：判定口径未变（error 依旧阻断），只调整呈现方式与弹窗频次；内联脚本七段 `node --check` 全部通过，Python 文件 AST 通过

## 0.14.85 · 2026-12-16

- 设置页「显存调度」改为一条推导式仪表：物理总显存 − 桌面占用 − 安全缓冲 = 本次上限，滑杆只调缓冲（0.5 GB 步进，拖动即切到自定义预算）
- 原四档并列卡片收成三颗可点参考刻度（保守 / 均衡 / 激进），点一下回到该档；读数、允许范围、预算倾向四段按钮仍写回原来的隐藏控件，取值口径与后端不变
- 「模型管理」改为「模型体检」：新增计划带（当前功能包 · 待装项数 · 体积合计 · 已就位数）与行式缺件清单（项目·文件 / 现状 / 建议动作 / 体积），每行直接给「下载」或「手动放置」
- 显卡选择下沉到设置页，体检页只显示当前卡与 CUDA_VISIBLE_DEVICES 提示；功能包勾选、明细、本机压制与 RefMod 折叠保留
- 结论：`collectSettingsBody` 与下载链路未改动，只换显示层；内联脚本七段抽取后 `node --check` 全部通过

## 0.14.84 · 2026-12-16

- 设置页「版本与更新」接通在线更新：点「立即更新」直接拉发布仓库 main 快照并落盘，不再只是导出升级包
- 新增 `app/updater.py`：白名单覆盖（app/web/tools/docs/tests/.github 与根级文档脚本）、逐文件 sha256 比对、先备份到 `data/update-backup/<时间戳>/`、异常按备份回滚、压缩包防穿越与体积上限
- 新增 `GET /api/update/check`、`POST /api/update/apply`、`GET /api/update/status`；`/api/version-info?check_remote=1` 在没配自定义地址时默认直连本仓库
- 远端提交信息改走 Atom 提交源（免 token、不限流），版本号读 `pyproject.toml`；换行按目标文件现状对齐，二进制逐字节原样落盘
- 跑片、队列或模型下载进行中拒绝更新；更新只写盘不自动重启，重启后生效
- 修 0.14.83 改名的漏改：`mountStage` 仍按旧前缀取 `stg-` 舞台容器，拿到 null 就抛错，舞台不挂载、生成历史不刷新，页面启动即弹「读取后端状态失败」；改为 `stgSwap/stgVid/stgImg` 并补空值保护
- 舞台重挂会把皮肤层挪进去的「开始生成 / 停止任务」一起清掉，`setTask` 取不到按钮再抛错；改由 `mountStage` 挂完发事件、皮肤层立刻补挂，`setTask` 取按钮前判空
- 「检查更新」不管有没有新版本都显示远端版本号、提交说明与改动链接，落后时标明「发布仓库还没这一版」
- 结论：沙箱内实测一次真实下载与覆盖，仅改动内容确有差异的文件，`data/`、`outputs/` 原样保留；单测新增 12 项覆盖路径穿越、白名单、换行与回滚

## 0.14.83 · 2026-12-16

- 前端元素命名统一为「模块前缀 + 语义 + 类型后缀」，覆盖 312 个元素；本项目新增的元素保留原名
- 同步 `web/static/pighoush/pig.css`、`next-ui.css`、`next-ui.js` 与 `docs/card-specs.json` 里的引用
- 结论：九个弹层自检全部通过；导出时无元素的 id 与原版 10 处一一对应，属模板内元素与皮肤层动态 id，不是新增断链

## 0.14.82 · 2026-12-16

- 参数冲突提示改为反向触发表（65 个字段），设置回填改为表驱动（20 条），去掉逐行赋值
- 装饰性分隔横幅的注释改成描述式短注释；四处短逻辑按结构重写
- 结论：触发字段集合与原表逐条比对完全一致；单元测试全绿

## 0.14.81 · 2026-12-16

- 界面文案统一为书面口吻，178 条短语重写，清除状态符号
- 结论：三个页签文案口径一致，单元测试与冒烟用例无回归

## 0.14.80 · 2026-12-15

- 仓库门面：`README.md` 徽章与示例截图、`SECURITY.md`、`CONTRIBUTING.md`、`.gitattributes`（统一 LF）、`.editorconfig`
- `pyproject.toml` 补项目元数据与链接
- 结论：克隆后按 README 起服务、跑单测可复现

## 0.14.78 及更早

能力里程碑，按阶段归并：

- **0.14.x**：任务中心（历史 / 队列 / 提示词库）、生成历史缩略图墙与批量删除（删进回收站）、素材包导出与导回、RefMod 编译、高清超分（RelayVSR 快档与 SeedVR2 重绘）、模型体检、工坊四件套（分镜拆词 / 整链接力 / 素材组 / 素材包）
- **0.13.x**：参数档与素材组接力跑片、换人页采样配方、首尾帧与多参面板
- **0.12.x 及更早**：目录骨架、接口契约、功能清单、冒烟用例，后端运行态 / 队列 / 历史 / 提示词 / 参数档 / 预览 / 提交

## 许可

本仓代码 MIT（`LICENSE`）。`tela` 引擎、模型权重、ffmpeg 按各自条款分发与使用，见 `THIRD-PARTY.md`。
