# 运行与调试说明

## 环境要求

- Windows 10 / 11
- Python 3.10+（开发环境是 3.12）
- 可选：`pip install uiautomation`（输入框内胶囊功能需要；不装则只能用热键和侧键）

主程序除 `uiautomation` 外**无第三方依赖**。

## 安装

```powershell
# 1. 放到固定目录
#    默认路径：C:\Users\<你>\.prompt-optimizer

# 2. 装可选依赖
python -m pip install uiautomation

# 3. 配置 API key（单独文件，不进 config.json）
#    新建 .prompt-optimizer\.gokey，内容为一行 key
```

`config.json` 里的 `gateway` / `model` 指向你要用的后端。

## 启动

```powershell
# 前台运行（能看到日志输出，调试用）
python prompt_optimizer_clipboard.py

# 后台隐藏运行（日常用）
wscript.exe launch.vbs
```

`launch.vbs` 用 `pythonw.exe` 无窗口启动。要开机自启，把 `launch.vbs` 的快捷方式放进：

```
%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\
```

## 使用

| 操作 | 效果 |
|---|---|
| 选中文字 + 按鼠标侧键（默认前进键） | 弹出浮窗，给三条候选 |
| 选中文字 + `Ctrl+Shift+Alt+P` | 同上 |
| 输入框内 hover 0.12 秒 | 出现胶囊（三格：麦克风 / 铅笔 / 齿轮） |
| 点胶囊左格 | 提示听写未接入 |
| 点胶囊中格 | 全选输入框内容并改写 |
| 点胶囊右格，或 `Ctrl+Shift+Alt+O` | 打开设置面板 |
| `Ctrl+Shift+Alt+I` | 请求一次输入预测（需先在设置里开启开关） |
| 浮窗里按 `1` `2` `3` | 选对应候选并粘贴 |
| 浮窗里按 `Esc` | 关闭 |

## 设置面板

`Ctrl+Shift+Alt+O` 或点胶囊右格打开，尺寸 420×700。三件事都在这里改，**不需要手改配置文件**。

### 1. 每个回答位可以指定模型

面板顶部显示当前绑定：

```
全局：gpt-6-luna · 简要
每次生成 3 个回答
回答1：deepseek-v4.1-flash · 详细
回答2：gpt-6-luna · 简要
回答3：跟随全局 · 跟随全局
```

**回答数量可调（1–6，默认 3）**：面板里「回答数量」那一排数字按钮，点几就是几。改完立刻生效，不用重启。

- 选 1 时只跑一个模型，最省
- 选 6 时六路并行，六种角度各一条
- 相同配置的相邻槽位在摘要里会合并显示，例如 `回答4–6：跟随全局 · 跟随全局`

操作顺序是**先选目标，再点模型**：

1. 点「分配到」那一排的 `全局` / `1` / `2` …（3 个以上时标签压成数字）
2. 在下面列表里点一个模型 → 立即应用到刚才选的目标

留空（`跟随全局`）表示该位用全局模型。产出的卡片顶部会显示各自用的模型，例如 `deepseek-v4.1-flash · 中`。

### 六个角度分别是

| # | 角度 | 做什么 |
|---|---|---|
| 1 | 精简 | 保留原话骨架，去废话 |
| 2 | 预测 | 补完没说出口的意图 |
| 3 | 完整 | 补背景、完成标准、边界 |
| 4 | 口语 | 像当面说话，不用原话里没有的术语 |
| 5 | 审慎 | 对不确定处加限定，要求标出假设 |
| 6 | 行动 | 先说下一步动作，再说约束 |

只有 3 路时用前三个。开 4–6 路才会用到后面三个。

### 浮窗尺寸随数量自适应

宽度和高度上限按回答数分档，窗口高度还跟着实际内容走（内容短就小，内容长才用满上限）：

| 回答数 | 宽度 | 高度上限 |
|---|---|---|
| 1–2 | 340 | 560 |
| 3–4 | 400 | 720 |
| 5–6 | 540 | 980 |

实测（短文本，全部可见）：

| 回答数 | 实际窗口 |
|---|---|
| 1 | 340 × 344 |
| 2 | 340 × 547 |
| 3 | 400 × 666 |
| 4 | 400 × 720 |
| 5 | 540 × 980 |
| 6 | 540 × 980 |

