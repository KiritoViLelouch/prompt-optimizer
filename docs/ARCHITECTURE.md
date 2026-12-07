# 架构说明

## 总体结构

单进程、单文件、无第三方依赖（`uiautomation` 为可选）。核心是三层：

```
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
│  · 并行流式生成三条候选                    │
└────────────────┬────────────────────────┘
                 ↓
┌─────────────────────────────────────────┐
│ 呈现层                                    │
│  · 浮窗（骨架屏 → 逐条填充 → 选择）         │
│  · 写回（剪贴板 + 模拟粘贴）                │
└─────────────────────────────────────────┘
```

## 线程模型

三个常驻线程，通过队列通信：

| 线程 | 职责 | 约束 |
|---|---|---|
| 主线程 | `GetMessageW` 消息循环，接收热键 | 阻塞等待，不做事 |
| UI 线程 | 独占 Tk root，所有窗口操作 | **唯一允许碰 Tk 的线程** |
| 检测线程 | 每 0.08-0.12s 轮询焦点控件 | 持有 UIA 的 COM 上下文 |

工作线程（生成候选、粘贴）按需创建，结果通过 `_ui_post()` 投递回 UI 线程。

```
检测线程 ──_ui_post(("chip_track", rect))──→ 队列 ──→ UI 线程
生成线程 ──_ui_post(("picker_update", i, t))──→ 队列 ──→ UI 线程
```

**为什么不用回调直接操作窗口**：Tk 不是线程安全的，跨线程调用会随机崩溃。这个约束必须保留。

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

```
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

```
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

```
process_selection()
  │
  ├─ 取剪贴板 / 选区
  ├─ 长度校验（<2 拒绝，>12000 拒绝）
  ├─ 立即投递 ("picker", draft, [], anchor)   ← 面板先出
  │
  └─ generate_candidates_streaming()
       │
       ├─ 三个线程并行，每个跑一个角度
       │    ├─ minimal      精简
       │    ├─ predictive   预测补完
       │    └─ structured   结构化
       │
       └─ 每条流式回调 → _ui_post("picker_update", i, partial)
```

## 配置文件作用

`config.json` 全部键名与默认值见 `config/config.json`。分组：

- **后端**：`gateway` / `model` / `session`
- **触发**：`mouse_side_button` / `swallow_side_button`
- **胶囊**：`chip_enabled` / `chip_hover_only` / `chip_dwell_sec` / `chip_move_tolerance` / `chip_leave_grace` / `chip_rearm_sec` / `chip_rearm_distance` / `chip_alpha` / `chip_exclude` / `chip_field_max_w` / `chip_field_max_h` / `qt_fallback_classes`
- **浮窗**：`picker_enabled` / `candidates` / `seed_min_chars`
- **风格**：`style_profile` / `history_enabled`

## 数据文件

| 文件 | 内容 | 是否含敏感信息 |
|---|---|---|
| `config.json` | 配置 | 否 |
| `style_profile.md` | 风格档案 | 否（个人偏好描述） |
| `history.jsonl` | 草稿与结果采样，上限 500 条 | **是**（用户输入原文） |
| `runs.log` | 运行日志 | 含草稿片段，**是** |
| `.gokey` | API key | **是**，未包含在移植包内 |
