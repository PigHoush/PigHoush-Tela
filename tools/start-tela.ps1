<# 启动服务：已在跑就只打开页面，没跑就起进程并等它可用。
   本次改动：全过程落 logs\start.log —— 被隐藏窗口或计划任务调用时，失败也有痕迹可查。
   注意：Start-Process 带 -RedirectStandardOutput 时不返回进程对象，别拿它的返回值当句柄。 #>
param([switch]$NoOpen)

$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

$logDir = Join-Path $root 'logs'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
$startLog = Join-Path $logDir 'start.log'

function Say([string]$msg, [string]$color = 'Gray') {
  try { Write-Host $msg -ForegroundColor $color } catch { }
  try { "$([DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss')) $msg" | Add-Content -LiteralPath $startLog -Encoding utf8 } catch { }
}

function Get-AppBrowser {
  # 优先 Edge（Win10/11 自带），再 Chrome；都找不到返回 $null 由调用方回落到默认浏览器。
  $candidates = @()
  try { $candidates += "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe" } catch { }
  try { $candidates += "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe" } catch { }
  try { $candidates += (Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\Application\msedge.exe') } catch { }
  try { $candidates += "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" } catch { }
  try { $candidates += "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe" } catch { }
  try { $candidates += (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe') } catch { }
  $regKeys = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe',
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe'
  )
  foreach ($k in $regKeys) {
    try {
      $v = (Get-ItemProperty -LiteralPath $k -ErrorAction Stop).'(default)'
      if ($v) { $candidates += $v }
    } catch { }
  }
  foreach ($c in $candidates) {
    if ($c -and (Test-Path -LiteralPath $c)) { return $c }
  }
  return $null
}

function Open-TelaUi([string]$TargetUrl) {
  # 用 Chromium 的 --app 模式开独立窗口：无标签页、无地址栏，独立进程/任务栏按钮，
  # 不和用户的日常浏览器混在一起，避免顺手关掉整个浏览器把 Tela 一起关没。
  $browser = Get-AppBrowser
  if ($browser) {
    $profile = Join-Path $root 'data\app-window'
    try { New-Item -ItemType Directory -Path $profile -Force | Out-Null } catch { }
    # 路径可能带空格（PigHoush Studio WebUI），--user-data-dir 必须带引号；参数按整串传给 Start-Process 兼容 5.1
    $argLine = "--app=$TargetUrl --user-data-dir=`"$profile`" --window-size=1600,1000 --no-first-run --no-default-browser-check"
    try {
      Start-Process -FilePath $browser -ArgumentList $argLine
      Say "已打开独立窗口：$([IO.Path]::GetFileName($browser)) --app（无标签页/地址栏）"
      return
    } catch {
      Say "独立窗口打开失败，回落到默认浏览器：$($_.Exception.Message)" 'Yellow'
    }
  } else {
    Say "没找到 Edge / Chrome，回落到默认浏览器打开（普通标签页）" 'Yellow'
  }
  Start-Process $TargetUrl
}

Say "== 启动流程开始（NoOpen=$NoOpen，PID=$PID）=="

# 解释器两处选一处：开发机的 .venv 在前；整合包自带的 runtime\python 在后
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
  $portablePy = Join-Path $root 'runtime\python\python.exe'
  if (Test-Path -LiteralPath $portablePy) { $py = $portablePy }
}
if (-not (Test-Path -LiteralPath $py)) {
  Say "缺少运行环境：没有 .venv，也没有便携包自带的 runtime\python" 'Yellow'
  Say "  从源码跑：python -m venv .venv" 'Yellow'
  Say "           .\.venv\Scripts\python.exe -m pip install -r requirements.txt" 'Yellow'
  Say "  用整合包：下载 full 包解压，runtime\ 会一起带进来" 'Yellow'
  exit 1
}
Say "解释器：$py"

# 端口口径跟 run_tela.py 一致：TELA_PORT 环境变量 → data/settings.json → 默认
$port = 0
if ($env:TELA_PORT) {
  try { $port = [int]$env:TELA_PORT } catch { Say "TELA_PORT 不是数字，忽略：$env:TELA_PORT" 'Yellow'; $port = 0 }
}
if ($port -le 0) {
  # 取配置失败不能连带把启动流程打断：这里失败只当拿不到端口，回落到默认值
  try {
    $portTxt = (& $py -c "from app.settings import load;print(load().port)" 2>$null)
    if ($portTxt -match '^\s*(\d+)\s*$') { $port = [int]$Matches[1] }
    else { Say "读配置端口没拿到数字（输出：$portTxt），用默认值" 'Yellow' }
  } catch {
    Say "读配置端口失败：$($_.Exception.Message)；用默认值" 'Yellow'
  }
}
if ($port -le 0) { $port = 17861 }
$url = "http://127.0.0.1:$port/"
Say "端口：$port，地址：$url"

# 端口在监听时还要确认「监听者是不是本应用」：被别的程序占着不能假装启动成功
$listening = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($listening) {
  $running = $null
  try { $running = Invoke-RestMethod -Uri ($url + 'api/status') -TimeoutSec 3 } catch { }
  if ($running -and $running.version) {
    $owner = @($listening | Select-Object -ExpandProperty OwningProcess -Unique)
    Say "服务已在 $port 端口运行（PID $($owner -join ',')，版本 $($running.version)：$url）"
    if (-not $NoOpen) { Open-TelaUi $url }
    exit 0
  }
  $owner = @($listening | Select-Object -ExpandProperty OwningProcess -Unique)
  Say "$port 端口被占用，但 /api/status 不是本应用的响应（占用进程：$($owner -join ',')）" 'Red'
  Say "  先停掉占用者，或设 TELA_PORT 换端口再启动" 'Red'
  exit 1
}

# 引擎与模型只提示、不拦启动：路径本来就能在界面里改，先让人看到缺什么
$engineExe = Join-Path $root 'engine\tela.exe'
if (-not (Test-Path -LiteralPath $engineExe)) {
  Say "没找到 engine\tela.exe —— 视频、图片生成都要靠它，界面能开但跑不了任务" 'Yellow'
  Say "  从 tela 的 releases 下 windows 包，解压后把 tela.exe、tela.dll、三个 av*.dll 放进 engine\" 'Yellow'
  Say "  地址：https://github.com/sfumato-ai/tela/releases" 'Yellow'
}
$modelsDir = ""
try { $modelsDir = (& $py -c "from app.settings import load;print(load().models_dir)" 2>$null).Trim() } catch { }
if ($modelsDir -and -not (Test-Path -LiteralPath $modelsDir)) {
  Say "设置里的模型目录不存在：$modelsDir" 'Yellow'
  Say "  在界面「设置 → 路径」里改到放模型的位置（默认约定是 ComfyUI 的 models 目录）" 'Yellow'
} elseif (-not $modelsDir) {
  Say "还没指定模型目录：界面「设置 → 路径」里选一个放模型的位置" 'Yellow'
}

# logs/ 不在库里（.gitignore 掉了），新克隆要先建出来，否则重定向直接报路径不存在
$out = Join-Path $logDir 'server.out.log'
$err = Join-Path $logDir 'server.err.log'

# 启动前滚一次日志：单个文件超 2 MB 就改名成 .1（只保一份旧档）。
# 原来是纯追加、从不切，serve.out.log 已经涨到 1 MB 还没人管，长期跑会无限增长。
foreach ($lg in @($out, $err)) {
  if ((Test-Path -LiteralPath $lg) -and (Get-Item -LiteralPath $lg).Length -gt 2MB) {
    Move-Item -LiteralPath $lg -Destination ($lg + '.1') -Force
    Say ("日志超过 2 MB，已滚档：" + (Split-Path -Leaf $lg) + " -> " + (Split-Path -Leaf $lg) + ".1")
  }
}

# 不在命令行写死端口：让 run_tela.py 自己按上面的顺序取，保持只有一处口径
# 重定向目标若被上一轮的残留进程占着，这里会抛异常 —— 捕获后给出明确原因，不再静默死掉
$spawned = $false
try {
  Start-Process -FilePath $py -ArgumentList @('run_tela.py') `
    -WorkingDirectory $root -WindowStyle Hidden `
    -RedirectStandardOutput $out -RedirectStandardError $err
  $spawned = $true
  Say "已发出启动命令（带重定向时不返回进程对象，属正常）"
} catch {
  Say "启动命令失败：$($_.Exception.Message)" 'Red'
  Say "  常见原因：logs\server.out.log / server.err.log 被上一轮残留进程占用" 'Red'
}

$ok = $false
if ($spawned) {
  # 冷启动实测 ~1.6 秒，留 40 秒余量；判定用 /api/status 的本应用字段，不只看 200
  for ($i = 0; $i -lt 80; $i++) {
    Start-Sleep -Milliseconds 500
    $st = $null
    try { $st = Invoke-RestMethod -Uri ($url + 'api/status') -TimeoutSec 2 } catch { }
    if ($st -and $st.version) { $ok = $true; break }
  }
}

if (-not $ok) {
  Say "服务没起来（等了 $([Math]::Round(($i + 1) * 0.5, 1)) 秒），看下面的错误日志：" 'Red'
  if (Test-Path -LiteralPath $err) {
    Get-Content -LiteralPath $err -Tail 15 | ForEach-Object { Say ("  " + $_) 'Red' }
  } else {
    Say "  $err 还不存在 —— 说明 python 根本没被拉起来" 'Red'
  }
  Say "完整日志：$err" 'Red'
  exit 1
}

Say "服务已起来：$url（耗时约 $([Math]::Round(($i + 1) * 0.5, 1)) 秒）" 'Green'
if (-not $NoOpen) { Open-TelaUi $url }
exit 0
