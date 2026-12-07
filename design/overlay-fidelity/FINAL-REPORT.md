# Windows 透明玻璃浮窗验收

**可离线试用。严格像素放行为 NO-GO。** 精简和展开均已在 Windows 上呈现真正半透明的深色玻璃。正文、模型选择、输入框和操作按钮都是可交互控件。玻璃透光、自然换行及按钮位置达到本轮目标；反馈占位文字、部分中文字形、固定图标和高光亮度仍有可量出的偏差。

双击独立工作树根目录的离线试用入口，先选场景和浮窗模式，再选中示例编辑器的文字并按窗口标出的快捷键。本机实测为 **Ctrl+Shift+Alt+F9**。铅笔在同一浮窗内展开，模型徽标可切模型与详略。标题栏右键或模型菜单里的「更多操作」可以收起、复制或查看原文。关闭示例编辑器即结束试用。[离线入口](../../Offline-Glass-Preview.cmd) · [实际启动与退出记录](acceptance/preview-smoke.json)

## 在不同桌面上的效果

| 真实 Windows 截图 | 深色底 | 浅色底 | 纹理底 | 窗口透明通道 |
|---|---|---|---|---|
| 精简 | [桌面](acceptance/R0-desktop.png) | [桌面](acceptance/R0-light.png) | [桌面](acceptance/R0-pattern.png) | [RGBA](acceptance/R0-qt.png) |
| 展开 | [桌面](acceptance/R1-desktop.png) | [桌面](acceptance/R1-light.png) | [桌面](acceptance/R1-pattern.png) | [RGBA](acceptance/R1-qt.png) |

正文区域的 Qt alpha 中位为 188/255，标题栏为 208/255。用同一窗体在深、浅两种实际底色上相减，正文透过背景色变化约 26%，标题栏约 18%。独立复核也在带纹理的背景上逐像素对照了透光结果。按钮自身保持不透明。采用轻透的深色玻璃、紫蓝边缘反光和细窄高光；窗口背后的图案保留实际位置。这一实现不包含实时折射或系统背景模糊。[透光测量](acceptance/transmission.json) · [材质来源及合成假设](assets-manifest.md)

## 固定原图和真实环境

PR #14 的设计分支头为 `f311ff486cb8ba386ccc4969fb62b72d445c1abc`。基线为 PR #15 的 `805186c84ca794b5a8ec1f68f2fd48742905447d`，当时的独立试用程序为 `b305eff326d54a038b394a94ae208f3a1e44f2a6`。本轮实际交互和截图对应最终产品提交 **`281f12c54ac67be6096dd362353288091c13d6f1`**，产品代码及资产合并摘要为 `3aad9cedf6adc1871f13ea0e0095fe48073c67fefe8d03b9d13795455616d078`。工作树为 `C:\Users\o\.codex\worktrees\overlay-fidelity-astra\prompt-optimizer`，分支为 `codex/overlay-fidelity-astra`。证据和复跑工具的后续提交不改变产品。

仓库原图及用户桌面附件分别校验，均为 `28e613d32e115d93f9fd9fe9961260f01d1d5d453b9d7f800f1f06f0e42ee921`。原件尺寸 2046 × 768，RGB，未携带显式 ICC、sRGB 或 gAMA。按数值 sRGB 比较。原件保持字节一致。

| 状态 | 原图光边外壳 x,y,w,h | 无损裁切 x,y,w,h | 原生窗口逻辑尺寸，含外边距 | 原生图物理尺寸 |
|---|---|---|---|---|
| 精简 | 39,179,748,286 | 17,157,792,330 | 372 × 154 | 651 × 270 |
| 展开 | 836,178,759,448 | 815,157,801,490 | 394 × 241 | 690 × 422 |

原点在整张设计图左上。裁切和外壳各自保留。裁切 SHA 依次为 `994dd83855f501015bba94b0b18e18a0fd2d9c3a35f1cd38e449a253d7812e30`、`2572cedbfa379e4d882449df4bb66a0894875729449c7f0d8524a1260d45dce1`。对齐光边中心后仅对参考图做一次各向同性 Bicubic 重采样，分别保留自然比例画布和与实机 PNG 完全同尺寸的目标。原生截图未插值放大。全壳指标只排除窗口外的未知合成背景和圆角外部，整图证据中这些区域均可见。[锁定规格与色彩剖面](overlay-spec.json) · [绝对实测坐标](acceptance/overlay-measured.json)

