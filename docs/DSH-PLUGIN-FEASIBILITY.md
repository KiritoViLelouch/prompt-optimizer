# 能否把输入预测做成 dsh 插件：可行性评估

> 依据是本机 dsh 0.2.1-rc.2 的安装内容：包 README、类型声明、以及官方插件开发 skill
> （`dsh-agent-preset/skills/cordis-plugin-development/`）。所有结论标注了出处。

---

## 结论先说

**能做，而且比外部工具更接近 Claude Code。**

上一轮我说"内联显示做不到"，那是针对外部程序说的。在 dsh 插件里，这一条**不成立**——dsh 提供了槽位系统，插件可以往输入区渲染 UI。

但有四件事会卡住，其中两件需要先验证。

---

## 一、能直接接入的部分

### 1. 自动触发（Claude Code 的核心体验）

`practices.md` 明确写：

> Wait on durable events such as `turn/end`, `assistant/message`, or `tool/result`; render live tokens from `agent/assistant-stream`. Do not poll `agent/status`.

**`turn/end` 就是"这一轮回答结束"的信号。** 监听它就能做到"回答完自动预测"，不需要热键。

而且官方已有同构范例：`dsh-session-title` 就是"监听会话事件 → 调一次辅助模型 → 产出一段短文本 → 给客户端显示"。预测和它形状完全一样。

### 2. 读对话

两种方式，官方推荐后者：

| 方式 | 说明 |
|---|---|
| `session.deriveMessages()` | 把会话日志投影成模型看得到的 `Message[]`，增量缓存 |
| `ctx.sessionProjections` | **推荐**。`apply(state, event)` 是纯同步函数，忽略的事件返回同一引用，零成本 |

`practices.md`：*"Keep per-session state derived from the log in a `ctx.sessionProjections` unit instead of subscribing to `session/event` and rescanning."*

比现在读磁盘强的地方：**没有延迟，不需要解 zstd，不用猜格式**。

### 3. 调模型 —— 而且能复用缓存

`ctx.llm.stream({ provider, model, messages })` 是唯一受支持的模型调用入口。

关键：如果把 `session.deriveMessages()` 的结果作为 `messages` 传进去，**前缀和主对话完全一致**，provider 的 prompt cache 就能命中。

这是外部工具做不到的。实测外部工具调用 `gpt-6-luna` 时缓存命中 **0%**；而 dsh 自己的请求 `cacheReadTokens: 682880`，说明缓存是生效的。

### 4. 内联显示

官方 UI 插件文档 `ui-plugin.md`：

> For a simple drawing, prefer a slot with allocated space, such as `conversation.composer.dock` when available.

可用槽位（从包 README 提取）：

| 槽位 | 用途 |
|---|---|
| `conversation.composer.dock` | 输入框旁有预留空间的位置 —— **推荐** |
| `conversation.composer` | 接管整个输入框（替换组件） |
| `conversation.input.overlay` | 输入区浮层（`ui-input-trigger` 用它做 / 和 @ 菜单） |
| `shell.overlay` | 全局浮层 |

注册方式（官方模板原文）：

```js
ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({
  name: 'conversation.composer.dock', id: 'my-decoration', order: 5,
}, Decoration));
```

### 5. 填入输入框

`ui-conversation` 文档提供了 `InputActions.captureInsertion()` 和 `insertText(text, span)`——可以插入一段可撤销的纯文本编辑。

比现在"写剪贴板 + 模拟 Ctrl+V"干净得多。

### 6. 安装

不用手写 profile。官方 skill 说：

> use `plugin_manager` with `action: install_bundle` and the absolute package directory as `target`

`install_bundle` 负责改 profile 的 package.json 和 cordis.patch.yml。

模板在 `templates/decoration/`，五个文件：`package.json`、`index.js`、`client.js`、`cordis.patch.yml`、`locale/en.json`、`icon.svg`。

---

## 二、会卡住的部分

### 卡点 1：Tab 接受 —— 语义对不上

`ui-input-trigger` 确实管着 Tab：

> Tab acts on the highlighted completion: a candidate declaring `drill: true` routes through `onPick` with `action: 'drill'`, while an ordinary candidate settles through `action: 'pick'`; without a highlight Tab passes untouched.

但它的 Tab 只作用于**菜单里被高亮的候选**，而候选来自注册进管道的 "source"（斜杠命令、文件引用、会话引用）。

