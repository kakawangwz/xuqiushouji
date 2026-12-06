# Proposal

## Why

生产环境没有 Web 端，只有 HTTP/聊天入口；用户直述的痛点/目标如果仍等待界面点击确认，这些事实会长期停留在 `TO_CONFIRM`，报告与问题计划无法把它们当作已确认信息使用。同时，当前同一需求的更新会静默追加版本，用户前后说法不一致时系统不会主动询问；而空 scope 的痛点/目标又会被合并成一条需求，先说的痛点会被后说的覆盖。需要一套可审计的自动确认与差异确认机制，并先修掉合并 bug。

## What Changes

- **痛点/目标自动确认**：`PAIN_POINT` / `GOAL` 在来源可定位、无歧义、非差异更新、发送者为用户本人时，创建为 `TO_CONFIRM` 后在同一事务内自动 `CONFIRMED`；确认方式新增 `USER_STATEMENT`，状态历史新增 `USER_STATED`。置信度只能阻止确认，不能导致确认；`authority_status` 不变。
- **合并 bug 修复**：空 scope 的自由文本痛点/目标不再按“同维度即同需求”合并；只有显式 `MODIFY_REQUIREMENT` 或需求引用才追加版本，否则创建新需求。结构化字段保留现有 scope 合并逻辑。
- **差异更新两步确认**：同一需求同字段的新值与当前值不同时，新值先落 `TO_CONFIRM`；session pending action 记录 `DISCREPANCY`；回复只问“之前 X，现在 Y，按最新 Y 更新吗？”，不问计划主问题。
- **确认/拒绝路径**：`decision=CONFIRM` → 当前版本 `CONFIRMED`；`decision=REJECT` → 追加回退版本（旧值），恢复差异前状态（原为 `CONFIRMED` 则恢复 `CONFIRMED`），新增 `USER_REJECTED_CHANGE` 原因与回退审计。
- **新增枚举与迁移**：`ConfirmationMethod.USER_STATEMENT`、`ReasonCode.USER_STATED`、`ReasonCode.USER_REJECTED_CHANGE`；additive migration 扩展 check constraint。
- **回复扩展**：reply 支持 `question_kind=DISCREPANCY`（允许一个非计划问题且不 mark asked）与 `performed_actions`（只有本轮真实执行确认/撤回时才允许回复出现“已确认/已撤回”）。
- **审计、事件与评测**：自动确认、回退、差异确认均写审计与状态历史；新增自动确认误判门禁与差异/拒绝用例。

## Capabilities

### New Capabilities

- `requirement-confirmation`: 痛点/目标自动确认、差异询问、确认/拒绝、回退版本与审计。

### Modified Capabilities

- `field-extraction`: 痛点/目标不再“一律不自动确认”；新增 `USER_STATEMENT` 例外；空 scope 自由文本不再合并。
- `assistant-replies`: 新增差异问题 `question_kind=DISCREPANCY` 与 grounded 状态词 `performed_actions`。

## Traceability

- 宪章：`openspec/constitution.md` v2.0.0 原则 I（`USER_STATEMENT` 例外）、原则 VI（对话纠正）、原则 VIII（自动确认门禁）。
- PRD：
  - FR-021/FR-022/FR-023/FR-027：需求创建/更新、状态分离、确认与修正、修改/撤回记录前后值。
  - FR-019：低置信度字段标记与澄清（自动确认不得覆盖低置信度/歧义字段）。
  - SC-003 “严重错误确认 0”：本 change 修改为同时覆盖自动确认误判。
  - **修改**：PRD 中“CONFIRMED = 当前用户明确确认”的定义，新增 `USER_STATEMENT` 自动确认口径。
- 基线 `specs/001-requirement-collection-mvp/spec.md`：
  - **修改** FR-016：由“仅显式确认动作”改为“显式确认或用户直述痛点/目标的 `USER_STATEMENT` 自动确认”。
  - FR-010/FR-017/FR-018：歧义/低置信度不得自动确认；纠正与审计要求保持。
- 技术方案 13.4/13.5：确认与冲突澄清流程。

## Impact

- 领域：`domain/enums.py`（确认方式/原因码）、`domain/requirement/transitions.py`（保持 TO_CONFIRM→CONFIRMED，自动确认作为创建后策略步骤）。
- 应用：`requirement_service.py`（捕获、自动确认、差异检测、回退版本）、`agent_orchestrator.py`（自动确认/差异/pending action）、`assistant_reply_validator.py`（DISCREPANCY/performed_actions）。
- 数据库：additive 迁移扩展 `confirmation_method` 与 `reason_code` check constraint；复用 change 2 的 `sessions.pending_action_json`。
- Prompt：`assistant_reply` 新版本（差异问题 + performed_actions）。
- 测试：自动确认矩阵、合并 bug、差异确认/拒绝、回退版本、报告/审计、冻结评测。
- 文档：PRD/技术方案/architecture/api；`field-extraction` 与 `assistant-replies` delta specs。

## Dependencies

- 必须先归档 change 2：本 change 复用其 `sessions.pending_action_json` 与 `confirmation_decision`。
- 必须早于 change 4 归档：change 4 的 `assistant_reply/v1.4.0` 基于本 change 的 v1.3.0（`question_kind`/`performed_actions`）。
- 归档顺序固定为 2 → 3 → 4 → 5。

## Non-goals

- 不对 `PAIN_POINT` / `GOAL` 以外的类型自动确认；业务规则、制度敏感字段仍走显式确认。
- 不实现跑题/越界的 LLM redirect、Reply Prompt 整体瘦身（由 `add-redirect-reply-and-slim-prompts` 承担）。
- 不删除分析 API/反馈/纠正服务、不删前端理解面板、不修 25 轮分页（由 `simplify-http-surface-and-web-harness` 承担）。
- 不改变制度核验流程或 `authority_status` 语义；不新增运行时依赖。
- 不实现跨租户/跨会话的差异检测；pending action 仅对同一 session 生效。
