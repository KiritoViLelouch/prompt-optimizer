# Prompt Optimizer 2.1 独立核心交接

**GO** 提交独立核心供维护者审核。**NO-GO** 集成或放行 2.1，等待 DSH 的稳定 SHA 和 Windows 原生必验记录。

普通优化入口已接上新核心。新配置默认一个 Quick 候选，普通缓存命中零请求，未命中成功路径一次生成。保留旧配置的 1–6 路及其有效详略。核心可保存主要场景，并以独立快照处理候选的流式预览、版本选择、反馈、手动编辑和换模型确认。场景引导和候选操作要在 DSH 验收后的 Qt 集成中接入。

| 版本 | 分支或提交 |
| --- | --- |
| 固定核心起点及核对时的 PR #12 head | `feat/pyside6-ui-migration` · `4f5c0f9b8ac1c533743367dfbb1982db1a126dc5` |
| PR #12 base | `feat/ui-v2-capsule-i18n` · `b2ddc1f449c0a2f9fa29db3f4bbb88c8656686ab`，为固定起点的祖先 |
| Cloud 待审核心 | `codex/prompt-optimizer-2.1-core`。在此分支执行 `git rev-parse HEAD` 取得确切复测 SHA |
| DSH 原生基线及 2.1 集成提交 | NOT RUN，待交接 |

