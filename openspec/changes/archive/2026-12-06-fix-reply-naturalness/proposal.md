# Proposal

## Why

当前 LLM 回复其实已经调用成功，但经常被回复校验器打回，用户看到的是确定性 fallback，因而感觉“打招呼走规则、回复很机械”。实测：

- `你好`：`redirect_reply/v1.0.0` 调用 SUCCESS，但被 `REPLY_UNGROUNDED_VALUE` 拒绝，回退为固定跑题话术。
- `我们现在是人工排班，很费时间`：`assistant_reply/v1.4.0` 调用 SUCCESS，但被 `REPLY_MISSING_FIELD_MISMATCH` 拒绝，回退为“已记录 1 个维度信息。我先确认一个问题：目标摘要是怎样的？”。

根因是校验器要求回复文本逐字出现内部字段标签（如“目标摘要”），并且 redirect 回复也套用了业务值的精确 grounding；这与提示词要求的自然中文表达冲突。需要让自然改写可通过校验，同时保留 DLP、状态断言、问题归属和 safety 约束。

## What Changes

- `assistant_reply` prompt/schema 升级到 v1.5.0：新增可选 `asked_missing_field`，由 LLM 声明本轮追问的缺失字段 code；validator 校验该 code 等于第一缺失字段，不再要求回复逐字出现字段标签。
- `redirect_reply` prompt 升级到 v1.1.0：`REDIRECT_LLM` / `ASK_QUESTION_LLM` 回复不引用业务值，`referenced_values` 保持为空；validator 不再因该类回复的 `referenced_values` 做精确 grounding 拒绝，但继续保留 DLP、状态断言、问题归属与安全边界检查。
- `ResponseComposer` fallback 自然化：不再输出“已记录 N 个维度信息”，不再把“目标摘要”这类内部字段名直接拼进机械问句；保留确定性兜底和单问题约束。
- 增加评测/单元测试：`你好`、`人工排班很费时间` 的自然 LLM 回复通过；错误缺失字段声明仍回退；redirect 不引用业务值；fallback 不暴露内部计数/field code。

## Non-goals

- 不恢复右侧“本轮意图理解”面板（另开 `restore-intent-panel`）。
- 不修改问题模板、字段目录、分析抽取或需求台账。
- 不新增意图、不改变 14 个路由意图的判定。
- 不修改 REST/SSE 契约、数据库 schema 或迁移。
- 不恢复字段纠正/反馈按钮；本 change 只处理回复自然度与校验。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `assistant-replies`: 缺失字段追问改为结构化声明校验；fallback 文案自然化。
- `reply-routing`: redirect/ask-question 回复不引用业务值，不因 `referenced_values` 被精确 grounding 拒绝。

## Impact

- `templates/prompts/assistant_reply/v1.5.0/`（新增）
- `templates/prompts/redirect_reply/v1.1.0/`（新增）
- `src/roster_agent/application/services/assistant_reply_validator.py`
- `src/roster_agent/application/dto/reply.py`、`reply_context.py`、`response_composer.py`
- `tests/unit/test_assistant_reply_validator.py`、`tests/unit/test_assistant_reply_service.py`、`tests/unit/test_assistant_reply_prompt.py`、`tests/unit/test_response_composer.py`、`tests/evals/reply_v1/`
- 无数据库迁移；部署后重启 API/Worker
