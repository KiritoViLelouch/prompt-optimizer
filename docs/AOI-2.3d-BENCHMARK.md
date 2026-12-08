# Prompt Optimizer 2.3 · AOI 验收

Cloud 复验使用 2.2 草稿 PR #17 的实际 head 为基线，9369995952dc90a90c7d6e8862e2abe687f37d6e。四阶段按链独立交付。开发和验证仅操作仓库及临时合成档案。

| 阶段 | Draft PR 对比 | 说明 |
| --- | --- | --- |
| 2.3a | feat/prompt-optimizer-2.2 → feat/aoi-2.3a-evidence | [证据、导入、SQLite](AOI-2.3a-EVIDENCE.md) |
| 2.3b | feat/aoi-2.3a-evidence → feat/aoi-2.3b-learning | [确定性学习、租约与提案](AOI-2.3b-LEARNING.md) |
| 2.3c | feat/aoi-2.3b-learning → feat/aoi-2.3c-adaptation | [请求、缓存、撤销与双语记忆中心](AOI-2.3c-ADAPTATION.md) |
| 2.3d | feat/aoi-2.3c-adaptation → feat/aoi-2.3d-benchmark | [本次固定回放报告](assets/aoi/benchmark-offline.json) |

## 回放方法

固定时间 2026-11-10 08:00 UTC。合成记录按原时区转成可比较时间，保留会话组和归一化近重复连通簇。跨边界的组整体排除，缺少可信时间的记录不进入回放。此次为前 21 条训练、后 9 条留出，未发生跨边界排除。仅训练记录进入学习数据库，留出稿用于原有的改写调用流程。两条 active 通用规则由 raw-only 原稿自动晋升。保留英文技术术语有 9 个独立组、3 日，结论先行有 6 个独立组、2 日。报告记录证据组和验收时点。

每条留出稿按 A（2.2 兼容请求）、B（相关规则）、C（规则加已授权示例）独立运行一次。同一模型、场景、深度、原稿、策略与评分，响应为固定离线文本。意图指标使用固定字面条件及禁止项。字符级 Levenshtein 分母为候选与合成改稿的最大 Unicode 码点数，两者均空时记 0。该指标测试距离计算和回放能力。目标文本及候选都是合成，真用户效果与三组的真实改写质量留待盲评。

| 合成结果 | A | B | C |
| --- | ---: | ---: | ---: |
| 留出数 | 9 | 9 | 9 |
| 固定意图条件通过 | 9 | 9 | 9 |
| 归一化编辑距离均值（合成示范） | 0.5167 | 0.4213 | 0.4478 |
| 假供应商请求 | 9 | 9 | 9 |

27 次合成请求中，无关注入、夹具内越权泄漏、额外前台模型请求、实际外部请求均为 0。停用、删除与撤销路径在 2.3c 专项测试中验证。原 Benchmark 2.0 保留 24 项回放和 4 项评审对照。

## 性能和验收矩阵

Python 3.12.14、SQLite 3.53.1、WAL 与 FTS5 trigram 的 Cloud Linux 小型合成库。暖检索 P95 **1.026 ms**（120 次），重新开连接 **1.124 ms**（30 次），4 并发 worker **6.373 ms**（96 次）。本地改写构造及核验 P95 **2.040 ms**，基线 P95 **0.024 ms**，两组各 60 次，估算额外 **2.016 ms**。重新开连接测试使用同一主机的 OS 文件缓存。损坏 SQLite 回退测试通过，持写锁时 WAL 读路径为 0.967 ms。本轮达到 15 ms 暖检索和 50 ms 本地额外耗时目标。

| 验收项 | 结果 |
| --- | --- |
| 2.2 原基线与 2.3a / b / c / d 全量 | PASS，79 → 87 → 97 → 105 → 108 |
| Python 3.12 AOI 专项与 Benchmark | PASS，28 项专项，A/B/C 27 次合成请求 |
| 200% XCB Qt | PASS，27 项 |
| 200% offscreen、400 × 400 逻辑工作区 | FAIL，26/27。旧测试期望滚动范围 0 px，实测 23 px，与 2.2 既有结果相同 |
| 设计资源与冻结渲染 | PASS，24 张逐像素一致，记忆中心另有真实 Qt 双语截图 |
| 双语与原 Benchmark | PASS，370 个双语键，24 回放和 4 评审对照 |
| 实际无编辑采用、用户盲评、真实费用和真实 TTFT | NOT RUN |
| Windows 实机 SQLite、外部编辑器 / Undo、实体热键及侧键、混合 DPI、长时间资源 | NOT RUN |

## Windows 隔离验收

1. 在已审查的 2.3 分支旁用独立临时配置运行 Windows 离线夹具。使用 F9 撤销夹具和一次性 Win32 Edit 检验真实焦点、已确认 Undo、非激活浮窗、热键和侧键。在双屏混合 DPI 重测屏边和命中。
2. 在记忆中心授权本地学习，选择合成会话文件和允许范围。从空库确认跨组跨日晋升，测试暂停学习但仍应用、暂停应用但仍积累、重新启用、删除来源和权限撤销。通过备份还原到另一临时路径，验证重启、WAL 和崩溃恢复。
3. 用合成内容确认现金流授权默认关闭。真实提供商收费、语义质量，以及跨时间的人类盲评须分别具备明确预算及授权。关闭总开关或用原 2.2 checkout 回退，继续保留已有配置和 2.2 文件。
4. Codex/DSH 专用导入未启用。未知作者的外部选区仍当作未核实，确定性规则只处理可归因的长期表达。安全示例采用有限抽象模板。真实用户收益取决于可归因资料、同意的范围以及实际任务，当前只验证机制。

复跑入口。

~~~bash
python tests/benchmark_aoi.py --output /tmp/aoi-benchmark.json
python -m unittest discover -s tests -p 'test_aoi*' -v
QT_QPA_PLATFORM=xcb python -m unittest discover -s tests -v
QT_QPA_PLATFORM=xcb python tests/capture_aoi.py /tmp/aoi-memory
~~~
