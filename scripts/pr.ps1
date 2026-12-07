# Prompt Optimizer — 一键提 PR
#
# 用法：
#   .\scripts\pr.ps1 -Message "feat: 支持自定义回答数量"
#   .\scripts\pr.ps1 -Message "fix: 浮窗越界" -Title "浮窗越界修复"
#
# 做的事：检查登录 → 建分支 → 提交 → 推送 → 开 PR。
# 未登录、密钥泄露风险、无事可做，都会明确停下提示，不静默失败。
#
# 注意：本文件必须以 UTF-8 BOM 保存。Windows PowerShell 5.1 读无 BOM 的
# UTF-8 脚本会按 ANSI 解析，中文全部乱码。

param(
    [Parameter(Mandatory = $true)]
    [string]$Message,

    [string]$Title = "",
    [string]$Base = "main"
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Push-Location $repo

function Fail($text) {
    Write-Host ""
    Write-Host $text -ForegroundColor Yellow
    Write-Host ""
    Pop-Location
    exit 0
}

try {
    # ---- 1. 工具与登录
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
        Fail "缺少 GitHub CLI。装它：winget install GitHub.cli"
    }
    gh auth status *> $null
    if ($LASTEXITCODE -ne 0) {
        Fail "尚未登录 GitHub。请先运行：`n`n    gh auth login`n`n登录完成后再执行本脚本。"
    }

    # ---- 2. 有没有东西可提交（含未跟踪、已暂存、已修改）
    $dirty = @(git status --porcelain)
    if ($dirty.Count -eq 0) {
        Fail "工作区没有改动，无需提交。"
    }

    # ---- 3. 密钥与运行时文件不该被带进去
    $blocked = @(".gokey", ".gemini_key", "config.json", "runs.log", "history.jsonl", "model_stats.json")
    foreach ($line in $dirty) {
        $path = $line.Substring(3).Trim()
        foreach ($b in $blocked) {
            if ($path -like "*$b") {
                Fail "拒绝提交：$path`n属于本地密钥或运行时数据，已在 .gitignore 中，请检查是否被强制加入。"
            }
        }
    }

    # ---- 4. 分支
    $current = git rev-parse --abbrev-ref HEAD
    if ($current -eq $Base) {
        $slug = $Message -replace "^[a-zA-Z]+:\s*", ""
        $slug = $slug -replace "[^\w\u4e00-\u9fa5]+", "-"
        $slug = $slug.Trim("-")
        if ($slug.Length -gt 36) { $slug = $slug.Substring(0, 36).Trim("-") }
        $branch = "feat/$slug-" + (Get-Date -Format "MMdd-HHmm")
        git checkout -q -b $branch
        Write-Host "新建分支：$branch" -ForegroundColor Cyan
    }
    else {
        $branch = $current
        Write-Host "沿用当前分支：$branch" -ForegroundColor Cyan
    }

    # ---- 5. 提交与推送
    git add -A
    git commit -q -m $Message
    if ($LASTEXITCODE -ne 0) { Fail "提交失败，请检查上面的 git 输出。" }
    Write-Host "已提交：$Message" -ForegroundColor Green

    git push -q -u origin HEAD
    Write-Host "已推送：$branch" -ForegroundColor Green

    # ---- 6. 开 PR（已有就报地址，不报错）
    $existing = gh pr list --head $branch --state open --json url --jq ".[0].url" 2>$null
    if ($existing) {
        Write-Host ""
        Write-Host "该分支已有打开的 PR（已用新提交更新）：$existing" -ForegroundColor Green
        return
    }

    if (-not $Title) { $Title = $Message }
    $bodyPath = Join-Path $repo ".pr-body.tmp.md"
    $body = @"
## 改了什么

$Message

## 验证

- [ ] ``python -m py_compile src\prompt_optimizer_clipboard.py`` 通过
- [ ] 已在真机上触发过一次改写
- [ ] 没有提交任何密钥或运行时文件
"@
    [System.IO.File]::WriteAllText($bodyPath, $body, (New-Object System.Text.UTF8Encoding($false)))
    try {
        $url = gh pr create --base $Base --head $branch --title $Title --body-file $bodyPath
        Write-Host ""
        Write-Host "PR 已创建：$url" -ForegroundColor Green
    }
    finally {
        Remove-Item $bodyPath -Force -ErrorAction SilentlyContinue
    }
}
catch {
    Write-Host ""
    Write-Host ("出错：" + $_.Exception.Message) -ForegroundColor Red
}
finally {
    Pop-Location
}
