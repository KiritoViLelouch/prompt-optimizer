## Windows 离线复跑

本轮执行目录为 `C:\Users\o\.codex\worktrees\overlay-fidelity-astra\prompt-optimizer`。独立 venv 含完整 PySide6 6.8.3（QtWidgets、QtSvg、Addons、Essentials、shiboken6）、uiautomation、Pillow、NumPy 和 psutil。像素计算依赖限于 QA 工具。手工预览由 CMD 使用同目录的 pythonw 启动。每次打开空白临时配置，关闭后移除。无需停止其他版本。

```powershell
Set-Location -LiteralPath 'C:\Users\o\.codex\worktrees\overlay-fidelity-astra\prompt-optimizer'
$py=(Resolve-Path '.venv/Scripts/python.exe').Path
$lab='tools/visual_fidelity'
$out='design/overlay-fidelity'
$env:PYTHONUTF8='1'
Get-FileHash -Algorithm SHA256 -LiteralPath 'design/reference/02-Compact-Overlay.png'
& $py "$lab/reference.py"
& $py "$lab/fit_rims.py"
& $py "$lab/capture_overlay.py" --out "$out/acceptance" --performance
& $py "$lab/compare_overlay.py" --capture "$out/acceptance" --dpr 1.75
& $py "$lab/font_matrix.py"
& $py "$lab/adapt.py" --out "$out/acceptance/R2-native" --dpr 1.75 --images
& $py "$lab/smoke_preview.py" --out "$out/acceptance/preview-smoke.json"
& $py "$lab/native_input.py" --harness 'C:/Users/o/Documents/ChatGPT/prompt-optimizer/windows-v21-acceptance/native-retest' --out "$out/acceptance/native-input.json"
```

`native_input.py` 复用本机已有的受控跨进程 Windows 验收工具，会先保全剪贴板，只点击夹具进程拥有的窗口。深浅背景和纹理只在当前原生捕获夹具的私有绘制面中出现。产品不会读取桌面影像。本轮首轮档案位于 baseline，第二、三次实机对照位于 rounds/M1 和 rounds/M2。指向未修改的 PR #15 工作树可以重新采集修改前的程序，示例如下。重新复跑可选择新的输出目录保留本次所有证据。

```powershell
$env:FIDELITY_SOURCE_ROOT='C:/Users/o/.codex/worktrees/prompt-optimizer-v21-windows/prompt-optimizer'
& $py "$lab/capture_overlay.py" --out "$out/baseline-rerun" --performance
Remove-Item Env:FIDELITY_SOURCE_ROOT
& $py "$lab/compare_overlay.py" --capture "$out/baseline-rerun" --dpr 1.75
$desktop='C:/Users/o/Documents/ChatGPT/prompt-optimizer/windows-v21-acceptance/desktop_qa.py'
& $py $desktop "$out/acceptance/offline-full.log" 180 $py -m unittest discover -s tests -v
$env:GIT_CONFIG_COUNT='0'
& $py tests/benchmark_2_0.py --output "$out/acceptance/offline-replay.json"
Remove-Item Env:GIT_CONFIG_COUNT
$env:QT_QPA_PLATFORM='offscreen'
foreach ($ratio in @('1','1.25','1.5','2')) {
  $env:QT_SCALE_FACTOR=$ratio
  & $py "$lab/adapt.py" --out "$out/acceptance/simulated-$ratio" --dpr $ratio
}
Remove-Item Env:QT_SCALE_FACTOR,Env:QT_QPA_PLATFORM
& $py "$lab/measure_acceptance.py"
& $py scripts/check_ui_locales.py
```

离线回放的 Git 子进程仅仅读取旧基线源和 HEAD。该单次本地进程使用 GIT_CONFIG_COUNT=0，避免现有 Python 测试夹具恢复系统环境时丢失一个空值导致 git rev-parse 报错。基线、当前 UI 每版本三组交错性能测试使用同一个 `desktop_qa.py`，在 `capture_overlay.py --qt-only --performance` 下分别设置 FIDELITY_SOURCE_ROOT，保留 performance 目录中每次的原始 JSON。

## 变更范围

原有语言检查器会把中英文相同的数字计数“0 / 500”误判为缺少中文，此问题也在未改的 PR #15 基线上复现。语言检查器现在仅允许无文字的相同格式，仍然校验占位符及各语言的正文。最终 210 个双语键、8 个镜像章节和本地 SVG 引用检查通过。

日常两态的控制逻辑在 `src/ui/qt/picker.py`。专属排版和实体按钮绘制在 `overlay_skin.py`，低频玻璃与九切片缓存位于 `overlay_material.py` 和 `assets/overlay-*.png`。`components.py` 仅对专属固定／关闭图标做光学对准，`icons.py` 增加这些 SVG 轮廓，`src/ui_strings.py` 增加展开提示与按钮文案。既有 Qt 回归改为从可见铅笔与菜单收起；新脚本在 `tools/visual_fidelity/`。环境规范、资产出处、无损证据均在本目录。四种非主比例用离屏模拟，主档和黑白底透光证据均来自 Windows 原生桌面。
