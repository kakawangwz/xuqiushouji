# Design

## Context

现有 Requirement confirmation 是逐项业务台账状态，不能复用为 C1–C7 方案沟通事件。新事件需要引用 InterviewDeliverable revision。

## Goals / Non-Goals

**Goals:** 保存意见原始来源、材料版本和处理责任，确保沉默不触发确认。

**Non-Goals:** 不代表合同签署、法规结论或产品交付承诺，不自动发送邮件或安排会议。

## Decisions

- ConfirmationEvent 独立于 Fact 和旧 RequirementConfirmation。
- 事件引用 deliverable_id/revision，修改意见采用审计追加记录，不覆盖原始意见。
- 只有授权项目角色可录入或更正意见；模型只可建议摘要，不可改变确认状态。
- C1–C7 节点作为固定枚举，材料发送状态和客户确认状态分别记录。

## Risks / Trade-offs

- [会议纪要可能包含敏感原文] → 通过现有 DLP 和脱敏策略处理，并限制访问及日志内容。
- [意见摘要丢失原意] → 保存可追溯来源或人工录入原文摘要，标明录入主体。

## Migration Plan

新增事件表和 API，不迁移旧 Requirement 确认数据。回滚可禁用新 API 并保留审计记录。