只有一条回答时窗口会缩到 344px 高，不再固定占 520px 留一大片空白；六条时窗口宽 540px，每张卡换行更少，一屏能看五张。

### 浮窗可以拖动，位置由你定

**拖动标题栏**（写着「改写」的那一行，光标会变成四向箭头）就能把浮窗挪到任意位置。松手即记住，下次打开直接出现在那儿，重启也保留。

- 没拖过时：照旧自动出现在光标右下方
- 拖过之后：所有数量（1–6 个回答）都沿用同一个位置
- 位置越界时自动夹回屏幕内（因为六条回答的窗口更高，原来放得下的位置可能放不下）
- **双击标题栏**：忘掉保存的位置，回到跟随光标

存在 `config.json` 的 `popover_pos`，`null` 表示跟随光标：

```jsonc
"popover_pos": [500, 400]   // 或 null
```

实测：

| 场景 | 结果 |
|---|---|
| 未拖动，1/3/6 条 | 均出现在光标右下方 |
| 拖动到 (500,400) 后，1/3/6 条 | 均出现在 (500,400) |
| 保存 (2400,1500) 越界，6 条 | 夹回 (2012,737)，右下角 2552×1592 未超出 2560×1600 |
| 双击复位 | `popover_pos` 变回 `null`，回到跟随光标 |

### 浮窗可以自由调整大小

四个角各有一个调整点（浅灰的 L 形括号）。拖任意一个角可以**分别改宽度和高度，不锁比例**。

| 角 | 拖动的效果 |
|---|---|
| 右下 se | 只放大，左上角不动 |
| 左上 nw | 只缩小，右下角不动 |
| 右上 ne | 变宽 + 变矮 |
| 左下 sw | 变窄 + 变高 |

约束：

- **最小 300 × 190**，再小就拖不动了，保证头部、滚动区、底部始终可见
- **不会超出屏幕**：拖到边缘会停住
- **不会影响拖动移动**：标题栏的拖动绑定没有改动，按在标题栏上是移动，按在角上是缩放

其他行为：

- 松手即记住尺寸，重启保留（`config.json` 的 `popover_size`）
- **双击任意调整点**：忘掉手动尺寸，回到按内容自动定尺寸
- 改了宽度后，卡片文字会重新换行，不会被贴边裁掉

存在 `config.json`：

```jsonc
"popover_size": [537, 759]   // 或 null
```

实测（3 条回答，初始 400×666）：

| 操作 | 结果 |
|---|---|
| 拖 se +120,+90 | 520×756，原点不变 |
| 拖 nw −90,−60 | 310×606，原点内移 (+90,+60) |
| 拖 ne +80,−70 | 480×596，变宽变矮 |
| 拖 sw −70,+80 | 330×746，变窄变高 |
| 往左上猛拖 900px | 停在 300×190，滚动区仍有 118px |
| 请求 4000×3000 | 夹到 2544×1584，右下角在屏内 |

### 2. 模型强度与质量指标

列表里只有 4 个模型（两个供应商）。每个模型名下面有一行小字，分两种来源：

| 来源 | 长什么样 | 说明 |
|---|---|---|
| **实测**（按过"测速"） | `快 · 3.18s · 质量3` | 在本机、用真实任务跑出来的 |
| **经验参考**（未测） | `快 · 最快且最便宜，短改写够用` | 人工判断，仅供参考 |

「质量」是 0–9 的结构分，统计输出里出现了多少项结构要素（目标/步骤/输出/约束/验收/格式/保留/不要）+ 是否保留原主题。**它衡量的是结构完整度，不是文笔好坏。**

点右下角「测速这 3 路」会用当前三个回答位的模型各跑一次，结果存进 `model_stats.json`。

**保留清单与额度详见 `docs/MODELS-AND-QUOTA.md`。**
### 3. 输入预测开关与触发

先分清两件事：

- **开关**（面板里的拨动）只决定"允不允许预测"，本身不产生任何请求
- **触发**（`Ctrl+Shift+Alt+I`）才会真正读上下文、调模型、花 token

所以：

| 开关 | 按 `Ctrl+Shift+Alt+I` | 结果 |
|---|---|---|
| 关 | 按了 | 提示"预测未开启"，**0 次模型调用** |
| 开 | 按了 | 读一次上下文，产生一次预测 |
| 开 | 不按 | **一次都不跑**，零消耗 |

