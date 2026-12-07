# Prompt Optimizer README 技术审计

初始检出为 `8d9e108639f85c38df024a133701898eee33ea85`，最终审计和 PR 基准为私有仓库 `main` 的 `1d5e27211c613324b97cd1bfe90f6bb11f41c15f`。检查日期为 2026-12-07（北京时间）。下表的源码确认描述该版本的实现，运行检查和历史实测另有记录。

## 源码确认

| 声明 | 证据和核对方式 | 结论 |
| --- | --- | --- |
| Windows 和 Python | [主程序](../src/prompt_optimizer_clipboard.py)直接加载 `user32`、`kernel32` 和 `gdi32`，使用 `ctypes`、Tk 和标准库。旧 README 和[运行手册](RUNBOOK.md)记录 Windows 10/11、Python 3.10+。 | Windows 专用。Linux 上的 3.10 语法解析可检查语法下限，Windows 兼容性留待实测。运行需带 Tk 的 Python。 |
| 启动与状态 | 主程序 `main`、`_ui_loop`、`_warmup`，[launch.vbs](../src/launch.vbs)，[status.ps1](../src/status.ps1)。 | 源码可前台运行或经 `pythonw.exe` 静默启动。默认显示就绪提示。状态脚本按 `pythonw.exe` 检查进程，并检查预测模块、缓存和活动日志。 |
| 触发与采集 | `main`、`_mouse_proc`、`_chip_watch_loop`、`_chip_rewrite`、`process_selection`。 | 固定热键 P/O/I 分别用于改写、设置、预测，修饰键为 Ctrl+Shift+Alt。默认拦截前进侧键，侧键可关。芯片为可选 UIA 功能，尝试 `Ctrl+A`。改写模拟 `Ctrl+C`，可能沿用已有剪贴板。 |
| 草稿判断 | `process_selection`、`_draft_hint`、`_is_unfinished`。 | 默认 2–11 字符按种子扩写，12 字符起看结尾决定是否补完。预测开关只控制独立的下一句预测。 |
| 多候选 | `generate_candidates_streaming`、`VARIANT_ANGLES`、`slot_model`、`slot_verbosity`，以及[配置样例](../config/config.example.json)。 | 1–6 路，默认 3 路。按各槽位选模型、角度和详略，缓存未命中使用线程池及 SSE。部分文字经节流送入 Tk 队列。空响应可能重试，全部失败会尝试单条路径。`d7d0305` 的「错开配置」调整重复的继承模型并显式交替详略，`1d5e272` 为两条同模型候选分配一简一详，并提供固定同模型的模式。两次上游更新均已纳入审计。 |
| 浮窗、焦点和剪贴板 | `_skeleton`、`_make_noactivate`、`_restore_focus`、`_copy_index`、`_paste`。 | 浮窗设计为不主动激活。恢复焦点逻辑在启动阶段，替换直接模拟向活动目标粘贴。数字键和 Esc 是 Tk 绑定。关闭 picker 时仍会投递浮窗骨架，随后走直接生成和粘贴。 |
| 供应商和单密钥启动 | `CURATED_MODELS`、`model_route`、`_build_request`、`main`。 | Go 和 Gemini 分别读取凭据和网关。进程无双密钥启动门槛。默认模板所有槽位继承 Go 全局模型。只用 Gemini 时全局和活跃槽位都要走 Gemini，启动仍尝试 OpenCode TLS。其他兼容端点属于覆盖设置。 |
| 数据发送 | `_warmup`、`generate_candidates_streaming`、`benchmark_model`，[predict.py](../src/predict.py) 的 `freshest_context` / `Predictor.predict`。 | 改写缓存未命中发送草稿及可选风格档案。启动只发固定预热样例，测速使用内置样例。预测默认关，启用并按热键后，满足节流且有上下文时发送有界会话片段给全局模型。 |
| 上下文和可选依赖 | `ensure_predictor`、`_toggle_predict`、`predict.py` 的会话读取。 | 比较可用 Codex 和 dsh 来源的新鲜度，压缩 dsh 需要 `zstandard`。没有可用上下文会跳过。芯片的 `uiautomation` 与预测依赖独立。 |
| 本地数据和退出 | `record_history`、`cache_put`、`log`、密钥加载段、`main`。 | 密钥文件为明文，源码没有创建专用 ACL。历史可含草稿和结果片段，缓存可含完整生成结果，日志可含环境诊断和异常。关闭预测、历史或缓存分别用对应配置项。停止进程即停止热键与钩子。 |
| 打包、测试和许可 | `git ls-files`、`git ls-remote --tags origin`、`gh workflow list --all`、GitHub Releases API，[LICENSE](../LICENSE)。 | 基准仓库无已提交产品测试、CI 工作流和安装包。GitHub 当前无 Release。许可证为 MIT。 |
| 样例和详细资料 | [测速样例](../config/model_stats.sample.json)、[风格样例](../config/style_profile.example.md)、[架构](ARCHITECTURE.md)、[额度](MODELS-AND-QUOTA.md)、[输出](OUTPUT-STYLE.md)。 | 样例与 2026-12-07 的价格、性能和质量记录供历史参考。首页保留可从当前代码确认的行为。 |

