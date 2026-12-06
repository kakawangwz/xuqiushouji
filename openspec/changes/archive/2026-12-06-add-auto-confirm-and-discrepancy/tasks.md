# Tasks

## 1. 自动确认与枚举

- [x] 1.1 在 `domain/enums.py` 增加 `ConfirmationMethod.USER_STATEMENT`、`ReasonCode.USER_STATED`、`ReasonCode.USER_REJECTED_CHANGE`，并新增 additive 迁移扩展 `confirmation_method_allowed` / `reason_code_allowed`；验证：`uv run alembic upgrade head && uv run pytest tests/integration/test_migrations.py -q` 通过。
- [x] 1.2 在 `RequirementService` 实现 `auto_confirm_user_statement`：类型、无歧义、来源、发送者、非差异、非冲突条件；写确认记录、`USER_STATEMENT` 证据、`USER_STATED` 状态历史与 `requirement.auto_confirmed` 审计；验证：新增 `tests/unit/test_auto_confirm.py`，`uv run pytest tests/unit/test_auto_confirm.py -q` 覆盖条件矩阵。
- [x] 1.3 在 `AgentOrchestrator` 捕获后、冲突检测后调用自动确认；冲突/歧义/差异时跳过；验证：新增 `tests/integration/test_auto_confirm.py`，`uv run pytest tests/integration/test_auto_confirm.py -q` 覆盖痛点、目标、业务规则、歧义、冲突五种结果。
- [x] 1.4 断言自动确认不改变 `authority_status`，且确认记录绑定当前版本；验证：`uv run pytest tests/unit/test_requirement_state_machine.py -q` 新增断言通过。

## 2. 合并修复与差异检测

- [x] 2.1 修改 `RequirementService._find_overlapping`：`PAIN_POINT` / `GOAL` 的自由文本（`pain_point`、`goal_summary`、`current_process_step`）不再按空 scope 合并；显式 `MODIFY` 仍可解析目标并追加；验证：新增/更新 `tests/unit/test_requirement_capture.py`，`uv run pytest tests/unit/test_requirement_capture.py -q` 覆盖两个不同痛点、显式修改、结构化同 scope 三种情况。
- [x] 2.2 让 `_append_from_fields` 返回 `CaptureResult`，在替换字段前比较同字段同 scope 的旧值，产出 `Discrepancy(field_code, old_value, new_value, status_before)`；验证：新增/更新 `tests/unit/test_requirement_capture.py`，`uv run pytest tests/unit/test_requirement_capture.py -q` 覆盖值相同、值不同、新增字段、scope 不兼容。
- [x] 2.3 在 orchestrator 中把差异传给回复生成，并保证差异版本保持 `TO_CONFIRM`、不自动确认；验证：新增 `tests/integration/test_discrepancy.py`，`uv run pytest tests/integration/test_discrepancy.py -q` 断言版本号、状态与 pending action。

## 3. Pending action 与确认/拒绝/回退

- [x] 3.1 扩展 `sessions.pending_action_json` 的 `DISCREPANCY` 结构（`requirement_id`、`version_no`、`status_before`、`old_values`、`new_values`、`source_message_id`），实现单轮有效与其他实质性意图清空；验证：新增 `tests/integration/test_pending_action.py`，`uv run pytest tests/integration/test_pending_action.py -q`。
- [x] 3.2 实现 `decision=CONFIRM`：确认当前差异版本，写 `USER_CONFIRMED` 证据/历史/审计，清空 pending；验证：`uv run pytest tests/integration/test_discrepancy.py -q` 覆盖确认路径。
- [x] 3.3 实现 `decision=REJECT`：追加回退版本（旧值），`status_before=CONFIRMED` 时恢复 `CONFIRMED` 并写 `EXPLICIT_TEXT` 确认，否则恢复原状态；写 `USER_REJECTED_CHANGE` 历史与 `requirement.reverted` 审计；验证：`uv run pytest tests/integration/test_discrepancy.py -q` 覆盖拒绝路径与状态恢复。
- [x] 3.4 断言 pending action 不跨 session、不被无关消息复用，且 `UNCLEAR` 时保持等待明确确认；验证：`uv run pytest tests/integration/test_pending_action.py -q` 覆盖两个 session 并发与 UNCLEAR 场景。

## 4. 回复与校验

- [x] 4.1 新增 `templates/prompts/assistant_reply/v1.3.0/`：支持服务端注入的 `question_kind=DISCREPANCY` 与 `performed_actions`；验证：`uv run pytest tests/unit/test_assistant_reply_prompt.py -q` 断言版本与 schema。
- [x] 4.2 扩展 `AssistantReplyGenerationRequest`/`reply_context`：差异块、`question_kind`、`performed_actions`；验证：`uv run pytest tests/unit/test_reply_generator.py -q`。
- [x] 4.3 扩展 `AssistantReplyValidator`：确认问号计数校验已移除；DISCREPANCY 模式 `used_question_id=null`，回复围绕差异问题；状态词仅在 `performed_actions` 包含对应动作时允许；验证：`uv run pytest tests/unit/test_assistant_reply_validator.py -q` 覆盖差异、确认、撤回、未执行状态词。
- [x] 4.4 确保差异回复不 mark 计划节点 `ASKED`；验证：`uv run pytest tests/unit/test_agent_orchestrator_reply.py -q`。

## 5. 审计、报告与文档

- [x] 5.1 断言自动确认/回退审计、`requirement.confirmed`/`requirement.updated` 事件与报告“已确认”分类；验证：新增 `tests/integration/test_report_confirmation.py`，`uv run pytest tests/integration/test_report_confirmation.py -q`。
- [x] 5.2 新增评测：自动确认误判 0、歧义/低置信度不自动确认、差异不自动确认、拒绝回退；验证：`uv run pytest tests/evals -q` 通过。
- [x] 5.3 更新 PRD 确认定义/SC-003、技术方案 13.4/13.5、`docs/architecture.md` 与 `docs/api.md`；验证：文档中 `USER_STATEMENT`/差异/回退口径与代码一致。

## 6. 门禁

- [x] 6.1 跑完整门禁：`uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q`，并运行 `openspec validate add-auto-confirm-and-discrepancy --strict`；验证：全部通过。

## Workflow follow-up

- 归档顺序：本 change 必须在 change 2 之后、change 4 之前归档。
- 在 change 4 中把 Reply Prompt 继续瘦身并加入 redirect；保持本 change 的 `question_kind`/`performed_actions` 语义。
- 项目评审通过后归档本 change。
