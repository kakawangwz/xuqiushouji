# Spec Delta

## Purpose

指导医院排班售前访谈自然覆盖背景、现状、痛点、场景、目标约束和复述纠正，并允许根据客户回答调整顺序。

## ADDED Requirements

### Requirement: Six stages guide coverage without fixing question order
系统 SHALL 支持背景对齐、现状还原、痛点难点、场景流程、目标约束、复述总结六阶段，阶段用于覆盖检查而非固定问卷顺序。

#### Scenario: Customer introduces a later topic early
- **WHEN** 客户在当前阶段主动提供另一维度的明确事实
- **THEN** 系统记录事实并可推进到相关维度
- **AND** 未覆盖的重要维度仍可在后续回访

### Requirement: Ask one focused question
系统 SHALL 每轮聚焦一个主要问题，并按范围定位、语义澄清、业务条件追问的需要生成下一问。

#### Scenario: Customer uses an ambiguous term
- **WHEN** 客户使用“公平”或“灵活”等含义不明词语
- **THEN** 系统以中性例子或对比澄清含义
- **AND** 不直接将该词转换成排班算法规则

### Requirement: Explicit facts do not wait for confirmation
对范围明确的客户陈述，系统 SHALL 记录事实并自然复述理解；逐维度按钮确认 MUST NOT 阻塞对话推进。

#### Scenario: Clear answer is provided
- **WHEN** 客户给出清楚的排班流程描述
- **THEN** 系统自然复述关键理解并转向下一有价值问题
- **AND** 未收到纠正不被记作单独的客户确认事件

### Requirement: Protect interview from repeated questioning
系统 SHALL 记录已问、已拒答和待跟进主题，避免重复询问，并在追问预算达到配置值时总结缺失项。

#### Scenario: Follow-up budget is reached
- **WHEN** 同一主题达到配置的追问预算
- **THEN** 系统将未解决内容登记为待跟进
- **AND** 不通过改写措辞继续重复逼问

### Requirement: Roster interview avoids patient identifiers
访谈流程 SHALL 聚焦排班业务，发现患者身份或病历信息时引导客户改用不含身份信息的案例。

#### Scenario: Patient information is mentioned
- **WHEN** 客户在案例中提及患者可识别信息
- **THEN** 系统执行隐私处理并引导使用脱敏场景
- **AND** 不把患者身份信息写入事实台账
