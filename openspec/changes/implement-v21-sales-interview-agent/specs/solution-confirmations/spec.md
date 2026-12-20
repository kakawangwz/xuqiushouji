# Spec Delta

## Purpose

记录方案沟通阶段的材料确认意见和后续处理状态，支持项目团队治理版本与未决事项。

## ADDED Requirements

### Requirement: Record C1-C7 solution checkpoints
系统 SHALL 支持记录 C1 至 C7 阶段节点、参与者及角色、沟通渠道或会议、材料版本、意见、处理状态、责任人和期限。

#### Scenario: Opinion is registered for a material version
- **WHEN** 获授权项目人员登记客户对阶段材料的意见
- **THEN** 系统关联准确的阶段和材料版本
- **AND** 保存意见及后续责任信息

### Requirement: Silence is not confirmation
系统 SHALL 仅在存在明确客户意见或可追溯外部回执时记录客户确认，未回复、未参会或沉默 MUST NOT 被解释为认可。

#### Scenario: No response was received
- **WHEN** 材料发送后尚未收到客户意见
- **THEN** 确认状态保持待回应
- **AND** 系统不得自动标记为已确认

### Requirement: Confirmation does not block other work
C1–C7 阶段意见 SHALL 作为方案治理记录，不得要求每轮访谈或每个维度等待确认后才能继续。

#### Scenario: Checkpoint remains unresolved
- **WHEN** 某方案阶段事项尚待客户或责任人处理
- **THEN** 系统保留其未决状态和责任信息
- **AND** 允许其他访谈或材料工作继续
