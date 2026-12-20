# Spec Delta

## Purpose

定义售前访谈的阶段主线、维度覆盖状态和动态对话推进规则，使访谈自然推进并允许主题回访。

## ADDED Requirements

### Requirement: Flexible six-stage interview
系统 SHALL 支持背景对齐、现状还原、痛点识别、场景流程、目标约束、复述总结六个访谈阶段，阶段作为覆盖主线而非固定问题顺序。

#### Scenario: Client changes topic
- **WHEN** 客户在当前阶段主动提供另一主题的有效信息
- **THEN** 系统记录相关事实并可切换或回访对应维度
- **AND** 后续仍可检查未覆盖的必访主题

### Requirement: Dimension lifecycle
系统 SHALL 为维度记录适用性和状态，状态至少支持未开始、进行中、已覆盖、暂缓、不适用及重新打开。

#### Scenario: Dimension is not applicable
- **WHEN** 客户范围明确表明某维度不适用
- **THEN** 系统记录不适用及其原因
- **AND** 该维度不再阻塞访谈完成

### Requirement: Focused next question
系统 SHALL 每轮至多向客户提出一个主要问题，并在关键范围不明、语义歧义、必要条件缺失或陈述冲突时优先澄清。

#### Scenario: Explicit information needs no confirmation gate
- **WHEN** 客户提供范围充分且表达明确的业务事实
- **THEN** 系统记录该事实并以自然语言复述理解
- **AND** 不等待逐维度确认即可继续访谈

### Requirement: Interview pause and resume
系统 SHALL 支持暂停、恢复、暂缓和结束访谈，并在恢复时保留阶段、维度状态、事实及待跟进事项。

#### Scenario: Resume an interrupted interview
- **WHEN** 已暂停访谈被恢复
- **THEN** 系统加载最后持久化的访谈状态
- **AND** 不重复已完成的消息处理或丢失待跟进事项
