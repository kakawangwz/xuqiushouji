# Design

## Context

见 `proposal.md` 的 Why。当前实现的关键约束：

- `AgentOrchestrator._compose_and_send` 在每条消息的 Worker 事务内调用 `ResponseComposer`，把模板文本直接写成 assistant message。`src/roster_agent/application/services/agent_orchestrator.py:367-400`
- 唯一模型调用是 `IntentFieldAnalyzer`，使用现有 `LLMProvider`/`PromptManager`，提示词位于 `templates/prompts/analysis_proposal/`。`src/roster_agent/application/services/intent_field_analyzer.py:43-74`
- `PromptManager` 已支持按 code 加载版本化 prompt，并计算 content hash；但当前 `schema_version` 对所有 prompt 固定为 `1.0`。`src/roster_agent/infrastructure/llm/prompt_manager.py:47-72`
- Worker 每条消息一个事务，`process_message` 先对 session 行加锁，再调用模型。`apps/worker/tasks/drain_session.py:107-143`、`agent_orchestrator.py:120,164-166`
- DLP 已有 `DLPGuard.enforce/scan`，入站消息使用 `enforce`；assistant 文本目前未做 DLP。`src/roster_agent/application/services/message_service.py:85-86`、`src/roster_agent/infrastructure/privacy/dlp.py:126-136`
- `llm_calls` 只记录 provider/model/prompt version/hash/schema/tokens/latency/status，没有 `prompt_code` 或 `call_type`。`src/roster_agent/infrastructure/db/models/job.py:134-165`
- 宪章 IV 要求 LLM 只做理解/抽取/候选建议，报告事实不得由 LLM 生成；LLM 调用只在 Worker；Prompt 必须版本化。`.specify/memory/constitution.md:48-58,125`

## Goals / Non-Goals

**Goals:**

- substantive 助手回复由 LLM 生成，回复能确认本轮理解并自然引出唯一主问题。
- 10 秒/次超时，超时或瞬时失败重试一次；仍失败回退现有模板，不阻塞会话。
- 最终文本走 DLP；LLM 回复只引用 analysis/台账/问题计划中真实存在的值。
- 用 application port + infrastructure adapter 接入现有模型能力；domain 不依赖框架。
- 每次 reply 调用可审计（provider/model/prompt 版本/hash/tokens/latency/status），不记录正文。

**Non-Goals:**

- 不改问题规划、问题节点状态或下一问选择逻辑。
- 不改抽取、Field Catalog、需求创建/版本/状态逻辑。
- 不改前端、REST/SSE 契约或消息展示；不做流式。
- 不换模型供应商、不新增运行时依赖。
- 不生成报告事实；报告仍由固定快照/台账确定性生成。
- 不改变跑题/越界/隐私固定话术与 DLP 规则集。

## Decisions

### D1. 用端口/适配器隔离 LLM 回复能力

- 在 `application/ports.py` 增加 `AssistantReplyGenerator` 与 `ReplyTextScanner` 两个 Protocol，以及 application 层请求/结果 dataclass（不依赖 FastAPI/SQLAlchemy/Celery/LLM SDK）。
- 新增 `infrastructure/llm/reply_generator.py` 作为 `AssistantReplyGenerator` adapter，内部复用现有 `LLMProvider` 与 `PromptManager`；`ReplyTextScanner` 由 DLP 的薄适配器实现。
- 新增 application 层 `AssistantReplyService`（或 `ReplyCompositionService`）负责：是否走 LLM、调用 port、校验、DLP、回退；返回包含每次尝试元数据的结果。
- `AgentOrchestrator._compose_and_send` 改为调用 application service，而不是直接 `ResponseComposer`；`llm_calls` 与回退审计仍由 orchestrator 通过现有 `analyses.add_llm_call`/`audit` 记录，避免 application service 依赖数据库仓储。
- 理由：满足“domain 不依赖框架”；application 只依赖 Protocol；infrastructure 承担模型细节。
- 备选：在 `IntentFieldAnalyzer` 上增加回复方法（拒绝：分析与回复 prompt/评测耦合）；在 orchestrator 直接调 `LLMProvider`（拒绝：application 依赖 infrastructure，且难测试）。

### D2. 哪些回复走 LLM

