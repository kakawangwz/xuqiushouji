# Proposal

## Why

当前 16 个意图里，真正改变系统行为的只有 7 个：`REPORT`、`RESUME`、`SKIP`、`REORDER`、`WITHDRAW`、`CONFIRM`、`ANSWER` 等要么只生成无人执行的命令，要么只是标签；同时 `analysis_proposal` Prompt 从未定义这些意图的语义，真实模型只能靠英文名猜。生产环境没有 Web 端，只有 HTTP/聊天入口，所有控制、报告、确认、撤回都必须能通过自然语言完成。现在这条链路不闭合，必须收敛意图并让每个意图都有确定的路由动作。

## What Changes

- **意图收敛 16 → 14**：
  - 合并 `ANSWER` → `ADD_REQUIREMENT`；合并 `ASK_CLARIFICATION` + `PRODUCT_HELP` → `ASK_QUESTION`；`PAUSE_LISTEN` → `LISTEN`；删除 `REORDER`（保留问题计划 API）。
  - 新增 `CLOSE_SESSION`。
  - `CONFIRM_REQUIREMENT` 增加 `decision=CONFIRM|REJECT` 输出字段，用于确认/撤回的两步处理，不新增 `REJECT` 意图。
  - 旧枚举值保留在 Python `Intent` 中供历史分析读取；Prompt schema 只输出新的 14 个，`AnalysisProposal` 校验层拒绝旧值。
- **每个意图都有确定路由**：`ActionResolver` 生成完整命令；`AgentOrchestrator` 执行 `SKIP`/`DEFER`/`REPORT`/`RESUME`/`CLOSE_SESSION`/`LISTEN`，不再有无人执行的 `REQUEST_REPORT`/`SUGGEST_*`/`NO_REQUIREMENT`。
- **聊天控制闭合**：`REPORT` 触发阶段报告（LISTENING 下先退出静默）；`CLOSE_SESSION` 关闭会话且不产生 assistant 消息；`RESUME` 退出 LISTENING；`SKIP`/`DEFER` 更新问题节点；“暂停”映射到 LISTENING（`PAUSED` 仅保留为 HTTP 控制 API 状态）。
- **抽取兜底**：纯 `OFF_TOPIC` / `OUT_OF_SCOPE` / `ASK_QUESTION` 消息不得产生 `CAPTURE_FIELDS`；若同一条消息还包含 `ADD_REQUIREMENT` / `MODIFY_REQUIREMENT`，仍按多意图记录业务信息。`SENSITIVE_PRIVACY` 始终不抽取。
- **LISTEN 严格不回复**：LISTENING / PAUSED 或 `LISTEN` 意图下不产生任何 assistant 消息，包括现有固定安全话术和产品帮助。
- **确认/撤回两步动作**：为 `CONFIRM_REQUIREMENT` / `WITHDRAW_REQUIREMENT` 引入 session 级 pending action（JSONB），先解析目标并询问，下一轮 `decision=CONFIRM|REJECT` 才执行或取消。
- **围绕一个主问题**：删除 `QuestionSelection.related`、planner related 池、`related_question_texts` 和 Composer 的补充问题逻辑；允许同一主问题的多个问句/备选（如“A？还是 B？”），不再限制问号数量；这修改基线 FR-024 中“最多两个小问题”的约定。
- **Prompt 意图定义**：`analysis_proposal` 升级到 `v1.2.0`，新增紧凑意图定义表与边界示例；输出 schema 枚举改为 14 个路由意图；为每个意图补评测用例。
- **会话转态扩展**：LISTEN 可从 CLARIFYING / REVIEWING / REPORT_READY 进入；RESUME 走 `STOP_LISTENING`；CLOSE 可从 LISTENING / CLARIFYING 进入。

## Capabilities

### New Capabilities

- `intent-routing`: 14 个意图的语义边界、路由动作、抽取兜底、聊天控制与会话转态。

