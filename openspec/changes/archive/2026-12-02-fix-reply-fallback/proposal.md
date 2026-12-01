# Proposal

## Why

LLM 助手回复已经接入，但实测仍频繁回退到模板：当问题计划选中的主问题（如 Q-GOAL）本身包含多个问句，或模型在确认句中使用问号时，`AssistantReplyValidator` 会以 `REPLY_MULTIPLE_QUESTIONS` 拒绝回复，`AssistantReplyService` 按现有规格回退到 `ResponseComposer`。用户看到与上一轮相同的模板问题，误以为 LLM 没有生效。同时 `PRODUCT_HELP` 没有专门的确定性回复，会被拉入需求追问流程。需要对齐提示词、问题模板与校验器的“一题”规则，让 substantive 回复真正走 LLM，并让产品帮助问题得到明确答复。

## What Changes

- 新增 `assistant_reply/v1.1.0` prompt：明确 `reply_text` 全篇只能出现一个问号；确认句必须是陈述句；将选中的主问题压缩为一个问句。
- 在回复上下文中显式列出“可引用的值”和“可引用的需求编号”，要求模型逐字复制；继续由校验器拒绝未 grounding 的引用。
- 调整 `PRODUCT_HELP` 回复策略：优先使用确定性产品介绍回复，或允许 LLM 在不绑定 Q-GOAL 的情况下回答；不得把产品帮助问题转成需求追问。
- 补充回复评测与单元测试：确认句 + 主问题只有一个问号、Q-GOAL 压缩、PRODUCT_HELP 不再落到 Q-GOAL。
- 保留现有校验器、grounding、DLP、状态声明限制与模板回退机制。

## Non-goals

- 不修复 Q-GOAL 重复提问的根因（`expected_fields` 4 个但问句只问 2 件事、coverage 全量覆盖策略）。该问题另开 change。
- 不修改问题计划、问题模板字段、抽取逻辑、需求台账、REST/SSE 契约。
- 不改变 OFF_TOPIC、OUT_OF_SCOPE、SENSITIVE_PRIVACY 的确定性回复与触发条件。
- 不新增运行时依赖，不修改 spec-kit 的 `specs/` 与 `.specify/`。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `assistant-replies`: 修改 substantive 回复的一题约束与 `PRODUCT_HELP` 行为；保持现有 fallback、DLP、grounding 与可审计要求。

## Impact

- 新增 `templates/prompts/assistant_reply/v1.1.0/`（system prompt 与 output schema）
- `src/roster_agent/application/services/assistant_reply_service.py`、`assistant_reply_validator.py`：按需小改，不放松校验
- `src/roster_agent/application/services/response_composer.py`、`agent_orchestrator.py`：`PRODUCT_HELP` 的确定性回复与 fallback 选择
- `tests/evals/reply_v1/cases.json`、`tests/unit/test_assistant_reply_*`
- 部署后需重启 API/Worker 以加载新 prompt/代码；无数据库迁移
