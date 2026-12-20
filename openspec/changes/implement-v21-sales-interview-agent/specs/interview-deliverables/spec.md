# Spec Delta

## Purpose

定义售前访谈材料的生成和版本治理，使访谈结果可供客户沟通与产品经理审核并能回溯到证据。

## ADDED Requirements

### Requirement: Generate four interview deliverables
系统 SHALL 支持生成 PRD 草稿、一页纸纪要、现状流程泳道图和业务/用户/功能分层需求清单。

#### Scenario: Complete interview generates drafts
- **WHEN** 用户结束访谈并请求生成材料
- **THEN** 系统为四类材料分别创建生成结果或可见失败状态
- **AND** 信息不足的内容标注为假设、未知或待跟进

### Requirement: Deliverables retain source snapshots
每个交付物版本 SHALL 关联生成时的事实快照、模板版本、生成时间和可追溯来源。

#### Scenario: Later fact changes after generation
- **WHEN** 事实在交付物生成后发生修订
- **THEN** 已有交付物版本保持不变
- **AND** 新生成版本关联更新后的事实快照

### Requirement: Deliverables are independently retrievable
系统 SHALL 提供交付物清单、指定版本预览和下载能力，并对每类交付物独立报告生成状态。

#### Scenario: One deliverable fails
- **WHEN** 多类材料中一种生成失败
- **THEN** 其余成功材料仍可预览和下载
- **AND** 失败类型可独立重试且不会覆盖已成功版本

### Requirement: Requirements preserve three-level traceability
需求清单 SHALL 将稳定需求标识关联业务需求、用户需求或功能需求层级，并记录提出方、角色、范围、优先级依据、状态及证据。

#### Scenario: Inferred item appears in the list
- **WHEN** 清单包含模型推断而非客户明确提出的内容
- **THEN** 该项明确标为推断或假设
- **AND** 不与客户需求混列为明确事实

### Requirement: Flow diagrams expose uncertainty
现状泳道图 SHALL 表达已知角色、步骤、交接、判断和异常，并标出未核实节点及其来源。

#### Scenario: Process step is uncertain
- **WHEN** 流程节点来自待核实描述
- **THEN** 泳道图标记该节点为未核实
- **AND** 可追溯到关联证据或待跟进事项
