# Prompt Optimizer 2.0 · PySide6 迁移验收

迁移基线为视觉修复分支 `b2ddc1f449c0a2f9fa29db3f4bbb88c8656686ab`。安装 [Qt 依赖](../requirements-qt.txt)后，主程序默认加载 PySide6。Qt 负责组件呈现，原有入口继续处理 Win32 输入、剪贴板、请求和本地数据。

## 架构与代码

| 范围 | 实现 |
| --- | --- |
| 启动和事件 | [主程序](../src/prompt_optimizer_clipboard.py)复用热键、鼠标钩子和业务事件。 [Qt 控制器](../src/ui/qt/runtime.py)在主线程驱动 QApplication。Win32 钩子和消息泵在同一工作线程。后台通过 Qt 队列信号发送渲染事件。 |
| 胶囊 | [胶囊](../src/ui/qt/capsule.py)用 QPainterPath 绘制 alpha 外缘、渐变描边和内丸。三个真实按钮分别处理点击和悬停。 |
| 候选窗和预测 | [候选窗](../src/ui/qt/picker.py)按请求标识过滤流式更新，支持 1—6 条候选、展开原稿、滚动、记忆位置和尺寸。预测窗口也支持长文本滚动。 |
| 设置和模型 | [设置](../src/ui/qt/settings.py)通过控制器读取当前配置，复用模型、详略、固定双候选、测速和预测开关。 |
| 公共设计 | [色彩与字体](../src/ui_tokens.py)、[Qt 样式](../src/ui/qt/theme.py)、[SVG 路径](../src/ui/qt/icons.py)、[共享控件](../src/ui/qt/components.py)和[双语字典](../src/ui_strings.py)。图标缓存解析后的 SVG，由 Qt 按目标像素比绘制。 |
| 窗口坐标 | [Windows 适配](../src/ui/qt/windows.py)在 Win32 物理坐标与 Qt 逻辑坐标之间转换。保留非激活样式，点击透明边缘时请求原生命中穿透。 |

## 真实组件对比

截图使用 Linux Xvfb 的真实 Tk 8.6 和 Qt 6.8.3 XCB 组件，固定样例由离线夹具提供。对照图只并排、标注或裁取实际截图。200% 局部图以最近邻放大 3 倍，便于检查边缘像素。用户上传的参考规格图在原对话中，用于下表所列的逐项比较。

![中英文胶囊迁移前后对比](assets/qt-migration/capsules-before-after.png)

- [候选窗前后对比](assets/qt-migration/picker-before-after.png)
- [中文设置与模型选择前后对比](assets/qt-migration/settings-before-after.png)
- [圆角、图标与文字边缘放大](assets/qt-migration/edges-200.png)
- [中英文胶囊四档缩放](assets/qt-migration/qt-scale-strip.png)
- [胶囊交互状态](assets/qt-migration/qt-interaction-states.png)

| 原参考图项目 | Tk 基线与 Qt 实测 |
| --- | --- |
| 三段比例和圆角 | 默认主体 164 × 36 逻辑像素，热区为 33 / 98 / 33。与参考的 20% / 60% / 20% 对齐。参考是放大的设计图，运行时尺寸沿用已有配置。 |
| 渐变和光晕 | Tk 边缘光落在位图和窗口轮廓内。Qt 在主体外留 7 逻辑像素 alpha 区。实测外角 alpha 为 0，渐变边缘有中间覆盖率。参考稿放大图的光晕范围和强度仍有差异。 |
| 图标与正文 | SVG 麦克风、终端星芒和齿轮，Qt 原生字形绘制。Windows 选择 Segoe UI、Microsoft YaHei UI。Linux 夹具使用 DejaVu Sans、Noto Sans CJK SC，字形和参考稿 Inter / SF Pro 有差异。 |
| 面板与状态 | 保持双语布局、深浅主题、流式及错误状态。Qt 增加透明边缘、独立状态色和滚动区。文本和模型名按实际字体宽度排版。 |
| 缩放 | Qt XCB 实测 DPR 1 / 1.25 / 1.5 / 2。带光晕的胶囊分别捕获为 178 × 50、223 × 63、267 × 75、356 × 100 物理像素。Windows 的字体、DWM 合成和系统缩放仍待实测。 |

首轮实际渲染后调整了光晕分层、两端留白、中心标记和按钮层级。第二轮用双语深色面板对比后调整了勾选控件、候选动作紧凑度和大缩放下的角部命中区。最终四档各生成 48 张 Qt 截图，覆盖双语胶囊、明暗候选窗和设置页、Tooltip、Hover、Pressed、Loading、Timeout、Error 及禁用状态。

## 功能回归

- **PASS**。Linux XCB / X11 共 23 项，含 8 项 Qt 测试和 15 项原有核心与 Tk 回归。覆盖队列信号的 GUI 线程、过期请求隔离、1—6 条候选和长文本、三个胶囊入口、悬停冷却、设置持久化、预测、位置尺寸、剪贴板及焦点替身。
- **PASS**。200% Qt offscreen 另跑 8 项，默认 800 × 800 虚拟像素对应 400 × 400 逻辑工作区。XCB 与 offscreen 均为真实 Qt 控件。
- **PASS**。与迁移基线比对，119 个主程序顶级函数的 Python AST 一致，覆盖请求与模型调用、缓存、历史、预测、鼠标回调和粘贴。离线夹具禁用网络和模型预热。Voice 继续显示不可用状态，点击时有反馈。
- **NOT RUN**。Windows 原生交互和 Windows 性能。通过 Linux 中的 Win32 替身验证了注册、消息泵、注销的线程边界。

