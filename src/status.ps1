# Prompt Optimizer 状态检查
$ErrorActionPreference = "SilentlyContinue"
$dir = Join-Path $env:USERPROFILE ".prompt-optimizer"

Write-Host "============================================" -ForegroundColor Cyan
Write-Host " Prompt Optimizer 状态" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

Write-Host "[1] 优化器进程"
$procs = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -eq "pythonw.exe" -and $_.CommandLine -like "*prompt_optimizer_clipboard*"
}
if ($procs) {
    foreach ($p in $procs) {
        Write-Host ("    运行中   PID {0}" -f $p.ProcessId) -ForegroundColor Green
    }
} else {
    Write-Host "    未运行" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "[2] 输入预测 (predict.py)"
$src = Join-Path $dir "prompt_optimizer_clipboard.py"
$imported = Select-String -Path $src -Pattern "^import predict|^from predict" -Quiet
if ($imported) {
    Write-Host "    主程序引用了 predict 模块 —— 可能在运行" -ForegroundColor Yellow
} else {
    Write-Host "    主程序未引用 —— 不会运行，零 token 消耗" -ForegroundColor Green
}

Write-Host ""
Write-Host "[3] 最近活动（最后 5 条）"
$log = Join-Path $dir "runs.log"
$lines = Get-Content $log -Encoding UTF8 | Select-String "optimized:|predict:|candidates ready" | Select-Object -Last 5
if ($lines) {
    foreach ($l in $lines) { Write-Host ("    " + $l.Line) }
} else {
    Write-Host "    无记录"
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host " predict 模块未加载 = 不消耗任何 token"
Write-Host "============================================" -ForegroundColor Cyan
