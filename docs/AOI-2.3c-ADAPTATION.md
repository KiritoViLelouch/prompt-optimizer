# AOI 2.3c · Adaptive Optimization

2.3c 叠加 Automatic Learning。设置 → 常规 → 本地偏好 → 记忆中心提供独立的启用、学习、应用、全文保留、示例外发和云端语义授权。默认无 AOI 数据库，无采集和注入。原 2.2 档案与手动风格采用各自的配置。

## 请求与权限

- 在 Session 创建时，使用当前 Scenario、Prompt Profile ID 和用户填写的目标 AI 来编译快照。项目或目标规则优先于场景及通用规则，尊重手动或固定规则、当前请求及当前反馈。无匹配、权限关闭或数据库不可读时沿用 2.2。
- 最多 5 条规则和 2 条示例，AOI JSON 数据上限为 1,900 UTF-8 字节。约 475 Token 是 bytes/4 的估算，真实 Token 取决于 tokenizer。现有请求预算不足时丢弃 AOI 内容，保留原始草稿。
- 正常前台仍走原模型接口。缓存键仅在实际加入 AOI 时额外覆盖编译器版本和有序的规则/示例内容及版本。接受缓存、发送、重试和提交完整响应时复核有效性，撤回权限可中止后续使用。
- 动态示例使用独立授权、明确作用域、可信手工编辑来源或手工精选的抽象模板。历史命令和私密原文不做示例。FTS5 trigram 通过能力探测启用，短中文及缺少 FTS5 时采用绑定参数的子串匹配。
- 云端语义学习使用独立的来源许可、模型、请求 / Token / 微美元上限。显式开启后，空闲 60 秒可运行一次有界批次，或通过记忆中心手动触发。未知用量停止后续发送。真实收费与生成质量尚未执行。
- 设置修改、来源删除和安全撤销触发权限版本和来源校验，现有缓存条目继续保留且旧 AOI 条目无法越过快照校验。清除 AOI 逻辑删除其数据库中的记录，尝试 WAL checkpoint。用户备份、旧数据、第三方已经收到的内容及 SSD 物理残留不在此操作范围。

## 实测

| 项目 | 结果 |
| --- | --- |
| 上一阶段 | PASS，97 项 |
| 全量 XCB 与 Tk | PASS，105 项 |
| AOI 核心专项 | PASS，25 项，包含 20 条 raw-only 自动晋升到实际改写请求构造、范围隔离、预算、撤销、缓存、无 FTS 回退和索引增删改 |
| 记忆中心双语交互 | PASS，实际 Qt 设置入口、授权保存、单独暂停学习，以及零额外提供商调用 |
| 原界面像素锁 | PASS，24 张 QWidget 截图所有 RGBA 像素一致 |
| Benchmark 2.0 与语言资源 | PASS，24 回放与 4 对照，370 个资源键 |
| Windows 原生、物理混合 DPI、付费调用与真实个性化效果 | NOT RUN |

Linux Xvfb / Qt XCB 真实渲染。 [中文开关](assets/aoi/zh-CN-controls.png) · [中文偏好](assets/aoi/zh-CN-rules.png) · [English settings](assets/aoi/en-controls.png) · [English rules](assets/aoi/en-rules.png) · [原图像素校验](assets/aoi/frozen.json)

离线复跑可使用仓库已有的 XCB Qt 安装，通过 tests/capture_aoi.py 采集新界面，通过 tests/capture_design_lock.py 采集原界面。确定性规则目前采用有限的双语词表，外部选择和缺失作者证据的旧历史不会自动晋升。Codex / DSH 专用来源适配、实际外部收费与 Windows 原生功能留待独立验收。
