# Spec Delta

## Purpose

把已采集的事实编译为可预览、可下载、可审阅和可追溯的访谈材料，不补造未提供的信息。

## ADDED Requirements

### Requirement: Generate four independently tracked deliverables
系统 SHALL 分别生成 PRD 草稿、一页纸纪要、现状流程泳道图和业务/用户/功能分层需求清单，并为每种材料报告状态。

#### Scenario: Interview is completed with unresolved items
- **WHEN** 用户结束访谈并生成材料
- **THEN** 系统生成四类材料草稿或分别报告失败
- **AND** 未知内容、假设和待跟进事项均明确标记

### Requirement: Deliverables retain immutable source revision
每个材料版本 SHALL 关联事实快照版本、模板版本、生成者/时间和来源引用；后续事实变化 MUST NOT 改写已有材料版本。

#### Scenario: Facts change after generation
- **WHEN** 生成材料后客户修订一条事实
- **THEN** 已生成材料保持不变
- **AND** 再生成时创建引用新事实快照的版本

### Requirement: Requirement list has stable three-level identifiers
需求清单 SHALL 以稳定 ID 组织业务需求、用户需求和功能需求，并保留提出者角色、范围、优先级依据、确定性和证据。

#### Scenario: A functional requirement is inferred
- **WHEN** 功能需求由产品分析推导而非客户原话提出
- **THEN** 清单标记其推导来源及关联用户需求
- **AND** 不标记为客户明确提出

### Requirement: PRD edits preserve review history
授权产品人员 SHALL 能编辑 PRD 草稿；系统 MUST 保存编辑人、版本差异、审核状态及每项内容的来源链接。

#### Scenario: Product manager revises generated text
- **WHEN** 产品经理修改一条 PRD 需求
- **THEN** 系统创建新文档版本并记录差异和编辑人
- **AND** 仍能追溯该需求关联的事实与证据

### Requirement: Preview and download material versions
系统 SHALL 支持列出材料版本、预览指定版本和下载指定版本，且读取操作遵守访谈授权范围。

#### Scenario: Caller requests an unavailable version
- **WHEN** 请求不存在或无权访问的材料版本
- **THEN** 系统返回可操作错误状态
- **AND** 不泄露其他访谈的材料内容

### Requirement: Retry one failed deliverable independently
系统 SHALL 允许单独重试失败材料，重试 MUST NOT 覆盖其他成功材料版本。

#### Scenario: PRD compilation fails
- **WHEN** PRD 生成失败而纪要已成功
- **THEN** 纪要仍可读取
- **AND** PRD 可独立重试并保留失败记录

### Requirement: Flow diagram identifies unverified steps
现状泳道图 SHALL 展示有来源支持的角色、步骤、交接和异常，并将未核实节点标注为未决。

#### Scenario: Handoff owner is unknown
- **WHEN** 访谈没有明确流程交接负责人
- **THEN** 泳道图将该负责人标为未知或待跟进
- **AND** 不由模型自行补全角色