## 文档与实现的差异

- 旧首页要求同时写两份密钥，也声称启动时设置仅本人可读。实现按模型路由读取各自凭据，未设置文件 ACL。快速上手只写所选提供商的密钥，并保留已有文件。
- `config.example.json` 含 `style_profile`、`gemini_key_file` 和 `predict_hotkey`，当前实现实际使用默认路径或对应环境变量，以及硬编码热键。运行手册标明这些边界。
- `status.ps1` 不验证热键或密钥，前台 Python 不计入它的进程列表。首页用真实候选检查首次优化，运行手册补充日志与后台处理方法。
- 候选卡支持流式部分更新。历史记录主要在粘贴后写入，复制按钮只写剪贴板。窗口截图和动效用于真实操作记录，发布说明示例是独立插画。
- `a03fec9` 的 538 行首页混合了快速上手、旧安装细节、价格表和深层实现。缩放 `5c220a2`、结果缓存 `f5325e5`、设置摘要 `8d9e108` 在该首页之后合并。本次整理索引并核实与首页相关的行为。

## 实验和历史记录

- **已实现，边界需实测**。预测读文件可能选到与当前前台窗口无关的近期会话。芯片 UIA 对自绘应用有启发式位置回退。自定义网关兼容性取决于模型、请求格式和返回格式。
- **历史记录未复测**。Windows 窗口尺寸、延迟、候选质量、计费档位、额度和历史模型响应留在[运行手册](RUNBOOK.md)、[模型与额度](MODELS-AND-QUOTA.md)、[输出风格](OUTPUT-STYLE.md)和 Git 历史。
- **设想或占位功能**。芯片麦克风目前只提示未接入。行内灰字预测、[dsh 插件](DSH-PLUGIN-FEASIBILITY.md)和 [iOS 移植](PORTING-TO-IOS.md)仍属探索内容。

## 本次验证

### Cloud 启动

- **PASS** 保存的 `prompt-optimizer` 环境当前显示 `ready`、`runnable: true`，仅关联此仓库的 `main`。`environment_status` 返回本任务实例 `running`、`connected`，网络为受限模式，配置内的密钥和环境变量为空。本任务使用既有检出和高推理强度。
- **PASS** `git status --short --branch`、`git ls-files` 与 `git ls-remote --symref origin HEAD refs/heads/main` 确认实际检出、初始干净状态、默认分支及基准。检查了旧设置任务的日志，历史 Python 和预测模拟结果退出码为 0。当前任务单独重跑了验证。仓库和其父路径未发现 `AGENTS.md`。
- **PASS** Python 3.12.14 严格读取旧 `README.md` 的 UTF-8、检查文档开头及成对代码围栏，538 行，退出码 0。Git 2.56.1、Node.js 24.22.3、npm 11.19.1。

### 文档和浏览器

| 检查 | 条件和结果 |
| --- | --- |
| Markdown lint | **PASS**。markdownlint-cli2 0.18.1 / markdownlint 0.38.0，7 个改动的 Markdown 文件，0 错误。允许 README 的 GitHub HTML 元素及长链接和表格行。 |
| 路径、锚点和素材 | **PASS**。`scripts/readme-preview.cjs` 检测相对链接、GitHub 风格锚点、全部本地图像引用和 12 个 SVG。Chromium 解析 SVG 并检查其文字边界。`xml.etree.ElementTree` 另做 XML 解析。 |
| Mermaid | **PASS**。Mermaid 11.12.2 对英文、中文均执行 `parse` 和 `render`。GitHub Markdown API 的 HTML 保留两份 Mermaid 源码及渲染容器。 |
| 实际浏览器 | **PASS**。两轮视觉自审，复查用 Chromium 156.0.8078.79 / Playwright 1.62.1，覆盖双语 × 深浅主题 × 1366、390、320 像素，共 12 组。图片、导航、主题资源选择、整页及功能表格溢出检测通过。首轮后调整徽章分组、卡片高度、标题位置和窄屏图。 |
| 对比度 | **PASS**。用 WCAG 相对亮度公式检查插画的六组前景／背景正文配色。复查中紫色动作文字从 4.47:1 调整到 6.96:1，其余正文与按钮组合不低于 6.61:1。 |
| GitHub 预览差距 | **PASS** GitHub 私库上下文的 Markdown API 返回两份首页和旧版 HTML。**NOT RUN** 登录态仓库网页，匿名仓库网页返回 404。用 GitHub Markdown CSS 5.8.1 和本地 Mermaid 在浏览器渲染 API HTML，覆盖 GitHub 的标记过滤，页面外壳、图片代理和 Mermaid 客户端样式可能不同。 |
| 外部链接 | **PASS**。`git ls-remote origin HEAD` 验证首页中的私库克隆地址。新首页图片全部本地。旧首页浏览器对照禁止加载外域资源，旧 Shields 徽章可能缺图。 |
| 双语对读 | **PASS**。章节、命令、默认值、热键、模型路由、隐私和边界逐项对读。PowerShell 四组命令逐字相同。 |
| 敏感内容 | **PASS**。检查改动文本、SVG、浏览器截图和验证输出。样例使用虚构输入，密钥验证使用临时占位值。 |
| 范围和差异 | **PASS**。`git diff --check`、`git diff --cached --check` 和文件清单。只包含双语文档、相关指南、SVG 和文档预览脚本。 |

