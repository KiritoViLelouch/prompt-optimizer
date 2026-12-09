# AOI 2.3f · 最终 Gemini 真实复验

**真实复验 FAIL。Windows 原生人工验收暂缓。** 独立离线验收维持 GO。运行锁定到 `c93d018a6bfe51291da98d9d2cbae4f154af3dad`，PR #22 保持 Draft。

## 唯一一次真实请求

| 核对项 | 实际结果 |
| --- | --- |
| 供应商与实际模型 | Gemini 返回 `gemini-3.1-flash-lite`。请求指定 `reasoning_effort: minimal`、非流式、`max_tokens: 768`。 |
| 请求数量 | Gemini **1** 次，OpenCode Go **0** 次，前台真实请求 **0** 次。 |
| 响应 | HTTP **200**，正常终止 `stop`，返回内容可解析为 JSON。 |
| 实际 Token | 输入 **548**，输出 **194**，合计 **742**。保守的发送前输入上界为 2543，低于 8000。 |
| 费用估算 | **US$0.000428**。按每百万输入 US$0.25、输出 US$1.50 计算。按授权的 8000 / 768 上限估算最多 US$0.003152。[Gemini 定价](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite) |
| Validator / 原因码 | **拒绝**。返回 1 个提案，引用 1 条证据。Validator 在 scope 校验阶段返回 `proposal_invalid:scope_fields`。 |
| Learning Job | **`validation_rejected`**。 |
| 晋升与注入 | 没有提交支持证据，没有生成规则，也没有快照注入。真实轮次未到达前台传输截获点。 |
| 日志边界 | 输出只保留预定模型标识、HTTP 状态、受控原因码、计数、预算和合成样本摘要。凭据仅用于获准的 Gemini HTTPS 请求。没有持久化响应正文、请求头或原始异常正文。 |

## 诊断证据

使用独立临时数据库，写入跨三天、三个独立组的合成证据「以后改写不要使用 emoji。」。授权范围为 `global`，其余 scope 标识都应为 JSON `null`。发送批次 SHA-256 为 `86769d9db716aabae7a64796d69e9f1f51879f8a4a0a1d501746d267d0d0c78f`。

同一版本的 Mock 预演中，正确 scope 和三条引用通过了生产 Validator，规则晋升为 `active`，学习终态为 `done`。规则经 `compile_snapshot` 注入正常前台入口，且请求被传输层截获。补充的合成诊断验证了“全局提案携带非空 scenario”和“不受支持的 scope 类型”均能触发同一个原因码。生产响应正文未保留，具体触发字段无法确认。真实提案只引用一条独立组，低于规则晋升所需的三个合格组。[Validator 的范围检查](../src/aoi/semantic.py#L234) · [现有晋升门槛](../src/aoi/learning.py#L450)

| 验收条件 | 结果 |
| --- | --- |
| 真实请求成功返回 | PASS |
| Validator 接受正确归因的开放式提案 | FAIL |
| Learning Job 终态为 `done` | FAIL |
| 新规则晋升并进入实际前台请求构造 | FAIL |
| 实际用量符合预算 | PASS |
| 凭据和原始异常正文依据受控日志边界处理 | PASS |

## 离线基线与 Windows QA

- [独立审查报告](AOI-2.3F-RC-INDEPENDENT-REVIEW.md) 记录该版本的 Windows 全量离线结果，263 项通过，含 14 项新增回归，0 跳过。
- 隔离 QA 工作树 `po-qa-rc` 固定在已审查的代码提交 `c93d018a6bfe51291da98d9d2cbae4f154af3dad`，保留已有截图。通过 Python 3.12.10、PySide6 6.8.3 核对了 `qa_rc_launch.py env`。源码指向 `po-qa-rc/src`，配置、历史、缓存、日志、风格档案和 AOI 库均指向同级 `po-rc-profile`。
- 脚本中的 `run` 是 Windows 原生窗口入口，`capture` 是既有截图入口。本轮核对了入口和隔离映射，原生交互状态为 **NOT RUN**。本次发布候选代码保持冻结。

OpenCode Go 保留既有的历史失败记录，真实连通性及具体用途仍待供应商确认。本轮复验已结束，Gemini 不进行自动重试。
