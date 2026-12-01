# Proposal

## Why

左侧需求卡只显示系统归一化后的标题，用户在清单里看不到自己说过的话；完整原话只能在需求详情的证据链或报告附录里找到。宪章 I 要求每个有效需求保留可定位来源，PRD 6.4.4 也要求需求卡展示摘要；把脱敏原话摘要放到清单，能让用户快速判断 AI 概括是否忠实，而不必逐条打开详情。

## What Changes

- 在 `RequirementSummaryDto` 增加只读的 `source_quote` 与 `source_message_id`，从当前版本或最近一条 `USER_MESSAGE` 证据的 `quote_redacted` 派生；不新增表/列。
- 需求卡在标题下展示脱敏原话摘要（默认最多 120 字符，超出加省略号），并提供“查看原话”入口定位来源消息。
- 需求详情与报告继续使用现有证据链/报告证据，不重复保存完整消息。
- 新增服务端摘要/证据选择、契约响应、前端组件与 E2E 测试。
- 无证据时 `source_quote` 为空，卡片不显示引用块。

## Capabilities

### New Capabilities

- `requirement-source-evidence`: 需求清单与会话读取模型中暴露可定位的用户原话摘要，并让用户从需求卡回到来源消息。

### Modified Capabilities

无。

## Non-goals

- 不新增 `requirement_versions.source_quote_redacted` 或任何持久化列；先复用现有证据与消息。
- 不复制完整用户消息到需求表。
- 不改证据生成、DLP、租户/权限规则。
- 不改抽取逻辑；非数字痛点抽取属于 `improve-field-extraction-coverage`。
- 不改报告格式；报告已经包含证据引用。
- 不新增运行时依赖。

## Impact

- 后端：`RequirementSummaryDto`、`presenters.requirement_summary`、`RequirementService.summaries/detail`、契约测试。
- 前端：`types.ts`、`RequirementList`、`WorkspacePage` 的定位回调、组件/E2E 测试。
- 数据库/LLM：无结构变化；只读取现有 `evidences` 与 `messages`。