### 安装与产品边界

| 检查 | 条件和结果 |
| --- | --- |
| 安装命令与配置 | **PASS**。PowerShell 7.5.4 (Linux) 解析两份首页和运行手册的命令。把本地路径指到临时目录，执行初始化和密钥保存步骤两次，检查配置、图标、模拟密钥和已有文件保留。 |
| Python 与路由 | **PASS**。Python 3.12 做 Python 3.10 语法解析、源码编译和 JSON 检查。隔离执行源码路由、请求构造、草稿判断和 `main`，用模拟 Win32/线程检查单 Go 密钥与单 Gemini 密钥两种启动路径。 |
| 预测离线 | **PASS**。临时合成 Codex 和压缩 dsh 会话，zstandard 0.25.0，模型回调使用固定模拟结果。覆盖默认关闭、来源新鲜度、手动触发、节流和关闭。 |
| Windows 10/11 安装与启动 | **NOT RUN**。本任务运行于 Linux，缺少 Windows/Tk 交互式桌面与相应 Win32 API。 |
| 全局热键、侧键与悬浮芯片 | **NOT RUN**。需授权 Windows 交互式会话及兼容的输入应用。 |
| 浮窗焦点、窗口调整、复制与替换 | **NOT RUN**。需授权 Windows 会话和真实编辑器，从选区到粘贴逐项核对。 |
| OpenCode Go / Gemini 模型联通 | **NOT RUN**。本次只测本地请求形态及模拟路由，未使用提供商密钥或调用付费 API。 |
| 产品截图、GIF 或视频 | **NOT RUN**。仓库现有的 PNG 是芯片图标。主界面、浮窗、模型配置和完整操作需由真实 Windows 会话捕获。 |

### 复跑命令

在仓库根目录运行。Node 可复用环境预装的 Chromium、Marked 17.0.5 和 Playwright 1.62.1。`checks` 指向交付的预览包中的验证文件目录。`preview` 指向本地证据目录。

```bash
checks=/path/to/extracted/checks
preview=/tmp/prompt-optimizer-preview
readme_tools=$(mktemp -d)
npm install --prefix "$readme_tools" --no-audit --no-fund --save-exact \
  markdownlint-cli2@0.18.1 github-markdown-css@5.8.1 github-slugger@2.0.0 \
  mermaid@11.12.2 marked@17.0.5 playwright@1.62.1
"$readme_tools/node_modules/.bin/markdownlint-cli2" \
  --config "$checks/readme.markdownlint-cli2.jsonc" \
  README.md README.zh-CN.md docs/{README-AUDIT,README-DESIGN,ARCHITECTURE,RUNBOOK,MODELS-AND-QUOTA}.md
NODE_PATH="$readme_tools/node_modules" README_CHROMIUM="$(command -v chromium)" \
  node scripts/readme-preview.cjs "$preview" 1d5e272
python3 -B "$checks/audit-product.py"
pwsh -NoLogo -NoProfile -File "$checks/audit-powershell.ps1"
python3 -c 'from pathlib import Path; from xml.etree.ElementTree import parse; [parse(p) for p in Path("assets/readme").glob("*.svg")]'
git diff --check
```

PowerShell 验证使用临时安装的 7.5.4。预测离线检查使用 zstandard 0.25.0。文档脚本默认用 Marked 渲染。复现 GitHub API 渲染时，用已获授权的 `gh api --method POST markdown --input -`，提交 `text`、`mode: gfm` 及仓库 `context`。将两份首页和基准的 HTML 输出到同一私有目录的 `en.html`、`zh.html`、`old.html`，并将其路径设置为 `README_GITHUB_HTML_DIR`。浏览器服务仅监听回环地址。
