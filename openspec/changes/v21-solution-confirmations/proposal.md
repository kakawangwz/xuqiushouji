# Proposal

## Why

V2.1 将 C1–C7 定义为方案材料的阶段性客户沟通，不是逐轮访谈确认。现有确认流程绑定 Requirement 状态，无法表达会议材料版本、客户意见、责任人和后续处理。

## What Changes

- 新增阶段确认事件，关联 C1–C7 节点、参与者、材料版本和意见。
- 保存处理状态、责任角色、期限及后续版本。
- 确认由授权人员或可追溯回执登记，沉默不作为确认。

## Capabilities

### New Capabilities

- `solution-confirmations`: 方案沟通节点及材料确认意见治理。

### Modified Capabilities

None.

## Impact

依赖 `v21-interview-deliverables`。影响 ConfirmationEvent 模型、权限、审计和确认登记 API。不会改变 Fact 的来源状态或阻塞访谈进度。
