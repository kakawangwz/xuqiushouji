# Proposal

## Why

现有 Requirement 状态无法完整表达客户事实的来源、范围、确定性和修订历史。V2.1 的后续访谈与材料生成需要独立、可审计的事实台账。

## What Changes

- 新增 Fact、Evidence、FactRevision 和 FollowUp 语义及持久化。
- 区分客户陈述、修正、客户材料、产品信息、建议和模型推断。
- 旧 Requirement 记录保持原语义，通过只读映射逐步支持历史读取。

## Capabilities

### New Capabilities

- `fact-ledger`: 可追溯事实、证据、修订和待跟进。

### Modified Capabilities

None.

## Impact

依赖 `v21-runtime-and-interview-api` 提供的 Interview/Message 基础。影响领域模型、应用服务、数据库迁移、租户 RLS 和 Fact 查询 API。患者身份及病历不纳入事实采集。
