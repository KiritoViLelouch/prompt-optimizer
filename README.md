# Prompt Optimizer

一个常驻 Windows 的提示词改写工具。选中草稿 → 按一下 → 同时给你 1–6 个改写版本，每个可以用不同的模型、不同的详略。

不绑架你的工作流：它不接管输入框，不弹全屏窗口，只在你需要时出现一个小浮窗。

```
选中「帮我看看这个脚本 然后」
        ↓  按鼠标侧键 / Ctrl+Shift+Alt+P
┌─ 改写 ───────────────────────┐
│ 1  deepseek-v4.1-flash · 中  │
│ 看看这个脚本，重点看逻辑漏洞… │
│ [替换] [复制]                │
│ 2  gemini-3.1-flash-lite · 快│
│ 帮我看看这个脚本，指出问题…   │
│ [替换] [复制]                │
└──────────────────────────────┘
```

---

## 目录

- [它解决什么问题](#它解决什么问题)
- [三个入口](#三个入口)
- [快速开始](#快速开始)
- [配置](#配置)
- [模型与费用](#模型与费用)
- [工作原理](#工作原理)
- [常见问题](#常见问题)
- [已知限制](#已知限制)
- [文档](#文档)
- [开发](#开发)

---

## 它解决什么问题

你写提示词时通常是这个状态：想到什么打什么，主谓宾不全，约束漏掉，然后发给 agent，得到一堆要澄清的追问。

这个工具做一件事：**把你随手打的草稿，变成一条能直接发出去的完整指令**，并且一次给你几个不同取向的版本，你挑一个。

三个设计取向：

**不打断输入。** 改写结果出现在光标旁边的小浮窗，不抢焦点，你的编辑器光标不动。选完按「替换」才写回。

**不猜你想要什么粒度。** 同一份草稿可以要「简要」也可以要「详细」，两者差 3–4 倍字数。这个选择是逐回答位独立的，不是全局一刀切。

**不让模型选择变成猜谜。** 每个模型旁边标着实测的速度和质量分，不是靠名字排序。

---

## 三个入口

| 入口 | 触发 | 用途 |
|---|---|---|
| **鼠标侧键** | 按前进侧键（可改） | 主入口。选中文字后按一下 |
| **热键改写** | `Ctrl+Shift+Alt+P` | 侧键被占用时的备选 |
| **悬浮芯片** | 鼠标在输入框内停 0.12 秒 | 点它触发，不用选文字 |
| **设置面板** | `Ctrl+Shift+Alt+O` | 改模型、数量、详略 |
| **输入预测** | `Ctrl+Shift+Alt+I` | 猜你下一句想说什么 |

侧键默认是前进键（`xbutton2`），并且**会吞掉它原本的前进功能**。想换成后退键或者关掉，见[配置](#配置)。

---

## 快速开始

### 环境

- Windows 10 / 11
- Python 3.10+（开发与验证在 3.12）

### 安装

```powershell
# 1. 取代码
git clone https://github.com/KiritoViLelouch/prompt-optimizer.git
cd prompt-optimizer

# 2. 可选的依赖增强
pip install uiautomation    # 悬浮芯片靠它判断"光标在不在输入框里"，不装则芯片不出现
pip install zstandard       # 输入预测靠它读 dsh 的压缩会话，不装则只用 Codex 会话

# 3. 放配置和密钥
mkdir $env:USERPROFILE\.prompt-optimizer
copy config\config.example.json  $env:USERPROFILE\.prompt-optimizer\config.json
copy config\style_profile.example.md $env:USERPROFILE\.prompt-optimizer\style_profile.md

# 4. 写 API key（只存本地，代码不读配置里的 key 字段）
'oc_sk_xxx'  | Set-Content $env:USERPROFILE\.prompt-optimizer\.gokey  -NoNewline
'AQ.Ab8xxx'  | Set-Content $env:USERPROFILE\.prompt-optimizer\.gemini_key -NoNewline

# 5. 启动
python src\prompt_optimizer_clipboard.py
```

启动后无窗口，托盘区没有图标，只有热键生效。日志在 `~/.prompt-optimizer/runs.log`。

想开机静默启动，用 `src/launch.vbs`（无控制台窗口）：

```powershell
# 建一个计划任务，登录时运行
schtasks /create /tn "PromptOptimizer" /tr "wscript.exe \"$PWD\src\launch.vbs\"" /sc onlogon
```

### 验证装好了

```powershell
powershell -File src\status.ps1
```

它检查进程、配置、密钥、热键注册和最近的日志。

---

## 配置

全部配置在 `~/.prompt-optimizer/config.json`。改完不用重启——面板里的改动立即生效，手改文件需要重启。

### 最常改的几项

| 键 | 默认 | 说明 |
|---|---|---|
| `model` | `gpt-6-luna` | 全局默认模型 |
| `candidates` | `3` | 每次生成几个回答，1–6 |
| `verbosity` | `简要` | 全局默认详略：`简要` / `详细` |
| `slot_models` | `["", "", "", "", "", ""]` | 六个回答位各自的模型，空串=跟随全局 |
| `slot_verbosity` | 同上 | 六个回答位各自的详略，空串=跟随全局 |
| `mouse_side_button` | `xbutton2` | 触发键：`xbutton1` / `xbutton2` / `off` |
| `swallow_side_button` | `true` | 是否吞掉侧键原本的前进/后退功能 |
| `chip_enabled` | `true` | 是否显示悬浮芯片 |
| `picker_enabled` | `true` | `false` 时不经选择，直接粘贴第一条 |
| `predict_enabled` | `false` | 输入预测总开关 |
| `popover_pos` | `null` | 改写浮窗位置，`null`=跟随光标 |

### 逐回答位配置

`slot_models` 和 `slot_verbosity` 是按位对应的长度 6 数组，位置对应回答 1–6：

```jsonc
{
  "candidates": 4,
  "slot_models":    ["deepseek-v4.1-flash", "glm-5.3-flash", "gemini-3.8-flash", "", "", ""],
  "slot_verbosity": ["详细",                "简要",          "详细",             "", "", ""]
}
```

上面这一份的含义：出 4 个回答，第 1 个用 DeepSeek 写详细版，第 2 个用 GLM 写简要版，第 3 个用 Gemini 写详细版，第 4 个跟随全局。

留空的那几路会跟着 `model` 和 `verbosity` 走。这样改全局时有几路会自动跟上，不用逐个改。

### 密钥

| 文件 | 内容 |
|---|---|
| `~/.prompt-optimizer/.gokey` | OpenCode Go 的 key |
| `~/.prompt-optimizer/.gemini_key` | Gemini 的 key |

两个文件**故意不放进 config.json**，并且启动时会设成仅本人可读。config.json 可能被分享或提交，key 不会跟着走。

---

## 模型与费用

保留 6 个模型，跨两个供应商。全部经过本机实测，不是照抄排行榜。

| 模型 | 供应商 | 速度 | 质量 | 定位 |
|---|---|---|---|---|
| `gpt-6-luna` | OpenCode Go | 4.2s | 2/9 | 最快，默认 |
| `deepseek-v4.1-flash` | OpenCode Go | 14.3s | 6/9 | 中文好，缓存命中 95% |
| `glm-5.3-flash` | OpenCode Go | 9.8s | 7/9 | 轻量档结构最完整 |
| `gemini-3.1-flash-lite` | Gemini | 2.3s | 5–6/9 | 单价最低 |
| `gemini-3.5-flash-lite` | Gemini | 1.6s | 1–5/9 | 最快，风格不稳 |
| `gemini-3.8-flash` | Gemini | 5.8s | 7/9 | 结构与完整性平衡 |

**质量分**是 0–9 的结构分：统计输出里出现了多少项结构要素（目标/步骤/输出/约束/验收/格式/保留/不要）+ 是否保留原主题。**它衡量结构完整度，不是文笔。**

### 费用

**OpenCode Go** 走 $10/月订阅，不按 token 单独扣费，只消耗订阅内的 allowance 计量。

**Gemini** 按 token 计费（付费档，USD / 100 万 token）：

| 模型 | 输入 | 输出 |
|---|---|---|
| gemini-3.1-flash-lite | $0.25 | $1.50 |
| gemini-3.5-flash-lite | $0.30 | $2.50 |
| gemini-3.8-flash | $0.75 | $3.75 |

按本工具的真实用量（输入约 700 token）折算：

| 模型 | 1000 次调用约 |
|---|---|
| gemini-3.1-flash-lite | $0.64 |
| gemini-3.5-flash-lite | $0.85 |
| gemini-3.8-flash | $1.65 |

三条注意事项：

- **思考 token 按输出价收费。** Gemini 3.x 和 DeepSeek 都会先思考，`max_tokens` 给小了会返回空或截断。代码里对 Gemini 强制 `max_tokens ≥ 2500`，别去掉。
- **缓存门槛差异大。** DeepSeek 约 256 token（我们的 prompt 670，吃满 95%），Gemini 要 4096（吃不到），gpt-6-luna 要 1024（吃不到）。
- **每次改写是 N 个并发请求。** 六个回答就是六次模型调用，token 消耗线性增长。

详细数据见 [docs/MODELS-AND-QUOTA.md](docs/MODELS-AND-QUOTA.md)。

---

## 工作原理

```
选中文字 / 悬浮芯片
        ↓
    取草稿文本
        ↓
   ┌────┴────┬────────┬────────┐     N 路并行
 角度1      角度2     角度3    …      各带模型 + 详略
 +模型A     +模型B    +模型C
   └────┬────┴────────┴────────┘
        ↓ 谁先完成谁先填卡
   浮窗逐条出现
        ↓
   你选一条 → 写回剪贴板 → 模拟 Ctrl+V
```

几个关键技术点：

**单文件 + 标准库。** 主程序只依赖 Python 标准库（`ctypes` 调 Win32、`tkinter` 画界面）。`uiautomation` 和 `zstandard` 是可选增强，不装也能跑。

**一个 Tk 根窗口 + 队列泵。** 所有界面操作走一个 60ms 的 `queue.Queue` 泵，单线程，没有锁竞争。

**不改写焦点。** 浮窗带 `WS_EX_NOACTIVATE`，弹出时不抢焦点，你的编辑器光标一直在原位。写回时用 `AttachThreadInput` + `SetForegroundWindow` 把焦点还回去。

**悬浮芯片的触发门控。** 不是鼠标一动就弹。要同时满足：指针静止（位移 < 6px）+ 停留 > 0.12s + 在输入框内 + 不在冷却期。快速划过不会触发，弹过一次后要离开 120px 或等 1.6 秒才会再弹。

**六个角度是真的六个。** 不是同一指令重跑六次：

| # | 角度 | 做什么 |
|---|---|---|
| 1 | 精简 | 保留原话骨架，去废话 |
| 2 | 预测 | 补完没说出口的意图 |
| 3 | 完整 | 补背景、完成标准、边界 |
| 4 | 口语 | 像当面说话，不用原话里没有的术语 |
| 5 | 审慎 | 对不确定处加限定，要求标出假设 |
| 6 | 行动 | 先说下一步动作，再说约束 |

**输出强制自然段落。** 早期版本的提示词里写了 `goal / context / steps / output format / acceptance`，模型照做，产出一堆 Markdown 标题。实测对比：带结构要求 563 字 / 11 个标记，去掉后 118 字 / 0 个标记。**Markdown 是提示词逼出来的，不是模型的习惯。** 现在显式禁止标题和列表。

架构细节见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) 和 [docs/OUTPUT-STYLE.md](docs/OUTPUT-STYLE.md)。

---

## 常见问题

**按了没反应？**
先看 `~/.prompt-optimizer/runs.log` 最后几行。常见原因：热键被别的软件占用（`RegisterHotKey` 会失败并写日志）；没选中文字且草稿太短（默认要 2 个字符以上）。

**侧键变成了前进？**
`swallow_side_button` 设成 `false` 了，或者程序没在跑。设回 `true` 并确认进程在。

**浮窗挡住我要点的地方？**
拖标题栏挪走，位置会记住。想恢复自动跟随，双击标题栏。

**芯片不出现？**
`uiautomation` 没装，或者 `chip_enabled` 是 `false`。另外 Edge 和 EdgeWebView 在默认排除列表里（`chip_exclude`），因为在那里面探测会误判。

**输入预测总是空？**
它优先读 dsh 的实时会话（`~/.dsh/sessions`），需要 `zstandard`；没有就退回读 Codex 会话（`~/.codex/sessions`）。两个来源都没有就会返回空。

**换电脑怎么迁移？**
拷 `~/.prompt-optimizer/` 整个目录，包括两个 key 文件。程序和配置是分离的。

**能不能在 macOS / Linux 用？**
不能。用了 `RegisterHotKey`、`SetWindowsHookExW`、`SetWindowRgn` 等 Win32 API。移植思路见 [docs/PORTING-TO-IOS.md](docs/PORTING-TO-IOS.md)（那份文档讨论的是 iOS，但分层结论对别的平台也适用）。

---

## 已知限制

**只在 Windows 上跑。** 见上。

**改写浮窗不能嵌进输入框。** 它是独立的置顶窗口，不是输入框里的灰色占位文字。技术上做不到——外部程序无法往别的应用的输入框插入占位内容。

**输入预测是手动触发的。** 不做"每轮自动预测"，因为那等于每轮烧一次模型调用。

**Gemini 免费档没验证。** 代码里没有区分免费档和付费档。实测 25 个请求/26 秒没触发 429，说明当前项目不在免费档（免费档 Flash-Lite 是 15 RPM）。要确认得看 AI Studio 项目页的 Usage。

**质量分是结构分，不是效果分。** 它数输出里有没有结构要素，不判断改写后的提示词实际好不好用。

**`gemini-3.5-flash-lite` 输出风格不稳。** 同一草稿两次跑，质量分可能在 1–5 之间跳。要稳定结构就用 `gemini-3.8-flash`。

---

## 文档

| 文档 | 内容 |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 模块划分、线程模型、Win32 调用点 |
| [RUNBOOK.md](docs/RUNBOOK.md) | 操作手册：面板每一项是什么、怎么调 |
| [MODELS-AND-QUOTA.md](docs/MODELS-AND-QUOTA.md) | 模型实测数据、单价、额度、烧 token 的坑 |
| [OUTPUT-STYLE.md](docs/OUTPUT-STYLE.md) | 为什么输出像 Markdown、三个角度对比、详略开关 |
| [PREDICTION-GAPS.md](docs/PREDICTION-GAPS.md) | 输入预测与 Claude Code 的差距、已修与未修 |
| [PREDICTION-FEASIBILITY.md](docs/PREDICTION-FEASIBILITY.md) | 预测功能的可行性分析 |
| [DSH-PLUGIN-FEASIBILITY.md](docs/DSH-PLUGIN-FEASIBILITY.md) | 做成 dsh 插件的可行性评估 |
| [PORTING-TO-IOS.md](docs/PORTING-TO-IOS.md) | 移植到 iOS 的方案分层 |

---

## 开发

### 结构

```
src/
  prompt_optimizer_clipboard.py   主程序（单文件，~3000 行）
  predict.py                      输入预测，独立模块
  status.ps1                     环境与运行状态自检
  launch.vbs                     无控制台启动
assets/chip_icon.png              悬浮芯片图标
config/                           配置样例与风格档案样例
docs/                             设计与实测文档
```

### 改代码前必须知道的两件事

**1. 不要用 shell 重定向改主程序。**
PowerShell 的 `Set-Content -Encoding UTF8` 会在 GBK 和 UTF-8 之间来回转，把整个文件的中文全毁掉，还加 BOM。用编辑器的写入，或者 `python -c` 里显式 `encoding="utf-8", newline="\n"`。

**2. 中文文本不要经 PowerShell 管道喂给 `python -`。**
会被本地代码页破坏。测试脚本写成文件再跑。

### 验证

```powershell
# 语法
python -m py_compile src\prompt_optimizer_clipboard.py

# 状态
powershell -File src\status.ps1

# 载入并检查配置
python -c "import importlib.util as u; s=u.spec_from_file_location('po', r'src\prompt_optimizer_clipboard.py'); m=u.module_from_spec(s); s.loader.exec_module(m); print(m.CANDIDATES, [c['name'] for c in m.CURATED_MODELS])"
```

没有任何功能会修改用户数据文件之外的东西，可以放心反复跑。

### 提交与 PR

功能改完后直接提 PR，不再本地打包：

```powershell
git checkout -b feat/<简短描述>
git add -A
git commit -m "<类型>: <一句话>"
git push -u origin HEAD
gh pr create --fill
```

提交信息用 `feat:` / `fix:` / `docs:` / `refactor:` 前缀。

**PR 请附带实测证据**：改了什么、怎么验证的、实测数字。这个项目里所有性能和质量结论都来自本机实测，没有实测支撑的判断不要写进文档。

---

## License

MIT