Windows 11 build 26200，单屏 2560 × 1600，系统缩放 175%，窗口 DPI 168，Per-Monitor V2。Qt/PySide6 6.8.3，DWM 合成已启用。Qt 透明图来自窗口 grab，桌面 RGB 来自同一 HWND 区域的 Windows 分层窗口捕获。两次背景和程序像素均经过核对。字体样本来自本机，实际正文使用 Microsoft YaHei UI 6.31。HDR、面板输出色域及 ICC 转换未单独测量。[环境、字体与摘要](environment.json) · [字形矩阵](font-comparison/README.md)

## 组件闸门

| 要求 | 精简 | 展开 |
|---|---|---|
| 日常窗宽、外壳高和各按钮／输入框几何 | PASS，外壳高偏差 −0.59 DIP | PASS，外壳高偏差 +0.25 DIP |
| 固定正文两行自然换行和实际字形外框 | PASS，第一行止于“清晰、” | PASS，同一文案与换行；两态每行四个物理边界分量均相差最多 1 px |
| 预定义稳定区域 ΔE00 中位 ≤2、P95 ≤4 | PASS，四个独立区域 | PASS，七个独立区域。两态最差中位 1.51、最差 P95 2.01 |
| 四方向边缘峰位和有效宽度 | PASS，四条剖面峰位及半峰宽相合 | PASS，四条剖面峰位及半峰宽相合 |
| 高光峰值亮度 | 顶缘峰值比目标低约 26/255 | 顶缘峰值比目标低约 34/255 |
| 全部图标、标签和原字形复刻 | FAIL，固定图标 x 偏 −1.87 DIP、高偏 +1.85 DIP，标题轮廓亦有差异 | FAIL，占位文字宽偏 −8.47 DIP、高偏 −3.02 DIP；“重生成”宽偏 +2.49 DIP，x 偏 −2.10 DIP |

原始设计为合成 RGB 位图。源字形、alpha 和光源不能唯一反求。参考“基线”由可见字形和样本推定，没有从图像取得原始字体基线。原生字体的真实排版基线、行距、glyph run 回退、每一项容差、完整 ROI 色差、遮罩覆盖率及高光曲线均可逐项复核。上述门槛在实现前锁定。[组件逐项表](acceptance/components.md) · [原始数值](acceptance/metrics.json)

| 状态 | 原图裁切 | 同尺寸参考、原生并排 | 50% 叠加 | 绝对差分、边缘差分 | 高光剖面 |
|---|---|---|---|---|---|
| 精简 | [原图](reference/R0-crop.png) | [目标](acceptance/R0-target-native.png) · [并排](acceptance/R0-pair.png) | [叠加](acceptance/R0-overlay.png) | [绝对差](acceptance/R0-diff.png) · [边缘](acceptance/R0-edges.png) | [曲线](acceptance/R0-profiles.png) |
| 展开 | [原图](reference/R1-crop.png) | [目标](acceptance/R1-target-native.png) · [并排](acceptance/R1-pair.png) | [叠加](acceptance/R1-overlay.png) | [绝对差](acceptance/R1-diff.png) · [边缘](acceptance/R1-edges.png) | [曲线](acceptance/R1-profiles.png) |

## 修正闭环

| 轮次 | 发现、改动与实测 | 全壳 MAE 精简 / 展开 | 边缘 MAE 精简 / 展开 |
|---|---|---:|---:|
| 修改前 805186c | 模型标签宽 129 DIP，两个状态换行不同，缺少模型识别图形及可见固定按钮。已有 54 项离线回归重新通过。 | 23.24 / 21.72 | 24.40 / 25.99 |
| 排版 015c350 | 移走多余常显元素，恢复标题、徽标、分隔、固定，保留菜单。较窄徽标生效，精简态全壳误差略增。以固定标题高度布局时，量高仍用旧尺寸，导致出现滚动条并裁掉页脚。该中间结果判 FAIL。 | 23.29 / 21.18 | 22.81 / 24.51 |
| 材质 99bf6d4 | 修正实际量高，使两态都自然在“清晰、”换行。按空白像素拟合四个色场、两条九切片光边，按钮和矢量图标独立绘制。仍测得展开正文低约 3 DIP。 | 13.81 / 15.59 | 19.22 / 22.40 |
| 原生复核 281f12c | 校正展开字体和纵向位置，重新拟合按钮，修正亮底上的边缘透光和反馈文字，并按实际字形投影复核。校验时发现第二行测量曾混入第一行下缘，已固定测量方法并重算各轮。 | 10.58 / 12.39 | 16.03 / 19.04 |

