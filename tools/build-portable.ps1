<# 打 Windows 便携包（full）：应用代码 + 嵌入式 Python + 预装依赖 + 使用说明。

  口径（改之前先看 THIRD-PARTY.md）：
  - -WithEngine 时把 engine\ 的干净部分（tela.exe / dll / assets / presets / ffmpeg / cublasLt）
    一起打进去，并附 docs\licenses\tela-BUSL-1.1.txt；不带开关则出轻包，引擎由使用者自取
  - _backup_* 是升级留的旧引擎备份，一律不打包
  - 不含 models\ —— 权重约 90 GB，界面里下或指已有 ComfyUI 目录
  - 运行时版本必须与 .venv 的解释器一致：site-packages 里的 .pyd 是 cpXX ABI 绑定的，
    换大版本直接 import 失败

  用法：pwsh -File tools\build-portable.ps1 [-OutDir _dist] [-WithEngine]
        （版本号自动读 pyproject；发布用 -WithEngine 出单包）
#>
param([string]$OutDir = "", [switch]$WithEngine)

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

# 4.5 引擎（可选）：只拷跑片必需的文件，跳过 _backup_* 与日志
$engVer = ''
if ($WithEngine) {
  $engSrc = Join-Path $root 'engine'
  if (-not (Test-Path -LiteralPath (Join-Path $engSrc 'tela.exe'))) { throw 'engine\tela.exe 不存在，没法出单包' }
  $engDst = Join-Path $pkg 'engine'
  New-Item -ItemType Directory -Path $engDst -Force | Out-Null
  $engFiles = @('tela.exe', 'tela.dll', 'avcodec-59.dll', 'avformat-59.dll', 'avutil-57.dll',
                'cublasLt64_13.dll', 'cudart64_13.dll', 'ffmpeg.exe', 'ffprobe.exe')
  foreach ($f in $engFiles) {
    $src = Join-Path $engSrc $f
    if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination $engDst -Force }
    else { Write-Host "引擎缺件，跳过：$f" }
  }
  foreach ($d in @('assets', 'presets')) {
    $srcDir = Join-Path $engSrc $d
    if (Test-Path -LiteralPath $srcDir) {
      # /XD $d 排除「目录里再套同名目录」：engine\assets\assets 这类是历史打包误拷回来的，
      # 不排会把 tokenizer 与 presets 各打两份进包（1.0.2 就带着这份脏，实测 15 条目 / 14.8 MB）
      robocopy $srcDir (Join-Path $engDst $d) /E /XD $d /NFL /NDL /NJH /NJS /np | Out-Null
    }
  }
  Copy-Item -LiteralPath (Join-Path $root 'docs\licenses\tela-BUSL-1.1.txt') (Join-Path $engDst 'LICENSE-tela.txt') -Force
  try {
    $raw = & (Join-Path $engDst 'tela.exe') --version 2>$null
    if ($raw) { $engVer = [regex]::Match(("$raw".Trim()), '\d+\.\d+\.\d+').Value }
  } catch { $engVer = '' }
  Write-Host "已打入引擎：$(if ($engVer) { $engVer } else { '版本未读到' })"
}

# 5. 使用说明（版本号与运行时版本写进去，不靠人手改）
if ($WithEngine) {
  $engVerText = if ($engVer) { $engVer } else { '0.5.2x' }
  $engBlock = "- engine\                        tela $engVerText 引擎 + ffmpeg + cublasLt + assets\ + presets\（已随包）"
  $engLic = 'tela 引擎 BUSL-1.1（随包附 engine\LICENSE-tela.txt；个人与非商业可用，商业营收超过 100 万美元需另获许可）'
  $engStep = '包内已带引擎、ffmpeg、cublas，直接从第 2 步做环境体检。'
} else {
  $engBlock = '- 不含 engine\：引擎按 BUSL-1.1 由使用者自取（github.com/sfumato-ai/tela/releases 的 cu134 包）'
  $engLic = 'tela 引擎 BUSL-1.1（不随包，自行下载）'
  $engStep = '这一包不带引擎：把下载来的 tela-windows-x86_64-cu134 包解压到本目录的 engine\。'
}
$tpl = Join-Path $root 'tools\portable-使用说明.txt'
$text = [IO.File]::ReadAllText($tpl, [Text.UTF8Encoding]::new($false))
$text = $text.Replace('{{VERSION}}', $Version).Replace('{{PYVER}}', $pyver).
  Replace('{{ENGINE_BLOCK}}', $engBlock).Replace('{{ENGINE_LICENSE}}', $engLic).
  Replace('{{ENGINE_STEP}}', $engStep)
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

# 9.5 更新清单：Release 的 update.json（统一更新协议 schema=1），版本/大小/SHA256 与包一致
$manifest = Join-Path $OutDir 'update.json'
& $verify (Join-Path $root 'tools\build-update-json.py') `
  --repo 'PigHoush/PigHoush-Tela' --tool tela --layer webui `
  --version $Version --zip $uzip `
  --changelog (Join-Path $root 'CHANGELOG.md') --out $manifest
if ($LASTEXITCODE -ne 0) { throw "生成更新清单失败：$manifest" }
Write-Host "完成：$manifest"


# 10. 收尾：清打包中间物，只留产物（2026-12-27 加，见 CHANGELOG「整理」段）
# 解包树 $pkg 只是打包源，两个 zip 与 SHA256.txt 才是要留的；旧版本产物只留最近 2 版。
if (Test-Path -LiteralPath $pkg) {
  Remove-Item -LiteralPath $pkg -Recurse -Force
  Write-Host "清理：已删除解包树 $name"
}
if (Test-Path -LiteralPath $ustage) { Remove-Item -LiteralPath $ustage -Recurse -Force }
foreach ($pat in 'PigHoush-Tela-Win-*-full.zip', 'PigHoush-Tela-*-update.zip') {
  Get-ChildItem -LiteralPath $OutDir -File -Filter $pat | Sort-Object LastWriteTime -Descending |
    Select-Object -Skip 2 | ForEach-Object {
      Write-Host "清理：删除过期产物 $($_.Name)"
      Remove-Item -LiteralPath $_.FullName -Force
    }
}
