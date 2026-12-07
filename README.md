<div align="center">

<img src="assets/chip_icon.png" alt="Prompt Optimizer" width="88">

# Prompt Optimizer

**选中草稿，按一下，同时拿到几个改写版本——每个版本可以用不同的模型、不同的详略。**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](#已知限制)
[![Dependencies](https://img.shields.io/badge/Deps-stdlib%20only-4B8BBE)](src/prompt_optimizer_clipboard.py)
[![License](https://img.shields.io/badge/License-MIT-8A2BE2)](LICENSE)

</div>

---

## 目录

- [这是什么](#这是什么)
- [效果](#效果)
- [功能](#功能)
- [项目结构](#项目结构)
- [文件索引](#文件索引)
- [开始使用](#开始使用)
  - [环境要求](#环境要求)
  - [安装](#安装)
  - [验证](#验证)
- [配置](#配置)
  - [最常改的配置](#最常改的配置)
  - [逐回答位配置](#逐回答位配置)
  - [密钥](#密钥)
- [使用](#使用)
  - [三个触发入口](#三个触发入口)
  - [草稿长度如何影响行为](#草稿长度如何影响行为)
  - [设置面板](#设置面板)
- [模型与费用](#模型与费用)
- [工作原理](#工作原理)
- [常见问题](#常见问题)
- [已知限制](#已知限制)
- [相关文档](#相关文档)
- [贡献](#贡献)
- [许可](#许可)

---

## 这是什么

写提示词时人通常是这个状态：想到什么打什么，主谓宾不全，约束漏掉，然后发给 agent，换来一堆澄清追问。

这个工具做一件事：**把你随手打的草稿，变成一条能直接发出去的完整指令**，并且一次给出几个不同取向的版本，你挑一个。

它常驻在 Windows 后台，不接管输入框、不弹全屏窗口。选中任意应用里的文字，按一下侧键或热键，光标旁边出现一个小浮窗，逐条填出改写结果，选中后用一次粘贴写回。

三个设计取向：

**不打断输入。** 浮窗带 `WS_EX_NOACTIVATE`，出现时不抢焦点，编辑器里的光标一直在原位。只有你点「替换」时才写回。

**不替你决定粒度。** 同一份草稿可以要「简要」也可以要「详细」，两者差 3–4 倍字数。这个选择是**逐回答位独立**的，不是全局一刀切。

**不让你猜模型。** 每个模型旁边标着实测的速度和质量分，不是靠名字排序。

---

## 效果

```
选中 →「帮我看看这个脚本 然后」
        │
        ▼  按鼠标侧键 / Ctrl+Shift+Alt+P
┌─ 改写 ─────────────────────────────┐
│ 1  deepseek-v4.1-flash · 中         │
│    帮我看看这个脚本，重点看逻辑漏洞… │
│    [替换] [复制]                    │
│ 2  gpt-6-luna · 快                  │
│    看看这个脚本，指出问题和改进点…   │
│    [替换] [复制]                    │
│ 3  gemini-3.8-flash · 中            │
│    帮我审阅这个脚本，先给结论再给理由│
│    [替换] [复制]                    │
└─────────────────────────────────────┘
```

浮窗尺寸随回答数量变化：1 条时 340×344，6 条时 540×980。标题栏可以拖到你顺手的位置，位置会记住。

---

## 功能

### 改写

| 能力 | 说明 |
|---|---|
| **多路并行** | 一次生成 1–6 个回答，默认 3。并行发出，谁先完成谁先填卡 |
| **六个不同角度** | 精简 / 预测 / 完整 / 口语 / 审慎 / 行动——是真的六条不同指令，不是同一指令重跑六次 |
| **逐路选模型** | 每个回答位可以绑定不同模型，跨两个供应商 |
| **逐路选详略** | 每个回答位可独立设为「简要」或「详细」 |
| **未完成检测** | 草稿结尾是「然后」「顺便」「，」或没有句末标点时，自动切换为补完模式 |
| **种子扩展** | 只打两三个字时，按种子处理：推断你想达成什么，直接写出完整 prompt |

### 触发

| 入口 | 触发方式 |
|---|---|
| 鼠标侧键 | 前进侧键 `xbutton2`（可改），默认吞掉它原本的前进功能 |
| 热键 | `Ctrl+Shift+Alt+P` |
| 悬浮芯片 | 鼠标在输入框内静止 0.12 秒后出现，点它触发，不用先选文字 |

芯片有**四重门控**，不是鼠标一动就弹：指针位移 < 6px、停留 > 0.12s、目标在输入框内、不在冷却期。快速划过不触发；弹过一次后要离开 120px 或等 1.6 秒才会再弹。

### 其他

| 能力 | 说明 |
|---|---|
| **输入预测** | `Ctrl+Shift+Alt+I`，读当前会话猜你下一句想说什么 |
| **设置面板** | `Ctrl+Shift+Alt+O`，改模型、数量、详略，改动立即生效 |
| **测速** | 面板里一键跑当前几路模型，结果写进 `model_stats.json` |
| **状态自检** | `src/status.ps1` 检查进程、配置、密钥、热键和最近日志 |
| **静默启动** | `src/launch.vbs` 无控制台窗口启动，可挂到登录计划任务 |

---

## 项目结构

```sh
prompt-optimizer/
├── assets/
│   └── chip_icon.png                     悬浮芯片的胶囊图标
├── config/
│   ├── config.example.json               配置模板（拷到 ~/.prompt-optimizer/ 使用）
│   ├── model_stats.sample.json           测速结果样例
│   └── style_profile.example.md          个人写作风格档案样例
├── docs/                                 设计与实测文档（见下方索引）
├── scripts/
│   └── pr.ps1                            一键提 PR
├── src/
│   ├── prompt_optimizer_clipboard.py     主程序，3073 行，单文件
│   ├── predict.py                        输入预测模块，333 行
│   ├── status.ps1                        环境与运行状态自检，45 行
│   └── launch.vbs                        无控制台启动，29 行
├── .gitattributes
├── .gitignore
├── LICENSE
└── README.md
```

---

## 文件索引

<details open>
<summary><b>src/</b> — 实际运行的代码</summary>

| 文件 | 作用 |
|---|---|
| `prompt_optimizer_clipboard.py` | 主程序。一个 Tk 根窗口 + 60ms 的队列泵驱动全部界面；用 `ctypes` 直接调 Win32：`RegisterHotKey` 注册热键、`SetWindowsHookExW` 挂鼠标侧键、`SetWindowRgn` 裁圆角、`AttachThreadInput` 归还焦点。只用标准库 |
| `predict.py` | 输入预测。`Predictor` 类管会话开合、节流和字符上限；`freshest_context()` 比较 dsh 与 Codex 两个来源的文件时间戳，选更新的那个 |
| `status.ps1` | 自检。看优化器进程在不在、主程序有没有引用 predict 模块、最近 5 条 `optimized:` / `predict:` 日志 |
| `launch.vbs` | 用 `WScript.Shell` 隐藏窗口启动。按脚本自身所在目录定位主程序，不写死路径；缺 `pythonw.exe` 会弹框报错 |

</details>

<details>
<summary><b>config/</b> — 配置模板与样例</summary>

| 文件 | 作用 |
|---|---|
| `config.example.json` | 配置模板。定义了网关、模型、回答数量、详略、触发参数、芯片门控参数、预测参数。拷到 `~/.prompt-optimizer/config.json` 后按需改 |
| `model_stats.sample.json` | 测速结果的存储格式样例。真实数据在 `~/.prompt-optimizer/model_stats.json`，由面板里的「测速」写入 |
| `style_profile.example.md` | 个人写作风格档案的样例。真实档案在 `~/.prompt-optimizer/style_profile.md`，会作为提示词的一部分影响改写语气 |

</details>

---

## 开始使用

### 环境要求

| 项 | 要求 |
|---|---|
| **操作系统** | Windows 10 / 11（用了 Win32 API，别的平台跑不了） |
| **Python** | 3.10 或更高（开发与验证在 3.12） |
| **第三方包** | **无必需依赖**，主程序只用标准库 |
| **可选增强** | `uiautomation`（悬浮芯片需要，靠它判断光标在不在输入框内）<br>`zstandard`（输入预测需要，靠它读 dsh 的压缩会话） |

### 安装

```powershell
# 1. 取代码
git clone https://github.com/KiritoViLelouch/prompt-optimizer.git
cd prompt-optimizer

# 2. 建配置目录（主程序所有状态都在这里，和你 clone 到哪无关）
$state = "$env:USERPROFILE\.prompt-optimizer"
New-Item -ItemType Directory -Force -Path $state | Out-Null

# 3. 放配置和图标
Copy-Item config\config.example.json      "$state\config.json"
Copy-Item config\style_profile.example.md "$state\style_profile.md"
Copy-Item assets\chip_icon.png            "$state\chip_icon.png"

# 4. 写 API key（只存本地，不写进 config.json）
'oc_sk_你的key'    | Set-Content "$state\.gokey"      -NoNewline
'AQ.你的gemini键'  | Set-Content "$state\.gemini_key" -NoNewline

# 5. 可选增强
python -m pip install uiautomation zstandard

# 6. 启动
python src\prompt_optimizer_clipboard.py
```

启动后没有窗口、托盘区也没有图标，只有热键生效。日志写在 `~/.prompt-optimizer/runs.log`。

**开机自启**（可选）：

```powershell
$vbs = (Resolve-Path src\launch.vbs).Path
schtasks /create /tn "PromptOptimizer" /tr "wscript.exe `"$vbs`"" /sc onlogon
```

### 验证

```powershell
powershell -File src\status.ps1
```

它按顺序检查四件事：

```
[1] 优化器进程              运行中 PID xxxxx / 未运行
[2] 输入预测 (predict.py)   主程序是否引用 predict 模块
[3] 最近活动（最后 5 条）    optimized: / predict: / candidates ready
```

看到 `[1] 运行中` 就说明起来了。再随便选一段文字按 `Ctrl+Shift+Alt+P`，浮窗应该出现在光标旁边。

---

## 配置

全部配置在 `~/.prompt-optimizer/config.json`。面板里的改动立即生效；手改文件需要重启程序。

### 最常改的配置

| 键 | 默认 | 说明 |
|---|---|---|
| `model` | `gpt-6-luna` | 全局默认模型 |
| `candidates` | `3` | 每次生成几个回答，1–6 |
| `verbosity` | `简要` | 全局默认详略：`简要` / `详细` |
| `slot_models` | 六个空串 | 各回答位的模型，空串=跟随全局 |
| `slot_verbosity` | 六个空串 | 各回答位的详略，空串=跟随全局 |
| `mouse_side_button` | `xbutton2` | 触发键：`xbutton1` / `xbutton2` / `off` |
| `swallow_side_button` | `true` | 是否吞掉侧键原本的前进/后退功能 |
| `chip_enabled` | `true` | 是否显示悬浮芯片 |
| `picker_enabled` | `true` | `false` 时不弹浮窗，直接粘贴第一条 |
| `predict_enabled` | `false` | 输入预测总开关 |
| `popover_pos` | `null` | 浮窗位置，`null`=跟随光标 |

### 逐回答位配置

`slot_models` 和 `slot_verbosity` 是按位对应、长度 6 的数组，位置对应回答 1–6：

```jsonc
{
  "candidates": 4,
  "slot_models":    ["deepseek-v4.1-flash", "glm-5.3-flash", "gemini-3.8-flash", "", "", ""],
  "slot_verbosity": ["详细",                "简要",          "详细",             "", "", ""]
}
```

上面这份的含义：出 4 个回答，第 1 个用 DeepSeek 写详细版，第 2 个用 GLM 写简要版，第 3 个用 Gemini 写详细版，第 4 个跟随全局。

留空的几路会跟着 `model` 和 `verbosity` 走，这样改全局时有几路会自动跟上，不用逐个改。

### 密钥

| 文件 | 内容 |
|---|---|
| `~/.prompt-optimizer/.gokey` | OpenCode Go 的 key |
| `~/.prompt-optimizer/.gemini_key` | Gemini 的 key |

两个文件**故意不放在 config.json 里**，启动时会设成仅本人可读。config.json 可能被分享或备份，key 不会跟着走。

---

## 使用

### 三个触发入口

| 入口 | 默认键 | 说明 |
|---|---|---|
| 鼠标侧键 | 前进键 | 主入口。选中文字后按一下 |
| 热键 | `Ctrl+Shift+Alt+P` | 侧键被占用或想用键盘时的备选 |
| 悬浮芯片 | 鼠标停留 | 不用先选文字，在输入框内停一下，点芯片 |

侧键默认吞掉它原本的前进功能。想换后退键或关掉：

```jsonc
"mouse_side_button": "xbutton1"   // 后退键
"mouse_side_button": "off"        // 只用热键
```

### 草稿长度如何影响行为

这是从代码里读出来的实际规则，不是概括：

| 草稿长度 | 行为 |
|---|---|
| 空 | 提示「未选中任何文字 / 剪贴板为空」 |
| 1 字符 | 提示「内容太短，至少给一两个字作为种子」 |
| **2–11 字符** | **种子模式**：推断你想达成什么，直接写出完整 prompt |
| **≥12 字符 + 未写完** | **补完模式**：顺着你写的方向把话补完 |
| ≥12 字符 + 已写完 | 正常改写 |
| >12000 字符 | 提示「文字过长，已跳过」 |

「未写完」的判定：结尾是「然后 / 顺便 / 接着 / 还有 / 就是 / 以及 / 并且 / 而且 / 另外 / and / but / then / also / so / ，/ ,」，**或者**结尾没有任何句末标点（`。！？.!?）】」』;；:："'` 之外）。道谢类结尾（「谢谢」「感谢」）视为写完，不会续写。

举例：

| 草稿 | 判定 |
|---|---|
| `帮我把 hover 改成` | 未写完（无句末标点） |
| `写一个函数` | 未写完 |
| `把这段代码优化一下` | 未写完 |
| `重构这个模块，要求保持接口不变并补测试。` | 已写完 |

### 设置面板

`Ctrl+Shift+Alt+O` 打开。从上到下：

```
全局：gpt-6-luna · 简要          ← 当前绑定摘要
每次生成 3 个回答
回答1：deepseek-v4.1-flash · 详细
回答2：跟随全局 · 跟随全局

回答数量  1 2 3 4 5 6            ← 点几出几个
分配到    全局 1 2 3             ← 先选目标，再点模型
选择模型  (模型列表，点即应用)
回答详略  跟随全局 简要 详细     ← 同样作用于选中的目标
输入预测  [开关]
```

操作顺序是**先选目标、再点选项**。改数量后面板会重建，此时会保留你已经为各回答位配好的模型和详略（槽位容量固定为 6）。

浮窗出现后：

- **拖动标题栏**挪位置，松手记住，重启保留
- **双击标题栏**忘掉位置，回到跟随光标
- **按数字键 1–6** 直接选对应回答
- **Esc** 关闭

---

## 模型与费用

保留 6 个模型，跨两个供应商。全部经本机实测。

| 模型 | 供应商 | 速度 | 质量 | 定位 |
|---|---|---|---|---|
| `gpt-6-luna` | OpenCode Go | 4.2s | 2/9 | 最快，默认 |
| `deepseek-v4.1-flash` | OpenCode Go | 14.3s | 6/9 | 中文好，缓存命中 95% |
| `glm-5.3-flash` | OpenCode Go | 9.8s | 7/9 | 轻量档结构最完整 |
| `gemini-3.1-flash-lite` | Gemini | 2.3s | 5–6/9 | 单价最低 |
| `gemini-3.5-flash-lite` | Gemini | 1.6s | 1–5/9 | 最快，风格不稳 |
| `gemini-3.8-flash` | Gemini | 5.8s | 7/9 | 结构与完整性平衡 |

**质量分**是 0–9 的结构分：统计输出里出现了多少项结构要素（目标 / 步骤 / 输出 / 约束 / 验收 / 格式 / 保留 / 不要）+ 是否保留原主题。**它衡量结构完整度，不是文笔。** 同一模型多次跑会浮动。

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

三个必须知道的点：

- **思考 token 按输出价收费。** Gemini 3.x 和 DeepSeek 都会先思考再答。`max_tokens` 给小了会返回空或截断——实测 `max_tokens=900` 时正文只剩 58 字符就被 `finish_reason=length` 截断。代码里对 Gemini 强制 `max_tokens ≥ 2500`，**别去掉这个下限**。
- **缓存门槛差异很大。** DeepSeek 约 256 token（我们的 prompt 670，能吃满 95%），Gemini 要 4096（吃不到），gpt-6-luna 要 1024（吃不到）。
- **每次改写是 N 个并发请求。** 出六个回答就是六次模型调用，token 消耗线性增长。

完整数据见 [docs/MODELS-AND-QUOTA.md](docs/MODELS-AND-QUOTA.md)。

---

## 工作原理

```
选中文字 / 悬浮芯片
        │
        ▼  取草稿 → 判定长度与完成度
   ┌────┴────┬────────┬────────┐       N 路并行
 精简       预测      完整      …       各带独立模型 + 详略
 +模型A     +模型B    +模型C
   └────┬────┴────────┴────────┘
        │  谁先完成谁先填卡（流式）
        ▼
   浮窗逐条出现
        │
        ▼  你选一条 → 写回剪贴板 → 模拟 Ctrl+V
```

几个关键实现点：

**单文件 + 标准库。** 主程序只依赖 Python 标准库：`ctypes` 调 Win32、`tkinter` 画界面。`uiautomation` 和 `zstandard` 是可选增强，不装也能跑。

**一个 Tk 根窗口 + 队列泵。** 所有界面操作走一个 60ms 的 `queue.Queue` 泵，单线程，没有锁竞争。

**不抢焦点。** 浮窗带 `WS_EX_NOACTIVATE`，弹出时你的编辑器光标不动。写回时用 `AttachThreadInput` + `SetForegroundWindow` 把焦点还回去。

**输出强制自然段落。** 早期版本的提示词里写了 `goal / context / steps / output format / acceptance`，模型照做，产出一堆 Markdown 标题。实测对比：带结构要求 563 字 / 11 个标记，去掉后 118 字 / 0 个标记。**Markdown 是提示词逼出来的，不是模型的习惯。** 现在显式禁止标题和列表。

架构细节见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)，输出风格的实测对比见 [docs/OUTPUT-STYLE.md](docs/OUTPUT-STYLE.md)。

---

## 常见问题

**按了没反应？**
先看 `~/.prompt-optimizer/runs.log` 最后几行。常见原因：热键被别的软件占用（`RegisterHotKey` 会失败并写日志）；选中文字不足 2 个字符；程序没在跑（用 `status.ps1` 确认）。

**侧键变成了前进？**
`swallow_side_button` 是 `false`，或者程序没在跑。

**浮窗挡住我要点的地方？**
拖标题栏挪走，位置会记住。想恢复自动跟随，双击标题栏。

**芯片不出现？**
`uiautomation` 没装，或者 `chip_enabled` 是 `false`。另外 Edge 和 EdgeWebView 在默认排除列表 `chip_exclude` 里，因为在那两个进程里探测会误判。

**输入预测总是空？**
它优先读 dsh 的实时会话（`~/.dsh/sessions`），需要 `zstandard`；没有就退回读 Codex 会话（`~/.codex/sessions`）。两个来源都没有就返回空。

**换电脑怎么迁移？**
拷 `~/.prompt-optimizer/` 整个目录，包括两个 key 文件和图标。代码和配置是分离的，clone 到哪都行。

**能不能在 macOS / Linux 用？**
不能。用了 `RegisterHotKey`、`SetWindowsHookExW`、`SetWindowRgn` 等 Win32 API。移植设想见 [docs/PORTING-TO-IOS.md](docs/PORTING-TO-IOS.md)。

---

## 已知限制

**只在 Windows 上跑。** 见上。

**浮窗不能嵌进输入框。** 它是独立的置顶窗口，不是输入框里的灰色占位文字。外部程序无法往别的应用的输入框插入占位内容——要做到那个程度需要目标应用自己是插件宿主。

**输入预测是手动触发的。** 不做「每轮自动预测」，因为那等于每轮烧一次模型调用。

**Gemini 免费档没有验证。** 代码不区分免费档和付费档。实测 25 个请求 / 26 秒没触发 429，说明当前项目不在免费档（免费档 Flash-Lite 是 15 RPM）。要确认得看 AI Studio 项目页的 Usage。

**质量分是结构分，不是效果分。** 它数输出里有没有结构要素，不判断改写后的提示词实际好不好用。

**`gemini-3.5-flash-lite` 输出风格不稳。** 同一草稿两次跑，质量分可能在 1–5 之间跳。要稳定结构就用 `gemini-3.8-flash`。

**没有自动化测试。** 验证靠 `status.ps1` 加真机手动触发。改动涉及网络或界面时请实际跑一遍。

---

## 相关文档

| 文档 | 内容 |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 模块划分、线程模型、Win32 调用点 |
| [RUNBOOK.md](docs/RUNBOOK.md) | 操作手册：面板每一项是什么、浮窗怎么调 |
| [MODELS-AND-QUOTA.md](docs/MODELS-AND-QUOTA.md) | 模型实测数据、单价、额度、烧 token 的坑 |
| [OUTPUT-STYLE.md](docs/OUTPUT-STYLE.md) | 为什么输出像 Markdown、三个角度对比、详略开关 |
| [PREDICTION-GAPS.md](docs/PREDICTION-GAPS.md) | 输入预测与 Claude Code 的差距、已修与未修 |
| [PREDICTION-FEASIBILITY.md](docs/PREDICTION-FEASIBILITY.md) | 预测功能的可行性分析 |
| [DSH-PLUGIN-FEASIBILITY.md](docs/DSH-PLUGIN-FEASIBILITY.md) | 做成 dsh 插件的可行性评估 |
| [PORTING-TO-IOS.md](docs/PORTING-TO-IOS.md) | 移植到 iOS 的方案分层 |

---

## 贡献

### 提 PR

功能改完后一条命令走完全流程：

```powershell
.\scripts\pr.ps1 -Message "feat: 支持自定义回答数量"
```

脚本会：检查 `gh` 是否安装和登录 → 检查有没有改动 → 拒绝提交密钥与运行时文件 → 从 `main` 建 `feat/<描述>-MMdd-HHmm` 分支 → 提交 → 推送 → 开 PR（自动带验证清单）。分支已有打开的 PR 时只更新，不重复创建。

未登录会明确停下提示 `gh auth login`，不会静默失败。

提交信息用 `feat:` / `fix:` / `docs:` / `refactor:` / `chore:` 前缀。

### 改代码前必须知道的两件事

**1. 不要用 shell 重定向改主程序。**
PowerShell 的 `Set-Content -Encoding UTF8` 会在 GBK 和 UTF-8 之间来回转，把整个文件的中文全毁掉，还加 BOM。用编辑器的写入，或者在 Python 里显式 `encoding="utf-8", newline="\n"`。

**2. 中文文本不要经 PowerShell 管道喂给 `python -`。**
会被本地代码页破坏。测试脚本写成文件再跑。

### 验证

```powershell
# 语法
python -m py_compile src\prompt_optimizer_clipboard.py

# 状态
powershell -File src\status.ps1

# 载入并检查关键配置
python -c "import importlib.util as u; s=u.spec_from_file_location('po','src/prompt_optimizer_clipboard.py'); m=u.module_from_spec(s); s.loader.exec_module(m); print(m.CANDIDATES, [c['name'] for c in m.CURATED_MODELS])"
```

没有任何功能会修改用户数据文件之外的东西，可以放心反复跑。

**PR 请附实测证据**：改了什么、怎么验证的、实测数字。这个项目里所有性能和质量结论都来自本机实测，没有实测支撑的判断不要写进文档。

---

## 许可

[MIT](LICENSE) © Prompt Optimizer contributors

<div align="right"><a href="#目录">回到顶部 ↑</a></div>
