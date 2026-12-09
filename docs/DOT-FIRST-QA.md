# Dot-first UI 隔离验收

分支 `feat/dot-first-ui` 从已确认的 RC `c93d018a6bfe51291da98d9d2cbae4f154af3dad` 派生。该提交属于 AOI Draft PR #22 的历史。此分支用于隔离试用，原 PR 和生产安装独立保留。

## 触发和定位

- **混合**为 Qt 默认值。右侧入口停在最后一个可验证的编辑屏工作区内约 65% 高度。还没有编辑屏时使用主屏。输入框旁入口在编辑上下文稳定约 380ms 后出现。可分别选择输入框旁、右侧停靠或仅快捷键。
- `src/dot_trigger.py` 在后台采集焦点、窗口、编辑属性和选区几何。当 UI Automation 可用时优先用受支持的选区矩形，然后尝试原生 caret 或编辑框外缘。坐标不足、目标不明、过期或空间不足时隐藏输入框旁入口。密码框、不可访问桌面、更高完整性进程以及检测到的全屏和 IME 弹窗均抑制显示。
- `src/ui/qt/dots.py` 使用单个 COM 线程及只保留最新结果的邮箱。Qt 主线程按需读取结果，原生调用挂起时过期结果会隐藏入口。绘制复用主题、玻璃边缘和品牌 SVG。点击打开原胶囊并固定位置。只有显式优化才调用既有选区流程，且仍需匹配目标。替换前复验原编辑器标识和选区内容，即使同一个浏览器窗口也不会仅凭 HWND 执行粘贴。
- 此 RC 的优化热键和前进侧键原本就直接启动优化，设置热键打开设置。三者的原动作和绑定保留。设置、候选、复制、替换与 Undo 复用原来的实现。
- 旧配置中的 `chip_enabled` 和 `chip_hover_only` 保留。仅在 Qt「设置 → 通用 → 触发方式 → 旧版边缘」时生效。切回旧入口后，可按原设置开关启用边缘悬停。Tk 回退机制仍可使用。

## Windows 试用

在 Windows 原生桌面运行。下面以用户目录中的 `worktrees\dot-first-ui` 为新 worktree，并以 `po-qa-py6` 为现有 QA 虚拟环境示例。将前两行替换成实际位置，`Resolve-Path` 会打印或解析为绝对路径。Cloud 无法核实用户电脑上的解释器路径。

```powershell
$repo = (Resolve-Path "$env:USERPROFILE\worktrees\dot-first-ui").Path
$py = (Resolve-Path "$env:USERPROFILE\po-qa-py6\Scripts\python.exe").Path
$launcher = Join-Path $repo "qa_dot_launch.py"
$profile = Join-Path $env:TEMP "PromptOptimizer-DotFirst-QA"
& $py $launcher env --profile $profile
& $py $launcher capture --profile $profile
& $py $launcher run --profile $profile
```

若 QA 环境尚未安装 Qt，使用 `& $py -m pip install -r (Join-Path $repo 'requirements-qt.txt')`。浏览器和其他非原生编辑控件的定位通常需要可选的 `uiautomation`，可在同一 QA 环境使用 `& $py -m pip install uiautomation`。安装依赖和运行试用分别执行。

启动器在启动前打印 HEAD、源码、解释器、可写目录和 Mock 状态。配置、历史、缓存、统计、日志、风格、档案、AOI 数据、预测会话和临时文件使用专用目录。Credentials 在内存中模拟，屏蔽连接、提供商探测和 AOI 云学习。请在一次性编辑器中使用虚构文字，QA 仍使用系统剪贴板和原生选区完成替换测试。默认 Mock 会模拟两次流式增量，可用 `--mock-error` 测超时。

热键被生产版占用时可手动退出生产实例后再运行，或者先以 `& $py $launcher run --profile $profile --no-global-input` 验收圆点并保留生产实例。此参数关闭 QA 的全局热键和鼠标侧键。按 QA 控制台的 `Ctrl+C` 退出。若刚退出了生产实例，从原入口重新启动即可。可保留隔离目录以对照，或在验收后弃用。

## 人工检查

| 场景 | 行为 | Windows 状态 |
| --- | --- | --- |
| 记事本等原生 Edit / RichEdit | 支持时使用原生 caret 或编辑框外缘。大输入区没有安全位置时降级为停靠入口 | **NOT RUN** |
| VS Code / Electron、Edge、Chrome 聊天输入框 | 取决于 UIA 是否暴露可靠的编辑属性和几何。将实际结果记为输入点、编辑框边缘、仅停靠或隐藏 | **NOT RUN** |
| Qt 编辑器、Word 等 | 同样以提供商暴露的编辑能力为准。只有本机可用时补测 | **NOT RUN** |
| 密码、锁屏、UAC、全屏、中文输入法 | 验证已识别场景均隐藏。跨进程 IME 候选窗口及自绘敏感编辑器需在真实应用复验 | **NOT RUN** |
| 点击圆点与收起 | 鼠标正常移动时胶囊自动弹出为 0，圆点不追鼠标，点击不改变前台焦点，Esc / 外部点击收起空闲胶囊 | **NOT RUN** |
| 优化、复制、替换与 Undo | 用虚构文本验证快捷键和前进侧键，以 Mock 验证候选流式更新、候选编辑、复制、替换、焦点归还及 Undo。切换目标时验证安全失败 | **NOT RUN** |
| 100/125/150/175/200% 系统缩放 | 优先在 175% 验收实际显示、负坐标和混合 DPI 跨屏，切换屏幕后复验锚点 | **NOT RUN** |
| 点击延迟与闪烁 | 在真实设备录屏，统计至少 20 次从点击到胶囊可见的延迟，观察 P95 是否低于 200ms | **NOT RUN** |

Cloud 的 Qt/XCB 截图是实际组件缓冲区，位置对照图把实际组件叠放在合成编辑上下文中。Linux Qt 的比例矩阵、合成负坐标测试及真实 Windows 桌面的验收各自独立。
