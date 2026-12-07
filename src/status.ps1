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
if (-not (Test-Path $src)) { $src = Join-Path (Split-Path -Parent $PSScriptRoot) "src\prompt_optimizer_clipboard.py" }
# predict.py 不是 import 进来的，是按路径用 importlib 懒加载，所以查文件名引用而不是 import 语句。
$referenced = Select-String -Path $src -Pattern 'predict\.py|import predict' -Quiet
$predictExists = Test-Path (Join-Path $dir "predict.py")
if (-not $predictExists) { $predictExists = Test-Path (Join-Path (Split-Path -Parent $PSScriptRoot) "src\predict.py") }
if ($referenced -and $predictExists) {
    Write-Host "    已接入 —— 按 Ctrl+Shift+Alt+I 才会调用，平时零消耗" -ForegroundColor Green
} elseif ($referenced) {
    Write-Host "    主程序引用了 predict，但找不到 predict.py" -ForegroundColor Yellow
} else {
    Write-Host "    主程序未引用 —— 不会运行，零 token 消耗" -ForegroundColor Green
}

Write-Host ""
Write-Host "[3] 改写结果缓存"
$cachePath = Join-Path $dir "result_cache.json"
if (Test-Path $cachePath) {
    $cache = Get-Content $cachePath -Raw -Encoding UTF8 | ConvertFrom-Json
    $n = @($cache.entries.PSObject.Properties).Count
    $size = [math]::Round((Get-Item $cachePath).Length / 1KB, 1)
    Write-Host ("    条目 {0} 条，{1} KB" -f $n, $size) -ForegroundColor Green
    if ($n -gt 0) {
        $newest = $cache.entries.PSObject.Properties |
            ForEach-Object { $_.Value } |
            Sort-Object { [double]$_.ts } -Descending |
            Select-Object -First 1
        if ($newest.ts) {
            $when = [DateTimeOffset]::FromUnixTimeSeconds([long]$newest.ts).LocalDateTime
            Write-Host ("    最近写入 {0:yyyy-MM-dd HH:mm}" -f $when)
        }
    }
    Write-Host "    相同原文 + 相同角度/详略/模型 会直接命中，不再调 API" -ForegroundColor DarkGray
} else {
    Write-Host "    尚无缓存文件（第一次改写后会生成）" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "[4] 最近活动（最后 5 条）"
$log = Join-Path $dir "runs.log"
$lines = Get-Content $log -Encoding UTF8 | Select-String "optimized:|predict:|candidates ready|cache hit" | Select-Object -Last 5
if ($lines) {
    foreach ($l in $lines) { Write-Host ("    " + $l.Line) }
} else {
    Write-Host "    无记录"
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host " predict 模块未加载 = 不消耗任何 token"
Write-Host "============================================" -ForegroundColor Cyan