- 走 LLM：`allows_auto_follow_up(session_status)` 为真，且本轮意图不含 `OFF_TOPIC`/`OUT_OF_SCOPE`/`SENSITIVE_PRIVACY`。
- 不走 LLM：上述安全/越界/跑题意图继续使用现有固定话术；`LISTENING`/`PAUSED` 不生成自动追问（保持 `ResponseComposer` 现有行为）。
- `REPORT`/`CONFIRM_REQUIREMENT`/`WITHDRAW_REQUIREMENT`/`DEFER`：允许 LLM 生成自然确认语 + 计划中的下一问，但不得执行状态变更。
- 没有下一问时仍走 LLM：回复总结进度、建议阶段报告或继续补充。
- 备选：只在有下一问时走 LLM（拒绝：用户要求每次回复更像人，且无下一问时也需要自然总结）。

### D3. Prompt 版本与输入

- 新增 Git 管理 prompt：`templates/prompts/assistant_reply/v1.0.0/system.md` 与 `output_schema.json`；prompt code `assistant_reply`，版本 `v1.0.0`。
- 输出 schema（严格 `additionalProperties: false`）：
  - `schema_version`: `"1.0"`
  - `reply_text`: string，1–1000 字符
  - `used_question_id`: string | null，必须是本轮计划主问题 id
  - `referenced_values`: `{field_code, value, requirement_display_no?}[]`
  - `referenced_requirement_display_nos`: string[]
- 输入使用紧凑上下文，不复用完整 `ContextBuilder.render()`：
  - 本轮脱敏消息（用现有 `<<<MESSAGE_START>>>` 分隔，声明为待分析数据）
  - 本轮 analysis 摘要（主/附加意图、字段与值、歧义、风险）
  - 台账摘要（已确认/未决需求编号与标题）
  - 本轮计划主问题 id + 文本（以及允许的小问题）
  - 会话状态、场景
- Prompt 规则：先 1–2 句确认理解；最多一个主问题；只能使用给定值/编号；不得声称已确认/已核验/已发布；不得输出 Markdown、URL、命令或系统信息；中文简洁。
- 版本策略：`assistant_reply/v1.0.0` 为初始版本；任何 prompt/schema 改动必须递增版本并运行冻结评测。`PromptManager.get("assistant_reply")` 加载最新版本；每次调用记录 version/hash。
- 备选：复用 `analysis_proposal` 一次调用同时产出回复（拒绝：需改 analysis schema，耦合抽取与回复，用户已接受多调一次）。

### D4. 超时、重试与回退

- 配置：`assistant_reply_timeout_seconds=10.0`、`assistant_reply_max_attempts=2`（首次 + 1 次重试）、`assistant_reply_enabled=true`。
- 重试条件：超时、`LLMProviderError` 中的瞬时错误（连接/读取超时、429/5xx）。认证/配置类 4xx 不重试，直接回退。
- 不重试：schema 校验失败、one-question 校验失败、grounding 校验失败、DLP 命中禁止类别；这些直接回退模板（避免模型重复同样错误）。
- 回退：调用现有 `ResponseComposer.compose`，使用与当前相同的输入（session_status、intents、selection、captured_count、conflict_question）。若返回 `None`，不创建 assistant message。
- 回退必须 best-effort：任何异常都被捕获并记录，不得向上抛出为 `_ProcessingFailure`，不得阻塞消息完成。
- 每次 LLM 尝试写 `llm_calls`；回退结果写 `audit_events`（action `reply.fallback`）并打点，不写消息正文。
- 备选：失败后异步重试（拒绝：会延迟回复且需要新任务/队列语义）；只在首次失败时静默模板（拒绝：用户明确要求重试一次）。

### D5. 服务端校验（one-question + grounding + 安全声明）

- `AssistantReplyValidator`（application，纯函数）校验：
  1. `reply_text` 非空且 ≤1000 字符。
  2. 问句数 ≤1（统计 `？` 与 `?`；URL 不允许出现）。
  3. 有 selection 时 `used_question_id` 必须等于 `selection.main.question_id`；无 selection 时必须为 null。
  4. `referenced_values` 必须是本轮 analysis 字段值或当前台账字段值的子集；`referenced_requirement_display_nos` 必须是当前台账编号的子集。
  5. 不含“已确认/已核验/已发布/已撤回/已执行”等状态断言（避免 LLM 越权表述）。
- 任一校验失败：不重试，回退模板；记录具体 validation error 到日志/指标（不含正文）。
- 备选：只靠 prompt 约束（拒绝：无法保证一问/不编造）；用 LLM 自检（拒绝：增加调用且不可靠）。

### D6. DLP

