# Design

## Context

- `classify_initial_status` 永远不会返回 `CONFIRMED`；只有 `RequirementService.confirm` 能让 `TO_CONFIRM -> CONFIRMED`，且只由 API 调用。
- 生产没有 Web，用户无法点击确认；痛点/目标会长期停留在 `TO_CONFIRM`。
- `_append_from_fields` 在同一需求更新时会静默追加版本，并把原 `CONFIRMED` 改回 `TO_CONFIRM`，但不会主动询问。
- `_find_overlapping` 对空 scope 的痛点/目标会把同维度所有自由文本合并成同一条需求，后说的覆盖先说的。
- 回复 Prompt 不支持“差异问题”，validator 也禁止“已确认/已撤回”等状态词。

## Goals / Non-Goals

**Goals:**

- 用户直述痛点/目标的 `USER_STATEMENT` 自动确认，保留证据、审计与制度核验边界。
- 同一需求的差异更新先落 `TO_CONFIRM`，询问用户；确认后 `CONFIRMED`，拒绝后回退并恢复原状态。
- 修复空 scope 痛点/目标的过度合并。
- 回复支持差异问题与 grounded 状态词。

**Non-Goals:**

- 不自动确认 `PAIN_POINT` / `GOAL` 以外的类型。
- 不改变冲突检测规则、制度核验流程或 `authority_status`。
- 不实现 redirect/ASK_QUESTION/reply prompt 整体瘦身（change 4）。
- 不删除分析 API/前端（change 5）。

## Decisions

### D1. 自动确认是创建后的策略步骤，不新增状态机边

- 需求仍由 `classify_initial_status` 创建为 `TO_CONFIRM` / `TO_CLARIFY`；随后由 `RequirementService.auto_confirm_user_statement` 在同一事务内执行 `TO_CONFIRM -> CONFIRMED`。
- 条件：需求类型为 `PAIN_POINT` / `GOAL`；字段无 `TO_CLARIFY`；来源区间可定位；发送者为用户本人；不是差异更新；需求未进入 `CONFLICT`。
- 自动确认前先跑冲突检测；若进入 `CONFLICT` 则跳过。
- `authority_status` 不改变；PAIN_POINT/GOAL 本属 `_NON_NORMATIVE_TYPES`，通常为 `NOT_REQUIRED`。
- 备选：新增 `RECORDED -> CONFIRMED` 或 `classify_initial_status` 直接返回 `CONFIRMED`（拒绝：破坏“只有 TO_CONFIRM 可确认”的状态机不变量与现有测试）。

### D2. 新增确认方式与原因码

- `ConfirmationMethod.USER_STATEMENT`：用户直述自动确认。
- `ReasonCode.USER_STATED`：自动确认状态历史。
- `ReasonCode.USER_REJECTED_CHANGE`：拒绝差异后的回退状态历史。
- 迁移扩展 `confirmation_method_allowed` 与 `reason_code_allowed` check constraint；additive，旧值仍合法；升级/降级测试。
- 确认记录绑定当前版本、`confirmed_by=message.actor_user_id`、`confirmation_note` 说明“用户原话直接采用”；证据使用原始消息区间。

### D3. 空 scope 自由文本不合并

- `_find_overlapping` 对 `PAIN_POINT` / `GOAL` 的自由文本字段（`pain_point`、`goal_summary`、`current_process_step`）跳过“空 scope 同维度即同需求”的合并。
- 只有 `MODIFY_REQUIREMENT` 且 `resolve_capture_target` 唯一解析到目标时，才追加版本；否则创建新需求。
- 结构化字段（`minimum_staff` 等）保留现有 scope 合并逻辑，避免破坏冲突/版本语义。
- 理由：空 scope 的自由文本之间没有可靠的同一性；过度合并会丢失先前的痛点/目标。

### D4. 差异检测在追加版本前完成

- `_append_from_fields` 在替换字段前，比较 incoming 字段与当前版本同 `field_code`、同 scope 的值：
  - 若值不同且 `scope` 兼容，记录 `Discrepancy(field_code, old_value, new_value, old_status)`。
  - 若只是新增字段或值相同，不产生差异。
- 返回 `CaptureResult(requirement, discrepancies, status_before)`；orchestrator 据此决定是否自动确认/询问。
- 差异版本仍追加并保持 `TO_CONFIRM`；旧值通过上一版本保留，不需要额外表。

### D5. Pending action 扩展

- 复用 change 2 的 `sessions.pending_action_json`，新增 `kind=DISCREPANCY`：
  `{kind, requirement_id, version_no, status_before, old_values, new_values, created_at, source_message_id}`。
