# Spec Delta

## Purpose

定义可审计的访谈事实与证据记录，使需求材料能够区分客户表达、推断、产品信息和待核实内容。

## ADDED Requirements

### Requirement: Facts retain scope and business meaning
每条事实 SHALL 记录事实类型、适用范围、约束强度、来源、确定性、处理状态和关联维度。

#### Scenario: Rule has bounded applicability
- **WHEN** 客户陈述一条排班规则
- **THEN** 系统记录已知的院区、科室、人员、班次或时间范围
- **AND** 未提供的范围保持未知，不由模型补造

### Requirement: Fact source and certainty are explicit
系统 SHALL 区分客户明确陈述、客户修正、客户材料、产品知识、产品建议和模型推断，并标识明确、含糊、冲突或待核实状态。

#### Scenario: Model inference is proposed
- **WHEN** 模型从对话推断出未被客户明确表达的内容
- **THEN** 系统将其标记为推断或假设
- **AND** 不将其作为客户事实呈现或写入已确认需求

### Requirement: Facts preserve evidence and revisions
每条来源于访谈的事实 SHALL 关联可定位的脱敏证据；事实修正 SHALL 追加新版本并保留旧版本及触发来源。

#### Scenario: Customer corrects a prior fact
- **WHEN** 客户修正此前记录的事实
- **THEN** 系统新增修订版本并关联修正消息
- **AND** 旧版本标记为已被替代且仍可追溯

### Requirement: Follow-up items remain visible
系统 SHALL 为未知、拒答、暂缓或需要外部核实的内容记录待跟进事项及关联维度、原因和处理状态。

#### Scenario: Customer does not know an answer
- **WHEN** 客户表示需要其他角色补充某项信息
- **THEN** 系统创建待跟进事项并记录建议责任角色
- **AND** 允许访谈继续讨论其他主题