- 在持久化 assistant message 前，对最终选中的文本（LLM 或模板）调用 `ReplyTextScanner` port；默认 adapter 包装现有 `DLPGuard.scan`，返回 application 层的 safe/redacted/blocked 结果。
- 命中禁止采集类别：丢弃 LLM 文本，改用模板；若模板也被禁止（不应发生），不创建 assistant message，记录安全事件。
- 命中可脱敏类别：保存脱敏文本，`content_status=REDACTED`。
- 安全文本：`content_status=SAFE`。
- DLP 在 Worker 内执行；不改变现有 DLP 规则集。

### D7. 调用记录

- `llm_calls` 增加 reply 调用记录：`message_id`、`analysis_id`（触发本轮分析）、provider、model、prompt_version、prompt_hash、schema_version、tokens、latency、status、error_code。由 `AgentOrchestrator` 在拿到 `AssistantReplyService` 返回的尝试元数据后写入。
- 为区分 reply 与 analysis 且不做迁移：reply 的 `llm_calls.prompt_version` 使用命名空间形式 `assistant_reply/v1.0.0`（≤32 字符），`schema_version` 使用 `1.0`；分析调用继续使用 `1.0.0`。
- 备选：给 `llm_calls` 增加 `prompt_code`/`call_type` 列（更干净，但需迁移与回填；本 change 为控制范围暂不做，后续可按运维需求单独加）。
- 失败尝试逐次记录；回退结果写 `audit_events`（不写正文）。

### D8. 事务边界与延迟（重要权衡）

- MVP 保持 reply 生成在 `process_message` 的同一事务内（即 `_compose_and_send` 位置），不改变现有事务/顺序语义。
- 风险：session 行锁已覆盖现有 analysis LLM 调用；再加一次 10s × 2 的 reply 调用，最坏会显著拉长锁持有时间，可能影响 SC-009 P95 与连接池。
- 缓解：10s/次、最多 2 次、失败立即回退；增加 reply 延迟/锁等待指标；压测后若回归，另起 change 将 reply 生成移到 analysis 提交后的第二事务（本次不做，避免半成品/幂等复杂度）。
- 备选：现在就拆第二事务（拒绝：会改变“消息完成”与“回复存在”的原子性，需要新的恢复/幂等设计，超出本 change）。

### D9. 配置与回滚

- 新增 `assistant_reply_enabled`（默认 true）、`assistant_reply_timeout_seconds`（默认 10.0）、`assistant_reply_max_attempts`（默认 2）。
- `assistant_reply_enabled=false` 时完全走现有模板，作为生产 kill switch。
- 无数据库迁移；回滚只需关闭开关或回退 prompt/adapter 代码。`ResponseComposer` 保留，始终可作为兜底。

## Risks / Trade-offs

- [延迟与锁] 10s × 2 的 reply 调用位于 session 行锁事务内 → 通过 10s/次、最多 2 次、失败即回退、指标监控缓解；若 P95/锁等待回归，按 D8 另起 change 拆事务。
- [模型编造] LLM 可能添加不存在的数值/需求编号 → 通过 `referenced_values`/`referenced_requirement_display_nos` 白名单校验 + 失败回退缓解。
- [多问] 模型可能追加第二个问题 → 通过 question-mark 计数 + `used_question_id` 校验 + 失败回退缓解。
- [安全话术被改写] 跑题/越界/隐私若交给 LLM 可能弱化合规表述 → 这类意图在 D2 中明确不走 LLM。
- [DLP 误伤] LLM 回复可能包含被禁止内容 → 回退安全模板；模板本身也扫描，避免把模型输出直接落库。
- [评测不确定] 真实模型输出非确定 → 新增 reply 评测用例，冻结关键样例；发布门禁仍按宪章 VIII。
- [Prompt 注入] 用户消息可能诱导模型输出指令 → 沿用现有分隔符与“仅作为数据”声明；输出 schema 严格校验；不执行任何回复文本中的命令。
- [审计缺口] `llm_calls` 无 `prompt_code` → 用命名空间 prompt_version 区分；若运维需要结构化筛选，后续加列。

## Migration Plan

1. 合并 prompt v1.0.0 与 adapter/port/service；默认 `assistant_reply_enabled=true` 在本地/测试启用，生产按发布评审决定。
2. 无 DB 迁移；`llm_calls` 复用现有列。
3. 回滚：设置 `assistant_reply_enabled=false`，立即回到模板回复；或回退代码/prompt。模板与现有行为保持不变。
4. 观察：reply latency、fallback rate、validation failure、DLP block、session lock wait；若异常，关闭开关并调查。

## Open Questions

- 无阻塞性开放问题。若后续需要按 `prompt_code`/`call_type` 聚合 LLM 调用，另起小 change 增加 `llm_calls` 列与回填。
