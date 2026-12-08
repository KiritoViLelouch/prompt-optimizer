# AOI 2.3a · Evidence Foundation

基线为 PR #17 草稿提交 9369995952dc90a90c7d6e8862e2abe687f37d6e，目标分支为 feat/prompt-optimizer-2.2。2.3a 新增 SQLite、授权状态、证据采集和本地导入。

## 证据和数据边界

- 默认关闭，首次运行原优化流程时没有 AOI 文件。启用后，Qt 只提交有界事件到后台工作队列。授权修订号在写入事务中复核，满队列或数据库写入失败时丢弃该事件并保留错误码。
- 一次优化使用原 Session ID 作为操作组。确认手工编辑和提交反馈分别保留独立人工证据。复制、替换回退、已确认粘贴、未确认粘贴、撤销与关闭记录为不同观察结果。候选比较只作辅助。
- 外部编辑器选区无法可靠证明作者，采集为 unknown。旧历史也是 unknown，最多保留原始草稿的结构特征和有限采用信号。能够明确证明作者的本地会话可以通过下列结构导入。
- 默认只保存结构特征与安全、可归因的短引文。原稿、AI 文本、确认后的手工编辑和反馈分列。完整保留须独立授权，密码、凭据等已知敏感输入仍过滤。
- 项目范围使用已选 Prompt Profile 的 ID 或显式授权的项目标识。当前 provider/model 仅描述候选来源。来源默认禁止语义学习外发。

## 本地导入契约

用户选择 JSON 数组、JSONL 文件或包含这两种文件的一层目录。每行/项包含 schema_version 为整数 1，稳定的 source_id、event_id 和 conversation_id，author、provenance、text、occurred_at，及可选 scenario。human 与 human_message 同时出现才被认作导入方证明的人类发言。AI、系统、工具、自动化及缺少来源证明的记录单列。没有时区的原时间可保留，历史日期留空。重复导入按稳定来源去重，旧历史的所有条目共用一个未知组，避免人工制造独立行为。预览包含数量、日期范围、过滤及缺失元数据。导入只读取明确选定的文件。

## SQLite 与验收

真实 DDL 位于 [schema.sql](../src/aoi/schema.sql)。连接启用外键。初始化检查文件完整性和 schema 版本，尝试 WAL，记录实际模式和 FTS5 trigram 能力。读取默认锁等待 15 ms，后台写入 5 秒。备份走 SQLite backup API，并拒绝覆盖已有目标。

| 测试 | 结果 |
| --- | --- |
| 2.2 基线 XCB/Tk 离线 | PASS，79 项 |
| 2.3a XCB/Tk 离线 | PASS，87 项 |
| 2.3a 专项（Python 3.12） | PASS，8 项，含备份、损坏、并发、旧历史、来源和写入授权 |
| Benchmark 与双语 | PASS，24 回放、4 评审对照，273 个双语键 |
| Windows 原生输入和历史真实用户数据 | NOT RUN |
| 真实 API | NOT RUN |

测试使用 Linux Xvfb、Qt 6.8.3 和隔离的合成资料。复跑使用 `python -m unittest discover -s tests -p test_aoi_evidence.py -v`，全量使用仓库的 XCB 测试入口。2.3a 交付授权与采集接口，产品设置入口随 2.3c 交付。
