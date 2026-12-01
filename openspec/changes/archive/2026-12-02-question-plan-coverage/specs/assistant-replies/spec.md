# Spec Delta

## ADDED Requirements

### Requirement: Missing-field follow-up replies

当问题计划为本轮提供非空 `missing_fields` 时，助手回复 SHALL 只追问排序第一的缺失字段，不得重复完整主问题或一次追问多个字段。`used_question_id` MUST 等于当前主问题 id；回复 MUST 只包含一个问号，确认句 MUST 为陈述句。LLM 失败回退时，确定性模板 SHALL 同样针对第一个缺失字段提问。

#### Scenario: LLM asks the first missing field

- **GIVEN** 本轮主问题为 Q-GOAL，`missing_fields` 为 `[effective_period, success_criteria]`
- **WHEN** LLM 生成回复并通过校验
- **THEN** 回复只询问 `effective_period`
- **AND** `used_question_id` 为 `Q-GOAL`
- **AND** 回复只包含一个问号

#### Scenario: Fallback asks the first missing field

- **GIVEN** 本轮存在缺失字段且 LLM 两次尝试均失败
- **WHEN** 系统回退到确定性模板
- **THEN** 模板回复询问第一个缺失字段
- **AND** 模板回复不重复完整主问题

#### Scenario: No missing fields uses the planned question

- **GIVEN** 本轮没有 `missing_fields`
- **WHEN** 系统生成回复
- **THEN** 回复按现有规则询问本轮主问题
- **AND** 现有的安全、grounding、DLP 与回退约束保持不变

#### Scenario: Multi-question follow-up is rejected

- **GIVEN** LLM 的 follow-up 回复包含多个问号或追问多个缺失字段
- **WHEN** 服务端校验回复
- **THEN** 系统拒绝该回复并回退确定性模板
- **AND** 消息处理仍正常完成
