# 安全策略

## 这个项目是什么，不是什么

PigHoush Tela 是**本地单机工具**：一个跑在你自己电脑上的 Web 前端 + FastAPI 后端，用来驱动本机的 `tela` 引擎出片。
它不是多租户服务，也没有账号体系——代码里的默认假设是「本机只有你自己在用这个端口」。

## 默认边界

| 项 | 默认值 | 说明 |
|---|---|---|
| 监听地址 | `127.0.0.1` | `run_tela.py --host` 默认只绑本机回环。改成 `0.0.0.0` 等于把它挂到网络上 |
| 鉴权 | **无** | 路由不带任何登录/令牌校验；只有向外部 LLM 发请求时才用你配的 key 带 Bearer |
| 跨域 | 无 CORS 中间件 | 不额外放行其它源 |
| 静态目录 | `follow_symlink=False` | `/ui`、`/media`、`/media/input` 都不跟随符号链接 |
| 删产物 | 先 `resolve()` 再校验在 `outputs/` 内 | 越界路径直接拒绝；删除走 `SHFileOperation` 进系统回收站，可还原 |
| 子进程 | 全部 argv 列表，无 `shell=True` | 参数只进列表，不拼字符串给 shell |

## 能力与风险（为什么不该暴露到公网）

这些接口在本地很好用，但**它们本来就不是按「防陌生人」设计的**：

- `POST /api/open-folder`、`POST /api/open-recycle-bin`、`POST /api/packs/open`：在服务端调起本机资源管理器 / 回收站
- `POST /api/pick-folder`、`POST /api/pick-file`：在服务端起系统文件选择框
- `GET /api/model-dirs`、`GET /api/models*`：读本机模型目录清单
- `POST /api/gallery/delete`、`POST /api/history/delete-many`：动产物与索引
- `POST /api/generate/*`：起 `tela.exe` 子进程占显卡

所以：**不要把端口暴露到公网**；不要把它挂在共享办公网段上；真要远程，套一层带认证的反向代理，并且只在自己可信的网络里用。
文件选择框和「打开目录」这类能力会真的拉起本机程序，这一点按设计如此，不是缺陷。

## 密钥与个人数据

- `llm_api_key` 这类配置**只写不读**：`GET /api/settings` 永远回空串，另给一个 `has_llm_key` 让你知道有没有配。
- 仓库本身不含密钥、模型权重、产物；`data/`、`outputs/`、`input/`、`engine/`、`logs/` 都在 `.gitignore` 里。
- 如果你要拿本仓截图/日志对外发，先看一眼里面有没有本机路径、模型目录、素材内容。

## 报告问题

发现安全问题（越界读写、命令注入、路径穿越、鉴权缺失导致的实际影响）请**不要开公开 issue**，
用仓库 Issues 里的私密渠道或直接联系维护者，说明复现步骤、影响范围与版本号（`GET /api/version-info` 或页面左上角版本标）。
一般性 bug 走公开 issue 模板即可。
