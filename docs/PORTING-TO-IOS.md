# 移植指南：Windows 实现 → iOS

这份文档逐模块说明当前 Windows 实现的作用、依赖的平台 API，以及迁移到 iOS 时的对应做法和取舍。

**结论先行**：这个工具的能力分三层，移植难度差别极大。

| 层 | 内容 | iOS 可行性 |
|---|---|---|
| A. 优化引擎 | 调用 LLM、构造 prompt、多候选并行流式 | **完全可移植**，纯逻辑，几小时工作量 |
| B. 交互界面 | 浮窗、胶囊、淡入淡出、候选选择 | **可移植但必须重做**，UIKit/SwiftUI 重写 |
| C. 系统集成 | 全局热键、鼠标钩子、跨应用读取光标位置 | **大部分不可移植**，iOS 沙盒限制 |

真正的工作量在 C 层。请先读第 4 节，那里说明 iOS 上哪些做法行不通、替代方案是什么。

---

## 1. 项目结构

```
prompt_optimizer_clipboard.py   1790 行，单文件，无第三方依赖（除可选的 uiautomation）
launch.vbs                      隐藏窗口启动器（仅 Windows）
config.json                     运行配置
style_profile.md                用户风格档案，注入 system prompt
chip_icon.png                   胶囊图形（84×36 RGBA）
```

单文件是刻意的设计：没有构建步骤、没有包管理器，复制即可运行。移植时建议保留这种结构，便于对照。

---

## 2. 模块清单与职责

按源码顺序，每个模块标注了移植分类：**[A] 可直接移植**、**[B] 需重写**、**[C] iOS 不可用**。

### 2.1 配置加载（第 42–170 行）[A]

从 `config.json` 读取，环境变量优先。约 30 个配置项。

移植要点：iOS 用 `Codable` struct 对应即可。建议保留同样的键名，方便两边对照。

### 2.2 Win32 绑定（第 171–216 行）[C]

`ctypes` 声明 `user32` / `kernel32` / `gdi32` 的函数原型。

iOS 上全部丢弃，无对应物。

### 2.3 剪贴板读写（第 217–261 行）[B]

`get_clipboard_text()` / `set_clipboard_text()`，通过 `OpenClipboard` / `GlobalAlloc` 实现。

iOS 对应：`UIPasteboard.general.string`。**注意** iOS 14+ 读取剪贴板会弹出系统提示条，频繁读写体验很差。设计上应尽量避免"复制→处理→粘贴"这套流程。

### 2.4 键盘模拟（第 262–268 行）[C]

`tap_ctrl(VK_C)` 用 `keybd_event` 模拟 Ctrl+C / Ctrl+V。

iOS 不允许应用向其他应用注入按键事件。**这条路径完全走不通**。

### 2.5 日志与提示（第 269–280 行）[A/B]

`log()` 追加写入文本文件；`show_toast()` 通过队列投递给 UI 线程。

iOS：`log()` 改用 `os_log` 或写 `Documents/`；toast 用自绘 view。

### 2.6 GUI 线程模型（第 281–398 行）[B]

**这是架构上最关键的一段**。设计要点：

- 整个进程只有一个 `tk.Tk()` root，所有窗口都是它的 `Toplevel`
- 所有 UI 操作串行化：工作线程通过 `_ui_queue`（`queue.Queue`）投递消息，UI 线程每 40ms 轮询消费
- 原因：Tk 不是线程安全的，多线程直接操作窗口会崩

iOS 对应：主线程独占 UI，工作线程用 `DispatchQueue.main.async` 回到主线程。**这个约束在两边完全一致**，移植时保留同样的"投递消息 + 主线程消费"结构。

### 2.7 浮窗（候选选择器）（第 399–623 行）[B]

`_skeleton()` 先画出空壳（三张卡片显示"生成中…"），`_update_picker()` 后续逐条填充。

关键设计：**先出界面再出内容**，感知延迟从 5 秒降到 0。iOS 用 `UIStackView` + 占位 label 即可。

`_place_popover()` 做屏幕边界钳制：优先右下，越界则翻转，最后强制夹在屏幕内。这套逻辑可以原样翻译成 Swift。

### 2.8 hover 触发逻辑（第 624–835 行）[B/C]

**这是最复杂、也最不能直接移植的一段。**

当前实现是四条件门控：

```
1. 静止  — 指针在 dwell 窗口内移动不超过 6px
2. 停留  — 静止持续 0.12 秒
3. 冷却  — 隐藏后同一点静默 1.6 秒；移到 120px 外可提前解除
4. 目标有效 — 有可编辑控件、非排除进程、无浮窗打开
```

外加 `_point_in_safe_triangle()`：鼠标从输入框斜向移向胶囊时，路径可能短暂离开两个矩形。用"锚点 + 胶囊边缘"构成的三角形做补充判定，保证中途不消失。这是菜单交互里的经典方案（safe triangle）。

