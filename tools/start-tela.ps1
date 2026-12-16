<# 启动服务：已在跑就只打开页面，没跑就起进程并等它可用。 #>
param([switch]$NoOpen)

$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
  Write-Host "缺少 .venv：先建虚拟环境并装依赖，再双击启动" -ForegroundColor Yellow
  Write-Host "  python -m venv .venv"
  Write-Host "  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
  exit 1
}

# 端口口径跟 run_tela.py 一致：TELA_PORT 环境变量 → data/settings.json → 默认
$port = 0
if ($env:TELA_PORT) { $port = [int]$env:TELA_PORT }
if ($port -le 0) { $port = [int](& $py -c "from app.settings import load;print(load().port)") }
if ($port -le 0) { $port = 17861 }
$url = "http://127.0.0.1:$port/"

if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
  Write-Host "服务已在 $port 端口运行：$url"
  if (-not $NoOpen) { Start-Process $url }
  exit 0
}

# logs/ 不在库里（.gitignore 掉了），新克隆要先建出来，否则重定向直接报路径不存在
$logDir = Join-Path $root 'logs'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
$out = Join-Path $logDir 'server.out.log'
$err = Join-Path $logDir 'server.err.log'

# 不在命令行写死端口：让 run_tela.py 自己按上面的顺序取，保持只有一处口径
Start-Process -FilePath $py -ArgumentList @('run_tela.py') `
  -WorkingDirectory $root -WindowStyle Hidden `
  -RedirectStandardOutput $out -RedirectStandardError $err

$ok = $false
for ($i = 0; $i -lt 80; $i++) {
  Start-Sleep -Milliseconds 400
  try {
    Invoke-WebRequest -Uri ($url + 'api/status') -UseBasicParsing -TimeoutSec 2 | Out-Null
    $ok = $true
    break
  } catch { }
}

if (-not $ok) {
  Write-Host "服务没起来，看下面的错误日志：" -ForegroundColor Red
  if (Test-Path -LiteralPath $err) { Get-Content -LiteralPath $err -Tail 15 | ForEach-Object { Write-Host "  $_" } }
  Write-Host "完整日志：$err"
  exit 1
}

Write-Host "服务已起来：$url"
if (-not $NoOpen) { Start-Process $url }
exit 0
