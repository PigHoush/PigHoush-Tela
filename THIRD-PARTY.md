# 第三方依赖与条款

本仓（PigHoush Tela 的 Studio 层）的源码是 MIT。下面这些**不是**本仓代码，按各自的条款使用，本仓不再许可它们。

## 1. tela 推理引擎（外部可执行文件，非打包）

- 来源：https://github.com/sfumato-ai/tela（release 里的 `tela-windows-x86_64-cu134.zip`，本机实测 0.5.21，CUDA 运行库 13.5）
- 条款：**BUSL-1.1**（Business Source License）
- 用法：本仓只按命令行契约调用 `tela.exe`（`tela run` / `doctor` / `quantize` 等），不复制、不改写、不 vendor 其源码，也不把它打进本仓的发布包里。
- 因为引擎是 BUSL，**分发本仓时不要把 `tela.exe` 一起打进去**，让使用者自己按上面的地址下载并指向本仓设置里的「引擎路径」。

## 2. 模型权重

- 主模型 / 文本编码器 / VAE / LoRA / 超分 / RefMod 全部放在外部模型目录（默认就是 ComfyUI 的 `models`），由使用者自备。
- 权重各自的许可由发布方决定（MiniMax / 社区 LoRA 作者等），本仓不随附、不再许可。

## 3. ffmpeg

- 来源：使用者自备（本机是 `ffmpeg-9.0.2` 免安装包），仅通过命令行调用（抽帧、拼片、探测时长）。
- 条款按所下载的构建而定（GPL 或 LGPL）。

## 4. Python 依赖

见 `requirements.txt`：fastapi / uvicorn / pydantic 等，均为 MIT / BSD / Apache-2.0 系，按各自条款使用。

## 5. 字体与图标

前端不使用任何随附字体文件，只用系统字体；图标全部是 Unicode 字符（如 `◧ ▤ ⤢ ☰ ⌗ ⚙`），无第三方图标库。

## 6. 引擎与前端的关系

第 1 节的引擎是外部可执行文件，本仓只按命令行契约调用它，不链接、不嵌入、不复制其代码。前端与后端的全部源码都在本仓里维护。