预测结果会弹一个小窗，带「填入」和「复制」两个按钮，位置跟着鼠标。

开关状态存在 `config.json` 的 `predict_enabled`，重启后自动恢复。

### 面板尺寸注意

模型列表固定 250px 高可滚动。这个高度是刻意的——不给固定高度时，33 行模型会把窗口撑到 780px，把预测开关挤出可视区域。

## 配置项速查

改完 `config.json` 需**重启进程**。

### 常用调整

```jsonc
{
  "model": "gpt-6-luna",        // 换模型
  "chip_dwell_sec": 0.12,       // 停留多久出胶囊，调大更安静
  "chip_rearm_sec": 1.6,        // 隐藏后同点静默时长
  "candidates": 3,              // 每次生成几条（2-5）
  "picker_enabled": true        // false = 不弹窗，直接贴第一条
}
```

### 后端切换

```jsonc
// 当前：OpenCode Go
"gateway": "https://opencode.ai/inference/go/openai/v1/chat/completions",
"model": "gpt-6-luna"

// 回退：本地 Magpie 网关
"gateway": "http://127.0.0.1:3425/v1/chat/completions",
"model": "auto/gpt-6-luna"
```

## 调试

### 看日志

```powershell
Get-Content "$env:USERPROFILE\.prompt-optimizer\runs.log" -Tail 30
```

日志包含：
- 启动参数（模型、网关、钩子状态）
- `chip watch: polls=N hits=M` — 每 60 秒一次心跳，`hits` 为 0 说明检测不到输入框
- `chip shown at (x,y)` — 胶囊出现
- `optimized: A -> B chars` — 改写完成
- `ERROR:` — 异常

### 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 热键无反应 | 被其他软件占用 | 改 `config.json` 里的键位或换热键 |
| 胶囊完全不出现 | `uiautomation` 未安装 | `pip install uiautomation` |
| 胶囊不出现 | 日志 `hits=0` | 该应用的输入框 UIA 检测不到 |
| 胶囊出现在错误位置 | 自绘应用兜底估算偏差 | 调整 `_qt_fallback_rect` 里的比例系数 |
| 侧键无反应 | 鼠标驱动占用了侧键 | 在鼠标驱动里把侧键设为"默认" |
| 改写很慢 | 模型慢或网络差 | 换 `model`，或降低 `candidates` |
| 浏览器后退了 | `swallow_side_button` 为 false | 设为 `true` |

### 手动测试单个模块

```powershell
# 测试检测逻辑
python -c "import importlib.util as u; s=u.spec_from_file_location('po', r'C:\Users\<你>\.prompt-optimizer\prompt_optimizer_clipboard.py'); m=u.module_from_spec(s); s.loader.exec_module(m); d={}; print(m._read_focus(d), d)"

# 测试生成（需网络和 key）
python -c "import importlib.util as u; s=u.spec_from_file_location('po', r'C:\Users\<你>\.prompt-optimizer\prompt_optimizer_clipboard.py'); m=u.module_from_spec(s); s.loader.exec_module(m); print(m.optimize_text('帮我看看这个脚本 然后'))"
```

## 卸载

```powershell
# 停进程
Get-Process pythonw | Where-Object { $_.CommandLine -like '*prompt_optimizer*' } | Stop-Process

# 删开机自启
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\PromptOptimizer.lnk"

# 删程序目录
Remove-Item "$env:USERPROFILE\.prompt-optimizer" -Recurse
```

## 性能参考

在本机（2560×1600）实测：

| 指标 | 数值 |
|---|---|
| 浮窗出现 | 0.0s（骨架屏） |
| 首条候选可见 | 2.8s |
| 三条全部完成 | 5.6s |
| 胶囊响应 | 0.12s（dwell 后） |
| 启动预热 | DNS+TLS 0.3s，模型 1.0s |

## 已知限制

- **听写未实现** — 麦克风按钮只提示未接入
- **Qt 自绘应用定位不准** — 微信等按窗口比例估算，误差约 30px
- **无单元测试** — 全部靠手工验证
- **仅 Windows** — 依赖 Win32 API 和 Tk