- 差异回复前写入 pending；下一轮 `CONFIRM_REQUIREMENT` 的 `confirmation_decision` 决定确认或回退。
- pending 在明确 `CONFIRM` / `REJECT` 前保持；`UNCLEAR` 或缺失时保持并请求明确确认；其他实质性意图或新业务消息清空 pending；session 行锁保证并发安全。
- 若同一轮有多个差异，只询问第一个，其余保留在 pending/后续轮次（设计上限制为每轮一个差异问题）。

### D6. 拒绝路径：追加回退版本并恢复状态

- `decision=CONFIRM`：确认当前版本，`USER_CONFIRMED`；清空 pending。
- `decision=REJECT`：
  - 追加一个回退版本，字段值取 `old_values`，`change_type=CORRECTED`，`change_reason="用户拒绝最新值，恢复原值"`。
  - 若 `status_before=CONFIRMED`：恢复 `CONFIRMED`，写 `EXPLICIT_TEXT` 确认记录（确认人=消息发送者），状态历史 `USER_REJECTED_CHANGE`。
  - 若 `status_before` 不是 `CONFIRMED`：恢复该状态（通常是 `TO_CONFIRM`），不写确认记录。
  - 写审计 `requirement.reverted` 与 `requirement.updated` 事件；清空 pending。
- 回退版本保留旧值证据；新消息作为变更来源。

### D7. 回复扩展

- `AssistantReplyGenerationRequest` 增加 `question_kind`（PLANNED / DISCREPANCY / NONE）与 `performed_actions`。
- 当 `question_kind=DISCREPANCY`：Prompt 只输出差异问题；`used_question_id=null`；不 mark 计划节点。
- `AssistantReplyValidator`：
  - 移除问号计数校验；DISCREPANCY 模式 `used_question_id=null`，回复围绕差异问题；PLANNED 模式保持 `used_question_id` 规则。
  - 状态词（已确认/已撤回/已关闭）只在 `performed_actions` 包含对应动作时允许。
- 新增 `assistant_reply/v1.3.0` Prompt 与 schema（`question_kind` 由服务端注入，不要求模型输出）；变更 4 再升级到含 redirect/瘦身的版本。

### D8. 审计、事件与报告

- 审计：`requirement.auto_confirmed`、`requirement.confirmed`（显式）、`requirement.reverted`、`requirement.auto_confirm_skipped`（原因：ambiguous/conflict）。
- 事件：自动确认发 `requirement.confirmed`；回退发 `requirement.updated`（change_type 含回退）；前端/HTTP 客户端可刷新。
- 报告：自动确认的痛点/目标进入“已确认”分类；`unresolved` 计数减少；报告不改变 `authority_status`。

### D9. 测试与评测

- 单元：自动确认条件矩阵（类型、歧义、冲突、差异、发送者）、合并修复、差异检测、回退版本、pending 清空。
- 集成：创建痛点自动确认；差异询问→确认；差异询问→拒绝→回退；冲突不自动确认；报告/审计断言。
- 评测：自动确认误判 0；差异不得自动确认；低置信度/歧义不得自动确认；冻结样本。

## Risks / Trade-offs

- [自动确认误判] → 严格条件 + 评测门禁 + 审计 + 可回退；任何歧义/冲突/差异都不自动确认。
- [合并修复改变现有行为] → 只对自由文本痛点/目标生效；结构化字段与冲突测试保持；新增回归用例。
- [拒绝回退产生额外版本] → 版本只追加、可追溯；报告显示最新版本；审计说明原因。
- [pending action 串轮] → 单轮有效、其他意图清空、session 锁；不接受跨 session。
- [Prompt 版本增加] → 旧版本保留；`llm_calls` 记录版本/hash；评测未过时回滚。
- [枚举 check constraint 迁移] → additive 扩展；迁移一致性测试；回滚只回退代码，旧值仍合法。

## Migration Plan

1. 扩展 `ConfirmationMethod` / `ReasonCode` 枚举与 check constraint 迁移；跑迁移一致性测试。
2. 修复 `_find_overlapping` 与 `_append_from_fields`，补差异检测与 `CaptureResult`。
3. 实现自动确认/确认/拒绝/回退服务与 orchestrator 分支。
4. 扩展 reply prompt v1.3.0 与 validator；跑回复/差异测试。
5. 更新报告/审计/事件与文档；跑完整门禁与评测。
6. 回滚：回退代码与 Prompt 目录；新增 check constraint 值可保留（旧数据不受影响）。

## Open Questions

- 无。多差异时每轮只问第一个，其余在后续轮次处理。
