# 架构说明

## 总体结构

主程序保留 Win32 输入处理、模型、配置、缓存与预测逻辑。Qt 前端通过事件接收业务结果，UI Automation 和预测模块继续按配置加载。

```text
┌─────────────────────────────────────────┐
│ 触发层                                    │
│  · 鼠标侧键（低级钩子，可吞事件）           │
│  · 键盘热键 Ctrl+Shift+Alt+P              │
│  · 输入框内胶囊（hover 四条件门控）         │
└────────────────┬────────────────────────┘
                 ↓
┌─────────────────────────────────────────┐
│ 处理层                                    │
│  · 取草稿（剪贴板 / 选区）                 │
│  · 草稿分类（完整 / 未完成 / 短种子）       │
│  · 缓存优先，再并行流式生成 1–6 条                    │
└────────────────┬────────────────────────┘
                 ↓
┌─────────────────────────────────────────┐
│ 呈现层                                    │
│  · 浮窗（骨架屏 → 逐条填充 → 选择）         │
│  · 写回（剪贴板 + 模拟粘贴）                │
└─────────────────────────────────────────┘
```

## 线程模型

| 线程 | 职责 | 约束 |
|---|---|---|
| 主线程 | `QApplication` 事件循环、Qt 窗口与绘制 | 独占 Qt 控件 |
| Win32 输入线程 | 注册热键和鼠标钩子，运行 `GetMessageW` 循环 | 注册、泵和注销在同一线程 |
| 检测线程 | 轮询焦点控件，默认悬停模式最长 0.08 秒间隔 | 持有 UIA 的 COM 上下文 |
| 业务线程 | 采集、生成、流式更新、粘贴与历史记录 | 通过 `_ui_post()` 发布界面事件 |

Qt 后端将 `_ui_post()` 接到 `QtRuntime.incoming`。即使事件来自工作线程，槽函数也通过 `QueuedConnection` 在主线程执行。候选窗按请求标识过滤更新，用单次计时器合并同一批流式内容的尺寸测量。Tk 回退继续用原有 Tk 消费队列和独立 UI 线程。

## UI 2.0

[Qt 前端](../src/ui/qt)包含控制器、三个主界面和共享样式及矢量图标。 [设计 Tokens](../src/ui_tokens.py)和[双语字典](../src/ui_strings.py)由两套界面共用。界面语言独立于草稿和模型输出。点击复制或替换时，控制器调用现有的剪贴板和粘贴逻辑。

## 关键数据结构

### `_chip` — 胶囊状态

```python
{
  "win":           QWidget | Toplevel | None,   # 窗口对象
  "visible":       bool,              # 当前是否显示
  "rect":          (l,t,r,b) | None,  # 当前输入框矩形
  "pill_rect":     (l,t,r,b) | None,  # 胶囊自身矩形
  "anchor_point":  (x,y) | None,      # 出现时的指针位置（safe triangle 锚点）
  "in_field":      bool,              # 上一帧是否在框内
  "dwell_since":   float | None,      # 静止计时起点
  "dwell_origin":  (x,y) | None,      # 静止判定基准点
  "cooldown_until": float,            # 冷却截止时间戳
  "last_hide_point": (x,y) | None,    # 上次隐藏时胶囊的位置
  "excluded":      str | None,        # 被排除的进程名
}
```

### `_picker_state` — Tk 回退的浮窗状态

```python
{
  "win":    Toplevel | None,
  "cards":  [{"body": Label, "state": Label, "filled": bool}, ...],
  "draft":  str,        # 原始草稿
  "anchor": (x,y),      # 弹出位置
}
```

## 触发判定流程

```text
_on_chip_track(rect)
  │
  ├─ 无胶囊窗口 → 创建
  ├─ 无输入框   → 隐藏，返回
  ├─ 浮窗开着   → 隐藏，返回
  ├─ 进程被排除 → 隐藏，返回
  │
  ├─ [已显示] ─┬─ 在框内 / 胶囊上 / safe triangle 内 → 保持
  │            ├─ 刚离开 → 启动 grace 计时
  │            └─ grace 到期 → 隐藏 + 记录冷却
  │
  └─ [未显示] ─┬─ 不在框内 → 清空计时
               ├─ 冷却期内且未移远 → 不显示
               ├─ 移动超过容差 → 重置 dwell 起点
               ├─ dwell 未满 → 不显示
               └─ 全部满足 → 显示
```

## 输入框检测的三层降级

```text
1. UIA 找焦点控件
   ↓ 找到
2. 沿父链向上最多 5 层，检查每层
   ├─ 是自己的窗口 → 跳过，继续向上
   ├─ 尺寸过大（>1800 宽 / >700 高 / >40% 屏幕）→ 拒绝
   ├─ 有 TextPattern 且 selection 有矩形 → 采用
   └─ 是 EditControl/DocumentControl 且尺寸合理 → 采用
   ↓ 找不到
3. 检查前台窗口是否是自绘应用（Qt 类名）
   ├─ 是 → 按窗口比例推算输入框区域
   └─ 否 → 放弃
```

第 3 层是给微信这类 Qt 应用的兜底，精度有限（误差约 30px）。

## 生成流程

```text
process_selection()
  │
  ├─ 取剪贴板 / 选区
  ├─ 长度校验（默认小于 2 或大于 12000 拒绝）
  ├─ 立即投递 ("picker", draft, [], anchor)   ← 面板先出
  │
  └─ generate_candidates_streaming()
       │
       ├─ 线程池为每个活跃槽位查缓存（1–6，默认 3）
       ├─ 缓存未命中按槽位角度、模型、详略组装请求
       ├─ 模型名决定 Go 或 Gemini 路由，流式回调发送部分文字
       └─ 部分、完成或缓存结果 → _ui_post("picker_update", i, text)
```

## 配置文件作用

查看[配置模板](../config/config.example.json)和[运行手册](RUNBOOK.md#配置项速查)。主程序还读取模板之外的配置项，比如 `history_enabled` 和 `cache_enabled`。

- **后端**：`gateway` / `model` / `session`
- **触发**：`mouse_side_button` / `swallow_side_button`
- **胶囊**：`chip_enabled` / `chip_hover_only` / `chip_dwell_sec` / `chip_move_tolerance` / `chip_leave_grace` / `chip_rearm_sec` / `chip_rearm_distance` / `chip_alpha` / `chip_exclude` / `chip_field_max_w` / `chip_field_max_h` / `qt_fallback_classes`
- **浮窗**：`picker_enabled` / `candidates` / `seed_min_chars`
- **风格**：`style_profile` / `history_enabled`

## 数据文件

默认根目录为 `%USERPROFILE%\.prompt-optimizer`。

| 文件 | 内容 |
| --- | --- |
| `config.json` | 本地配置，接受可选密钥字段。共享前应检查。 |
| `style_profile.md` | 个人风格档案。改写时会随提示词发往所选端点。 |
| `history.jsonl` | 替换后采样草稿与结果，上限 500 条。 |
| `result_cache.json` | 生成结果及模型、角度、详略等元数据。 |
| `runs.log` | 运行状态、模型、字符数、耗时和异常等诊断。 |
| `.gokey`、`.gemini_key` | API 密钥，明文保存于本地。 |

预测开启后，按热键可从本地 Codex / dsh 会话读出受长度限制的近期对话并发给全局模型。改写流程使用选区或剪贴板和可选风格档案。
