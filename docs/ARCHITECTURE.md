# 架构说明

## 总体结构

主程序由一个 Python 文件实现，使用标准库，可选加载 UI Automation 和预测模块。核心流程如下。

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

主循环和 Tk UI 线程常驻，启用芯片时另有检测线程。

| 线程 | 职责 | 约束 |
|---|---|---|
| 主线程 | `GetMessageW` 消息循环，接收热键 | 阻塞等待，不做事 |
| UI 线程 | 独占 Tk root，所有窗口操作 | **唯一允许碰 Tk 的线程** |
| 检测线程 | 轮询焦点控件，默认悬停模式最长 0.08 秒间隔 | 持有 UIA 的 COM 上下文 |

热键或侧键触发后台采集，候选生成在线程池并行执行，UI 消息通过 `_ui_post()` 入队。卡片上的复制和替换处理由 Tk 点击回调发起。启动时，程序还会单独尝试 TLS 和全局模型预热。

```text
检测线程 ──_ui_post(("chip_track", rect))──→ 队列 ──→ UI 线程
生成线程 ──_ui_post(("picker_update", i, t))──→ 队列 ──→ UI 线程
```

**为什么不用回调直接操作窗口**：Tk 不是线程安全的，跨线程调用会随机崩溃。这个约束必须保留。

## UI 2.0

[界面组件](../src/ui_design.py)集中定义主题、滚动面板、候选卡片和三区胶囊。用户可见的 Tk 文案由[双语字典](../src/ui_strings.py)管理，界面语言和模型内容保持独立。后台工作通过请求标识投递候选进度。浮窗仅接收自身请求的更新，并在 Tk 空闲时合并尺寸测量。

## 关键数据结构

### `_chip` — 胶囊状态

```python
{
  "win":           Toplevel | None,   # 窗口对象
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

### `_picker_state` — 浮窗状态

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
