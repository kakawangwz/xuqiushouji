# Design

## Context

- 当前 `Intent` 有 16 个值（`domain/enums.py`），但 `ActionResolver` 生成的 `REQUEST_REPORT`、`SUGGEST_CONFIRMATION`、`SUGGEST_WITHDRAWAL`、`NO_REQUIREMENT` 在 `AgentOrchestrator` 中没有执行分支；`SKIP`、`REORDER`、`RESUME` 也没有动作。
- `analysis_proposal/v1.1.0/system.md` 只给出 schema 枚举，从未定义意图语义；真实模型只能靠英文名猜。
- `ResponseComposer` 先判断安全/产品帮助意图，再判断 `allows_auto_follow_up`，导致 LISTENING 下仍返回固定话术；`AssistantReplyService._fallback` 会把 `fallback_reply` 原样返回。
- `ActionResolver` 只在 `SENSITIVE_PRIVACY` 时提前返回；`OFF_TOPIC`、`OUT_OF_SCOPE`、`PRODUCT_HELP` 仍会生成 `CAPTURE_FIELDS`。
- 生产没有 Web，只有 HTTP/聊天入口；确认、撤回、报告、关闭、恢复都必须通过自然语言完成。

## Goals / Non-Goals

**Goals:**

- 14 个路由意图，每个意图都有确定、可观察、可测试的动作。
- 聊天控制闭合：SKIP / DEFER / LISTEN / RESUME / REPORT / CLOSE_SESSION 真正执行。
- 纯跑题/越界/产品提问不写需求；多意图消息仍保留业务字段。
- LISTENING / PAUSED / LISTEN 意图下不产生任何 assistant 消息。
- 统一为每轮围绕一个主问题，允许同一主问题的多个问句/备选（如“A？还是 B？”），删除 related 小问题链路。
- 确认/撤回采用两步动作，引入 session 级 pending action。
- Prompt 明确定义 14 个意图及边界，并补齐全量评测。

**Non-Goals:**

- 不实现痛点/目标自动确认、差异询问、回退版本（change 3）。
- 不实现 LLM redirect / ASK_QUESTION 解释、Reply Prompt 瘦身（change 4）。
- 不删除分析 API、前端理解面板、不修 25 轮分页（change 5）。
- 不实现 PAUSED 状态下的聊天恢复；聊天“暂停”映射到 LISTENING。
- 不改变 REST/SSE 契约。

## Decisions

### D1. 单枚举 + 路由集合 + 旧值归一化

- `Intent` 保留旧值 `ANSWER`、`ASK_CLARIFICATION`、`PRODUCT_HELP`、`PAUSE_LISTEN`、`REORDER`，新增 `LISTEN`、`ASK_QUESTION`、`CLOSE_SESSION`。
- 新增 `ROUTE_INTENTS`（14 个）供 Prompt schema 与路由使用；`normalize_intent(value)` 仅用于历史记录读取，把旧值展示为 `ADD_REQUIREMENT` / `ASK_QUESTION` / `LISTEN`。
- `AnalysisProposal` MUST 拒绝模型返回的 deprecated 值：在 proposal 校验层增加 `model_validator`（或使用独立 `RouteIntent` 枚举），即使 provider 忽略 JSON Schema 也不能让旧值进入路由。
- 理由：`message_analyses.primary_intent` 是 `String(32)`，无需数据库迁移；旧分析仍可读；新输出严格限制 14 个值。
- 备选：新增 `RouteIntent` 枚举并全面替换（拒绝：类型改动面大；若 validator 方案足够，保留单枚举更省）。

### D2. 扩展 RouteCommand 并由 Orchestrator 全部执行

