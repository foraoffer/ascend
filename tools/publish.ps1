# ASCEND — 推送到 GitHub
# 由 publish.cmd 调用：powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish.ps1
# 这一段逻辑放在 PowerShell 里而不是 .cmd 里，是因为 cmd 按 GBK 解析批处理，
# 某些 UTF-8 汉字的尾字节是 0x7C（'|'），会把一行撕成两条命令。

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

function Line($ch = '-') { Write-Host ($ch * 60) }
function OK($m) { Write-Host $m -ForegroundColor Green }
function Warn($m) { Write-Host $m -ForegroundColor Yellow }
function Bad($m) { Write-Host $m -ForegroundColor Red }

Clear-Host
Line '='
Write-Host '  ASCEND  —  推送到 GitHub'
Line '='
Write-Host ''
Write-Host '前提：你已经在 GitHub 网页上建好一个【空的】公开仓库' -ForegroundColor Cyan
Write-Host '      名字叫 ascend，不要勾 README / .gitignore / license' -ForegroundColor Cyan
Write-Host ''
Write-Host '第一次推送会弹浏览器让你登录，点绿色 Authorize 即可。'
Line
Write-Host ''

# --- 1. 确认是 git 仓库 ---
git rev-parse --is-inside-work-tree 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Bad '这个文件夹不是 git 仓库，或者没装 git。'
    Write-Host "当前目录：$root"
    Read-Host '按回车退出'
    exit 1
}

# --- 2. 问用户名 ---
$input1 = Read-Host '请输入你的 GitHub 用户名（只填名字，不要整条网址）'
if ([string]::IsNullOrWhiteSpace($input1)) {
    Bad '没输入用户名，退出。'
    Read-Host '按回车退出'
    exit 1
}
$input1 = $input1.Trim() -replace '\s', ''

if ($input1 -match '^https?://') {
    $url = $input1 -replace '\.git$', '.git'
    $shown = $input1
} else {
    $url = "https://github.com/$input1/ascend.git"
    $shown = $input1
}

Write-Host ''
Write-Host "远端地址：$url" -ForegroundColor Cyan
Write-Host ''

# --- 3. 配 remote（可重复运行） ---
git remote remove origin 2>$null | Out-Null
git remote add origin $url
if ($LASTEXITCODE -ne 0) {
    Bad 'git remote add 失败。'
    Read-Host '按回车退出'
    exit 1
}

# --- 4. 推送 ---
Write-Host '正在推送 main 分支（浏览器弹窗请授权）…'
Write-Host ''
git push -u origin main
$pushCode = $LASTEXITCODE

if ($pushCode -ne 0) {
    Line
    Bad '推送失败。'
    Write-Host ''
    Write-Host '按顺序排查：'
    Write-Host '  1) 仓库还没建 —— 去 https://github.com/new 建一个叫 ascend 的空仓库，'
    Write-Host '     千万别勾 "Add a README file"，否则会有冲突。'
    Write-Host '  2) 用户名或仓库名不对 —— 注意大小写，仓库名必须是 ascend。'
    Write-Host '  3) 授权弹窗被关掉了 —— 重新运行本脚本，弹窗里点 Authorize。'
    Write-Host '  4) 想用别的仓库名 —— 先把网址整条复制过来，粘在用户名那一步，'
    Write-Host '     脚本会直接用它。'
    Line
    Read-Host '按回车退出'
    exit 1
}

# --- 5. 推标签 ---
Write-Host ''
Write-Host '正在推送标签 v0.1.0 …'
git push origin --tags
if ($LASTEXITCODE -ne 0) {
    Warn '（标签推送失败，不影响代码；之后可手动 git push origin --tags）'
}

# --- 6. 收尾 ---
Write-Host ''
Line '='
OK '  完成'
if ($shown -match '^https?://') {
    Write-Host "  仓库：$shown"
} else {
    Write-Host "  仓库：https://github.com/$shown/ascend"
}
Line '='
Write-Host ''
Read-Host '按回车退出'
exit 0
