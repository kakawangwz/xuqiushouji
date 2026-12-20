# Design

## Context

当前 Requirement/RequirementVersion 有确认状态语义，Evidence 已支持脱敏来源定位。新事实模型需与旧台账并存，并使用 Interview API change 中新增的访谈和消息标识。

## Goals / Non-Goals

**Goals:** 建立独立事实语义、证据定位、追加修订和待跟进能力，所有新表继续受租户隔离保护。

**Non-Goals:** 不重写旧 Requirement 状态机，不迁移或重新解释历史确认，不增加患者数据采集。

## Decisions

- 采用独立 Fact/FactRevision 表，不将事实语义映射到 Requirement.status。
- Evidence 关联脱敏 Message，跨度校验复用现有 UTF-16/source quote 逻辑。
- 事实更新在一个事务中写入新修订和当前指针，避免覆盖历史。
- FollowUp 以待办实体保存，允许没有客户确认状态。

## Risks / Trade-offs

- [双模型查询造成重复口径] → 新访谈只写 Fact，旧会话只读旧 Requirement，映射层明确标注来源模型。
- [字段自由文本难以评测] → 核心枚举固定，JSONB 仅承载值和受控范围扩展。

## Migration Plan

新增表和 RLS 后发布只读/写入 API。历史 Requirement 不批量改写。回滚时停用新写入入口并保留事实数据。
