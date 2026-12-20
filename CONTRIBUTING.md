# 参与开发

欢迎提 issue 和 PR。因为这是个**本地单机工具**、又要驱动本机的引擎和显卡，下面几条是为了让改动能被验证、也为了让别人克隆下来不会踩坑。

## 先跑通

```pwsh
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/unit -q
```

单元测试不需要引擎、不需要显卡，几秒跑完；服务要出片还需要按 `README.md`「前置条件」自己准备 `engine/` 与模型权重（都不入库）。

## 改代码的约定

- **不加构建步骤**：前端是原生 ES 模块，直接改 `web/` 下的文件，浏览器刷新即生效，不要引入打包器。
- **换行跟仓库走**：文本存 LF，`*.bat` / `*.ps1` 检出成 CRLF（见 `.gitattributes`）。编辑器按 `.editorconfig` 配好，避免整文件 diff。
- **版本号三处联动**：`app/settings.py` 的 `VERSION`、`pyproject.toml` 的 `version`、`web/index.html` 里 `id="appVerTag"` 的显示值。改版必一起改，测试里有一项就是查这个一致性。
- **参数归一化只在一个地方做**：`app/jobkit/plan.py`。命令行怎么拼只由它决定，别在别处再拼一份。
- **落盘路径用 token**：`<ROOT>` / `<OUT>` / `<IN>`，读出来再展开；直接写绝对路径会让「换机器搬走就能用」失效。
- **前端文案走 `t()`**，不直接写死中文串。
- **只增不删控件**：要删或改现有交互，先开 issue 说明理由。

## 提交与 PR

- 提交信息用一个前缀 + 一句人话：`fix(swap): …`、`feat(image): …`、`docs: …`、`chore(repo): …`。body 里写清「改了什么 / 为什么 / 怎么验证的」。
- 一个 PR 只做一件事；顺手重构请单独开。
- PR 描述里带上验证方式：跑了哪些测试、点了哪些路径、有没有真机跑片（跑片请贴出关键参数与日志行，不要贴大文件）。
- CI 会跑单元测试（3.11 / 3.12 / 3.13）、`compileall`，外加一道闸：**仓库里出现本机盘符路径（`D:\` 之类）直接失败**。本地先自查一遍再推。

## 提交签名（DCO）

每条提交都要带一行 `Signed-off-by`，这行就是 [DCO](https://developercertificate.org/)：不签协议文本，只在提交信息里声明「这份代码是我写的，或我有权按本仓库的 MIT 许可证提交」。MIT 之下 PR 合并本身已授权使用权，DCO 是把这件事固定进提交历史——以后要换许可证或做商业授权，凭这行就能追溯到每个贡献者的授权。

```pwsh
git commit -s                       # -s 自动在信息末尾加一行 Signed-off-by: 名字 <邮箱>
git commit --amend -s --no-edit     # 已经提交了、只是忘了签名
```

- 签名邮箱必须是**提交作者本人**的邮箱（大小写不敏感）；替别人签、签别人的身份都不合法。一条提交有多个作者时，各签一行、逐一对应即可。
- 本地 `commit-msg` 钩子会拦下缺签名的提交；安装用 `powershell -File tools/install-git-hooks.ps1`。只有导入历史或批量重放才用 `TELA_SKIP_DCO=1` 跳过。
- CI 的 `dco` job 会对 PR 里每条提交再查一遍：缺签名，或签名邮箱与作者不符，都会红。按提示 `--amend -s` 补单条，或 `git rebase --exec 'git commit --amend -s --no-edit' <基线>` 补一串，再推。

## 文档

改行为请同步文档，按这个对应关系：

| 改了什么 | 要动哪份文档 |
|---|---|
| 新增/变更接口 | `docs/contracts.md`（含边界与错误码） |
| 新增/变更面板行为 | `docs/features.md`（写「用户看到什么、能做什么、边界在哪」） |
| 踩了坑、定位到根因 | `docs/findings.md` |
| 每版收尾 | `CHANGELOG.md`（改了什么、结论是什么） |

## 语言

- **对外一律英文（English-first）**：issue、PR 标题与描述、review 回复、代码注释都用英文——这个仓库是给别人看、给别人改的，读者来自不同地方，不保证看得懂中文。英文不必写得漂亮，短句、平实就行；**需要时可以再附一段中文对照，但英文部分必须完整、自己就能读**，不能只留中文等别人翻。
- **仓库内文档保持中文**：`README.md`、`CHANGELOG.md`、`docs/*`、本文件仍是中文；`CHANGELOG.md` 与提交信息按此照旧（提交信息中文可以，PR 描述用英文）。

## 安全

改动涉及文件读写、路径拼接、子进程时，先读 `SECURITY.md` 的默认边界：路径必须 `resolve()` 后校验在允许目录内，子进程只用 argv 列表、不要 `shell=True`，新增能调起本机程序的接口要在文档里写明「会在服务端执行本机操作」。