在 Linux 虚拟桌面复跑，先安装 `requirements-qt.txt`。Tk 对比需要系统 Tk 和 DISPLAY。单次截图程序使用 Qt 当前缩放。

```bash
QT_QPA_PLATFORM=xcb python -m unittest discover -s tests -v
QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 python -m unittest discover -s tests -p test_qt_migration.py
QT_QPA_PLATFORM=xcb QT_SCALE_FACTOR=1.25 python tests/capture_qt_ui.py /tmp/prompt-optimizer-qt-125
```

## 性能与依赖

同一 Cloud Linux 主机、Xvfb 1600 × 1200、100% 缩放，Tk X11 与 Qt XCB 各运行 9 个新进程，取中位数。下面冷启动计时从前端导入前开始，到空闲事件循环可用为止。候选更新从投递样例到处理窗口事件。胶囊首显包含组件创建和绘制事件处理，Windows 合成与 Tk 淡入耗时另测。测试入口见[基准脚本](../tests/benchmark_qt_migration.py)。

| 指标 | Tk 8.6 | PySide6 6.8.3 |
| --- | ---: | ---: |
| 前端运行依赖安装体积 | 约 6.8 MiB | 256.6 MiB |
| 前端冷启动 | 43.43 ms | 103.12 ms |
| 空闲进程 RSS | 34.94 MiB | 66.95 MiB |
| 胶囊首显 | 57.08 ms | 24.39 ms |
| 首开三条候选窗 | 101.68 ms | 26.76 ms |
| 更新一条流式候选 | 6.72 ms | 8.16 ms |
| 首开设置面板 | 38.07 ms | 28.51 ms |

Tk 体积来自系统 Tcl/Tk 和 Python 绑定的包元数据。Qt 体积来自 Essentials 和 shiboken6 安装清单的文件字节数，均排除共享 Python 和系统库。静态发光仅随绘制事件更新。SVG 缓存有上限。正式打包体积、Windows 冷启动、内存与尾延迟为 **NOT RUN**。

## 许可证与分发

项目保持 MIT。当前仓库发布源码和 pip 依赖声明。PySide6 Essentials 6.8.3 与 shiboken6 6.8.3 安装元数据列出 LGPL-3.0-only、GPL-2.0-only、GPL-3.0-only。对应 Qt Core、Gui、Widgets、Svg 源码也列有 LGPLv3 选项及商业许可。Qt SVG 的第三方声明还列有 XSVG，其他 Qt Essentials 模块和平台插件的归属以最终分发清单为准。 [Qt for Python 许可证](https://doc.qt.io/qtforpython-6/licenses.html) · [Qt 6.8.3 许可证](https://github.com/qt/qtbase/tree/v6.8.3/LICENSES) · [Qt SVG 第三方声明](https://github.com/qt/qtsvg/blob/v6.8.3/src/svg/qt_attribution.json)

发布带 Qt 二进制的安装包前，按实际打包模块核查许可和第三方声明。采用 LGPLv3 分发路径时，随包提供相应通知和许可文本，提供适用的库源代码或获取方式，并保留用户更换库、重新链接及为调试其修改而进行逆向工程的权利。 [Qt 开源许可义务](https://www.qt.io/licensing/open-source-lgpl-obligations)

## Windows 真机验收与回退

在 Windows 10 或 11 的交互桌面安装 `requirements-qt.txt`。可选装 `uiautomation` 以验证输入框胶囊。使用离线夹具，在一次性编辑器中选择虚构文本。

```powershell
python -m pip install -r requirements-qt.txt
python -m pip install uiautomation
python .\tests\windows_ui_fixture.py --ui qt
```

以下均为 **NOT RUN**。

- 验证三个全局热键及 XButton1 / XButton2，包括吞键、一次触发和重复启动时的注册冲突。
- 编辑器有选区时，验证胶囊和候选窗保持前台焦点，确认复制、替换、预测填入及设置窗关闭后的焦点。
- 验证胶囊 alpha 透明区、光晕边缘和角部命中。点击可交互区、阴影区以及控件后方另一个进程的窗口。
- 在 100%、125%、150%、200% 系统缩放以及双屏负坐标、混合 DPI 下验证位置、圆角、文字、热区、滚动和尺寸保存。验证在屏幕边缘触发时仍可正常输入。
- 复用夹具打印的临时配置目录，确认旧版配置与 Qt 设置往返可读。在 Windows 10 和 11 分别测量资源占用和响应时间。

停止原进程后，同一配置可直接使用 Tk 回退。Windows Python 需包含 Tcl/Tk。

```powershell
$env:PROMPT_OPT_UI = 'tk'
python .\src\prompt_optimizer_clipboard.py
# 恢复自动选择
Remove-Item Env:PROMPT_OPT_UI
```

也可以用 `--ui tk --profile <fixture-profile>` 在同一隔离配置中比较旧版。设置 `PROMPT_OPT_UI=qt` 时，缺少 PySide6 会按启动错误报告。