- `CommandKind` 收敛为：`CAPTURE_FIELDS`、`DEFER_DIMENSION`、`SKIP_CURRENT`、`LISTEN`、`RESUME`、`REQUEST_REPORT`、`CLOSE_SESSION`、`REQUEST_CONFIRMATION`、`REQUEST_WITHDRAWAL`。
- `ActionResolver` 不再生成无人消费的 `SUGGEST_*` / `NO_REQUIREMENT`。
- `SKIP_CURRENT` 使用本轮开始时的 `selection_before.main.question_id`；无选中问题时改为澄清，不擅自跳过任意节点。
- `DEFER_DIMENSION` 优先用 proposal 的 ambiguity/字段维度；无法确定时澄清。
- `REQUEST_REPORT` 调用 Worker 安全的 `ReportService.request_for_message(message_id, actor_user_id)`，使用 `report:{message_id}` 作为幂等键，异步入队；若会话处于 LISTENING，先执行 `STOP_LISTENING` 再处理报告请求；回复只说“已开始生成”，不声称完成。
- `CLOSE_SESSION` 调用 Worker 安全的关闭方法，写入 `session.control` 审计与 `session.state_changed` 事件；**不创建 assistant 消息**，客户端通过会话状态/事件感知关闭；`REOPEN` 仍只走授权 API。
- `RESUME` 走 `STOP_LISTENING`；`PAUSED` 不通过聊天恢复。

### D3. 确认/撤回引入 pending action

- 新增 `sessions.pending_action_json`（JSONB，additive migration，RLS 不变）：
  `{kind: CONFIRM|WITHDRAW, requirement_id, version_no, status_before, created_at, source_message_id}`。
- 第一轮 `WITHDRAW_REQUIREMENT` / `CONFIRM_REQUIREMENT`：解析唯一目标，写 pending action，回复询问；不改变需求状态。
- 下一轮 `CONFIRM_REQUIREMENT` 必须携带显式的 `confirmation_decision`（`CONFIRM` / `REJECT` / `UNCLEAR`）；该字段加入 `AnalysisProposal` 与 Prompt v1.2.0 输出 schema，不得从自由文本猜测。
- `confirmation_decision=CONFIRM`：用消息发送者作为 actor 执行确认/撤回，写确认/撤回证据与审计，清空 pending。
- `confirmation_decision=REJECT`：清空 pending，需求状态不变。
- `confirmation_decision=UNCLEAR` 或缺失：保持 pending，不改变需求状态，回复请求明确确认；其他实质性意图或新业务消息清空 pending。
- 目标不唯一或未提供引用：不写 pending，回复澄清；不得猜测。
- pending 在明确 `CONFIRM` / `REJECT` 前保持；`UNCLEAR` 或缺失时保持并请求明确确认；其他实质性意图或新业务消息清空。并发由现有 session 行锁保护；pending 只对同一 session 生效。

### D4. 抽取兜底按“纯非实体意图”判断

- `SENSITIVE_PRIVACY` 始终抑制抽取。
- 若意图集合包含 `OFF_TOPIC` / `OUT_OF_SCOPE` / `ASK_QUESTION` 且**不含** `ADD_REQUIREMENT` / `MODIFY_REQUIREMENT`，则不生成 `CAPTURE_FIELDS`。
- 若同时包含 `ADD_REQUIREMENT` / `MODIFY_REQUIREMENT`，仍按多意图记录业务字段（PRD 5.3 / 5.4）。
- `LISTEN` / `DEFER` / `SKIP` 等控制意图 MUST NOT 抑制抽取：只要消息不含上述纯非实体意图且模型抽到可验证字段，系统 SHALL 记录业务字段；这覆盖 PRD 5.7“静默时仍解析并记录”。

### D5. LISTEN 不回复在服务层最前面短路

- `AssistantReplyService.compose` 第一步判断：`session_status in {LISTENING, PAUSED}` 或 `LISTEN` 在 intents 中，直接返回 `AssistantReplyOutcome(text=None, source="NONE")`，不计算 fallback、不调用 LLM、不 mark asked。
- `ResponseComposer` 仍可作为纯函数生成文案，但不参与 LISTENING 决策；安全/产品帮助的固定话术在 LISTENING 下被抑制。
- `_mark_asked_if_needed` 仅在持久化了 assistant 消息时调用。

### D6. 删除 related 小问题

