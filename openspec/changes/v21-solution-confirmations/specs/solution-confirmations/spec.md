# Spec Delta

## Purpose

记录客户对关键方案材料的阶段性意见，保留意见对应的材料版本和责任闭环。

## ADDED Requirements

### Requirement: Record C1-C7 checkpoint feedback
系统 SHALL 记录 C1 至 C7 节点、参与者及角色、渠道/会议、材料版本、原始意见或可追溯摘要、处理状态、责任人和期限。

#### Scenario: Register feedback against a version
- **WHEN** 获授权项目人员录入客户对某一阶段材料的意见
- **THEN** 系统将意见关联该阶段和确切材料版本
- **AND** 记录处理状态及责任信息

### Requirement: Do not infer approval from silence
系统 MUST 仅在明确意见或可追溯外部回执存在时登记客户认可；沉默、未参会或未回复 MUST NOT 表示认可。

#### Scenario: Customer has not replied
- **WHEN** 发送材料后没有收到客户回应
- **THEN** 确认状态保持待回应
- **AND** 系统不创建认可事件

### Requirement: Checkpoints do not block interview work
C1–C7 未决事项 SHALL 保留为方案治理记录，不得阻塞其他访谈主题或材料生成。

#### Scenario: A checkpoint is overdue
- **WHEN** 确认意见超过登记期限仍未处理
- **THEN** 系统显示待跟进责任和期限状态
- **AND** 其他访谈及材料工作可继续

### Requirement: Confirmation registration is authorized
系统 SHALL 校验登记人对目标访谈和材料的权限，并审计阶段意见的创建和修改。

#### Scenario: Unauthorized user submits feedback
- **WHEN** 用户无登记权限而提交阶段意见
- **THEN** 系统拒绝操作
- **AND** 不改变任何确认状态
