# AOI 2.3f 独立候选版本审查

锁定 PR #22 基线 `c636ce6537b82b843930dc2e97bf9f99bf8fa45b`。离线验收通过，真实模型调用为 0 次。以下复现均使用合成样本和隔离临时库。

## 独立发现与修复

| 严重程度 | 基线复现 | 修复与验证 |
| --- | --- | --- |
| P0 · 开放式偏好归因 | 实际 Validator 接受「不要使用 emoji，请使用自然段」作为「不要使用自然段」的支持证据。同一动作的肯定式与带改写前缀的否定式还会得到不同的规则主题。 | 在可归因的人类分句中对齐完整动作与极性。复现样本可分别支持禁止 emoji 和使用自然段，错误提案在写入证据前被拒绝。歧义、引用、双重否定、一次性要求和同一动作方向冲突均有回归检查。[归因](../src/aoi/learning.py#L118) · [Validator](../src/aoi/semantic.py#L247) |
| P0 · 治理与请求优先级 | 弃用提案会沿着相反方向的新增路径处理。反馈冲突判断也未覆盖开放式规则和个人 Few-Shot。 | 反证直接关联目标规则，强化提案也按目标规则 ID 归档。旧证据保留，只有仍可归因的支持证据才能计入门槛。实际出站请求中，当前要求和重新生成反馈都会移除冲突的规则与示例。[治理](../src/aoi/learning.py#L385) · [请求编译](../src/aoi/adaptation.py#L184) · [反馈](../src/aoi/adaptation.py#L73) |
| P0 · 错误隐私与诊断 | 合成的异常原因字段携带查询参数和凭据标记，原分类器会把部分内容写进错误码。Validator 会读取异常字符串。单次预算下，重试分支还会掩盖原始超时。 | 使用固定阶段、受控异常类型及错误码和合法 HTTP 状态。拒绝记录异常正文、供应商正文、用户资料或请求凭据。实际单次调用的 Mock 验证了超时原因、拒绝状态、可取得的 Token 用量及 `uncertain` 防重发。[分类与执行](../src/aoi/semantic.py#L334) · [ModelError](../src/model_client.py#L29) |
| P1 · Gemini 参数 | 基线为 `gemini-3.1-flash-lite` 发送 `reasoning_effort: "none"`。官方兼容接口对该模型提供 `minimal`。 | 修正模型参数。Mock 捕获的语义学习请求为非流式，带 `max_tokens: 768`，使用本地 JSON 和证据 Validator。还验证了供应商报告超出预算时不会写入学习证据。[Gemini 兼容文档](https://ai.google.dev/gemini-api/docs/openai) |

## 全量离线验收

- 在指定基线上完整发现并通过 249 项测试。最终通过 263 项，含 14 项新增回归，跳过 0 项。原有 Validator 错误码测试已改为实际读取隔离库，移除了对另一 checkout 的源码字符串依赖。原有异步用例等待同一次后台处理结束，保留原断言。
- 运行环境为 Windows、Python 3.12、PySide6 6.8.3。数据库、配置及缓存使用临时目录。测试进程通过 Python audit hook 阻断 socket 连接、解析和发送。
- 两家供应商均用各自的真实 Client 和协议解析器，配合合成响应覆盖 `claim → provider → JSON → Validator → evidence → govern → compile_snapshot → 实际请求构造`。学习任务终态为 `done`。实际出站请求构造在传输边界被 Mock 截获。[专项用例](../tests/test_aoi_rc_review.py)
- OpenCode Go 的普通非流式、普通流式和语义学习请求均通过离线断言。请求使用 `prompt-optimizer/2.3f`，沿用原配置的 `x-opencode-session`，没有伪装浏览器的请求头。官方文档要求典型 coding-agent 流量，并建议每个会话使用稳定的会话 ID。应用当前沿用原有配置会话标识。通用改写与偏好学习场景仍需供应商确认。之前的真实失败原因未证实。[OpenCode Go 官方文档源码](https://github.com/anomalyco/opencode/blob/dev/services/site/src/docs/content/console/go.mdx) · [官方条款源码](https://github.com/anomalyco/opencode/blob/dev/services/site/src/lib/legal/terms-of-service.ts)
- Gemini 的 Mock 响应为合成样本。供应商原始响应未完整保留，供应商执行输出预算及原生 Strict Schema 均未通过真实请求验证。

可用已安装 PySide6 的 Python 在仓库根目录复跑。Windows PowerShell 中把 `TEMP` 和 `TMP` 指向可写的隔离目录。

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONUTF8 = '1'
python -c "import sys,unittest; sys.addaudithook(lambda e,a: (_ for _ in ()).throw(AssertionError('network forbidden')) if e in ('socket.connect','socket.sendto','socket.getaddrinfo') else None); unittest.main(module=None)" discover -s tests -v
```

## 最后一次真实复验的建议

建议单独批准 Gemini 一次。OpenCode Go 等供应商确认该具体用途及当前会话标识约定后再决定。两个供应商各自仍需明确授权。现有 `qa_phase_b.py` 是历史探针，本轮未运行。

- 每家独立新建临时数据库和配置，固定模型和一个经过批准的合成样本集。预先写入跨多个日期的支持事件，使本次单请求能够完成治理阈值。凭据只从专用复验环境读取。
- 每家只开放一个语义学习请求。发送前检查完整消息的保守输入预算不超过 8000 Token，输出上限设置为 768。按授权当日的官方价格计算，所有计划请求上限合计不超过 US$0.10。使用现有一次尝试预算，禁用自动重试和改走其他模型。
- 真实响应依次经过 JSON、证据 Validator、归档和治理。随后编译快照，经正常前台入口构造下一条请求，并在传输层截获。前台请求只用于验收构造，不消耗第二次真实调用。
- 通过要求为任务终态 `done`，仅归因正确的规则可以注入，真实用量满足上限。输出固定结果码、请求次数、合规 HTTP 状态和使用量。遇到 `validation_rejected`、`uncertain` 或缺失用量，当轮结束并保留计费保护。