- `QuestionSelection` 删除 `related`；`QuestionPlanner.select_next` 只返回 `main` 与 `missing_fields`。
- `ResponseComposer` 删除“（补充）”行；`AssistantReplyGenerationRequest` 删除 `related_question_texts`；`reply_context` 删除对应输出。
- `AssistantReplyValidator` 移除问号计数与 `REPLY_MULTIPLE_QUESTIONS` 校验；保留 `used_question_id`、grounding、DLP 与状态断言校验。同一主问题的多个问句/备选被接受。
- 同步修改 PRD FR-024 与基线说明：由“最多一个主要问题 + 最多两个小问题”改为“每轮围绕一个主问题，可含同一主问题的多个问句/备选；不限制问号数量”。

### D7. 会话转态扩展

- `TRANSITIONS` 新增：`CLARIFYING/REVIEWING/REPORT_READY + START_LISTENING -> LISTENING`；`LISTENING/CLARIFYING + CLOSE -> CLOSED`。
- `SessionService._event_for` 保持 LISTENING + RESUME -> STOP_LISTENING；聊天“暂停”映射为 LISTEN，不映射 PAUSED。
- 新增转态测试覆盖所有入口。

### D8. Prompt v1.2.0 定义 14 个意图

- 新增 `templates/prompts/analysis_proposal/v1.2.0/system.md` 与 `output_schema.json`；schema 的 intent enum 为 14 个路由意图。
- system prompt 增加一张紧凑意图表（每个意图一行定义 + 1 个边界示例），重点区分 OFF_TOPIC / OUT_OF_SCOPE / ASK_QUESTION、LISTEN / DEFER、MODIFY / ADD、CONFIRM / ADD。
- 冻结评测新增：14 个意图各至少 1 例；多意图组合；纯跑题/越界不产生字段；LISTEN 不回复；SKIP/DEFER；REPORT/CLOSE。
- 每次分析仍记录 prompt version/hash/schema version；旧 v1.1.0 保留可回滚。

### D9. 旧值兼容与展示

- `MessageAnalysis.primary_intent` 保存归一化后的新值；历史记录读取时用 `normalize_intent` 展示为对应新意图，并保留原始字符串用于审计。
- `analysis_query_service` 在 change 5 整体删除；本 change **不为它新增** `LISTEN`/`ASK_QUESTION`/`CLOSE_SESSION` 映射，避免先建后删。过渡期右侧分析面板可短暂显示空白，change 5 落地后面板本身也不存在。
- 不新增数据库枚举约束；`String(32)` 足够。

## Risks / Trade-offs

- [14 个意图增加模型分类难度] → Prompt 意图表 + 每意图评测 + 低置信度时可回落 `ADD_REQUIREMENT`；不把控制类误判为实体意图。
- [REPORT/CLOSE 在 Worker 内产生副作用] → 报告异步、幂等键；关闭写审计与事件；关闭后普通消息拒绝，报告/台账仍可查。
- [pending action 过期或串轮] → 只接受紧邻下一轮的确认/拒绝；其他实质性意图清空；session 行锁防并发。
- [LISTEN 严格不回复会隐藏隐私提示] → 用户已确认该口径；隐私事件仍写分析、风险标记与审计，可在恢复后查询。
- [删除 related 小问题改变 PRD FR-024] → 在 proposal/spec 中标注为修改；若后续需要恢复，另起 change。
- [Prompt v1.2.0 行为变化] → 保留 v1.1.0，评测未过时回滚 Prompt 目录；代码不依赖具体版本。

## Migration Plan

1. 新增 `sessions.pending_action_json` 的 additive 迁移与回滚；运行迁移一致性测试。
2. 更新 `Intent`/`ROUTE_INTENTS`/`normalize_intent` 与 `CommandKind`；补单元测试。
3. 更新 Orchestrator 执行分支、会话转态、回复短路与一问约束；补集成测试。
4. 新增 Prompt v1.2.0 与 schema；跑冻结评测；确认通过后再设默认。
5. 更新 PRD/技术方案/architecture；运行 `pytest`、`ruff`、`pyright`、`openspec validate`。
6. 回滚：回退代码与 Prompt 目录；`pending_action_json` 可保留（additive，不读取即无影响）。

## Open Questions

- 无。PAUSED 的聊天恢复明确不做；REPORT 的 Worker 安全入口在本 change 内实现。
