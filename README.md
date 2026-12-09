<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/shared/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/readme/shared/banner-light.svg">
  <img src="assets/readme/shared/banner-light.svg" width="864" alt="Prompt Optimizer terminal and sparkle mark">
</picture>

# Prompt Optimizer

**Your thoughts, refined in place.**

Turn rough ideas into better prompts, without leaving your workflow.

<img src="assets/readme/shared/badge-platform.svg" alt="Windows and Python 3.10 or later" height="30"> <img src="assets/readme/en/badge-project.svg" alt="Multi-model and MIT license" height="30">

[Quick Start](#quick-start) · [Features](#features) · [Configuration](#models--configuration) · [简体中文](README.zh-CN.md)

</div>

Prompt Optimizer is a Windows desktop tool for people who write prompts for AI assistants. Select a rough draft in your editor or chat, press **Ctrl+Shift+Alt+P**, and choose a rewrite to copy or paste back into the same field.

<picture>
  <source media="(max-width: 560px)" srcset="assets/readme/en/workflow-compact.svg">
  <img src="assets/readme/en/workflow.svg" width="864" alt="Workflow Illustration. A release-notes draft becomes two parallel candidates, Concise with Model A and Detailed with Model B. Each has Copy and Replace actions.">
</picture>

*Workflow Illustration. The draft and rewrites are fictional examples.*

## Features

An unfinished thought can lose its intent after several rewrites. Keep the draft where you typed it while comparing different ways to finish it.

<table>
  <tr>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-optimize.svg" alt="" width="24" height="24"><br><strong>One-click optimization</strong><br>Select a draft and use a hotkey or mouse side button in the app you are already using.</td>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-parallel.svg" alt="" width="24" height="24"><br><strong>Parallel candidates</strong><br>Get up to six angles in one run. Cards update as text streams in. New profiles start with one Quick Enhance candidate.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-controls.svg" alt="" width="24" height="24"><br><strong>Per-slot model control</strong><br>Set a model and level of detail for each card, or let the card inherit your global choices.</td>
    <td width="50%" valign="top"><img src="assets/readme/shared/icon-editor.svg" alt="" width="24" height="24"><br><strong>Stay in your workflow</strong><br>Compare drafts in a floating picker, then copy one or paste it into the active editor.</td>
  </tr>
</table>

Quick Enhance clarifies short seeds and unfinished drafts while preserving explicit constraints and the draft’s language. Deep Enhance expands the rewrite when explicitly requested or configured on a slot. The separate next-message prediction feature is off by default. With prediction enabled, press **Ctrl+Shift+Alt+I** to request a suggestion from recent local Codex or dsh session text.

The Windows picker is designed to preserve editor focus. Replace sends a paste to the active target, so keep the original editor and selection active until you choose. The optional hover capsule depends on Windows UI Automation and compatible fields. Its center action optimizes the current field, the gear opens Settings, and Voice shows its unavailable status.

<img src="assets/readme/en/capsule.svg" alt="Capsule illustration with Voice unavailable, Optimize and Settings" width="400">

*Capsule illustration.*

Choose your interface language and light or dark theme from **Settings → Appearance**. Language affects interface text only.

## Quick Start

Use an interactive Windows desktop, Git, and Python **3.10+**. The desktop UI uses PySide6 with Qt Widgets. The documented Windows targets are 10 and 11. You need access to this private GitHub repository and an OpenCode Go account with an API key and access to a supported model. A single provider is enough for the default setup.

**1. Clone the source and install the desktop UI.** Authenticate Git for this private repository using Git Credential Manager or your existing GitHub credentials.

```powershell
git clone https://github.com/KiritoViLelouch/prompt-optimizer.git
Set-Location prompt-optimizer
python --version
python -m pip install -r requirements-qt.txt
python -c "from PySide6.QtCore import qVersion; print(qVersion())"
```

The version check should print `6.8.3`. The [migration notes](docs/QT-MIGRATION.md) cover Windows verification and the Tk rollback.

**2. Initialize local files.** This skips an existing configuration.

```powershell
$state = Join-Path $env:USERPROFILE '.prompt-optimizer'
New-Item -ItemType Directory -Path $state -Force | Out-Null
$configFile = Join-Path $state 'config.json'
if (-not (Test-Path -LiteralPath $configFile)) {
    Copy-Item -LiteralPath '.\config\config.example.json' -Destination $configFile
}
```

**3. Save your OpenCode Go key locally.** If the key file is new, enter your own key in place of `<YOUR_OPENCODE_GO_KEY>` when prompted. Use the default `gateway` and a Go model you can access. An existing configuration also needs Go-routed active slots, or empty `slot_models` entries that inherit the Go model.

```powershell
$keyFile = Join-Path $state '.gokey'
if (-not (Test-Path -LiteralPath $keyFile)) {
    $key = Read-Host 'OpenCode Go API key' -AsSecureString
    $credential = [pscredential]::new('opencode', $key)
    [IO.File]::WriteAllText($keyFile, $credential.GetNetworkCredential().Password)
    Remove-Variable key, credential
}
```

The key is saved as local plaintext. Keep it out of Git and shared backups. You can also configure [Gemini on its own](docs/RUNBOOK.md#%E5%90%8E%E7%AB%AF%E5%88%87%E6%8D%A2), provided the global model and all active slots route to Gemini.

**4. Launch and try it.** Run from the repository root. Startup sends a short warm-up request to the selected global model.

```powershell
python .\src\prompt_optimizer_clipboard.py
```

Type `Review these release notes and flag unclear changes.` in a disposable editor field. Select it, press **Ctrl+Shift+Alt+P**, and wait for a candidate. Set `"language": "en"` in your local configuration and restart if the interface first opens in Chinese. Use **Copy** to copy a candidate or **Replace** to paste it into the active field. Press **Ctrl+C** in the launch terminal to stop. The [runbook](docs/RUNBOOK.md#%E5%90%AF%E5%8A%A8) covers silent launch, status checks, and how to stop a background instance.

## How It Works

```mermaid
flowchart TD
    A["Hotkey, side button, or chip"] --> B["Clipboard capture<br/>Check length and draft intent"]
    B --> C["Background workers<br/>One job per configured slot"]
    C --> D["Cache check<br/>Model and detail per slot"]
    D -->|"Miss"| E["Provider endpoint<br/>Stream the rewrite"]
    D -->|"Hit"| F["Candidate picker"]
    E --> F
    F --> G["Copy or paste into active field"]
```

The chip's rewrite action first tries to select the whole field. Hotkey and mouse triggers simulate Copy and can read existing clipboard text when the foreground app fails to copy. Select visible text before triggering, and test with a disposable field first.

## Models & Configuration

Press **Ctrl+Shift+Alt+O** for settings. Use `%USERPROFILE%\.prompt-optimizer\config.json` for file-based changes and restart afterward. The template defaults to `opencode:gpt-6-luna`, **one** candidate, and **Quick Enhance**. Existing profiles keep their configured slots and detail. Empty entries in `slot_models` and `slot_verbosity` inherit the global values.

| Setting | What it controls |
| --- | --- |
| `model`, `slot_models` | Global model and optional per-card overrides |
| `candidates`, `verbosity`, `slot_verbosity` | 1–6 candidates and global or per-card detail |
| `mouse_side_button` | The forward side button triggers optimization and suppresses navigation by default. Set this to `off` to disable the button. |
| `trigger_mode` (Qt) | `hybrid` is the default. Choose `inline`, `docked`, `shortcut`, or `legacy` in Settings. UI Automation extends editor detection. In `legacy`, the existing `chip_enabled` and `chip_hover_only` settings apply. |
| `predict_enabled` | Opt-in next-message prediction. Optional `zstandard` is needed for compressed dsh sessions. |

If exactly two slots use the same model, they get one concise and one detailed result. In Settings, **One model, two versions** keeps both slots on the same model.

The core branch enables the six legacy model identities at their fixed OpenCode Go and Gemini endpoints. Known legacy names migrate to provider-qualified identities. An unrecognized model or an unverified legacy gateway must be replaced before generation. OpenAI, Anthropic and DeepSeek direct routes are pending live validation. [Core handoff and validation](docs/PROMPT-OPTIMIZER-2.1-HANDOFF.md)

## Privacy & Security

- **Rewrite.** On a cache miss, the captured draft and any configured style profile go to the endpoint for each active slot. Startup and model selection make zero model calls. The Benchmark 2.0 fixture runner uses synthetic responses.
- **Prediction.** An enabled, manual prediction can send a bounded excerpt from a recent local Codex or dsh session to the global model. Turn it off in Settings or set `predict_enabled` to `false` and restart.
- **Local files.** Legacy key files are plaintext under `%USERPROFILE%\.prompt-optimizer`. `runs.log` records settings, model names, timings and errors. Review it before sharing. `history.jsonl` can contain draft and result excerpts after a paste, and `result_cache.json` stores generated text and slot metadata.
- **Keep less data.** Set `history_enabled` and `cache_enabled` to `false` in local configuration and restart. Existing files remain on disk until you remove them. Stop the process to disable all global triggers.

## Documentation

| Guide | What you will find |
| --- | --- |
| [Runbook](docs/RUNBOOK.md) | Setup, window controls, [troubleshooting](docs/RUNBOOK.md#%E5%B8%B8%E8%A7%81%E9%97%AE%E9%A2%98), and [known limits](docs/RUNBOOK.md#%E5%B7%B2%E7%9F%A5%E9%99%90%E5%88%B6) |
| [Architecture](docs/ARCHITECTURE.md) | Windows hooks, UI threads, and data flow |
| [Models & Quota](docs/MODELS-AND-QUOTA.md) | Model routing and dated measurements |
| [Output Style](docs/OUTPUT-STYLE.md) | Style profiles, candidate angles, and detail |
| [Prediction Gaps](docs/PREDICTION-GAPS.md) | Limits of next-message prediction |
| [README Design](docs/README-DESIGN.md) · [Technical Audit](docs/README-AUDIT.md) | Visual conventions and evidence behind product claims |

## Contributing

Work on a topic branch and open a pull request against `main`. The repository includes a [PowerShell PR helper](scripts/pr.ps1) for the existing workflow. Include the commands and conditions you used to verify the change, with Windows steps and results for desktop behavior.

## License

[MIT](LICENSE) · © 2026 Prompt Optimizer contributors
