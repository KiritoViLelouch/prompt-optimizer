# 2.1 视觉验收

使用 PySide6 Essentials 6.8.3 和真实 Qt Widgets。首轮与第一次修正后使用 Linux Qt offscreen，最终使用 Linux XCB 和虚拟 1920 × 1440 显示器。以下 **PASS** 表示已比对 Qt 渲染与布局证据。最终视觉批准和 Windows 合成效果仍待确认。

[逐页并排比较](reference-comparison.jpg) · [两轮修正对照](visual-iterations.jpg) · [四档 DPI 渲染清单](renders/render-matrix.json) · [200% 代表截图](renders/200/)

| 参考 | 简体中文 Qt | English Qt | 对照结果 |
| --- | --- | --- | --- |
| [01 首次引导](../reference/01-Onboarding.png) | [截图](renders/100/zh-CN-01-onboarding.png) | [截图](renders/100/en-01-onboarding.png) | **PASS**。统一宽度的五张卡片，右侧单选状态与全宽主按钮。顶部采用终端星芒 SVG，和原图的叠层星芒画法有差异。 |
| [02 精简](../reference/02-Compact-Overlay.png) | [一条](renders/100/zh-CN-02-compact-one.png) · [两条](renders/100/zh-CN-02-compact-multiple.png) | [One](renders/100/en-02-compact-one.png) · [Two](renders/100/en-02-compact-multiple.png) | **PASS**。100% 时英文短例为 372 × 165，双候选为 372 × 312，随文本和候选数改变。模型友好名与品牌同排。更多菜单收纳复制、原稿和高级比较。 |
| [02B 轻量反馈](../reference/02-Compact-Overlay.png) | [截图](renders/100/zh-CN-02B-adjust.png) | [截图](renders/100/en-02B-adjust.png) | **PASS**。同窗展开反馈与建议、改写深度和独立生成按钮，保留返回精简入口。展开态使用从上至下的布局。 |
| [03 完整改写](../reference/03-Iterative-Refinement.png) | [截图](renders/100/zh-CN-03-refinement.png) | [截图](renders/100/en-03-refinement.png) | **PASS**。草稿、当前版本、带描边候选、内嵌反馈和编辑操作。测例演示真实产生的两个内存版本。品牌栏显示场景，省去了参考图的全局导航和字数计数。 |
| [03B 比较候选](../reference/03B-Advanced-Picker.png) | [截图](renders/100/zh-CN-03B-compare.png) | [截图](renders/100/en-03B-compare.png) | **PASS**。原始草稿、选中卡片与已存在的其他候选行。折叠行使用模型名，全文在选择后展示。 |
| [04 供应商](../reference/04-Provider-Settings.png) | [截图](renders/100/zh-CN-04-providers.png) | [截图](renders/100/en-04-providers.png) | **PASS**。七项导航与双栏主体。空测试配置真实显示缺少密钥。辅助 SVG 是缩小后的供应商品牌识别图形。 |
| [05 模型](../reference/05-Model-Selection.png) | [截图](renders/100/zh-CN-05-models.png) | [截图](renders/100/en-05-models.png) | **PASS**。使用与 Providers 相同的导航和内容基线。各供应商有可折叠组，长列表滚动。缺少实测数据使用文本状态。 |
| [06 胶囊](../reference/06-Floating-Capsule.png) | [截图](renders/100/zh-CN-06-capsule.png) | [截图](renders/100/en-06-capsule.png) | **PASS**。三段热区、两侧等宽、中心按钮和透明柔光边缘。图中截图含透明边距。 |

## 渲染及修正

1. **第一轮**。真实 Qt 渲染显示场景卡和供应商行沿用 QPushButton 的默认内容尺寸，文字压缩，供应商名称裁切。模型行也出现过量空隙。让自定义行从内布局取得尺寸，赋予供应商列表可阅读宽度，并把完整反馈区移入强调候选。重新渲染确认标题、说明和选择状态可同时阅读。
2. **第二轮**。对照参考图和修正后的渲染，收紧精简页标题与模型的关系，修正长供应商状态和窄窗回流，缩短供应商窗口并把模型测量栏放到行右侧。设置及欢迎页加入局部青紫背景光晕，日常浮窗保留低干扰背景。最终用 XCB 重渲染并复核。
3. **状态与 DPI**。每档 22 张 Qt 截图，覆盖中英文、100% / 125% / 150% / 200%、单条、双条、调整展开、加载、失败和选择状态。仓库保留完整 100% 矩阵及 200% 代表图。流式与失败样例见 [加载](renders/100/zh-CN-02-loading.png) 和 [超时后仍保留版本](renders/100/zh-CN-03-failed-retry.png)。

可见差异主要是 Linux 字体、即时窗体比例、SVG 细节、局部背景装饰和光晕。模型量化条、示例连接状态和完整改写页的全局导航未纳入运行界面。Windows 混合 DPI、多屏和系统透明合成 **NOT RUN**。用户保留最终视觉确认权。
