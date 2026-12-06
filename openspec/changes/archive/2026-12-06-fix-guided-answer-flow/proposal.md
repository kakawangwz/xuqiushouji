# Proposal

## Why

引导式访谈脚本下出现“第一次回答不推进、第二次相同回答才推进”，同时绝大多数回复固定以“我先确认一个问题：”开头。两条链路各有根因：

1. **问候 redirect 实际问了计划问题，但没有标记 `ASKED`**：`AssistantReplyService` 只在 `SUBSTANTIVE_LLM` 模式设置 `asked_question_id`；`OFF_TOPIC`/`ASK_QUESTION` 的 redirect 回复即使 `used_question_id` 等于计划主问题，也不会标记。于是第一次实质回答时节点仍是 `NOT_STARTED`，`_mark_answered_if_needed` 要求 `ASKED`，不推进；本轮 fallback 回复才把节点标成 `ASKED`，第二次回答才推进到下一题。
2. **合法引用被“正文逐字包含”校验打回**：LLM 回复成功，但 `AssistantReplyValidator` 要求 `referenced_values` 的 value 在回复文本中逐字出现；模型自然改写（例如“手动排班比较耗时”）就会触发 `REPLY_UNGROUNDED_VALUE`，回退到 `ResponseComposer`，而 fallback 固定拼接“我先确认一个问题：”。

需要让“实际提问”正确推进问题计划，并让合法的自然改写通过校验；fallback 也要去掉机械前缀。

## What Changes

- `REDIRECT_LLM` / `ASK_QUESTION_LLM` 的 LLM 回复若 `used_question_id` 等于本轮计划主问题，则把该主问题标记为 `ASKED`；只提锚点或未提问时保持计划不变。
- `AssistantReplyValidator` 保留“引用值必须在 allowed_values 中”，去除“必须逐字出现在回复文本”这一额外限制；未知值仍拒绝。
- `ResponseComposer` 的计划问题 fallback 直接使用问题文本，不再固定前缀“我先确认一个问题：”。
- 增加单元/集成测试：问候 redirect 后第一次实质回答推进 Q-01-01；自然改写引用通过；fallback 不含机械前缀。

## Non-goals

- 不修改引导式访谈模板、问题覆盖/ANSWER 模式规则或数据。
- 不修改意图路由的 14 个意图定义。
- 不新增数据库 schema、迁移或外部依赖。
- 不改变 DLP、禁止状态断言、安全话术和问题归属校验。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `reply-routing`: redirect/explain 回复在实际提出计划主问题时可以标记 `ASKED`。
- `assistant-replies`: 合法 grounding 值允许自然改写；fallback 去除机械前缀。

## Impact

- `src/roster_agent/application/services/assistant_reply_service.py`
- `src/roster_agent/application/services/assistant_reply_validator.py`
- `src/roster_agent/application/services/response_composer.py`
- `tests/unit/test_assistant_reply_service.py`、`test_assistant_reply_validator.py`、`test_agent_orchestrator_reply.py`、`test_response_composer.py`
- `tests/integration/test_guided_interview_flow.py`
- 无数据库迁移；部署后重启 API/Worker
