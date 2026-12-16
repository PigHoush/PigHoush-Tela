@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
where pwsh >nul 2>nul
if errorlevel 1 (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\start-tela.ps1"
) else (
  pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\start-tela.ps1"
)
if errorlevel 1 (
  echo.
  echo 启动失败：上面有具体原因，按任意键关闭窗口。
  pause >nul
)
