<# 停止服务：按端口找到监听进程再结束它。端口口径跟 run_tela.py 一致：TELA_PORT → data/settings.json → 默认。 #>
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

function Close-TelaAppWindow {
  # 只关本目录用 --user-data-dir=<root>\data\app-window 打开的 Edge/Chrome 独立窗口，不碰用户自己的浏览器
  $profileDir = Join-Path $root 'data\app-window'
  try {
    $wins = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
      ($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') -and $_.CommandLine -and $_.CommandLine -like "*$profileDir*"
    })
    foreach ($w in $wins) {
      try { Stop-Process -Id $w.ProcessId -Force -ErrorAction SilentlyContinue } catch { }
    }
    if ($wins.Count -gt 0) {
      Write-Host ("关闭独立界面窗口（进程 " + (($wins | ForEach-Object { $_.ProcessId }) -join ',') + "）")
    }
  } catch { }
}

$port = 0
if ($env:TELA_PORT) { $port = [int]$env:TELA_PORT }
if ($port -le 0) {
  # 解释器两处选一处：开发机的 .venv 在前；整合包/搬迁态自带的 runtime\python 在后
  $py = Join-Path $root '.venv\Scripts\python.exe'
  if (-not (Test-Path -LiteralPath $py)) {
    $portablePy = Join-Path $root 'runtime\python\python.exe'
    if (Test-Path -LiteralPath $portablePy) { $py = $portablePy }
  }
  if (Test-Path -LiteralPath $py) {
    $port = [int](& $py -c "from app.settings import load;print(load().port)")
  } else {
    Write-Host "缺少 .venv 与 runtime\python，读不到配置里的端口；也可以设 TELA_PORT 环境变量直接指定" -ForegroundColor Yellow
    exit 1
  }
}
if ($port -le 0) { $port = 17861 }

$conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if (-not $conn) {
  Close-TelaAppWindow
  Write-Host "$port 端口没有服务在跑"
  exit 0
}

$procIds = @($conn | Select-Object -ExpandProperty OwningProcess -Unique)
foreach ($procId in $procIds) {
  $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
  if ($proc) {
    Write-Host ("停止 " + $proc.ProcessName + " (" + $procId + ")")
    Stop-Process -Id $procId -Force
  }
}
Start-Sleep -Milliseconds 600
if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
  Write-Host "端口仍在监听，可能有残留子进程"
  exit 1
}
Close-TelaAppWindow
Write-Host "已停止"
exit 0