### Modified Capabilities

- `assistant-replies`: LISTENING/PAUSED 不再产生任何回复（包括安全/产品帮助固定话术）；回复统一为围绕一个主问题，可含同一主问题的多个问句/备选，删除 related 小问题。
- `question-planning`: `SKIP` / `DEFER` 可由聊天意图直接更新问题节点；`REORDER` 不再是聊天意图，仅保留问题计划 API。

## Traceability

- PRD `docs/医院排班系统需求收集Agent_PRD_V2.0.md`：
  - FR-014 / FR-015：多意图识别与每类意图的路由、回归用例（新增覆盖 14 个意图）。
  - FR-031 / FR-032：暂停、继续、静默倾听；静默时仍解析记录。
  - FR-034：用户明确结束需求收集（新增 `CLOSE_SESSION` 路由）。
  - FR-035：跑题温和拉回（路由到后续 redirect change）。
  - FR-036：用户控制提问顺序（SKIP/DEFER 接通，REORDER 仅 API）。
- 基线 `specs/001-requirement-collection-mvp/spec.md`：
  - FR-004 / FR-007 / FR-012 / FR-025 / FR-026 / FR-027。
  - **修改** FR-024：由“最多一个主要问题 + 最多两个小问题”改为“每轮围绕一个主问题，可含同一主问题的多个问句/备选；不限制问号数量”；新增标注。
- 技术方案 13.2：多意图 + 静默 + 需求修改的期望处理。

## Impact

- 领域/应用：`domain/enums.py` 意图枚举与路由集合；`analysis_pipeline.py` 命令生成；`agent_orchestrator.py` 命令执行与会话控制；`domain/session/policies.py` 转态。
- 数据库：新增 `sessions.pending_action_json`（JSONB，additive，RLS 不变），用于确认/撤回两步动作。
- Prompt/Schema：`templates/prompts/analysis_proposal/v1.2.0/`（新增意图定义与 14 值枚举）。
- 测试：意图路由矩阵、多意图、LISTEN 不回复、SKIP/DEFER、REPORT/CLOSE/RESUME、确认/撤回、一问约束、冻结评测、迁移一致性。
- 文档：PRD 5.5/5.7 与 FR-024、技术方案意图枚举/13.2、`docs/architecture.md` 第 7/8 节。
- 不涉及 REST/SSE 契约、运行时依赖或前端。

## Dependencies

- 本 change 必须先于 `add-auto-confirm-and-discrepancy` 和 `add-redirect-reply-and-slim-prompts` 归档：`assistant-replies` 的“一问/无 related/LISTEN 抑制”是本 change 的基线。
- `pending_action_json` 由本 change 引入；change 3 只扩展 `DISCREPANCY` 类型。
- `confirmation_decision` 由本 change 引入；change 3 的差异确认复用该字段。

## Non-goals

- 不实现痛点/目标自动确认、差异询问、pending action 与回退版本（由 `add-auto-confirm-and-discrepancy` 承担）。
- 不实现跑题/越界的 LLM redirect、`ASK_QUESTION` 的 LLM 解释、Reply Prompt 瘦身（由 `add-redirect-reply-and-slim-prompts` 承担）。
- 不删除分析 API、反馈/纠正服务、前端理解面板或修复 25 轮分页（由 `simplify-http-surface-and-web-harness` 承担）。
- 不新增运行时依赖；不改 REST/SSE 契约。
- 不实现自动确认、差异询问或回退版本；pending action 在 change 3 中扩展为 `DISCREPANCY` 类型。
- 不实现 PAUSED 状态下的聊天恢复；聊天“暂停”映射到 LISTENING，PAUSED 仍仅由 HTTP 控制 API 管理。
- 不实现关闭前的未决事项二次确认；`CLOSE_SESSION` 直接关闭且不产生 assistant 消息，未决事项仍保留在台账/报告中。
