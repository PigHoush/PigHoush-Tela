# 第三方依赖与条款

本仓（PigHoush Tela 的 Studio 层）的源码是 MIT。下面这些**不是**本仓代码，按各自的条款使用，本仓不再许可它们。

## 1. tela 推理引擎（外部可执行文件）

- 来源：https://github.com/sfumato-ai/tela（release 里的 `tela-windows-x86_64-cu134.zip`）
- 条款：**BUSL-1.1**（Business Source License 1.1，Licensor: ScrapeGraphAI Inc. d/b/a Sfumato AI）
  原文见 `docs/licenses/tela-BUSL-1.1.txt`
- 用法：本仓只按命令行契约调用 `tela.exe`（`tela run` / `doctor` / `quantize` 等），不复制、不改写、
  不 vendor 其源码。
- **发布包有两种形态**：
  - 轻包（不带 `-WithEngine`）：不含引擎，使用者在设置里自己指 `engine\tela.exe`。
  - 单包（`-WithEngine`）：把引擎与 ffmpeg 一起打进 `engine\`，并附 `engine\LICENSE-tela.txt`。
    依据 BUSL-1.1 的再分发条款，随包分发时必须**保留完整许可原文**；Additional Use Grant 限定为
    个人、非商业、以及年营收/融资 < 100 万美元的主体。营收或融资达到该门槛的使用者需要自行向
    Licensor 取得商业许可，我们不代其取得。

## 2. 模型权重

- 主模型 / 文本编码器 / VAE / LoRA / 超分 / RefMod 全部放在外部模型目录（默认就是 ComfyUI 的 `models`），由使用者自备。
- 权重各自的许可由发布方决定（MiniMax / 社区 LoRA 作者等），本仓不随附、不再许可。

## 3. ffmpeg

- 来源：单包内置 gyan.dev 的 Windows full build（`engine\ffmpeg.exe`、`engine\ffprobe.exe`）；
  轻包由使用者自备（本机开发环境是 `ffmpeg-9.0.2` 免安装包）。
- 条款：所下载构建的条款（gyan.dev full build 为 **GPLv3**）。随包分发时保留许可与源码获取说明，
  使用者可据此自行获取对应源码。

## 4. Python 依赖

见 `requirements.txt`：fastapi / uvicorn / pydantic 等，均为 MIT / BSD / Apache-2.0 系，按各自条款使用。

## 5. 字体与图标

前端不使用任何随附字体文件，只用系统字体；图标全部是 Unicode 字符（如 `◧ ▤ ⤢ ☰ ⌗ ⚙`），无第三方图标库。

## 6. 引擎与前端的关系

第 1 节的引擎是外部可执行文件，本仓只按命令行契约调用它，不链接、不嵌入、不复制其代码。前端与后端的全部源码都在本仓里维护。