**iOS 上的问题**：iOS 没有全局鼠标指针。这套逻辑的输入端（`GetCursorPos`）不存在。

iOS 对应做法：
- 触屏场景：用 `UILongPressGestureRecognizer` 或双击选区触发，替代 hover
- iPad + 触控板：`UIPointerInteraction` 提供指针悬停事件，但**只在你自己 app 的视图内**，无法跨应用

也就是说，Edge 那种"在任何应用的输入框里 hover 出现"的效果，**在 iOS 上只有系统级输入法（键盘扩展）才能做到**。

### 2.9 输入框定位（第 836–1067 行）[C]

当前实现用 UI Automation 沿焦点节点向上找可编辑控件：

```python
ctrl = auto.GetFocusedControl()
for depth in range(5):
    rect = _editor_rect(node)      # 检查是否真是输入框
    node = node.GetParentControl()  # 向上找
```

踩过的坑，移植时值得知道：

- **Chromium 不暴露子窗口焦点**，`GetGUIThreadInfo` 拿不到 caret，必须用 TextPattern 的 selection rect
- **页面级 DocumentControl 会伪装成输入框**：实测拿到 2547×1371（占屏幕 261%）的容器。加了 `_is_oversized_box()` 拒绝：宽>1800 或高>700，或面积超过屏幕 40%
- **Qt 自绘应用（微信）完全没有可编辑节点**，只能按窗口比例猜位置

iOS 对应：`UITextInput` 协议能拿到 `selectedTextRange` 和 `firstRect(for:)`，比 Windows 干净得多。但**只能在你的 app 内**。

### 2.10 胶囊窗口（第 1097–1329 行）[B]

用预渲染 PNG（`chip_icon.png`）+ `SetWindowRgn` 做圆角裁剪。

踩过的坑：

- 一开始用 `-transparentcolor` 色键做透明，抗锯齿边缘漏出品红，看起来是一圈红边。改用 `SetWindowRgn` 裁窗口形状才干净
- `WS_EX_NOACTIVATE` 让点击胶囊不抢走输入框焦点

iOS 对应：`UIImageView` 直接显示 PNG，圆角用 `layer.cornerRadius` 或直接让 PNG 自带 alpha。

### 2.11 鼠标钩子（第 1330–1376 行）[C]

`SetWindowsHookEx(WH_MOUSE_LL)` 全局捕获侧键，返回非零值吞掉事件（阻止浏览器前进/后退）。

iOS 完全不可用。

### 2.12 优化引擎（第 1377–1635 行）[A] ★核心

**这是整个项目最有价值、也最容易移植的部分。**

三块内容：

**(a) system prompt 设计**

三个角度各一套指令：
- `minimal` — 保留原话，只去废话、收紧措辞
- `predictive` — 读出言外之意，补完没说出口的部分
- `structured` — 补齐目标/步骤/输出格式/验收

**(b) 草稿分类**

`_is_unfinished()` 判断草稿是否未写完：结尾是"然后/顺便/and/but"等连接词，或无终止标点。带"谢谢/thanks"的客套结尾**不算**未完成（只是该删客套）。

`_draft_hint()` 根据长度分三档：
- 长度 < 2：太短，拒绝
- 2 ≤ 长度 < 12：**短种子**，推断用户想做什么，写出完整 prompt
- ≥ 12 且未完成：续写补全
- ≥ 12 且完整：正常优化

**(c) 并行流式生成**

```python
with ThreadPoolExecutor(max_workers=3) as ex:
    list(ex.map(work, range(3)))
```

三条请求并行，每条 SSE 流式返回，谁先完成谁先填卡片。

实测对比（同一草稿）：

| 方案 | 耗时 |
|---|---|
| 单次请求生成 3 条（JSON） | 14.5s |
| 3 条并行流式 | 5.6s |
| 单条串行 | 8-13s |

**并行 + 流式是最大的性能来源**，iOS 用 `async let` 或 `TaskGroup` 直接对应。

### 2.13 主循环（第 1701–1790 行）[C/B]

注册热键、启动钩子、启动 UI 线程、预热、焦点归还。

其中 `_restore_focus()` 值得注意：进程启动时创建窗口会抢走前台焦点，导致检测不到用户的输入框。解法是 `AttachThreadInput` 绕过 Windows 的前台限制把焦点还回去。iOS 无此问题。

---

## 3. 优化引擎的移植细节

### 3.1 接口契约

```
POST {gateway}
Authorization: Bearer {key}
Content-Type: application/json

{
  "model": "gpt-6-luna",
  "messages": [
    {"role": "system", "content": "<角度指令 + 风格档案>"},
    {"role": "user",   "content": "<草稿，可能带未完成/种子的前缀提示>"}
  ],
  "max_tokens": 900,
  "temperature": 0.45,
  "stream": true
}
```

