# 2.1 交互与原生验收

## 开发基线

| 工作 | 已核实状态与提交 |
| --- | --- |
| PR #11 UI 2.0 | Open Draft，以 `main` 为目标，head `b2ddc1f449c0a2f9fa29db3f4bbb88c8656686ab`。 |
| PR #12 PySide6 Widgets | Open Draft，叠加在 #11，head `4f5c0f9b8ac1c533743367dfbb1982db1a126dc5`。 |
| PR #13 2.1 核心 | Open Draft，叠加在 #12，head `d8ec84bb5c2e176b492bf00eb96c243a391278cb`。此提交用于新分支的起点及 Draft PR 的比较基线。 |
| Windows QA | 分支 `qa/windows-native-acceptance` 基于 #12，提交 `5fcd722a80b099d483341700fbcc44805cb430cd`。其历史报告记录 Windows 11、单屏 175%、23 项通过以及 48 张截图。将该提交移植到独立分支成为 `83cbed831e2d6c9f1681dfa7b246e0ebeca6161b`，保留复选框文字、tooltip 取证和 UTF-8 修复。 |

[PR #11](https://github.com/KiritoViLelouch/prompt-optimizer/pull/11) · [PR #12](https://github.com/KiritoViLelouch/prompt-optimizer/pull/12) · [PR #13](https://github.com/KiritoViLelouch/prompt-optimizer/pull/13) · [Windows QA 提交](https://github.com/KiritoViLelouch/prompt-optimizer/commit/5fcd722a80b099d483341700fbcc44805cb430cd)

## Linux Qt 与离线回归

| 项目 | 结果 |
| --- | --- |
| 单选场景、未选择禁用、保存、之后在设置中切换 | **PASS**。五个场景与核心策略共用配置，测试确认选择流程不触发生成。 |
| 1–6 路、短结果与长文、屏幕边缘及双语布局 | **PASS**。短示例无需滚动。数字键仅在精简态触发候选替换。 |
| 轻量反馈、建议、深度、完整和比较 | **PASS**。打开或切换不发生成请求。提交只作用于当前候选，版本追加、切换后可见。 |
| 流式保护、迟到消息、失败和原稿 | **PASS**。临时流式文本不可复制或替换，旧版本保留。新会话隔离旧 ID，反馈输入中的数字不触发替换。 |
| 安全替换、复制和 Tk 回退 | **PASS**（平台替身）。复核前台窗口、焦点与复制回读的选区。选区或焦点变化时只复制。Tk 走同一回读验证。修复了 Linux 下一部分极窄英文 Tk 胶囊在位图后备字体下的边界问题。 |
| 候选模型、详略、缓存、预测与请求层白名单 | **PASS**。现有核心离线套件、模拟事件与迁移回归通过。 |
| 五家供应商、元数据测试与密钥操作 | **PASS**（平台替身）。UI 传入当前供应商，测试只调用元数据边界。保存与删除交给既有凭据后端，测试值未写普通配置。显示开关作用于输入框中的新密钥。 |
| 胶囊三个动作、悬停、冷却、alpha、热键线程 | **PASS**（Qt 或平台替身）。翻译、点击与热区测试通过。 |
| 单屏四档缩放及负坐标转换 | **PASS**。100%、125%、150%、200% 均完成双语 Qt 测试与截图。物理多屏未测。 |
| Benchmark 2.0 | **PASS**。24 个固定回放与 4 个评分对照。 |

最终 Linux XCB 全量 **46 PASS**。Qt 子集每档 **11 PASS**。本地化资源检查 **PASS**。复跑示例使用运行中的 X 显示器或 Windows Qt，实际全部模型生成走离线替身。

```bash
python -m pip install -r requirements-qt.txt
python -m unittest discover -s tests -v
QT_SCALE_FACTOR=2 python -m unittest discover -s tests -p test_qt_migration.py -v
QT_SCALE_FACTOR=2 python tests/capture_design_lock.py /tmp/prompt-optimizer-render-200
python tests/benchmark_2_0.py --output /tmp/prompt-optimizer-benchmark.json
python scripts/check_ui_locales.py
```

## Windows 原生验收

| 项目 | 本分支状态 |
| --- | --- |
| 全局热键、鼠标侧键以及胶囊热区和冷却 | **NOT RUN** |
| 非激活浮窗与展开后键盘焦点、编辑器焦点与选区恢复 | **NOT RUN** |
| 原生剪贴板替换、失效目标下复制回退、Tk 原生回退 | **NOT RUN** |
| 透明区命中穿透与 DWM 合成 | **NOT RUN** |
| 多显示器混合 DPI、跨屏和边缘定位 | **NOT RUN** |
| Windows Credential Manager 原生存取与删除 | **NOT RUN** |
| 实机 CPU、内存和长时间运行 | **NOT RUN** |
| 真实供应商连通、费用、性能与模型输出质量 | **NOT RUN** |

在 Windows 一次性编辑器中使用 `python tests/windows_ui_fixture.py --ui qt` 检查原生行为，使用 `--ui tk` 检查回退。混合 DPI、两档以上原生缩放与 DWM 效果须在本分支提交复验。 [原生验收分项](../../docs/QT-MIGRATION.md) · [视觉验收](visual-checklist.md)
