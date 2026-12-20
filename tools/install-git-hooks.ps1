#!/usr/bin/env pwsh
# 安装提交身份闸门：把 tools/git-hooks/ 下的钩子装进当前仓库的 .git/hooks。
# 作用：拒绝占位 / 伪造邮箱的提交与推送，避免提交被 GitHub 归到别人账号。
# 用法：powershell -ExecutionPolicy Bypass -File tools/install-git-hooks.ps1
#      （在仓库根目录执行；钩子只影响本机这个 clone，换 clone 需重装）

$ErrorActionPreference = 'Stop'

$root = (& git rev-parse --show-toplevel) 2>$null
if (-not $root) { throw '不在 git 仓库内，无法安装钩子。' }
$root = $root.Trim()

$src = Join-Path $root 'tools/git-hooks'
$dst = Join-Path $root '.git/hooks'
if (-not (Test-Path -LiteralPath $src)) { throw "找不到钩子模板目录：$src" }
if (-not (Test-Path -LiteralPath $dst)) { throw "找不到钩子目录：$dst" }

$hookNames = @('pre-commit', 'pre-push', 'commit-msg')
$utf8 = New-Object System.Text.UTF8Encoding($false)

foreach ($name in $hookNames) {
    $from = Join-Path $src $name
    $to = Join-Path $dst $name
    if (-not (Test-Path -LiteralPath $from)) { Write-Output "跳过 $name（模板不存在）"; continue }
    # 统一成 LF、无 BOM：钩子由 Git 自带的 sh 执行，BOM 会导致首行 shebang 失效
    $text = [IO.File]::ReadAllText($from) -replace "`r`n", "`n" -replace "`r", "`n"
    [IO.File]::WriteAllText($to, $text, $utf8)
    Write-Output "已安装：.git/hooks/$name"
}

$email = (& git config --get user.email) 2>$null
$name2 = (& git config --get user.name) 2>$null
Write-Output ""
Write-Output "当前提交身份：$name2 <$email>"
if (-not $email) {
    Write-Output "注意：user.email 为空，请先设置：git config --local user.email <GitHub 上验证过的邮箱>"
} elseif ($email -match 'example\.com|\.local$|@localhost$|localdomain') {
    Write-Output "注意：user.email 看起来是占位地址，任何提交都会被钩子拒绝，请先改掉。"
} else {
    Write-Output "身份看起来正常，可以提交。"
}
Write-Output ""
Write-Output "提交签名（DCO）：commit-msg 钩子要求每条提交带 Signed-off-by，提交时用 git commit -s。"
