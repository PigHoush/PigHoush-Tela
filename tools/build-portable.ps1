<# 打 Windows 便携包（full）：应用代码 + 嵌入式 Python + 预装依赖 + 使用说明。

  口径（改之前先看 THIRD-PARTY.md）：
  - 不含 engine\ —— 引擎 BUSL-1.1，分发时不打包，由使用者在首次启动的提示里按地址自取
  - 不含 models\ 与 ffmpeg\ —— 使用者自备，设置页指路径
  - 运行时版本必须与 .venv 的解释器一致：site-packages 里的 .pyd 是 cpXX ABI 绑定的，
    换大版本直接 import 失败

  用法：pwsh -File tools\build-portable.ps1 [-OutDir _dist]   （版本号自动读 pyproject）
#>
param([string]$OutDir = "")

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

$Version = [regex]::Match((Get-Content pyproject.toml -Raw), 'version\s*=\s*"([^"]+)"').Groups[1].Value
if (-not $Version) { throw "pyproject.toml 里没读到 version" }
if (-not $OutDir) { $OutDir = Join-Path $root '_dist' }
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

$name = "PigHoush-Tela-$Version"
$pkg  = Join-Path $OutDir $name
$zip  = Join-Path $OutDir "PigHoush-Tela-Win-$Version-full.zip"

# 1. 解释器版本：以 .venv 为准（没有 .venv 就没法复现依赖，直接停）
$verify = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $verify)) {
  throw "缺 .venv：先 python -m venv .venv，再 pip install -r requirements.txt"
}
$pyver = (& $verify -c "import sys;print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')").Trim()
Write-Host "打包版本 v$Version，运行时 Python $pyver"

$cache = Join-Path $OutDir '.cache'
New-Item -ItemType Directory -Path $cache -Force | Out-Null
$embed = Join-Path $cache "python-$pyver-embed-amd64.zip"
if (-not (Test-Path -LiteralPath $embed)) {
  $url = "https://www.python.org/ftp/python/$pyver/python-$pyver-embed-amd64.zip"
  Write-Host "下载 $url"
  & curl.exe -fL --retry 3 --noproxy '*' -o $embed $url
  if ($LASTEXITCODE -ne 0) { Remove-Item $embed -ErrorAction SilentlyContinue; throw "下载失败：$url" }
}

# 2. 清空重建
if (Test-Path -LiteralPath $pkg) { Remove-Item -LiteralPath $pkg -Recurse -Force }
New-Item -ItemType Directory -Path $pkg -Force | Out-Null

# 3. 运行时：解压 + 开 site + 加包根到 sys.path
$rt = Join-Path $pkg 'runtime\python'
Expand-Archive -LiteralPath $embed -DestinationPath $rt -Force
$tag = 'python' + $pyver.Substring(0, $pyver.LastIndexOf('.')).Replace('.', '')   # python313
$pth = Join-Path $rt "$tag._pth"
# `..\..` 是包根：嵌入式解释器按 exe 所在目录解析 _pth 里的相对路径
$body = "$tag.zip`n.`nLib\site-packages`n..\..`n`nimport site`n"
[IO.File]::WriteAllText($pth, $body, [Text.UTF8Encoding]::new($false))
robocopy (Join-Path $root '.venv\Lib\site-packages') (Join-Path $rt 'Lib\site-packages') /E /XD __pycache__ /NFL /NDL /NJH /NJS /np | Out-Null

# 4. 代码、文档、脚本
foreach ($d in 'app', 'web', 'tools', 'docs', 'tests') {
  robocopy $d (Join-Path $pkg $d) /E /XD __pycache__ .pytest_cache .fixture /XF *.bak *.pyc /NFL /NDL /NJH /NJS /np | Out-Null
}
$files = @(
  'run_tela.py', 'requirements.txt', 'requirements.lock.txt', 'requirements-dev.txt', 'pyproject.toml',
  'README.md', 'CHANGELOG.md', 'LICENSE', 'THIRD-PARTY.md', 'SECURITY.md', 'CONTRIBUTING.md',
  '.gitignore', '.gitattributes', '.editorconfig', '启动 PigHoush Tela.bat', '停止 PigHoush Tela.bat'
)
Copy-Item $files $pkg -Force

# 5. 使用说明（版本号与运行时版本写进去，不靠人手改）
$tpl = Join-Path $root 'tools\portable-使用说明.txt'
$text = [IO.File]::ReadAllText($tpl, [Text.UTF8Encoding]::new($false))
$text = $text.Replace('{{VERSION}}', $Version).Replace('{{PYVER}}', $pyver)
[IO.File]::WriteAllText((Join-Path $pkg '使用说明.txt'), $text, [Text.UTF8Encoding]::new($false))

# 6. 自检：这个运行时到底能不能 import 应用
$probe = & (Join-Path $rt 'python.exe') -c "import sys;sys.path.insert(0,r'$($pkg -replace '\\','/')');import app.settings as s;print(s.VERSION)"
if ("$probe".Trim() -ne $Version) { throw ('运行时自检失败：读到的版本是 ' + "$probe") }
Write-Host "运行时自检通过：$probe"

# 7. 打包（tar.exe 的 -a 按扩展名选 zip，比 Compress-Archive 快很多）
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
& tar.exe -a -c -f $zip -C $OutDir $name
if ($LASTEXITCODE -ne 0) { throw "打包失败：$zip" }
$mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Host "完成：$zip（$mb MB）"

# 8. update 包：同一套代码，不带 runtime / 引擎 / 数据，只给已有安装的人升版本
$ustage = Join-Path $OutDir '.update-stage'
$uname = "PigHoush-Tela-$Version"
$udir = Join-Path $ustage $uname
$uzip = Join-Path $OutDir "PigHoush-Tela-$Version-update.zip"
if (Test-Path -LiteralPath $ustage) { Remove-Item -LiteralPath $ustage -Recurse -Force }
New-Item -ItemType Directory -Path $udir -Force | Out-Null
foreach ($d in 'app', 'web', 'tools', 'docs', 'tests') {
  robocopy (Join-Path $pkg $d) (Join-Path $udir $d) /E /NFL /NDL /NJH /NJS /np | Out-Null
}
Copy-Item $files $udir -Force
Copy-Item (Join-Path $pkg '使用说明.txt') $udir -Force
if (Test-Path -LiteralPath $uzip) { Remove-Item -LiteralPath $uzip -Force }
& tar.exe -a -c -f $uzip -C $ustage $uname
if ($LASTEXITCODE -ne 0) { throw "打包失败：$uzip" }
Remove-Item -LiteralPath $ustage -Recurse -Force
$umb = [math]::Round((Get-Item $uzip).Length / 1MB, 1)
Write-Host "完成：$uzip（$umb MB）"

# 9. 校验清单：两个包各一行，附在发行版里，避免弱网传坏没人发现
$sha = Join-Path $OutDir 'SHA256.txt'
$lines = @(
  "$((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower())  $(Split-Path $zip -Leaf)",
  "$((Get-FileHash -LiteralPath $uzip -Algorithm SHA256).Hash.ToLower())  $(Split-Path $uzip -Leaf)"
)
[IO.File]::WriteAllText($sha, ($lines -join "`n") + "`n", [Text.UTF8Encoding]::new($false))
Write-Host "完成：$sha"
