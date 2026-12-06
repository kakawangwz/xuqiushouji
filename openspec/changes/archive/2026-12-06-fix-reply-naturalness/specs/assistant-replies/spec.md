# Spec Delta

## ADDED Requirements

### Requirement: Structured missing-field declaration

当本轮问题为 `PLANNED` 且存在非空 `missing_fields` 时，助手回复提案 SHALL 结构化声明本轮追问的缺失字段 code，且该 code MUST 等于排序第一的缺失字段。系统 MUST 以该结构化声明判断追问目标，不得要求用户可见文本逐字包含“目标摘要”等内部字段标签。声明缺失或指向错误字段时，系统 MUST 回退确定性模板。

#### Scenario: Natural paraphrase with correct declaration passes

- **GIVEN** 本轮主问题为 Q-GOAL，第一缺失字段为 `effective_period`
- **WHEN** LLM 用自然语言追问该字段，并声明追问字段为 `effective_period`
- **THEN** 回复通过校验并持久化
- **AND** 不要求回复文本出现“有效期”或“目标摘要”等固定标签

#### Scenario: Missing declaration falls back

- **GIVEN** 本轮存在非空 `missing_fields`
- **WHEN** LLM 回复没有声明追问字段
- **THEN** 系统拒绝该回复并回退确定性模板
- **AND** 消息处理仍正常完成

#### Scenario: Wrong field declaration falls back

- **GIVEN** 第一缺失字段为 `effective_period`
- **WHEN** LLM 声明追问的是另一个字段
- **THEN** 系统拒绝该回复并回退确定性模板

### Requirement: Natural deterministic fallback wording

确定性 fallback 回复 MUST NOT 暴露内部维度计数（如“已记录 N 个维度信息”）或原始字段 code；SHALL 使用面向用户的自然中文。fallback 仍 MUST 保持单问题/单缺失字段聚焦，并遵守 DLP 与状态断言限制。

#### Scenario: Missing-field fallback hides internal labels

- **GIVEN** LLM 失败且本轮存在缺失字段
- **WHEN** 系统生成确定性 fallback
- **THEN** 回复不包含“维度信息”或原始 `field_code`
- **AND** 回复只追问一个缺失字段或一个计划问题

#### Scenario: Fallback remains safe and deterministic

- **GIVEN** LLM 失败且本轮为安全或产品帮助场景
- **WHEN** 系统生成 fallback
- **THEN** 回复仍使用对应确定性话术
- **AND** 不声称未执行的状态变更
