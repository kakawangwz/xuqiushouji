# Tasks

## 1. ReplyRouter

- [x] 1.1 新增 `ReplyMode` 与 `ReplyPolicy.resolve(session_status, intents)`，覆盖 NONE / SAFETY_FIXED / ASK_QUESTION_LLM / REDIRECT_LLM / SUBSTANTIVE_LLM；验证：新增 `tests/unit/test_reply_policy.py`，`uv run pytest tests/unit/test_reply_policy.py -q` 覆盖模式矩阵。
- [x] 1.2 改造 `AssistantReplyService.compose` 先 resolve mode，再分派；`NONE` 在 fallback/LLM 之前短路；验证：`uv run pytest tests/unit/test_assistant_reply_service.py -q` 覆盖五种模式。
- [x] 1.3 保留 `ResponseComposer` 仅作为确定性文案来源，不再决定是否回复；验证：`uv run pytest tests/unit/test_response_composer.py -q` 用例更新。

## 2. Redirect / Explain

- [x] 2.1 新增 `templates/prompts/redirect_reply/v1.0.0/system.md` 与 `output_schema.json`，包含 mode、锚点、单问题、边界事实与输出字段；验证：新增 `tests/unit/test_redirect_prompt.py`，`uv run pytest tests/unit/test_redirect_prompt.py -q` 断言版本/schema/关键规则。
- [x] 2.2 实现 OFF_TOPIC/OUT_OF_SCOPE/ASK_QUESTION 的 redirect 生成与确定性回退；OUT_OF_SCOPE 更新固定话术为“边界 + 拉回”；验证：新增 `tests/integration/test_redirect_replies.py`，`uv run pytest tests/integration/test_redirect_replies.py -q` 覆盖三种模式与回退。
- [x] 2.3 实现连续跑题计数（从最近分析派生，默认阈值 2）并注入 prompt；验证：`uv run pytest tests/unit/test_reply_policy.py -q` 覆盖单次/连续/恢复。
- [x] 2.4 断言 redirect/explain 不创建需求、不 mark 计划节点、不做状态断言；验证：`uv run pytest tests/integration/test_redirect_replies.py -q`。

## 3. Reply Prompt 瘦身与校验

- [x] 3.1 精简 `AssistantReplyGenerationRequest` 与 `reply_context`：删除 operation_types/allowed_values/allowed_requirement_display_nos/related_question_texts/ambiguities/risk_flags/captured_count/scenario_type/全量台账；台账限制为最多 5 条相关项；验证：新增/更新 `tests/unit/test_reply_context.py`，`uv run pytest tests/unit/test_reply_context.py -q` 覆盖相关台账选择与空台账。
- [x] 3.2 新增 `assistant_reply/v1.4.0` Prompt 与 schema：删除重复输出字段，保留 `referenced_values(field_code, value)`；验证：`uv run pytest tests/unit/test_assistant_reply_prompt.py -q`。
- [x] 3.3 扩展 `AssistantReplyValidator`：`referenced_values` 的值必须出现在 `reply_text`；文本中的 `REQ-\d+` 必须在允许集合；验证：`uv run pytest tests/unit/test_assistant_reply_validator.py -q` 覆盖未使用引用、未知需求编号、合法引用。
- [x] 3.4 更新回复评测集与上下文 token 上限测试；验证：`uv run pytest tests/evals/test_reply_eval.py -q` 通过。

## 4. Analysis Prompt 清理

- [x] 4.1 新增 `analysis_proposal/v1.3.0/system.md` 与 `output_schema.json`，删除 `intent_evidence` 与 `suggested_follow_up_dimensions`；验证：`uv run pytest tests/unit/test_extraction_prompt_v11.py -q` 更新版本断言并检查字段不再 required。
- [x] 4.2 更新 `AnalysisProposal` DTO 与相关测试，确认旧 `proposal_json` 仍可按 dict 读取；验证：`uv run pytest tests/unit/test_analysis_pipeline.py -q`。
- [x] 4.3 跑抽取冻结评测，确认关键字段 F1 与来源可定位不回归；验证：`uv run pytest tests/evals -q`。

## 5. 文档与门禁

- [x] 5.1 更新 PRD 5.5/5.6、技术方案 12.2、`docs/architecture.md` 第 8 节：ReplyRouter、redirect/explain、固定边界事实、SENSITIVE_PRIVACY 确定性；验证：文档描述与 `reply-routing` spec 一致。
- [x] 5.2 更新 `docs/api.md`/`README.md` 中回复行为说明；验证：不再描述“跑题/越界始终固定话术”。
- [x] 5.3 跑完整门禁：`uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q`，并运行 `openspec validate add-redirect-reply-and-slim-prompts --strict`；验证：全部通过。

## Workflow follow-up

- 归档顺序：本 change 必须在 change 2、3 之后、change 5 之前归档。
- 在 change 5 中删除分析 API/前端理解面板并修复 25 轮分页；本 change 的 ReplyRouter 保持兼容。
- 项目评审通过后归档本 change。
