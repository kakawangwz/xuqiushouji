# Tasks

## 1. 意图模型与命令

- [x] 1.1 在 `domain/enums.py` 增加 `LISTEN`、`ASK_QUESTION`、`CLOSE_SESSION`，保留旧值并新增 `ROUTE_INTENTS` 与 `normalize_intent()`；在 `AnalysisProposal` 校验层拒绝 deprecated 值；验证：新增 `tests/unit/test_intent_routing.py`，覆盖旧值历史读取与新提案拒绝，`uv run pytest tests/unit/test_intent_routing.py -q` 通过。
- [x] 1.2 重构 `application/services/analysis_pipeline.py` 的 `CommandKind` 与 `ActionResolver`，移除 `SUGGEST_*`/`NO_REQUIREMENT`，新增 `SKIP_CURRENT`/`LISTEN`/`RESUME`/`REQUEST_REPORT`/`CLOSE_SESSION`/`REQUEST_CONFIRMATION`/`REQUEST_WITHDRAWAL`；验证：`uv run pytest tests/unit/test_analysis_pipeline.py -q` 覆盖每个意图至少一条命令。
- [x] 1.3 实现抽取兜底：纯 `OFF_TOPIC`/`OUT_OF_SCOPE`/`ASK_QUESTION` 不生成 `CAPTURE_FIELDS`，含 `ADD`/`MODIFY` 的多意图仍抽取，`LISTEN`/`DEFER`/`SKIP` 不抑制字段，`SENSITIVE_PRIVACY` 始终不抽取；验证：`uv run pytest tests/unit/test_intent_routing.py -q` 覆盖纯跑题、LISTEN+业务字段、多意图、隐私四种组合。
- [x] 1.4 在 `domain/session/policies.py` 扩展 LISTEN/CLOSE 转态（CLARIFYING/REVIEWING/REPORT_READY → LISTENING；LISTENING/CLARIFYING → CLOSED）；验证：新增/更新 `tests/unit/test_session_policies.py`，`uv run pytest tests/unit/test_session_policies.py -q` 覆盖新增边与非法边。
- [x] 1.5 在 `AnalysisProposal` 与 `analysis_proposal/v1.2.0/output_schema.json` 增加可选 `confirmation_decision`（`CONFIRM`/`REJECT`/`UNCLEAR`），并在 `ActionResolver` 中映射；验证：新增 `tests/unit/test_confirmation_decision.py`，`uv run pytest tests/unit/test_confirmation_decision.py -q` 覆盖 CONFIRM/REJECT/UNCLEAR/缺失四种输入。

## 2. 控制动作与 pending action

- [x] 2.1 新增 `sessions.pending_action_json` 的 Alembic additive 迁移、模型字段与升级/降级测试；验证：`uv run alembic upgrade head && uv run pytest tests/integration/test_migrations.py -q` 通过。
- [x] 2.2 在 `AgentOrchestrator` 执行 `SKIP_CURRENT`、`DEFER_DIMENSION`、`LISTEN`、`RESUME`；SKIP 使用本轮 `selection_before` 的主问题，无法定位时澄清；验证：`uv run pytest tests/integration/test_us4_dialogue_control.py -q` 覆盖四种动作。
- [x] 2.3 实现 Worker 安全的 REPORT 与 CLOSE_SESSION：报告用 `report:{message_id}` 幂等键异步入队，LISTENING 下先 `STOP_LISTENING`；关闭写 `session.control` 审计与 `session.state_changed`，不创建 assistant 消息；验证：新增 `tests/integration/test_chat_controls.py`，`uv run pytest tests/integration/test_chat_controls.py -q` 断言报告请求、静默退出、关闭状态、事件与无关闭回复。
- [x] 2.4 实现确认/撤回两步动作：第一轮写 pending action 并询问，下一轮 `confirmation_decision=CONFIRM` 执行、`REJECT` 取消、`UNCLEAR` 请求明确确认，其他实质性意图清空 pending；验证：新增 `tests/integration/test_confirmation_flow.py`，`uv run pytest tests/integration/test_confirmation_flow.py -q` 覆盖确认、拒绝、含混、目标不唯一四种情况。

## 3. 回复约束

- [x] 3.1 在 `AssistantReplyService.compose` 最前面短路 LISTENING/PAUSED/`LISTEN` 意图，返回 `text=None`，不计算 fallback、不 mark asked；同步修正 `ResponseComposer` 的安全话术顺序；验证：`uv run pytest tests/unit/test_assistant_reply_service.py tests/integration/test_reply_composition.py -q` 覆盖 LISTENING 下的业务、跑题、越界、隐私、产品帮助消息均无 assistant 消息。
- [x] 3.2 删除 `QuestionSelection.related`、`QuestionPlanner` related 池、`ResponseComposer` 补充问题、`AssistantReplyGenerationRequest.related_question_texts` 与 `reply_context` 对应输出；移除 `AssistantReplyValidator` 的问号计数与 `REPLY_MULTIPLE_QUESTIONS`；验证：`uv run pytest tests/unit/test_question_planner.py tests/unit/test_response_composer.py tests/unit/test_assistant_reply_validator.py -q`，确认“A？还是 B？”被接受、`used_question_id` 不匹配仍回退。

## 4. Prompt 与评测

- [x] 4.1 新增 `templates/prompts/analysis_proposal/v1.2.0/system.md` 与 `output_schema.json`：14 值意图枚举、可选 `confirmation_decision`、紧凑意图定义表、边界示例；验证：`uv run pytest tests/unit/test_extraction_prompt_v11.py -q` 更新为 v1.2.0 并断言 14 个意图名与 `confirmation_decision` 均出现。
- [x] 4.2 扩展冻结评测：14 个意图各至少 1 例，多意图组合、纯跑题/越界不产生字段、LISTEN 不回复、SKIP/DEFER、REPORT/CLOSE；验证：`uv run pytest tests/evals -q` 通过且意图路由准确率 ≥95%。
- [x] 4.3 更新 `tests/evals/reply_v1` 与回复集成用例，覆盖 LISTEN 无回复、同一主问题的多问句/备选（不再限制问号数量）；验证：`uv run pytest tests/evals/test_reply_eval.py -q`。

## 5. 文档与门禁

- [x] 5.1 更新 PRD 5.5/5.7、FR-014/FR-015/FR-024/FR-031/FR-032/FR-034/FR-035/FR-036，技术方案意图枚举与 13.2，`docs/architecture.md` 第 7/8 节；验证：文档中 14 个意图与代码 `ROUTE_INTENTS` 一致，`grep` 无旧枚举作为新输出。
- [x] 5.2 更新 `docs/api.md` 与 `README.md` 中关于意图/控制的说明；验证：文档不再把 `REORDER` 写成聊天意图，确认 `LISTEN` 不回复。
- [x] 5.3 跑完整门禁：`uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q`，并运行 `openspec validate fix-intent-routing-and-chat-controls --strict`；验证：全部通过。

## Workflow follow-up

- 归档顺序：本 change 必须先于 change 3、change 4 归档；`assistant-replies` 的一问/无 related/LISTEN 抑制是本 change 的基线。
- 在 change 3 中扩展 pending action 的 `DISCREPANCY` 类型与回退版本，并复用 `confirmation_decision`。
- 在 change 4 中把固定安全话术改为 ReplyRouter 的 redirect 模式。
- 项目评审通过后归档本 change。