预测不是这三类之一。硬塞进去要伪装成 source，语义上说得通但很别扭；绕开它自己截 Tab 又可能与宿主或其他插件冲突。

**这一条需要实测验证。** 退路是：用 `composer.dock` 上的一个可点击 chip，点击即填入——比 Tab 多一次点击，但确定能用。

### 卡点 2：编辑器内的灰色占位文字

Claude Code 的灰字在输入框**内部**。要复刻，得接管 `conversation.composer` 整个组件——替换而不是装饰。

`ui-plugin.md` 的措辞是 *"Do not replace the app root"*，接管 composer 没被禁止，但意味着你要重实现输入框的编辑、粘贴、附件、快捷键行为，并跟住 dsh 升级。

**风险高于收益。** 折中方案是 `composer.dock` 里的一个 chip，视觉上是"输入框旁边"而不是"输入框里面"。

### 卡点 3：预测结果不能写进会话日志

`practices.md` 明确：

> Do not append session events with a new `type`. … live `Session.append()` cannot set that marker, so the Session would refuse to reopen.

所以预测文本**必须存在插件自己的存储里**（storage service），不能混进会话。这没问题，但意味着插件要自带一个持久化。

### 卡点 4：版本耦合

dsh-purge 的 package.json 里有：

```json
"dshTarget": "0.2.2-rc.5",
"dshTargets": ["0.2.2-rc.5", "0.2.2-rc.1", "0.2.1-rc.5", "0.2.1-rc.2"]
```

插件跟着 dsh 版本走。本机是 `0.2.1-rc.2`，每次 dsh 升级都要验证一遍槽位名和事件名没变。

---

## 三、还需要补的前提

| 前提 | 状态 | 怎么补 |
|---|---|---|
| **确认槽位 props** | 未验证 | 用 `cordis_inspect_query` 查 `Slots.listSubTree`，看 `conversation.composer.dock` 接受什么 props |
| **确认 `turn/end` 的事件形状** | 未验证 | 查 `cordis_inspect_query` 的 `Event` |
| **客户端构建产物** | 手工 | 模板的 `client.js` 是手写的 `window.__ModuleLoader__.load(...)` 形式。组件一复杂就需要构建链（官方说"use the deployment's Client build tooling"，但没有公开的脚手架） |
| **触发策略与预算** | 需决定 | 每轮自动预测 = 每轮一次模型调用。要定上限（比如只在会话空闲 N 秒后预测一次） |
| **持久化** | 需选型 | 预测结果、开关状态存哪。查 inspection 找可用的 storage service |
| **图标与本地化** | 模板要求 | `host-plugin.md` 的显示清单要求有意义的标题、描述、原创图标 |

---

## 四、和现有外部工具的关系

不是替代关系，是分工：

| | dsh 插件 | 现有外部工具 |
|---|---|---|
| 覆盖范围 | 只有 dsh | Chrome、微信、Codex、任何输入框 |
| 上下文 | 实时，进程内 | 读磁盘，有延迟 |
| 缓存 | 可复用会话缓存 | 0 命中 |
| 触发 | 可自动 | 只能热键 |
| 显示 | 内联在输入区 | 独立浮窗 |
| 维护 | 绑定 dsh 版本 | 独立 |

改写在 dsh 里也会受益（现在的外部胶囊在 dsh 里能用，但拿不到会话上下文）。

---

## 五、如果要做的第一步

不是写代码，是**先验证三个未知项**：

1. `cordis_inspect_query` 查 `Slots.listSubTree` → `conversation.composer.dock` 的 props
2. 查 `Event` → `turn/end` 的载荷形状
3. 用 `templates/decoration/` 装一个占位插件，确认 `install_bundle` 路径通、槽位真的出现在页面上

第 3 步装一个静态圆形就能验证整条链。这是最小成本的试探——不写预测逻辑，只确认"能不能挂上去"。

---

## 六、一句话总结

| 问题 | 回答 |
|---|---|
| 能不能做 | **能**，官方有模板、有文档、有同构范例（session-title） |
| 哪部分直接能用 | 自动触发、读会话、调模型（含缓存）、槽位渲染、插入文本、安装流程 |
| 哪部分会卡 | Tab 语义不匹配、编辑器内灰字需接管组件、不能写会话事件、版本耦合 |
| 还缺什么 | 槽位 props 与事件形状的实测确认、客户端构建链、触发预算、持久化选型 |
| 风险最高的 | 接管 `conversation.composer`（不接管则视觉上差一点，但稳） |
