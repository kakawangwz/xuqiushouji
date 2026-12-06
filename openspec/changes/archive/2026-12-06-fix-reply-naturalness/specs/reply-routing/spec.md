# Spec Delta

## ADDED Requirements

### Requirement: Redirect and explain replies do not cite business values

`REDIRECT_LLM` 与 `ASK_QUESTION_LLM` 回复 MUST NOT 引用业务字段值或需求编号；其 `referenced_values` 应保持为空。系统 MUST NOT 仅因这类回复的 `referenced_values` 为空、或未包含某个业务值而拒绝该回复。DLP、禁止状态断言、问题归属与安全边界检查 MUST 继续生效。

#### Scenario: Greeting redirect passes without business values

- **GIVEN** 用户发送“你好”，本轮模式为 `REDIRECT_LLM`
- **WHEN** LLM 生成简短回应并用计划主问题或最近主题拉回排班
- **THEN** 回复不引用任何业务字段值
- **AND** 系统不因缺少 grounding 值而拒绝该回复

#### Scenario: Unnecessary referenced values do not fail the redirect

- **GIVEN** redirect/explain 回复意外包含 `referenced_values`
- **WHEN** 系统校验该回复
- **THEN** 不因该字段的 grounding 精确匹配失败而拒绝回复
- **AND** 仍检查 DLP、禁止状态断言与问题归属

#### Scenario: Safety boundaries still apply

- **GIVEN** redirect/explain 回复包含敏感内容或声称未执行的状态变更
- **WHEN** 系统校验该回复
- **THEN** 系统拒绝回复并回退确定性模板
- **AND** 不因放松 grounding 而放行敏感或虚假状态文本