最终全壳 RMSE 分别为 33.36、37.55。数值包含真实文字和全部按钮。总体得分不替代组件闸门。[基线归因](baseline/baseline-report.md) · [第一次原生结果](rounds/M1/metrics.md) · [第二次](rounds/M2/metrics.md)

## 动态、安全和性能

- **PASS**。Windows 175% 原生 Qt 验证了中英文、浅色／深色、1/2/3/6 个候选、长短文本、路径、代码标识符、长模型名、流式、错误、禁用、悬停、按压、菜单、编辑及反馈。模型徽标显示当前结果的来源，下一次偏好在菜单／提示里说明。菜单切换及展开不会生成。直接进完整迭代和先展开再进入的共享控件尺寸、标题边距和字体经过一致性检查。[适配记录](acceptance/R2-native/adapt.json) · [六候选](acceptance/R2-native/zh-CN-dark-six.png) · [浅色长内容](acceptance/R2-native/en-light-long.png) · [模型菜单](acceptance/R2-native/zh-CN-dark-menu.png)
- **PASS**。另一个进程中的真实 Win32 Edit 保持原始焦点和选区；实际进入反馈框输字后点击替换，目标编辑器恢复焦点并收到完成的版本。改变原选区后只复制，原文保留。Win32 实测透明外边距返回 HTTRANSPARENT。试验结束后恢复原剪贴板格式。[外部编辑器记录](acceptance/native-input.json)
- **PASS**。四种其他比例在独立 Qt offscreen 进程运行，100/125/150/200% 均验证中英文和候选覆盖。**NOT RUN**。物理跨屏混合 DPI、实体鼠标侧键及生产默认快捷键本轮未重复实测。新预览单独注册实际可用的 F9 组合键。[100%](acceptance/simulated-1/adapt.json) · [125%](acceptance/simulated-1.25/adapt.json) · [150%](acceptance/simulated-1.5/adapt.json) · [200%](acceptance/simulated-2/adapt.json)
- **PASS**。最终 55 项离线回归全部通过，另有 24 个 Benchmark 离线回放样例和 4 个评审对照通过。既有测试读取 UTF-8 配置时需要在中文 Windows 下开启 Python UTF-8 模式。真实模型和付费 Benchmark 均为 **NOT RUN**。[离线回归](acceptance/offline-full.log) · [回放](acceptance/offline-replay.json)
- 在同一台 Windows、同一独立桌面类型和 Python 环境交错测量，每版 3 个新进程、36 次重复打开、540 次流式更新。首次构建已完成候选的中位耗时 347.1 → 75.0 ms，重复打开 23.4 → 27.0 ms，P95 为 32.4 → 43.2 ms。流式更新中位 1.26 → 1.04 ms，P95 为 5.00 → 6.42 ms。空闲 CPU 中位均为 0%，工作集约 153.3 → 113.7 MiB。重复打开多约 3.6 ms，是实测退步；首次构建会解码并缓存光边和静态表面，样本数不足以把延迟变化归于单一原因。这些是夹具的 UI 时间，未计模型响应。[全部样本与统计](acceptance/performance-summary.json)

生产试用、旧预览和启动项没有部署改动。本轮对生产目录只查受保护文件元数据，七项文件的名称、大小、最后修改时间均保持一致；之前观测到的 pythonw 进程仍在。部分进程的完整命令行不可读，因此未据此推断其版本。没有读取真实 Key 或历史文本。预览使用独立完整 PySide6 环境和每次新建的临时配置。[保护核查](acceptance/protection.json)

独立只读审查复核了程序和资产摘要、原始 PNG、透光、逐行字形和原生输入证据，并指出上述剩余偏差。下一步由用户在真实试用中评估透光与观感。继续严格追近原图需要有针对性地重配标签字形和光边亮峰；若要开发实时背景折射，则另行评估 Windows 合成方式及性能。此次提交保持草稿，不替换生产版本、不合并、不发布。[复跑命令与变更范围](REPLAY.md)