响应是标准 SSE，逐行 `data: {...}`，取 `choices[0].delta.content` 累加。

### 3.2 已验证可用的后端

| 网关 | 模型 | 实测 |
|---|---|---|
| `https://opencode.ai/inference/go/openai/v1/chat/completions` | `gpt-6-luna` | 首 token 2-3s，3 条并行 5.6s |
| `http://127.0.0.1:3425/v1/chat/completions` | `auto/gpt-6-luna` | 本地 Magpie 网关，回退用 |

OpenCode Go 端点需要额外请求头：

```
x-opencode-session: prompt-optimizer
Origin: https://opencode.ai
Referer: https://opencode.ai/
User-Agent: <浏览器 UA>
```

**这几个头不加会返回 400 MissingSessionID**，是踩过的坑。

### 3.3 成本

Go 订阅下实测 `cost=0`（不额外计费）。若换付费模型，按 token 计。

### 3.4 性能优化清单

按收益排序，移植时优先做前两条：

1. **并行生成三条** — 14.5s → 5.6s
2. **流式填充** — 首条 2.8s 可见，而非等全部完成
3. **先出骨架屏** — 面板 0 秒可见
4. 缩短 system prompt — 首 token 从 7.5s 降到 2.2s（prompt 越长，模型思考越久）
5. 连接复用 — **实测无收益**，服务端生成才是瓶颈，不要在这上面花时间

---

## 4. iOS 上的硬限制（重要）

这一节决定项目形态，请务必先看。

### 4.1 做不到：跨应用的输入框悬浮按钮

iOS 沙盒规定，一个 app 不能：
- 读取其他 app 的界面结构
- 在其他 app 上绘制悬浮窗
- 向其他 app 注入按键或点击
- 监听全局指针位置

所以"在任何应用的输入框旁边自动出现胶囊"这件事，**普通 app 做不到**。

### 4.2 唯一可行的跨应用路径：键盘扩展

`UIInputViewController`（自定义键盘）运行在所有输入框内，可以：
- 读取当前输入框的文本
- 在键盘区域上方绘制自己的界面
- 把生成的文本插入输入框

这是 iOS 上唯一能"在任何 app 里帮你改写"的官方途径。代价：

- 用户必须手动切换到你的键盘
- 键盘扩展内存上限约 60MB，且容易被系统回收
- 无法访问网络？——**可以**，但需要在 Info.plist 声明 `RequestsOpenAccess`，用户需手动授权
- 体验不如系统键盘流畅

### 4.3 另一条路：App 内集成

如果目标只是"在自己可控的 app 里用"，那限制全无：
- `UITextView` / `UITextField` 能直接拿到文本和光标位置
- 可以用 `UITextViewDelegate` 实时监听输入
- 悬浮按钮可以做成 `inputAccessoryView`，天然贴在键盘上方

**建议 ProChat 先做这条**，把优化引擎和 UI 打磨好，再考虑键盘扩展。

### 4.4 触屏上"hover"的替代

原实现的 hover 是为了"不打扰"。触屏没有 hover，替代方案：

| 方案 | 优点 | 缺点 |
|---|---|---|
| 长按选区弹出 | 意图明确，不误触 | 多一步操作 |
| 键盘上方常驻按钮 | 随时可用 | 占空间 |
| 输入停顿 1.5s 后浮现 | 接近原体验 | 需要防抖逻辑 |

推荐**输入停顿触发**：复用原实现的 dwell 思路，只是把"指针静止"换成"键盘无输入"。

---

## 5. 建议的移植顺序

1. **先做优化引擎**（纯逻辑，可单元测试）
   - 三个角度的 system prompt
   - `_is_unfinished` / `_draft_hint` 的判定逻辑
   - 并行流式请求
   - 用同样的草稿做回归，对比输出质量

2. **再做 app 内 UI**（`inputAccessoryView` + 候选列表）

3. **最后评估键盘扩展**（工作量大，且体验有折损）

---

## 6. 已知问题与待办

| 项 | 状态 |
|---|---|
| 听写（麦克风） | **未实现**，点击只提示未接入。需接 Whisper 类 API 或系统语音识别 |
| 微信等 Qt 自绘应用 | 只能按窗口比例猜输入框位置，误差约 30px |
| 风格自动学习 | 只做了数据采集（`history.jsonl`），未做自动提炼 |
| 单元测试 | **无**。当前靠手工验证，移植时建议补上 |

---

## 7. 文件清单

```
src/prompt_optimizer_clipboard.py   主程序（1790 行）
src/launch.vbs                      Windows 启动器
config/config.json                  配置样例（已移除 API key）
config/style_profile.md             风格档案
assets/chip_icon.png                胶囊图形
docs/ARCHITECTURE.md                架构与模块说明
docs/PORTING-TO-IOS.md              本文档
docs/RUNBOOK.md                     运行与调试说明
```
