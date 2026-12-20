# Spec Delta

## Purpose

保存可定位、可版本化且具有明确来源的访谈事实，为澄清、审阅和材料编译提供可信数据基础。

## ADDED Requirements

### Requirement: Facts preserve business scope and source
事实 SHALL 记录事实类型、适用范围、来源、确定性、处理状态及关联访谈维度。

#### Scenario: Capture a roster rule
- **WHEN** 客户描述一条排班规则
- **THEN** 系统记录已知的院区、科室、人员、班次或周期范围及规则强度
- **AND** 未提供的适用范围保持未知

### Requirement: Inference is distinct from customer statement
系统 SHALL 将客户陈述、客户修正、客户材料、产品知识、产品建议和模型推断分别标记。

#### Scenario: Model infers an unstated rule
- **WHEN** 模型提出客户未明确陈述的规则候选
- **THEN** 该候选标记为推断或假设
- **AND** 不作为客户事实输出到需求材料

### Requirement: Evidence is locatable and redacted
访谈事实 SHALL 关联已脱敏消息及可校验的证据跨度；无有效来源时不得声称具有客户原话依据。

#### Scenario: Evidence span does not match message
- **WHEN** 候选证据跨度与脱敏消息文本不匹配
- **THEN** 系统拒绝该证据关联
- **AND** 事实标记为待核实或不保存为有证据事实

### Requirement: Fact correction is append-only
客户补充或修正事实 SHALL 生成新修订并保留旧值、触发消息和修订原因。

#### Scenario: Correct a prior value
- **WHEN** 客户明确修正已记录事实
- **THEN** 新版本成为当前版本且旧版本标记为被替代
- **AND** 两个版本都可按权限追溯

### Requirement: Unknown information becomes follow-up
未知、拒答、暂缓或需外部核实的信息 SHALL 可登记为待跟进事项并关联维度、原因和责任角色。

#### Scenario: Customer asks another role to answer later
- **WHEN** 客户表示需要信息部门补充接口信息
- **THEN** 系统创建待跟进事项并记录责任角色
- **AND** 访谈可以继续处理其他主题
