param([ValidateSet("en", "zh-CN", "system")][string]$Language)

$ErrorActionPreference = "SilentlyContinue"
$dir = Join-Path $env:USERPROFILE ".prompt-optimizer"
$configFile = if ($env:PROMPT_OPT_CONFIG) { $env:PROMPT_OPT_CONFIG } else { Join-Path $dir "config.json" }
$src = Join-Path $PSScriptRoot "prompt_optimizer_clipboard.py"
$cachePath = if ($env:PROMPT_OPT_CACHE) { $env:PROMPT_OPT_CACHE } else { Join-Path $dir "result_cache.json" }
$log = if ($env:PROMPT_OPT_LOG) { $env:PROMPT_OPT_LOG } else { Join-Path $dir "runs.log" }
if (-not $Language -and (Test-Path -LiteralPath $configFile)) {
    $Language = (Get-Content -LiteralPath $configFile -Raw -Encoding UTF8 | ConvertFrom-Json).language
}
if ($Language -eq "system") {
    $Language = if ([Globalization.CultureInfo]::CurrentUICulture.Name -like "zh*") { "zh-CN" } else { "en" }
}
$resources = @{
    "en" = @{
        Title = "Prompt Optimizer status"
        Process = "[1] Optimizer process"
        Running = "    Running   PID {0}"
        Stopped = "    Stopped"
        Prediction = "[2] Next-message prediction (predict.py)"
        PredictionPresent = "    Module available. Start prediction manually with Ctrl+Shift+Alt+I."
        PredictionMissing = "    The application references predict.py and the file is missing."
        PredictionUnused = "    The application does not reference the prediction module."
        Cache = "[3] Rewrite cache"
        Entries = "    {0} entries, {1} KB"
        Recent = "    Latest write {0:yyyy-MM-dd HH:mm}"
        CacheHint = "    A matching rewrite can reuse the cached result."
        CacheMissing = "    No cache file yet."
        Activity = "[4] Recent activity (last 5 entries)"
        Empty = "    No entries"
        Footer = " Prediction uses a model only when manually triggered while enabled."
    }
    "zh-CN" = @{
        Title = "Prompt Optimizer 状态"
        Process = "[1] 优化器进程"
        Running = "    运行中   PID {0}"
        Stopped = "    未运行"
        Prediction = "[2] 下一句预测 (predict.py)"
        PredictionPresent = "    模块可用。按 Ctrl+Shift+Alt+I 手动请求预测。"
        PredictionMissing = "    主程序引用了预测模块，但缺少 predict.py。"
        PredictionUnused = "    主程序未引用预测模块。"
        Cache = "[3] 改写结果缓存"
        Entries = "    条目 {0} 条，{1} KB"
        Recent = "    最近写入 {0:yyyy-MM-dd HH:mm}"
        CacheHint = "    改写请求匹配时可使用缓存结果。"
        CacheMissing = "    尚无缓存文件。"
        Activity = "[4] 最近活动（最后 5 条）"
        Empty = "    无记录"
        Footer = " 开启预测后，手动触发才会调用模型。"
    }
}
$text = if ($Language -eq "en") { $resources.en } else { $resources["zh-CN"] }

Write-Host "============================================" -ForegroundColor Cyan
Write-Host $text.Title -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

Write-Host $text.Process
$procs = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -in @("python.exe", "pythonw.exe") -and
        $_.CommandLine -match [regex]::Escape($src)
}
if ($procs) {
    $launchers = @($procs.ParentProcessId)
    foreach ($p in $procs) {
        if ($p.ProcessId -notin $launchers) {
            Write-Host ($text.Running -f $p.ProcessId) -ForegroundColor Green
        }
    }
} else {
    Write-Host $text.Stopped -ForegroundColor Yellow
}

Write-Host ""
Write-Host $text.Prediction
# predict.py 不是 import 进来的，是按路径用 importlib 懒加载，所以查文件名引用而不是 import 语句。
$referenced = Select-String -Path $src -Pattern 'predict\.py|import predict' -Quiet
$predictExists = Test-Path -LiteralPath (Join-Path $PSScriptRoot "predict.py")
if ($referenced -and $predictExists) {
    Write-Host $text.PredictionPresent -ForegroundColor Green
} elseif ($referenced) {
    Write-Host $text.PredictionMissing -ForegroundColor Yellow
} else {
    Write-Host $text.PredictionUnused -ForegroundColor Green
}

Write-Host ""
Write-Host $text.Cache
if (Test-Path $cachePath) {
    $cache = Get-Content $cachePath -Raw -Encoding UTF8 | ConvertFrom-Json
    $n = @($cache.entries.PSObject.Properties).Count
    $size = [math]::Round((Get-Item $cachePath).Length / 1KB, 1)
    Write-Host ($text.Entries -f $n, $size) -ForegroundColor Green
    if ($n -gt 0) {
        $newest = $cache.entries.PSObject.Properties |
            ForEach-Object { $_.Value } |
            Sort-Object { [double]$_.ts } -Descending |
            Select-Object -First 1
        if ($newest.ts) {
            $when = [DateTimeOffset]::FromUnixTimeSeconds([long]$newest.ts).LocalDateTime
            Write-Host ($text.Recent -f $when)
        }
    }
    Write-Host $text.CacheHint -ForegroundColor DarkGray
} else {
    Write-Host $text.CacheMissing -ForegroundColor Yellow
}

Write-Host ""
Write-Host $text.Activity
$lines = Get-Content $log -Encoding UTF8 | Select-String "optimized:|predict:|candidates ready|cache hit" | Select-Object -Last 5
if ($lines) {
    foreach ($l in $lines) { Write-Host ("    " + $l.Line) }
} else {
    Write-Host $text.Empty
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host $text.Footer
Write-Host "============================================" -ForegroundColor Cyan