[Draft PR #12](https://github.com/KiritoViLelouch/prompt-optimizer/pull/12)

## 离线矩阵

环境为 Cloud Linux，Python 3.12.14，PySide6 Essentials 6.8.3，Tk 9.0，Xorg dummy display / Qt XCB。配置、缓存、历史、网络、剪贴板与焦点均使用临时路径或替身。

| 验收面 | 固定基线 | 2.1 独立核心 |
| --- | --- | --- |
| Qt offscreen 200% | 8 PASS | 8 PASS，现有 GUI 夹具 |
| Linux XCB 回归 | 23 项执行，其中 3 个 Tk 子用例断言 FAIL | 42 项执行，同样 3 个 Tk 子用例断言 FAIL |
| 19 项独立核心回归 | 2.1 新功能无需在基线执行 | PASS，覆盖默认与旧槽位、场景和深度、缓存、请求与版本边界、错误及凭据替身 |
| 24 个固定案例及 4 个评分对照用例 | 24 个初始生成/缓存模拟回放通过；B21–B24 的多轮版本操作 NOT RUN | PASS，覆盖 B01–B24、缓存重放与多轮操作。真实生成质量、延迟、用量和费用 NOT RUN |
| 双语视觉取证 | 既有迁移截图供参照 | Linux XCB 100/125/150/200% 每档 48 张 PNG，覆盖中英双语、浅深主题、胶囊、候选和设置，以及正常、Hover、Pressed、Loading、Error。新 2.1 控件截图 NOT RUN |
| Win32 原生焦点、热键、侧键、透明区及跨进程命中 | NOT RUN | NOT RUN |
| Windows 原生剪贴板、安全替换/复制回退、编辑焦点、混合 DPI 和跨屏 | NOT RUN | NOT RUN |
| Windows Credential Manager、配置持久化和 Tk 交互回退 | NOT RUN | NOT RUN |
| 官方新直连真实验收 | NOT RUN | NOT RUN，三个新直连适配器不在生成白名单 |

Tk 失败均出现在 `test_capsule_text_and_hit_alignment_all_dpis` 的英文紧凑胶囊，100% 的 108/118 逻辑像素及 125% 的 108 逻辑像素。预期中央文字右界留在中段安全边距内，实测分别为 `88 > 82`、`94 > 90`、`103 > 102`。固定提交与核心分支在此环境表现相同。迁移报告的历史 23 项通过来自另一组 Linux 环境。

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements-qt.txt
.venv/bin/python -m unittest discover -s tests -p test_prompt_optimizer_21.py -v
QT_QPA_PLATFORM=xcb .venv/bin/python -m unittest discover -s tests -v
QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 .venv/bin/python -m unittest discover -s tests -p test_qt_migration.py -v
.venv/bin/python tests/benchmark_2_0.py --output benchmark-2.0.json
.venv/bin/python scripts/check_ui_locales.py
```

XCB 测试和截图需要运行中的 X11 display。设置 `QT_SCALE_FACTOR` 为 `1`、`1.25`、`1.5` 或 `2`，运行 `python tests/capture_qt_ui.py <output-dir>` 记录该档。Windows 真机在一次性编辑器中运行 `python .\tests\windows_ui_fixture.py --ui qt`，并按迁移文档验证 `--ui tk`。 [Windows 迁移验收](QT-MIGRATION.md#windows-真机验收与回退)

## 模型、用量与费用

下列六条使用基线相同的请求端点及 API ID。复合 ID 只用于本地配置、缓存、版本和度量。输出上限按 Quick / Deep / 预测分别配置。Gemini 的基线 2500 输出预算下限由回放覆盖，真实截断率待复测。输入以 UTF-8 字节和消息封包余量做保守检查，超预算会拒绝，API Token 用量与本地估算分别记录。

| 供应商 | 基线保留的复合模型 ID | 离线契约 | 新直连 |
| --- | --- | --- | --- |
| OpenCode Go | `opencode:gpt-6-luna`、`opencode:deepseek-v4.1-flash`、`opencode:glm-5.3-flash` | PASS | 本次未进行生成验收；连接测试暂无已确认的无生成探测 |
| Gemini | `gemini:gemini-3.1-flash-lite`、`gemini:gemini-3.5-flash-lite`、`gemini:gemini-3.8-flash` | PASS | 本次未进行生成验收 |
| OpenAI | 待验证 | PASS | NOT RUN |
| Anthropic | 待验证 | PASS | NOT RUN |
| DeepSeek | 待验证 | PASS | NOT RUN |

2026-12-07 核查时，Cloud 的外部文档站点返回代理 403。OpenAI 官方 SDK 交叉核对了 Chat Completions 的 `max_completion_tokens`、`stream_options` 和公开模型查询。Anthropic 官方 SDK 交叉核对了 Messages 参数、流式事件及 `/v1/models`。DeepSeek 官方库确认提供兼容 OpenAI 的 API。本环境未完成正式文档对新路由的模型 ID、账号可用性和计费核查。待证实的新路由继续禁用，Qwen 和 Haiku 留在复测清单。 [OpenAI 官方 SDK](https://github.com/openai/openai-python/tree/22bb48120f0835d23f049e198f95dcb29d982c2f/src/openai) · [Anthropic 官方 SDK](https://github.com/anthropics/anthropic-sdk-python/tree/002aeffc6647e6980d34c7107f71862017fd30ff/src/anthropic) · [DeepSeek 官方库](https://github.com/deepseek-ai/DeepSeek-V3/blob/9b4e9788e4a3a731f7567338ed15d3ec549ce03b/README.md#5-chat-website--api-platform)

待补核对入口包括官方端点、参数与价格。生成用量或价目缺失时，报告金额留空。涉及真实付费的下一轮测试须在明确路由、调用次数、费用上限并获授权后运行。 [OpenAI API](https://platform.openai.com/docs/api-reference/chat/create) · [OpenAI 价格](https://openai.com/api/pricing/) · [Anthropic API](https://platform.claude.com/docs/en/api/messages-streaming) · [Anthropic 价格](https://platform.claude.com/docs/en/about-claude/pricing) · [DeepSeek API](https://api-docs.deepseek.com/api/create-chat-completion) · [DeepSeek 价格](https://api-docs.deepseek.com/quick_start/pricing) · [Gemini 兼容协议](https://ai.google.dev/gemini-api/docs/openai) · [OpenCode Go](https://opencode.ai/docs/go/)

初始操作上限为每个启用槽两次，最多 12 次，且每个逻辑请求只在无可见输出的暂时性失败上重试。截断、空结果、鉴权、429、取消及无准入路由时终止。每次尝试受套接字超时约束，客户端在处理数据时检查操作截止时间。同步系统网络 I/O 返回后才能响应取消。初始正常缓存有版本区隔，迭代不读写普通缓存。离线报告中的响应、延迟和用量均来自模拟，评分逻辑以显式人工判据测试硬失败，候选权重等待实测校准。

## 配置、凭据和回退

- 无既有配置时默认一条候选。已有配置未指定候选数时保留旧版默认三条。槽位数量决定启用范围，范围以上的槽位字段继续保留。旧配置的简要和详细分别映射 Quick 和 Deep。固定双版本和旧版同模型双槽的详略规则仍生效。
- 可唯一迁移的旧模型名保存为复合 ID。未知模型保留原值，请求前拒绝。旧 URL 记录继续保留。若旧凭据绑定在自定义端点，须先明确改用可信路由。凭据托管可保存引用状态，旧明文值不会自动移到新的配置字段。
- 旧凭据读取次序为环境变量、旧配置字段、旧密钥文件。环境变量覆盖键配置，即使它为空，随后仍可读取旧文件。Windows Credential Manager 的托管项优先。删除托管值会写入空记录以阻止无提示恢复旧来源。旧来源可由独立操作重新启用。配置路径的哈希将托管项隔离到对应 profile。 [CredWriteW](https://learn.microsoft.com/windows/win32/api/wincred/nf-wincred-credwritew) · [CredReadW](https://learn.microsoft.com/windows/win32/api/wincred/nf-wincred-credreadw)
- 从 2.1 回退到迁移前代码时，先停止进程并恢复升级前独立保存的配置副本。旧版使用无供应商前缀的模型字段，且不会读取 2.1 的凭据仓库。原有旧缓存文件仍可保留。若只回退界面，在相同 2.1 checkout 下使用 `PROMPT_OPT_UI=tk` 和同一临时配置。

## DSH → Cloud → 维护者

1. DSH 提供稳定分支、确切 SHA、Windows 版本和 DPI、原生必验矩阵、截图、修复清单及剩余问题。Cloud 核对记录后从该 SHA 开独立 2.1 集成分支。
2. Qt 接入场景引导和持久化切换、已提交版本操作、Providers 界面及明确的跨供应商确认。主线程按四个请求 ID 筛选消息，流式片段只能作临时预览。替换前复核原窗口、焦点和选区，失败时执行复制回退。基线含旧粘贴行为，在完成此步骤前不满足 2.1 放行。
3. 在确切集成 SHA 重跑离线矩阵和 Windows 原生验收。真实中英文截图用于更新两份 README。维护者根据证据决定合入，未验的直连路由继续禁用。
