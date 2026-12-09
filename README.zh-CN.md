<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/shared/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/readme/shared/banner-light.svg">
  <img src="assets/readme/shared/banner-light.svg" width="864" alt="Prompt Optimizer 的终端提示符与闪光标志">
</picture>

# Prompt Optimizer

**让想法在原处成形。**

让随手写下的想法，原地变成更好的提示词。

<img src="assets/readme/shared/badge-platform.svg" alt="Windows 与 Python 3.10 或更高版本" height="30"> <img src="assets/readme/zh-CN/badge-project.svg" alt="支持多个模型 · MIT 许可证" height="30">

[快速上手](#快速上手) · [功能](#功能) · [配置](#模型与配置) · [English](README.md)

</div>

Prompt Optimizer 是为经常给 AI 助手写提示词的人设计的 Windows 桌面工具。在编辑器或聊天窗口选中草稿，按 **Ctrl+Shift+Alt+P**，就能比较多个改写版本，并把选中的版本复制或粘贴回当前输入框。

<picture>
  <source media="(max-width: 560px)" srcset="assets/readme/zh-CN/workflow-compact.svg">
  <img src="assets/readme/zh-CN/workflow.svg" width="864" alt="工作流示意。发布说明审阅草稿经并行生成，得到模型 A 的简明版和模型 B 的详细版。每条均可复制或替换。">
</picture>

*工作流示意。虚构草稿「看看发布说明……」可改写为「审阅发布说明，标出表述含糊的变更」，或进一步要求按影响归类并建议修改。*

## 功能

想法没写完时，反复改写容易丢掉原意。可以把草稿留在原来的输入框里，直接比较几种补完方式。

<table>
  <tr>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-optimize.svg" alt="" width="24" height="24"><br><strong>一键优化</strong><br>选中草稿，在当前应用里按热键或鼠标侧键。</td>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-parallel.svg" alt="" width="24" height="24"><br><strong>并行候选</strong><br>一次最多生成六种改写角度。候选随文字流式更新，新配置默认生成一条 Quick Enhance 候选。</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-controls.svg" alt="" width="24" height="24"><br><strong>逐候选选模型</strong><br>每张卡片可单独指定模型和详略，也可沿用全局设置。</td>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-editor.svg" alt="" width="24" height="24"><br><strong>留在当前应用</strong><br>在浮窗里比较，选一条复制到剪贴板或粘贴回当前编辑器。</td>
  </tr>
</table>

Quick Enhance 理清短种子和未完成草稿，保留明确约束及草稿语言。明确要求完整改写或在槽位选择详细时，使用 Deep Enhance。独立的下一句预测默认关闭。开启后，按 **Ctrl+Shift+Alt+I** 可根据本地最近的 Codex 或 dsh 会话请求一条建议。

候选浮窗的设计目标是保留编辑器焦点。「替换」会向当前活动目标发送粘贴操作，选择候选前请保持原编辑器和选区。可选浮动胶囊依赖 Windows UI Automation 和兼容的输入框。中段优化当前输入框，齿轮打开设置，语音区域会显示不可用状态。

<img src="assets/readme/zh-CN/capsule.svg" alt="浮动胶囊示意。左侧语音不可用，中段优化，右侧设置" width="400">

*浮动胶囊示意。*

在**设置 → 外观**中选择界面语言和深浅主题。语言设置只影响界面文字。

## 快速上手

准备可交互的 Windows 桌面、Git，以及 Python **3.10+**。桌面界面使用 PySide6 和 Qt Widgets。文档目标系统为 Windows 10 和 11。你需要此 GitHub 私库的访问权限，以及一个能访问所选模型的 OpenCode Go 账号和 API 密钥。默认配置只需一个提供商。

**1. 克隆源码并安装桌面界面。** 使用 Git Credential Manager 或现有 GitHub 凭据，让 Git 可以访问这个私库。

```powershell
git clone https://github.com/KiritoViLelouch/prompt-optimizer.git
Set-Location prompt-optimizer
python --version
python -m pip install -r requirements-qt.txt
python -c "from PySide6.QtCore import qVersion; print(qVersion())"
```

版本检查应输出 `6.8.3`。Windows 验收步骤和 Tk 回退方法见[迁移记录](docs/QT-MIGRATION.md)。

**2. 初始化本地文件。** 已有配置会原样保留。

```powershell
$state = Join-Path $env:USERPROFILE '.prompt-optimizer'
New-Item -ItemType Directory -Path $state -Force | Out-Null
$configFile = Join-Path $state 'config.json'
if (-not (Test-Path -LiteralPath $configFile)) {
    Copy-Item -LiteralPath '.\config\config.example.json' -Destination $configFile
}
```

**3. 在本地保存 OpenCode Go 密钥。** 密钥文件不存在时，按提示输入你自己的密钥，用它替代占位符 `<YOUR_OPENCODE_GO_KEY>`。保留默认 `gateway` 并选择账号可访问的 Go 模型。如果沿用旧配置，把活跃的槽位设为 Go 模型，或留空 `slot_models` 对应项来继承全局 Go 模型。

```powershell
$keyFile = Join-Path $state '.gokey'
if (-not (Test-Path -LiteralPath $keyFile)) {
    $key = Read-Host 'OpenCode Go API key' -AsSecureString
    $credential = [pscredential]::new('opencode', $key)
    [IO.File]::WriteAllText($keyFile, $credential.GetNetworkCredential().Password)
    Remove-Variable key, credential
}
```

密钥以明文保存在本机。请避开 Git 和共享备份。也可以[仅配置 Gemini](docs/RUNBOOK.md#后端切换)，此时全局模型和所有活跃槽位都需要路由到 Gemini。

**4. 启动并完成第一次优化。** 在仓库根目录运行。启动时会向全局模型发送一条简短的预热请求。

```powershell
python .\src\prompt_optimizer_clipboard.py
```

在临时编辑器里输入「审阅这份发布说明，标出表述含糊的变更。」选中文字，按 **Ctrl+Shift+Alt+P** 并等待候选出现。点**复制**将结果存入剪贴板，或点**替换**粘贴至当前输入框。在启动终端按 **Ctrl+C** 可停止进程。[运行手册](docs/RUNBOOK.md#启动)提供静默启动、状态检查及停止后台进程的方法。

## 工作原理

```mermaid
flowchart TD
    A["热键、鼠标侧键或悬浮芯片"] --> B["通过剪贴板取字<br/>检查长度及草稿意图"]
    B --> C["后台线程<br/>按已配置的槽位并行工作"]
    C --> D["查询缓存<br/>逐槽位使用模型及详略"]
    D -->|"未命中"| E["提供商端点<br/>流式返回改写"]
    D -->|"命中"| F["候选浮窗"]
    E --> F
    F --> G["复制或粘贴到当前输入框"]
```

芯片的改写按钮会先尝试全选输入框。热键和鼠标侧键会模拟复制，前台应用复制失败时可能读到原有剪贴板内容。请先选中看得见的草稿，并用临时输入框试用。

## 模型与配置

按 **Ctrl+Shift+Alt+O** 打开设置。也可直接编辑 `%USERPROFILE%\.prompt-optimizer\config.json`，保存后重启。模板默认使用 `opencode:gpt-6-luna`，生成**一条 Quick Enhance** 候选。已有配置保留槽位和详略。`slot_models` 和 `slot_verbosity` 的空项继承全局值。

| 设置 | 用途 |
| --- | --- |
| `model`、`slot_models` | 全局模型和逐候选覆盖 |
| `candidates`、`verbosity`、`slot_verbosity` | 1–6 条候选，以及全局或逐候选详略 |
| `mouse_side_button` | 默认用前进侧键触发优化并拦截导航。设为 `off` 可关闭侧键。 |
| `trigger_mode`（Qt） | 默认 `hybrid`（混合）。设置中可切换 `inline`（输入框旁）、`docked`（右侧停靠）、`shortcut`（仅快捷键）或 `legacy`（旧版边缘）。可选的 UI Automation 支持更多编辑器。旧版边缘沿用 `chip_enabled` 和 `chip_hover_only`。 |
| `predict_enabled` | 手动开启下一句预测。读取压缩的 dsh 会话时需安装可选的 `zstandard`。 |

候选数为两条且使用同一模型时，程序会分配一条简要、一条详细。设置中的**同模型简略**可将两条候选固定为同一模型。

核心分支在固定的 OpenCode Go 和 Gemini 端点保留六个基线模型标识。已知的旧模型名迁移为带供应商的标识。遇到无法识别的模型或未经验证的旧网关时，需改用已准入路由。OpenAI、Anthropic、DeepSeek 直连等待实测。[核心交接与验证](docs/PROMPT-OPTIMIZER-2.1-HANDOFF.md)

## 隐私与安全

- **改写。** 缓存未命中时，采集的草稿和已配置的风格档案会发送给各活跃候选所用的端点。启动和选择模型时均不请求模型。Benchmark 2.0 离线运行器使用模拟响应。
- **预测。** 开启后，手动触发可能将一段受长度限制的近期本地 Codex 或 dsh 会话发送给全局模型。可在设置中关闭，或将 `predict_enabled` 改为 `false` 后重启。
- **本地文件。** 密钥以明文保存于 `%USERPROFILE%\.prompt-optimizer`。分享 `runs.log` 前请检查，它会记录配置、模型、耗时和异常。`history.jsonl` 可能保留粘贴操作对应的草稿及结果片段，`result_cache.json` 保存生成文字和槽位信息。
- **减少本地留存。** 在本地配置中将 `history_enabled` 和 `cache_enabled` 设为 `false` 并重启。已有文件需要自行清理。停止进程即可关闭所有全局触发。

## 文档

| 指南 | 内容 |
| --- | --- |
| [运行手册](docs/RUNBOOK.md) | 安装、窗口操作、[排障](docs/RUNBOOK.md#常见问题)和[已知限制](docs/RUNBOOK.md#已知限制) |
| [架构说明](docs/ARCHITECTURE.md) | Windows 钩子、UI 线程和数据流 |
| [模型与额度](docs/MODELS-AND-QUOTA.md) | 模型路由和带日期的测量记录 |
| [输出风格](docs/OUTPUT-STYLE.md) | 风格档案、改写角度和详略 |
| [预测差距](docs/PREDICTION-GAPS.md) | 下一句预测的局限 |
| [README 设计规范](docs/README-DESIGN.md) · [技术审计](docs/README-AUDIT.md) | 视觉维护规范和产品描述依据 |

## 贡献

请在独立分支工作，以 `main` 为目标开 PR。仓库中的 [PowerShell PR 脚本](scripts/pr.ps1)支持现有提交流程。请附上验证命令与条件，涉及桌面行为时附真实 Windows 操作步骤和结果。

## 许可

[MIT](LICENSE) · © 2026 Prompt Optimizer contributors
