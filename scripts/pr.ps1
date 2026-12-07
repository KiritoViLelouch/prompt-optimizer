# Prompt Optimizer — 一键提 PR
#
# 用法：
#   .\scripts\pr.ps1 -Message "feat: 支持自定义回答数量"
#   .\scripts\pr.ps1 -Message "fix: 浮窗在六条时不越界" -Title "浮窗越界修复"
#
# 做的事：检查登录 → 建分支 → 提交 → 推送 → 开 PR。
# 不登录会直接停下来提示，不会静默失败。

param(
    [Parameter(Mandatory = $true)]
    [string]$Message,

    [string]$Title = "",
    [string]$Base = "main"
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Push-Location $repo
try {
    # ---- 1. 环境检查
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
        Write-Host "缺少 GitHub CLI。装它：winget install GitHub.cli" -ForegroundColor Red
        return
    }
    gh auth status *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "尚未登录 GitHub。" -ForegroundColor Yellow
        Write-Host "请先运行：" -ForegroundColor Yellow
        Write-Host "    gh auth login" -ForegroundColor Cyan
        Write-Host ""
        Write-Host "登录完成后再执行本脚本。" -ForegroundColor Yellow
        return
    }

    # ---- 2. 有没有东西可提交
    $dirty = git status --porcelain
    if (-not $dirty) {
        Write-Host "工作区没有改动，无需提交。" -ForegroundColor Yellow
        return
    }

    # ---- 3. 密钥与运行时文件不该被带进去
    $blocked = @(".gokey", ".gemini_key", "config.json", "runs.log", "history.jsonl")
    foreach ($f in $dirty) {
        foreach ($b in $blocked) {
            if ($f -like "*$b*") {
                Write-Host "拒绝提交：$f（属于本地运行时数据或密钥）" -ForegroundColor Red
                return
            }
        }
    }

    # ---- 4. 分支
    $current = git rev-parse --abbrev-ref HEAD
    if ($current -eq $Base) {
        $slug = ($Message -replace "^[a-z]+:\s*", "" -replace "[^\w\u4e00-\u9fa5]+", "-").Trim("-")
        if ($slug.Length -gt 40) { $slug = $slug.Substring(0, 40).Trim("-") }
        $stamp = Get-Date -Format "MMdd-HHmm"
        $branch = "feat/$slug-$stamp"
        git checkout -q -b $branch
        Write-Host "新建分支：$branch" -ForegroundColor Cyan
    } else {
        $branch = $current
        Write-Host "沿用当前分支：$branch" -ForegroundColor Cyan
    }

    # ---- 5. 提交与推送
    git add -A
    git commit -q -m $Message
    Write-Host "已提交：$Message" -ForegroundColor Green

    git push -q -u origin HEAD
    Write-Host "已推送：$branch" -ForegroundColor Green

    # ---- 6. 开 PR
    if (-not $Title) { $Title = $Message }
    $body = @"
## 改了什么

$Message

## 验证

- [ ] 已跑 ``python -m py_compile src\prompt_optimizer_clipboard.py``
- [ ] 已在真机上触发过一次改写
- [ ] 没有提交任何密钥或运行时文件
"@
    $url = gh pr create --base $Base --head $branch --title $Title --body $body
    Write-Host ""
    Write-Host "PR 已创建：$url" -ForegroundColor Green
}
finally {
    Pop-Location
}
