# Proposal

## Why

问题计划存在系统性的“问句与完成条件不一致”：例如 Q-GOAL 的问句只问目标和范围，但 `expected_fields` 要求 4 个字段；`update_coverage` 只有在全部 `expected_fields` 覆盖后才置 `ENOUGH_INFO`，而 planner 对 `ASKED` 节点持续返回 `AWAITING_ANSWER`，于是每轮重复同一个 Q-GOAL。实测会话中，用户已回答“排班慢、全院、三个院区”，系统仍重复同一问题。模板 20 个问题中 11 个要求 3 个字段，Q-ROLES 要求 4 个、Q-CYCLE 要求 5 个，同类问题会反复出现。

本 change 把“原始问句要求回答什么”和“理想完整字段”分开，并在部分覆盖时**只追问一个缺失字段**；连续追问 2 次仍缺时记录待补充字段并前进，避免对话死循环。对应 PRD 的动态问题计划与单主问题约束（FR-023~FR-027）。

## What Changes

- 问题模板升级到 `hospital_roster_general@1.0.1`，为每个问题增加 `required_fields`；`required_fields` MUST 是 `expected_fields` 的子集。Q-GOAL 的 required 为 `goal_summary`、`scope_org_unit`，Q-ROLES / Q-CYCLE 按问句对齐。
- 新建会话优先使用最新 `PUBLISHED` 模板；旧模板 `1.0.0` 保持不可变，既有会话继续使用其模板版本。
- 问题节点 `answer_coverage_json` 增加 `required_fields`、`missing_fields`、`follow_up_asks`、`partial`（JSONB，无需数据库迁移）。
- required_fields 定义原始问句最低限度要回答的字段，并决定缺失字段的追问优先级；节点在 expected 全量覆盖或达到 2 次追问上限后才置 `ENOUGH_INFO`；“required 优先、expected 其次”排序缺失字段。
- 对 `ASKED` 节点，planner 返回 `missing_fields` 与 `is_follow_up`；`mark_asked` 在追问时递增 `follow_up_asks`，连续 2 次追问后置 `ENOUGH_INFO` + `partial` 并前进。
- `assistant_reply` prompt 升级到 v1.2.0：存在 `missing_fields` 时只追问第一个缺失字段，不重复完整主问题；继续遵守一个问号、`used_question_id`、grounding、DLP 与回退。
- fallback `ResponseComposer` 在存在缺失字段时也生成针对缺失字段的追问，而非重复完整问题。
- Question Plan API / 前端展示缺失字段与“部分收集”；报告快照集成不在本次范围。
- 增加 planner/coverage、模板 required 子集、follow-up 上限、reply v1.2.0 评测与集成验证。

## Non-goals

- 不新增 session 级 `follow_ups` 表；缺失字段先记录在问题节点并在问题计划中展示，报告快照与跟进项集成留待后续 change。
- 不把 20 个问题全部拆成原子问题；保留现有问题结构，只增加 required/expected 分离与追问策略。
- 不修改分析抽取、需求台账、REST/SSE 契约、数据库 schema 或迁移。
- 不放松一个问号、grounding、DLP、状态声明与模板回退校验。
- 不原地修改模板 1.0.0 或 prompt v1.1.0；新增版本以保证审计可追溯。
- 不处理 `fix-reply-fallback` 已覆盖的 PRODUCT_HELP、asked_question_id、v1.1.0 prompt 行为；该 change 应先归档或同步，或按顺序应用。

## Capabilities

### New Capabilities

- `question-planning`: 定义问题模板的 required/expected 字段、覆盖判定、缺失字段追问、追问上限与部分收集状态，以及新会话模板版本选择。

### Modified Capabilities

- `assistant-replies`: 新增“存在缺失字段时只追问第一个缺失字段”的要求；补充 follow-up 场景，不改变现有安全、DLP、grounding 与回退要求。

## Impact

- `templates/question_templates/hospital_roster_general/1.0.1.json`（新增）
- `templates/prompts/assistant_reply/v1.2.0/`（新增）
- `src/roster_agent/domain/question_plan/planner.py`、`application/services/question_plan_service.py`、`agent_orchestrator.py`、`response_composer.py`、`reply_context.py`
- `application/dto/reply.py`、`api_models.py`、`services/presenters.py`、`services/session_service.py`、`infrastructure/db/repositories/reference_repository.py`
- `frontend/src/features/conversation/QuestionPlanPanel.tsx`、`shared/api/types.ts`
- `tests/unit/test_question_planner.py`、`tests/integration/test_us4_dialogue_control.py`、`tests/evals/reply_v1/` 及新增模板校验测试
- 无数据库迁移；部署后需 seed 模板 1.0.1 并重启 API/Worker
