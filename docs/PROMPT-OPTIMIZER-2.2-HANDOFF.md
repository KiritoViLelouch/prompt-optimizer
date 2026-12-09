# Prompt Optimizer 2.2 验收

实际基线为 PR #16 合并后的 `dd5f143cb44d3fb0fbbb3f9cc402d14e574cd96f`。2.2 分支 `feat/prompt-optimizer-2.2` 的 Draft PR 目标为 `qa/windows-v2.1-final-acceptance`。核验时 PR #15 仍为草稿，base 为 `feat/ui-v2.1-final-design`，head 与 2.2 基线相同。 [PR #15](https://github.com/KiritoViLelouch/prompt-optimizer/pull/15) · [PR #16](https://github.com/KiritoViLelouch/prompt-optimizer/pull/16)

## 功能与数据流

| 功能 | 数据与入口 | 实现 |
| --- | --- | --- |
| Intent Guard | 完整候选、缓存命中或手动编辑版本生成时，对照原稿做本地确定性检查。仅在有证据时在该卡片旁显示入口，详情列出原文和匹配结果。复制和替换照常可用。 | [规则](../src/intent_guard.py) · [版本提交](../src/enhancement.py) · [证据面板](../src/ui/qt/preferences22.py) |
| 安全撤销 | Qt Replace 沿用选区与焦点验证。标准 Win32 Edit 在粘贴前读取原选区，粘贴后确认实际内容及折叠光标。通过后提供 30 秒非激活提示。撤销时复核窗口、进程身份、控件、焦点、选区与全文指纹，再定向替换刚写入的范围。若验证失败，可显式复制原文。 | [状态](../src/undo_replacement.py) · [原生适配](../src/windows_edit.py) · [Replace 接入](../src/prompt_optimizer_clipboard.py) |
| Prompt Profiles | 设置 → 常规 → 本地偏好。创建或编辑档案，再显式应用已启用的档案。项目指令和场景分开，原稿明确要求和本次修改反馈优先。 | [档案存储](../src/prompt_profiles.py) · [请求构造](../src/enhancement.py) · [档案对话框](../src/ui/qt/preferences22.py) |
| Personal Style | 设置可查看旧 Markdown 和管理已确认的偏好。编辑候选后可选择打开偏好确认窗口，用户填写并复核具体文本，再主动保存。现有风格加载入口合并可用偏好。 | [偏好存储](../src/style_preferences.py) · [现有风格加载及缓存](../src/prompt_optimizer_clipboard.py) · [确认与管理](../src/ui/qt/preferences22.py) |

### 本地文件和缓存

- `prompt_profiles.json` 在现有 `config.json` 同目录。结构为 `schema_version: 1`、`active_profile_id: string | null` 和 `profiles: Profile[]`。每条包含 UUID、名称、说明、指令、启用状态、SHA-256 内容哈希和 UTC ISO-8601 更新时间。哈希覆盖名称、说明和指令。未激活及停用档案持久化保留，停用或删除当前档案会清除当前选择。
- `style_profile.preferences.json` 与原 `style_profile.md` 相邻，只保存明确确认的偏好和暂停状态。结构为 `schema_version: 1`、`enabled: bool` 和 `entries: string[]`。旧 Markdown 字节保持原样，旧版仍可按原方式读取。偏好管理使用现有风格入口，清除只作用于已确认的偏好，暂停时旧 Markdown 继续生效。
- 两个新文件都先校验，再写入同目录临时文件并原子替换。损坏或版本未知时保留原文件并提示。旧配置、密钥、缓存、历史与模型统计继续采用当前格式。此次验证使用独立临时配置与合成数据。
- 缓存键保留草稿、模型、Scenario、深度、方向、Prompt 版本及实际风格内容。存在已激活档案时，额外纳入档案 ID、内容哈希及实际注入的指令。无档案且有效风格未变时，沿用原缓存键。档案更改、撤销启用或风格暂停会在发送前阻止使用旧偏好的待发请求，界面提示开启新优化。
- Undo 状态仅在进程内保留最近一次已验证记录，包含原选区、实际替换文、目标身份、精确范围、全文指纹和 30 秒令牌。已有历史记录流程保持原用途。新增偏好流程不读取历史，诊断仅记录错误类别和非内容元数据。
- 四项新增操作默认 **0 次模型调用**。普通改写继续走已有模型和请求次数。已启用的档案与风格会增加该请求的输入文本，具体 Token 取决于用户内容。跨供应商重试或改写时，现有确认对话框会列出随请求发送的档案指令和风格偏好。

### 截图及冻结证据

以下是 Linux Xvfb 中真实 Qt 6.8.3 组件截图。数据是离线夹具，Undo 截图使用模拟的读回状态。

| 功能 | English | 简体中文 |
| --- | --- | --- |
| 意图证据 | [截图](assets/2.2/en-intent-evidence.png) | [截图](assets/2.2/zh-CN-intent-evidence.png) |
| 非激活 Undo 提示 | [截图](assets/2.2/en-undo-toast.png) | [截图](assets/2.2/zh-CN-undo-toast.png) |
| 提示词档案 | [截图](assets/2.2/en-profiles.png) | [截图](assets/2.2/zh-CN-profiles.png) |
| 表达偏好确认 | [截图](assets/2.2/en-style-confirm.png) | [截图](assets/2.2/zh-CN-style-confirm.png) |

