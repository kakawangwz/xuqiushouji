# Spec Delta

## MODIFIED Requirements

### Requirement: Grounded references only

系统 SHALL 只允许 LLM 回复引用本轮分析、需求台账和问题计划中真实存在的值、需求编号和问题编号。引用值 MUST 来自允许集合；引用未知值时系统 MUST 拒绝该回复并回退模板。系统 MUST NOT 要求引用值在用户可见回复文本中逐字出现；对已知值的自然改写 SHALL 允许。

#### Scenario: Unknown value causes fallback

- **GIVEN** LLM 回复引用了分析结果或台账中不存在的数值、需求编号或问题编号
- **WHEN** 服务端校验回复引用
- **THEN** 系统拒绝该回复并改用模板回复

#### Scenario: Known values may be referenced

- **GIVEN** LLM 回复只引用本轮分析或台账中真实存在的值、需求编号和问题编号
- **WHEN** 服务端校验回复引用
- **THEN** 回复可以正常持久化并发送

#### Scenario: Known value may be paraphrased

- **GIVEN** LLM 在 `referenced_values` 中引用 allowed_values 中的真实值
- **WHEN** 回复正文使用自然改写而非该值的逐字字符串
- **THEN** 系统接受该回复
- **AND** 不因正文未逐字包含引用值而回退

### Requirement: Natural deterministic fallback wording

确定性 fallback 回复 MUST NOT 暴露内部维度计数（如“已记录 N 个维度信息”）或原始字段 code；SHALL 使用面向用户的自然中文。计划问题 fallback MUST NOT 使用“我先确认一个问题”等机械元话语前缀，SHALL 直接使用问题文本或自然过渡。fallback 仍 MUST 保持单问题/单缺失字段聚焦，并遵守 DLP 与状态断言限制。

#### Scenario: Missing-field fallback hides internal labels

- **GIVEN** LLM 失败且本轮存在缺失字段
- **WHEN** 系统生成确定性 fallback
- **THEN** 回复不包含“维度信息”或原始 `field_code`
- **AND** 回复只追问一个缺失字段或一个计划问题

#### Scenario: Planned-question fallback has no meta prefix

- **GIVEN** LLM 失败且本轮有问题计划主问题
- **WHEN** 系统生成确定性 fallback
- **THEN** 回复直接使用问题文本或自然过渡
- **AND** 回复不包含“我先确认一个问题”

#### Scenario: Fallback remains safe and deterministic

- **GIVEN** LLM 失败且本轮为安全或产品帮助场景
- **WHEN** 系统生成 fallback
- **THEN** 回复仍使用对应确定性话术
- **AND** 不声称未执行的状态变更