相同输入、环境和捕获脚本下，2.1 基线与 2.2 的 **24 张截图 RGBA 逐像素一致**，覆盖实际单候选与多候选精简态、展开态、引导、模型与供应商页和胶囊。新提示仅在存在检查结果时出现。玻璃实现、`picker.py`、胶囊、所有玻璃资源、规格和原参考文件均保持原样。七张原参考图通过仓库的 SHA-256 校验。 [逐图校验清单](assets/2.2/frozen-visuals.json) · [原生玻璃证据](../design/overlay-fidelity/FINAL-REPORT.md)

## 验收矩阵

| 项目 | 状态与结果 |
| --- | --- |
| 开发前 2.1 全量离线 | **PASS**，59 项。 |
| 2.2 Linux Qt XCB 与 Tk X11 全量 | **PASS**，79 项，含 20 项新增测试。 |
| 200% Linux XCB | **PASS**，26 项 Qt 回归。新增界面在该缩放捕获 16 张截图。 |
| 200% Qt offscreen、400 × 400 逻辑工作区 | **FAIL（基线已复现）**。2.1 为 21/22，2.2 为 25/26，均在同一项旧候选窗测试得到 23 像素滚动范围，测试预期为 0。四项新增 Qt 交互测试通过。 |
| Benchmark 2.0 | **PASS**，开发前后均为 24 个固定回放和 4 个评分对照。 |
| 双语、资源与缓存 | **PASS**，273 个双语桌面键、8 个双语 README 对照段、旧缓存身份、档案和风格隔离、已撤销偏好保护。 |
| 原默认态视觉冒烟 | **PASS**，24 张 RGBA 匹配，原素材哈希一致。 |
| Intent Guard | **PASS**，中英混合、数字与版本、路径与标识符、格式和交付物、必须和禁止、反转、同义、模糊文本及流式保护。 |
| Undo 状态机和原生适配协议 | **PASS**（平台替身），含 Unicode 范围、写前读回、窗口和焦点变化、选区和文本变化、超时、重复、连续替换及复制回退。 |
| Prompt Profiles | **PASS**，CRUD、重启、损坏数据与原子写入、显式激活、与 Scenario 和 Style 组合、当前草稿优先、缓存失效。 |
| Personal Style | **PASS**，拒绝、确认文本可编辑、暂停、恢复、清除、旧 Markdown 字节保留及零历史访问测试。 |
| 真实 API、付费 Benchmark | **NOT RUN**，所有模型行为均用离线输入。 |
| Windows 真机 | **NOT RUN**，见下列验收步骤。 |

### 限制与 Windows 复验

Intent Guard 使用有限的中英文规则。它检查可识别的证据，开放式语义、复杂指代和隐含要求仍需人工判断。撤销适配器仅支持可读取、可写的标准 Unicode Win32 Edit。浏览器、终端、Qt 编辑器、现代 RichEdit 和其它未验证控件仍走原 Replace。Win32 的读回与替换是独立消息，真实桌面上还需验证跨进程传递、输入竞争及焦点切换边界。

Windows 建议使用两个测试进程。第一个使用隔离配置、合成输出及 `Ctrl+Shift+Alt+F9`。第二个提供两个真实的原生 Edit 控件。两条命令分别在终端启动。

~~~powershell
python -m pip install -r requirements-qt.txt
python .\tests\windows_ui_fixture.py --ui qt --undo-check
python .\tests\windows_undo_editor.py
~~~

以下均为 **NOT RUN**。

1. 选择原生编辑器内带 Emoji 或中文的子串，触发候选、点击 Replace，确认周边文字不变。30 秒内点击 Undo，验证恢复原选区内容及控件读回。
2. 分别切换窗口或控件、关闭重开目标、移动光标、改变选区、手动编辑、等到过期、重复点击及连续 Replace。确认不符合条件时没有恢复写入。复制回退只更新剪贴板。
3. 在不支持的编辑器、密码框和只读控件上验证既有行为及撤销门控。单独在原生 UIA 与外部编辑器验收焦点和选区读回。生产默认快捷键与实体侧键保留既有验收记录。
4. 在 Windows 11 实机及混合 DPI 双屏重测非激活 toast、玻璃材质、位置、焦点与命中。保留 PR #16 的生产目录和视觉资产。

在 Cloud 中复跑，使用独立配置夹具。XCB 步骤需运行中的 X11 显示器。

~~~bash
QT_QPA_PLATFORM=xcb python -m unittest discover -s tests -v
python tests/benchmark_2_0.py --output /tmp/prompt-optimizer-2.2-benchmark.json
python scripts/check_ui_locales.py
QT_QPA_PLATFORM=xcb python tests/capture_design_lock.py /tmp/prompt-optimizer-2.2-frozen
QT_QPA_PLATFORM=xcb python tests/capture_features_22.py /tmp/prompt-optimizer-2.2-features
~~~
